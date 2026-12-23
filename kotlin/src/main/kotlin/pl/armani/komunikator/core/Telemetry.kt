// Opcjonalna telemetria rdzenia Kotlin — odpowiednik telemetry.py
// i node/src/telemetry.js (czysty JVM, zero zależności, bez sieci).
//
// Zasada prywatności (bezwzględna, jak w Pythonie i Node): w telemetrii
// NIE ma treści myśli ani wiadomości, próbek głosu, nazw ani
// identyfikatorów kontaktów, adresów IP ani identyfikatorów urządzeń.
// Dozwolone są tylko: typ zdarzenia (zamknięta lista KNOWN_EVENTS),
// wynik (ok/odrzucone/timeout/...), kanał dostarczenia (sluchawki/v2k),
// tryb syntezy, źródło myśli (typed/file/external), przedział długości
// tekstu, czasy i liczniki. Egzekwuje to biała lista atrybutów w tym
// module: nieznany klucz albo wartość spoza dozwolonego zbioru jest po
// prostu odrzucana, więc treść nie ma jak trafić do rekordu nawet
// przez pomyłkę wywołującego.
//
// Telemetria jest domyślnie WYŁĄCZONA i ma podwójną bramkę:
// włącza ją świadomie lokalny właściciel (enabled = true albo
// COMMUNICATOR_TELEMETRY=1) ORAZ kanał zgody nadawcy
// (zgoda wlacz telemetria, SenderConsent.kt). Sama zmienna
// środowiskowa ani sam enabled nie wystarczą: bez zgody nadawcy
// żaden rekord nie wychodzi, także do konsoli. Rekordy idą do
// sinka w pamięci (funkcja,
// np. w testach), a bez sinka lokalnie do konsoli — nigdy do sieci
// (eksporter OTLP jest w Pythonie i w js/ dla GUI; rdzeń Kotlin celowo
// go nie ma, tak jak rdzeń Node).

package pl.armani.komunikator.core

/** Zmienna środowiskowa włączenia (świadoma decyzja użytkownika). */
const val TELEMETRY_ENV_ENABLED: String = "COMMUNICATOR_TELEMETRY"

const val TELEMETRY_SERVICE_NAME: String = "dyskretny-komunikator"

// ---------------------------------------------------------------------------
// Biała lista atrybutów: jedyne klucze i wartości, jakie mogą trafić
// do telemetrii. Wszystko inne jest odrzucane.
// (telemetry.py: _ALLOWED_STRING_VALUES / _ALLOWED_NUMBER_KEYS,
//  node/src/telemetry.js: ALLOWED_STRING_VALUES / ALLOWED_NUMBER_KEYS)
// ---------------------------------------------------------------------------

private val ALLOWED_STRING_VALUES: Map<String, Set<String>> = mapOf(
    "outcome" to setOf(
        "ok", "accepted", "rejected", "busy", "ringing", "ended",
        "queued", "sent", "delivered", "blocked", "fallback",
        "expired", "cleared", "timeout", "error", "duplicate",
        "spam", "muted", "unmuted", "selected", "unavailable",
    ),
    "channel" to setOf("headphones", "v2k"),
    "mode" to setOf("cloned_voice", "piper_cloned_voice", "system_tts", "text"),
    "source" to setOf("typed", "file", "external"),
    "direction" to setOf("out", "in", "local"),
    "length_bucket" to setOf("0", "1-10", "11-50", "51-200", "201-1000", "1000+"),
)

private val ALLOWED_NUMBER_KEYS: Set<String> = setOf(
    "queue_size", "duration_ms", "count", "frame_count",
)

/** Klucze atrybutów z białej listy (reszta jest odrzucana). */
val ALLOWED_ATTRIBUTE_KEYS: Set<String> =
    ALLOWED_STRING_VALUES.keys + ALLOWED_NUMBER_KEYS

