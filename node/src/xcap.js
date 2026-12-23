// Klient XCAP (RFC 4825) — resource-lists (RFC 4826) i pres-rules
// (RFC 5025), zero zależności, transport wstrzykiwany.
//
// Prywatność i zgoda, jak w reszcie komunikatora:
//   - domyślnie WYŁĄCZONY: bez świadomej konfiguracji (URL serwera
//     XCAP + użytkownik) klient nic nie robi i nie woła transportu;
//   - nic nie leci samo: jedyne operacje sieciowe to jawne wywołania
//     get*/put* przez lokalnego właściciela własnego konta
//     (owner/root u siebie; brak globalnego administratora i nikt
//     z zewnątrz nie ma ROOT_PERMISSION w cudzym systemie),
//     nie ma auto-synchronizacji;
//   - z podaną bramką zgody nadawcy (opcja consent, sender-consent.js)
//     operacje są transmisją w tle: bez świadomego włączenia zgody
//     na XCAP (zgoda wlacz xcap) klient nic nie wysyła;
//   - pres-rules mapują się na friend+enabled: allow tylko dla
//     aktywnego znajomego z książki, każdy inny (kontakt, wyłączony,
//     zablokowany, obcy spoza książki) dostaje odmowę — reguła allow
//     z serwera dla obcego nie omija książki adresowej;
//   - ID nie trafia do telemetrii (ten port telemetrii nie ma)
//     i nie jest logowane.
//
// XML: własny minimalny builder/parser TYLKO dla formatów
// resource-lists i pres-rules (regex + escapowanie encji), bez
// zewnętrznego parsera. To nie jest ogólny parser XML: obsługuje
// elementy entry/display-name oraz rule/one/sub-handling, atrybuty
// w dowolnej kolejności, cudzysłowy pojedyncze i podwójne, prefiksy
// przestrzeni nazw i encje XML. Dokumenty o innej strukturze mogą
// nie zostać rozpoznane — prawdziwy serwer IMS/XCAP jest
// nieprzetestowany (testy używają transportu pamięciowego
// i atrapy fetch).

import { normalizeNetworkId } from './network-id.js';

export const XCAP_RESOURCE_LISTS_AUID = 'resource-lists';
export const XCAP_PRES_RULES_AUID = 'pres-rules';
export const XCAP_RESOURCE_LISTS_CONTENT_TYPE = 'application/resource-lists+xml';
export const XCAP_PRES_RULES_CONTENT_TYPE = 'application/auth-policy+xml';

const PRES_ACTIONS = Object.freeze(['allow', 'block', 'polite-block', 'confirm']);

// --- escapowanie XML -------------------------------------------------------

