// Testy parzystości rdzenia Node z Pythonem/Rustem: 16 typów ID
// satelitarnych i IoT (sat_telephony.py / iot_catalog.py) oraz
// telemetria z białą listą atrybutów (telemetry.py).
// Uruchomienie: cd node && node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  AddressBook,
  ID_TYPE_CATALOG,
  IOT_DEFAULT_PORTS,
  KNOWN_EVENTS,
  Relation,
  Session,
  Telemetry,
  User,
  configureTelemetry,
  detectSatelliteNetwork,
  getTelemetry,
  isPrimaryNetworkId,
  lengthBucket,
  listNetworkIdTypes,
  networkIdType,
  normalizeNetworkId,
  sanitizeAttributes,
  setTelemetry,
  telemetryEnabledFromEnv,
} from '../src/index.js';

const NEW_TYPES = [
  'satphone', 'iridium', 'globalstar', 'inmarsat', 'thuraya',
  'isn', 'esn', 'meid',
  'mqtt', 'coap', 'rtsp', 'onvif', 'modbus', 'bacnet', 'upnp',
  'telnet',
];

test('katalog: 41 typów, przykłady kanoniczne, telefon alternatywny', () => {
  assert.equal(ID_TYPE_CATALOG.length, 41);
  assert.equal(listNetworkIdTypes().length, 41);
  for (const type of NEW_TYPES) {
    assert.ok(listNetworkIdTypes().includes(type), type);
  }
  for (const entry of ID_TYPE_CATALOG) {
    assert.ok(entry.description.length > 0, entry.type);
    // Przykład z katalogu jest już postacią kanoniczną swojego typu.
    assert.equal(normalizeNetworkId(entry.example), entry.example,
      entry.type);
    assert.equal(networkIdType(entry.example), entry.type, entry.type);
    assert.equal(isPrimaryNetworkId(entry.example),
      entry.type !== 'phone' && entry.type !== 'msisdn', entry.type);
  }
});

test('ID satelitarne: poprawne formaty i postać kanoniczna', () => {
  const cases = [
    ['satphone:+881612345678', 'satphone:+881612345678'],
    ['satphone:+870123456789', 'satphone:+870123456789'],
    ['satphone:882161234567', 'satphone:+882161234567'],
    ['iridium:+881612345678', 'iridium:+881612345678'],
    ['iridium:8817 1234-5678', 'iridium:+881712345678'],
    ['globalstar:+881812345678', 'globalstar:+881812345678'],
    ['globalstar:+881912345678', 'globalstar:+881912345678'],
    ['inmarsat:+870123456789', 'inmarsat:+870123456789'],
    ['inmarsat:+870123456789012', 'inmarsat:+870123456789012'],
    ['thuraya:+882161234567', 'thuraya:+882161234567'],
    ['thuraya:+88216123456789', 'thuraya:+88216123456789'],
    ['isn:123456789', 'isn:123456789'],
    ['isn:+123456789012345', 'isn:123456789012345'],
    ['esn:a1b2c3d4', 'esn:A1B2C3D4'],
    ['meid:a1000012345678', 'meid:A1000012345678'],
    ['SATPHONE:+881612345678', 'satphone:+881612345678'],
  ];
  for (const [input, canonical] of cases) {
    assert.equal(normalizeNetworkId(input), canonical, input);
    assert.equal(isPrimaryNetworkId(input), true, input);
  }
  assert.equal(detectSatelliteNetwork('+881612345678'), 'iridium');
  assert.equal(detectSatelliteNetwork('+881812345678'), 'globalstar');
  assert.equal(detectSatelliteNetwork('+870123456789'), 'inmarsat');
  assert.equal(detectSatelliteNetwork('+882161234567'), 'thuraya');
  assert.equal(detectSatelliteNetwork('+48600100200'), null);
  assert.equal(detectSatelliteNetwork('nie-numer'), null);
});

