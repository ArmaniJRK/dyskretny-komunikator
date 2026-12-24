//! Opcjonalna telemetria komunikatora — odpowiednik
//! telemetry.py (OpenTelemetry) w zakresie rdzenia, tylko
//! biblioteka standardowa, zero crates i bez sieci.
//!
//! Zasada prywatności (bezwzględna, jak w Pythonie): w
//! telemetrii NIE ma treści myśli ani wiadomości, próbek
//! głosu, nazw ani identyfikatorów kontaktów, adresów IP ani
//! identyfikatorów urządzeń. Dozwolone są tylko: typ
//! zdarzenia z zamkniętej listy [`KNOWN_EVENTS`], wynik
//! (ok/odrzucone/timeout/...), kanał dostarczenia
//! (headphones/v2k), tryb syntezy, źródło myśli
//! (typed/file/external), kierunek, przedział długości tekstu
//! ([`length_bucket`]), czasy i liczniki. Egzekwuje to biała
//! lista atrybutów [`sanitize_attributes`]: nieznany klucz
//! albo wartość spoza dozwolonego zbioru jest odrzucana, więc
//! treść nie ma jak trafić do rekordu nawet przez pomyłkę
//! wywołującego.
//!
//! Telemetria jest domyślnie WYŁĄCZONA. Włącza ją świadomie
//! użytkownik: opcją konstruktora ([`Telemetry::new`]) albo
//! zmienną środowiskową `COMMUNICATOR_TELEMETRY=1`
//! ([`Telemetry::from_env`] / [`configure_telemetry`]).
//! W odróżnieniu od Pythona nie ma tu eksportera
//! OpenTelemetry (konsolowego ani sieciowego OTLP) — bez
//! crates nie ma SDK, więc rekordy po sanityzacji lądują
//! wyłącznie w pamięci, w sinku `Vec` ([`Telemetry::records`]
//! / [`Telemetry::take_records`]), skąd wywołujący może je
//! sam odebrać. Nic nie wychodzi do sieci. Nie ma też
//! globalnej instancji jak w Pythonie: właściciel sesji trzyma
//! własny [`Telemetry`] i przekazuje go dalej.

use std::collections::BTreeMap;
use std::time::Instant;

/// Zmienna środowiskowa włączenia (świadoma decyzja
/// użytkownika), jak `ENV_ENABLED` w telemetry.py.
pub const ENV_ENABLED: &str = "COMMUNICATOR_TELEMETRY";

/// Nazwa usługi jak w telemetry.py (bez identyfikatora
/// instancji/urządzenia — takich w telemetrii ma nie być).
pub const SERVICE_NAME: &str = "dyskretny-komunikator";

/// Biała lista atrybutów tekstowych: klucz -> zamknięty zbiór
/// dozwolonych wartości (jak `_ALLOWED_STRING_VALUES`
/// w telemetry.py).
pub const ALLOWED_STRING_VALUES: &[(&str, &[&str])] = &[
    (
        "outcome",
        &[
            "ok",
            "accepted",
            "rejected",
            "busy",
            "ringing",
            "ended",
            "queued",
            "sent",
            "delivered",
            "blocked",
            "fallback",
            "expired",
            "cleared",
            "timeout",
            "error",
            "duplicate",
            "spam",
            "muted",
            "unmuted",
            "selected",
            "unavailable",
        ],
    ),
    ("channel", &["headphones", "v2k"]),
    (
        "mode",
        &["cloned_voice", "piper_cloned_voice", "system_tts", "text"],
    ),
    ("source", &["typed", "file", "external", "chatbot"]),
    ("direction", &["out", "in", "local"]),
    (
        "length_bucket",
        &["0", "1-10", "11-50", "51-200", "201-1000", "1000+"],
    ),
];

/// Biała lista atrybutów liczbowych (jak
/// `_ALLOWED_NUMBER_KEYS` w telemetry.py).
pub const ALLOWED_NUMBER_KEYS: &[&str] =
    &["queue_size", "duration_ms", "count", "frame_count"];

