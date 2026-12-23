package pl.armani.komunikator

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import pl.armani.komunikator.core.AddressBook
import pl.armani.komunikator.core.Relation
import pl.armani.komunikator.core.User
import java.io.File

/**
 * Konfiguracja transportu jednego znajomego (poza książką rdzenia):
 * adres UDP i sekret pary z parowania. Sekret nigdy nie jest
 * wysyłany siecią ani wypisywany w UI/logach.
 */
data class FriendEndpoint(
    var host: String = "",
    var port: Int = DEFAULT_PORT,
    var passphrase: String = "",
) {
    val configured: Boolean
        get() = host.isNotBlank() && passphrase.length >= MIN_PASSPHRASE_CHARS

    companion object {
        const val DEFAULT_PORT: Int = 5005
        const val MIN_PASSPHRASE_CHARS: Int = 12
    }
}

/** Ustawienia aplikacji zapisywane lokalnie (bez wysyłki na zewnątrz). */
data class AppSettings(
    var listenPort: Int = FriendEndpoint.DEFAULT_PORT,
    var volumePtt: Boolean = false,
    var preferOpus: Boolean = true,
    var audioRoute: String = "auto", // auto|bluetooth|speaker|earpiece
    var chatbotEndpoint: String = "",
    var chatbotModel: String = "",
    var chatbotApiKey: String = "",
    var chatbotLocal: Boolean = false,
)

/**
 * Lokalny zapis książki adresowej i konfiguracji w plikach
 * aplikacji (filesDir, prywatne dla aplikacji, MODE_PRIVATE
 * z natury katalogu). Nic nie jest wysyłane na zewnątrz.
 *
 * Format pliku address_book.json jest zgodny z mapą rdzenia
 * (AddressBook.toMap/fromMap: {self, users}) plus sekcje
 * aplikacji "endpoints" i "settings", których rdzeń nie zna
 * i których nie wolno wysyłać rozmówcy (sekrety par).
 *
 * Uczciwie: sekret pary i klucz API chatbota leżą w prywatnym
 * pliku aplikacji bez dodatkowego szyfrowania Keystore —
 * chroni je sandbox Androida, ale root/backup je odsłoni.
 * TODO: szyfrowanie sekretów kluczem Android Keystore.
 */
class AddressBookStore(context: Context) {
    private val file = File(context.filesDir, FILE_NAME)

    var book: AddressBook = defaultBook()
        private set
    val endpoints: MutableMap<String, FriendEndpoint> = mutableMapOf()
    var settings: AppSettings = AppSettings()
        private set

    init {
        load()
    }

    fun endpointFor(userId: String): FriendEndpoint =
        endpoints.getOrPut(userId.lowercase()) { FriendEndpoint() }

    /** Podmiana książki (np. zmiana danych właściciela) + zapis. */
    fun replaceBook(newBook: AddressBook) {
        book = newBook
        save()
    }

    /** Wczytuje książkę; uszkodzony/brak pliku = książka domyślna. */
    fun load() {
        if (!file.exists()) return
        try {
            val root = JSONObject(file.readText(Charsets.UTF_8))
            book = AddressBook.fromMap(jsonToMap(root))
            endpoints.clear()
            val rawEndpoints = root.optJSONObject("endpoints")
            if (rawEndpoints != null) {
                for (id in rawEndpoints.keys()) {
                    val entry = rawEndpoints.optJSONObject(id) ?: continue
                    endpoints[id.lowercase()] = FriendEndpoint(
                        host = entry.optString("host"),
                        port = entry.optInt("port", FriendEndpoint.DEFAULT_PORT),
                        passphrase = entry.optString("passphrase"),
                    )
                }
            }
            val rawSettings = root.optJSONObject("settings")
            if (rawSettings != null) {
                settings = AppSettings(
                    listenPort = rawSettings.optInt(
                        "listenPort", FriendEndpoint.DEFAULT_PORT,
                    ),
                    volumePtt = rawSettings.optBoolean("volumePtt", false),
                    preferOpus = rawSettings.optBoolean("preferOpus", true),
                    audioRoute = rawSettings.optString("audioRoute", "auto"),
                    chatbotEndpoint = rawSettings.optString("chatbotEndpoint"),
                    chatbotModel = rawSettings.optString("chatbotModel"),
                    chatbotApiKey = rawSettings.optString("chatbotApiKey"),
                    chatbotLocal = rawSettings.optBoolean("chatbotLocal", false),
                )
            }
        } catch (error: Exception) {
            // Uszkodzony plik nie może zablokować aplikacji ani
            // po cichu włączyć kogokolwiek: start od pustej książki
            // (wszyscy disabled), błąd zgłaszany wywołującemu przez
            // lastLoadError do pokazania w UI.
            lastLoadError = error.message ?: error.javaClass.simpleName
            book = defaultBook()
            endpoints.clear()
            settings = AppSettings()
        }
    }

    var lastLoadError: String? = null
        private set

    /** Zapis atomowy: plik tymczasowy + rename w tym samym katalogu. */
    fun save() {
        val root = mapToJson(book.toMap())
        val rawEndpoints = JSONObject()
        for ((id, endpoint) in endpoints) {
            rawEndpoints.put(
                id,
                JSONObject()
                    .put("host", endpoint.host)
                    .put("port", endpoint.port)
                    .put("passphrase", endpoint.passphrase),
            )
        }
        root.put("endpoints", rawEndpoints)
        root.put(
            "settings",
            JSONObject()
                .put("listenPort", settings.listenPort)
                .put("volumePtt", settings.volumePtt)
                .put("preferOpus", settings.preferOpus)
                .put("audioRoute", settings.audioRoute)
                .put("chatbotEndpoint", settings.chatbotEndpoint)
                .put("chatbotModel", settings.chatbotModel)
                .put("chatbotApiKey", settings.chatbotApiKey)
                .put("chatbotLocal", settings.chatbotLocal),
        )
        val tmp = File(file.parentFile, "$FILE_NAME.tmp")
        tmp.writeText(root.toString(2), Charsets.UTF_8)
        if (!tmp.renameTo(file)) {
            file.writeText(root.toString(2), Charsets.UTF_8)
            tmp.delete()
        }
    }

    companion object {
        const val FILE_NAME: String = "address_book.json"

        fun defaultBook(): AddressBook = AddressBook(
            User(
                id = "armani",
                displayName = "Armani",
                relation = Relation.SELF,
                enabled = true,
            ),
        )

        /** JSONObject -> Map<String, Any?> dla AddressBook.fromMap. */
        fun jsonToMap(json: JSONObject): Map<String, Any?> {
            val out = linkedMapOf<String, Any?>()
            for (key in json.keys()) {
                out[key] = jsonValue(json.opt(key))
            }
            return out
        }

        private fun jsonValue(value: Any?): Any? = when (value) {
            null, JSONObject.NULL -> null
            is JSONObject -> jsonToMap(value)
            is JSONArray -> (0 until value.length()).map {
                jsonValue(value.opt(it))
            }
            else -> value
        }

        /** Map<String, Any?> z rdzenia -> JSONObject. */
        fun mapToJson(map: Map<String, Any?>): JSONObject {
            val out = JSONObject()
            for ((key, value) in map) {
                out.put(key, jsonOut(value))
            }
            return out
        }

        private fun jsonOut(value: Any?): Any = when (value) {
            null -> JSONObject.NULL
            is Map<*, *> -> {
                val nested = JSONObject()
                for ((k, v) in value) nested.put(k.toString(), jsonOut(v))
                nested
            }
            is List<*> -> JSONArray(value.map { jsonOut(it) })
            else -> value
        }
    }
}
