package pl.armani.komunikator.core

// Kanały dostarczenia głosu po stronie odbiorcy: słuchawki/głośnik
// albo V2K. Odpowiednik voice_delivery.py i node/src/voice-delivery.js.
//
// Uczciwie: kod nie zawiera prawdziwego nadajnika V2K. Kanał `v2k`
// to interfejs pod przyszły zewnętrzny backend; bez niego router
// wraca na słuchawki (fallback). Odbiorca może kanał wyłączyć
// w każdej chwili — wyłączony kanał blokuje dostarczenie BEZ
// cichego fallbacku: wyciszenie to cisza.

const val CHANNEL_HEADPHONES: String = "headphones"
const val CHANNEL_V2K: String = "v2k"

fun normalizeChannelName(name: String?): String =
    when (name?.trim()?.lowercase()) {
        "headphones", "sluchawki", "słuchawki",
        "glosnik", "głośnik", "speaker" -> CHANNEL_HEADPHONES
        "v2k" -> CHANNEL_V2K
        else -> throw IllegalArgumentException(
            "Nieznany kanał głosu: ${name?.let { "\"$it\"" }} " +
                "(dostępne: sluchawki, v2k).",
        )
    }

/** Wynik dostarczenia: status delivered | fallback | blocked. */
data class DeliveryResult(
    val status: String,
    val channel: String,
    val reason: String? = null,
)

private fun blocked(channel: String, reason: String): DeliveryResult =
    DeliveryResult(status = "blocked", channel = channel, reason = reason)

// Wspólna bramka reguł: przełącznik odbiorcy, znajomy, akceptacja.
private fun gate(
    channel: String,
    enabled: Boolean,
    senderId: String?,
    canConnect: Boolean,
    audioAllowed: Boolean,
): DeliveryResult? {
    if (!enabled) {
        return blocked(channel, "kanał wyłączony/wyciszony przez odbiorcę")
    }
    if (!canConnect) {
        return blocked(
            channel,
            "$senderId nie jest aktywnym znajomym z książki adresowej",
        )
    }
    if (!audioAllowed) {
        return blocked(channel, "brak akceptacji połączenia przez odbiorcę")
    }
    return null
}

/**
 * Kanał dostarczenia głosu odbiorcy. [enabled] to przełącznik
 * odbiorcy: wyłączenie/wyciszenie w każdej chwili.
 */
interface VoiceDeliveryChannel {
    val name: String
    val available: Boolean
    var enabled: Boolean

    /**
     * Dostarcza ramkę PCM16, jeśli bramka reguł przepuści.
     * Niedostępny backend zgłasza wyjątek (router robi fallback).
     */
    fun deliverPcm(
        pcm: ByteArray,
        senderId: String? = null,
        canConnect: Boolean = false,
        audioAllowed: Boolean = false,
    ): DeliveryResult
}

// Wspólna implementacja bramki i licznika ramek (BaseChannel z Node).
abstract class BaseVoiceChannel : VoiceDeliveryChannel {
    override var enabled: Boolean = true

    var framesDelivered: Int = 0
        private set

    override val available: Boolean
        get() = true

    /** Właściwe dostarczenie ramki; może zgłosić wyjątek backendu. */
    protected abstract fun deliver(pcm: ByteArray)

    override fun deliverPcm(
        pcm: ByteArray,
        senderId: String?,
        canConnect: Boolean,
        audioAllowed: Boolean,
    ): DeliveryResult {
        gate(name, enabled, senderId, canConnect, audioAllowed)?.let { return it }
        deliver(pcm)
        framesDelivered += 1
        return DeliveryResult(status = "delivered", channel = name, reason = null)
    }
}

/** Słuchawki/głośnik: działający kanał odtwarzania audio (sink). */
class HeadphoneChannel(
    private val sink: ((ByteArray) -> Unit)? = null,
) : BaseVoiceChannel() {
    override val name: String = CHANNEL_HEADPHONES

    override fun deliver(pcm: ByteArray) {
        sink?.invoke(pcm)
    }
}

/**
 * Interfejs kanału V2K / podobnie działającego systemu.
 * Bez podłączonego backendu kanał jest niedostępny i router
 * wraca na słuchawki. Backend to funkcja (pcm) -> Unit, która
 * może zgłosić wyjątek, gdy dostarczenie się nie powiedzie.
 * Prototyp nie zawiera nadajnika V2K.
 */
class V2KChannel(
    private val backend: ((ByteArray) -> Unit)? = null,
) : BaseVoiceChannel() {
    override val name: String = CHANNEL_V2K

    override val available: Boolean
        get() = backend != null

    override fun deliver(pcm: ByteArray) {
        val activeBackend = backend ?: throw IllegalArgumentException(
            "brak podłączonego backendu V2K (prototyp nie zawiera nadajnika V2K)",
        )
        activeBackend(pcm)
    }
}

/**
 * Wybór kanału odbiorcy z fallbackiem na słuchawki, gdy wybrany
 * kanał jest niedostępny (brak backendu V2K). Wyłączony kanał
 * blokuje bez fallbacku — wyciszenie to cisza.
 */
class VoiceDeliveryRouter(
    preferred: String = CHANNEL_HEADPHONES,
    val headphones: HeadphoneChannel = HeadphoneChannel(),
    val v2k: V2KChannel = V2KChannel(),
) {
    var preferred: String = normalizeChannelName(preferred)
        private set

    fun select(name: String): String {
        preferred = normalizeChannelName(name)
        return preferred
    }

    fun setEnabled(name: String, enabled: Boolean) {
        channel(name).enabled = enabled
    }

    fun channel(name: String): VoiceDeliveryChannel =
        if (normalizeChannelName(name) == CHANNEL_V2K) v2k else headphones

    val preferredEnabled: Boolean
        get() = channel(preferred).enabled

    val preferredAvailable: Boolean
        get() = channel(preferred).available

    fun deliverPcm(
        pcm: ByteArray,
        senderId: String? = null,
        canConnect: Boolean = false,
        audioAllowed: Boolean = false,
    ): DeliveryResult {
        try {
            return channel(preferred).deliverPcm(pcm, senderId, canConnect, audioAllowed)
        } catch (error: Exception) {
            if (preferred == CHANNEL_HEADPHONES) {
                return blocked(CHANNEL_HEADPHONES, error.message ?: error.toString())
            }
            val fallback = try {
                headphones.deliverPcm(pcm, senderId, canConnect, audioAllowed)
            } catch (fallbackError: Exception) {
                return blocked(
                    CHANNEL_HEADPHONES,
                    fallbackError.message ?: fallbackError.toString(),
                )
            }
            if (fallback.status != "delivered") return fallback
            return DeliveryResult(
                status = "fallback",
                channel = CHANNEL_HEADPHONES,
                reason = "kanał $preferred niedostępny (${error.message}); " +
                    "użyto słuchawek/głośnika",
            )
        }
    }
}