test('ID satelitarne: błędne formaty i obca sieć odrzucone', () => {
  const bad = [
    'satphone:+48600100200', // zwykły numer, nie satelita
    'iridium:+870123456789', // to Inmarsat, nie Iridium
    'inmarsat:+881612345678', // to Iridium, nie Inmarsat
    'globalstar:+882161234567', // to Thuraya
    'thuraya:+881812345678', // to Globalstar
    'iridium:+88161234567', // za mało cyfr abonenta (7 zamiast 8)
    'iridium:+8816123456789', // za dużo cyfr abonenta (9 zamiast 8)
    'globalstar:+88181234567', // 7 cyfr abonenta, min. 8
    'inmarsat:+87012345678', // 8 cyfr abonenta, min. 9
    'thuraya:+88216123456', // 6 cyfr abonenta, min. 7
    'satphone:12345', // nie E.164 i nie sieć satelitarna
    'isn:12345678', // ISN min. 9 cyfr
    'isn:1234567890123456', // ISN maks. 15 cyfr
    'isn:12345678a',
    'esn:A1B2C3', // ESN dokładnie 8 hex
    'esn:A1B2C3D4E',
    'esn:XYZ12345',
    'meid:A100001234567', // MEID dokładnie 14 hex
    'meid:A10000123456789',
    'meid:XYZ00012345678',
  ];
  for (const input of bad) {
    assert.throws(() => normalizeNetworkId(input), Error, input);
  }
});

test('goły numer satelitarny to satphone:, zwykły to phone:', () => {
  assert.equal(normalizeNetworkId('+881612345678'),
    'satphone:+881612345678');
  assert.equal(normalizeNetworkId('+8816 1234 5678'),
    'satphone:+881612345678');
  assert.equal(normalizeNetworkId('+870123456789'),
    'satphone:+870123456789');
  assert.equal(networkIdType('+882161234567'), 'satphone');
  assert.equal(isPrimaryNetworkId('+881612345678'), true);
  // Zwykły numer dalej jest tylko alternatywnym ID.
  assert.equal(normalizeNetworkId('+48600100200'), 'phone:+48600100200');
  assert.equal(isPrimaryNetworkId('+48600100200'), false);
});

test('ID IoT: poprawne formaty, domyślny port pomijany', () => {
  const cases = [
    ['mqtt:broker.local', 'mqtt:broker.local'],
    ['mqtt:Broker.Local', 'mqtt:broker.local'],
    ['mqtt:broker.local:1883', 'mqtt:broker.local'], // domyślny
    ['mqtt:broker.local:8883', 'mqtt:broker.local:8883'],
    ['mqtt://broker.local/klient-1', 'mqtt:broker.local/klient-1'],
    ['coap:czujnik.local', 'coap:czujnik.local'],
    ['coap:192.168.1.50:5684/sensors/temp',
      'coap:192.168.1.50:5684/sensors/temp'],
    ['rtsp:kamera.local/stream1', 'rtsp:kamera.local/stream1'],
    ['rtsp://Kamera.Local/stream1', 'rtsp:kamera.local/stream1'],
    ['rtsp:kamera.local:554/stream1', 'rtsp:kamera.local/stream1'],
    ['rtsp:kamera.local:8554/stream_1.2',
      'rtsp:kamera.local:8554/stream_1.2'],
    ['onvif:kamera.local', 'onvif:kamera.local'],
    ['onvif:kamera.local:80', 'onvif:kamera.local'],
    ['onvif:kamera.local:3702', 'onvif:kamera.local:3702'],
    ['modbus:plc.local/1', 'modbus:plc.local/1'],
    ['modbus:plc.local:502/01', 'modbus:plc.local/1'],
    ['modbus:plc.local/0', 'modbus:plc.local/0'],
    ['modbus:plc.local/247', 'modbus:plc.local/247'],
    ['bacnet:sterownik.local/1234', 'bacnet:sterownik.local/1234'],
    ['bacnet:sterownik.local:47808/001234',
      'bacnet:sterownik.local/1234'],
    ['bacnet:sterownik.local/4194303', 'bacnet:sterownik.local/4194303'],
    ['upnp:router.local', 'upnp:router.local'],
    ['upnp:router.local:1900', 'upnp:router.local'],
    ['telnet:urzadzenie.local', 'telnet:urzadzenie.local'],
    ['telnet:192.168.1.1:2323', 'telnet:192.168.1.1:2323'],
    ['mqtt:[2001:0DB8::1]:1883', 'mqtt:2001:db8::1'],
    ['MQTT:Broker.Local', 'mqtt:broker.local'],
  ];
  for (const [input, canonical] of cases) {
    assert.equal(normalizeNetworkId(input), canonical, input);
    assert.equal(isPrimaryNetworkId(input), true, input);
  }
  assert.deepEqual({ ...IOT_DEFAULT_PORTS }, {
    mqtt: 1883, coap: 5683, rtsp: 554, onvif: 80,
    modbus: 502, bacnet: 47808, upnp: 1900, telnet: 23,
  });
});

