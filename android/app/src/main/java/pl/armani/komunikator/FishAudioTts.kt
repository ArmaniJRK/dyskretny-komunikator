package pl.armani.komunikator

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/** Fish Audio S3 Pro client. Voice samples stay in RAM and are uploaded only after explicit consent. */
class FishAudioTts {
    @Volatile private var recording = false
    @Volatile private var recorder: AudioRecord? = null
    @Volatile private var sampleWav: ByteArray? = null
    @Volatile private var sampleTranscript: String = ""
    @Volatile private var apiKey: String = ""
    @Volatile private var uploadConsent: Boolean = false

    @Volatile var isRecording: Boolean = false
        private set
    val hasSample: Boolean get() = sampleWav != null
    val isConfigured: Boolean get() = apiKey.isNotBlank() && hasSample && uploadConsent

    fun configure(key: String, consent: Boolean) {
        apiKey = key.trim()
        uploadConsent = consent
        if (!consent) {
            sampleWav = null
            sampleTranscript = ""
        }
    }

    fun clear() {
        stopRecording()
        sampleWav = null
        sampleTranscript = ""
        apiKey = ""
        uploadConsent = false
    }

    fun promptFor(displayName: String): String = sampleText(displayName)

    fun startRecording(displayName: String, onFinished: (Boolean, String) -> Unit) {
        if (isRecording) return
        val rate = 16_000
        val minBuffer = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        if (minBuffer <= 0) {
            onFinished(false, "Mikrofon nie obsługuje nagrywania PCM.")
            return
        }
        val audioRecord = try {
            AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(minBuffer, rate * 2))
        } catch (e: Exception) {
            onFinished(false, "Nie można uruchomić mikrofonu (${e.javaClass.simpleName}).")
            return
        }
        if (audioRecord.state != AudioRecord.STATE_INITIALIZED) {
            audioRecord.release()
            onFinished(false, "Mikrofon nie został zainicjalizowany.")
            return
        }
        sampleTranscript = sampleText(displayName)
        recording = true
        isRecording = true
        recorder = audioRecord
        thread(name = "fish-voice-record") {
            val pcm = ByteArrayOutputStream()
            val buffer = ByteArray(maxOf(minBuffer, 4096))
            val startedAt = System.currentTimeMillis()
            try {
                audioRecord.startRecording()
                while (recording && System.currentTimeMillis() - startedAt < MAX_SECONDS * 1000L) {
                    val count = audioRecord.read(buffer, 0, buffer.size)
                    if (count > 0) pcm.write(buffer, 0, count)
                }
                val data = pcm.toByteArray()
                if (data.size >= rate * 2) {
                    sampleWav = wav(data, rate)
                    onFinished(true, "Próbka nagrana (${data.size / (rate * 2)} s). Jest tylko w pamięci aplikacji.")
                } else {
                    sampleWav = null
                    onFinished(false, "Nagranie za krótkie. Spróbuj ponownie.")
                }
            } catch (e: Exception) {
                sampleWav = null
                onFinished(false, "Błąd nagrywania (${e.javaClass.simpleName}).")
            } finally {
                recording = false
                isRecording = false
                try { audioRecord.stop() } catch (_: Exception) {}
                audioRecord.release()
                recorder = null
            }
        }
    }

    fun stopRecording() {
        recording = false
        try { recorder?.stop() } catch (_: Exception) {}
    }

    fun synthesizeMp3(text: String): ByteArray {
        check(uploadConsent) { "Najpierw zaznacz zgodę na wysłanie próbki do Fish Audio." }
        val key = apiKey
        check(key.isNotBlank()) { "Wpisz klucz API Fish Audio." }
        val audio = sampleWav ?: error("Najpierw nagraj próbkę głosu.")
        val payload = MessagePack.map(
            "text" to MessagePack.str(text.take(3000)),
            "format" to MessagePack.str("mp3"),
            "mp3_bitrate" to MessagePack.int(128),
            "references" to MessagePack.array(MessagePack.map(
                "audio" to MessagePack.bin(audio),
                "text" to MessagePack.str(sampleTranscript),
            )),
        )
        val connection = URL("https://api.fish.audio/v1/tts").openConnection() as HttpURLConnection
        try {
            connection.requestMethod = "POST"
            connection.connectTimeout = 15_000
            connection.readTimeout = 120_000
            connection.doOutput = true
            connection.setRequestProperty("Authorization", "Bearer $key")
            connection.setRequestProperty("Content-Type", "application/msgpack")
            connection.setRequestProperty("model", MODEL)
            connection.outputStream.use { it.write(payload) }
            val status = connection.responseCode
            if (status !in 200..299) throw IllegalStateException("Fish Audio HTTP $status. Sprawdź klucz i limit API.")
            return connection.inputStream.use { it.readBytes() }
                .also { check(it.isNotEmpty()) { "Fish Audio zwróciło pusty plik audio." } }
        } finally {
            connection.disconnect()
        }
    }

    private fun sampleText(name: String): String {
        val safeName = name.ifBlank { "użytkownik" }
        return "Cześć, tu $safeName. To jest próbka mojego głosu do syntezy mowy. " +
            "Mówię spokojnie i wyraźnie, tak jak rozmawiam na co dzień. " +
            "Dyskretny komunikator, połącz, odbierz, rozłącz. Dziękuję."
    }

    private fun wav(pcm: ByteArray, sampleRate: Int): ByteArray {
        val out = ByteArrayOutputStream(44 + pcm.size)
        val data = DataOutputStream(out)
        fun ascii(v: String) = data.writeBytes(v)
        fun le16(v: Int) { data.writeByte(v and 255); data.writeByte((v shr 8) and 255) }
        fun le32(v: Int) {
            data.writeByte(v and 255); data.writeByte((v shr 8) and 255)
            data.writeByte((v shr 16) and 255); data.writeByte((v shr 24) and 255)
        }
        ascii("RIFF"); le32(36 + pcm.size); ascii("WAVE"); ascii("fmt ")
        le32(16); le16(1); le16(1); le32(sampleRate); le32(sampleRate * 2)
        le16(2); le16(16); ascii("data"); le32(pcm.size); data.write(pcm)
        return out.toByteArray()
    }

    private object MessagePack {
        fun str(v: String): ByteArray {
            val b = v.toByteArray(Charsets.UTF_8)
            val h = when {
                b.size < 32 -> byteArrayOf((0xa0 or b.size).toByte())
                b.size < 256 -> byteArrayOf(0xd9.toByte(), b.size.toByte())
                else -> byteArrayOf(0xda.toByte(), (b.size shr 8).toByte(), b.size.toByte())
            }
            return h + b
        }
        fun int(v: Int) = if (v < 128) byteArrayOf(v.toByte()) else byteArrayOf(0xcc.toByte(), v.toByte())
        fun bin(v: ByteArray): ByteArray {
            val h = when {
                v.size < 256 -> byteArrayOf(0xc4.toByte(), v.size.toByte())
                v.size < 65536 -> byteArrayOf(0xc5.toByte(), (v.size shr 8).toByte(), v.size.toByte())
                else -> byteArrayOf(0xc6.toByte(), (v.size shr 24).toByte(), (v.size shr 16).toByte(), (v.size shr 8).toByte(), v.size.toByte())
            }
            return h + v
        }
        fun array(vararg v: ByteArray) = byteArrayOf((0x90 or v.size).toByte()) + v.fold(ByteArray(0)) { a, b -> a + b }
        fun map(vararg v: Pair<String, ByteArray>) =
            byteArrayOf((0x80 or v.size).toByte()) + v.fold(ByteArray(0)) { a, p -> a + str(p.first) + p.second }
    }

    companion object {
        const val MAX_SECONDS = 120
        const val MODEL = "s3-pro-free"
    }
}
