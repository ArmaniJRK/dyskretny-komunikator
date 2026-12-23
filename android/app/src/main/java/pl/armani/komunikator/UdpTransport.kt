package pl.armani.komunikator

import org.json.JSONObject
import pl.armani.komunikator.core.Transport
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.SecureRandom
import java.util.concurrent.atomic.AtomicInteger
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/** Odszyfrowany pakiet z przewodu (odpowiednik VoicePacket z Pythona). */
data class WirePacket(
    val senderId: String,
    val networkId: String,
    val kind: Int,
    val sequence: Int,
    val payload: ByteArray,
    val fromAddress: InetAddress,
    val fromPort: Int,
) {
    override fun equals(other: Any?): Boolean =
        other is WirePacket && senderId == other.senderId &&
            sequence == other.sequence && kind == other.kind &&
            payload.contentEquals(other.payload)

    override fun hashCode(): Int =
        31 * senderId.hashCode() + sequence
}

/**
 * Szyfrowanie pakietów zgodne z PacketCipher w communicator.py:
 * nagłówek V2K1 v4 (89 B, big-endian: magic, wersja, rodzaj,
 * id nadawcy 16 B, adres sieciowy 45 B, sesja 8 B, numer,
 * czas ms, długość payloadu), AES-256-GCM, klucz PBKDF2-HMAC-
 * SHA256 (600 000 iteracji, sól "dyskretny-komunikator-v1")
 * z sekretu pary, nonce 12 B, nagłówek jako AAD.
 *
 * Jawny nagłówek tylko podpowiada nadawcę (peek); tożsamość
 * dowodzi dopiero poprawne odszyfrowanie sekretem pary.
 */
object PacketCrypto {
    const val KIND_AUDIO: Int = 0
    const val KIND_CONTROL: Int = 1
    const val HEADER_BYTES: Int = 89
    private const val VERSION: Int = 4
    private const val NONCE_BYTES: Int = 12
    private const val TAG_BITS: Int = 128
    private const val KDF_ITERATIONS: Int = 600_000
    private val KDF_SALT = "dyskretny-komunikator-v1".toByteArray(Charsets.UTF_8)
    private val MAGIC = "V2K1".toByteArray(Charsets.US_ASCII)
    private val SENDER_ID_RE = Regex("""[a-z0-9][a-z0-9_-]{0,15}""")

    // Cache kluczy: PBKDF2 600k na telefonie trwa zauważalnie,
    // więc klucz liczymy raz na sekret pary (tylko w pamięci).
    private val keyCache = mutableMapOf<Int, SecretKeySpec>()

    @Synchronized
    fun deriveKey(passphrase: String): SecretKeySpec {
        val cacheKey = passphrase.hashCode()
        keyCache[cacheKey]?.let { return it }
        val spec = PBEKeySpec(
            passphrase.toCharArray(), KDF_SALT, KDF_ITERATIONS, 256,
        )
        val key = SecretKeySpec(
            SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
                .generateSecret(spec).encoded,
            "AES",
        )
        spec.clearPassword()
        keyCache[cacheKey] = key
        return key
    }

    /** (id nadawcy, adres sieciowy, rodzaj) z jawnego nagłówka. */
    fun peek(data: ByteArray, length: Int): Triple<String, String, Int>? {
        if (length < HEADER_BYTES) return null
        val buffer = ByteBuffer.wrap(data, 0, length)
            .order(ByteOrder.BIG_ENDIAN)
        val magic = ByteArray(4).also { buffer.get(it) }
        if (!magic.contentEquals(MAGIC)) return null
        if (buffer.get().toInt() != VERSION) return null
        val kind = buffer.get().toInt()
        if (kind != KIND_AUDIO && kind != KIND_CONTROL) return null
        val rawSender = ByteArray(16).also { buffer.get(it) }
        val rawNetwork = ByteArray(45).also { buffer.get(it) }
        val senderId = rawSender.decodeZeroPadded() ?: return null
        if (!SENDER_ID_RE.matches(senderId)) return null
        val networkId = rawNetwork.decodeZeroPadded() ?: return null
        return Triple(senderId, networkId, kind)
    }

