// Bramka zgody nadawcy: żadna transmisja wychodząca od
// użytkownika bez jego zgody.
//
// Zasada (Armani, 2026-12-23):
//   - jawna komenda użytkownika (zadzwon, mysl, wiadomosc) jest
//     zgodą na tę jedną transmisję: grantExplicit(kind) wydaje
//     jednorazowy token, authorize() go zużywa przy wysyłce.
//     Token myśli czekającej w kolejce na akceptację odbiorcy
//     jest zużywany dopiero przy faktycznym dostarczeniu, więc
//     zakolejkowana jawna myśl przechodzi bez osobnego włączenia,
//     a tokenu nie da się użyć drugi raz ani do innego rodzaju.
//   - transmisje automatyczne/w tle wymagają osobnego, świadomego
//     włączenia (enable), domyślnie są wyłączone:
//       queued-thought  kolejka myśli ze źródła w tle (plik/BCI)
//                       wysyłana po czasie, bez jawnej komendy
//       retry           ponowna wysyłka / automatyczne oddzwonienie
//       telemetry       rekordy telemetrii sesji
//       xcap            operacje XCAP przez klienta ze zgodą
//   - wyłączenie (disable, komenda CLI zgoda wylacz) gasi rodzaje
//     automatyczne, unieważnia niewykorzystane tokeny i — przez
//     słuchaczy onDisable zarejestrowanych przez sesję — czyści
//     kolejkę myśli. Ponowne włączenie niczego nie wznawia po
//     cichu: wyczyszczona kolejka i unieważnione tokeny nie
//     wracają, użytkownik wysyła od nowa jawną komendą.
//
// Bramka nie zastępuje reguł książki (friend+enabled) ani
// akceptacji odbiorcy — stoi przed wysyłką, obok nich. Odpowiedzi
// protokołu połączenia (ringing/accept/reject/end) nie są
// transmisjami treści użytkownika i bramka ich nie dotyczy;
// rozłączenie działa zawsze.
//
// Token jawnej komendy może być dodatkowo związany z dokładnie
// jedną treścią i odbiorcą: grantExplicit('text',
// {recipientId: 'chatbot', text}) dla chatbota (chatbot.js).
// W tokenie jest tylko skrót SHA-256 treści, nie sama treść.
// authorize() z podanym recipientId/text wymaga zgodnego tokenu,
// a token związany nie przechodzi do innej/nieokreślonej wysyłki.

import { createHash } from 'node:crypto';

function contentHash(text) {
  return createHash('sha256').update(String(text), 'utf8').digest('hex');
}

/** Rodzaje jawne: jedna komenda = jedna transmisja (token). */
export const EXPLICIT_KINDS = Object.freeze(['call', 'thought', 'text']);

/** Rodzaje automatyczne/w tle: osobne włączenie, domyślnie off. */
export const AUTOMATIC_KINDS = Object.freeze([
  'queued-thought', 'retry', 'telemetry', 'xcap',
]);

const KIND_ALIASES = Object.freeze({
  // jawne (komendy CLI)
  call: 'call', zadzwon: 'call', polacz: 'call',
  thought: 'thought', mysl: 'thought',
  text: 'text', wiadomosc: 'text',
  // automatyczne/w tle (też polskie nazwy z CLI zgoda wlacz ...)
  'queued-thought': 'queued-thought',
  kolejka: 'queued-thought',
  'kolejka-mysli': 'queued-thought',
  retry: 'retry',
  ponowna: 'retry',
  'ponowna-wysylka': 'retry',
  telemetry: 'telemetry',
  telemetria: 'telemetry',
  xcap: 'xcap',
  // wszystkie automatyczne naraz
  all: 'all',
  automatyczne: 'all',
  wszystkie: 'all',
});

/**
 * Normalizuje nazwę rodzaju (też polskie aliasy z CLI) do postaci
 * kanonicznej albo 'all'. Nieznany rodzaj zgłasza Error — zgoda
 * nigdy nie włącza się przez literówkę.
 */
