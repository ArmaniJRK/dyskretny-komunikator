package pl.armani.komunikator.core

// Profil głosu nadawcy i interfejs syntezatora TTS.
// Odpowiednik voice_clone.py na poziomie interfejsu i node/src/voice.js:
// synteza lokalnie u nadawcy jego własnym, sklonowanym głosem; próbka
// głosu nigdy nie leci do odbiorcy. Prawdziwa integracja z Fish Audio
// ani Piper NIE jest przeportowana (patrz README.md) — syntezator to
// interfejs, a FakeSynthesizer jest tylko atrapą do testów/demo.

/** Ustalony, sklonowany profil głosu użytkownika (immutable default). */
class SenderVoiceProfile(userId: String, displayName: String? = null) {
    val userId: String = userId.lowercase()
    val displayName: String =
        if (displayName.isNullOrEmpty()) this.userId else displayName

    val label: String
        get() = "$userId.voice"
}

/**
 * Interfejs syntezatora mowy głosem nadawcy.
 * [mode] to tryb zgłaszany przy dostarczeniu (np. "cloned_voice"
 * dla prawdziwego klonu). [synthesizePcm16] zwraca null, gdy synteza
 * jest niedostępna (brak profilu, brak klucza, błąd) — wtedy działa
 * fallback tekst/TTS systemowy.
 */
interface VoiceSynthesizer {
    val available: Boolean
    val mode: String
    fun synthesizePcm16(text: String, profile: SenderVoiceProfile?): ByteArray?
}

/** Brak syntezatora: zawsze fallback na tekst/TTS systemowy. */
class NoSynthesizer : VoiceSynthesizer {
    override val available: Boolean = false
    override val mode: String = "none"

    override fun synthesizePcm16(
        text: String,
        profile: SenderVoiceProfile?,
    ): ByteArray? = null
}

/**
 * Atrapa syntezatora do testów i demo: zwraca ciszę PCM16 o długości
 * zależnej od tekstu i zapisuje wywołania (tekst + etykieta profilu).
 * To NIE jest sklonowany głos ani prawdziwe TTS — mode mówi o tym wprost.
 */
class FakeSynthesizer : VoiceSynthesizer {
    val calls: MutableList<Pair<String, String?>> = mutableListOf()
    override val mode: String = "placeholder_voice"
    override val available: Boolean = true

    override fun synthesizePcm16(
        text: String,
        profile: SenderVoiceProfile?,
    ): ByteArray {
        calls.add(text to profile?.label)
        // 20 ms ciszy PCM16 na znak, maks. jedna sekunda — tylko kształt ramki.
        val bytes = minOf(32000, maxOf(640, text.length * 640))
        return ByteArray(bytes)
    }
}
