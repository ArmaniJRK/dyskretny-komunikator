// Kluczowe testy portu Node: odpowiedniki testów Pythona i Rusta
// (obcy odrzucony, brak audio przed akceptacją, myśl po akceptacji,
// kanał V2K wyłączony przez odbiorcę, pusty tekst) oraz reguła ID
// z 2026-12-23 (adres sieciowy podstawowy, telefon alternatywny).
// Uruchomienie: cd node && node --test

import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync, appendFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

import {
  AddressBook,
  CallManager,
  CallState,
  ExternalThoughtSource,
  FakeSynthesizer,
  FileThoughtSource,
  HeadphoneChannel,
  ID_TYPE_CATALOG,
  InMemoryTransport,
  NoSynthesizer,
  Relation,
  SenderVoiceProfile,
  Session,
  ThoughtQueue,
  TypedThoughtSource,
  User,
  V2KChannel,
  VoiceDeliveryRouter,
  isPrimaryNetworkId,
  listNetworkIdTypes,
  networkIdType,
  normalizeNetworkId,
  normalizePhoneNumber,
  parseCommand,
  validateThoughtText,
} from '../src/index.js';

function book() {
  const me = new User({
    id: 'armani',
    displayName: 'Armani',
    relation: Relation.SELF,
    enabled: true,
    networkId: '02:00:00:00:00:01',
    // bez telefonu: podstawowe ID to adres sieciowy
  });
  const addressBook = new AddressBook(me);
  addressBook.addUser(new User({
    id: 'bakita',
    displayName: 'Bakita',
    relation: Relation.FRIEND,
    enabled: true,
    networkId: '02:00:00:00:00:02',
    phone: '600 100 200',
  }));
  addressBook.addUser(new User({
    id: 'ewa',
    displayName: 'Ewa',
    relation: Relation.ACQUAINTANCE,
    enabled: true,
    networkId: '02:00:00:00:00:04',
    phone: '+48600700800',
  }));
  addressBook.addUser(new User({
    id: 'spam',
    displayName: 'Spam',
    relation: Relation.BLOCKED,
    enabled: true,
  }));
  addressBook.addUser(new User({
    id: 'jan',
    displayName: 'Jan',
    relation: Relation.FRIEND,
    // enabled domyślnie false
    networkId: 'pager:1234567',
  }));
  return addressBook;
}

function router(preferred = 'headphones') {
  return new VoiceDeliveryRouter({
    headphones: new HeadphoneChannel(),
    v2k: new V2KChannel(null),
    preferred,
  });
}

function session(options = {}) {
  return new Session({
    book: book(),
    peerSelector: 'bakita',
    transport: new InMemoryTransport(),
    synthesizer: new NoSynthesizer(),
    voiceRouter: router(),
    ...options,
  });
}

// --- reguła ID: adres sieciowy podstawowy, telefon alternatywny ---

test('normalizeNetworkId: MAC, IP, pager, komórkowe, SIP', () => {
  assert.equal(normalizeNetworkId('aa-bb-cc-dd-ee-ff'), 'AA:BB:CC:DD:EE:FF');
  assert.equal(normalizeNetworkId('mac:aa:bb:cc:dd:ee:ff'), 'AA:BB:CC:DD:EE:FF');
  assert.equal(normalizeNetworkId('192.168.1.50'), '192.168.1.50');
  assert.equal(normalizeNetworkId('ip:2001:0db8:0000:0000:0000:0000:0000:0001'),
    '2001:db8::1');
  assert.equal(normalizeNetworkId('pager:1234567'), 'pager:1234567');
  // Zera wiodące capcode zachowane: 0012345 to inny adres niż 12345.
  assert.equal(normalizeNetworkId('capcode:0012345'), 'pager:0012345');
  assert.equal(normalizeNetworkId('pager=42'), 'pager:42');
  assert.equal(normalizeNetworkId('imsi:260010123456789'),
    'imsi:260010123456789');
  assert.equal(normalizeNetworkId('iccid:8948001234567890120'),
    'iccid:8948001234567890120');
  assert.equal(normalizeNetworkId('imei:356938035643809'),
    'imei:356938035643809');
  assert.equal(normalizeNetworkId('sip:armani@PBX.local'),
    'sip:armani@pbx.local');
  assert.equal(normalizeNetworkId('armani@pbx.local'), 'sip:armani@pbx.local');
  assert.equal(networkIdType('02:00:00:00:00:01'), 'mac');
  assert.equal(networkIdType('pager:123'), 'pager');
  assert.equal(networkIdType('192.168.1.1'), 'ip');
});