test('ID IoT: błędne formaty, poświadczenia i zakresy odrzucone', () => {
  const bad = [
    'mqtt:user:haslo@broker.local', // poświadczenia zabronione
    'mqtt:user@broker.local',
    'mqtt:broker local', // spacja
    'mqtt:', // brak hosta
    'mqtt:-broker.local',
    'mqtt:broker..local',
    'mqtt:broker.local:0', // port 1-65535
    'mqtt:broker.local:65536',
    'mqtt:broker.local:abc',
    'modbus:plc.local/248', // jednostka 0-247
    'modbus:plc.local/-1',
    'modbus:plc.local/1/2',
    'modbus:plc.local/abc',
    'bacnet:sterownik.local/4194304', // Device Instance 0-4194303
    'bacnet:sterownik.local/-1',
    'rtsp:kamera.local/stream 1',
    'rtsp:kamera.local/stream?x=1', // ścieżka tylko wg _PATH_RE
    'rtsp:kamera.local//stream1',
    `mqtt:${'a'.repeat(46)}.local`, // całość maks. 45 znaków
    `mqtt:broker.local/${'a'.repeat(40)}`,
    'coap:czujnik.local:99999',
    'telnet:urzadzenie.local:23/extra?x',
  ];
  for (const input of bad) {
    assert.throws(() => normalizeNetworkId(input), Error, input);
  }
});

function book() {
  const addressBook = new AddressBook(new User({
    id: 'armani',
    relation: Relation.SELF,
    enabled: true,
    networkId: '02:00:00:00:00:01',
  }));
  addressBook.addUser(new User({
    id: 'satelita',
    relation: Relation.FRIEND,
    enabled: true,
    networkId: 'satphone:+881612345678',
  }));
  addressBook.addUser(new User({
    id: 'broker',
    relation: Relation.FRIEND,
    enabled: true,
    networkId: 'mqtt:broker.local',
  }));
  addressBook.addUser(new User({
    id: 'obcy',
    relation: Relation.ACQUAINTANCE,
    enabled: true,
    networkId: 'rtsp:kamera.local/stream1',
  }));
  addressBook.addUser(new User({
    id: 'wylaczony',
    relation: Relation.FRIEND,
    // enabled domyślnie false
    networkId: 'iridium:+881712345678',
  }));
  return addressBook;
}

test('kontakt po satphone/mqtt jak po MAC', () => {
  const addressBook = book();
  assert.equal(addressBook.get('satelita').phone, null);
  assert.equal(addressBook.findByNetworkId('satphone:+881612345678').id,
    'satelita');
  // Goły numer satelitarny znajduje kontakt po adresie sieciowym.
  assert.equal(addressBook.findByNetworkId('+881612345678').id, 'satelita');
  assert.equal(addressBook.resolveSelection('+881612345678')[0].id,
    'satelita');
  assert.equal(addressBook.resolveSelection('satphone:+881612345678')[0].id,
    'satelita');
  // Zapis niekanoniczny MQTT normalizuje się przed porównaniem.
  assert.equal(addressBook.findByNetworkId('MQTT:Broker.Local:1883').id,
    'broker');
  assert.equal(addressBook.resolveSelection('mqtt:broker.local')[0].id,
    'broker');
  assert.equal(addressBook.findByNetworkId('mqtt:inny.local'), null);
  // Sesja po adresie satelitarnym i MQTT, jak po MAC.
  assert.equal(new Session({
    book: addressBook, peerSelector: '+881612345678',
  }).peerId, 'satelita');
  assert.equal(new Session({
    book: addressBook, peerSelector: 'mqtt:broker.local',
  }).peerId, 'broker');
  // setNetworkId przyjmuje nowe typy podstawowe.
  addressBook.setNetworkId('broker', 'modbus:plc.local/1');
  assert.equal(addressBook.get('broker').networkId, 'modbus:plc.local/1');
});

test('samo ID satelitarne/IoT nie daje połączenia obcemu', () => {
  const addressBook = book();
  // Adres spoza książki: odmowa.
  assert.throws(() => addressBook.requireFriend('satphone:+881812345678'),
    /nie jest zdefiniowany/);
  assert.throws(() => addressBook.requireFriend('mqtt:obcy.local'),
    /nie jest zdefiniowany/);
  // Kontakt (nie znajomy) z kamerą RTSP: odmowa.
  assert.throws(
    () => addressBook.resolveSelection('rtsp:kamera.local/stream1'),
    /nie jest oznaczony jako znajomy/);
  // Znajomy z Iridium, ale disabled: odmowa.
  assert.throws(
    () => addressBook.resolveSelection('iridium:+881712345678'),
    /wyłączony/);
});

// --- telemetria ---

