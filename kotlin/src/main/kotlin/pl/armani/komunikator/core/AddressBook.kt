// Książka adresowa: połączenie tylko ze znajomym (friend+enabled),
// domyślnie każdy jest wyłączony (disabled). Odpowiednik reguł
// z communicator.py (UserProfile/AddressBook), rust/src/address_book.rs
// i node/src/address-book.js, z regułą ID z 2026-12-23:
//
//   - podstawowe ID (networkId) to adres sieciowy (MAC/IP/pager/...),
//     konto działa bez telefonu, jak pager bez numeru;
//   - phone to opcjonalne alternatywne ID (E.164): rozpoznawanie
//     i łączenie po numerze działa tak samo jak po adresie sieciowym,
//     ale numer nigdy nie zastępuje adresu i sam nie daje prawa
//     połączenia obcemu (friend+enabled bez zmian).
//
// Obcy nie ingeruje w cudzą książkę: protokół nie ma zdalnych komend
// administracyjnych, a wpis w cudzej książce nie daje żadnej władzy.
// Właściciel/root jest zawsze lokalny: każdy użytkownik u siebie
// jest „Armanim" swojego systemu, nie ma globalnego administratora
// i nikt z zewnątrz nie ma ROOT_PERMISSION w cudzym systemie.
//
// Czysty Kotlin/JVM bez zależności: zamiast toJSON/fromJSON z Node
// są toMap/fromMap na Map<String, Any?> (te same klucze i reguły
// pomijania pól; serializację JSON robi warstwa wyżej, np. Android).
// Błędy jako IllegalArgumentException zamiast Error z Node.

package pl.armani.komunikator.core

/**
 * Relacja użytkownika w książce. wireName to postać zapisywana
 * w mapie/JSON i w Pythonie/Node ("friend" itd.).
 */
enum class Relation(val wireName: String) {
    FRIEND("friend"),
    ACQUAINTANCE("acquaintance"),
    BLOCKED("blocked"),
    SELF("self"),
    ;

    companion object {
        /** Relacja z postaci wireName (wielkość liter bez znaczenia). */
        fun fromWire(value: String): Relation {
            val lowered = value.lowercase()
            return entries.firstOrNull { it.wireName == lowered }
                ?: throw IllegalArgumentException(
                    "Nieznana relacja: $value.",
                )
        }
    }
}

fun relationLabelPl(relation: Relation): String = when (relation) {
    Relation.FRIEND -> "znajomy"
    Relation.BLOCKED -> "zablokowany"
    Relation.SELF -> "ja"
    Relation.ACQUAINTANCE -> "kontakt (bez połączenia)"
}

const val USER_ALL: String = "all" // wszyscy aktywni znajomi
const val USER_NOONE: String = "noone" // nikt
val RESERVED_USER_IDS: List<String> = listOf(USER_ALL, USER_NOONE)

private val USER_ID_RE = Regex("""[a-z0-9][a-z0-9_-]{0,15}""")

// Liczba w komunikacie jak w JS/Pythonie: 250 zamiast 250.0.
private fun formatDistance(value: Double): String =
    if (value % 1.0 == 0.0 && value.isFinite()) {
        value.toLong().toString()
    } else {
        value.toString()
    }

private fun jsonQuoteUser(value: String): String =
    "\"" + value
        .replace("\\", "\\\\")
        .replace("\"", "\\\"")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t") + "\""

/**
 * Użytkownik książki adresowej.
 *
 * @param id małe litery, cyfry, '-' i '_', maks. 16 znaków
 *   (wielkie litery są normalizowane do małych)
 * @param displayName nazwa wyświetlana; pusta/brak = id
 * @param relation friend/acquaintance/blocked/self
 * @param enabled domyślnie false (każdy disabled)
 * @param networkId podstawowy adres sieciowy; zapis phone:/msisdn:
 *   jest migrowany do pola phone (jak w Pythonie po regule ID),
 *   bo telefon nie jest podstawowym ID
 * @param phone opcjonalny numer alternatywny (E.164)
 * @param dogFlag flaga psów Przypała
 * @param alertDistanceM dystans alertu Przypała w metrach
 */
