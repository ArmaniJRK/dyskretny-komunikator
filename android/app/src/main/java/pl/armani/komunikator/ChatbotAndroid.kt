package pl.armani.komunikator

import org.json.JSONArray
import org.json.JSONObject
import pl.armani.komunikator.core.ChatMessage
import pl.armani.komunikator.core.ChatbotBackend
import pl.armani.komunikator.core.ChatbotProviderKind
import pl.armani.komunikator.core.UnavailableChatbotBackend
import java.net.HttpURLConnection
import java.net.URL

// Backend chatbota na Androida przez HttpURLConnection
// (ChatbotHttp.kt rdzenia jest wykluczony z aplikacji, bo
// java.net.http nie istnieje na Androidzie). Reguły rdzenia
// bez zmian: bot oznaczony, domyślnie wyłączony, rozmowa tylko
// z inicjatywy właściciela przez Chatbot.ask() z tokenem zgody
// na dokładnie tę treść, historia tylko tej rozmowy, bot nie
// pisze pierwszy i nie ma dostępu do książki ani innych rozmów.
//
// Dwa tryby jak na JVM: zewnętrzny zgodny z OpenAI (DeepSeek,
// klucz API właściciela, treść opuszcza urządzenie) albo lokalna
// Ollama (bez klucza, treść zostaje na urządzeniu/sieci lokalnej;
// http tylko do localhost — patrz network_security_config.xml).
// Klucz nigdy nie trafia do statusu, logów ani komunikatów błędów.

private const val CHATBOT_SYSTEM_PROMPT: String =
    "Jesteś chatbotem (botem, nie człowiekiem) w dyskretnym " +
        "komunikatorze. Odpowiadaj po polsku, krótko i pomocnie. " +
        "Nie udawaj człowieka ani znajomego użytkownika."

const val ANDROID_DEEPSEEK_ENDPOINT: String =
    "https://api.deepseek.com/chat/completions"
const val ANDROID_DEEPSEEK_MODEL: String = "deepseek-chat"
const val ANDROID_OLLAMA_ENDPOINT: String =
    "http://127.0.0.1:11434/api/chat"
const val ANDROID_OLLAMA_MODEL: String = "llama3.2"

/**
 * Backend HTTP chatbota (OpenAI-compatible albo Ollama — ten sam
 * kształt żądania/odpowiedzi message.content). Wołany wyłącznie
 * z Chatbot.ask() w wątku tła; sam niczego nie inicjuje.
 */