test('telemetria domyślnie wyłączona, sink nic nie dostaje', () => {
  const records = [];
  const telemetry = new Telemetry({ sink: records, environ: {} });
  assert.equal(telemetry.enabled, false);
  assert.equal(telemetry.active, false);
  telemetry.record('call.initiate', 'ringing');
  telemetry.record('thought.submit', { outcome: 'queued' });
  assert.deepEqual(records, []);
  assert.deepEqual(telemetry.records, []);
  // Bez opcji enabled decyduje środowisko; puste = wyłączone.
  assert.equal(telemetryEnabledFromEnv({}), false);
  assert.equal(
    telemetryEnabledFromEnv({ COMMUNICATOR_TELEMETRY: '1' }), true);
  assert.equal(
    telemetryEnabledFromEnv({ COMMUNICATOR_TELEMETRY: '0' }), false);
});

test('telemetria włączona świadomie: opcja i zmienna środowiskowa', () => {
  const byOption = [];
  const telemetry = new Telemetry({
    enabled: true, sink: (record) => byOption.push(record),
  });
  assert.equal(telemetry.active, true);
  telemetry.record('call.initiate', 'ringing');
  telemetry.record('message.text',
    { outcome: 'sent', direction: 'out', length_bucket: '11-50' });
  assert.deepEqual(byOption.map((r) => r.name),
    ['call.initiate', 'message.text']);
  assert.equal(byOption[0].attributes.outcome, 'ringing');
  assert.equal(byOption[0].duration_ms, null);

  const byEnv = [];
  const envTelemetry = new Telemetry({
    sink: byEnv,
    environ: { COMMUNICATOR_TELEMETRY: '1' },
  });
  assert.equal(envTelemetry.enabled, true);
  envTelemetry.record('call.end', 'ended');
  assert.equal(byEnv.length, 1);
  // Jawne enabled: false wyłącza mimo zmiennej środowiskowej.
  const overridden = new Telemetry({
    enabled: false,
    sink: byEnv,
    environ: { COMMUNICATOR_TELEMETRY: '1' },
  });
  assert.equal(overridden.enabled, false);
  overridden.record('call.end', 'ended');
  assert.equal(byEnv.length, 1);
});

test('telemetria: zamknięta lista zdarzeń KNOWN_EVENTS', () => {
  assert.ok(KNOWN_EVENTS.includes('thought.submit'));
  assert.ok(KNOWN_EVENTS.includes('message.text'));
  assert.ok(!KNOWN_EVENTS.includes('gui.action')); // tylko js/ GUI
  const records = [];
  const telemetry = new Telemetry({ enabled: true, sink: records });
  telemetry.record('mysl.sekretna-tresc', 'sent');
  telemetry.record('call.initiate.sekret', 'ringing');
  telemetry.record('', 'ok');
  assert.deepEqual(records, []);
  telemetry.record('call.initiate', 'ringing');
  assert.equal(records.length, 1);
});

test('biała lista odrzuca treść myśli, nazwę, IP i ID', () => {
  const clean = sanitizeAttributes({
    outcome: 'queued',
    channel: 'v2k',
    mode: 'cloned_voice',
    source: 'typed',
    direction: 'out',
    length_bucket: '11-50',
    queue_size: 3,
    duration_ms: 12.5,
    count: 1,
    frame_count: 20,
    // Wszystko poniżej ma zniknąć:
    text: 'sekretna treść myśli',
    thought: 'sekretna treść myśli',
    message: 'sekretna wiadomość',
    name: 'Bakita',
    contact: 'Bakita',
    peer_id: 'bakita',
    network_id: 'satphone:+881612345678',
    ip: '192.168.1.20',
    device_id: 'AA:BB:CC:DD:EE:FF',
    phone: '+48600100200',
  });
  assert.deepEqual(clean, {
    outcome: 'queued',
    channel: 'v2k',
    mode: 'cloned_voice',
    source: 'typed',
    direction: 'out',
    length_bucket: '11-50',
    queue_size: 3,
    duration_ms: 12.5,
    count: 1,
    frame_count: 20,
  });
  // Wartości spoza zamkniętych zbiorów i złe typy też odpadają.
  assert.deepEqual(sanitizeAttributes({
    outcome: 'sekretna treść',
    channel: 'glosnik-zewnetrzny',
    mode: 'inny',
    source: 'mysli',
    direction: 'tam',
    length_bucket: 'dokladnie-42',
    queue_size: '3',
    count: true,
    duration_ms: Number.NaN,
    frame_count: Number.POSITIVE_INFINITY,
  }), {});
  assert.deepEqual(sanitizeAttributes(null), {});
  assert.deepEqual(sanitizeAttributes(undefined), {});

  // Także przez record(): treść nie ma jak trafić do rekordu.
  const records = [];
  const telemetry = new Telemetry({ enabled: true, sink: records });
  telemetry.record('thought.submit', 'queued', {
    text: 'sekretna treść myśli',
    name: 'Bakita',
    ip: '192.168.1.20',
    network_id: 'mqtt:broker.local',
    length_bucket: lengthBucket(42),
  });
  assert.equal(records.length, 1);
  assert.deepEqual(records[0].attributes,
    { outcome: 'queued', length_bucket: '11-50' });
  assert.ok(!JSON.stringify(records).includes('sekretna'));
  assert.ok(!JSON.stringify(records).includes('Bakita'));
  assert.ok(!JSON.stringify(records).includes('192.168'));
});

