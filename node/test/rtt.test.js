// RTT (rtt.js + Session): tekst na żywo znak po znaku tylko
// w zaakceptowanym połączeniu ze znajomym, domyślnie wyłączony
// u obu stron, jawne włączenie jest zgodą na strumień,
// wyłączenie przez odbiorcę i nadawcę, duplikaty/kolejność,
// czyszczenie po rozłączeniu, limity. Uruchomienie:
// cd node && node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  AddressBook,
  InMemoryTransport,
  Relation,
  RttChannel,
  Session,
  Telemetry,
  User,
  helpText,
  parseCommand,
} from '../src/index.js';

function book(selfId, peerId) {
  const addressBook = new AddressBook(new User({
    id: selfId,
    displayName: selfId,
    relation: Relation.SELF,
    enabled: true,
    networkId: '02:00:00:00:00:01',
  }));
  addressBook.addUser(new User({
    id: peerId,
    displayName: peerId,
    relation: Relation.FRIEND,
    enabled: true,
    networkId: '02:00:00:00:00:02',
  }));
  addressBook.addUser(new User({
    id: 'ewa',
    displayName: 'Ewa',
    relation: Relation.ACQUAINTANCE,
    enabled: true,
    networkId: '02:00:00:00:00:04',
  }));
  return addressBook;
}

function pair(options = {}) {
  const transportA = new InMemoryTransport();
  const transportB = new InMemoryTransport();
  const a = new Session({
    book: book('armani', 'bakita'),
    peerSelector: 'bakita',
    transport: transportA,
    ...options.a,
  });
  const b = new Session({
    book: book('bakita', 'armani'),
    peerSelector: 'armani',
    transport: transportB,
    ...options.b,
  });
  return { a, b, transportA, transportB };
}

function connect({ a, b, transportA }) {
  const callId = a.initiateCall();
  b.onInvite(callId);
  b.acceptCall();
  a.onAccept(callId);
  assert.equal(a.audioAllowed, true);
  assert.equal(b.audioAllowed, true);
  return callId;
}

function enableBoth({ a, b }) {
  a.setRttEnabled(true);
  b.onRttState(true);
  b.setRttEnabled(true);
  a.onRttState(true);
  assert.equal(a.rttStatus().canSend, true);
  assert.equal(b.rttStatus().canSend, true);
}

function connectedPair(options) {
  const sessions = pair(options);
  connect(sessions);
  enableBoth(sessions);
  return sessions;
}

function rttFrames(transport) {
  return transport.control.filter((item) => item.type === 'rtt');
}

test('RTT: znaki na żywo przed końcem wiadomości', () => {
  const { a, b, transportA } = connectedPair();

  // Ramki insert idą od razu, odbiorca widzi tekst w trakcie
  // pisania, nie dopiero po newline.
  const frames = a.sendRttText('cze');
  assert.deepEqual(frames, [{
    type: 'rtt', callId: a.call.callId, seq: 0, op: 'insert', text: 'cze',
  }]);
  let snapshot = b.receiveRttFrame('armani', frames[0]);
  assert.deepEqual(snapshot, { current: 'cze', history: [] });

  const more = a.sendRttText('ść');
  snapshot = b.receiveRttFrame('02:00:00:00:00:02', more[0]);
  assert.equal(snapshot.current, 'cześć');
  assert.deepEqual(snapshot.history, []);

  const backspace = a.sendRttBackspace(1);
  assert.equal(backspace.op, 'backspace');
  assert.equal(backspace.count, 1);
  snapshot = b.receiveRttFrame('armani', backspace);
  assert.equal(snapshot.current, 'cześ');

  const newline = a.sendRttNewline();
  snapshot = b.receiveRttFrame('armani', newline);
  assert.deepEqual(snapshot, { current: '', history: ['cześ'] });
  assert.equal(a.rttStatus().ownCurrent, '');
  assert.deepEqual(a.rttStatus().ownHistory, ['cześ']);
  assert.equal(rttFrames(transportA).length, 4);
});