/// Typy zdarzeń: zamknięta lista nazw (jak `KNOWN_EVENTS`
/// w telemetry.py). Zdarzenie spoza listy jest odrzucane.
pub const KNOWN_EVENTS: &[&str] = &[
    "call.initiate",
    "call.incoming",
    "call.accept",
    "call.reject",
    "call.end",
    "call.remote_accept",
    "call.remote_end",
    "thought.submit",
    "thought.queued",
    "thought.delivered",
    "thought.expired",
    "thought.cleared",
    "voice.synthesis",
    "voice.channel",
    "voice.delivery",
    "message.text",
    "chatbot.message",
    "rtt.frame",
];

/// Wartość atrybutu telemetrii przed sanityzacją. `Bool`
/// istnieje po to, żeby — jak w Pythonie — wartość logiczna
/// nigdy nie przeszła jako liczba ani tekst.
#[derive(Debug, Clone, PartialEq)]
pub enum TelemetryValue {
    Text(String),
    Integer(i64),
    Float(f64),
    Bool(bool),
}

impl From<&str> for TelemetryValue {
    fn from(value: &str) -> Self {
        TelemetryValue::Text(value.to_string())
    }
}

impl From<String> for TelemetryValue {
    fn from(value: String) -> Self {
        TelemetryValue::Text(value)
    }
}

impl From<i64> for TelemetryValue {
    fn from(value: i64) -> Self {
        TelemetryValue::Integer(value)
    }
}

impl From<i32> for TelemetryValue {
    fn from(value: i32) -> Self {
        TelemetryValue::Integer(i64::from(value))
    }
}

impl From<usize> for TelemetryValue {
    fn from(value: usize) -> Self {
        // Liczniki większe od i64::MAX nie występują w rdzeniu;
        // nasycenie zamiast zawinięcia, sanityzacja i tak
        // odrzuciłaby wartość spoza białej listy kluczy.
        TelemetryValue::Integer(i64::try_from(value).unwrap_or(i64::MAX))
    }
}

impl From<f64> for TelemetryValue {
    fn from(value: f64) -> Self {
        TelemetryValue::Float(value)
    }
}

impl From<bool> for TelemetryValue {
    fn from(value: bool) -> Self {
        TelemetryValue::Bool(value)
    }
}

/// Przedział długości tekstu zamiast dokładnej liczby znaków
/// (jak `length_bucket` w telemetry.py).
pub fn length_bucket(length: usize) -> &'static str {
    match length {
        0 => "0",
        1..=10 => "1-10",
        11..=50 => "11-50",
        51..=200 => "51-200",
        201..=1000 => "201-1000",
        _ => "1000+",
    }
}

fn sanitize_entry(
    clean: &mut BTreeMap<String, TelemetryValue>,
    key: &str,
    value: &TelemetryValue,
) {
    if let Some((_, allowed)) = ALLOWED_STRING_VALUES
        .iter()
        .find(|(name, _)| *name == key)
    {
        if let TelemetryValue::Text(text) = value {
            if allowed.contains(&text.as_str()) {
                clean.insert(key.to_string(), value.clone());
            }
        }
    } else if ALLOWED_NUMBER_KEYS.contains(&key) {
        match value {
            TelemetryValue::Integer(_) => {
                clean.insert(key.to_string(), value.clone());
            }
            // Liczby nieskończone/NaN odrzucane (w Pythonie
            // float przeszedłby do spana; tu rekord w pamięci
            // ma być zawsze porównywalny i bezpieczny).
            TelemetryValue::Float(number) if number.is_finite() => {
                clean.insert(key.to_string(), value.clone());
            }
            _ => {}
        }
    }
    // Nieznany klucz (treść, nazwa, IP, ID...) odrzucany.
}

/// Zostawia tylko atrybuty z białej listy, resztę odrzuca
/// (jak `sanitize_attributes` w telemetry.py). Przy
/// powtórzonym kluczu wygrywa ostatnia wartość, jak przy
/// łączeniu dictów w Pythonie.
pub fn sanitize_attributes(
    attributes: &[(&str, TelemetryValue)],
) -> BTreeMap<String, TelemetryValue> {
    let mut clean = BTreeMap::new();
    for (key, value) in attributes {
        sanitize_entry(&mut clean, key, value);
    }
    clean
}