test('lengthBucket: przedziały jak w telemetry.py', () => {
  assert.equal(lengthBucket(0), '0');
  assert.equal(lengthBucket(-5), '0');
  assert.equal(lengthBucket(1), '1-10');
  assert.equal(lengthBucket(10), '1-10');
  assert.equal(lengthBucket(11), '11-50');
  assert.equal(lengthBucket(50), '11-50');
  assert.equal(lengthBucket(51), '51-200');
  assert.equal(lengthBucket(200), '51-200');
  assert.equal(lengthBucket(201), '201-1000');
  assert.equal(lengthBucket(1000), '201-1000');
  assert.equal(lengthBucket(1001), '1000+');
});

test('telemetria span: czas trwania, błąd, wyłączona no-op', async () => {
  const records = [];
  const telemetry = new Telemetry({ enabled: true, sink: records });
  const value = telemetry.span('voice.synthesis',
    { mode: 'system_tts' }, () => 42);
  assert.equal(value, 42);
  assert.equal(records.length, 1);
  assert.equal(records[0].attributes.mode, 'system_tts');
  assert.equal(typeof records[0].duration_ms, 'number');
  assert.ok(records[0].duration_ms >= 0);

  await telemetry.span('voice.synthesis', async () => {});
  assert.equal(records.length, 2);

  assert.throws(
    () => telemetry.span('voice.synthesis', () => {
      throw new Error('synteza padła');
    }),
    /synteza padła/);
  assert.equal(records.length, 3);
  assert.equal(records[2].attributes.outcome, 'error');

  const off = new Telemetry({ sink: records, environ: {} });
  assert.equal(off.span('voice.synthesis', () => 'ok'), 'ok');
  assert.equal(records.length, 3);
});

test('telemetria globalna: configure/get/set, domyślnie wyłączona', () => {
  const previous = getTelemetry();
  try {
    assert.equal(previous.enabled, false);
    const records = [];
    const configured = configureTelemetry({
      enabled: true, sink: records,
    });
    assert.equal(getTelemetry(), configured);
    getTelemetry().record('call.accept', 'accepted');
    assert.equal(records.length, 1);
  } finally {
    setTelemetry(previous);
  }
  assert.equal(getTelemetry(), previous);
});

test('sesja z telemetrią: zdarzenia bez treści, nazw, IP i ID', () => {
  const records = [];
  const telemetry = new Telemetry({ enabled: true, sink: records });
  const active = new Session({
    book: book(),
    peerSelector: 'satphone:+881612345678',
    telemetry,
  });
  const delivery = active.sendThought('sekretna treść myśli');
  assert.equal(delivery.status, 'queued');
  assert.equal(active.audioAllowed, false); // audio po akceptacji
  active.sendTextMessage('sekretna wiadomość');
  active.onAccept(active.call.callId);
  active.endCall();

  assert.deepEqual(records.map((r) => r.name), [
    'call.initiate', 'thought.submit', 'message.text',
    'call.remote_accept', 'call.end',
  ]);
  const thought = records.find((r) => r.name === 'thought.submit');
  assert.equal(thought.attributes.outcome, 'queued');
  assert.equal(thought.attributes.source, 'typed');
  assert.equal(thought.attributes.length_bucket, '11-50');
  const serialized = JSON.stringify(records);
  assert.ok(!serialized.includes('sekretna'));
  assert.ok(!serialized.includes('satelita'));
  assert.ok(!serialized.includes('881612345678'));

  // Bez podanej telemetrii sesja nic nie zapisuje (domyślnie off).
  const quiet = new Session({
    book: book(), peerSelector: 'mqtt:broker.local',
  });
  assert.equal(quiet.telemetry.enabled, false);
  quiet.sendThought('myśl bez telemetrii');
  assert.deepEqual(quiet.telemetry.records, []);
});
