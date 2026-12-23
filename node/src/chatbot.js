// Chatbot (np. DeepSeek albo lokalna Ollama) jako wyraźnie
// oznaczony BOT w rdzeniu Node — nie człowiek i nie znajomy.
//
// Zasady bez wyjątków:
//   - id "chatbot", etykieta "Chatbot (bot, nie człowiek)"; bot
//     NIE jest wpisem książki adresowej (id jest zarezerwowane
//     w address-book.js), nie ma relacji friend i reguła
//     friend+enabled go nie dotyczy, bo nie jest osobą;
//   - domyślnie WYŁĄCZONY; włącza i wyłącza go tylko lokalny
//     właściciel własnego systemu (ownerId z książki, owner/root
//     u siebie — brak globalnego administratora);
//   - rozmowa tylko z inicjatywy użytkownika: jedyna operacja to
//     ask(tekst, {token}) po jawnej komendzie użytkownika.
//     Bot nigdy nie pisze ani nie dzwoni pierwszy — ten moduł
//     celowo nie ma API inicjowania (send/call/initiate), nie ma
//     timera ani nasłuchu, a włączenie/status nic nie wysyłają;
//   - bot nie ma dostępu do książki adresowej, lokalizacji ani
//     innych rozmów: konstruktor ich nie przyjmuje, a do backendu
//     idzie tylko stały prompt systemowy, historia tej sesji
//     chatbota i bieżący tekst użytkownika — żadnych narzędzi
//     (tools), kontaktów, ID ani metadanych urządzenia;
//   - zgoda nadawcy (sender-consent.js): ask wymaga jednorazowego
//     tokenu jawnej komendy związanego z dokładnie tą treścią
//     i odbiorcą "chatbot" (grantExplicit('text',
//     {recipientId: 'chatbot', text})). Bez tokenu, z tokenem na
//     inną treść/odbiorcę albo zużytym — blokada, backend nie jest
//     wołany. Token wydaje warstwa jawnej komendy (CLI), nie bot;
//   - historia tylko w pamięci tej sesji, czyszczona przy
//     wyłączeniu, limit tekstu 1000 znaków jak wiadomość;
//   - odpowiedź jest oznaczona jako chatbot (from/label/isBot)
//     i ma głos systemowy (voice: 'system_tts'), nigdy sklonowany
//     głos użytkownika;
//   - klucz API tylko ze zmiennej środowiskowej (DEEPSEEK_API_KEY),
//     nigdy z opcji konstruktora, nigdy w statusie/logach/zipie:
//     status pokazuje co najwyżej model, rodzaj backendu,
//     endpoint bez zapytania i powód niedostępności.
//
// Backend to interfejs: obiekt z polami kind/name/model/external,
// available/reason, status() oraz async complete(messages)
// -> string (messages: [{role, content}]). Implementacje:
// FakeChatbotBackend (testy, bez sieci), DeepSeekChatbotBackend
// i OpenAICompatibleChatbotBackend (HTTP przez globalny fetch,
// Node >= 18, zero zależności), OllamaChatbotBackend (lokalnie).
// Bez klucza/endpointu backend jest niedostępny z jasnym powodem
// i ask nic nie wysyła. Treść do DeepSeek/API idzie do
// zewnętrznego dostawcy (ostrzeżenie przy włączeniu); Ollama
// lokalnie zostaje na urządzeniu.

import { SenderConsent } from './sender-consent.js';

export const CHATBOT_ID = 'chatbot';
export const CHATBOT_LABEL = 'Chatbot (bot, nie człowiek)';
export const CHATBOT_VOICE = 'system_tts';
export const MAX_CHATBOT_CHARS = 1000;
export const MAX_CHATBOT_HISTORY_MESSAGES = 20;

export const CHATBOT_SYSTEM_PROMPT = 'Jesteś chatbotem (botem, nie '
  + 'człowiekiem) w dyskretnym komunikatorze. Odpowiadaj tylko na '
  + 'wiadomość użytkownika. Nie masz dostępu do książki adresowej, '
  + 'lokalizacji ani innych rozmów i nie inicjuj kontaktu.';

export const DEEPSEEK_DEFAULT_ENDPOINT = 'https://api.deepseek.com';
export const DEEPSEEK_DEFAULT_MODEL = 'deepseek-chat';
export const OLLAMA_DEFAULT_ENDPOINT = 'http://127.0.0.1:11434';
export const OLLAMA_DEFAULT_MODEL = 'llama3.2';

