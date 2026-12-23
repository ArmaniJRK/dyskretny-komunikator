// Testy XCAP (RFC 4825): typ ID xcap:, klient wyłączony bez
// konfiguracji, round-trip resource-lists na transporcie
// pamięciowym, pres-rules mapowane na friend+enabled (obcy odmowa),
// transport HTTP na atrapie fetch. Prawdziwy serwer IMS/XCAP
// nieprzetestowany. Uruchomienie: cd node && node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  AddressBook,
  HttpXcapTransport,
  ID_TYPE_CATALOG,
  InMemoryXcapTransport,
  Relation,
  User,
  XcapClient,
  buildPresRulesXml,
  buildResourceListsXml,
  evaluatePresRules,
  isPrimaryNetworkId,
  listNetworkIdTypes,
  networkIdType,
  normalizeNetworkId,
  parsePresRulesXml,
  parseResourceListsXml,
  presRulesAllow,
  presRulesFromAddressBook,
} from '../src/index.js';

function book() {
  const addressBook = new AddressBook(new User({
    id: 'armani', relation: Relation.SELF, enabled: true,
    networkId: 'xcap:armani@example.com',
  }));
  addressBook.addUser(new User({
    id: 'bakita', displayName: 'Bakita', relation: Relation.FRIEND,
    enabled: true, networkId: 'xcap:bakita@example.com',
  }));
  addressBook.addUser(new User({
    id: 'ewa', displayName: 'Ewa', relation: Relation.ACQUAINTANCE,
    enabled: true, networkId: 'xcap:ewa@example.com',
  }));
  addressBook.addUser(new User({
    id: 'jan', displayName: 'Jan', relation: Relation.FRIEND,
    // enabled domyślnie false
    networkId: 'pager:1234567',
  }));
  addressBook.addUser(new User({
    id: 'spam', displayName: 'Spam', relation: Relation.BLOCKED,
    enabled: true, networkId: 'xcap:spam@example.com',
  }));
  return addressBook;
}

function client(transport = new InMemoryXcapTransport()) {
  return new XcapClient({
    serverUrl: 'https://xcap.example.com/xcap-root',
    user: 'xcap:armani@example.com',
    transport,
  });
}

test('typ ID xcap: kanoniczny, domena małymi, maks. 45 znaków', () => {
  assert.equal(normalizeNetworkId('xcap:Armani@Example.COM'),
    'xcap:Armani@example.com');
  assert.equal(networkIdType('xcap:armani@example.com'), 'xcap');
  assert.equal(isPrimaryNetworkId('xcap:armani@example.com'), true);
  assert.ok(listNetworkIdTypes().includes('xcap'));
  const entry = ID_TYPE_CATALOG.find((item) => item.type === 'xcap');
  assert.equal(normalizeNetworkId(entry.example), entry.example);
  // Dokładnie 45 znaków przechodzi, 46 nie.
  const exact45 = `xcap:${'a'.repeat(20)}@${'b'.repeat(15)}.com`;
  assert.equal(exact45.length, 45);
  assert.equal(normalizeNetworkId(exact45), exact45);
  assert.throws(() => normalizeNetworkId(`${exact45}x`), /maks\. 45/);
  for (const bad of [
    'xcap:armani', 'xcap:@example.com', 'xcap:armani@',
    'xcap:ar mani@example.com', 'xcap:armani@exa_mple.com',
    'xcap:armani@example.com/path', 'xcap:armani@@example.com',
  ]) {
    assert.throws(() => normalizeNetworkId(bad), Error, bad);
  }
  // Kontakt rozpoznawany po xcap ID jak po MAC.
  const addressBook = book();
  assert.equal(
    addressBook.findByNetworkId('xcap:bakita@EXAMPLE.com').id, 'bakita');
  assert.equal(
    addressBook.resolveSelection('xcap:bakita@example.com')[0].id, 'bakita');
});

