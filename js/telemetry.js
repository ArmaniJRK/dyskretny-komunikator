// Opcjonalna telemetria OpenTelemetry strony GUI komunikatora.
//
// Zasada prywatności (bezwzględna, jak w telemetry.py): w
// telemetrii NIE ma treści myśli ani wiadomości, próbek głosu,
// nazw ani identyfikatorów kontaktów, adresów IP ani
// identyfikatorów urządzeń. Dozwolone są tylko typ zdarzenia,
// wynik, kanał, tryb, źródło, przedział długości, czasy i
// liczniki. Egzekwuje to biała lista atrybutów poniżej: nieznany
// klucz albo wartość spoza dozwolonego zbioru jest odrzucana.
//
// Domyślnie WYŁĄCZONA i bez sieci. Włączenie świadomie:
//   http://127.0.0.1:8765/?telemetry=1
//   ...?telemetry=1&telemetryExporter=console
//   ...?telemetry=1&telemetryExporter=otlp&telemetryEndpoint=http://127.0.0.1:4318
// Eksporter sieciowy OTLP działa tylko z endpointem podanym
// przez użytkownika. Pakiety @opentelemetry/* są ładowane
// dynamicznie dopiero po włączeniu; brak modułu (np. przeglądarka
// bez importmapy/bundlera) nie psuje strony — telemetria spada
// wtedy do lokalnego zapisu konsolowego z tą samą białą listą.
// W Node po `npm install` w katalogu js/ działa prawdziwe SDK.

const ALLOWED_STRING_VALUES = {
  outcome: new Set([
    'ok', 'accepted', 'rejected', 'busy', 'ringing', 'ended',
    'queued', 'sent', 'delivered', 'blocked', 'fallback',
    'expired', 'cleared', 'timeout', 'error', 'duplicate',
    'spam', 'muted', 'unmuted', 'selected', 'unavailable',
  ]),
  channel: new Set(['headphones', 'v2k']),
  mode: new Set(['cloned_voice', 'piper_cloned_voice', 'system_tts', 'text']),
  source: new Set(['typed', 'file', 'external']),
  direction: new Set(['out', 'in', 'local']),
  length_bucket: new Set(['0', '1-10', '11-50', '51-200', '201-1000', '1000+']),
};
const ALLOWED_NUMBER_KEYS = new Set([
  'queue_size', 'duration_ms', 'count', 'frame_count',
]);
const KNOWN_EVENTS = new Set([
  'call.initiate', 'call.incoming', 'call.accept', 'call.reject',
  'call.end', 'call.remote_accept', 'call.remote_end',
  'thought.submit', 'thought.queued', 'thought.delivered',
  'thought.expired', 'thought.cleared',
  'voice.synthesis', 'voice.channel', 'voice.delivery',
  'message.text', 'chatbot.message', 'rtt.frame', 'gui.action',
]);

export function lengthBucket(length) {
  if (length <= 0) return '0';
  if (length <= 10) return '1-10';
  if (length <= 50) return '11-50';
  if (length <= 200) return '51-200';
  if (length <= 1000) return '201-1000';
  return '1000+';
}

export function sanitizeAttributes(attributes) {
  const clean = {};
  for (const [key, value] of Object.entries(attributes || {})) {
    if (ALLOWED_STRING_VALUES[key]) {
      if (typeof value === 'string' && ALLOWED_STRING_VALUES[key].has(value)) {
        clean[key] = value;
      }
    } else if (ALLOWED_NUMBER_KEYS.has(key)
               && typeof value === 'number' && Number.isFinite(value)) {
      clean[key] = value;
    }
  }
  return clean;
}

const noopRecorder = {
  enabled: false,
  available: false,
  reason: 'telemetria wyłączona (domyślnie)',
  record() {},
  async shutdown() {},
};

// Tworzy rejestrator telemetrii. options:
//   enabled   — świadome włączenie (domyślnie false = no-op)
//   exporter  — 'console' (domyślnie, lokalny) albo 'otlp'
//   endpoint  — endpoint OTLP podany przez użytkownika; bez
//               niego eksporter otlp nic nie wysyła
//   sink      — opcjonalny odbiorca rekordów w pamięci (testy)
export async function createTelemetry(options = {}) {
  const enabled = Boolean(options.enabled);
  if (!enabled) return noopRecorder;
  const exporterKind = (options.exporter || 'console').toLowerCase();
  const endpoint = options.endpoint || null;
  if (exporterKind === 'otlp' && !endpoint && !options.spanExporter) {
    return {
      ...noopRecorder,
      enabled: true,
      reason: 'eksporter OTLP bez endpointu użytkownika; '
        + 'telemetria wyłączona, nic nie wysyłam',
    };
  }

  let tracer = null;
  let provider = null;
  let available = false;
  let reason = 'telemetria włączona, zapis lokalny (konsola)';
  try {
    const api = await import('@opentelemetry/api');
    const sdk = await import('@opentelemetry/sdk-trace');
    let spanExporter = options.spanExporter || null;
    if (!spanExporter && exporterKind === 'otlp') {
      const otlp = await import('@opentelemetry/exporter-trace-otlp-http');
      spanExporter = new otlp.OTLPTraceExporter({
        url: endpoint.replace(/\/$/, '') + '/v1/traces',
      });
    }
    if (!spanExporter) spanExporter = new sdk.ConsoleSpanExporter();
    provider = new sdk.TracerProvider({
      spanProcessors: [new sdk.SimpleSpanProcessor({ exporter: spanExporter })],
    });
    api.trace.setGlobalTracerProvider(provider);
    tracer = api.trace.getTracer('dyskretny-komunikator-gui');
    available = true;
    reason = `telemetria włączona, eksporter ${exporterKind}`;
  } catch (err) {
    // Brak pakietów/importmapy nie może psuć GUI: zostaje lokalny
    // zapis konsolowy z białą listą atrybutów.
    reason = 'brak pakietów @opentelemetry w tym środowisku; '
      + 'telemetria tylko lokalnie w konsoli';
  }

  const sink = options.sink || null;
  return {
    enabled: true,
    available,
    reason,
    record(event, outcome = 'ok', attributes = {}) {
      if (!KNOWN_EVENTS.has(event)) return;
      const attrs = sanitizeAttributes({ outcome, ...attributes });
      if (sink) sink({ name: event, attributes: attrs });
      if (tracer) {
        tracer.startActiveSpan(event, { attributes: attrs },
          (span) => span.end());
      } else if (!sink) {
        console.info('[telemetry]', event, attrs);
      }
    },
    async shutdown() {
      if (provider) await provider.shutdown();
    },
  };
}

// Konfiguracja z parametrów URL strony GUI (?telemetry=1...).
// Bez parametru zwraca wyłączony rejestrator i nic nie ładuje.
export async function initTelemetryFromLocation(loc) {
  const search = (loc && loc.search)
    || (typeof window !== 'undefined' ? window.location.search : '');
  const params = new URLSearchParams(search || '');
  const flag = (params.get('telemetry') || '').toLowerCase();
  if (!['1', 'true', 'yes', 'on'].includes(flag)) return noopRecorder;
  return createTelemetry({
    enabled: true,
    exporter: params.get('telemetryExporter') || 'console',
    endpoint: params.get('telemetryEndpoint') || null,
  });
}
