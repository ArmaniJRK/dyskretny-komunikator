// Opcjonalna telemetria rdzenia Node.js — odpowiednik telemetry.py
// (bez OpenTelemetry SDK i bez sieci: zero zależności, tylko node:).
//
// Zasada prywatności (bezwzględna, jak w Pythonie): w telemetrii
// NIE ma treści myśli ani wiadomości, próbek głosu, nazw ani
// identyfikatorów kontaktów, adresów IP ani identyfikatorów
// urządzeń. Dozwolone są tylko: typ zdarzenia (zamknięta lista
// KNOWN_EVENTS), wynik (ok/odrzucone/timeout/...), kanał
// dostarczenia (sluchawki/v2k), tryb syntezy, źródło myśli
// (typed/file/external), przedział długości tekstu, czasy
// i liczniki. Egzekwuje to biała lista atrybutów w tym module:
// nieznany klucz albo wartość spoza dozwolonego zbioru jest po
// prostu odrzucana, więc treść nie ma jak trafić do rekordu
// nawet przez pomyłkę wywołującego.
//
// Telemetria jest domyślnie WYŁĄCZONA. Włącza ją świadomie
// użytkownik: opcją enabled: true albo zmienną środowiskową
// COMMUNICATOR_TELEMETRY=1. Rekordy idą do sinka w pamięci
// (funkcja albo tablica, np. w testach), a bez sinka lokalnie
// do konsoli — nigdy do sieci (eksporter OTLP jest w Pythonie
// i w js/ dla GUI; rdzeń Node celowo go nie ma).

/** Zmienna środowiskowa włączenia (świadoma decyzja użytkownika). */
export const ENV_ENABLED = 'COMMUNICATOR_TELEMETRY';

export const SERVICE_NAME = 'dyskretny-komunikator';

// ---------------------------------------------------------------------------
// Biała lista atrybutów: jedyne klucze i wartości, jakie mogą
// trafić do telemetrii. Wszystko inne jest odrzucane.
// (telemetry.py: _ALLOWED_STRING_VALUES / _ALLOWED_NUMBER_KEYS)
// ---------------------------------------------------------------------------

const ALLOWED_STRING_VALUES = Object.freeze({
  outcome: new Set([
    'ok', 'accepted', 'rejected', 'busy', 'ringing', 'ended',
    'queued', 'sent', 'delivered', 'blocked', 'fallback',
    'expired', 'cleared', 'timeout', 'error', 'duplicate',
    'spam', 'muted', 'unmuted', 'selected', 'unavailable',
  ]),
  channel: new Set(['headphones', 'v2k']),
  mode: new Set(['cloned_voice', 'piper_cloned_voice', 'system_tts',
    'text']),
  source: new Set(['typed', 'file', 'external']),
  direction: new Set(['out', 'in', 'local']),
  length_bucket: new Set(['0', '1-10', '11-50', '51-200',
    '201-1000', '1000+']),
});
const ALLOWED_NUMBER_KEYS = new Set([
  'queue_size', 'duration_ms', 'count', 'frame_count',
]);

/** Klucze atrybutów z białej listy (reszta jest odrzucana). */
export const ALLOWED_ATTRIBUTE_KEYS = Object.freeze([
  ...Object.keys(ALLOWED_STRING_VALUES),
  ...ALLOWED_NUMBER_KEYS,
]);

/** Typy zdarzeń: zamknięta lista (telemetry.py: KNOWN_EVENTS). */
export const KNOWN_EVENTS = Object.freeze([
  'call.initiate', 'call.incoming', 'call.accept', 'call.reject',
  'call.end', 'call.remote_accept', 'call.remote_end',
  'thought.submit', 'thought.queued', 'thought.delivered',
  'thought.expired', 'thought.cleared',
  'voice.synthesis', 'voice.channel', 'voice.delivery',
  'message.text',
  // RTT (rtt.js): tylko direction i length_bucket, bez treści.
  'rtt.frame',
]);
const KNOWN_EVENT_SET = new Set(KNOWN_EVENTS);

/** Przedział długości tekstu zamiast dokładnej liczby znaków. */
export function lengthBucket(length) {
  const value = Number(length);
  if (!Number.isFinite(value) || value <= 0) return '0';
  if (value <= 10) return '1-10';
  if (value <= 50) return '11-50';
  if (value <= 200) return '51-200';
  if (value <= 1000) return '201-1000';
  return '1000+';
}

/**
 * Zostawia tylko atrybuty z białej listy, resztę odrzuca.
 * To jest egzekwowanie zasady prywatności: treść myśli,
 * wiadomość, nazwa kontaktu, adres IP czy identyfikator
 * urządzenia nie przejdą, bo nie ma ich na liście kluczy,
 * a wartości tekstowe muszą należeć do zamkniętych zbiorów.
 */
export function sanitizeAttributes(attributes) {
  const clean = {};
  for (const [key, value] of Object.entries(attributes ?? {})) {
    if (Object.hasOwn(ALLOWED_STRING_VALUES, key)) {
      if (typeof value === 'string'
          && ALLOWED_STRING_VALUES[key].has(value)) {
        clean[key] = value;
      }
    } else if (ALLOWED_NUMBER_KEYS.has(key)
        && typeof value === 'number' && Number.isFinite(value)) {
      clean[key] = value;
    }
  }
  return clean;
}

