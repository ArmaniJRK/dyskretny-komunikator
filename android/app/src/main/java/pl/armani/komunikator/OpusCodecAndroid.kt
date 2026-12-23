package pl.armani.komunikator

import android.media.MediaCodec
import android.media.MediaFormat
import android.os.Build
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Kodek Opus przez MediaCodec (audio/opus, Android API 29+).
 *
 * Format ramki na przewodzie jest zgodny z opus_codec.py:
 * 1 bajt prefiksu kodeka (0 = PCM16, 1 = Opus) + dane.
 * Pakiet Opus to surowy pakiet Opus (jak z libopus/opuslib
 * w Pythonie): 20 ms, 16 kHz mono, ok. 24 kbit/s.
 * Gdy kodek jest niedostępny (API < 29, brak enkodera,
 * błąd MediaCodec) albo właściciel wyłączy Opus, ramki lecą
 * jako PCM z prefiksem 0 — odbiorca rozpoznaje po prefiksie,
 * więc strony mogą mieć różne ustawienia.
 *
 * Nieprzetestowane na urządzeniu: csd-0/1/2 dekodera i opóźnienie
 * enkodera MediaCodec mogą wymagać korekty na realnym telefonie.
 */
class OpusCodecAndroid(private val preferOpus: () -> Boolean) {

    private var encoder: MediaCodec? = null
    private var decoder: MediaCodec? = null
    private var encoderFailed = false
    private var decoderFailed = false

    /** Czy enkoder Opus da się utworzyć na tym urządzeniu. */
    val opusAvailable: Boolean
        get() = Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q &&
            !encoderFailed

    /** PCM16 640 B -> payload z prefiksem kodeka (Opus albo PCM). */
    @Synchronized
    fun encode(pcm: ByteArray): ByteArray {
        if (!preferOpus() || pcm.size != PCM_FRAME_BYTES ||
            Build.VERSION.SDK_INT < Build.VERSION_CODES.Q || encoderFailed
        ) {
            return byteArrayOf(CODEC_PCM) + pcm
        }
        return try {
            val codec = encoder ?: createEncoder().also { encoder = it }
            val packet = runCodec(codec, pcm, isEncoder = true)
            if (packet == null || packet.isEmpty()) {
                byteArrayOf(CODEC_PCM) + pcm
            } else {
                byteArrayOf(CODEC_OPUS) + packet
            }
        } catch (error: Exception) {
            encoderFailed = true
            releaseEncoder()
            byteArrayOf(CODEC_PCM) + pcm
        }
    }

