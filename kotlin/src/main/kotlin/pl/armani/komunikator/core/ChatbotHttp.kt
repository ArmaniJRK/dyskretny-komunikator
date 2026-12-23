package pl.armani.komunikator.core

// Backend HTTP chatbota tylko dla JVM (desktop/testy/CLI demo).
// Osobny plik, bo java.net.http NIE istnieje na Androidzie:
// aplikacja android/ musi wykluczyć ChatbotHttp.kt ze źródeł
// tak samo jak XcapHttp.kt (sourceSets w android/app/build.gradle)
// i wstrzyknąć własny ChatbotBackend (np. HttpURLConnection/OkHttp).
// Sam Chatbot.kt (reguły, zgoda, historia) jest czysty i działa
// też na Androidzie; ten plik to tylko transport do dostawcy.
//
// Backend zgodny z OpenAI (DeepSeek): DEEPSEEK_API_KEY z env,
// model deepseek-chat, endpoint konfigurowalny. Bez klucza
// backend jest niedostępny z jasnym powodem, a klucz nigdy nie
// trafia do logów, statusu, toString ani komunikatów błędów
// (błąd HTTP pokazuje tylko kod statusu, bez ciała odpowiedzi).
// Alternatywa lokalna: Ollama (bez klucza, treść nie opuszcza
// urządzenia/sieci lokalnej).
//
// Wywoływane wyłącznie z Chatbot.ask(), czyli po jawnym pytaniu
// właściciela z tokenem zgody — nigdy w tle ani z inicjatywy bota.

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.nio.charset.StandardCharsets

/** Domyślny endpoint DeepSeek zgodny z OpenAI. */
const val DEEPSEEK_DEFAULT_ENDPOINT: String =
    "https://api.deepseek.com/chat/completions"

/** Domyślny model DeepSeek. */
const val DEEPSEEK_DEFAULT_MODEL: String = "deepseek-chat"

/** Domyślny endpoint lokalnej Ollamy. */
const val OLLAMA_DEFAULT_ENDPOINT: String = "http://localhost:11434/api/chat"

/** Domyślny model Ollamy (właściciel może ustawić OLLAMA_MODEL). */
const val OLLAMA_DEFAULT_MODEL: String = "llama3.2"

// Prompt systemowy: bot ma się przedstawiać jako bot, nie człowiek.
private const val CHATBOT_SYSTEM_PROMPT: String =
    "Jesteś chatbotem (botem, nie człowiekiem) w dyskretnym " +
        "komunikatorze. Odpowiadaj po polsku, krótko i pomocnie. " +
        "Nie udawaj człowieka ani znajomego użytkownika."

// Transport wstrzykiwany do testów: (url, nagłówki, ciało JSON) ->
// (status HTTP, ciało odpowiedzi). Bez niego leci prawdziwy HTTP.
private typealias ChatbotHttpTransport =
    (url: String, headers: Map<String, String>, body: String) -> Pair<Int, String>

private fun realHttpTransport(timeoutSeconds: Long): ChatbotHttpTransport = { url, headers, body ->
    val conn = (URL(url).openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        connectTimeout = 10_000
        readTimeout = (timeoutSeconds * 1000).toInt()
        doOutput = true
        setRequestProperty("Content-Type", "application/json")
        for ((n, v) in headers) setRequestProperty(n, v)
    }
    OutputStreamWriter(conn.outputStream, StandardCharsets.UTF_8).use { it.write(body) }
    val status = conn.responseCode
    val stream = if (status in 200..299) conn.inputStream else conn.errorStream
    val text = if (stream != null) BufferedReader(InputStreamReader(stream, StandardCharsets.UTF_8)).use { it.readText() } else ""
    conn.disconnect()
    status to text
}

/** Escapowanie stringa do JSON (zero zależności, bez parsera JSON). */
private fun jsonEscape(value: String): String {
    val out = StringBuilder()
    for (ch in value) {
        when (ch) {
            '"' -> out.append("\\\"")
            '\\' -> out.append("\\\\")
            '\n' -> out.append("\\n")
            '\r' -> out.append("\\r")
            '\t' -> out.append("\\t")
            '\b' -> out.append("\\b")
            '\u000C' -> out.append("\\f")
            else -> if (ch.code < 0x20) {
                out.append("\\u%04x".format(ch.code))
            } else {
                out.append(ch)
            }
        }
    }
    return out.toString()
}

private fun chatRequestJson(model: String, messages: List<ChatMessage>): String {
    val all = listOf(ChatMessage("system", CHATBOT_SYSTEM_PROMPT)) + messages
    val items = all.joinToString(",") { message ->
        "{\"role\":\"${jsonEscape(message.role)}\"," +
            "\"content\":\"${jsonEscape(message.text)}\"}"
    }
    return "{\"model\":\"${jsonEscape(model)}\"," +
        "\"messages\":[$items],\"stream\":false}"
}