class HttpURLConnectionChatbotBackend(
    override val name: String,
    override val providerKind: ChatbotProviderKind,
    private val endpoint: String,
    private val model: String,
    apiKey: String? = null,
) : ChatbotBackend {
    // Prywatny i nigdy nie wypisywany (status/toString/błędy).
    private val apiKey: String? = apiKey?.trim()?.ifEmpty { null }

    override val available: Boolean
        get() = providerKind == ChatbotProviderKind.LOCAL ||
            apiKey != null

    override val unavailableReason: String?
        get() = if (available) {
            null
        } else {
            "chatbot niedostępny: brak klucza API — wpisz klucz " +
                "dostawcy $name w ustawieniach chatbota albo wybierz " +
                "lokalną Ollamę"
        }

    override fun complete(messages: List<ChatMessage>): String {
        if (!available) {
            throw IllegalStateException(
                unavailableReason ?: "Chatbot niedostępny: brak klucza API.",
            )
        }
        val body = requestJson(model, messages)
        val connection = try {
            (URL(endpoint).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 10_000
                readTimeout = 120_000
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
                apiKey?.let {
                    setRequestProperty("Authorization", "Bearer $it")
                }
            }
        } catch (error: Exception) {
            throw IllegalStateException(
                "Chatbot ($name): nieprawidłowy endpoint " +
                    "(${error.javaClass.simpleName}).",
            )
        }
        try {
            connection.outputStream.use { out ->
                out.write(body.toByteArray(Charsets.UTF_8))
            }
            val status = connection.responseCode
            if (status !in 200..299) {
                // Tylko kod statusu: ciało odpowiedzi nie trafia
                // do błędu ani logów (mogłoby zawierać szczegóły).
                throw IllegalStateException(
                    "Chatbot ($name): dostawca zwrócił HTTP $status. " +
                        "Sprawdź klucz API, model i endpoint.",
                )
            }
            val responseBody = connection.inputStream
                .bufferedReader(Charsets.UTF_8).use { it.readText() }
            return extractContent(responseBody)
                ?: throw IllegalStateException(
                    "Chatbot ($name): odpowiedź bez message.content.",
                )
        } catch (error: IllegalStateException) {
            throw error
        } catch (error: Exception) {
            // Bez szczegółów żądania: nagłówki z kluczem nie wyciekają.
            throw IllegalStateException(
                "Chatbot ($name): błąd połączenia z $endpoint " +
                    "(${error.javaClass.simpleName}). " +
                    "Sprawdź sieć/endpoint.",
            )
        } finally {
            connection.disconnect()
        }
    }

    private fun requestJson(model: String, messages: List<ChatMessage>): String {
        val all = listOf(ChatMessage("system", CHATBOT_SYSTEM_PROMPT)) + messages
        val items = JSONArray()
        for (message in all) {
            items.put(
                JSONObject()
                    .put("role", message.role)
                    .put("content", message.text),
            )
        }
        return JSONObject()
            .put("model", model)
            .put("messages", items)
            .put("stream", false)
            .toString()
    }

    private fun extractContent(body: String): String? = try {
        val json = JSONObject(body)

        // DeepSeek udostępnia API zgodne z OpenAI:
        // { "choices": [ { "message": { "content": "..." } } ] }.
        // Ollama zwraca natomiast { "message": { "content": "..." } }.
        val openAiContent = json.optJSONArray("choices")
            ?.optJSONObject(0)
            ?.optJSONObject("message")
            ?.opt("content")
        val ollamaContent = json.optJSONObject("message")?.opt("content")

        val content = openAiContent ?: ollamaContent
        when (content) {
            is String -> content.trim().ifEmpty { null }
            is org.json.JSONArray -> {
                // Nowsze endpointy OpenAI-compatible mogą zwracać
                // content jako listę bloków tekstowych.
                val parts = buildString {
                    for (i in 0 until content.length()) {
                        val part = content.optJSONObject(i) ?: continue
                        if (part.optString("type") == "text") {
                            append(part.optString("text"))
                        }
                    }
                }.trim()
                parts.ifEmpty { null }
            }
            else -> null
        }
    } catch (error: Exception) {
        null
    }

    /** Bez klucza: tylko nazwa, model i endpoint. */
    override fun toString(): String =
        "HttpURLConnectionChatbotBackend(name=$name, model=$model, " +
            "endpoint=$endpoint, available=$available)"
}

/**
 * Backend z ustawień aplikacji. Sama konfiguracja niczego nie
 * włącza — chatbot nadal jest domyślnie wyłączony do świadomego
 * `chatbot wlacz` właściciela. Bez klucza i bez trybu lokalnego:
 * backend niedostępny z jasnym powodem.
 */
fun chatbotBackendFromSettings(settings: AppSettings): ChatbotBackend =
    when {
        settings.chatbotLocal -> HttpURLConnectionChatbotBackend(
            name = "Ollama (lokalnie)",
            providerKind = ChatbotProviderKind.LOCAL,
            endpoint = settings.chatbotEndpoint.ifBlank {
                ANDROID_OLLAMA_ENDPOINT
            },
            model = settings.chatbotModel.ifBlank { ANDROID_OLLAMA_MODEL },
        )
        settings.chatbotApiKey.isNotBlank() ->
            HttpURLConnectionChatbotBackend(
                name = "DeepSeek",
                providerKind = ChatbotProviderKind.EXTERNAL,
                endpoint = settings.chatbotEndpoint.ifBlank {
                    ANDROID_DEEPSEEK_ENDPOINT
                },
                model = settings.chatbotModel.ifBlank {
                    ANDROID_DEEPSEEK_MODEL
                },
                apiKey = settings.chatbotApiKey,
            )
        else -> UnavailableChatbotBackend(
            unavailableReason = "chatbot niedostępny na Androidzie: " +
                "wpisz klucz API dostawcy albo wybierz lokalną " +
                "Ollamę w ustawieniach chatbota (backend HTTP jest " +
                "w aplikacji, ale bez konfiguracji nic nie wysyła)",
        )
    }