    /** Payload z prefiksem kodeka -> PCM16 (640 B albo krótszy). */
    @Synchronized
    fun decode(payload: ByteArray): ByteArray {
        if (payload.isEmpty()) return payload
        val codecByte = payload[0]
        val data = payload.copyOfRange(1, payload.size)
        return when (codecByte) {
            CODEC_PCM -> data
            CODEC_OPUS -> {
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q ||
                    decoderFailed
                ) {
                    // Bez dekodera nie odtwarzamy śmieci: cisza ramki.
                    ByteArray(PCM_FRAME_BYTES)
                } else try {
                    val codec = decoder ?: createDecoder().also { decoder = it }
                    runCodec(codec, data, isEncoder = false)
                        ?: ByteArray(PCM_FRAME_BYTES)
                } catch (error: Exception) {
                    decoderFailed = true
                    releaseDecoder()
                    ByteArray(PCM_FRAME_BYTES)
                }
            }
            // Payload bez prefiksu (stary szkielet): traktuj jak PCM.
            else -> payload
        }
    }

    @Synchronized
    fun release() {
        releaseEncoder()
        releaseDecoder()
    }

    private fun releaseEncoder() {
        try {
            encoder?.stop()
        } catch (ignored: Exception) {
        }
        try {
            encoder?.release()
        } catch (ignored: Exception) {
        }
        encoder = null
    }

    private fun releaseDecoder() {
        try {
            decoder?.stop()
        } catch (ignored: Exception) {
        }
        try {
            decoder?.release()
        } catch (ignored: Exception) {
        }
        decoder = null
    }

    private fun opusFormat(): MediaFormat =
        MediaFormat.createAudioFormat(MIME_OPUS, SAMPLE_RATE, 1).apply {
            setInteger(MediaFormat.KEY_BIT_RATE, BITRATE)
            setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, PCM_FRAME_BYTES * 2)
        }

    private fun createEncoder(): MediaCodec {
        val codec = MediaCodec.createEncoderByType(MIME_OPUS)
        codec.configure(opusFormat(), null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        codec.start()
        return codec
    }

    private fun createDecoder(): MediaCodec {
        val format = opusFormat().apply {
            // csd-0: nagłówek OpusHead (RFC 7845), csd-1: pre-skip
            // w ns (LE int64), csd-2: seek pre-roll w ns (LE int64).
            // Pre-skip 312 próbek przy 48 kHz to typowe opóźnienie
            // enkodera; przy 16 kHz MediaCodec i tak resampluje.
            setByteBuffer("csd-0", ByteBuffer.wrap(opusHead()))
            setByteBuffer("csd-1", leLong(PRE_SKIP_NS))
            setByteBuffer("csd-2", leLong(SEEK_PRE_ROLL_NS))
        }
        val codec = MediaCodec.createDecoderByType(MIME_OPUS)
        codec.configure(format, null, null, 0)
        codec.start()
        return codec
    }

    private fun opusHead(): ByteArray {
        val buffer = ByteBuffer.allocate(19).order(ByteOrder.LITTLE_ENDIAN)
        buffer.put("OpusHead".toByteArray(Charsets.US_ASCII))
        buffer.put(1) // wersja
        buffer.put(1) // kanały: mono
        buffer.putShort(PRE_SKIP_SAMPLES.toShort())
        buffer.putInt(SAMPLE_RATE)
        buffer.putShort(0) // gain
        buffer.put(0) // mapping family 0 (mono/stereo)
        return buffer.array()
    }

    private fun leLong(value: Long): ByteBuffer =
        ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN)
            .putLong(value).apply { flip() }

    /**
     * Jedna ramka przez kodek w trybie synchronicznym. Enkoder
     * MediaCodec może oddać wyjście z opóźnieniem (buforowanie),
     * więc przy pustym wyniku zwracamy null i wywołujący leci
     * fallbackiem PCM dla tej ramki; kolejne ramki zwykle już
     * wychodzą na bieżąco. Dekoder: brak wyjścia = cisza.
     */
    private fun runCodec(
        codec: MediaCodec,
        input: ByteArray,
        isEncoder: Boolean,
    ): ByteArray? {
        val inputIndex = codec.dequeueInputBuffer(TIMEOUT_US)
        if (inputIndex < 0) return null
        val inputBuffer = codec.getInputBuffer(inputIndex) ?: return null
        inputBuffer.clear()
        inputBuffer.put(input)
        val ptsUs = System.nanoTime() / 1_000
        codec.queueInputBuffer(inputIndex, 0, input.size, ptsUs, 0)
        val info = MediaCodec.BufferInfo()
        // Enkoder może potrzebować chwili; dekoder odpowiada od razu.
        var outputIndex = codec.dequeueOutputBuffer(info, TIMEOUT_US)
        var attempts = 0
        while (outputIndex >= 0) {
            val output = codec.getOutputBuffer(outputIndex)
            val isConfig = info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0
            if (!isConfig && output != null && info.size > 0) {
                val bytes = ByteArray(info.size)
                output.position(info.offset)
                output.limit(info.offset + info.size)
                output.get(bytes)
                codec.releaseOutputBuffer(outputIndex, false)
                return bytes
            }
            codec.releaseOutputBuffer(outputIndex, false)
            attempts += 1
            if (attempts > 4) break
            outputIndex = codec.dequeueOutputBuffer(info, 0)
        }
        return null
    }

    companion object {
        const val SAMPLE_RATE: Int = 16_000
        const val PCM_FRAME_BYTES: Int = 640 // 20 ms PCM16 mono 16 kHz
        const val BITRATE: Int = 24_000
        const val CODEC_PCM: Byte = 0
        const val CODEC_OPUS: Byte = 1
        private const val MIME_OPUS: String = "audio/opus"
        private const val TIMEOUT_US: Long = 10_000
        private const val PRE_SKIP_SAMPLES: Int = 312
        private const val PRE_SKIP_NS: Long = 6_500_000 // 312/48000 s
        private const val SEEK_PRE_ROLL_NS: Long = 80_000_000
    }
}