export function normalizeConsentKind(kind) {
  const key = String(kind ?? '').trim().toLowerCase()
    .replace(/ł/g, 'l')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_/g, '-');
  const canonical = KIND_ALIASES[key];
  if (!canonical) {
    throw new Error(
      `Nieznany rodzaj zgody: ${JSON.stringify(kind)}. Dostępne: `
      + 'automatyczne, kolejka, ponowna, telemetria, xcap.',
    );
  }
  return canonical;
}

export class SenderConsent {
  /**
   * @param {object} [options]
   * @param {string[]} [options.automatic] rodzaje automatyczne
   *   świadomie włączone od startu (np. ['telemetry']); domyślnie
   *   żadne — wszystko w tle jest wyłączone, dopóki użytkownik
   *   nie włączy komendą zgoda wlacz albo enable().
   */
  constructor({ automatic = [] } = {}) {
    this.enabledKinds = new Set();
    this.tokens = new Set(); // niewykorzystane tokeny jawnych komend
    this.disableListeners = [];
    for (const kind of automatic) this.enable(kind);
  }

  /** Czy rodzaj automatyczny jest świadomie włączony. */
  isEnabled(kind) {
    return this.enabledKinds.has(normalizeConsentKind(kind));
  }

  /** Stan bramki: każdy rodzaj automatyczny osobno. */
  status() {
    const automatic = {};
    for (const kind of AUTOMATIC_KINDS) {
      automatic[kind] = this.enabledKinds.has(kind);
    }
    return { automatic, pendingExplicit: this.tokens.size };
  }

  /**
   * Świadome włączenie transmisji automatycznych: enable() albo
   * enable('all') włącza wszystkie, enable('telemetria') tylko
   * jeden rodzaj. Zwraca listę włączonych rodzajów. Włączenie
   * niczego nie wznawia: kolejka wyczyszczona przy wyłączeniu
   * i unieważnione tokeny nie wracają.
   */
  enable(kind = 'all') {
    const canonical = normalizeConsentKind(kind);
    const kinds = canonical === 'all' ? [...AUTOMATIC_KINDS] : [canonical];
    for (const item of kinds) {
      if (!AUTOMATIC_KINDS.includes(item)) {
        throw new Error(
          `Rodzaj ${item} jest jawny (jedna komenda = jedna `
          + 'transmisja) i nie ma stałego włączenia.',
        );
      }
      this.enabledKinds.add(item);
    }
    return kinds;
  }

  /**
   * Wyłączenie transmisji automatycznych: disable() gasi
   * wszystkie, disable('telemetria') jeden rodzaj. Pełne
   * wyłączenie i wyłączenie kolejki unieważniają niewykorzystane
   * tokeny jawnych komend i wołają słuchaczy onDisable (sesja
   * czyści wtedy kolejkę myśli). Zwraca {disabled, cleared} —
   * cleared to wyniki słuchaczy (np. wyczyszczone myśli).
   */
  disable(kind = 'all') {
    const canonical = normalizeConsentKind(kind);
    const kinds = canonical === 'all' ? [...AUTOMATIC_KINDS] : [canonical];
    for (const item of kinds) this.enabledKinds.delete(item);
    const cleared = [];
    if (canonical === 'all' || canonical === 'queued-thought') {
      this.tokens.clear(); // bez cichego wznowienia po ponownym włączeniu
      for (const listener of this.disableListeners) {
        const result = listener(canonical);
        if (Array.isArray(result)) cleared.push(...result);
      }
    }
    return { disabled: kinds, cleared };
  }

  /**
   * Słuchacz wyłączenia (sesja: czyszczenie kolejki myśli).
   * Wołany przy pełnym wyłączeniu i wyłączeniu kolejki; zwracana
   * tablica trafia do wyniku disable(). Zwraca funkcję odpinającą.
   */
  onDisable(listener) {
    this.disableListeners.push(listener);
    return () => {
      this.disableListeners = this.disableListeners
        .filter((item) => item !== listener);
    };
  }

