// WebRTC (webrtc.js): Node nie ma wbudowanego RTCPeerConnection,
// więc interfejs z wstrzykiwanym backendem i fałszywym backendem
// do testów, zero zależności. STUN/TURN tylko z konfiguracji
// użytkownika (żaden obcy serwer domyślnie), sygnalizacja SDP/ICE
// tylko do znajomego po akceptacji przez kanał sesji, bramka
// zgody nadawcy, kanał odbiorcy, zamknięcie przy zgoda wylacz.
// Uruchomienie: cd node && node --test

import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  AddressBook,
  FakeRtcBackend,
  InMemoryTransport,
  Relation,
  Session,
  User,
  WebRtcTransport,
  iceServersFromEnv,
  normalizeIceServers,
  rtcBackendFromGlobal,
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

function pair() {
  const transportA = new InMemoryTransport();
  const transportB = new InMemoryTransport();
  const a = new Session({
    book: book('armani', 'bakita'),
    peerSelector: 'bakita',
    transport: transportA,
  });
  const b = new Session({
    book: book('bakita', 'armani'),
    peerSelector: 'armani',
    transport: transportB,
  });
  return { a, b, transportA, transportB };
}

function connect({ a, b }) {
  const callId = a.initiateCall();
  b.onInvite(callId);
  b.acceptCall();
  a.onAccept(callId);
  return callId;
}

function webrtcSignals(transport) {
  return transport.control.filter(
    (item) => item.type.startsWith('webrtc_'),
  );
}

test('WebRTC: brak domyślnych serwerów STUN/TURN', async () => {
  assert.deepEqual(normalizeIceServers(), []);
  assert.deepEqual(normalizeIceServers([]), []);
  assert.deepEqual(iceServersFromEnv({}), []);
  assert.deepEqual(
    iceServersFromEnv({ COMMUNICATOR_WEBRTC_ICE_SERVERS: '  ' }),
    [],
  );
  // W Node nie ma globalnego RTCPeerConnection.
  assert.equal(rtcBackendFromGlobal({}), null);

  // Bez konfiguracji użytkownika backend dostaje pustą listę:
  // żaden obcy serwer nie jest wpisany na sztywno.
  const sessions = pair();
  connect(sessions);
  const backend = new FakeRtcBackend();
  const webrtc = new WebRtcTransport({
    session: sessions.a, backend, environ: {},
  });
  assert.deepEqual(webrtc.status().iceServers, []);
  webrtc.enable();
  await webrtc.start();
  assert.deepEqual(backend.connections[0].config, { iceServers: [] });

  // Konfiguracja tylko od użytkownika: argument albo env.
  assert.deepEqual(
    iceServersFromEnv({
      COMMUNICATOR_WEBRTC_ICE_SERVERS:
        'stun:stun.example.com:3478, turn:turn.example.com:3478',
    }),
    [
      { urls: 'stun:stun.example.com:3478' },
      { urls: 'turn:turn.example.com:3478' },
    ],
  );
  assert.deepEqual(
    iceServersFromEnv({
      COMMUNICATOR_WEBRTC_ICE_SERVERS: JSON.stringify([{
        urls: 'turn:turn.example.com:3478',
        username: 'armani',
        credential: 'sekret',
      }]),
    }),
    [{
      urls: 'turn:turn.example.com:3478',
      username: 'armani',
      credential: 'sekret',
    }],
  );
  // Błędna konfiguracja to błąd, nie cichy cudzy serwer.
  assert.throws(
    () => normalizeIceServers([{ urls: 'https://example.com' }]),
    /nieprawidłowy adres serwera ICE/,
  );
  assert.throws(
    () => iceServersFromEnv({ COMMUNICATOR_WEBRTC_ICE_SERVERS: '[{' }),
    /nie jest poprawnym JSON/,
  );

  // Status nie pokazuje credential TURN.
  const configured = new WebRtcTransport({
    session: sessions.a,
    backend: new FakeRtcBackend(),
    iceServers: [{
      urls: 'turn:turn.example.com:3478',
      username: 'armani',
      credential: 'sekret',
    }],
  });
  assert.deepEqual(configured.status().iceServers, [{
    urls: 'turn:turn.example.com:3478',
    hasUsername: true,
    hasCredential: true,
  }]);
  assert.equal(JSON.stringify(configured.status()).includes('sekret'), false);
});