    fun encrypt(
        passphrase: String,
        senderId: String,
        senderNetworkId: String,
        sessionId: ByteArray,
        sequence: Int,
        kind: Int,
        payload: ByteArray,
    ): ByteArray {
        val nonce = ByteArray(NONCE_BYTES).also { SecureRandom().nextBytes(it) }
        val payloadLength = NONCE_BYTES + payload.size + TAG_BITS / 8
        val header = ByteBuffer.allocate(HEADER_BYTES)
            .order(ByteOrder.BIG_ENDIAN)
        header.put(MAGIC)
        header.put(VERSION.toByte())
        header.put(kind.toByte())
        header.put(senderId.toByteArray(Charsets.US_ASCII).copyOf(16))
        header.put(senderNetworkId.toByteArray(Charsets.US_ASCII).copyOf(45))
        header.put(sessionId.copyOf(8))
        header.putInt(sequence)
        header.putLong(System.currentTimeMillis())
        // Długość payloadu to ostatnie 2 bajty nagłówka (H w Pythonie).
        header.putShort(payloadLength.toShort())
        val headerBytes = header.array()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.ENCRYPT_MODE, deriveKey(passphrase),
            GCMParameterSpec(TAG_BITS, nonce),
        )
        cipher.updateAAD(headerBytes)
        return headerBytes + nonce + cipher.doFinal(payload)
    }

    /** Odszyfrowanie; null przy złym sekrecie/uszkodzonym pakiecie. */
    fun decrypt(
        passphrase: String,
        data: ByteArray,
        length: Int,
        fromAddress: InetAddress,
        fromPort: Int,
    ): WirePacket? {
        val peeked = peek(data, length) ?: return null
        if (length < HEADER_BYTES + NONCE_BYTES + TAG_BITS / 8) return null
        val buffer = ByteBuffer.wrap(data, 0, length)
            .order(ByteOrder.BIG_ENDIAN)
        buffer.position(4 + 1 + 1 + 16 + 45 + 8)
        val sequence = buffer.int
        buffer.long // czas ms nadawcy (informacyjny)
        val payloadLength = buffer.short.toInt() and 0xFFFF
        if (payloadLength != length - HEADER_BYTES) return null
        val nonce = data.copyOfRange(HEADER_BYTES, HEADER_BYTES + NONCE_BYTES)
        val ciphertext = data.copyOfRange(HEADER_BYTES + NONCE_BYTES, length)
        val plain = try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE, deriveKey(passphrase),
                GCMParameterSpec(TAG_BITS, nonce),
            )
            cipher.updateAAD(data.copyOfRange(0, HEADER_BYTES))
            cipher.doFinal(ciphertext)
        } catch (error: Exception) {
            return null // zły sekret albo uszkodzony pakiet: cisza
        }
        return WirePacket(
            senderId = peeked.first,
            networkId = peeked.second,
            kind = peeked.third,
            sequence = sequence,
            payload = plain,
            fromAddress = fromAddress,
            fromPort = fromPort,
        )
    }

    private fun ByteArray.decodeZeroPadded(): String? {
        val end = indexOf(0).let { if (it < 0) size else it }
        return try {
            String(copyOf(end), Charsets.US_ASCII)
        } catch (error: Exception) {
            null
        }
    }
}

/**
 * Ochrona przed powtórkami w obrębie nadawcy (jak ReplayWindow
 * w Pythonie): duplikaty i bardzo stare numery są odrzucane.
 * Numeracja jest wspólna dla kontroli i audio (jeden licznik
 * nadawcy), więc okno jest per nadawca, nie per rodzaj.
 */
class ReplayGuard(private val window: Int = 128) {
    private var highest: Int = -1
    private val seen = mutableSetOf<Int>()

    @Synchronized
    fun accept(sequence: Int): Boolean {
        if (sequence < 0) return false
        if (sequence <= highest - window) return false
        if (sequence in seen) return false
        seen.add(sequence)
        if (sequence > highest) {
            highest = sequence
            seen.removeAll { it <= highest - window }
        }
        return true
    }

    @Synchronized
    fun reset() {
        highest = -1
        seen.clear()
    }
}