class User(
    id: String,
    displayName: String? = null,
    relation: Relation = Relation.ACQUAINTANCE,
    enabled: Boolean = false,
    networkId: String? = null,
    phone: String? = null,
    dogFlag: Boolean = false,
    alertDistanceM: Double = 250.0,
) {
    val id: String
    var displayName: String
    var relation: Relation
    var enabled: Boolean
    var networkId: String?
    var phone: String?
    var dogFlag: Boolean
    var alertDistanceM: Double

    init {
        val normalizedId = id.lowercase()
        if (!USER_ID_RE.matches(normalizedId)) {
            throw IllegalArgumentException(
                "Nieprawidłowe id użytkownika: ${jsonQuoteUser(id)}. " +
                    "Dozwolone są małe litery, cyfry, '-' i '_', " +
                    "maks. 16 znaków.",
            )
        }
        if (!(alertDistanceM > 0)) {
            throw IllegalArgumentException(
                "Dystans powiadomienia użytkownika $normalizedId musi być " +
                    "dodatni: ${formatDistance(alertDistanceM)}.",
            )
        }
        this.id = normalizedId
        this.displayName =
            if (displayName.isNullOrEmpty()) normalizedId else displayName
        this.relation = relation
        this.enabled = enabled
        this.dogFlag = dogFlag
        this.alertDistanceM = alertDistanceM

        this.phone = if (!phone.isNullOrEmpty()) {
            normalizePhoneNumber(phone)
        } else {
            null
        }
        this.networkId = null
        if (!networkId.isNullOrEmpty()) {
            val canonical = normalizeNetworkId(networkId)
            if (!isPrimaryNetworkId(canonical)) {
                // Migracja: stary zapis networkId=phone:+48... trafia
                // do phone, a podstawowe ID zostaje puste, dopóki
                // nie podasz adresu sieciowego.
                val migrated = normalizePhoneNumber(canonical)
                val existing = this.phone
                if (existing != null && existing != migrated) {
                    throw IllegalArgumentException(
                        "Użytkownik $normalizedId ma dwa różne numery " +
                            "telefonu: $existing i $migrated (z networkId).",
                    )
                }
                this.phone = migrated
            } else {
                this.networkId = canonical
            }
        }
    }

    /** Reguła nadrzędna: łączyć się może tylko friend+enabled. */
    val canConnect: Boolean
        get() = relation == Relation.FRIEND && enabled

    /**
     * Postać mapowa (odpowiednik toJSON z Node): relation pomijane
     * dla właściciela, networkId/phone tylko gdy ustawione,
     * dogFlag/alertDistanceM tylko przy fladze psów.
     */
    fun toMap(): Map<String, Any?> {
        val data = linkedMapOf<String, Any?>(
            "id" to id,
            "displayName" to displayName,
        )
        if (relation != Relation.SELF) data["relation"] = relation.wireName
        data["enabled"] = enabled
        networkId?.let { data["networkId"] = it }
        phone?.let { data["phone"] = it }
        if (dogFlag) {
            data["dogFlag"] = true
            data["alertDistanceM"] = alertDistanceM
        }
        return data
    }

    companion object {
        /**
         * Użytkownik z mapy (odpowiednik fromJSON z Node). Przyjmuje
         * też klucze snake_case z Pythona (display_name, network_id,
         * dog_flag, alert_distance_m). isSelf wymusza relation=self;
         * relation='self' u kontaktu jest odrzucane.
         */
        fun fromMap(
            data: Map<String, Any?>,
            isSelf: Boolean = false,
        ): User {
            val rawId = data["id"]
            if (rawId == null || rawId.toString().isEmpty()) {
                throw IllegalArgumentException(
                    "Każdy użytkownik musi mieć pole 'id'.",
                )
            }
            val relation: Relation = if (isSelf) {
                Relation.SELF
            } else {
                when (val rawRelation = data["relation"]) {
                    null -> Relation.ACQUAINTANCE
                    is Relation -> rawRelation
                    else -> try {
                        Relation.fromWire(rawRelation.toString())
                    } catch (error: IllegalArgumentException) {
                        throw IllegalArgumentException(
                            "Nieznana relacja użytkownika " +
                                "${rawId.toString().lowercase()}: " +
                                "${rawRelation.toString().lowercase()}.",
                        )
                    }
                }
            }
            if (!isSelf && relation == Relation.SELF) {
                throw IllegalArgumentException(
                    "relation='self' jest zarezerwowane dla właściciela " +
                        "książki adresowej.",
                )
            }
            return User(
                id = rawId.toString(),
                displayName = (data["displayName"] ?: data["display_name"])
                    ?.toString(),
                relation = relation,
                enabled = truthy(data["enabled"]),
                networkId = (data["networkId"] ?: data["network_id"])
                    ?.toString(),
                phone = data["phone"]?.toString(),
                dogFlag = truthy(data["dogFlag"] ?: data["dog_flag"]),
                alertDistanceM = asDouble(
                    data["alertDistanceM"] ?: data["alert_distance_m"],
                ) ?: 250.0,
            )
        }

        // Prawdziwość jak w JS (Boolean(...)): null/false/0/"" to
        // false, reszta true — mapa może pochodzić z JSON-a.
        private fun truthy(value: Any?): Boolean = when (value) {
            null -> false
            is Boolean -> value
            is Number -> value.toDouble() != 0.0
            is String -> value.isNotEmpty()
            else -> true
        }

        private fun asDouble(value: Any?): Double? = when (value) {
            null -> null
            is Number -> value.toDouble()
            is String -> value.toDoubleOrNull()
                ?: throw IllegalArgumentException(
                    "Dystans alertu musi być liczbą: $value.",
                )
            else -> throw IllegalArgumentException(
                "Dystans alertu musi być liczbą: $value.",
            )
        }
    }
}