// --- endpointy ---------------------------------------------------------------

// Normalizuje endpoint backendu; zwraca {url} albo {error}.
// Endpoint z danymi logowania albo zapytaniem jest odrzucany:
// klucz API nigdy nie jedzie w URL i nie trafia do statusu.
function normalizeEndpoint(raw, suffix) {
  let text = String(raw ?? '').trim();
  if (!text) return { error: 'brak endpointu backendu chatbota' };
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(text)) text = `http://${text}`;
  let url;
  try {
    url = new URL(text);
  } catch {
    return { error: 'nieprawidłowy endpoint backendu chatbota' };
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    return { error: 'endpoint backendu chatbota musi być http/https' };
  }
  if (url.username || url.password || url.search || url.hash) {
    return {
      error: 'endpoint backendu chatbota nie może zawierać danych '
        + 'logowania ani zapytania (klucz API tylko ze zmiennej '
        + 'środowiskowej)',
    };
  }
  const path = url.pathname.replace(/\/+$/, '');
  url.pathname = path.endsWith(suffix) ? path : `${path}${suffix}`;
  return { url: url.toString() };
}

async function postJson(fetchImpl, url, headers, body, backendName) {
  if (typeof fetchImpl !== 'function') {
    throw new Error(
      `Backend chatbota (${backendName}) wymaga fetch (Node >= 18). `
      + 'Nic nie zostało wysłane.',
    );
  }
  let response;
  try {
    response = await fetchImpl(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...headers },
      body: JSON.stringify(body),
    });
  } catch {
    // Bez szczegółów błędu sieci i bez klucza w komunikacie.
    throw new Error(
      `Backend chatbota (${backendName}) jest nieosiągalny. `
      + 'Sprawdź endpoint i połączenie.',
    );
  }
  if (!response || response.status < 200 || response.status >= 300) {
    // Treść odpowiedzi serwera celowo nie trafia do błędu/logów.
    throw new Error(
      `Backend chatbota (${backendName}) zwrócił HTTP `
      + `${response?.status ?? '?'}.`,
    );
  }
  try {
    return typeof response.json === 'function'
      ? await response.json()
      : JSON.parse(await response.text());
  } catch {
    throw new Error(
      `Backend chatbota (${backendName}) zwrócił nieprawidłową odpowiedź.`,
    );
  }
}

function replyText(content) {
  if (typeof content === 'string') return content;
  if (Array.isArray(content)) {
    return content
      .map((part) => (typeof part === 'string' ? part : part?.text ?? ''))
      .join('');
  }
  return '';
}

// --- backendy ----------------------------------------------------------------

/**
 * Fałszywy backend do testów/demo: bez sieci, deterministyczna
 * odpowiedź, każde wywołanie zapisane w calls (tylko w pamięci).
 */
export class FakeChatbotBackend {
  constructor({ reply = null, responder = null } = {}) {
    this.kind = 'fake';
    this.name = 'Fake (testowy, lokalny)';
    this.model = 'fake';
    this.external = false;
    this.reply = reply;
    this.responder = responder;
    this.calls = [];
  }

  get available() { return true; }

  get reason() { return null; }

  status() {
    return {
      kind: this.kind, name: this.name, model: this.model,
      external: this.external, available: true, reason: null,
      endpoint: null,
    };
  }

  async complete(messages) {
    this.calls.push(messages.map((message) => ({ ...message })));
    if (this.responder) return this.responder(messages);
    if (typeof this.reply === 'function') return this.reply(messages);
    if (this.reply !== null) return this.reply;
    const lastUser = [...messages].reverse()
      .find((message) => message.role === 'user');
    return `Fake odpowiedź na: ${lastUser?.content ?? ''}`;
  }
}

/** Backend niedostępny z jasnym powodem (np. zła konfiguracja). */
export class UnavailableChatbotBackend {
  constructor(reason, { kind = 'unavailable', name = 'niedostępny' } = {}) {
    this.kind = kind;
    this.name = name;
    this.model = null;
    this.external = true; // przy wątpliwości ostrzegaj jak zewnętrzny
    this.reason = reason;
  }

  get available() { return false; }

  status() {
    return {
      kind: this.kind, name: this.name, model: this.model,
      external: this.external, available: false, reason: this.reason,
      endpoint: null,
    };
  }