test('normalizeNetworkId odrzuca nieprawidłowe i niejednoznaczne ID', () => {
  assert.throws(() => normalizeNetworkId('1234567'), /Nieprawidłowe ID/);
  assert.throws(() => normalizeNetworkId('pager:12345678'), /1-7 cyfr/);
  assert.throws(() => normalizeNetworkId('pager:12a45'), /1-7 cyfr/);
  assert.throws(() => normalizeNetworkId('999.168.1.1'), /Nieprawidłowe ID/);
  assert.throws(() => normalizeNetworkId('ip:999.1.1.1'), /Nieprawidłowy adres IP/);
  assert.throws(() => normalizeNetworkId('imsi:12345'), /IMSI ma 14-15/);
  assert.throws(() => normalizeNetworkId('imei:356938035643800'), /Luhn/);
  assert.throws(() => normalizeNetworkId('iccid:8948001234567890121'), /Luhn/);
  assert.throws(() => normalizeNetworkId(''), /Nieprawidłowe ID/);
});

test('telefon: E.164, polski skrót, walidacja, typ alternatywny', () => {
  assert.equal(normalizePhoneNumber('+48 600 100 200'), '+48600100200');
  assert.equal(normalizePhoneNumber('600100200'), '+48600100200');
  assert.equal(normalizePhoneNumber('600-100-200'), '+48600100200');
  assert.equal(normalizePhoneNumber('phone:+48600100200'), '+48600100200');
  assert.equal(normalizeNetworkId('+48600100200'), 'phone:+48600100200');
  assert.equal(normalizeNetworkId('msisdn:600100200'), 'msisdn:+48600100200');
  assert.equal(isPrimaryNetworkId('phone:+48600100200'), false);
  assert.equal(isPrimaryNetworkId('msisdn:+48600100200'), false);
  assert.equal(isPrimaryNetworkId('02:00:00:00:00:01'), true);
  assert.equal(isPrimaryNetworkId('pager:1234567'), true);
  assert.throws(() => normalizePhoneNumber('12345'), /Nieprawidłowy numer/);
  assert.throws(() => normalizePhoneNumber('+0123456789'), /Nieprawidłowy numer/);
  assert.throws(() => normalizePhoneNumber('telefon'), /Nieprawidłowy numer/);
  assert.throws(() => normalizePhoneNumber('+48 600'), /Nieprawidłowy numer/);
});

test('katalog typów ID: przykłady kanoniczne, telefon alternatywny', () => {
  const types = listNetworkIdTypes();
  assert.deepEqual(types, ID_TYPE_CATALOG.map((entry) => entry.type));
  for (const entry of ID_TYPE_CATALOG) {
    assert.ok(entry.description.length > 0, entry.type);
    // Przykład z katalogu jest już postacią kanoniczną swojego typu.
    assert.equal(normalizeNetworkId(entry.example), entry.example);
    assert.equal(networkIdType(entry.example), entry.type);
    assert.equal(isPrimaryNetworkId(entry.example),
      entry.type !== 'phone' && entry.type !== 'msisdn');
  }
  for (const type of ['pager', 'flex', 'twotone', 'aprs', 'meshtastic',
    'lora', 'bluetooth', 'zigbee', 'thread', 'nfc', 'rfid', 'sip',
    'p25', 'mdc1200', 'fleetsync', 'nxdn', 'dmr']) {
    assert.ok(types.includes(type), type);
  }
  // Aliasy nie są osobnymi typami katalogu.
  for (const alias of ['capcode', 'deveui', 'ble']) {
    assert.ok(!types.includes(alias), alias);
  }
});

