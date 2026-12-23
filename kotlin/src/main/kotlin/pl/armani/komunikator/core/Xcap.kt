// Klient XCAP (RFC 4825) — resource-lists (RFC 4826) i pres-rules
// (RFC 5025), czysty JVM, zero zależności, transport wstrzykiwany.
// Odpowiednik node/src/xcap.js (i xcap.py).
//
// Prywatność i zgoda, jak w reszcie komunikatora:
//   - domyślnie WYŁĄCZONY: bez świadomej konfiguracji (URL serwera
//     XCAP + użytkownik) klient nic nie robi i nie woła transportu;
//   - nic nie leci samo: nie ma auto-synchronizacji, a każde
//     żądanie get*/put* przechodzi dodatkowo bramkę zgody nadawcy
//     (kanał XCAP w SenderConsent, domyślnie wyłączony; włącza go
//     tylko lokalny właściciel, np. `zgoda wlacz xcap`). Sama
//     konfiguracja serwera nie jest zgodą na transmisję;
//   - pres-rules mapują się na friend+enabled: allow tylko dla
//     aktywnego znajomego z książki, każdy inny (kontakt, wyłączony,
//     zablokowany, obcy spoza książki) dostaje odmowę — reguła allow
//     z serwera dla obcego nie omija książki adresowej;
//   - ID nie trafia do telemetrii i nie jest logowane.
//
// XML: własny minimalny builder/parser TYLKO dla formatów
// resource-lists i pres-rules (regex + escapowanie encji), bez
// zewnętrznego parsera. To nie jest ogólny parser XML: obsługuje
// elementy entry/display-name oraz rule/one/sub-handling, atrybuty
// w dowolnej kolejności, cudzysłowy pojedyncze i podwójne, prefiksy
// przestrzeni nazw i encje XML. Dokumenty o innej strukturze mogą
// nie zostać rozpoznane — prawdziwy serwer IMS/XCAP jest
// nieprzetestowany (testy używają transportu pamięciowego).
//
// Różnica względem Node: API jest SYNCHRONICZNE (bez coroutines,
// zero zależności) — wywołania blokują wątek wywołujący, więc
// w aplikacji wołać je poza wątkiem UI.

package pl.armani.komunikator.core

import java.net.URI
import java.nio.charset.StandardCharsets

const val XCAP_RESOURCE_LISTS_AUID: String = "resource-lists"
const val XCAP_PRES_RULES_AUID: String = "pres-rules"
const val XCAP_RESOURCE_LISTS_CONTENT_TYPE: String =
    "application/resource-lists+xml"
const val XCAP_PRES_RULES_CONTENT_TYPE: String = "application/auth-policy+xml"

private val PRES_ACTIONS: Set<String> =
    setOf("allow", "block", "polite-block", "confirm")

/** Kontakt resource-lists: URI (np. sip:uzytkownik@domena) i nazwa. */
data class XcapContact(val uri: String, val displayName: String? = null)

/** Reguła pres-rules: tożsamość i akcja allow/block/polite-block/confirm. */
data class PresRule(val identity: String, val action: String)

/** Odpowiedź transportu XCAP: status HTTP, treść i ETag dokumentu. */
data class XcapResponse(
    val status: Int,
    val body: String? = null,
    val etag: String? = null,
)

/**
 * Transport XCAP wstrzykiwany do klienta. Implementacje: pamięciowa
 * (testy/demo) i HTTP przez java.net.http (tylko JVM — patrz
 * HttpXcapTransport). Wywoływany wyłącznie z jawnych operacji klienta.
 */
interface XcapTransport {
    fun request(
        method: String,
        url: String,
        headers: Map<String, String>,
        body: String?,
    ): XcapResponse
}

/** Jedno wywołanie transportu pamięciowego, zapisane do testów. */
data class XcapCall(
    val method: String,
    val url: String,
    val headers: Map<String, String>,
    val body: String?,
)

// --- escapowanie XML -------------------------------------------------------

private fun escapeXmlText(value: String): String = value
    .replace("&", "&amp;")
    .replace("<", "&lt;")
    .replace(">", "&gt;")

private fun escapeXmlAttr(value: String): String = escapeXmlText(value)
    .replace("\"", "&quot;")
    .replace("'", "&apos;")

