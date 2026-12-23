package pl.armani.komunikator.core

// Bramka zgody nadawcy: żadna transmisja wychodząca od użytkownika
// bez jego zgody.
//
//   - Jawna komenda lokalnego właściciela (zadzwon, mysl,
//     wiadomosc, powiedz, odbierz/odrzuc/rozlacz) = zgoda na tę
//     jedną transmisję. Nie włącza niczego w tle i nie zostaje
//     na później (ExplicitPermit jest jednorazowy).
//   - Transmisje automatyczne/w tle wymagają osobnego, świadomego
//     włączenia kanału (BackgroundChannel) i domyślnie są
//     WYŁĄCZONE: kolejka myśli ze źródła automatycznego
//     (plik/zewnętrzne, dostarczana po czasie), ponowna wysyłka,
//     telemetria i XCAP. Włącza/wyłącza je tylko lokalny
//     właściciel, np. komendą CLI `zgoda wlacz|wylacz [kanal]`.
//   - Wyłączenie zgody czyści kolejkę myśli (Session.
//     disableBackgroundConsent) i nic nie wznawia się po cichu:
//     stan zgody nie jest zapisywany w rdzeniu, nowy proces /
//     nowa instancja = wszystko w tle wyłączone, a ponowne
//     włączenie nie odtwarza wyczyszczonej kolejki.
//
// Właściciel/root jest zawsze lokalny: każdy użytkownik u siebie
// jest „Armanim" swojego systemu, nie ma globalnego
// administratora i nikt z zewnątrz nie ma ROOT_PERMISSION
// w cudzym systemie. Ta bramka należy do lokalnego właściciela
// i nie ma zdalnej komendy, która mogłaby ją włączyć za niego;
// wpis w cudzej książce ani akceptacja połączenia nie dają
// zgody na transmisje w tle.
//
// Myśl wpisana jawną komendą `mysl` i czekająca w kolejce na
// akceptację odbiorcy jest tą jedną jawną transmisją, więc jej
// dostarczenie po akceptacji przechodzi bez zgody na tło.
// Kanał QUEUED_THOUGHT dotyczy myśli automatycznych (źródło
// plikowe/zewnętrzne, poll w tle), nie jawnej komendy.

/** Skąd bierze się transmisja wychodząca. */
enum class TransmissionOrigin {
    /** Jawna komenda lokalnego właściciela: zgoda na tę jedną. */
    EXPLICIT_COMMAND,

    /** Automatycznie/w tle: wymaga włączonego kanału zgody. */
    AUTOMATIC,
}

/**
 * Kanały transmisji automatycznych/w tle. Każdy włączany osobno
 * i świadomie przez lokalnego właściciela; domyślnie wyłączony.
 */
enum class BackgroundChannel(val wireName: String, val labelPl: String) {
    /** Myśli ze źródła automatycznego, kolejka dostarczana po czasie. */
    QUEUED_THOUGHT("kolejka", "kolejka myśli (automatyczna)"),

    /** Ponowna wysyłka (retry) bez nowej jawnej komendy. */
    RETRY("ponowna", "ponowna wysyłka"),

    /** Rekordy telemetrii. */
    TELEMETRY("telemetria", "telemetria"),

    /** Żądania XCAP (GET/PUT) do serwera wskazanego przez właściciela. */
    XCAP("xcap", "XCAP"),

    /**
     * Automatyczne odpowiedzi sygnalizacyjne na przychodzące
     * zaproszenie (ringing/busy). Bez tego kanału dzwonek działa
     * lokalnie, ale nic nie wychodzi, dopóki właściciel jawnie
     * nie odbierze/odrzuci (odbierz/odrzuc to jawne komendy).
     */
    SIGNALING("sygnalizacja", "automatyczne odpowiedzi sygnalizacyjne"),
    ;

    companion object {
        /** Kanał po nazwie z CLI (kolejka|ponowna|telemetria|xcap|sygnalizacja). */
        fun fromWire(value: String?): BackgroundChannel? =
            entries.firstOrNull { it.wireName == value?.trim()?.lowercase() }
    }
}

/** Transmisja zablokowana przez bramkę zgody; nic nie wysłano. */
class SenderConsentDenied(message: String) : IllegalStateException(message)

/**
 * Jednorazowa zgoda z jawnej komendy: ważna na jedną transmisję,
 * drugie użycie jest odrzucane. Nie włącza kanałów w tle.
 */
class ExplicitPermit internal constructor(val what: String) {
    var used: Boolean = false
        private set

