// Bramka zgody nadawcy (sender-consent.js): żadna transmisja
// wychodząca bez zgody użytkownika. Jawna komenda
// (zadzwon/mysl/wiadomosc) = zgoda na tę jedną transmisję;
// automatyczne/w tle (kolejka myśli, ponowna wysyłka, telemetria,
// XCAP) wymagają osobnego świadomego włączenia, domyślnie
// wyłączone, wyłączenie czyści kolejkę myśli, bez cichego
// wznowienia. Uruchomienie: cd node && node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  AUTOMATIC_KINDS,
  AddressBook,
  CallState,
  InMemoryTransport,
  InMemoryXcapTransport,
  Relation,
  SenderConsent,
  Session,
  Telemetry,
  User,
  XcapClient,
  helpText,
  parseCommand,
} from '../src/index.js';

function book() {
  const me = new User({
    id: 'armani',
    displayName: 'Armani',
    relation: Relation.SELF,
    enabled: true,
    networkId: '02:00:00:00:00:01',
  });
  const addressBook = new AddressBook(me);
  addressBook.addUser(new User({
    id: 'bakita',
    displayName: 'Bakita',
    relation: Relation.FRIEND,
    enabled: true,
    networkId: '02:00:00:00:00:02',
  }));
  return addressBook;
}

function session(options = {}) {
  const transport = new InMemoryTransport();
  const active = new Session({
    book: book(),
    peerSelector: 'bakita',
    transport,
    ...options,
  });
  return { active, transport };
}

test('bramka: automatyczne domyślnie wyłączone i zablokowane', () => {
  const consent = new SenderConsent();
  assert.deepEqual(consent.status().automatic, {
    'queued-thought': false,
    retry: false,
    telemetry: false,
    xcap: false,
  });
  for (const kind of AUTOMATIC_KINDS) {
    assert.equal(consent.isEnabled(kind), false);
    assert.throws(() => consent.authorize(kind), /Brak zgody nadawcy/);
    let sent = false;
    assert.throws(
      () => consent.guard(kind, () => { sent = true; }),
      /Nic nie zostało wysłane/,
    );
    assert.equal(sent, false); // wysyłka w ogóle nie ruszyła
  }
});

test('bramka: jawna komenda to jednorazowy token na jedną transmisję', () => {
  const consent = new SenderConsent();
  const token = consent.grantExplicit('thought');
  assert.equal(consent.authorize('thought', { token }), true);
  // Drugi raz ten sam token nie przechodzi: nowa transmisja
  // wymaga nowej jawnej komendy.
  assert.throws(
    () => consent.authorize('thought', { token }),
    /Brak zgody nadawcy/,
  );
  // Token innego rodzaju, podrobiony i brak tokenu też nie.
  const callToken = consent.grantExplicit('call');
  assert.throws(
    () => consent.authorize('text', { token: callToken }),
    /Brak zgody nadawcy/,
  );
  assert.throws(
    () => consent.authorize('call', {
      token: { kind: 'call', explicit: true },
    }),
    /Brak zgody nadawcy/,
  );
  assert.throws(() => consent.authorize('call'), /Brak zgody nadawcy/);
  // Rodzaj automatyczny nie dostaje tokenu jawnej komendy
  // i odwrotnie: jawny nie ma stałego włączenia.
  assert.throws(() => consent.grantExplicit('telemetry'), /osobno/);
  assert.throws(() => consent.enable('thought'), /jedna transmisja/);
  assert.throws(() => consent.enable('nie-ma'), /Nieznany rodzaj zgody/);
});

test('bramka: włączenie osobne per rodzaj, wyłączenie bez wznowienia', () => {
  const consent = new SenderConsent();
  consent.enable('telemetria'); // polski alias z CLI
  assert.equal(consent.isEnabled('telemetry'), true);
  assert.equal(consent.isEnabled('xcap'), false);
  assert.equal(consent.authorize('telemetry'), true);
  assert.throws(() => consent.authorize('xcap'), /Brak zgody nadawcy/);

  const token = consent.grantExplicit('thought');
  let cleared = 0;
  consent.onDisable(() => { cleared += 1; return ['myśl']; });
  const result = consent.disable();
  assert.deepEqual(result.cleared, ['myśl']);
  assert.equal(cleared, 1);
  assert.equal(consent.isEnabled('telemetry'), false);

  // Ponowne włączenie niczego nie wznawia po cichu: token
  // unieważniony przy wyłączeniu dalej nie działa.
  consent.enable();
  assert.equal(consent.isEnabled('xcap'), true);
  assert.throws(
    () => consent.authorize('thought', { token }),
    /Brak zgody nadawcy/,
  );
});