test('brak konfiguracji = wyłączone i zero wywołań transportu', async () => {
  const transport = new InMemoryXcapTransport();
  for (const config of [
    {},
    { transport },
    { serverUrl: 'https://xcap.example.com', transport },
    { user: 'xcap:armani@example.com', transport },
  ]) {
    const disabled = new XcapClient(config);
    assert.equal(disabled.enabled, false);
    await assert.rejects(() => disabled.getResourceLists(), /wyłączony/);
    await assert.rejects(
      () => disabled.putResourceLists([]), /wyłączony/);
    await assert.rejects(() => disabled.getPresRules(), /wyłączony/);
    await assert.rejects(
      () => disabled.putPresRulesFromAddressBook(book()), /wyłączony/);
  }
  assert.equal(transport.calls.length, 0);
  // Nieprawidłowa kompletna konfiguracja zgłasza błąd od razu.
  assert.throws(() => new XcapClient({
    serverUrl: 'ftp://xcap.example.com', user: 'armani@example.com',
  }), /http\/https/);
  assert.throws(() => new XcapClient({
    serverUrl: 'https://xcap.example.com', user: 'bez-malpy',
  }), /XCAP/);
});

test('round-trip listy kontaktów na transporcie pamięciowym', async () => {
  const transport = new InMemoryXcapTransport();
  const xcap = client(transport);
  assert.equal(xcap.enabled, true);
  // Samo utworzenie klienta i budowanie XML nic nie wysyła.
  buildResourceListsXml([{ uri: 'sip:bakita@example.com' }]);
  assert.equal(transport.calls.length, 0);
  // Brak dokumentu na serwerze: pusta lista.
  assert.deepEqual(await xcap.getResourceLists(), []);

  const contacts = [
    { uri: 'sip:bakita@example.com', displayName: 'Bakita & <przyjaciel>' },
    { uri: 'sip:ewa@example.com', displayName: 'Ewa "E"' },
    { uri: 'pager:0123456', displayName: null },
  ];
  await xcap.putResourceLists(contacts);
  assert.deepEqual(await xcap.getResourceLists(), contacts);

  const [get1, put, get2] = transport.calls;
  assert.equal(get1.method, 'GET');
  assert.equal(put.method, 'PUT');
  assert.equal(get2.method, 'GET');
  assert.match(put.url,
    /\/resource-lists\/users\/armani%40example\.com\/index$/);
  assert.equal(put.headers['Content-Type'],
    'application/resource-lists+xml');
  // Escapowanie w XML, nie surowe znaki specjalne.
  assert.match(put.body, /Bakita &amp; &lt;przyjaciel&gt;/);
});

test('parser resource-lists: prefiksy, encje, kolejność atrybutów', () => {
  const xml = `<?xml version="1.0"?>
    <rl:resource-lists xmlns:rl="urn:ietf:params:xml:ns:resource-lists">
      <rl:list name="friends">
        <rl:entry display-name-x="1" uri='sip:a&amp;b@example.com'>
          <rl:display-name>A &amp; B</rl:display-name>
        </rl:entry>
        <entry uri="sip:bez-nazwy@example.com"/>
      </rl:list>
    </rl:resource-lists>`;
  assert.deepEqual(parseResourceListsXml(xml), [
    { uri: 'sip:a&b@example.com', displayName: 'A & B' },
    { uri: 'sip:bez-nazwy@example.com', displayName: null },
  ]);
});