test('RTT: blokada przed akceptacją i bez włączenia u obu stron', () => {
  const sessions = pair();
  const { a, b, transportA } = sessions;

  // Domyślnie wyłączony; włączenie przed akceptacją = Error,
  // nic nie wychodzi, stan zgłoszony przez rozmówcę nie uzbraja.
  assert.deepEqual(
    [a.rttStatus().localEnabled, a.rttStatus().peerEnabled],
    [false, false],
  );
  assert.throws(() => a.setRttEnabled(true), /zaakceptowanym połączeniu/);
  a.onRttState(true);
  assert.equal(a.rttStatus().peerEnabled, false);
  assert.throws(() => a.sendRttText('hej'), /zaakceptowanym połączeniu/);
  assert.equal(
    b.receiveRttFrame('armani', { seq: 0, op: 'insert', text: 'x' }),
    null,
  );
  assert.deepEqual(
    transportA.control.filter((item) => item.type.startsWith('rtt')),
    [],
  );

  // Dzwonienie to dalej nie akceptacja.
  const callId = a.initiateCall();
  b.onInvite(callId);
  assert.throws(() => a.setRttEnabled(true), /zaakceptowanym połączeniu/);
  assert.throws(() => b.setRttEnabled(true), /zaakceptowanym połączeniu/);

  // Po akceptacji nic nie włącza się samo: wysyłka wymaga
  // jawnego włączenia u obu stron.
  b.acceptCall();
  a.onAccept(callId);
  assert.throws(() => a.sendRttText('hej'), /wyłączony u Ciebie/);
  a.setRttEnabled(true);
  assert.deepEqual(
    transportA.control.at(-1),
    { type: 'rtt_state', callId, enabled: true },
  );
  assert.throws(() => a.sendRttText('hej'), /wyłączony u rozmówcy/);
  assert.deepEqual(rttFrames(transportA), []);
  b.onRttState(true);
  b.setRttEnabled(true);
  a.onRttState(true);
  assert.equal(a.sendRttText('hej').length, 1);
});

test('RTT: obcy i nie-znajomy odrzuceni, nic się nie zmienia', () => {
  const { a, b } = connectedPair();
  const frames = a.sendRttText('cześć');
  assert.equal(b.receiveRttFrame('armani', frames[0]).current, 'cześć');

  for (const stranger of ['ewa', 'nie-ma', '02:00:00:00:00:99', '']) {
    assert.equal(
      b.receiveRttFrame(stranger, { seq: 1, op: 'insert', text: 'X' }),
      null,
    );
  }
  assert.equal(b.rttStatus().current, 'cześć');

  // Znajomy wyłączony w książce w trakcie sesji też przestaje
  // mieć prawo RTT w obie strony.
  b.book.users.get('armani').enabled = false;
  assert.equal(
    b.receiveRttFrame('armani', { seq: 1, op: 'insert', text: 'X' }),
    null,
  );
  assert.equal(b.rttStatus().current, 'cześć');
  a.book.users.get('bakita').enabled = false;
  assert.throws(() => a.sendRttText('dalej'), /aktywnego znajomego/);
});

test('RTT: wyłączenie przez odbiorcę zatrzymuje nadawcę i czyści lokalnie', () => {
  const { a, b, transportA, transportB } = connectedPair();
  const frames = a.sendRttText('sekret');
  b.receiveRttFrame('armani', frames[0]);
  b.receiveRttFrame('armani', a.sendRttNewline());
  a.sendRttText('bieżąca');
  assert.deepEqual(b.rttStatus().history, ['sekret']);

  // Odbiorca wyłącza u siebie: rtt_state false do nadawcy,
  // lokalny tekst/historia/bufory wyczyszczone.
  b.setRttEnabled(false);
  assert.deepEqual(transportB.control.at(-1), {
    type: 'rtt_state', callId: b.call.callId, enabled: false,
  });
  assert.deepEqual(
    [b.rttStatus().localEnabled, b.rttStatus().current, b.rttStatus().history],
    [false, '', []],
  );
  // Ramki po wyłączeniu u odbiorcy nie są przyjmowane.
  assert.equal(b.receiveRttFrame('armani', rttFrames(transportA).at(-1)), null);

  // Nadawca po rtt_state false przestaje: wysyłka zablokowana.
  a.onRttState(false);
  assert.equal(a.rttStatus().peerEnabled, false);
  const sentBefore = rttFrames(transportA).length;
  assert.throws(() => a.sendRttText('dalej'), /wyłączony u rozmówcy/);
  assert.equal(rttFrames(transportA).length, sentBefore);
});

test('RTT: wyłączenie przez nadawcę w każdej chwili', () => {
  const { a, b, transportA } = connectedPair();
  a.sendRttText('linia');
  a.sendRttNewline();
  a.sendRttText('nowa');
  assert.deepEqual(a.rttStatus().ownHistory, ['linia']);

  a.setRttEnabled(false);
  assert.deepEqual(transportA.control.at(-1), {
    type: 'rtt_state', callId: a.call.callId, enabled: false,
  });
  assert.deepEqual(
    [a.rttStatus().localEnabled, a.rttStatus().ownCurrent,
      a.rttStatus().ownHistory, a.rttStatus().history],
    [false, '', [], []],
  );
  assert.throws(() => a.sendRttText('dalej'), /wyłączony u Ciebie/);

  // Rozmówca po stanie false też nie wyśle do nadawcy.
  b.onRttState(false);
  assert.throws(() => b.sendRttText('odpowiedź'), /wyłączony u rozmówcy/);

  // Wyłączenie poza połączeniem działa i nic nie wysyła.
  const idle = pair();
  idle.a.setRttEnabled(false);
  assert.deepEqual(idle.transportA.control, []);
});