test('normalizeNetworkId: nowe typy ID w postaci kanonicznej', () => {
  const cases = [
    ['pager:0123456', 'pager:0123456'],
    ['capcode:0123456', 'pager:0123456'],
    ['flex:0123456', 'flex:0123456'],
    ['flex:1234567890', 'flex:1234567890'],
    ['twotone:871-1050', 'twotone:871-1050'],
    ['twotone:871.0-1050.0', 'twotone:871-1050'],
    ['twotone:871,5-1050', 'twotone:871.5-1050'],
    ['twotone:250-3500', 'twotone:250-3500'],
    ['aprs:sp3abc', 'aprs:SP3ABC'],
    ['aprs:sp3abc-9', 'aprs:SP3ABC-9'],
    ['aprs:SP3ABC-09', 'aprs:SP3ABC-9'],
    ['aprs:N0CALL-15', 'aprs:N0CALL-15'],
    ['meshtastic:a1b2c3d4', 'meshtastic:!a1b2c3d4'],
    ['meshtastic:!A1B2C3D4', 'meshtastic:!a1b2c3d4'],
    ['lora:70b3d57ed0001234', 'lora:70B3D57ED0001234'],
    ['lora:70:B3:D5:7E:D0:00:12:34', 'lora:70B3D57ED0001234'],
    ['deveui:70-b3-d5-7e-d0-00-12-34', 'lora:70B3D57ED0001234'],
    ['bluetooth:aa-bb-cc-dd-ee-ff', 'bluetooth:AA:BB:CC:DD:EE:FF'],
    ['ble:aa:bb:cc:dd:ee:ff', 'bluetooth:AA:BB:CC:DD:EE:FF'],
    ['zigbee:00124b0001abcdef', 'zigbee:00124B0001ABCDEF'],
    ['thread:00124b0001abcdef', 'thread:00124B0001ABCDEF'],
    ['nfc:04a1b2c3', 'nfc:04A1B2C3'],
    ['nfc:04a1b2c3d4e5f6', 'nfc:04A1B2C3D4E5F6'],
    ['nfc:04a1b2c3d4e5f6071829', 'nfc:04A1B2C3D4E5F6071829'],
    ['rfid:e200001122334455', 'rfid:E200001122334455'],
    ['rfid:e20000112233445566778899', 'rfid:E20000112233445566778899'],
    ['rfid:e20000112233445566778899aabbccdd',
      'rfid:E20000112233445566778899AABBCCDD'],
    ['p25:1234567', 'p25:1234567'],
    ['p25:0x1234', 'p25:4660'],
    ['p25:16777215', 'p25:16777215'],
    ['mdc1200:1a2b', 'mdc1200:1A2B'],
    ['fleetsync:100-1234', 'fleetsync:100-1234'],
    ['fleetsync:010-0012', 'fleetsync:10-12'],
    ['nxdn:00042', 'nxdn:42'],
    ['dmr:2601234', 'dmr:2601234'],
  ];
  for (const [input, canonical] of cases) {
    assert.equal(normalizeNetworkId(input), canonical, input);
    assert.equal(isPrimaryNetworkId(input), true, input);
  }
  // Typ kanoniczny, bez aliasów.
  assert.equal(networkIdType('capcode:0123456'), 'pager');
  assert.equal(networkIdType('deveui:70B3D57ED0001234'), 'lora');
  assert.equal(networkIdType('ble:AA:BB:CC:DD:EE:FF'), 'bluetooth');
  assert.equal(networkIdType('aprs:SP3ABC-9'), 'aprs');
  assert.equal(networkIdType('meshtastic:!a1b2c3d4'), 'meshtastic');
  assert.equal(networkIdType('twotone:871-1050'), 'twotone');
});

test('normalizeNetworkId odrzuca błędne formaty nowych typów', () => {
  const bad = [
    'pager:01234567', 'flex:123456', 'flex:12345678901', 'flex:12345a7',
    'twotone:100-1050', 'twotone:871-3500.1', 'twotone:871-871',
    'twotone:871.55-1050', 'twotone:871', 'twotone:871-',
    'aprs:SPABC', 'aprs:SP3ABC-16', 'aprs:S3-1', 'aprs:SP3ABCD1',
    'aprs:SP3ABC-', 'meshtastic:!a1b2c3', 'meshtastic:!a1b2c3d4e5',
    'meshtastic:!ghij1234', 'lora:70B3D57E', 'lora:70B3D57ED000123Z',
    'deveui:70B3', 'bluetooth:AA:BB:CC:DD:EE', 'ble:GG:BB:CC:DD:EE:FF',
    'zigbee:00124B0001ABCDE', 'thread:00124B0001ABCDEZ',
    'nfc:04A1B2', 'nfc:04A1B2C3D4', 'rfid:E2000011223344556677',
    'p25:0', 'p25:16777216', 'p25:0x1000000', 'p25:abc',
    'mdc1200:1A2', 'mdc1200:1A2B3', 'mdc1200:XYZW',
    'fleetsync:100', 'fleetsync:1000-1', 'fleetsync:100-12345',
    'nxdn:0', 'nxdn:123456789', 'dmr:0', 'dmr:12a',
  ];
  for (const input of bad) {
    assert.throws(() => normalizeNetworkId(input), Error, input);
  }
});