private val XML_ENTITY_RE = Regex("""&(#x[0-9A-Fa-f]+|#\d+|amp|lt|gt|quot|apos);""")

private fun unescapeXml(value: String): String =
    XML_ENTITY_RE.replace(value) { match ->
        when (val entity = match.groupValues[1]) {
            "amp" -> "&"
            "lt" -> "<"
            "gt" -> ">"
            "quot" -> "\""
            "apos" -> "'"
            else -> {
                val code = if (entity.startsWith("#x")) {
                    entity.substring(2).toIntOrNull(16)
                } else {
                    entity.substring(1).toIntOrNull()
                }
                if (code != null && code in 0..0x10FFFF) {
                    String(Character.toChars(code))
                } else {
                    match.value
                }
            }
        }
    }

private fun attributeValue(attrs: String, name: String): String? {
    val match = Regex(
        """(?:^|\s)${Regex.escape(name)}\s*=\s*(?:"([^"]*)"|'([^']*)')""",
    ).find(attrs) ?: return null
    return unescapeXml(match.groupValues[1].ifEmpty { match.groupValues[2] })
}

// --- resource-lists (lista kontaktów) -------------------------------------

/** Buduje dokument resource-lists XML z kontaktów. */
fun buildResourceListsXml(
    contacts: List<XcapContact>,
    listName: String = "friends",
): String {
    val entries = contacts.map { contact ->
        val uri = contact.uri.trim()
        require(uri.isNotEmpty()) { "Kontakt XCAP musi mieć niepuste uri." }
        val inner = contact.displayName
            ?.takeIf { it.isNotEmpty() }
            ?.let { "<display-name>${escapeXmlText(it)}</display-name>" }
            ?: ""
        "    <entry uri=\"${escapeXmlAttr(uri)}\">$inner</entry>"
    }
    return (listOf(
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>",
        "<resource-lists xmlns=\"urn:ietf:params:xml:ns:resource-lists\">",
        "  <list name=\"${escapeXmlAttr(listName)}\">",
    ) + entries + listOf(
        "  </list>",
        "</resource-lists>",
        "",
    )).joinToString("\n")
}

private val ENTRY_RE = Regex(
    """<(?:[A-Za-z_][\w.-]*:)?entry\b([^>]*?)(?:/>|>(.*?)</(?:[A-Za-z_][\w.-]*:)?entry\s*>)""",
    RegexOption.DOT_MATCHES_ALL,
)
private val DISPLAY_NAME_RE = Regex(
    """<(?:[A-Za-z_][\w.-]*:)?display-name\b[^>]*>(.*?)</(?:[A-Za-z_][\w.-]*:)?display-name\s*>""",
    RegexOption.DOT_MATCHES_ALL,
)

/**
 * Parsuje dokument resource-lists XML na kontakty. Minimalny parser
 * tylko dla tego formatu (patrz nagłówek pliku); displayName jest
 * null, gdy dokument go nie zawiera.
 */
fun parseResourceListsXml(xml: String): List<XcapContact> {
    val contacts = mutableListOf<XcapContact>()
    for (match in ENTRY_RE.findAll(xml)) {
        val uri = attributeValue(match.groupValues[1], "uri") ?: continue
        if (uri.isEmpty()) continue
        val inner = match.groupValues.getOrElse(2) { "" }
        val nameMatch = DISPLAY_NAME_RE.find(inner)
        val displayName = nameMatch?.let { unescapeXml(it.groupValues[1].trim()) }
        contacts.add(XcapContact(uri, displayName))
    }
    return contacts
}

// --- pres-rules -------------------------------------------------------------

// Tożsamość użytkownika książki w dokumentach XCAP: adres SIP/XCAP
// jako sip:uzytkownik@domena, inaczej podstawowe ID albo id.
private fun identityForUser(user: User): String {
    val networkId = user.networkId
    return when {
        networkId == null -> user.id
        networkId.startsWith("xcap:") -> "sip:" + networkId.substring(5)
        else -> networkId // sip:... i inne podstawowe ID bez zmian
    }
}

/** Kontakty resource-lists z książki adresowej (bez właściciela). */
fun contactsFromAddressBook(book: AddressBook): List<XcapContact> =
    book.users.values.map { user ->
        XcapContact(identityForUser(user), user.displayName)
    }