test('RTT: duplikaty odrzucane, kolejność odtwarzana buforem', () => {
  const { b } = connectedPair();
  const frame = (seq, text) => ({
    type: 'rtt', callId: b.call.callId, seq, op: 'insert', text,
  });

  // Ramka z przyszłości czeka na brakującą.
  assert.equal(b.receiveRttFrame('armani', frame(1, 'b')), null);
  assert.equal(b.rttStatus().current, '');
  const snapshot = b.receiveRttFrame('armani', frame(0, 'a'));
  assert.equal(snapshot.current, 'ab');

  // Duplikaty już zastosowanych i zły callId/op: null, bez zmian.
  assert.equal(b.receiveRttFrame('armani', frame(0, 'a')), null);
  assert.equal(b.receiveRttFrame('armani', frame(1, 'b')), null);
  assert.equal(
    b.receiveRttFrame('armani', { ...frame(2, 'c'), callId: 'inny' }),
    null,
  );
  assert.equal(
    b.receiveRttFrame('armani', { seq: 2, op: 'nie-ma', text: 'c' }),
    null,
  );
  assert.equal(b.rttStatus().current, 'ab');
  assert.equal(b.receiveRttFrame('armani', frame(2, 'c')).current, 'abc');

  // Luka > 32: przeskok do najstarszej ramki z bufora.
  const other = connectedPair();
  let jumped = null;
  for (let seq = 5; seq <= 37; seq += 1) {
    jumped = other.b.receiveRttFrame('armani', {
      type: 'rtt', callId: other.b.call.callId,
      seq, op: 'insert', text: 'x',
    });
    if (seq < 37) assert.equal(jumped, null);
  }
  assert.equal(jumped.current, 'x'.repeat(33));
});

test('RTT: czyszczenie po rozłączeniu, bez cichego wznowienia', () => {
  const sessions = connectedPair();
  const { a, b } = sessions;
  const frames = a.sendRttText('historia');
  b.receiveRttFrame('armani', frames[0]);
  b.receiveRttFrame('armani', a.sendRttNewline());
  assert.deepEqual(b.rttStatus().history, ['historia']);

  const callId = a.call.callId;
  a.endCall();
  assert.deepEqual(
    [a.rttStatus().localEnabled, a.rttStatus().peerEnabled,
      a.rttStatus().ownHistory],
    [false, false, []],
  );
  assert.equal(b.onRemoteEnd(callId), true);
  assert.deepEqual(
    [b.rttStatus().localEnabled, b.rttStatus().peerEnabled,
      b.rttStatus().current, b.rttStatus().history],
    [false, false, '', []],
  );

  // Nowe połączenie nie wznawia RTT; po ponownym włączeniu
  // numeracja ramek zaczyna od 0.
  connect(sessions);
  assert.throws(() => a.sendRttText('znowu'), /wyłączony u Ciebie/);
  enableBoth(sessions);
  assert.equal(a.sendRttText('znowu')[0].seq, 0);
});

test('RTT: odrzucenie, timeout i zgoda wylacz resetują', () => {
  // Odrzucenie połączenia przychodzącego.
  const rejected = pair();
  const rejectedCall = rejected.a.initiateCall();
  rejected.b.onInvite(rejectedCall);
  rejected.b.rejectCall();
  assert.equal(rejected.b.rttStatus().localEnabled, false);
  assert.deepEqual(rejected.b.rttStatus().history, []);

  // Timeout dzwonienia (zegar sesji).
  const timedOut = pair();
  timedOut.a.setNow(0);
  timedOut.a.initiateCall();
  timedOut.a.setNow(31);
  assert.equal(timedOut.a.tick(), true);
  assert.equal(timedOut.a.rttStatus().localEnabled, false);

  // zgoda wylacz w trakcie aktywnego RTT: reset i historia znika,
  // ponowne włączenie zgody niczego nie wznawia.
  const { a, b } = connectedPair();
  const frames = a.sendRttText('sekret');
  b.receiveRttFrame('armani', frames[0]);
  b.receiveRttFrame('armani', a.sendRttNewline());
  a.disableAutomatic();
  assert.deepEqual(
    [a.rttStatus().localEnabled, a.rttStatus().peerEnabled,
      a.rttStatus().ownHistory],
    [false, false, []],
  );
  assert.throws(() => a.sendRttText('dalej'), /wyłączony u Ciebie/);
  a.enableAutomatic();
  assert.equal(a.rttStatus().localEnabled, false);
  assert.throws(() => a.sendRttText('dalej'), /wyłączony u Ciebie/);
});