test('kontakt po capcode pagera jak po MAC', () => {
  const addressBook = book();
  addressBook.addUser(new User({
    id: 'zofia', displayName: 'Zofia', relation: Relation.FRIEND,
    enabled: true, networkId: 'capcode:0123456',
  }));
  assert.equal(addressBook.get('zofia').networkId, 'pager:0123456');
  assert.equal(addressBook.get('zofia').phone, null);
  assert.equal(addressBook.findByNetworkId('pager:0123456').id, 'zofia');
  assert.equal(addressBook.findByNetworkId('capcode:0123456').id, 'zofia');
  // Bez zera wiodącego to inny capcode — nie znajduje kontaktu.
  assert.equal(addressBook.findByNetworkId('pager:123456'), null);
  assert.equal(addressBook.resolveSelection('pager:0123456')[0].id, 'zofia');
  assert.equal(session({
    book: addressBook, peerSelector: 'capcode:0123456',
  }).peerId, 'zofia');
  // setNetworkId przyjmuje nowe typy, telefon dalej odrzuca.
  addressBook.setNetworkId('zofia', 'flex:1234567');
  assert.equal(addressBook.get('zofia').networkId, 'flex:1234567');
  assert.throws(() => addressBook.setNetworkId('zofia', 'phone:+48600100200'),
    /nie jest podstawowym adresem/);
  assert.throws(() => addressBook.setNetworkId('zofia', 'msisdn:+48600100200'),
    /nie jest podstawowym adresem/);
  assert.equal(addressBook.get('zofia').networkId, 'flex:1234567');
});

test('wyszukiwanie po aprs/meshtastic/bluetooth', () => {
  const addressBook = book();
  addressBook.addUser(new User({
    id: 'radio', relation: Relation.FRIEND, enabled: true,
    networkId: 'aprs:SP3ABC-9',
  }));
  addressBook.addUser(new User({
    id: 'mesh', relation: Relation.FRIEND, enabled: true,
    networkId: 'meshtastic:!a1b2c3d4',
  }));
  addressBook.addUser(new User({
    id: 'bleuser', relation: Relation.FRIEND, enabled: true,
    networkId: 'bluetooth:AA:BB:CC:DD:EE:FF',
  }));
  // Wejście niekanoniczne normalizuje się przed porównaniem.
  assert.equal(addressBook.findByNetworkId('aprs:sp3abc-9').id, 'radio');
  assert.equal(addressBook.findByNetworkId('meshtastic:A1B2C3D4').id, 'mesh');
  assert.equal(
    addressBook.findByNetworkId('ble:aa-bb-cc-dd-ee-ff').id, 'bleuser');
  assert.equal(addressBook.resolveSelection('aprs:SP3ABC-9')[0].id, 'radio');
  assert.equal(
    addressBook.resolveSelection('meshtastic:!a1b2c3d4')[0].id, 'mesh');
  assert.equal(addressBook.resolveSelection(
    'bluetooth:AA:BB:CC:DD:EE:FF')[0].id, 'bleuser');
  assert.equal(addressBook.findByNetworkId('aprs:SP3ABC-1'), null);
});

test('obcy z samym capcode nie łączy się', () => {
  const addressBook = book();
  // Capcode spoza książki: samo ID nie daje połączenia.
  assert.throws(() => addressBook.requireFriend('pager:7654321'),
    /nie jest zdefiniowany/);
  assert.throws(() => session({
    book: addressBook, peerSelector: 'capcode:7654321',
  }), /nie jest zdefiniowany/);
  // Kontakt (nie znajomy) z pagerem: dalej odmowa.
  addressBook.addUser(new User({
    id: 'obcy', relation: Relation.ACQUAINTANCE, enabled: true,
    networkId: 'pager:7654321',
  }));
  assert.throws(() => addressBook.resolveSelection('pager:7654321'),
    /nie jest oznaczony jako znajomy/);
  // Znajomy z pagerem, ale disabled (Jan z książki): odmowa.
  assert.throws(() => addressBook.resolveSelection('capcode:1234567'),
    /wyłączony/);
});

test('użytkownik bez telefonu na samym MAC działa', () => {
  const addressBook = book();
  assert.equal(addressBook.selfUser.networkId, '02:00:00:00:00:01');
  assert.equal(addressBook.selfUser.phone, null);
  const solo = new User({
    id: 'solo', relation: Relation.FRIEND, enabled: true,
    networkId: 'aa:bb:cc:dd:ee:01',
  });
  assert.equal(solo.phone, null);
  assert.equal(solo.canConnect, true);
});