/** Typy zdarzeń: zamknięta lista (telemetry.py / Node: KNOWN_EVENTS). */
val KNOWN_EVENTS: Set<String> = setOf(
    "call.initiate", "call.incoming", "call.accept", "call.reject",
    "call.end", "call.remote_accept", "call.remote_end",
    "thought.submit", "thought.queued", "thought.delivered",
    "thought.expired", "thought.cleared",
    "voice.synthesis", "voice.channel", "voice.delivery",
    "message.text",
    // RTT: tylko direction i length_bucket, nigdy treść (Rtt.kt).
    "rtt.frame",
)

/** Przedział długości tekstu zamiast dokładnej liczby znaków. */
fun lengthBucket(length: Int): String = when {
    length <= 0 -> "0"
    length <= 10 -> "1-10"
    length <= 50 -> "11-50"
    length <= 200 -> "51-200"
    length <= 1000 -> "201-1000"
    else -> "1000+"
}

/**
 * Zostawia tylko atrybuty z białej listy, resztę odrzuca.
 * To jest egzekwowanie zasady prywatności: treść myśli, wiadomość,
 * nazwa kontaktu, adres IP czy identyfikator urządzenia nie przejdą,
 * bo nie ma ich na liście kluczy, a wartości tekstowe muszą należeć
 * do zamkniętych zbiorów. Liczby muszą być skończone (bez NaN/Inf).
 */
fun sanitizeAttributes(attributes: Map<String, Any?>): Map<String, Any?> {
    val clean = LinkedHashMap<String, Any?>()
    for ((key, value) in attributes) {
        val allowedValues = ALLOWED_STRING_VALUES[key]
        if (allowedValues != null) {
            if (value is String && value in allowedValues) {
                clean[key] = value
            }
        } else if (key in ALLOWED_NUMBER_KEYS && value is Number) {
            val asDouble = value.toDouble()
            if (asDouble.isFinite()) clean[key] = value
        }
    }
    return clean
}

private fun envFlag(value: String?): Boolean =
    value?.trim()?.lowercase() in setOf("1", "true", "yes", "on")

/** Czy środowisko świadomie włącza telemetrię (COMMUNICATOR_TELEMETRY). */
fun telemetryEnabledFromEnv(environ: Map<String, String>): Boolean =
    envFlag(environ[TELEMETRY_ENV_ENABLED])

/**
 * Telemetria rdzenia: domyślnie wyłączona, bez eksportera sieciowego.
 *
 * @param enabled świadome włączenie; null = decyzja ze zmiennej
 *   COMMUNICATOR_TELEMETRY (domyślnie wyłączone), jawne false wyłącza
 *   mimo zmiennej.
 * @param sink odbiorca rekordów w pamięci (testy/konsola): funkcja
 *   przyjmująca rekord (Map z kluczami name/attributes/duration_ms);
 *   bez sinka włączona telemetria pisze lokalnie do konsoli.
 * @param environ środowisko (testy); domyślnie System.getenv().
 * @param consent bramka zgody nadawcy; rekordy wychodzą tylko przy
 *   włączonym kanale TELEMETRY. Session podstawia tu swoją zgodę,
 *   więc `zgoda wlacz telemetria` w CLI otwiera tę bramkę.
 */
