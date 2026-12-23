package pl.armani.komunikator

import android.Manifest
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import pl.armani.komunikator.core.AddressBook
import pl.armani.komunikator.core.Relation
import pl.armani.komunikator.core.Session
import pl.armani.komunikator.core.User

/**
 * Dyskretny komunikator PTT na Androida (szkielet zgodny z protokołem
 * wersji Python: UDP, nagłówek V2K1, AES-256-GCM, ramki PCM16 16 kHz).
 * Połączenie tylko ze znajomym z książki adresowej; domyślnie disabled,
 * audio dopiero po akceptacji (logika połączeń jak w wersji Python).
 */
class MainActivity : AppCompatActivity() {

    private val sampleRate = 16_000
    private val frameBytes = 640 // 20 ms PCM16 mono
    private var transmitting = false
    private var socket: DatagramSocket? = null
    private var sequence = 0

    // Konfiguracja pary (docelowo z książki adresowej / parowania QR)
    private val peerHost = "192.168.1.24"
    private val peerPort = 5005
    private val listenPort = 5005
    private val passphrase = "" // sekret pary z parowania X25519
    private val selfId = "armani"
    private val selfNetworkId = "" // MAC chipa / stały adres IP

    // Rdzeń Kotlin (katalog kotlin/, pakiet pl.armani.komunikator.core,
    // współdzielony z wersją JVM przez sourceSets w app/build.gradle):
    // książka adresowa friend+enabled i sesja z audio dopiero po
    // akceptacji. Docelowo książka wczytywana z pliku aplikacji,
    // a transport UDP/AES-GCM poniżej podłączony pod Session.
    private val addressBook: AddressBook by lazy {
        AddressBook(
            User(
                id = selfId,
                displayName = "Armani",
                relation = Relation.SELF,
                enabled = true,
                networkId = selfNetworkId.ifEmpty { null },
            ),
        )
    }

    // Sesja tworzona dopiero dla znajomego z książki (requireFriend
    // w konstruktorze Session odrzuca obcego/kontakt/disabled).
    private var coreSession: Session? = null

    private fun openCoreSession(peerId: String): Session =
        Session(addressBook, peerId).also { coreSession = it }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val status = TextView(this).apply {
            text = "Stan: disabled. Przytrzymaj przycisk, aby nadawać (PTT)."
        }
        val ptt = Button(this).apply { text = "NADAJ (PTT)" }
        ptt.setOnTouchListener { _, event ->
            transmitting = event.action == android.view.MotionEvent.ACTION_DOWN
            status.text = if (transmitting) "Nadawanie…" else "Stan: disabled."
            true
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(status); addView(ptt)
        })
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(
                this, arrayOf(Manifest.permission.RECORD_AUDIO), 1)
        }
        Thread { receiveLoop() }.start()
        Thread { sendLoop() }.start()
    }

    private fun key(): SecretKeySpec {
        val digest = MessageDigest.getInstance("SHA-256")
            .digest(passphrase.toByteArray())
        return SecretKeySpec(digest, "AES")
    }

    private fun header(kind: Int, payloadLength: Int): ByteArray {
        val buffer = ByteBuffer.allocate(4 + 1 + 1 + 16 + 45 + 8 + 4 + 8 + 4)
        buffer.put("V2K1".toByteArray())
        buffer.put(4) // wersja protokołu
        buffer.put(kind.toByte())
        buffer.put(selfId.toByteArray().copyOf(16))
        buffer.put(selfNetworkId.toByteArray().copyOf(45))
        buffer.putLong(0) // session id
        buffer.putInt(sequence++)
        buffer.putLong(System.currentTimeMillis())
        buffer.putInt(payloadLength)
        return buffer.array()
    }

    private fun encryptFrame(pcm: ByteArray): ByteArray {
        val nonce = ByteArray(12).also { SecureRandom().nextBytes(it) }
        val header = header(0, nonce.size + pcm.size + 16)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key(), GCMParameterSpec(128, nonce))
        cipher.updateAAD(header)
        return header + nonce + cipher.doFinal(pcm)
    }

    private fun sendLoop() {
        val minBuffer = AudioRecord.getMinBufferSize(
            sampleRate, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT)
        val record = AudioRecord(
            MediaRecorder.AudioSource.MIC, sampleRate,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
            maxOf(minBuffer, frameBytes * 4))
        val sock = DatagramSocket()
        val peer = InetAddress.getByName(peerHost)
        val frame = ByteArray(frameBytes)
        record.startRecording()
        while (true) {
            val read = record.read(frame, 0, frameBytes)
            if (read == frameBytes && transmitting && passphrase.isNotEmpty()) {
                val packet = encryptFrame(frame)
                sock.send(DatagramPacket(packet, packet.size, peer, peerPort))
            }
        }
    }

    private fun receiveLoop() {
        val sock = DatagramSocket(listenPort).also { socket = it }
        val track = AudioTrack(
            AudioManager.STREAM_VOICE_CALL, sampleRate,
            AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT,
            frameBytes * 4, AudioTrack.MODE_STREAM)
        track.play()
        val buffer = ByteArray(65_535)
        while (true) {
            val packet = DatagramPacket(buffer, buffer.size)
            sock.receive(packet)
            // TODO: weryfikacja nadawcy w książce adresowej, odszyfrowanie
            // AES-GCM i odtworzenie dopiero po akceptacji połączenia
            // (jak w wersji Python: default disabled, dzwonek, odbierz).
        }
    }
}