test('domyślnie każdy disabled; friend+enabled łączy', () => {
  const addressBook = book();
  assert.equal(addressBook.get('jan').enabled, false);
  assert.equal(addressBook.canConnect('jan'), false);
  assert.equal(addressBook.canConnect('bakita'), true);
  assert.equal(addressBook.canConnect('ewa'), false);
  assert.equal(addressBook.canConnect('spam'), false);
  assert.equal(addressBook.canConnect('nieznajomy'), false);
  assert.throws(() => addressBook.requireFriend('jan'), /wyłączony/);
  assert.throws(() => addressBook.requireFriend('ewa'), /nie jest oznaczony/);
});

test('migracja networkId phone: -> phone, setNetworkId odrzuca telefon', () => {
  const migrated = new User({
    id: 'zofia', networkId: 'phone:+48600111222',
  });
  assert.equal(migrated.networkId, null);
  assert.equal(migrated.phone, '+48600111222');
  const addressBook = book();
  assert.throws(
    () => addressBook.setNetworkId('bakita', 'phone:+48600999888'),
    /nie jest podstawowym adresem/,
  );
  assert.throws(
    () => addressBook.setNetworkId('bakita', 'msisdn:+48600999888'),
    /nie jest podstawowym adresem/,
  );
  // Adres sieciowy bez zmian po odrzuconej próbie.
  assert.equal(addressBook.get('bakita').networkId, '02:00:00:00:00:02');
});

test('setPhone dla self i kontaktu, unikalność adresu i telefonu', () => {
  const addressBook = book();
  const me = addressBook.setPhone('armani', '601 202 303');
  assert.equal(me.phone, '+48601202303');
  assert.equal(me.networkId, '02:00:00:00:00:01'); // adres bez zmian
  addressBook.setPhone('jan', '+48603333444');
  assert.equal(addressBook.get('jan').phone, '+48603333444');
  assert.throws(() => addressBook.setPhone('ewa', '+48600100200'),
    /przypisany do dwóch/);
  assert.throws(() => addressBook.setNetworkId('ewa', '02:00:00:00:00:02'),
    /przypisany do dwóch/);
  assert.throws(() => addressBook.setPhone('bakita', 'zly-numer'),
    /Nieprawidłowy numer/);
  assert.equal(addressBook.get('bakita').phone, '+48600100200');
});

test('kontakt po numerze telefonu i po adresie sieciowym', () => {
  const addressBook = book();
  assert.equal(addressBook.findByPhone('600100200').id, 'bakita');
  assert.equal(addressBook.findByPhone('phone:+48600100200').id, 'bakita');
  assert.equal(addressBook.findByNetworkId('02:00:00:00:00:02').id, 'bakita');
  assert.equal(addressBook.findByNetworkId('phone:+48600100200').id, 'bakita');
  assert.equal(addressBook.findByNetworkId('pager:1234567').id, 'jan');
  assert.equal(addressBook.findByPhone('+48999999999'), null);
  assert.deepEqual(
    addressBook.resolveSelection('all').map((u) => u.id), ['bakita']);
  assert.deepEqual(addressBook.resolveSelection('noone'), []);
  assert.equal(addressBook.resolveSelection('bakita')[0].id, 'bakita');
  assert.equal(addressBook.resolveSelection('+48600100200')[0].id, 'bakita');
  assert.equal(addressBook.resolveSelection('600100200')[0].id, 'bakita');
  assert.equal(
    addressBook.resolveSelection('02:00:00:00:00:02')[0].id, 'bakita');
});

test('numer telefonu nie daje połączenia obcemu', () => {
  const addressBook = book();
  // Ewa ma numer w książce, ale jest kontaktem, nie znajomym.
  assert.throws(() => addressBook.resolveSelection('+48600700800'),
    /nie jest oznaczony jako znajomy/);
  assert.throws(() => addressBook.requireFriend('600700800'),
    /nie jest oznaczony jako znajomy/);
  // Numer spoza książki też nie łączy.
  assert.throws(() => addressBook.requireFriend('+48999999999'),
    /nie jest zdefiniowany/);
  // Jan jest znajomym z pagerem, ale disabled.
  assert.throws(() => addressBook.resolveSelection('pager:1234567'),
    /wyłączony/);
});

test('książka: reserved all/noone, duplikat, usuwanie, JSON z migracją', () => {
  const addressBook = book();
  assert.throws(
    () => addressBook.addUser(new User({ id: 'all' })), /zarezerwowane/);
  assert.throws(
    () => addressBook.addUser(new User({ id: 'noone' })), /zarezerwowane/);
  assert.throws(
    () => addressBook.addUser(new User({ id: 'bakita' })), /już istnieje/);
  assert.throws(() => addressBook.removeUser('armani'), /właściciela/);
  assert.equal(addressBook.removeUser('spam').id, 'spam');

  const restored = AddressBook.fromJSON({
    self: { id: 'armani', network_id: '02:00:00:00:00:01' },
    users: [{
      id: 'bakita', relation: 'friend', enabled: true,
      network_id: 'phone:+48600100200',
    }],
  });
  assert.equal(restored.get('bakita').networkId, null);
  assert.equal(restored.get('bakita').phone, '+48600100200');
  assert.equal(restored.canConnect('bakita'), true);
});