function envFlag(value) {
  return ['1', 'true', 'yes', 'on']
    .includes(String(value ?? '').trim().toLowerCase());
}

/** Czy środowisko świadomie włącza telemetrię (COMMUNICATOR_TELEMETRY). */
export function telemetryEnabledFromEnv(environ = process.env) {
  return envFlag(environ?.[ENV_ENABLED]);
}

export class Telemetry {
  /**
   * @param {object} [options]
   * @param {boolean} [options.enabled] świadome włączenie;
   *   pominięte = decyzja ze zmiennej COMMUNICATOR_TELEMETRY
   *   (domyślnie wyłączone), jawne false wyłącza mimo zmiennej
   * @param {Function|Array} [options.sink] odbiorca rekordów
   *   w pamięci (testy): funkcja(record) albo tablica do push;
   *   bez sinka włączona telemetria pisze lokalnie do konsoli
   * @param {object} [options.environ] środowisko (testy)
   */
  constructor({ enabled, sink = null, environ = process.env } = {}) {
    this.enabled = enabled === undefined
      ? telemetryEnabledFromEnv(environ)
      : Boolean(enabled);
    this.sink = sink;
    /** Rekordy zapisane w pamięci (tylko gdy włączona). */
    this.records = [];
    this.exporter = sink ? 'memory' : 'console';
    this.reason = this.enabled
      ? (sink
        ? 'telemetria włączona, odbiorca w pamięci'
        : 'telemetria włączona, zapis lokalny (konsola)')
      : 'telemetria wyłączona (domyślnie)';
  }

  /** Czy zdarzenia są faktycznie zapisywane. */
  get active() {
    return this.enabled;
  }

  /**
   * Zapisuje zdarzenie z zamkniętej listy KNOWN_EVENTS; inne
   * nazwy są ignorowane. Atrybuty przechodzą przez białą listę.
   * Wywołanie jak w Pythonie record(name, outcome, attributes)
   * albo record(name, attributes). Wyłączona telemetria i błędy
   * sinka nigdy nie przerywają pracy komunikatora.
   */
  record(name, outcome = 'ok', attributes = {}) {
    if (!this.active || !KNOWN_EVENT_SET.has(name)) return;
    const attrs = typeof outcome === 'string'
      ? { outcome, ...attributes }
      : { outcome: 'ok', ...outcome, ...attributes };
    this.#emit(name, sanitizeAttributes(attrs), null);
  }

  /**
   * Mierzy czas wywołania callbacku (sync albo async) i zapisuje
   * zdarzenie z duration_ms; wyjątek ustawia outcome=error
   * i jest rzucany dalej, jak span() w telemetry.py.
   * Użycie: telemetry.span('voice.synthesis', {mode}, () => ...)
   * albo telemetry.span('voice.synthesis', () => ...).
   */
  span(name, attributes, callback) {
    const attrs = typeof attributes === 'function'
      ? { outcome: 'ok' }
      : { outcome: 'ok', ...attributes };
    const run = typeof attributes === 'function'
      ? attributes : callback;
    const started = performance.now();
    const finish = () => {
      if (this.active && KNOWN_EVENT_SET.has(name)) {
        const durationMs = Math.round(
          (performance.now() - started) * 1000) / 1000;
        this.#emit(name, sanitizeAttributes(attrs), durationMs);
      }
    };
    let result;
    try {
      result = run(attrs);
    } catch (error) {
      attrs.outcome = 'error';
      finish();
      throw error;
    }
    if (result && typeof result.then === 'function') {
      return result.then(
        (value) => { finish(); return value; },
        (error) => { attrs.outcome = 'error'; finish(); throw error; },
      );
    }
    finish();
    return result;
  }

  #emit(name, attributes, durationMs) {
    const record = {
      name,
      attributes: { ...attributes },
      duration_ms: durationMs,
    };
    this.records.push(record);
    try {
      if (Array.isArray(this.sink)) this.sink.push(record);
      else if (typeof this.sink === 'function') this.sink(record);
      else console.info('[telemetry]', name, record.attributes);
    } catch {
      // Telemetria nie może psuć komunikatora.
    }
  }

  /** Brak zasobów do zamknięcia (bez sieci i SDK); dla parzystości. */
  shutdown() {}
}

// ---------------------------------------------------------------------------
// Instancja procesu (nie żaden globalny administrator): domyślnie
// wyłączona, konfiguruje ją lokalny właściciel/wywołujący
// (telemetry.py: get_telemetry / set_telemetry / configure_telemetry)
// ---------------------------------------------------------------------------

let globalTelemetry = new Telemetry({ enabled: false });

export function getTelemetry() {
  return globalTelemetry;
}

export function setTelemetry(telemetry) {
  globalTelemetry = telemetry;
  return telemetry;
}

/**
 * Buduje i ustawia telemetrię procesu. enabled pominięte
 * oznacza decyzję ze zmiennej COMMUNICATOR_TELEMETRY
 * (domyślnie wyłączone).
 */
export function configureTelemetry(options = {}) {
  return setTelemetry(new Telemetry(options));
}
