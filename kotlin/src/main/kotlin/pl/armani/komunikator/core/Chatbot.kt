package pl.armani.komunikator.core

// Chatbot (np. DeepSeek) jako wyraźnie oznaczony BOT w rdzeniu
// Kotlin — nie człowiek, nie znajomy, nie kontakt z książki.
//
// Zasady, egzekwowane w kodzie:
//   - id "chatbot", etykieta "Chatbot (bot, nie człowiek)";
//     chatbot NIE jest wpisem książki adresowej, nie ma relacji
//     friend i nie łączy się jak znajomy (canConnect zawsze false,
//     nie da się do niego zadzwonić — patrz Main.kt).
//   - Domyślnie WYŁĄCZONY. Włącza/wyłącza tylko lokalny
//     właściciel (enable()/disable() albo CLI `chatbot wlacz`);
//     nie ma zdalnej komendy włączenia, tak jak przy bramce zgody.
//   - Rozmowa tylko z inicjatywy użytkownika: jedyna droga do
//     backendu to ask() wywołane przez właściciela. Bot nigdy
//     nie pisze ani nie dzwoni pierwszy — nie ma poll(), callbacku
//     przychodzących ani timera; włączenie niczego nie wysyła.
//   - Brak dostępu do książki adresowej, lokalizacji i innych
//     rozmów: konstruktor dostaje tylko backend i zgodę nadawcy,
//     a do backendu idzie wyłącznie historia tej rozmowy z botem.
//   - Zgoda nadawcy (SenderConsent.kt): ask() wymaga jawnego
//     tokenu zgody (ChatbotConsent) na dokładnie tę treść do
//     odbiorcy "chatbot". Bez tokenu, z tokenem na inną treść
//     albo z tokenem już użytym — blokada, nic nie wychodzi.
//     Jedna jawna komenda CLI = jeden token na tę jedną treść.
//   - Historia tylko w pamięci sesji (nie zapisywana), czyszczona
//     przy disable(); limit pytania 1000 znaków jak wiadomość.
//   - Odpowiedź jest oznaczona jako chatbot (senderId/label/isBot),
//     a jej głos to system_tts — nigdy sklonowany głos użytkownika.
//   - Przy włączeniu właściciel dostaje ostrzeżenie: backend
//     zewnętrzny (np. DeepSeek) = treść opuszcza urządzenie do
//     zewnętrznego dostawcy; Ollama lokalnie = treść zostaje
//     na urządzeniu/sieci lokalnej.
//
// Backend jest interfejsem (ChatbotBackend): atrapa do testów
// (FakeChatbotBackend, bez sieci) jest tutaj, a prawdziwy HTTP
// (OpenAI-compatible/DeepSeek i Ollama) w ChatbotHttp.kt —
// osobny plik tylko dla JVM, bo java.net.http nie istnieje na
// Androidzie. UWAGA android/: ChatbotHttp.kt trzeba wykluczyć
// ze źródeł aplikacji tak samo jak XcapHttp.kt (sourceSets
// w android/app/build.gradle) i wstrzyknąć własny backend;
// sam Chatbot.kt jest czysty i działa też na Androidzie.
// Bez klucza API backend zewnętrzny jest niedostępny z jasnym
// powodem, a klucz nigdy nie trafia do statusu ani logów.

/** Id chatbota; celowo poza książką adresową. */
const val CHATBOT_ID: String = "chatbot"

/** Etykieta pokazywana przy każdej odpowiedzi bota. */
const val CHATBOT_LABEL: String = "Chatbot (bot, nie człowiek)"

/** Limit pytania do chatbota, jak wiadomość tekstowa (1000). */
const val MAX_CHATBOT_CHARS: Int = 1000

/** Tryb głosu odpowiedzi bota: systemowy TTS, nie klon użytkownika. */
const val CHATBOT_VOICE_MODE: String = "system_tts"

/** Czy backend działa u zewnętrznego dostawcy, czy lokalnie. */
enum class ChatbotProviderKind(val wireName: String, val labelPl: String) {
    /** Zewnętrzny dostawca (np. DeepSeek): treść opuszcza urządzenie. */
    EXTERNAL("external", "zewnętrzny dostawca"),

    /** Lokalnie (np. Ollama): treść zostaje na urządzeniu/sieci lokalnej. */
    LOCAL("local", "lokalnie"),
}

/** Jedna wiadomość historii rozmowy z botem (rola user/assistant). */
data class ChatMessage(val role: String, val text: String)

/**
 * Backend chatbota. [complete] dostaje historię tej rozmowy
 * (ostatnia wiadomość to bieżące pytanie użytkownika) i zwraca
 * odpowiedź bota. Backend nie dostaje książki, lokalizacji ani
 * innych rozmów i nie ma jak zainicjować rozmowy sam.
 */
interface ChatbotBackend {
    /** Nazwa backendu do statusu, np. "DeepSeek" albo "Ollama". */
    val name: String

    /** Zewnętrzny dostawca czy lokalnie (do ostrzeżenia przy włączeniu). */
    val providerKind: ChatbotProviderKind