test('pres-rules: allow tylko friend+enabled, obcy odmowa', async () => {
  const addressBook = book();
  const rules = presRulesFromAddressBook(addressBook);
  assert.deepEqual(rules.map((rule) => [rule.identity, rule.action]), [
    ['sip:bakita@example.com', 'allow'],
    ['sip:ewa@example.com', 'block'],
    ['pager:1234567', 'block'],
    ['sip:spam@example.com', 'block'],
  ]);

  const transport = new InMemoryXcapTransport();
  const xcap = client(transport);
  assert.deepEqual(await xcap.getPresRules(), []); // brak dokumentu
  await xcap.putPresRulesFromAddressBook(addressBook);
  const stored = await xcap.getPresRules();
  assert.deepEqual(stored.map((rule) => [rule.identity, rule.action]),
    rules.map((rule) => [rule.identity, rule.action]));
  const put = transport.calls.find((call) => call.method === 'PUT');
  assert.match(put.url, /\/pres-rules\/users\//);
  assert.equal(put.headers['Content-Type'], 'application/auth-policy+xml');

  assert.equal(evaluatePresRules(stored, 'sip:bakita@example.com'), 'allow');
  assert.equal(evaluatePresRules(stored, 'sip:ewa@example.com'), 'block');
  // Obcy spoza reguł: odmowa domyślna.
  assert.equal(evaluatePresRules(stored, 'sip:obcy@example.com'), 'block');
  assert.equal(presRulesAllow(stored, 'xcap:bakita@example.com', addressBook),
    true);
  assert.equal(presRulesAllow(stored, 'sip:ewa@example.com', addressBook),
    false);
  assert.equal(presRulesAllow(stored, 'sip:obcy@example.com', addressBook),
    false);
});

test('pres-rules z serwera nie omijają książki: allow dla obcego odrzucone', () => {
  const addressBook = book();
  // Sfałszowany/wrogi dokument: allow dla obcego i dla kontaktu Ewy.
  const forged = parsePresRulesXml(buildPresRulesXml([
    { identity: 'sip:obcy@example.com', action: 'allow' },
    { identity: 'sip:ewa@example.com', action: 'allow' },
    { identity: 'sip:bakita@example.com', action: 'allow' },
    { identity: 'sip:bakita@example.com', action: 'block' },
  ]));
  // Bez książki widać samo allow z dokumentu...
  assert.equal(presRulesAllow(forged, 'sip:obcy@example.com'), true);
  // ...ale z książką obcy i kontakt dalej odmowa.
  assert.equal(presRulesAllow(forged, 'sip:obcy@example.com', addressBook),
    false);
  assert.equal(presRulesAllow(forged, 'sip:ewa@example.com', addressBook),
    false);
  // Sprzeczne reguły: block wygrywa z allow.
  assert.equal(evaluatePresRules(forged, 'sip:bakita@example.com'), 'block');
  assert.equal(presRulesAllow(forged, 'sip:bakita@example.com', addressBook),
    false);
  assert.throws(
    () => buildPresRulesXml([{ identity: 'sip:a@b.pl', action: 'maybe' }]),
    /Nieznana akcja/);
});

test('transport HTTP: fetch tylko przy jawnym get/put', async () => {
  const calls = [];
  const fakeFetch = async (url, options) => {
    calls.push({ url, ...options });
    if (options.method === 'GET') {
      return {
        status: 200,
        headers: new Headers({ etag: '"v1"' }),
        text: async () => buildResourceListsXml([
          { uri: 'sip:bakita@example.com', displayName: 'Bakita' },
        ]),
      };
    }
    return {
      status: 201,
      headers: new Headers({ etag: '"v2"' }),
      text: async () => '',
    };
  };
  const xcap = new XcapClient({
    serverUrl: 'https://xcap.example.com/',
    user: 'armani@example.com',
    transport: new HttpXcapTransport(fakeFetch),
  });
  assert.equal(calls.length, 0); // konstruktor nic nie wysyła
  assert.deepEqual(await xcap.getResourceLists(), [
    { uri: 'sip:bakita@example.com', displayName: 'Bakita' },
  ]);
  const put = await xcap.putPresRules([
    { identity: 'sip:bakita@example.com', action: 'allow' },
  ]);
  assert.equal(put.etag, '"v2"');
  assert.equal(calls.length, 2);
  assert.equal(calls[0].method, 'GET');
  assert.equal(calls[0].headers.Accept, 'application/resource-lists+xml');
  assert.equal(calls[1].method, 'PUT');
  assert.match(calls[1].body, /sub-handling>allow</);
});