    fun consume() {
        if (used) {
            throw SenderConsentDenied(
                "Zgoda z jawnej komendy na \"$what\" została już użyta: " +
                    "jedna komenda = jedna transmisja. Nic nie wysłano.",
            )
        }
        used = true
    }
}

/**
 * Stan zgody nadawcy lokalnego właściciela.
 *
 * Domyślnie wszystkie kanały w tle są wyłączone. [initiallyEnabled]
 * to świadoma konfiguracja lokalnego właściciela w kodzie aplikacji
 * (nie zdalna i nie zapisywana przez rdzeń); bez niej nic w tle
 * nie wychodzi. Jawne komendy przechodzą zawsze, ale tylko jako
 * ta jedna transmisja.
 */
class SenderConsent(
    initiallyEnabled: Set<BackgroundChannel> = emptySet(),
) {
    private val enabledChannels: MutableSet<BackgroundChannel> =
        initiallyEnabled.toMutableSet()

    /** Czy kanał w tle jest świadomie włączony. */
    fun isEnabled(channel: BackgroundChannel): Boolean =
        channel in enabledChannels

    /** Włączone kanały w tle (kopia). */
    fun enabled(): Set<BackgroundChannel> = enabledChannels.toSet()

    /** Świadome włączenie kanału przez lokalnego właściciela. */
    fun enable(channel: BackgroundChannel): Boolean =
        enabledChannels.add(channel)

    /** Świadome włączenie wszystkich kanałów w tle. */
    fun enableAll() {
        enabledChannels.addAll(BackgroundChannel.entries)
    }

    /**
     * Wyłączenie kanału; zwraca true, gdy był włączony.
     * Wyłączenie kolejki myśli ma dodatkowo wyczyścić kolejkę —
     * robi to Session.disableBackgroundConsent, bo kolejka należy
     * do sesji, nie do samej zgody.
     */
    fun disable(channel: BackgroundChannel): Boolean =
        enabledChannels.remove(channel)

    /** Wyłączenie wszystkich kanałów w tle naraz. */
    fun disableAll() {
        enabledChannels.clear()
    }

    /**
     * Czy transmisja może wyjść: jawna komenda zawsze (ta jedna),
     * automatyczna tylko przy włączonym kanale. Automatyczna bez
     * wskazanego kanału nigdy nie przechodzi.
     */
    fun allows(
        origin: TransmissionOrigin,
        channel: BackgroundChannel? = null,
    ): Boolean = when (origin) {
        TransmissionOrigin.EXPLICIT_COMMAND -> true
        TransmissionOrigin.AUTOMATIC ->
            channel != null && isEnabled(channel)
    }

    /**
     * Bramka przed wysyłką: rzuca [SenderConsentDenied], gdy
     * transmisja automatyczna nie ma włączonego kanału.
     * Wywołujący ma wołać ją PRZED transportem, więc zablokowana
     * transmisja nie wysyła ani bajta.
     */
    fun require(
        origin: TransmissionOrigin,
        channel: BackgroundChannel? = null,
        what: String = "transmisja",
    ) {
        if (allows(origin, channel)) return
        val hint = if (channel != null) {
            "Włącz świadomie: zgoda wlacz ${channel.wireName}."
        } else {
            "Automatyczna transmisja bez kanału zgody jest zawsze " +
                "zablokowana."
        }
        throw SenderConsentDenied(
            "Brak zgody nadawcy: $what to transmisja automatyczna/w tle" +
                (channel?.let { " (${it.labelPl})" } ?: "") +
                ", a kanał jest wyłączony (domyślnie). $hint Nic nie wysłano.",
        )
    }

    /** Jednorazowa zgoda z jawnej komendy na jedną transmisję. */
    fun issueExplicitPermit(what: String): ExplicitPermit =
        ExplicitPermit(what)

    /** Zużywa jednorazową zgodę; ponowne użycie rzuca wyjątek. */
    fun requirePermit(permit: ExplicitPermit) {
        permit.consume()
    }

    /** Stan zgody po polsku, np. do CLI `zgoda`. */
    fun statusText(): String {
        val parts = BackgroundChannel.entries.map { channel ->
            "${channel.labelPl}: " +
                if (isEnabled(channel)) "włączona" else "wyłączona"
        }
        return "Zgoda nadawcy (transmisje w tle): " +
            parts.joinToString("; ") +
            ". Jawna komenda (zadzwon/mysl/wiadomosc) = zgoda na tę " +
            "jedną transmisję, bez włączania tła."
    }
}