  /**
   * Token jednej jawnej transmisji (komenda zadzwon/mysl/
   * wiadomosc). Jednorazowy, tylko do swojego rodzaju, wydany
   * wyłącznie przez tę bramkę — podrobiony albo zużyty token
   * authorize() odrzuca. Opcjonalnie związany z dokładnie jedną
   * treścią i odbiorcą ({recipientId, text} razem, np. chatbot):
   * w tokenie ląduje tylko skrót SHA-256 treści.
   */
  grantExplicit(kind, { recipientId = null, text = null } = {}) {
    const canonical = normalizeConsentKind(kind);
    if (!EXPLICIT_KINDS.includes(canonical)) {
      throw new Error(
        `Rodzaj ${canonical} nie jest jawną komendą; transmisje `
        + 'automatyczne włącza się osobno (zgoda wlacz).',
      );
    }
    if ((recipientId === null) !== (text === null)) {
      throw new Error(
        'Token związany z treścią wymaga razem recipientId i text.',
      );
    }
    const recipient = recipientId === null
      ? null
      : String(recipientId).trim().toLowerCase();
    if (recipientId !== null && !recipient) {
      throw new Error('Token związany z treścią wymaga odbiorcy.');
    }
    const token = Object.freeze({
      kind: canonical,
      explicit: true,
      recipientId: recipient,
      contentHash: text === null ? null : contentHash(String(text).trim()),
    });
    this.tokens.add(token);
    return token;
  }

  /** Unieważnia niewykorzystany token (np. wysyłka się nie udała). */
  revoke(token) {
    this.tokens.delete(token);
  }

  /**
   * Bramka przed wysyłką. Rodzaj jawny przechodzi tylko z ważnym
   * tokenem swojej komendy (token jest zużywany); rodzaj
   * automatyczny tylko po świadomym włączeniu. Z podanym
   * {recipientId, text} token musi być związany z dokładnie tą
   * treścią i odbiorcą (chatbot); token związany nie przechodzi
   * bez tego dopasowania. Brak zgody zgłasza Error i nic nie
   * jest wysyłane.
   */
  authorize(kind, { token = null, recipientId = null, text = null } = {}) {
    const canonical = normalizeConsentKind(kind);
    if (EXPLICIT_KINDS.includes(canonical)) {
      const bound = Boolean(token?.recipientId || token?.contentHash);
      const expectsBound = recipientId !== null || text !== null;
      const matches = expectsBound
        ? Boolean(token
          && recipientId !== null && text !== null
          && token.recipientId
            === String(recipientId).trim().toLowerCase()
          && token.contentHash === contentHash(String(text).trim()))
        : !bound;
      if (token && token.kind === canonical && this.tokens.has(token)
          && matches) {
        this.tokens.delete(token); // jedna komenda = jedna transmisja
        return true;
      }
      throw new Error(
        `Brak zgody nadawcy na transmisję (${canonical}): potrzebna `
        + 'jawna komenda użytkownika (zadzwon/mysl/wiadomosc)'
        + (expectsBound
          ? ' z tokenem na dokładnie tę treść do tego odbiorcy'
          : '')
        + '. Nic nie zostało wysłane.',
      );
    }
    if (canonical === 'all') {
      throw new Error(
        'Zgoda automatyczna dotyczy konkretnego rodzaju '
        + '(kolejka/ponowna/telemetria/xcap), nie wszystkich naraz '
        + 'przy wysyłce.',
      );
    }
    if (this.enabledKinds.has(canonical)) return true;
    throw new Error(
      `Brak zgody nadawcy na transmisję automatyczną (${canonical}): `
      + 'domyślnie wyłączona, włącz świadomie komendą zgoda wlacz. '
      + 'Nic nie zostało wysłane.',
    );
  }

  /** authorize() + wykonanie wysyłki; bez zgody fn nie jest wołane. */
  guard(kind, send, options = {}) {
    this.authorize(kind, options);
    return send();
  }

  /** Jak guard(), dla wysyłki asynchronicznej (np. XCAP). */
  async guardAsync(kind, send, options = {}) {
    this.authorize(kind, options);
    return send();
  }
}