/**
 * Reguły pres-rules z książki adresowej: allow TYLKO dla
 * friend+enabled, block dla każdego innego kontaktu (kontakt bez
 * połączenia, znajomy wyłączony, zablokowany). Właściciel pomijany.
 */
fun presRulesFromAddressBook(book: AddressBook): List<PresRule> =
    book.users.values.map { user ->
        PresRule(
            identity = identityForUser(user),
            action = if (user.canConnect) "allow" else "block",
        )
    }

/**
 * Buduje dokument pres-rules XML z reguł; action:
 * allow/block/polite-block/confirm. Identyfikatory reguł (cr:rule id)
 * generowane są jako rule-1, rule-2, ... (jak w Node bez podanego id).
 */
fun buildPresRulesXml(rules: List<PresRule>): String {
    val blocks = rules.mapIndexed { index, rule ->
        val identity = rule.identity.trim()
        require(identity.isNotEmpty()) {
            "Reguła pres-rules musi mieć tożsamość (identity)."
        }
        val action = rule.action.lowercase()
        require(action in PRES_ACTIONS) {
            "Nieznana akcja pres-rules: \"${rule.action}\" " +
                "(dozwolone: ${PRES_ACTIONS.joinToString("/")})."
        }
        listOf(
            "  <cr:rule id=\"rule-${index + 1}\">",
            "    <cr:conditions>",
            "      <cr:identity>",
            "        <cr:one id=\"${escapeXmlAttr(identity)}\"/>",
            "      </cr:identity>",
            "    </cr:conditions>",
            "    <cr:actions>",
            "      <pr:sub-handling>$action</pr:sub-handling>",
            "    </cr:actions>",
            "    <cr:transformations/>",
            "  </cr:rule>",
        ).joinToString("\n")
    }
    return (listOf(
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>",
        "<cr:ruleset xmlns:cr=\"urn:ietf:params:xml:ns:common-policy\"" +
            " xmlns:pr=\"urn:ietf:params:xml:ns:pres-rules\">",
    ) + blocks + listOf(
        "</cr:ruleset>",
        "",
    )).joinToString("\n")
}

/** Buduje pres-rules XML wprost z książki (friend+enabled = allow). */
fun buildPresRulesFromAddressBook(book: AddressBook): String =
    buildPresRulesXml(presRulesFromAddressBook(book))

private val RULE_RE = Regex(
    """<(?:[A-Za-z_][\w.-]*:)?rule\b([^>]*?)>(.*?)</(?:[A-Za-z_][\w.-]*:)?rule\s*>""",
    RegexOption.DOT_MATCHES_ALL,
)
private val ONE_RE = Regex("""<(?:[A-Za-z_][\w.-]*:)?one\b([^>]*?)/?>""")
private val SUB_HANDLING_RE = Regex(
    """<(?:[A-Za-z_][\w.-]*:)?sub-handling\b[^>]*>(.*?)</(?:[A-Za-z_][\w.-]*:)?sub-handling\s*>""",
    RegexOption.DOT_MATCHES_ALL,
)

/**
 * Parsuje dokument pres-rules XML na reguły. Minimalny parser tylko
 * dla tego formatu (patrz nagłówek pliku); reguły bez tożsamości
 * albo ze znaną akcją są pomijane.
 */
fun parsePresRulesXml(xml: String): List<PresRule> {
    val rules = mutableListOf<PresRule>()
    for (match in RULE_RE.findAll(xml)) {
        val inner = match.groupValues[2]
        val oneMatch = ONE_RE.find(inner) ?: continue
        val identity = attributeValue(oneMatch.groupValues[1], "id") ?: continue
        val actionMatch = SUB_HANDLING_RE.find(inner) ?: continue
        val action = unescapeXml(actionMatch.groupValues[1].trim()).lowercase()
        if (identity.isEmpty() || action !in PRES_ACTIONS) continue
        rules.add(PresRule(identity, action))
    }
    return rules
}

// Porównanie tożsamości bez prefiksu sip:/xcap:, domena małymi.
private fun normalizeIdentity(identity: String): String {
    var text = identity.trim().replace(Regex("^(?:sip|xcap):", RegexOption.IGNORE_CASE), "")
    val at = text.lastIndexOf('@')
    if (at > 0) {
        text = text.substring(0, at) + "@" + text.substring(at + 1).lowercase()
    }
    return text
}