/**
 * Transport UDP jednej pary (ja <-> jeden znajomy), implementuje
 * interfejs Transport rdzenia Kotlin. Komunikaty kontrolne rdzenia
 * (mapy z callId) są tłumaczone na format przewodu Pythona
 * (type, call_id, from, to, ts + pola dodatkowe, np. RTT).
 * Ramki audio rdzenia (PCM) są kodowane Opusem/PCM z prefiksem
 * kodeka dopiero tutaj, przed szyfrowaniem.
 *
 * Wysyłka idzie na adres z konfiguracji znajomego, a po pierwszym
 * uwierzytelnionym (odszyfrowanym) pakiecie od niego — na adres
 * źródłowy tego pakietu (działa za NAT-em w sieci lokalnej).
 * Bramki zgody/akceptacji egzekwuje Session rdzenia przed
 * wywołaniem transportu; transport sam niczego nie inicjuje.
 */
class UdpTransport(
    private val selfId: String,
    private val selfNetworkId: () -> String,
    val peerId: String,
    private val endpoint: () -> FriendEndpoint,
    private val socket: () -> DatagramSocket?,
    private val opus: OpusCodecAndroid,
) : Transport {
    private val sequence = AtomicInteger(0)
    private val sessionId = ByteArray(8).also { SecureRandom().nextBytes(it) }

    @Volatile
    var learnedAddress: InetAddress? = null

    @Volatile
    var learnedPort: Int = 0

    override fun sendControl(message: Map<String, Any?>) {
        val type = message["type"]?.toString() ?: return
        if (type !in CONTROL_TYPES) return
        val json = JSONObject()
        json.put("type", type)
        json.put("call_id", message["callId"]?.toString() ?: "")
        json.put("from", selfId)
        json.put("to", peerId)
        json.put("ts", System.currentTimeMillis())
        // Wiadomość tekstowa wymaga msg_id (potwierdzenie text_ack
        // i deduplikacja u odbiorcy, jak w communicator.py).
        if (type == "text" && !message.containsKey("msg_id")) {
            json.put("msg_id", java.util.UUID.randomUUID().toString())
        }
        for ((key, value) in message) {
            if (key in setOf("type", "callId", "from", "to", "ts")) continue
            // RTT: mapy rdzenia (seq/op/count/enabled) -> format
            // przewodu Pythona (rtt_seq/rtt_op/rtt_count/rtt_enabled).
            val wireKey = when {
                type == "rtt" && key == "seq" -> "rtt_seq"
                type == "rtt" && key == "op" -> "rtt_op"
                type == "rtt" && key == "count" -> "rtt_count"
                type == "rtt_state" && key == "enabled" -> "rtt_enabled"
                else -> key
            }
            json.put(wireKey, value ?: JSONObject.NULL)
        }
        send(PacketCrypto.KIND_CONTROL, json.toString().toByteArray(Charsets.UTF_8))
    }

    override fun sendAudioFrame(pcm: ByteArray) {
        send(PacketCrypto.KIND_AUDIO, opus.encode(pcm))
    }

    /** Kontrola spoza Session (RTT), z tymi samymi regułami formatu. */
    fun sendControlExtra(type: String, callId: String, extra: Map<String, Any?>) {
        sendControl(
            linkedMapOf<String, Any?>("type" to type, "callId" to callId) + extra,
        )
    }

    private fun send(kind: Int, payload: ByteArray) {
        val config = endpoint()
        if (!config.configured) return
        val sock = socket() ?: return
        val packet = PacketCrypto.encrypt(
            passphrase = config.passphrase,
            senderId = selfId,
            senderNetworkId = selfNetworkId(),
            sessionId = sessionId,
            sequence = sequence.getAndIncrement(),
            kind = kind,
            payload = payload,
        )
        try {
            val address = learnedAddress
                ?: InetAddress.getByName(config.host)
            val port = if (learnedAddress != null) learnedPort else config.port
            sock.send(DatagramPacket(packet, packet.size, address, port))
        } catch (error: Exception) {
            // Brak sieci/adresu: pakiet ginie jak każdy UDP.
            // Stan połączenia pokazuje UI; transport nie ponawia sam.
        }
    }

    companion object {
        // Tylko komunikaty połączenia/wiadomości/RTT. Żadnych
        // zdalnych komend ustawień (jak CONTROL_TYPES w Pythonie).
        val CONTROL_TYPES: Set<String> = setOf(
            "invite", "ringing", "accept", "reject", "busy", "end",
            "message", "text", "text_ack", "rtt", "rtt_state",
        )
    }
}