  async complete() {
    throw new Error(`Chatbot niedostępny: ${this.reason}. Nic nie zostało wysłane.`);
  }
}

/**
 * Backend zgodny z OpenAI Chat Completions (DeepSeek i podobne):
 * POST {endpoint}/chat/completions, model, messages, stream=false.
 * Klucz API wyłącznie ze zmiennej środowiskowej apiKeyEnv
 * (domyślnie OPENAI_API_KEY; DeepSeek: DEEPSEEK_API_KEY) —
 * przekazanie klucza w opcjach jest błędem, a klucz nie występuje
 * w statusie ani błędach. Endpoint i model konfigurowalne.
 */
export class OpenAICompatibleChatbotBackend {
  #apiKey;
  #fetchImpl;

  constructor({
    name = 'OpenAI-compatible API',
    kind = 'openai-compatible',
    endpoint = null,
    baseUrl = null,
    model = null,
    apiKeyEnv = 'OPENAI_API_KEY',
    requireApiKey = true,
    external = true,
    environ = process.env,
    fetchImpl = globalThis.fetch,
    ...rest
  } = {}) {
    if ('apiKey' in rest || 'key' in rest || 'token' in rest) {
      throw new Error(
        'Klucz API chatbota tylko ze zmiennej środowiskowej '
        + `(${apiKeyEnv}), nie z opcji konstruktora.`,
      );
    }
    this.kind = kind;
    this.name = name;
    this.model = model ? String(model).trim() : null;
    this.external = Boolean(external);
    this.apiKeyEnv = apiKeyEnv;
    this.requireApiKey = Boolean(requireApiKey);
    this.#apiKey = String(environ?.[apiKeyEnv] ?? '').trim() || null;
    this.#fetchImpl = fetchImpl;
    const normalized = normalizeEndpoint(
      endpoint ?? baseUrl, '/chat/completions',
    );
    this.endpoint = normalized.url ?? null;
    this.endpointError = normalized.error ?? null;
  }