/**
 * Akcja pres-rules dla tożsamości; brak reguły = odmowa ("block"),
 * a block wygrywa z allow przy sprzecznych regułach.
 */
fun evaluatePresRules(rules: List<PresRule>, identity: String): String {
    val wanted = normalizeIdentity(identity)
    var result = "block"
    for (rule in rules) {
        if (normalizeIdentity(rule.identity) != wanted) continue
        val action = rule.action.lowercase()
        if (action == "block") return "block"
        result = action
    }
    return result
}

/**
 * Czy tożsamość może widzieć prezencję: reguła allow ORAZ — gdy podano
 * książkę — wpis friend+enabled w książce. Samo allow z serwera dla
 * obcego nie wystarcza: serwerowy allow nie omija książki adresowej.
 */
fun presRulesAllow(
    rules: List<PresRule>,
    identity: String,
    book: AddressBook? = null,
): Boolean {
    if (evaluatePresRules(rules, identity) != "allow") return false
    if (book == null) return true
    val wanted = normalizeIdentity(identity)
    for (user in book.users.values) {
        val candidates = listOf(user.id, user.networkId, identityForUser(user))
        if (candidates.any { it != null && normalizeIdentity(it) == wanted }) {
            return user.canConnect
        }
    }
    // Tożsamość spoza książki: obcy, odmowa mimo reguły allow.
    return false
}

// --- transporty --------------------------------------------------------------

private fun headerIgnoreCase(headers: Map<String, String>, name: String): String? =
    headers.entries.firstOrNull { it.key.equals(name, ignoreCase = true) }?.value

/**
 * Transport pamięciowy do testów/demo: dokumenty w mapie, każde
 * wywołanie zapisane w calls. Nic nie wychodzi do sieci.
 * ETag/If-Match jak w Python/Rust: PUT z If-Match niezgodnym
 * z bieżącym ETagiem (albo dla nieistniejącego dokumentu) zwraca
 * 412 i nic nie zapisuje; udany PUT nadaje nowy ETag "mem-N".
 */
class InMemoryXcapTransport(
    seed: Map<String, String> = emptyMap(),
) : XcapTransport {

    private data class Document(
        val body: String,
        val contentType: String?,
        val etag: String,
    )

    private val documents = LinkedHashMap<String, Document>()
    private val _calls = mutableListOf<XcapCall>()
    private var counter = 0

    /** Wszystkie wywołania transportu, do testów. */
    val calls: List<XcapCall>
        get() = _calls.toList()

    init {
        for ((url, body) in seed) {
            documents[url] = Document(body, null, "\"seed\"")
        }
    }

    override fun request(
        method: String,
        url: String,
        headers: Map<String, String>,
        body: String?,
    ): XcapResponse {
        _calls.add(XcapCall(method, url, headers.toMap(), body))
        return when (method) {
            "GET" -> {
                val doc = documents[url]
                    ?: return XcapResponse(404, "", null)
                XcapResponse(200, doc.body, doc.etag)
            }
            "PUT" -> {
                val current = documents[url]
                val ifMatch = headerIgnoreCase(headers, "If-Match")
                if (ifMatch != null && (current == null || current.etag != ifMatch)) {
                    // Konflikt ETag: dokument zmienił się na serwerze.
                    return XcapResponse(412, "", current?.etag)
                }
                counter += 1
                val etag = "\"mem-$counter\""
                documents[url] = Document(
                    body ?: "",
                    headerIgnoreCase(headers, "Content-Type"),
                    etag,
                )
                XcapResponse(if (current != null) 200 else 201, "", etag)
            }
            "DELETE" -> XcapResponse(
                if (documents.remove(url) != null) 200 else 404, "", null,
            )
            else -> XcapResponse(405, "", null)
        }
    }
}

// --- klient -------------------------------------------------------------------

// Ta sama walidacja co typ ID xcap: w network-id (domena małymi, maks. 45).
private val XCAP_USER_RE =
    Regex("""^([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)$""")