    /** Czy backend da się użyć (np. jest klucz API). */
    val available: Boolean

    /** Jasny powód niedostępności (bez klucza API), albo null. */
    val unavailableReason: String?

    /** Odpowiedź na historię; wołane tylko z Chatbot.ask(). */
    fun complete(messages: List<ChatMessage>): String
}

/**
 * Backend niedostępny, np. brak klucza API albo brak konfiguracji.
 * Powód jest jawny dla właściciela; nic nie wychodzi do sieci.
 */
class UnavailableChatbotBackend(
    override val unavailableReason: String =
        "chatbot niedostępny: brak skonfigurowanego backendu " +
            "(ustaw DEEPSEEK_API_KEY albo lokalną Ollamę)",
    override val name: String = "brak backendu",
    override val providerKind: ChatbotProviderKind =
        ChatbotProviderKind.EXTERNAL,
) : ChatbotBackend {
    override val available: Boolean = false

    override fun complete(messages: List<ChatMessage>): String {
        throw IllegalStateException(unavailableReason)
    }
}

/**
 * Atrapa backendu do testów i demo: bez sieci, odpowiada echem
 * ostatniego pytania. Liczy wywołania, żeby test mógł sprawdzić,
 * że bot nie pisze pierwszy (zero wywołań przed ask()).
 */
class FakeChatbotBackend(
    override val providerKind: ChatbotProviderKind =
        ChatbotProviderKind.LOCAL,
    private val replyPrefix: String = "Odpowiedź atrapy chatbota: ",
) : ChatbotBackend {
    override val name: String = "atrapa (testy, bez sieci)"
    override val available: Boolean = true
    override val unavailableReason: String? = null

    /** Ile razy backend był wołany; przed ask() ma być 0. */
    var calls: Int = 0
        private set

    /** Historia z ostatniego wywołania (kopia), do testów izolacji. */
    var lastMessages: List<ChatMessage> = emptyList()
        private set

    override fun complete(messages: List<ChatMessage>): String {
        calls += 1
        lastMessages = messages.toList()
        val question = messages.lastOrNull { it.role == "user" }?.text.orEmpty()
        return replyPrefix + question
    }
}

/**
 * Jawny token zgody nadawcy na dokładnie jedną treść do odbiorcy
 * "chatbot". Wydaje go Chatbot.consentFor() z jawnej komendy
 * właściciela; jest jednorazowy (ExplicitPermit z SenderConsent).
 */
class ChatbotConsent internal constructor(
    val recipientId: String,
    val text: String,
    internal val permit: ExplicitPermit,
)

/** Odpowiedź chatbota, zawsze oznaczona jako bot. */
data class ChatbotReply(
    val senderId: String = CHATBOT_ID,
    val senderLabel: String = CHATBOT_LABEL,
    val text: String,
    /** Zawsze true: to bot, nie człowiek ani znajomy. */
    val isBot: Boolean = true,
    /** Głos odpowiedzi: system_tts, nigdy klon głosu użytkownika. */
    val voiceMode: String = CHATBOT_VOICE_MODE,
) {
    /** Tekst z etykietą bota, np. do CLI: "[Chatbot (bot, ...)] ...". */
    fun displayText(): String = "[$senderLabel] $text"
}

/** Walidacja pytania do chatbota: niepuste, maks. 1000 znaków. */
fun validateChatbotText(text: String?): String {
    val cleaned = text?.trim().orEmpty()
    if (cleaned.isEmpty()) {
        throw IllegalArgumentException("Puste pytanie do chatbota: brak tekstu.")
    }
    if (cleaned.codePointCount(0, cleaned.length) > MAX_CHATBOT_CHARS) {
        throw IllegalArgumentException(
            "Pytanie do chatbota za długie (maks. $MAX_CHATBOT_CHARS znaków).",
        )
    }
    return cleaned
}

/**
 * Chatbot lokalnego właściciela: domyślnie wyłączony, rozmowa
 * tylko przez ask() z tokenem zgody na dokładnie tę treść.
 *
 * @param backend backend (atrapa/DeepSeek/Ollama); bez niego
 *   chatbot jest niedostępny z jasnym powodem.
 * @param consent bramka zgody nadawcy; tokeny zgody na pytania
 *   są jednorazowe i nie włączają żadnych kanałów w tle.
 */