test('WebRTC: bez wstrzykniętego backendu niedostępny, nic nie wychodzi', async () => {
  const sessions = pair();
  connect(sessions);
  const webrtc = new WebRtcTransport({ session: sessions.a, environ: {} });
  assert.equal(webrtc.available, false);
  assert.throws(() => webrtc.enable(), /nie ma wbudowanego RTCPeerConnection/);
  await assert.rejects(() => webrtc.start(), /niedostępny/);
  assert.deepEqual(webrtcSignals(sessions.transportA), []);

  // Przeglądarkowy kształt: fabryka z globalnego RTCPeerConnection.
  class BrowserPc {
    constructor(config) { this.config = config; }
  }
  const factory = rtcBackendFromGlobal({ RTCPeerConnection: BrowserPc });
  assert.equal(factory({ iceServers: [] }).config.iceServers.length, 0);
});

test('WebRTC: blokada przed akceptacją połączenia', async () => {
  const sessions = pair();
  const backend = new FakeRtcBackend();
  const webrtc = new WebRtcTransport({
    session: sessions.a, backend, environ: {},
  });

  assert.throws(() => webrtc.enable(), /zaakceptowanym połączeniu/);
  await assert.rejects(() => webrtc.start(), /zaakceptowanym połączeniu/);
  assert.equal(
    await webrtc.receiveSignal('bakita', {
      type: 'webrtc_offer',
      description: { type: 'offer', sdp: 'sdp' },
    }),
    null,
  );

  // Dzwonienie to dalej nie akceptacja.
  const callId = sessions.a.initiateCall();
  sessions.b.onInvite(callId);
  assert.throws(() => webrtc.enable(), /zaakceptowanym połączeniu/);
  assert.equal(backend.connections.length, 0);
  assert.deepEqual(webrtcSignals(sessions.transportA), []);
});

test('WebRTC: blokada bez zgody i dla obcego', async () => {
  const sessions = pair();
  connect(sessions);
  const backendA = new FakeRtcBackend();
  const backendB = new FakeRtcBackend();
  const webrtcA = new WebRtcTransport({
    session: sessions.a, backend: backendA, environ: {},
  });
  const webrtcB = new WebRtcTransport({
    session: sessions.b, backend: backendB, environ: {},
  });

  // Domyślnie wyłączony: bez jawnego enable (zgoda) start
  // i przyjęcie offera są zablokowane, nic nie wychodzi.
  assert.equal(webrtcA.enabled, false);
  await assert.rejects(() => webrtcA.start(), /Brak zgody nadawcy/);
  assert.equal(
    await webrtcB.receiveSignal('armani', {
      type: 'webrtc_offer',
      callId: sessions.b.call.callId,
      description: { type: 'offer', sdp: 'sdp' },
    }),
    null,
  );
  assert.equal(backendA.connections.length, 0);
  assert.equal(backendB.connections.length, 0);
  assert.deepEqual(webrtcSignals(sessions.transportA), []);
  assert.deepEqual(webrtcSignals(sessions.transportB), []);

  // Obcy/nie-znajomy nie wstrzyknie sygnalizacji nawet po
  // włączeniu u odbiorcy.
  webrtcB.enable();
  for (const stranger of ['ewa', 'nie-ma', '']) {
    assert.equal(
      await webrtcB.receiveSignal(stranger, {
        type: 'webrtc_offer',
        callId: sessions.b.call.callId,
        description: { type: 'offer', sdp: 'sdp' },
      }),
      null,
    );
  }
  assert.equal(backendB.connections.length, 0);
  assert.deepEqual(webrtcSignals(sessions.transportB), []);

  // Znajomy wyłączony w książce w trakcie sesji: też blokada.
  sessions.a.book.users.get('bakita').enabled = false;
  assert.throws(() => webrtcA.enable(), /aktywnego znajomego/);
});