  get available() {
    return Boolean(this.endpoint && this.model
      && (!this.requireApiKey || this.#apiKey)
      && typeof this.#fetchImpl === 'function');
  }

  get reason() {
    if (this.endpointError) return this.endpointError;
    if (!this.model) return 'brak modelu backendu chatbota';
    if (this.requireApiKey && !this.#apiKey) {
      return `brak klucza API w zmiennej środowiskowej ${this.apiKeyEnv} `
        + '(ustaw ją lokalnie; klucz nie jest zapisywany w repo)';
    }
    if (typeof this.#fetchImpl !== 'function') {
      return 'brak fetch (wymagany Node >= 18)';
    }
    return null;
  }

  status() {
    return {
      kind: this.kind, name: this.name, model: this.model,
      external: this.external, available: this.available,
      reason: this.reason, endpoint: this.endpoint,
      // celowo bez klucza API i bez jego fragmentu
    };
  }

  async complete(messages) {
    if (!this.available) {
      throw new Error(
        `Chatbot niedostępny: ${this.reason}. Nic nie zostało wysłane.`,
      );
    }
    const headers = this.#apiKey
      ? { Authorization: `Bearer ${this.#apiKey}` }
      : {};
    const data = await postJson(
      this.#fetchImpl, this.endpoint, headers,
      { model: this.model, messages, stream: false }, this.name,
    );
    const text = replyText(data?.choices?.[0]?.message?.content).trim();
    if (!text) {
      throw new Error(
        `Backend chatbota (${this.name}) zwrócił pustą odpowiedź.`,
      );
    }
    return text;
  }
}

/**
 * DeepSeek przez API zgodne z OpenAI. Klucz tylko z
 * DEEPSEEK_API_KEY, model domyślnie deepseek-chat
 * (DEEPSEEK_MODEL albo opcja model), endpoint konfigurowalny
 * (opcja endpoint/baseUrl albo DEEPSEEK_ENDPOINT/DEEPSEEK_BASE_URL,
 * domyślnie https://api.deepseek.com). Bez klucza niedostępny.
 */
export class DeepSeekChatbotBackend extends OpenAICompatibleChatbotBackend {
  constructor({
    endpoint = null,
    baseUrl = null,
    model = null,
    environ = process.env,
    fetchImpl = globalThis.fetch,
    ...rest
  } = {}) {
    super({
      name: 'DeepSeek',
      kind: 'deepseek',
      endpoint: endpoint ?? baseUrl
        ?? environ?.DEEPSEEK_ENDPOINT ?? environ?.DEEPSEEK_BASE_URL
        ?? DEEPSEEK_DEFAULT_ENDPOINT,
      model: model ?? environ?.DEEPSEEK_MODEL ?? DEEPSEEK_DEFAULT_MODEL,
      apiKeyEnv: 'DEEPSEEK_API_KEY',
      requireApiKey: true,
      external: true,
      environ,
      fetchImpl,
      ...rest,
    });
  }
}

/**
 * Lokalna Ollama: POST {endpoint}/api/chat, bez klucza API.
 * Endpoint domyślnie http://127.0.0.1:11434 (opcja endpoint/baseUrl
 * albo OLLAMA_ENDPOINT/OLLAMA_BASE_URL/OLLAMA_HOST), model
 * domyślnie llama3.2 (OLLAMA_MODEL albo opcja model). Treść
 * zostaje na urządzeniu, o ile endpoint jest lokalny.
 */
export class OllamaChatbotBackend {
  #fetchImpl;

  constructor({
    endpoint = null,
    baseUrl = null,
    model = null,
    environ = process.env,
    fetchImpl = globalThis.fetch,
    ...rest
  } = {}) {
    if ('apiKey' in rest || 'key' in rest || 'token' in rest) {
      throw new Error('Ollama lokalnie nie używa klucza API.');
    }
    this.kind = 'ollama';
    this.name = 'Ollama (lokalnie)';
    this.model = String(
      model ?? environ?.OLLAMA_MODEL ?? OLLAMA_DEFAULT_MODEL,
    ).trim() || null;
    const normalized = normalizeEndpoint(
      endpoint ?? baseUrl ?? environ?.OLLAMA_ENDPOINT
        ?? environ?.OLLAMA_BASE_URL ?? environ?.OLLAMA_HOST
        ?? OLLAMA_DEFAULT_ENDPOINT,
      '/api/chat',
    );
    this.endpoint = normalized.url ?? null;
    this.endpointError = normalized.error ?? null;
    // Zdalny endpoint Ollamy to już nie "zostaje na urządzeniu".
    let host = null;
    try { host = this.endpoint ? new URL(this.endpoint).hostname : null; }
    catch { host = null; }
    this.external = !['127.0.0.1', 'localhost', '::1'].includes(host);
    this.#fetchImpl = fetchImpl;
  }

  get available() {
    return Boolean(this.endpoint && this.model
      && typeof this.#fetchImpl === 'function');
  }

  get reason() {
    if (this.endpointError) return this.endpointError;
    if (!this.model) return 'brak modelu Ollamy (OLLAMA_MODEL)';
    if (typeof this.#fetchImpl !== 'function') {
      return 'brak fetch (wymagany Node >= 18)';
    }
    return null;
  }

  status() {
    return {
      kind: this.kind, name: this.name, model: this.model,
      external: this.external, available: this.available,
      reason: this.reason, endpoint: this.endpoint,
    };
  }

  async complete(messages) {
    if (!this.available) {
      throw new Error(
        `Chatbot niedostępny: ${this.reason}. Nic nie zostało wysłane.`,
      );
    }
    const data = await postJson(
      this.#fetchImpl, this.endpoint, {},
      { model: this.model, messages, stream: false }, this.name,
    );
    const text = replyText(data?.message?.content).trim();
    if (!text) {
      throw new Error('Backend chatbota (Ollama) zwrócił pustą odpowiedź.');
    }
    return text;
  }
}

/**
 * Wybór backendu ze środowiska (CLI): CHATBOT_BACKEND=
 * deepseek|ollama|fake (fake tylko jawnie, do testów/demo).
 * Bez wyboru: DeepSeek, gdy jest DEEPSEEK_API_KEY; Ollama, gdy
 * ustawiono OLLAMA_*; inaczej DeepSeek niedostępny bez klucza
 * z jasnym powodem. Nieznany wybór = backend niedostępny,
 * nie wyjątek przy starcie CLI.
 */
export function createChatbotBackendFromEnv(
  environ = process.env, { fetchImpl = globalThis.fetch } = {},
) {
  const choice = String(
    environ?.CHATBOT_BACKEND ?? environ?.COMMUNICATOR_CHATBOT_BACKEND ?? '',
  ).trim().toLowerCase();
  if (choice === 'deepseek') {
    return new DeepSeekChatbotBackend({ environ, fetchImpl });
  }
  if (choice === 'ollama') {
    return new OllamaChatbotBackend({ environ, fetchImpl });
  }
  if (choice === 'fake') return new FakeChatbotBackend();
  if (choice) {
    return new UnavailableChatbotBackend(
      `nieznany CHATBOT_BACKEND=${JSON.stringify(choice)} `
      + '(dozwolone: deepseek, ollama, fake)',
    );
  }
  if (String(environ?.DEEPSEEK_API_KEY ?? '').trim()) {
    return new DeepSeekChatbotBackend({ environ, fetchImpl });
  }
  if (environ?.OLLAMA_MODEL || environ?.OLLAMA_HOST
      || environ?.OLLAMA_BASE_URL || environ?.OLLAMA_ENDPOINT) {
    return new OllamaChatbotBackend({ environ, fetchImpl });
  }
  return new DeepSeekChatbotBackend({ environ, fetchImpl });
}

// --- chatbot -------------------------------------------------------------------

/**
 * Chatbot jako oznaczony bot. Konstruktor celowo nie przyjmuje
 * książki adresowej, lokalizacji ani innych rozmów.
 *
 * @param {object} options
 * @param {object} [options.backend] interfejs backendu (patrz
 *   nagłówek); bez backendu chatbot jest niedostępny z powodem
 * @param {SenderConsent} [options.consent] bramka zgody nadawcy;
 *   token jawnej komendy na dokładnie tę treść do "chatbot"
 *   wydaje warstwa komendy (CLI) z tej samej bramki
 * @param {string} [options.ownerId] id lokalnego właściciela
 *   (selfUser książki); tylko on włącza/wyłącza chatbota
 */
export class Chatbot {
  #history = [];

  constructor({ backend = null, consent = null, ownerId = 'owner' } = {}) {
    this.id = CHATBOT_ID;
    this.label = CHATBOT_LABEL;
    this.isBot = true;
    this.isHuman = false;
    this.voice = CHATBOT_VOICE;
    this.backend = backend ?? new UnavailableChatbotBackend(
      'brak skonfigurowanego backendu chatbota '
      + '(DeepSeek: DEEPSEEK_API_KEY, albo lokalna Ollama)',
    );
    this.consent = consent ?? new SenderConsent();
    const owner = String(ownerId ?? '').trim().toLowerCase();
    if (!owner) throw new Error('Chatbot wymaga id lokalnego właściciela.');
    this.ownerId = owner;
    this.enabled = false; // domyślnie wyłączony, zawsze
  }

  /** Tożsamość bota: wyraźnie bot, nie człowiek i nie znajomy. */
  get identity() {
    return {
      id: this.id, label: this.label, isBot: true, isHuman: false,
      relation: 'bot', voice: this.voice,
    };
  }

  /** Historia tylko tej sesji (kopia); czyszczona przy wyłączeniu. */
  history() {
    return this.#history.map((message) => ({ ...message }));
  }

  /** Stan bez treści i bez klucza API. Nic nie wysyła. */
  status() {
    const backend = typeof this.backend.status === 'function'
      ? this.backend.status()
      : {
        kind: this.backend.kind ?? 'custom',
        name: this.backend.name ?? 'backend',
        model: this.backend.model ?? null,
        external: Boolean(this.backend.external),
        available: Boolean(this.backend.available),
        reason: this.backend.reason ?? null,
        endpoint: null,
      };
    return {
      id: this.id,
      label: this.label,
      isBot: true,
      isHuman: false,
      enabled: this.enabled,
      available: Boolean(backend.available),
      reason: backend.reason ?? null,
      voice: this.voice,
      historyLength: this.#history.length,
      backend,
    };
  }

  #requireOwner(requestedBy, action) {
    if (String(requestedBy ?? '').trim().toLowerCase() !== this.ownerId) {
      throw new Error(
        `Chatbota może ${action} tylko lokalny właściciel `
        + `(${this.ownerId}). Bot pozostaje ${this.enabled ? 'włączony' : 'wyłączony'}.`,
      );
    }
  }

  /**
   * Włączenie tylko przez lokalnego właściciela. Zwraca
   * ostrzeżenie o kierunku treści (zewnętrzny dostawca API
   * kontra lokalna Ollama/fake). Samo włączenie nic nie wysyła
   * i bot nie pisze pierwszy. Backend bez klucza/endpointu
   * pozostaje niedostępny mimo włączenia (status/ask mówią czemu).
   */
  enable(requestedBy) {
    this.#requireOwner(requestedBy, 'włączyć');
    this.enabled = true;
    const { backend } = this.status();
    const direction = backend.external
      ? `Treść wysłana do backendu ${backend.name} idzie do `
        + 'zewnętrznego dostawcy API; nie wysyłaj danych, których '
        + 'nie chcesz mu ujawnić'
      : `Backend ${backend.name} jest lokalny: treść zostaje na `
        + 'urządzeniu (Ollama lokalnie; fake to tylko testy/demo, '
        + 'nie prawdziwy model)';
    let warning = `Uwaga: ${CHATBOT_LABEL}. ${direction}. Bot nie ma `
      + 'dostępu do książki adresowej, lokalizacji ani innych rozmów '
      + 'i nigdy nie pisze ani nie dzwoni pierwszy — odpowiada tylko '
      + 'na Twoją jawną komendę.';
    if (!backend.available) {
      warning += ` Backend niedostępny: ${backend.reason}.`;
    }
    return { enabled: true, warning, status: this.status() };
  }

  /** Wyłączenie przez właściciela; czyści historię sesji. */
  disable(requestedBy) {
    this.#requireOwner(requestedBy, 'wyłączyć');
    this.enabled = false;
    const cleared = this.#history.length;
    this.#history = [];
    return { enabled: false, cleared, status: this.status() };
  }

  /** Czyści historię bez wyłączania (tylko właściciel). */
  clearHistory(requestedBy) {
    this.#requireOwner(requestedBy, 'wyczyścić historię');
    const cleared = this.#history.length;
    this.#history = [];
    return cleared;
  }

  /**
   * Jedyna rozmowa z botem: tylko z inicjatywy użytkownika.
   * Wymaga włączonego chatbota, dostępnego backendu i jawnego
   * jednorazowego tokenu zgody nadawcy na dokładnie tę treść
   * do odbiorcy "chatbot" (consent.grantExplicit('text',
   * {recipientId: 'chatbot', text}) z warstwy jawnej komendy).
   * Bez tokenu blokada i backend nie jest wołany. Odpowiedź
   * oznaczona jako chatbot, głos systemowy (system_tts).
   */
  async ask(text, { token = null } = {}) {
    const cleaned = String(text ?? '').trim();
    if (!cleaned) throw new Error('Pusta wiadomość do chatbota.');
    if ([...cleaned].length > MAX_CHATBOT_CHARS) {
      throw new Error(
        `Wiadomość do chatbota za długa (maks. ${MAX_CHATBOT_CHARS} znaków).`,
      );
    }
    if (!this.enabled) {
      throw new Error(
        'Chatbot jest wyłączony (domyślnie). Włącza go tylko lokalny '
        + 'właściciel: chatbot wlacz. Nic nie zostało wysłane.',
      );
    }
    const { backend } = this.status();
    if (!backend.available) {
      throw new Error(
        `Chatbot niedostępny: ${backend.reason}. Nic nie zostało wysłane.`,
      );
    }
    // Bramka zgody przed wysyłką: token dokładnie na tę treść
    // do "chatbot", jednorazowy; brak/niezgodność = blokada.
    this.consent.authorize('text', {
      token, recipientId: CHATBOT_ID, text: cleaned,
    });
    const messages = [
      { role: 'system', content: CHATBOT_SYSTEM_PROMPT },
      ...this.history(),
      { role: 'user', content: cleaned },
    ];
    const reply = String(await this.backend.complete(messages) ?? '').trim();
    if (!reply) throw new Error('Chatbot zwrócił pustą odpowiedź.');
    this.#history.push(
      { role: 'user', content: cleaned },
      { role: 'assistant', content: reply },
    );
    this.#history = this.#history.slice(-MAX_CHATBOT_HISTORY_MESSAGES);
    return {
      from: CHATBOT_ID,
      senderId: CHATBOT_ID,
      label: CHATBOT_LABEL,
      isBot: true,
      isHuman: false,
      text: reply,
      voice: CHATBOT_VOICE, // głos systemowy, nie sklonowany głos użytkownika
      backend: {
        kind: backend.kind, name: backend.name, model: backend.model,
        external: backend.external,
      },
    };
  }

  // Celowo brak API inicjowania: bot nigdy nie pisze/dzwoni
  // pierwszy (nie ma send/call/initiate/onMessage ani timera).
}