/**
 * Wyciąga message.content z odpowiedzi OpenAI/Ollama bez parsera
 * JSON: szuka "message", a po nim pierwszego "content" i odczytuje
 * string z escapami JSON (w tym \uXXXX). Null, gdy brak pola.
 */
private fun extractMessageContent(body: String): String? {
    val messageAt = body.indexOf("\"message\"")
    val searchFrom = if (messageAt >= 0) messageAt else 0
    val contentAt = body.indexOf("\"content\"", searchFrom)
    if (contentAt < 0) return null
    var i = body.indexOf(':', contentAt)
    if (i < 0) return null
    i += 1
    while (i < body.length && body[i].isWhitespace()) i += 1
    if (i >= body.length || body[i] != '"') return null
    i += 1
    val out = StringBuilder()
    while (i < body.length) {
        val ch = body[i]
        when {
            ch == '"' -> return out.toString()
            ch == '\\' && i + 1 < body.length -> {
                when (val esc = body[i + 1]) {
                    'n' -> out.append('\n')
                    'r' -> out.append('\r')
                    't' -> out.append('\t')
                    'b' -> out.append('\b')
                    'f' -> out.append('\u000C')
                    'u' -> {
                        val hex = body.substring(
                            i + 2, minOf(i + 6, body.length),
                        )
                        val code = hex.toIntOrNull(16)
                        if (code != null && hex.length == 4) {
                            out.append(code.toChar())
                            i += 4
                        } else {
                            out.append('u')
                        }
                    }
                    else -> out.append(esc)
                }
                i += 2
            }
            else -> {
                out.append(ch)
                i += 1
            }
        }
    }
    return null
}

private fun completeViaHttp(
    backendName: String,
    endpoint: String,
    model: String,
    headers: Map<String, String>,
    messages: List<ChatMessage>,
    transport: ChatbotHttpTransport,
): String {
    val (status, body) = try {
        transport(endpoint, headers, chatRequestJson(model, messages))
    } catch (error: Exception) {
        // Bez szczegółów żądania: nagłówki z kluczem nie mogą wyciec.
        throw IllegalStateException(
            "Chatbot ($backendName): błąd połączenia z $endpoint " +
                "(${error.javaClass.simpleName}). Sprawdź sieć/endpoint.",
        )
    }
    if (status !in 200..299) {
        // Tylko kod statusu: ciało odpowiedzi nie trafia do błędu/logów.
        throw IllegalStateException(
            "Chatbot ($backendName): dostawca zwrócił HTTP $status. " +
                "Sprawdź klucz API, model i endpoint.",
        )
    }
    return extractMessageContent(body)
        ?: throw IllegalStateException(
            "Chatbot ($backendName): odpowiedź bez message.content.",
        )
}

/**
 * Backend zgodny z OpenAI (DeepSeek i podobne). Klucz tylko
 * z env/konstruktora właściciela, nigdy w statusie/logach/błędach.
 * Bez klucza: available=false i jasny powód z nazwą zmiennej env.
 */
class OpenAiCompatibleChatbotBackend(
    override val name: String = "DeepSeek",
    val endpoint: String = DEEPSEEK_DEFAULT_ENDPOINT,
    val model: String = DEEPSEEK_DEFAULT_MODEL,
    apiKey: String? = null,
    private val apiKeyEnv: String = "DEEPSEEK_API_KEY",
    private val transport: ChatbotHttpTransport? = null,
    private val timeoutSeconds: Long = 60,
) : ChatbotBackend {
    // Prywatny i nigdy nie wypisywany (status/toString/błędy).
    private val apiKey: String? = apiKey?.trim()?.ifEmpty { null }

    override val providerKind: ChatbotProviderKind =
        ChatbotProviderKind.EXTERNAL

    override val available: Boolean
        get() = apiKey != null

    override val unavailableReason: String?
        get() = if (available) {
            null
        } else {
            "chatbot niedostępny: brak klucza API — ustaw zmienną " +
                "środowiskową $apiKeyEnv (klucz dostawcy $name) " +
                "albo użyj lokalnej Ollamy"
        }

    override fun complete(messages: List<ChatMessage>): String {
        val key = apiKey ?: throw IllegalStateException(
            unavailableReason ?: "Chatbot niedostępny: brak klucza API.",
        )
        return completeViaHttp(
            backendName = name,
            endpoint = endpoint,
            model = model,
            headers = mapOf("Authorization" to "Bearer $key"),
            messages = messages,
            transport = transport ?: realHttpTransport(timeoutSeconds),
        )
    }

    /** Bez klucza: tylko nazwa, model i endpoint. */
    override fun toString(): String =
        "OpenAiCompatibleChatbotBackend(name=$name, model=$model, " +
            "endpoint=$endpoint, available=$available)"
}