test('sesja: jawne zadzwon/mysl/wiadomosc przechodzą bez zgody w tle', () => {
  const { active, transport } = session();
  assert.equal(active.consent.isEnabled('queued-thought'), false);

  const delivery = active.sendThought('cześć, tu Armani');
  assert.equal(delivery.status, 'queued'); // czeka na akceptację
  assert.equal(active.thoughts.pending, 1);
  assert.deepEqual(
    transport.control.map((item) => item.type),
    ['invite'],
  );

  // Akceptacja odbiorcy dostarcza zakolejkowaną jawną myśl:
  // token komendy mysl zużyty przy dostarczeniu.
  active.onAccept(active.call.callId);
  assert.equal(active.thoughts.pending, 0);
  assert.ok(transport.control.some(
    (item) => item.type === 'message' && item.text === 'cześć, tu Armani',
  ));

  const message = active.sendTextMessage('wiadomość jawna');
  assert.equal(message.text, 'wiadomość jawna');
  assert.ok(transport.control.some(
    (item) => item.type === 'text' && item.text === 'wiadomość jawna',
  ));
});

test('sesja: automatyczne bez zgody zablokowane, nic nie wychodzi', () => {
  const { active, transport } = session();
  assert.throws(
    () => active.sendThought('myśl z tła', { automatic: true }),
    /Brak zgody nadawcy.*queued-thought/,
  );
  assert.throws(
    () => active.sendTextMessage('ponowna', { automatic: true }),
    /Brak zgody nadawcy.*retry/,
  );
  assert.throws(
    () => active.initiateCall({ automatic: true }),
    /Brak zgody nadawcy.*retry/,
  );
  assert.equal(active.state, CallState.IDLE);
  assert.equal(active.thoughts.pending, 0);
  assert.deepEqual(transport.control, []);
  assert.deepEqual(active.messages, []);
});

test('sesja: po świadomym włączeniu automatyczne przechodzą', () => {
  const { active, transport } = session();
  active.enableAutomatic('kolejka');
  const delivery = active.sendThought('myśl z kolejki', { automatic: true });
  assert.equal(delivery.status, 'queued');
  active.onAccept(active.call.callId);
  assert.ok(transport.control.some(
    (item) => item.type === 'message' && item.text === 'myśl z kolejki',
  ));

  assert.throws(
    () => active.sendTextMessage('ponowna', { automatic: true }),
    /Brak zgody nadawcy/,
  );
  active.enableAutomatic('ponowna');
  active.sendTextMessage('ponowna', { automatic: true });
  assert.ok(transport.control.some(
    (item) => item.type === 'text' && item.text === 'ponowna',
  ));
});

test('sesja: wyłączenie zgody czyści kolejkę, bez cichego wznowienia', () => {
  const { active, transport } = session();
  active.sendThought('myśl w kolejce');
  assert.equal(active.thoughts.pending, 1);

  const { cleared } = active.disableAutomatic();
  assert.equal(cleared.length, 1);
  assert.equal(cleared[0].text, 'myśl w kolejce');
  assert.equal(active.thoughts.pending, 0);

  // Ponowne włączenie nie wznawia wyczyszczonej kolejki:
  // akceptacja niczego już nie dostarcza.
  active.enableAutomatic();
  active.onAccept(active.call.callId);
  assert.equal(
    transport.control.some((item) => item.type === 'message'),
    false,
  );

  // Nowa jawna komenda działa od razu, bez zgody w tle.
  active.disableAutomatic();
  const delivery = active.sendThought('nowa myśl jawna');
  assert.equal(delivery.status, 'sent');
  assert.ok(transport.control.some(
    (item) => item.type === 'message' && item.text === 'nowa myśl jawna',
  ));
});