// --- sesja i połączenie ---

test('obcy odrzucony przy tworzeniu sesji', () => {
  assert.throws(() => session({ peerSelector: 'ewa' }), /nie jest oznaczony/);
  assert.throws(() => session({ peerSelector: 'nieznajomy' }),
    /nie jest zdefiniowany/);
  assert.throws(() => session({ peerSelector: '+48600700800' }),
    /nie jest oznaczony/);
  // Znajomy rozpoznany po numerze i po adresie sieciowym.
  assert.equal(session({ peerSelector: '600100200' }).peerId, 'bakita');
  assert.equal(
    session({ peerSelector: '02:00:00:00:00:02' }).peerId, 'bakita');
});

test('brak audio przed akceptacją, myśl kolejkuje i mówi po akceptacji', () => {
  const synthesizer = new FakeSynthesizer();
  const active = session({
    synthesizer,
    voiceProfile: new SenderVoiceProfile('armani', 'Armani'),
  });
  assert.equal(active.state, CallState.IDLE);
  assert.throws(() => active.sendAudioFrame(Buffer.alloc(640)),
    /przed akceptacją/);

  const delivery = active.sendThought('cześć, tu Armani');
  assert.equal(delivery.status, 'queued');
  assert.equal(active.state, CallState.RINGING);
  assert.equal(active.audioAllowed, false);
  // Przed akceptacją: tylko invite, żadnej wiadomości ani audio.
  assert.deepEqual(active.transport.control.map((m) => m.type), ['invite']);
  assert.equal(active.transport.audioFrames.length, 0);
  assert.equal(synthesizer.calls.length, 0);

  assert.equal(active.onAccept(active.call.callId), true);
  assert.equal(active.state, CallState.ACTIVE);
  assert.equal(active.audioAllowed, true);
  assert.deepEqual(synthesizer.calls.map((c) => c.text), ['cześć, tu Armani']);
  assert.ok(active.transport.audioFrames.length >= 1);
  assert.ok(active.transport.control.some(
    (m) => m.type === 'message' && m.voice === true));

  assert.equal(active.sendAudioFrame(Buffer.alloc(640)), true);
  active.endCall();
  assert.equal(active.state, CallState.ENDED);
  assert.throws(() => active.sendAudioFrame(Buffer.alloc(640)),
    /przed akceptacją/);
});

test('myśl bez profilu głosu: fallback tekst/TTS po akceptacji', () => {
  const active = session();
  active.sendThought('myśl bez profilu');
  assert.equal(active.onAccept(active.call.callId), true);
  assert.equal(active.transport.audioFrames.length, 0);
  assert.ok(active.transport.control.some(
    (m) => m.type === 'message' && m.voice === false
      && m.text === 'myśl bez profilu'));
});

test('połączenie przychodzące: akceptacja, odrzucenie, rozłączenie zawsze', () => {
  const incoming = session();
  assert.equal(incoming.onInvite('call-x'), 'ring');
  assert.equal(incoming.state, CallState.INCOMING);
  assert.equal(incoming.audioAllowed, false);
  incoming.acceptCall();
  assert.equal(incoming.state, CallState.ACTIVE);
  incoming.endCall();
  assert.equal(incoming.state, CallState.ENDED);
  assert.equal(incoming.endCall(), null); // ponowne rozłączenie bezpieczne

  const rejected = session();
  rejected.onInvite('call-y');
  rejected.rejectCall();
  assert.equal(rejected.state, CallState.ENDED);

  const call = new CallManager('bakita', { ringTimeoutSeconds: 30 });
  call.initiate(100);
  assert.equal(call.tick(129), false);
  assert.equal(call.tick(130), true); // timeout dzwonienia
  assert.equal(call.state, CallState.ENDED);
  call.initiate(200); // po ended można dzwonić od nowa
  assert.equal(call.state, CallState.RINGING);
  call.end(); // rozłączenie przed akceptacją
  assert.equal(call.state, CallState.ENDED);
});

test('wiadomość tekstowa tylko do znajomego, bez otwierania audio', () => {
  const active = session();
  const message = active.sendTextMessage('cześć');
  assert.equal(message.to, 'bakita');
  assert.equal(active.audioAllowed, false);
  assert.throws(() => active.sendTextMessage('   '), /Pusta wiadomość/);
  assert.throws(() => active.sendTextMessage('x'.repeat(1001)), /za długa/);
});