/// Jak [`sanitize_attributes`], ale dla mapy atrybutów
/// (np. tej, którą domknięcie [`Telemetry::span`] może
/// zmieniać w środku — treść dopisana tam też nie przejdzie).
pub fn sanitize_attribute_map(
    attributes: &BTreeMap<String, TelemetryValue>,
) -> BTreeMap<String, TelemetryValue> {
    let mut clean = BTreeMap::new();
    for (key, value) in attributes {
        sanitize_entry(&mut clean, key, value);
    }
    clean
}

/// Czy wartość zmiennej środowiskowej włącza telemetrię:
/// `1`/`true`/`yes`/`on` bez względu na wielkość liter
/// i białe znaki (jak `_env_flag` w telemetry.py).
pub fn env_flag(value: Option<&str>) -> bool {
    matches!(
        value.map(|v| v.trim().to_lowercase()).as_deref(),
        Some("1" | "true" | "yes" | "on")
    )
}

/// Jeden zapisany rekord telemetrii: nazwa zdarzenia,
/// atrybuty po sanityzacji i opcjonalny czas trwania spanu
/// (jak dict `{name, attributes, duration_ms}` z sinka
/// w telemetry.py).
#[derive(Debug, Clone, PartialEq)]
pub struct TelemetryRecord {
    pub name: String,
    pub attributes: BTreeMap<String, TelemetryValue>,
    pub duration_ms: Option<f64>,
}

/// Fasada telemetrii: rekordy zdarzeń w pamięci albo no-op.
///
/// `enabled=false` (domyślnie) oznacza, że
/// [`Telemetry::record`] i [`Telemetry::span`] nic nie
/// zapisują i komunikator działa jak dotychczas. Sink to
/// `Vec` rekordów do testów/odbioru przez wywołującego;
/// nie ma eksportera sieciowego ani konsolowego.
#[derive(Debug, Clone, Default)]
pub struct Telemetry {
    enabled: bool,
    records: Vec<TelemetryRecord>,
}

impl Telemetry {
    /// Telemetria z jawną opcją włączenia (odpowiednik flagi
    /// `--telemetry` w Pythonie). `Telemetry::new(false)` to
    /// stan domyślny: wyłączona.
    pub fn new(enabled: bool) -> Self {
        Telemetry {
            enabled,
            records: Vec::new(),
        }
    }

    /// Telemetria wyłączona (domyślnie).
    pub fn disabled() -> Self {
        Telemetry::new(false)
    }

    /// Telemetria włączona tylko, gdy zmienna
    /// `COMMUNICATOR_TELEMETRY` ma wartość `1`/`true`/`yes`/
    /// `on`; bez niej wyłączona.
    pub fn from_env() -> Self {
        Telemetry::new(env_flag(
            std::env::var(ENV_ENABLED).ok().as_deref(),
        ))
    }

    /// Czy użytkownik świadomie włączył telemetrię.
    pub fn is_enabled(&self) -> bool {
        self.enabled
    }

    /// Czy zdarzenia są faktycznie zapisywane (sink w pamięci
    /// jest zawsze dostępny, więc to samo co `is_enabled`;
    /// w Pythonie dochodził jeszcze warunek SDK/sinka).
    pub fn active(&self) -> bool {
        self.enabled
    }