test('telemetria sesji: bez włączenia zgody nic nie wysyła', () => {
  const records = [];
  const telemetry = new Telemetry({ enabled: true, sink: records });
  // Podana bramka zgody jest nadrzędna: sama włączona telemetria
  // nie omija zgody nadawcy.
  const { active } = session({ telemetry, consent: new SenderConsent() });

  // Jawne transmisje przechodzą, ale rekordy telemetrii (tło)
  // są zablokowane mimo włączonej samej telemetrii.
  active.initiateCall();
  active.sendTextMessage('cześć');
  assert.deepEqual(records, []);
  assert.deepEqual(telemetry.records, []);

  active.enableAutomatic('telemetria');
  active.sendTextMessage('po włączeniu');
  assert.ok(records.some((record) => record.name === 'message.text'));

  active.disableAutomatic('telemetria');
  const count = records.length;
  active.sendTextMessage('po wyłączeniu');
  assert.equal(records.length, count);

  // Bez podanej bramki jawnie włączona telemetria w kodzie
  // lokalnego właściciela to świadome włączenie zgody;
  // domyślna sesja (telemetria wyłączona) nic nie zapisuje.
  const ownerRecords = [];
  const owner = session({
    telemetry: new Telemetry({ enabled: true, sink: ownerRecords }),
  }).active;
  assert.equal(owner.consent.isEnabled('telemetry'), true);
  owner.sendTextMessage('świadomie włączona');
  assert.ok(ownerRecords.some((record) => record.name === 'message.text'));
  owner.disableAutomatic('telemetria');
  owner.sendTextMessage('już wyłączona');
  assert.equal(ownerRecords.length, 1);
});

test('XCAP: bez włączenia zgody nic nie wysyła, po włączeniu działa', async () => {
  const transport = new InMemoryXcapTransport();
  const consent = new SenderConsent();
  const xcap = new XcapClient({
    serverUrl: 'https://xcap.example.com/xcap-root',
    user: 'xcap:armani@example.com',
    transport,
    consent,
  });
  assert.equal(xcap.configured, true);
  assert.equal(xcap.enabled, false);

  await assert.rejects(
    () => xcap.putResourceLists([
      { uri: 'sip:bakita@example.com', displayName: 'Bakita' },
    ]),
    /Brak zgody nadawcy na XCAP/,
  );
  await assert.rejects(
    () => xcap.getResourceLists(),
    /Nic nie zostało wysłane/,
  );
  assert.deepEqual(transport.calls, []); // zero wywołań transportu

  consent.enable('xcap');
  assert.equal(xcap.enabled, true);
  await xcap.putResourceLists([
    { uri: 'sip:bakita@example.com', displayName: 'Bakita' },
  ]);
  const contacts = await xcap.getResourceLists();
  assert.equal(contacts.length, 1);
  assert.equal(transport.calls.length, 2);

  consent.disable('xcap');
  await assert.rejects(
    () => xcap.getResourceLists(),
    /Brak zgody nadawcy na XCAP/,
  );
  assert.equal(transport.calls.length, 2); // dalej nic nie wyszło
});

test('CLI: parser komendy zgoda wlacz/wylacz i help', () => {
  assert.deepEqual(parseCommand('zgoda'), {
    command: 'consent', argument: 'status', text: null,
  });
  assert.deepEqual(parseCommand('zgoda wlacz'), {
    command: 'consent', argument: 'enable', text: null,
  });
  assert.deepEqual(parseCommand('zgoda włącz telemetria'), {
    command: 'consent', argument: 'enable', text: 'telemetria',
  });
  assert.deepEqual(parseCommand('zgoda wylacz kolejka'), {
    command: 'consent', argument: 'disable', text: 'kolejka',
  });
  assert.deepEqual(parseCommand('zgoda wyłącz'), {
    command: 'consent', argument: 'disable', text: null,
  });
  assert.equal(parseCommand('zgoda moze').command, 'unknown');
  assert.match(helpText(), /zgoda wlacz/);
  assert.match(helpText(), /zgoda wylacz/);
});