test('RTT: limity chunka, tempa, linii i historii', () => {
  const { a, b, transportA } = connectedPair();

  // Chunk maks. 32 znaki, seq od 0.
  const frames = a.sendRttText('x'.repeat(70));
  assert.deepEqual(frames.map((frame) => frame.text.length), [32, 32, 6]);
  assert.deepEqual(frames.map((frame) => frame.seq), [0, 1, 2]);

  // Tempo maks. 100 znaków/s wg zegara sesji: nadmiar = Error
  // i nic nie wychodzi dla tego wywołania.
  a.setNow(10);
  a.sendRttNewline();
  a.sendRttText('y'.repeat(100));
  const sentBefore = rttFrames(transportA).length;
  assert.throws(() => a.sendRttText('z'), /limit tempa/);
  assert.equal(rttFrames(transportA).length, sentBefore);
  a.setNow(11);
  assert.equal(a.sendRttText('z').length, 1);

  // Bieżąca linia maks. 1000 znaków (tempo omijamy zegarem).
  const line = connectedPair();
  for (let second = 0; second < 10; second += 1) {
    line.a.setNow(second * 2);
    line.a.sendRttText('x'.repeat(100));
  }
  line.a.setNow(100);
  const lineSent = rttFrames(line.transportA).length;
  assert.throws(() => line.a.sendRttText('x'), /bieżąca linia maks\. 1000/);
  assert.equal(rttFrames(line.transportA).length, lineSent);

  // Odbiorca też przycina linię do 1000 znaków.
  let snapshot = null;
  for (let seq = 0; seq < 40; seq += 1) {
    snapshot = b.receiveRttFrame('armani', {
      type: 'rtt', callId: b.call.callId,
      seq, op: 'insert', text: 'q'.repeat(32),
    });
  }
  assert.equal([...snapshot.current].length, 1000);

  // Historia tylko sesji, maks. 100 linii (kanał wprost).
  const channel = new RttChannel();
  channel.setLocalEnabled(true);
  let seq = 0;
  for (let index = 0; index < 105; index += 1) {
    channel.applyFrame({ seq, op: 'insert', text: `linia${index}` });
    seq += 1;
    channel.applyFrame({ seq, op: 'newline' });
    seq += 1;
  }
  assert.equal(channel.status().history.length, 100);
  assert.equal(channel.status().history[0], 'linia5');
  assert.equal(channel.status().history.at(-1), 'linia104');
});

test('RTT: telemetria rtt.frame tylko direction i length_bucket', () => {
  const records = [];
  const sessions = pair({
    a: { telemetry: new Telemetry({ enabled: true, sink: records }) },
    b: { telemetry: new Telemetry({ enabled: true, sink: records }) },
  });
  connect(sessions);
  enableBoth(sessions);
  sessions.a.enableAutomatic('telemetria');
  sessions.b.enableAutomatic('telemetria');

  const frames = sessions.a.sendRttText('tajnytekst');
  sessions.b.receiveRttFrame('armani', frames[0]);

  const rttRecords = records.filter((record) => record.name === 'rtt.frame');
  assert.deepEqual(
    rttRecords.map((record) => record.attributes.direction),
    ['out', 'in'],
  );
  for (const record of rttRecords) {
    assert.equal(record.attributes.length_bucket, '1-10');
    assert.deepEqual(
      Object.keys(record.attributes).sort(),
      ['direction', 'length_bucket', 'outcome'],
    );
  }
  assert.equal(JSON.stringify(records).includes('tajnytekst'), false);
});

test('CLI: parser komendy rtt i help', () => {
  assert.deepEqual(parseCommand('rtt'), {
    command: 'rtt', argument: 'status', text: null,
  });
  assert.deepEqual(parseCommand('rtt status'), {
    command: 'rtt', argument: 'status', text: null,
  });
  assert.deepEqual(parseCommand('rtt wlacz'), {
    command: 'rtt', argument: 'enable', text: null,
  });
  assert.deepEqual(parseCommand('rtt wyłącz'), {
    command: 'rtt', argument: 'disable', text: null,
  });
  assert.deepEqual(parseCommand('rtt Cześć na żywo'), {
    command: 'rtt_send', text: 'Cześć na żywo',
  });
  // Słowo sterujące w zdaniu to tekst, nie komenda.
  assert.deepEqual(parseCommand('rtt wlacz teraz proszę'), {
    command: 'rtt_send', text: 'wlacz teraz proszę',
  });
  assert.match(helpText(), /rtt wlacz\|wylacz\|status/);
  assert.match(helpText(), /rtt <tekst>/);
});