class Chatbot(
    val backend: ChatbotBackend = UnavailableChatbotBackend(),
    private val consent: SenderConsent = SenderConsent(),
) {
    val id: String = CHATBOT_ID
    val label: String = CHATBOT_LABEL

    /** Zawsze true: bot, nie człowiek. */
    val isBot: Boolean = true

    /** Zawsze false: chatbot nie jest znajomym z książki. */
    val isFriend: Boolean = false

    /** Zawsze false: do chatbota nie da się zadzwonić jak do znajomego. */
    val canConnect: Boolean = false

    /** Czy właściciel świadomie włączył chatbota (domyślnie nie). */
    var enabled: Boolean = false
        private set

    private val _history = mutableListOf<ChatMessage>()

    /** Historia tylko tej rozmowy, tylko w pamięci sesji (kopia). */
    val history: List<ChatMessage>
        get() = _history.toList()

    /** Ostrzeżenie przy włączeniu: zewnętrzny dostawca vs lokalnie. */
    fun warningText(): String = when (backend.providerKind) {
        ChatbotProviderKind.EXTERNAL ->
            "Uwaga: backend ${backend.name} to zewnętrzny dostawca — " +
                "treść pytań i historii tej rozmowy opuszcza urządzenie " +
                "i trafia do dostawcy. Nie wysyłaj mu danych, których " +
                "nie chcesz mu pokazać. Alternatywa: Ollama lokalnie."
        ChatbotProviderKind.LOCAL ->
            "Backend ${backend.name} działa lokalnie (np. Ollama): " +
                "treść pytań nie opuszcza urządzenia/sieci lokalnej."
    }

    /**
     * Włączenie tylko przez lokalnego właściciela. Zwraca
     * ostrzeżenie o dostawcy. Samo włączenie niczego nie wysyła
     * (bot nie pisze pierwszy). Backend niedostępny (np. brak
     * klucza API) = wyjątek z jasnym powodem i chatbot zostaje
     * wyłączony.
     */
    fun enable(): String {
        if (!backend.available) {
            throw IllegalStateException(
                backend.unavailableReason
                    ?: "Chatbot niedostępny: backend ${backend.name}.",
            )
        }
        enabled = true
        return warningText()
    }

    /** Wyłączenie przez właściciela; czyści historię rozmowy. */
    fun disable() {
        enabled = false
        _history.clear()
    }

    /**
     * Token zgody z jawnej komendy właściciela na dokładnie tę
     * treść do odbiorcy "chatbot". Jedna komenda = jeden token.
     */
    fun consentFor(text: String?): ChatbotConsent {
        val cleaned = validateChatbotText(text)
        return ChatbotConsent(
            recipientId = CHATBOT_ID,
            text = cleaned,
            permit = consent.issueExplicitPermit("wiadomosc do chatbota"),
        )
    }

    /**
     * Pytanie do chatbota z inicjatywy użytkownika. Wymaga
     * włączonego chatbota i tokenu zgody na dokładnie tę treść
     * do "chatbot"; bez tokenu albo z tokenem na inną treść /
     * już użytym rzuca SenderConsentDenied i nic nie wychodzi.
     * Historia rośnie tylko po udanej odpowiedzi.
     */
    fun ask(text: String?, token: ChatbotConsent? = null): ChatbotReply {
        if (!enabled) {
            throw IllegalStateException(
                "Chatbot jest wyłączony (domyślnie). Włącz świadomie: " +
                    "chatbot wlacz. Nic nie wysłano.",
            )
        }
        if (!backend.available) {
            throw IllegalStateException(
                backend.unavailableReason
                    ?: "Chatbot niedostępny: backend ${backend.name}.",
            )
        }
        val cleaned = validateChatbotText(text)
        if (token == null) {
            throw SenderConsentDenied(
                "Brak zgody nadawcy: pytanie do chatbota wymaga jawnego " +
                    "tokenu zgody na dokładnie tę treść do odbiorcy " +
                    "\"$CHATBOT_ID\". Nic nie wysłano.",
            )
        }
        if (token.recipientId != CHATBOT_ID || token.text != cleaned) {
            throw SenderConsentDenied(
                "Token zgody nie pasuje do tej treści/odbiorcy " +
                    "\"$CHATBOT_ID\": jedna jawna komenda = zgoda na " +
                    "dokładnie tę treść. Nic nie wysłano.",
            )
        }
        // Jednorazowy: drugie użycie tego samego tokenu blokuje.
        consent.requirePermit(token.permit)

        val messages = _history + ChatMessage(role = "user", text = cleaned)
        val answer = backend.complete(messages).trim()
        if (answer.isEmpty()) {
            throw IllegalStateException(
                "Chatbot (${backend.name}) zwrócił pustą odpowiedź.",
            )
        }
        _history.add(ChatMessage(role = "user", text = cleaned))
        _history.add(ChatMessage(role = "assistant", text = answer))
        return ChatbotReply(text = answer)
    }

    /** Stan chatbota po polsku, np. do CLI `chatbot status`. Bez klucza. */
    fun statusText(): String {
        val state = if (enabled) "włączony" else "wyłączony (domyślnie)"
        val availability = if (backend.available) {
            "backend dostępny"
        } else {
            "backend niedostępny: " +
                (backend.unavailableReason ?: "brak powodu")
        }
        return "$CHATBOT_LABEL: $state; backend: ${backend.name} " +
            "(${backend.providerKind.labelPl}), $availability; " +
            "historia: ${_history.size} wiadomości (tylko sesja, " +
            "czyszczona przy wyłączeniu). Bot nie pisze pierwszy, " +
            "nie jest znajomym i nie ma dostępu do książki ani " +
            "innych rozmów; odpowiedź głosem systemowym (system_tts)."
    }
}