// --- myśl: walidacja, źródła, kolejka ---

test('pusty i za długi tekst myśli odrzucony', () => {
  assert.throws(() => validateThoughtText('   '), /Pusta myśl/);
  assert.throws(() => validateThoughtText('x'.repeat(1001)), /za długa/);
  const source = new TypedThoughtSource();
  assert.throws(() => source.submit(''), /Pusta myśl/);
  source.submit('myśl');
  assert.equal(source.poll(), 'myśl');
  assert.equal(source.poll(), null);
});

test('źródła myśli: plik i zewnętrzne (placeholder, nie czyta myśli)', () => {
  const dir = mkdtempSync(join(tmpdir(), 'komunikator-node-'));
  const path = join(dir, 'mysli.txt');
  writeFileSync(path, 'pierwsza\n\ndruga\n');
  const fileSource = new FileThoughtSource(path);
  assert.equal(fileSource.poll(), 'pierwsza');
  assert.equal(fileSource.poll(), 'druga');
  assert.equal(fileSource.poll(), null);
  appendFileSync(path, 'trzecia\n');
  assert.equal(fileSource.poll(), 'trzecia');

  const external = new ExternalThoughtSource();
  assert.equal(external.available, false);
  assert.throws(() => external.poll(), /nie czyta myśli/);
  const plugged = new ExternalThoughtSource(() => 'z zewnątrz');
  assert.equal(plugged.poll(), 'z zewnątrz');
});

test('kolejka myśli: limit 20, timeout 120 s, odmowa dla nie-znajomego', () => {
  const queue = new ThoughtQueue();
  const deliver = () => 'text';
  for (let i = 0; i < 20; i += 1) {
    queue.submit({
      text: `myśl ${i}`, peerId: 'bakita', canConnect: true,
      audioAllowed: false, now: 100, deliver,
    });
  }
  assert.equal(queue.pending, 20);
  assert.throws(() => queue.submit({
    text: 'jedna za dużo', peerId: 'bakita', canConnect: true,
    audioAllowed: false, now: 100, deliver,
  }), /Kolejka myśli pełna/);
  assert.throws(() => queue.submit({
    text: 'halo', peerId: 'ewa', canConnect: false,
    audioAllowed: true, now: 100, deliver,
  }), /tylko do aktywnego znajomego/);
  // Przed akceptacją flush nic nie dostarcza.
  assert.deepEqual(queue.flush({ audioAllowed: false, now: 110, deliver }), []);
  assert.equal(queue.pending, 20);
  // Po 120 s myśli wygasają zamiast zostać wypowiedziane.
  const expired = queue.flush({ audioAllowed: true, now: 221, deliver });
  assert.equal(expired.length, 20);
  assert.ok(expired.every((d) => d.status === 'expired'));
  assert.equal(queue.pending, 0);
});

// --- kanał odbiorcy ---

test('kanał V2K: fallback bez backendu, wyciszenie blokuje bez fallbacku', () => {
  const heard = [];
  const deliveryRouter = new VoiceDeliveryRouter({
    headphones: new HeadphoneChannel((pcm) => heard.push(pcm)),
    v2k: new V2KChannel(null),
    preferred: 'v2k',
  });
  const options = { senderId: 'bakita', canConnect: true, audioAllowed: true };
  const fallback = deliveryRouter.deliverPcm(Buffer.from('glos'), options);
  assert.equal(fallback.status, 'fallback');
  assert.equal(fallback.channel, 'headphones');
  assert.equal(heard.length, 1);
  // Przed akceptacją i dla obcego: blokada.
  assert.equal(deliveryRouter.deliverPcm(Buffer.from('x'),
    { ...options, audioAllowed: false }).status, 'blocked');
  assert.equal(deliveryRouter.deliverPcm(Buffer.from('x'),
    { ...options, senderId: 'ewa', canConnect: false }).status, 'blocked');
  // Odbiorca wyłącza kanał: blokada bez fallbacku, cisza.
  deliveryRouter.setEnabled('v2k', false);
  const blockedResult = deliveryRouter.deliverPcm(Buffer.from('glos2'), options);
  assert.equal(blockedResult.status, 'blocked');
  assert.equal(heard.length, 1);
  // Włączenie przywraca fallback.
  deliveryRouter.setEnabled('v2k', true);
  assert.equal(deliveryRouter.deliverPcm(Buffer.from('glos3'), options).status,
    'fallback');
});