/**
 * Lokalny backend Ollama: bez klucza API, treść zostaje na
 * urządzeniu/sieci lokalnej. Dostępny, gdy właściciel ma
 * uruchomioną Ollamę z modelem; brak serwera wyjdzie jako błąd
 * połączenia przy pierwszym pytaniu, nie po cichu.
 */
class OllamaChatbotBackend(
    val endpoint: String = OLLAMA_DEFAULT_ENDPOINT,
    val model: String = OLLAMA_DEFAULT_MODEL,
    private val transport: ChatbotHttpTransport? = null,
    private val timeoutSeconds: Long = 120,
) : ChatbotBackend {
    override val name: String = "Ollama (lokalnie, model $model)"
    override val providerKind: ChatbotProviderKind =
        ChatbotProviderKind.LOCAL
    override val available: Boolean = true
    override val unavailableReason: String? = null

    override fun complete(messages: List<ChatMessage>): String =
        completeViaHttp(
            backendName = name,
            endpoint = endpoint,
            model = model,
            headers = emptyMap(),
            messages = messages,
            transport = transport ?: realHttpTransport(timeoutSeconds),
        )

    override fun toString(): String =
        "OllamaChatbotBackend(model=$model, endpoint=$endpoint)"
}

/**
 * Backend DeepSeek z env właściciela: DEEPSEEK_API_KEY (wymagany
 * do dostępności), opcjonalnie DEEPSEEK_API_URL (endpoint) i
 * DEEPSEEK_MODEL. Bez klucza backend jest niedostępny z powodem.
 */
fun deepSeekBackendFromEnv(
    environ: Map<String, String> = System.getenv(),
): OpenAiCompatibleChatbotBackend = OpenAiCompatibleChatbotBackend(
    name = "DeepSeek",
    endpoint = environ["DEEPSEEK_API_URL"]?.trim()?.ifEmpty { null }
        ?: DEEPSEEK_DEFAULT_ENDPOINT,
    model = environ["DEEPSEEK_MODEL"]?.trim()?.ifEmpty { null }
        ?: DEEPSEEK_DEFAULT_MODEL,
    apiKey = environ["DEEPSEEK_API_KEY"],
    apiKeyEnv = "DEEPSEEK_API_KEY",
)

/**
 * Backend Ollama z env: OLLAMA_HOST (np. http://localhost:11434)
 * i OLLAMA_MODEL. Bez env: localhost i model domyślny.
 */
fun ollamaBackendFromEnv(
    environ: Map<String, String> = System.getenv(),
): OllamaChatbotBackend {
    val host = environ["OLLAMA_HOST"]?.trim()?.trimEnd('/')?.ifEmpty { null }
    return OllamaChatbotBackend(
        endpoint = if (host != null) "$host/api/chat" else OLLAMA_DEFAULT_ENDPOINT,
        model = environ["OLLAMA_MODEL"]?.trim()?.ifEmpty { null }
            ?: OLLAMA_DEFAULT_MODEL,
    )
}

/**
 * Wybór backendu z env właściciela (sama konfiguracja niczego nie
 * włącza — chatbot nadal jest domyślnie wyłączony do `chatbot wlacz`):
 * COMMUNICATOR_CHATBOT_BACKEND=deepseek|ollama wybiera wprost;
 * bez niej DeepSeek, gdy jest DEEPSEEK_API_KEY, Ollama, gdy jest
 * OLLAMA_HOST/OLLAMA_MODEL, inaczej backend niedostępny z powodem.
 */
fun chatbotBackendFromEnv(
    environ: Map<String, String> = System.getenv(),
): ChatbotBackend =
    when (environ["COMMUNICATOR_CHATBOT_BACKEND"]?.trim()?.lowercase()) {
        "deepseek", "openai" -> deepSeekBackendFromEnv(environ)
        "ollama", "local", "lokalnie" -> ollamaBackendFromEnv(environ)
        else -> when {
            !environ["DEEPSEEK_API_KEY"].isNullOrBlank() ->
                deepSeekBackendFromEnv(environ)
            !environ["OLLAMA_HOST"].isNullOrBlank() ||
                !environ["OLLAMA_MODEL"].isNullOrBlank() ->
                ollamaBackendFromEnv(environ)
            else -> UnavailableChatbotBackend()
        }
    }