private fun normalizeXcapUser(rawUser: String): String {
    val bare = rawUser.trim()
        .replace(Regex("^(?:xcap|sip):", RegexOption.IGNORE_CASE), "")
    val match = XCAP_USER_RE.matchEntire(bare)
        ?: throw IllegalArgumentException(
            "Nieprawidłowy adres XCAP: \"$rawUser\" " +
                "(oczekiwano xcap:uzytkownik@domena).",
        )
    // Domena kanonicznie małymi literami, nazwa użytkownika bez zmian.
    val canonical = "xcap:${match.groupValues[1]}@${match.groupValues[2].lowercase()}"
    require(canonical.length <= 45) {
        "Adres XCAP ma maks. 45 znaków: \"$rawUser\"."
    }
    return canonical.substring("xcap:".length)
}

// Odpowiednik encodeURIComponent z Node dla segmentu XUI w URL.
private fun encodeUriComponent(value: String): String {
    val unreserved = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz" +
        "0123456789-_.!~*'()"
    val out = StringBuilder()
    for (byte in value.toByteArray(StandardCharsets.UTF_8)) {
        val ch = (byte.toInt() and 0xFF).toChar()
        if (ch in unreserved) {
            out.append(ch)
        } else {
            out.append('%').append("%02X".format(byte.toInt() and 0xFF))
        }
    }
    return out.toString()
}

private val URI_SEGMENT_RE = Regex("""^[A-Za-z0-9][A-Za-z0-9._-]*$""")

/**
 * Klient XCAP. Konfiguracja świadoma i jawna: serverUrl = XCAP Root
 * URI, user = xcap:uzytkownik@domena albo samo uzytkownik@domena.
 * Bez obu pól klient jest wyłączony (enabled=false) i każda operacja
 * rzuca IllegalStateException bez wołania transportu. Bez
 * wstrzykniętego transportu operacje rzucają IllegalStateException:
 * na JVM wstrzyknij HttpXcapTransport (XcapHttp.kt), na Androidzie
 * własny transport (java.net.http tam nie istnieje). API
 * synchroniczne (patrz nagłówek).
 *
 * @param consent bramka zgody nadawcy: żądania wychodzą tylko przy
 *   włączonym kanale XCAP (domyślnie wyłączony). Wyłączenie zgody
 *   blokuje kolejne żądania od razu, bez cichego wznowienia.
 */