test('kanał V2K z atrapą backendu dostarcza; słuchawki wyciszone blokują', () => {
  const received = [];
  const deliveryRouter = new VoiceDeliveryRouter({
    headphones: new HeadphoneChannel(),
    v2k: new V2KChannel((pcm) => received.push(pcm)),
    preferred: 'v2k',
  });
  const result = deliveryRouter.deliverPcm(Buffer.from('glos'), {
    senderId: 'bakita', canConnect: true, audioAllowed: true,
  });
  assert.equal(result.status, 'delivered');
  assert.equal(result.channel, 'v2k');
  assert.equal(received.length, 1);

  deliveryRouter.select('sluchawki');
  deliveryRouter.setEnabled('headphones', false);
  assert.equal(deliveryRouter.deliverPcm(Buffer.from('x'), {
    senderId: 'bakita', canConnect: true, audioAllowed: true,
  }).status, 'blocked');
});

test('receiveAudioFrame: bramka znajomy + akceptacja + kanał', () => {
  const active = session({ voiceRouter: router('v2k') });
  const frame = Buffer.alloc(640);
  // Przed akceptacją blokada, także od znajomego po numerze telefonu.
  assert.equal(active.receiveAudioFrame('bakita', frame).status, 'blocked');
  active.initiateCall();
  active.onAccept(active.call.callId);
  // Po akceptacji: V2K bez backendu -> fallback słuchawki.
  assert.equal(active.receiveAudioFrame('+48600100200', frame).status,
    'fallback');
  assert.equal(
    active.receiveAudioFrame('02:00:00:00:00:02', frame).status, 'fallback');
  // Obcy (kontakt Ewa, także po jej numerze) zablokowany.
  assert.equal(active.receiveAudioFrame('ewa', frame).status, 'blocked');
  assert.equal(active.receiveAudioFrame('+48600700800', frame).status,
    'blocked');
  // Odbiorca wycisza kanał w każdej chwili.
  active.voiceRouter.setEnabled('v2k', false);
  assert.equal(active.receiveAudioFrame('bakita', frame).status, 'blocked');
});

// --- komendy ---

test('parser komend jak w Pythonie/Rust, z adresem i numerem', () => {
  assert.deepEqual(parseCommand('ksiazka'), { command: 'book' });
  assert.deepEqual(parseCommand('zadzwon do bakita'),
    { command: 'call', targetId: 'bakita' });
  assert.deepEqual(parseCommand('zadzwon do +48 600 100 200'),
    { command: 'call', targetId: '+48 600 100 200' });
  assert.deepEqual(parseCommand('polacz 02:00:00:00:00:02'),
    { command: 'call', targetId: '02:00:00:00:00:02' });
  assert.deepEqual(parseCommand('zadzwon do pager:1234567'),
    { command: 'call', targetId: 'pager:1234567' });
  assert.deepEqual(parseCommand('rozlacz'), { command: 'end' });
  assert.deepEqual(parseCommand('odbierz'), { command: 'accept' });
  assert.deepEqual(parseCommand('odrzuc'), { command: 'reject' });
  assert.deepEqual(parseCommand('mysl cześć'),
    { command: 'thought', text: 'cześć' });
  assert.deepEqual(parseCommand('wiadomosc cześć'),
    { command: 'text', text: 'cześć' });
  assert.deepEqual(parseCommand('wiadomosc do bakita cześć'),
    { command: 'text', targetId: 'bakita', text: 'cześć' });
  assert.deepEqual(parseCommand('dodaj adres zofia 02:00:00:00:00:09'),
    { command: 'add_network_id', targetId: 'zofia', text: '02:00:00:00:00:09' });
  assert.deepEqual(parseCommand('dodaj telefon zofia 600 111 222'),
    { command: 'add_phone', targetId: 'zofia', text: '600 111 222' });
  assert.deepEqual(parseCommand('id telefon +48 601 202 303'),
    { command: 'set_own_phone', text: '+48 601 202 303' });
  assert.deepEqual(parseCommand('kanal v2k'),
    { command: 'voice_channel', argument: 'v2k' });
  assert.deepEqual(parseCommand('kanal sluchawki'),
    { command: 'voice_channel', argument: 'sluchawki' });
  assert.deepEqual(parseCommand('kanal wycisz'),
    { command: 'voice_channel', argument: 'mute' });
  assert.deepEqual(parseCommand('kanal wlacz'),
    { command: 'voice_channel', argument: 'unmute' });
  assert.equal(parseCommand('mysl').command, 'unknown');
  assert.equal(parseCommand('').command, 'unknown');
});