class Telemetry(
    enabled: Boolean? = null,
    private val sink: ((Map<String, Any?>) -> Unit)? = null,
    environ: Map<String, String> = System.getenv(),
    var consent: SenderConsent = SenderConsent(),
) {
    /** Czy telemetria jest włączona (świadomie albo ze środowiska). */
    val enabled: Boolean = enabled ?: telemetryEnabledFromEnv(environ)

    private val _records = mutableListOf<Map<String, Any?>>()

    /** Rekordy zapisane w pamięci (tylko gdy włączona). */
    val records: List<Map<String, Any?>>
        get() = _records.toList()

    /** "memory" przy sinku, inaczej "console" (jak w Node). */
    val exporter: String = if (sink != null) "memory" else "console"

    /** Powód stanu, do diagnostyki (jak w Node). */
    val reason: String
        get() = when {
            !enabled -> "telemetria wyłączona (domyślnie)"
            !consent.isEnabled(BackgroundChannel.TELEMETRY) ->
                "telemetria włączona, ale brak zgody nadawcy " +
                    "(zgoda wlacz telemetria): nic nie wychodzi"
            sink != null -> "telemetria włączona, odbiorca w pamięci"
            else -> "telemetria włączona, zapis lokalny (konsola)"
        }

    /**
     * Czy zdarzenia są faktycznie zapisywane: włączona telemetria
     * i włączony kanał zgody nadawcy TELEMETRY.
     */
    val active: Boolean
        get() = enabled && consent.isEnabled(BackgroundChannel.TELEMETRY)

    /**
     * Zapisuje zdarzenie z zamkniętej listy KNOWN_EVENTS; inne nazwy są
     * ignorowane. Atrybuty przechodzą przez białą listę (klucz outcome
     * w atrybutach nadpisuje parametr outcome, jak w Node). Wyłączona
     * telemetria i błędy sinka nigdy nie przerywają pracy komunikatora.
     */
    fun record(
        name: String,
        outcome: String = "ok",
        attributes: Map<String, Any?> = emptyMap(),
    ) {
        if (!active || name !in KNOWN_EVENTS) return
        val attrs = LinkedHashMap<String, Any?>()
        attrs["outcome"] = outcome
        attrs.putAll(attributes)
        emit(name, sanitizeAttributes(attrs), null)
    }

    /**
     * Mierzy czas wywołania callbacku i zapisuje zdarzenie z duration_ms;
     * wyjątek ustawia outcome=error i jest rzucany dalej, jak span()
     * w telemetry.py / Node. Różnica względem Node: tylko synchronicznie
     * (bez coroutines i bez Promise) — callback zwraca wartość wprost.
     */
    fun <T> span(
        name: String,
        attributes: Map<String, Any?> = emptyMap(),
        callback: () -> T,
    ): T {
        val attrs = LinkedHashMap<String, Any?>()
        attrs["outcome"] = "ok"
        attrs.putAll(attributes)
        val startedNs = System.nanoTime()
        fun finish() {
            if (active && name in KNOWN_EVENTS) {
                // Zaokrąglenie do 0.001 ms, jak w Node.
                val durationMs =
                    Math.round((System.nanoTime() - startedNs) / 1_000.0) / 1000.0
                emit(name, sanitizeAttributes(attrs), durationMs)
            }
        }
        val result: T
        try {
            result = callback()
        } catch (error: Throwable) {
            attrs["outcome"] = "error"
            finish()
            throw error
        }
        finish()
        return result
    }

    private fun emit(
        name: String,
        attributes: Map<String, Any?>,
        durationMs: Double?,
    ) {
        val record: Map<String, Any?> = mapOf(
            "name" to name,
            "attributes" to attributes,
            "duration_ms" to durationMs,
        )
        _records.add(record)
        try {
            if (sink != null) {
                sink(record)
            } else {
                println("[telemetry] $name $attributes")
            }
        } catch (ignored: Throwable) {
            // Telemetria nie może psuć komunikatora.
        }
    }

    /** Brak zasobów do zamknięcia (bez sieci i SDK); dla parzystości. */
    fun shutdown() {
        // Celowo puste, jak w Node.
    }
}

// ---------------------------------------------------------------------------
// Instancja procesu (lokalna, nie żaden globalny administrator):
// domyślnie wyłączona, konfiguruje ją lokalny właściciel aplikacji
// (telemetry.py / Node: get_telemetry / set_telemetry / configure)
// ---------------------------------------------------------------------------

@Volatile
private var processTelemetry: Telemetry = Telemetry(enabled = false)

fun getTelemetry(): Telemetry = processTelemetry

fun setTelemetry(t: Telemetry): Telemetry {
    processTelemetry = t
    return t
}

/**
 * Buduje i ustawia telemetrię procesu. enabled = null oznacza decyzję
 * ze zmiennej COMMUNICATOR_TELEMETRY (domyślnie wyłączone). Bez
 * włączonego kanału zgody TELEMETRY w [consent] nic nie wychodzi.
 */
fun configureTelemetry(
    enabled: Boolean? = null,
    sink: ((Map<String, Any?>) -> Unit)? = null,
    consent: SenderConsent = SenderConsent(),
): Telemetry =
    setTelemetry(Telemetry(enabled = enabled, sink = sink, consent = consent))