/**
 * Książka adresowa właściciela.
 *
 * @param selfUser właściciel książki (relation wymuszone na self)
 * @param users kontakty; unikalność networkId i telefonu jest
 *   sprawdzana od razu, także względem właściciela
 */
class AddressBook(
    selfUser: User,
    users: List<User> = emptyList(),
) {
    val selfUser: User
    private val usersById = linkedMapOf<String, User>()

    /** Kontakty wg id (kopia; właściciel nie jest kontaktem). */
    val users: Map<String, User>
        get() = LinkedHashMap(usersById)

    init {
        selfUser.relation = Relation.SELF
        this.selfUser = selfUser
        for (user in users) addUser(user)
    }

    /** Postać mapowa: {self: ..., users: [...]} jak toJSON w Node. */
    fun toMap(): Map<String, Any?> = linkedMapOf(
        "self" to selfUser.toMap(),
        "users" to usersById.values.map { it.toMap() },
    )

    fun get(id: String): User? = usersById[id.lowercase()]

    /** Właściciel albo kontakt o danym id; null, gdy brak. */
    fun getAny(id: String): User? {
        val key = id.lowercase()
        if (key == selfUser.id) return selfUser
        return get(key)
    }

    fun canConnect(id: String): Boolean = get(id)?.canConnect ?: false

    fun friends(): List<User> =
        usersById.values.filter { it.canConnect }

    fun addUser(user: User, replace: Boolean = false): User {
        if (user.id in RESERVED_USER_IDS) {
            throw IllegalArgumentException(
                "Id '${user.id}' jest zarezerwowane: all = wszyscy, " +
                    "noone = nikt. Wybierz inne id użytkownika.",
            )
        }
        if (user.id == selfUser.id) {
            throw IllegalArgumentException(
                "Nie można dodać właściciela książki adresowej " +
                    "jako kontaktu.",
            )
        }
        if (user.relation == Relation.SELF) {
            throw IllegalArgumentException(
                "Kontakt nie może mieć relation='self'.",
            )
        }
        if (usersById.containsKey(user.id) && !replace) {
            throw IllegalArgumentException(
                "Użytkownik '${user.id}' już istnieje " +
                    "w książce adresowej.",
            )
        }
        validateUnique(user, if (replace) user.id else null)
        usersById[user.id] = user
        return user
    }

    fun removeUser(id: String): User {
        val key = id.lowercase()
        if (key == selfUser.id) {
            throw IllegalArgumentException(
                "Nie można usunąć właściciela książki adresowej.",
            )
        }
        return usersById.remove(key)
            ?: throw IllegalArgumentException(
                "Użytkownik '$key' nie istnieje w książce adresowej.",
            )
    }

    /**
     * Ustawia podstawowy adres sieciowy właściciela albo kontaktu
     * (null czyści). phone:/msisdn: jest odrzucane — numer telefonu
     * to alternatywne ID i ustawia się go przez setPhone.
     */
    fun setNetworkId(userId: String, networkId: String?): User {
        val user = requireAny(userId)
        var canonical: String? = null
        if (!networkId.isNullOrEmpty()) {
            canonical = normalizeNetworkId(networkId)
            if (!isPrimaryNetworkId(canonical)) {
                throw IllegalArgumentException(
                    "Numer telefonu ($canonical) nie jest podstawowym " +
                        "adresem sieciowym. Ustaw go jako alternatywne ID: " +
                        "dodaj telefon ${user.id} <numer>.",
                )
            }
        }
        val previous = user.networkId
        user.networkId = canonical
        try {
            validateUnique(user, user.id)
        } catch (error: IllegalArgumentException) {
            user.networkId = previous
            throw error
        }
        return user
    }

    /**
     * Ustawia opcjonalny numer telefonu (alternatywne ID) właściciela
     * albo kontaktu; null czyści. Numer nie zastępuje adresu sieciowego.
     */
    fun setPhone(userId: String, phone: String?): User {
        val user = requireAny(userId)
        val normalized =
            if (!phone.isNullOrEmpty()) normalizePhoneNumber(phone) else null
        val previous = user.phone
        user.phone = normalized
        try {
            validateUnique(user, user.id)
        } catch (error: IllegalArgumentException) {
            user.phone = previous
            throw error
        }
        return user
    }

    fun setRelation(userId: String, relation: Relation): User {
        val user = get(userId)
            ?: throw IllegalArgumentException(
                "Użytkownik '${userId.lowercase()}' nie istnieje " +
                    "w książce adresowej.",
            )
        if (relation == Relation.SELF) {
            throw IllegalArgumentException(
                "Kontakt nie może mieć relation='self'.",
            )
        }
        user.relation = relation
        return user
    }

    /** Jak setRelation, ale relacja w postaci wireName ("friend"). */
    fun setRelation(userId: String, relation: String): User {
        val user = get(userId)
            ?: throw IllegalArgumentException(
                "Użytkownik '${userId.lowercase()}' nie istnieje " +
                    "w książce adresowej.",
            )
        val lowered = relation.lowercase()
        if (lowered == Relation.SELF.wireName) {
            throw IllegalArgumentException(
                "Kontakt nie może mieć relation='self'.",
            )
        }
        val parsed = Relation.entries.firstOrNull { it.wireName == lowered }
            ?: throw IllegalArgumentException(
                "Nieznana relacja: $relation.",
            )
        user.relation = parsed
        return user
    }

    fun setEnabled(userId: String, enabled: Boolean): User {
        val user = requireAny(userId)
        user.enabled = enabled
        return user
    }

    /** Flaga psów Przypała; właściciel oznacza dowolny kontakt u siebie. */
    fun setDogFlag(
        userId: String,
        flagged: Boolean = true,
        alertDistanceM: Double? = null,
    ): User {
        val user = get(userId)
            ?: throw IllegalArgumentException(
                "Użytkownik '${userId.lowercase()}' nie istnieje " +
                    "w książce adresowej.",
            )
        if (alertDistanceM != null && !(alertDistanceM > 0)) {
            throw IllegalArgumentException(
                "Dystans alertu musi być dodatni: " +
                    "${formatDistance(alertDistanceM)}.",
            )
        }
        user.dogFlag = flagged
        if (alertDistanceM != null) user.alertDistanceM = alertDistanceM
        return user
    }

    /**
     * Rozpoznaje użytkownika (właściciela albo kontakt) po adresie
     * sieciowym. Zapis phone:/msisdn: rozpoznaje po numerze telefonu,
     * tak samo jak findByPhone. Zwraca null, gdy adresu nie ma w książce.
     */
    fun findByNetworkId(value: String): User? {
        val canonical = normalizeNetworkId(value)
        if (!isPrimaryNetworkId(canonical)) {
            return findByPhone(canonical)
        }
        for (user in everyone()) {
            if (user.networkId == canonical) return user
        }
        return null
    }

    /** Rozpoznaje użytkownika po numerze telefonu (E.164, 9 cyfr, phone:). */
    fun findByPhone(value: String): User? {
        val phone = normalizePhoneNumber(value)
        for (user in everyone()) {
            if (user.phone == phone) return user
        }
        return null
    }

    /**
     * Rozwiązuje selektor na jednego użytkownika książki: id, adres
     * sieciowy (MAC/IP/pager:/imsi:/...) albo numer telefonu
     * (+48..., 9 cyfr, phone:/msisdn:). Zwraca null dla all/noone
     * i nieznanego selektora; nieprawidłowy adres/numer zgłasza
     * IllegalArgumentException.
     */
    fun resolveUser(selector: String): User? {
        val raw = selector.trim()
        if (raw.isEmpty()) return null
        val lowered = raw.lowercase()
        if (lowered == USER_ALL || lowered == USER_NOONE) return null
        val byId = getAny(lowered)
        if (byId != null) return byId
        // Goły numer satelitarny (+8816...) to podstawowe ID satphone:,
        // nie alternatywny telefon — szukamy po adresie sieciowym,
        // jak w Pythonie (_find_by_selector najpierw network_id).
        if (raw.startsWith('+') && detectSatelliteNetwork(raw) != null) {
            return findByNetworkId(raw)
        }
        if (lowered.startsWith("phone:") || lowered.startsWith("phone=") ||
            lowered.startsWith("msisdn:") || lowered.startsWith("msisdn=") ||
            raw.startsWith('+') ||
            Regex("""\d{9}""").matches(raw.replace(Regex("""[\s\-()]"""), ""))
        ) {
            return findByPhone(raw)
        }
        // Gołe słowo to id użytkownika: nieznane id zwraca null,
        // a nie błąd formatu adresu sieciowego.
        if (Regex("""[a-z0-9][a-z0-9_-]*""", RegexOption.IGNORE_CASE)
                .matches(raw)
        ) {
            return null
        }
        return findByNetworkId(raw)
    }

    /**
     * Zwraca znajomego albo odmawia — obcy nie może się połączyć.
     * Selektor: id, adres sieciowy albo numer telefonu. Sam numer
     * nie daje prawa połączenia: liczy się friend+enabled w książce.
     */
    fun requireFriend(selector: String): User {
        val user = resolveUser(selector)
            ?: throw IllegalArgumentException(
                "Brak połączenia: '$selector' nie jest zdefiniowany " +
                    "w książce adresowej.",
            )
        if (user.id == selfUser.id) {
            throw IllegalArgumentException(
                "Brak połączenia: nie możesz połączyć się sam ze sobą.",
            )
        }
        if (user.relation != Relation.FRIEND) {
            throw IllegalArgumentException(
                "Brak połączenia: użytkownik '${user.id}' nie jest " +
                    "oznaczony jako znajomy " +
                    "(relation=${user.relation.wireName}).",
            )
        }
        if (!user.enabled) {
            throw IllegalArgumentException(
                "Brak połączenia: znajomy '${user.id}' jest wyłączony " +
                    "(enabled=false).",
            )
        }
        return user
    }

    /**
     * Rozwija selektor na listę znajomych:
     *   "all"   -> wszyscy aktywni znajomi,
     *   "noone" -> pusta lista,
     *   id / adres sieciowy / numer telefonu -> jeden znajomy
     *   (reguła książki adresowej, requireFriend).
     */
    fun resolveSelection(selector: String): List<User> {
        val lowered = selector.trim().lowercase()
        if (lowered == USER_ALL) return friends()
        if (lowered == USER_NOONE) return emptyList()
        return listOf(requireFriend(selector))
    }

    private fun everyone(): List<User> =
        listOf(selfUser) + usersById.values

    private fun requireAny(userId: String): User =
        getAny(userId)
            ?: throw IllegalArgumentException(
                "Użytkownik '${userId.lowercase()}' nie istnieje " +
                    "w książce adresowej.",
            )

    // Unikalność podstawowego adresu i numeru telefonu w całej książce
    // (właściciel + kontakty). ignoreId pomija samego użytkownika
    // przy zmianie jego własnego adresu/numeru.
    private fun validateUnique(candidate: User, ignoreId: String?) {
        for (user in everyone()) {
            if (user.id == ignoreId || user === candidate) continue
            if (candidate.networkId != null &&
                user.networkId == candidate.networkId
            ) {
                throw IllegalArgumentException(
                    "Adres sieciowy ${candidate.networkId} jest " +
                        "przypisany do dwóch użytkowników: ${user.id} " +
                        "i ${candidate.id}. Adres musi być unikalny.",
                )
            }
            if (candidate.phone != null && user.phone == candidate.phone) {
                throw IllegalArgumentException(
                    "Numer telefonu ${candidate.phone} jest przypisany " +
                        "do dwóch użytkowników: ${user.id} " +
                        "i ${candidate.id}. Numer musi być unikalny " +
                        "w książce.",
                )
            }
        }
    }

    companion object {
        /**
         * Książka z mapy (odpowiednik fromJSON z Node):
         * {self: {...}, users: [{...}, ...]}.
         */
        fun fromMap(data: Map<String, Any?>): AddressBook {
            val selfData = asStringMap(data["self"])
                ?: throw IllegalArgumentException(
                    "Książka adresowa musi mieć pole 'self'.",
                )
            val selfUser = User.fromMap(selfData, isSelf = true)
            val book = AddressBook(selfUser)
            val entries = data["users"]
            if (entries != null) {
                if (entries !is List<*>) {
                    throw IllegalArgumentException(
                        "Pole 'users' książki adresowej musi być listą.",
                    )
                }
                for (entry in entries) {
                    val entryMap = asStringMap(entry)
                        ?: throw IllegalArgumentException(
                            "Każdy użytkownik musi mieć pole 'id'.",
                        )
                    book.addUser(User.fromMap(entryMap))
                }
            }
            return book
        }

        @Suppress("UNCHECKED_CAST")
        private fun asStringMap(value: Any?): Map<String, Any?>? =
            value as? Map<String, Any?>
    }
}