function escapeXmlText(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function escapeXmlAttr(value) {
  return escapeXmlText(value)
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

function unescapeXml(value) {
  return String(value).replace(
    /&(#x[0-9A-Fa-f]+|#\d+|amp|lt|gt|quot|apos);/g,
    (whole, entity) => {
      switch (entity) {
        case 'amp': return '&';
        case 'lt': return '<';
        case 'gt': return '>';
        case 'quot': return '"';
        case 'apos': return "'";
        default: {
          const code = entity.startsWith('#x')
            ? parseInt(entity.slice(2), 16)
            : Number(entity.slice(1));
          return Number.isFinite(code) ? String.fromCodePoint(code) : whole;
        }
      }
    },
  );
}

function attributeValue(attrs, name) {
  const match = new RegExp(
    `(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)')`,
  ).exec(attrs);
  if (!match) return null;
  return unescapeXml(match[1] ?? match[2] ?? '');
}

// --- resource-lists (lista kontaktów) -------------------------------------

function contactUri(contact) {
  if (typeof contact === 'string') return contact;
  return contact?.uri ?? contact?.identity ?? contact?.id ?? null;
}

function contactDisplayName(contact) {
  if (!contact || typeof contact === 'string') return null;
  return contact.displayName ?? contact.display_name ?? contact.name ?? null;
}

/**
 * Buduje dokument resource-lists XML z kontaktów
 * [{uri, displayName?}] (albo samych stringów URI).
 */
export function buildResourceListsXml(contacts, { listName = 'friends' } = {}) {
  if (!Array.isArray(contacts)) {
    throw new Error('Lista kontaktów XCAP musi być tablicą.');
  }
  const entries = contacts.map((contact) => {
    const uri = contactUri(contact);
    if (!uri || typeof uri !== 'string' || !uri.trim()) {
      throw new Error('Kontakt XCAP musi mieć niepuste uri.');
    }
    const displayName = contactDisplayName(contact);
    const inner = displayName
      ? `<display-name>${escapeXmlText(displayName)}</display-name>`
      : '';
    return `    <entry uri="${escapeXmlAttr(uri.trim())}">${inner}</entry>`;
  });
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<resource-lists xmlns="urn:ietf:params:xml:ns:resource-lists">',
    `  <list name="${escapeXmlAttr(listName)}">`,
    ...entries,
    '  </list>',
    '</resource-lists>',
    '',
  ].join('\n');
}

/**
 * Parsuje dokument resource-lists XML na [{uri, displayName}].
 * Minimalny parser tylko dla tego formatu (patrz nagłówek pliku);
 * displayName jest null, gdy dokument go nie zawiera.
 */
export function parseResourceListsXml(xml) {
  if (typeof xml !== 'string') {
    throw new Error('Dokument resource-lists musi być stringiem XML.');
  }
  const contacts = [];
  const entryRe = /<(?:[A-Za-z_][\w.-]*:)?entry\b([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:[A-Za-z_][\w.-]*:)?entry\s*>)/g;
  for (const match of xml.matchAll(entryRe)) {
    const uri = attributeValue(match[1], 'uri');
    if (!uri) continue;
    let displayName = null;
    const nameMatch = /<(?:[A-Za-z_][\w.-]*:)?display-name\b[^>]*>([\s\S]*?)<\/(?:[A-Za-z_][\w.-]*:)?display-name\s*>/
      .exec(match[2] ?? '');
    if (nameMatch) displayName = unescapeXml(nameMatch[1].trim());
    contacts.push({ uri, displayName });
  }
  return contacts;
}

// --- pres-rules -------------------------------------------------------------

// Tożsamość użytkownika książki w dokumentach XCAP: adres SIP/XCAP
// jako sip:uzytkownik@domena, inaczej podstawowe ID albo id.
function identityForUser(user) {
  const networkId = user?.networkId ?? null;
  if (networkId?.startsWith('xcap:')) return `sip:${networkId.slice(5)}`;
  if (networkId?.startsWith('sip:')) return networkId;
  return networkId ?? user?.id ?? null;
}

/** Kontakty resource-lists z książki adresowej (bez właściciela). */
export function contactsFromAddressBook(book) {
  return [...book.users.values()].map((user) => ({
    uri: identityForUser(user),
    displayName: user.displayName ?? null,
  }));
}

/**
 * Reguły pres-rules z książki adresowej: allow TYLKO dla
 * friend+enabled, block dla każdego innego kontaktu (kontakt bez
 * połączenia, znajomy wyłączony, zablokowany). Właściciel pomijany.
 */
export function presRulesFromAddressBook(book) {
  return [...book.users.values()].map((user) => ({
    id: `${user.canConnect ? 'allow' : 'block'}-${user.id}`,
    identity: identityForUser(user),
    action: user.canConnect ? 'allow' : 'block',
  }));
}

/**
 * Buduje dokument pres-rules XML z reguł
 * [{identity, action, id?}], action: allow/block/polite-block/confirm.
 */
export function buildPresRulesXml(rules) {
  if (!Array.isArray(rules)) {
    throw new Error('Reguły pres-rules muszą być tablicą.');
  }
  const blocks = rules.map((rule, index) => {
    const identity = rule?.identity ?? rule?.uri ?? null;
    const action = String(rule?.action ?? '').toLowerCase();
    if (!identity || typeof identity !== 'string' || !identity.trim()) {
      throw new Error('Reguła pres-rules musi mieć tożsamość (identity).');
    }
    if (!PRES_ACTIONS.includes(action)) {
      throw new Error(
        `Nieznana akcja pres-rules: ${JSON.stringify(rule?.action)} `
        + `(dozwolone: ${PRES_ACTIONS.join('/')}).`,
      );
    }
    const ruleId = String(rule.id ?? `rule-${index + 1}`)
      .replace(/[^A-Za-z0-9._-]/g, '-');
    return [
      `  <cr:rule id="${escapeXmlAttr(ruleId)}">`,
      '    <cr:conditions>',
      '      <cr:identity>',
      `        <cr:one id="${escapeXmlAttr(identity.trim())}"/>`,
      '      </cr:identity>',
      '    </cr:conditions>',
      '    <cr:actions>',
      `      <pr:sub-handling>${action}</pr:sub-handling>`,
      '    </cr:actions>',
      '    <cr:transformations/>',
      '  </cr:rule>',
    ].join('\n');
  });
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<cr:ruleset xmlns:cr="urn:ietf:params:xml:ns:common-policy"'
      + ' xmlns:pr="urn:ietf:params:xml:ns:pres-rules">',
    ...blocks,
    '</cr:ruleset>',
    '',
  ].join('\n');
}

/** Buduje pres-rules XML wprost z książki (friend+enabled = allow). */
export function buildPresRulesFromAddressBook(book) {
  return buildPresRulesXml(presRulesFromAddressBook(book));
}

/**
 * Parsuje dokument pres-rules XML na [{id, identity, action}].
 * Minimalny parser tylko dla tego formatu (patrz nagłówek pliku);
 * reguły bez tożsamości albo ze znaną akcją są pomijane.
 */
export function parsePresRulesXml(xml) {
  if (typeof xml !== 'string') {
    throw new Error('Dokument pres-rules musi być stringiem XML.');
  }
  const rules = [];
  const ruleRe = /<(?:[A-Za-z_][\w.-]*:)?rule\b([^>]*?)>([\s\S]*?)<\/(?:[A-Za-z_][\w.-]*:)?rule\s*>/g;
  for (const match of xml.matchAll(ruleRe)) {
    const oneMatch = /<(?:[A-Za-z_][\w.-]*:)?one\b([^>]*?)\/?>/.exec(match[2]);
    const identity = oneMatch ? attributeValue(oneMatch[1], 'id') : null;
    const actionMatch = /<(?:[A-Za-z_][\w.-]*:)?sub-handling\b[^>]*>([\s\S]*?)<\/(?:[A-Za-z_][\w.-]*:)?sub-handling\s*>/
      .exec(match[2]);
    const action = actionMatch
      ? unescapeXml(actionMatch[1].trim()).toLowerCase()
      : null;
    if (!identity || !PRES_ACTIONS.includes(action)) continue;
    rules.push({
      id: attributeValue(match[1], 'id'),
      identity,
      action,
    });
  }
  return rules;
}

// Porównanie tożsamości bez prefiksu sip:/xcap:, domena małymi.
function normalizeIdentity(identity) {
  let text = String(identity ?? '').trim();
  text = text.replace(/^(?:sip|xcap):/i, '');
  const at = text.lastIndexOf('@');
  if (at > 0) text = `${text.slice(0, at)}@${text.slice(at + 1).toLowerCase()}`;
  return text;
}

/**
 * Akcja pres-rules dla tożsamości; brak reguły = odmowa ('block'),
 * a block wygrywa z allow przy sprzecznych regułach.
 */
export function evaluatePresRules(rules, identity) {
  const wanted = normalizeIdentity(identity);
  let result = 'block';
  for (const rule of rules ?? []) {
    if (normalizeIdentity(rule.identity) !== wanted) continue;
    if (rule.action === 'block') return 'block';
    result = rule.action;
  }
  return result;
}

/**
 * Czy tożsamość może widzieć prezencję: reguła allow ORAZ — gdy
 * podano książkę — wpis friend+enabled w książce. Samo allow
 * z serwera dla obcego nie wystarcza.
 */
export function presRulesAllow(rules, identity, book = null) {
  if (evaluatePresRules(rules, identity) !== 'allow') return false;
  if (!book) return true;
  const wanted = normalizeIdentity(identity);
  for (const user of book.users.values()) {
    const candidates = [user.id, user.networkId, identityForUser(user)];
    if (candidates.some((c) => c && normalizeIdentity(c) === wanted)) {
      return user.canConnect === true;
    }
  }
  // Tożsamość spoza książki: obcy, odmowa mimo reguły allow.
  return false;
}

// --- transporty --------------------------------------------------------------

/**
 * Transport pamięciowy do testów/demo: dokumenty w Map, każde
 * wywołanie zapisane w calls. Nic nie wychodzi do sieci.
 * Interfejs transportu: request({method, url, headers, body})
 * -> {status, headers, body}.
 */
export class InMemoryXcapTransport {
  constructor(seed = {}) {
    this.documents = new Map();
    this.calls = [];
    this.counter = 0;
    for (const [url, value] of Object.entries(seed)) {
      this.documents.set(url, typeof value === 'string'
        ? { body: value, contentType: null, etag: '"seed"' }
        : { ...value });
    }
  }

  async request({ method, url, headers = {}, body = null }) {
    this.calls.push({ method, url, headers: { ...headers }, body });
    if (method === 'GET') {
      const doc = this.documents.get(url);
      if (!doc) return { status: 404, headers: {}, body: '' };
      return {
        status: 200,
        headers: { etag: doc.etag, 'content-type': doc.contentType },
        body: doc.body,
      };
    }
    if (method === 'PUT') {
      const existed = this.documents.has(url);
      this.counter += 1;
      const etag = `"mem-${this.counter}"`;
      this.documents.set(url, {
        body: body ?? '',
        contentType: headers['Content-Type'] ?? null,
        etag,
      });
      return { status: existed ? 200 : 201, headers: { etag }, body: '' };
    }
    if (method === 'DELETE') {
      const existed = this.documents.delete(url);
      return { status: existed ? 200 : 404, headers: {}, body: '' };
    }
    return { status: 405, headers: {}, body: '' };
  }
}

/**
 * Transport HTTP przez wbudowany fetch (Node >= 18), bez zależności.
 * fetch można wstrzyknąć (testy); bez niego używany jest globalny.
 * Wywoływany wyłącznie z jawnych operacji klienta.
 */
export class HttpXcapTransport {
  constructor(fetchImpl = globalThis.fetch) {
    this.fetchImpl = typeof fetchImpl === 'function'
      ? fetchImpl
      : fetchImpl?.fetch ?? globalThis.fetch;
  }

  async request({ method, url, headers = {}, body = null }) {
    if (typeof this.fetchImpl !== 'function') {
      throw new Error('Brak fetch: transport HTTP XCAP wymaga Node >= 18.');
    }
    const response = await this.fetchImpl(url, { method, headers, body });
    const text = typeof response.text === 'function'
      ? await response.text()
      : response.body ?? '';
    return { status: response.status, headers: response.headers, body: text };
  }
}

// --- klient -------------------------------------------------------------------

function headerValue(headers, name) {
  if (!headers) return null;
  if (typeof headers.get === 'function') return headers.get(name);
  if (headers instanceof Map) {
    return headers.get(name) ?? headers.get(name.toLowerCase()) ?? null;
  }
  return headers[name] ?? headers[name.toLowerCase()] ?? null;
}

/**
 * Klient XCAP. Konfiguracja świadoma i jawna:
 *   new XcapClient({ serverUrl, user, transport?, headers?, consent? })
 * serverUrl = XCAP Root URI, user = xcap:uzytkownik@domena albo
 * samo uzytkownik@domena. Bez obu pól klient jest wyłączony
 * (enabled=false) i każda operacja zgłasza błąd bez wołania
 * transportu. Bez wstrzykniętego transportu używany jest HTTP
 * przez fetch, ale dopiero przy jawnym get/put. Opcjonalna
 * bramka zgody nadawcy (consent): bez włączonej zgody na XCAP
 * każda operacja zgłasza błąd i nic nie jest wysyłane.
 */
export class XcapClient {
  constructor({
    serverUrl = null,
    baseUrl = null,
    xcapRoot = null,
    user = null,
    userId = null,
    xui = null,
    transport = null,
    headers = {},
    consent = null,
  } = {}) {
    const root = serverUrl ?? baseUrl ?? xcapRoot;
    const rawUser = user ?? userId ?? xui;
    this.transport = transport;
    this.headers = { ...headers };
    this.consent = consent;
    this.serverUrl = null;
    this.user = null; // uzytkownik@domena (XUI bez prefiksu)
    this.userId = null; // xcap:uzytkownik@domena
    if (!root || !rawUser) return; // wyłączony: brak konfiguracji
    let url;
    try {
      url = new URL(String(root).trim());
    } catch {
      throw new Error(`Nieprawidłowy URL serwera XCAP: ${JSON.stringify(root)}.`);
    }
    if (url.protocol !== 'http:' && url.protocol !== 'https:') {
      throw new Error(`URL serwera XCAP musi być http/https: ${JSON.stringify(root)}.`);
    }
    this.serverUrl = url.toString().replace(/\/+$/, '');
    const bare = String(rawUser).trim().replace(/^(?:xcap|sip):/i, '');
    // Ta sama walidacja co typ ID xcap: (domena małymi, maks. 45).
    this.userId = normalizeNetworkId(`xcap:${bare}`);
    this.user = this.userId.slice('xcap:'.length);
  }

  /** Czy klient ma kompletną konfigurację (URL serwera + użytkownik). */
  get configured() {
    return Boolean(this.serverUrl && this.user);
  }

  /** Czy operacje mogą iść: konfiguracja + zgoda nadawcy na XCAP. */
  get enabled() {
    return this.configured
      && (!this.consent || this.consent.isEnabled('xcap'));
  }

  #requireEnabled() {
    if (!this.configured) {
      throw new Error(
        'XCAP wyłączony: podaj świadomie URL serwera i użytkownika '
        + '(new XcapClient({ serverUrl, user })). Nic nie zostało wysłane.',
      );
    }
    if (this.consent && !this.consent.isEnabled('xcap')) {
      throw new Error(
        'Brak zgody nadawcy na XCAP: transmisja w tle domyślnie '
        + 'wyłączona, włącz świadomie komendą zgoda wlacz xcap. '
        + 'Nic nie zostało wysłane.',
      );
    }
  }

  #transport() {
    if (!this.transport) this.transport = new HttpXcapTransport();
    return this.transport;
  }

  /** URI dokumentu: {root}/{auid}/users/{xui}/{document} (RFC 4825). */
  documentUrl(auid, document = 'index') {
    this.#requireEnabled();
    for (const segment of [auid, document]) {
      if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(String(segment))) {
        throw new Error(`Nieprawidłowy segment URI XCAP: ${JSON.stringify(segment)}.`);
      }
    }
    return `${this.serverUrl}/${auid}/users/`
      + `${encodeURIComponent(this.user)}/${document}`;
  }

  async #request(method, auid, document, { body = null, contentType = null, etag = null } = {}) {
    this.#requireEnabled();
    const headers = { ...this.headers };
    if (contentType) {
      if (method === 'GET') headers.Accept = contentType;
      if (method === 'PUT') headers['Content-Type'] = contentType;
    }
    if (etag) headers['If-Match'] = etag;
    const transport = this.#transport();
    const request = { method, url: this.documentUrl(auid, document), headers, body };
    const response = typeof transport === 'function'
      ? await transport(request)
      : await transport.request(request);
    return {
      status: response.status,
      body: typeof response.body === 'string' ? response.body : '',
      etag: headerValue(response.headers, 'etag'),
      contentType: headerValue(response.headers, 'content-type'),
    };
  }

  /** GET dokumentu; brak dokumentu (404) -> null. */
  async getDocument(auid, document = 'index', { contentType = null } = {}) {
    const response = await this.#request('GET', auid, document, { contentType });
    if (response.status === 404) return null;
    if (response.status < 200 || response.status >= 300) {
      throw new Error(`XCAP GET ${auid}/${document}: serwer zwrócił ${response.status}.`);
    }
    return response;
  }

  /** PUT dokumentu — jedyna operacja zapisu, zawsze jawna. */
  async putDocument(auid, document = 'index', body, { contentType = null, etag = null } = {}) {
    if (typeof body !== 'string') {
      throw new Error('Dokument XCAP do wysłania musi być stringiem XML.');
    }
    const response = await this.#request('PUT', auid, document, {
      body, contentType, etag,
    });
    if (response.status < 200 || response.status >= 300) {
      throw new Error(`XCAP PUT ${auid}/${document}: serwer zwrócił ${response.status}.`);
    }
    return response;
  }

  /** Lista kontaktów z serwera; brak dokumentu -> []. */
  async getResourceLists() {
    const doc = await this.getDocument(XCAP_RESOURCE_LISTS_AUID, 'index', {
      contentType: XCAP_RESOURCE_LISTS_CONTENT_TYPE,
    });
    return doc ? parseResourceListsXml(doc.body) : [];
  }

  /** Jawny zapis listy kontaktów na serwer. */
  async putResourceLists(contacts, options = {}) {
    return this.putDocument(
      XCAP_RESOURCE_LISTS_AUID,
      'index',
      buildResourceListsXml(contacts, options),
      { contentType: XCAP_RESOURCE_LISTS_CONTENT_TYPE, etag: options.etag ?? null },
    );
  }

  /** Reguły pres-rules z serwera; brak dokumentu -> []. */
  async getPresRules() {
    const doc = await this.getDocument(XCAP_PRES_RULES_AUID, 'index', {
      contentType: XCAP_PRES_RULES_CONTENT_TYPE,
    });
    return doc ? parsePresRulesXml(doc.body) : [];
  }

  /** Jawny zapis reguł pres-rules na serwer. */
  async putPresRules(rules, { etag = null } = {}) {
    return this.putDocument(
      XCAP_PRES_RULES_AUID,
      'index',
      buildPresRulesXml(rules),
      { contentType: XCAP_PRES_RULES_CONTENT_TYPE, etag },
    );
  }

  /** Jawny zapis pres-rules z książki: allow tylko friend+enabled. */
  async putPresRulesFromAddressBook(book, options = {}) {
    return this.putPresRules(presRulesFromAddressBook(book), options);
  }
}