test('WebRTC: offer/answer/ice przez fałszywy backend i kanał sesji', async () => {
  const sessions = pair();
  const callId = connect(sessions);
  const backendA = new FakeRtcBackend();
  const backendB = new FakeRtcBackend();
  const webrtcA = new WebRtcTransport({
    session: sessions.a, backend: backendA, environ: {},
  });
  const webrtcB = new WebRtcTransport({
    session: sessions.b, backend: backendB, environ: {},
  });
  webrtcA.enable();
  webrtcB.enable();

  const offer = await webrtcA.start();
  assert.equal(offer.type, 'offer');
  assert.deepEqual(webrtcSignals(sessions.transportA), [{
    type: 'webrtc_offer', callId, description: offer,
  }]);

  const answered = await webrtcB.receiveSignal(
    'armani', webrtcSignals(sessions.transportA)[0],
  );
  assert.equal(answered.kind, 'offer');
  assert.equal(answered.description.type, 'answer');
  assert.deepEqual(
    backendB.connections[0].remoteDescription, offer,
  );
  assert.deepEqual(webrtcSignals(sessions.transportB), [{
    type: 'webrtc_answer', callId, description: answered.description,
  }]);

  const accepted = await webrtcA.receiveSignal(
    'bakita', webrtcSignals(sessions.transportB)[0],
  );
  assert.equal(accepted.kind, 'answer');
  assert.deepEqual(
    backendA.connections[0].remoteDescription, answered.description,
  );

  // Kandydaci ICE backendu idą kanałem sesji; koniec kandydatów
  // to candidate: null.
  backendA.connections[0].emitIceCandidate({
    candidate: 'candidate:1 1 udp 1 192.168.1.20 5000 typ host',
    sdpMid: '0',
    sdpMLineIndex: 0,
  });
  backendA.connections[0].emitIceCandidate(null);
  const iceSignals = webrtcSignals(sessions.transportA)
    .filter((item) => item.type === 'webrtc_ice');
  assert.equal(iceSignals.length, 2);
  assert.equal(iceSignals[1].candidate, null);
  for (const signal of iceSignals) {
    const received = await webrtcB.receiveSignal('armani', signal);
    assert.equal(received.kind, 'ice');
  }
  assert.equal(backendB.connections[0].addedIceCandidates.length, 2);
  assert.equal(
    backendB.connections[0].addedIceCandidates[0].sdpMid, '0',
  );

  // Nieprawidłowe SDP/ICE i zły callId: null, bez zmian.
  assert.equal(
    await webrtcB.receiveSignal('armani', {
      type: 'webrtc_offer', callId,
      description: { type: 'offer', sdp: '' },
    }),
    null,
  );
  assert.equal(
    await webrtcB.receiveSignal('armani', {
      type: 'webrtc_ice', callId: 'inny', candidate: null,
    }),
    null,
  );
});

test('WebRTC: zgoda wylacz zamyka, bez cichego wznowienia', async () => {
  const sessions = pair();
  connect(sessions);
  const backend = new FakeRtcBackend();
  const webrtc = new WebRtcTransport({
    session: sessions.a, backend, environ: {},
  });
  webrtc.enable();
  await webrtc.start();
  assert.equal(webrtc.active, true);
  const pc = backend.connections[0];

  sessions.a.disableAutomatic(); // zgoda wylacz
  assert.equal(webrtc.enabled, false);
  assert.equal(webrtc.active, false);
  assert.equal(pc.closed, true);

  // Kandydat po zamknięciu nie wychodzi, start bez nowego
  // jawnego włączenia zablokowany.
  const sentBefore = webrtcSignals(sessions.transportA).length;
  pc.emitIceCandidate({ candidate: 'candidate:late', sdpMid: '0' });
  assert.equal(webrtcSignals(sessions.transportA).length, sentBefore);
  await assert.rejects(() => webrtc.start(), /Brak zgody nadawcy/);
  sessions.a.enableAutomatic();
  await assert.rejects(() => webrtc.start(), /Brak zgody nadawcy/);
});

test('WebRTC: kanał odbiorcy i wstrzyknięty kanał sygnalizacji', async () => {
  const sessions = pair();
  connect(sessions);
  const sent = [];
  const webrtc = new WebRtcTransport({
    session: sessions.a,
    backend: new FakeRtcBackend(),
    environ: {},
    signaling: (message) => sent.push(message),
  });
  webrtc.enable();
  await webrtc.start();
  // Sygnalizacja poszła wstrzykniętym kanałem, nie transportem sesji.
  assert.equal(sent.length, 1);
  assert.equal(sent[0].type, 'webrtc_offer');
  assert.deepEqual(webrtcSignals(sessions.transportA), []);

  // Zdalne audio przez kanał odbiorcy: wyciszenie blokuje,
  // włączenie dostarcza.
  const router = sessions.a.voiceRouter;
  const pcm = Buffer.alloc(640);
  assert.equal(webrtc.receiveRemoteAudio(pcm).status, 'delivered');
  router.setEnabled(router.preferred, false);
  assert.notEqual(webrtc.receiveRemoteAudio(pcm).status, 'delivered');
  router.setEnabled(router.preferred, true);
  assert.equal(webrtc.receiveRemoteAudio(pcm).status, 'delivered');

  // Zamknięcie przez użytkownika gasi też dostarczanie audio.
  webrtc.close();
  assert.notEqual(webrtc.receiveRemoteAudio(pcm).status, 'delivered');
});