    /// Powód stanu telemetrii, jak `reason` w telemetry.py.
    pub fn reason(&self) -> &'static str {
        if self.enabled {
            "telemetria włączona, odbiorca w pamięci"
        } else {
            "telemetria wyłączona (domyślnie)"
        }
    }

    /// Zapisane rekordy (po sanityzacji atrybutów).
    pub fn records(&self) -> &[TelemetryRecord] {
        &self.records
    }

    /// Odbiera zapisane rekordy i czyści sink.
    pub fn take_records(&mut self) -> Vec<TelemetryRecord> {
        std::mem::take(&mut self.records)
    }

    /// Czyści sink bez odbioru rekordów.
    pub fn clear(&mut self) {
        self.records.clear();
    }

    fn emit(
        &mut self,
        event: &str,
        attributes: BTreeMap<String, TelemetryValue>,
        duration_ms: Option<f64>,
    ) {
        self.records.push(TelemetryRecord {
            name: event.to_string(),
            attributes,
            duration_ms,
        });
    }

    /// Zapisuje zdarzenie z wynikiem i atrybutami z białej
    /// listy (jak `Telemetry.record` w telemetry.py).
    /// Wyłączona telemetria albo zdarzenie spoza
    /// [`KNOWN_EVENTS`] nic nie zapisuje; zwraca, czy rekord
    /// powstał. Atrybut `outcome` podany w `attributes`
    /// nadpisuje parametr `outcome`, jak w Pythonie.
    pub fn record(
        &mut self,
        event: &str,
        outcome: &str,
        attributes: &[(&str, TelemetryValue)],
    ) -> bool {
        if !self.active() || !KNOWN_EVENTS.contains(&event) {
            return false;
        }
        let mut all: Vec<(&str, TelemetryValue)> =
            vec![("outcome", TelemetryValue::from(outcome))];
        all.extend(attributes.iter().cloned());
        let clean = sanitize_attributes(&all);
        self.emit(event, clean, None);
        true
    }

    /// Zdarzenie ramki RTT (`rtt.frame`): WYŁĄCZNIE kierunek
    /// i przedział długości, bez treści tekstu na żywo, bez
    /// nazw/identyfikatorów i bez wyniku. Wyłączona
    /// telemetria albo kierunek spoza `out`/`in` nic nie
    /// zapisuje; zwraca, czy rekord powstał.
    pub fn record_rtt_frame(
        &mut self,
        direction: &str,
        length_chars: usize,
    ) -> bool {
        if !self.active() || !matches!(direction, "out" | "in") {
            return false;
        }
        let clean = sanitize_attributes(&[
            ("direction", TelemetryValue::from(direction)),
            (
                "length_bucket",
                TelemetryValue::from(length_bucket(length_chars)),
            ),
        ]);
        self.emit("rtt.frame", clean, None);
        true
    }

    /// Span z czasem trwania; wynik można zmienić w środku
    /// przez mapę atrybutów (jak `Telemetry.span`
    /// w telemetry.py):
    ///
    /// ```ignore
    /// telemetry.span("voice.synthesis", "ok", &[], |attrs| {
    ///     attrs.insert("outcome".into(), "error".into());
    /// });
    /// ```
    ///
    /// Atrybuty i tak przechodzą przez białą listę przy
    /// zapisie. Panika w domknięciu ustawia wynik `error`,
    /// zapisuje span i jest propagowana dalej, jak wyjątek
    /// w Pythonie.
    pub fn span<R>(
        &mut self,
        event: &str,
        outcome: &str,
        attributes: &[(&str, TelemetryValue)],
        body: impl FnOnce(&mut BTreeMap<String, TelemetryValue>) -> R,
    ) -> R {
        let started = Instant::now();
        let mut attrs: BTreeMap<String, TelemetryValue> =
            attributes
                .iter()
                .map(|(key, value)| (key.to_string(), value.clone()))
                .collect();
        attrs
            .entry("outcome".to_string())
            .or_insert_with(|| TelemetryValue::from(outcome));
        let result = std::panic::catch_unwind(
            std::panic::AssertUnwindSafe(|| body(&mut attrs)),
        );
        if result.is_err() {
            attrs.insert(
                "outcome".to_string(),
                TelemetryValue::from("error"),
            );
        }
        if self.active() && KNOWN_EVENTS.contains(&event) {
            let duration_ms =
                (started.elapsed().as_secs_f64() * 1_000_000.0).round()
                    / 1000.0;
            let clean = sanitize_attribute_map(&attrs);
            self.emit(event, clean, Some(duration_ms));
        }
        match result {
            Ok(value) => value,
            Err(payload) => std::panic::resume_unwind(payload),
        }
    }
}

/// Buduje telemetrię z opcji i środowiska (jak
/// `configure_telemetry` w telemetry.py, bez globalnej
/// instancji i bez eksportera): `enabled=None` oznacza
/// decyzję ze zmiennej `COMMUNICATOR_TELEMETRY` (domyślnie
/// wyłączone).
pub fn configure_telemetry(enabled: Option<bool>) -> Telemetry {
    match enabled {
        Some(enabled) => Telemetry::new(enabled),
        None => Telemetry::from_env(),
    }
}