class XcapClient(
    serverUrl: String? = null,
    user: String? = null,
    private var transport: XcapTransport? = null,
    val consent: SenderConsent = SenderConsent(),
) {
    /** XCAP Root URI bez końcowych ukośników; null gdy wyłączony. */
    val serverUrl: String?

    /** uzytkownik@domena (XUI bez prefiksu); null gdy wyłączony. */
    val user: String?

    init {
        if (serverUrl.isNullOrBlank() || user.isNullOrBlank()) {
            // Wyłączony: brak konfiguracji, nic nie zostanie wysłane.
            this.serverUrl = null
            this.user = null
        } else {
            val uri = try {
                URI(serverUrl.trim())
            } catch (error: Exception) {
                throw IllegalArgumentException(
                    "Nieprawidłowy URL serwera XCAP: \"$serverUrl\".", error,
                )
            }
            require(uri.scheme == "http" || uri.scheme == "https") {
                "URL serwera XCAP musi być http/https: \"$serverUrl\"."
            }
            require(!uri.host.isNullOrEmpty()) {
                "Nieprawidłowy URL serwera XCAP: \"$serverUrl\"."
            }
            this.serverUrl = serverUrl.trim().trimEnd('/')
            this.user = normalizeXcapUser(user)
        }
    }

    /** Czy klient ma kompletną konfigurację (URL serwera + użytkownik). */
    val configured: Boolean
        get() = serverUrl != null && user != null

    /**
     * Czy żądania mogą wychodzić: kompletna konfiguracja i włączony
     * kanał zgody nadawcy XCAP.
     */
    val enabled: Boolean
        get() = configured && consent.isEnabled(BackgroundChannel.XCAP)

    private fun requireConfigured() {
        check(configured) {
            "XCAP wyłączony: podaj świadomie URL serwera i użytkownika " +
                "(XcapClient(serverUrl, user)). Nic nie zostało wysłane."
        }
    }

    private fun requireEnabled() {
        requireConfigured()
        consent.require(
            TransmissionOrigin.AUTOMATIC,
            BackgroundChannel.XCAP,
            "żądanie XCAP",
        )
    }

    private fun activeTransport(): XcapTransport =
        transport ?: throw IllegalStateException(
            "XCAP: brak wstrzykniętego transportu. Na JVM podaj " +
                "HttpXcapTransport(), na Androidzie własny XcapTransport. " +
                "Nic nie zostało wysłane.",
        )

    /** URI dokumentu: {root}/{auid}/users/{xui}/{document} (RFC 4825). */
    fun documentUrl(auid: String, document: String = "index"): String {
        // Samo zbudowanie URL to nie transmisja: zgoda bramkuje
        // dopiero request() przed transportem.
        requireConfigured()
        for (segment in listOf(auid, document)) {
            require(URI_SEGMENT_RE.matches(segment)) {
                "Nieprawidłowy segment URI XCAP: \"$segment\"."
            }
        }
        return "$serverUrl/$auid/users/${encodeUriComponent(user!!)}/$document"
    }

    private fun request(
        method: String,
        auid: String,
        document: String,
        body: String? = null,
        contentType: String? = null,
        etag: String? = null,
    ): XcapResponse {
        requireEnabled()
        val headers = LinkedHashMap<String, String>()
        if (contentType != null) {
            if (method == "GET") headers["Accept"] = contentType
            if (method == "PUT") headers["Content-Type"] = contentType
        }
        if (etag != null) headers["If-Match"] = etag
        return activeTransport()
            .request(method, documentUrl(auid, document), headers, body)
    }

    /**
     * GET dokumentu. Brak dokumentu (404) zwraca odpowiedź o statusie
     * 404 (w Node: null); inny status spoza 2xx rzuca
     * IllegalStateException.
     */
    fun getDocument(auid: String, document: String = "index"): XcapResponse =
        getDocument(auid, document, null)

    private fun getDocument(
        auid: String,
        document: String,
        contentType: String?,
    ): XcapResponse {
        val response = request("GET", auid, document, contentType = contentType)
        if (response.status == 404) return response
        check(response.status in 200..299) {
            "XCAP GET $auid/$document: serwer zwrócił ${response.status}."
        }
        return response
    }

    /**
     * PUT dokumentu — jedyna operacja zapisu, zawsze jawna. Status
     * spoza 2xx (w tym 412 konfliktu ETag) rzuca IllegalStateException.
     */
    fun putDocument(
        auid: String,
        document: String = "index",
        body: String,
        contentType: String? = null,
        etag: String? = null,
    ): XcapResponse {
        val response = request(
            "PUT", auid, document,
            body = body, contentType = contentType, etag = etag,
        )
        check(response.status in 200..299) {
            "XCAP PUT $auid/$document: serwer zwrócił ${response.status}."
        }
        return response
    }

    /** Lista kontaktów z serwera; brak dokumentu -> pusta lista. */
    fun getResourceLists(): List<XcapContact> {
        val doc = getDocument(
            XCAP_RESOURCE_LISTS_AUID, "index", XCAP_RESOURCE_LISTS_CONTENT_TYPE,
        )
        if (doc.status == 404) return emptyList()
        return parseResourceListsXml(doc.body ?: "")
    }

    /** Jawny zapis listy kontaktów na serwer. */
    fun putResourceLists(contacts: List<XcapContact>): XcapResponse =
        putDocument(
            XCAP_RESOURCE_LISTS_AUID,
            "index",
            buildResourceListsXml(contacts),
            contentType = XCAP_RESOURCE_LISTS_CONTENT_TYPE,
        )

    /** Reguły pres-rules z serwera; brak dokumentu -> pusta lista. */
    fun getPresRules(): List<PresRule> {
        val doc = getDocument(
            XCAP_PRES_RULES_AUID, "index", XCAP_PRES_RULES_CONTENT_TYPE,
        )
        if (doc.status == 404) return emptyList()
        return parsePresRulesXml(doc.body ?: "")
    }

    /** Jawny zapis reguł pres-rules na serwer. */
    fun putPresRules(rules: List<PresRule>, etag: String? = null): XcapResponse =
        putDocument(
            XCAP_PRES_RULES_AUID,
            "index",
            buildPresRulesXml(rules),
            contentType = XCAP_PRES_RULES_CONTENT_TYPE,
            etag = etag,
        )

    /** Jawny zapis pres-rules z książki: allow tylko friend+enabled. */
    fun putPresRulesFromAddressBook(book: AddressBook): XcapResponse =
        putPresRules(presRulesFromAddressBook(book))
}
