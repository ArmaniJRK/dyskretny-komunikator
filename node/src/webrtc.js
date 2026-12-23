// WebRTC — interfejs i reguły, bez wbudowanego silnika.
//
// Node nie ma wbudowanego RTCPeerConnection (to API przeglądarki),
// więc ten moduł celowo NIE udaje kompletnego WebRTC i nie ma
// żadnych zależności: backend jest wstrzykiwany przez użytkownika
// (przeglądarkowy RTCPeerConnection przez rtcBackendFromGlobal
// albo pakiet użytkownika jako fabryka połączeń), a do testów
// jest FakeRtcBackend. Odpowiednik reguł webrtc_transport.py
// (tam opcjonalny aiortc); tu silnik dostarcza wywołujący.
//
// Reguły komunikatora obowiązują WebRTC tak samo jak głos, myśli
// i RTT:
//   - sygnalizacja SDP/ICE tylko do znajomego z książki
//     (friend+enabled) i tylko po akceptacji połączenia
//     (session.audioAllowed), przez wstrzyknięty kanał sesji
//     (domyślnie transport sesji, sendControl),
//   - domyślnie wyłączony; jawne enable() lokalnego właściciela
//     w zaakceptowanym połączeniu jest zgodą nadawcy na ten
//     strumień, a start()/odpowiedź na offer niosą jednorazowy
//     token bramki zgody (rodzaj call). Automatyczny WebRTC
//     w tle nie istnieje; zgoda wylacz zamyka połączenie
//     i gasi włączenie, bez cichego wznowienia,
//   - konfiguracja STUN/TURN tylko od użytkownika: argument
//     iceServers albo zmienna środowiskowa
//     COMMUNICATOR_WEBRTC_ICE_SERVERS. Żaden obcy serwer nie
//     jest domyślny: bez konfiguracji lista jest pusta
//     (połączenie tylko host/srflx z lokalnych interfejsów,
//     o ile backend tak umie),
//   - zdalne audio dostarcza kanał odbiorcy (voiceRouter sesji:
//     słuchawki/V2K, wyciszenie odbiorcy działa w każdej chwili),
//   - chatbot WebRTC nie dotyczy: bot nie jest człowiekiem
//     ani znajomym i nie ma sesji połączenia.
//
// Kontrakt backendu: fabryka (config) => peerConnection, gdzie
// config = {iceServers: [{urls, username?, credential?}]}, a
// peerConnection ma metody createOffer/createAnswer/
// setLocalDescription/setRemoteDescription/addIceCandidate/close
// (sync albo Promise) i przypisywalne onicecandidate
// ({candidate}) — kształt przeglądarkowego RTCPeerConnection.

/** Zmienna środowiskowa z serwerami ICE użytkownika. */
export const WEBRTC_ENV_ICE_SERVERS = 'COMMUNICATOR_WEBRTC_ICE_SERVERS';

const ICE_URL_SCHEMES = ['stun:', 'stuns:', 'turn:', 'turns:'];

/** WebRTC zablokowane, niedostępne albo sygnalizacja nieprawidłowa. */
export class WebRtcError extends Error {}

function normalizeIceUrls(urls) {
  const list = Array.isArray(urls) ? urls : [urls];
  const clean = list.map((url) => String(url ?? '').trim()).filter(Boolean);
  if (clean.length === 0) {
    throw new WebRtcError(
      'WebRTC: serwer ICE bez adresu (urls). Konfiguracja STUN/TURN '
      + 'pochodzi tylko od użytkownika; żaden serwer nie jest domyślny.',
    );
  }
  for (const url of clean) {
    if (!ICE_URL_SCHEMES.some((scheme) => url.toLowerCase().startsWith(scheme))) {
      throw new WebRtcError(
        `WebRTC: nieprawidłowy adres serwera ICE ${JSON.stringify(url)} `
        + '(dozwolone stun:/stuns:/turn:/turns:).',
      );
    }
  }
  return clean.length === 1 ? clean[0] : clean;
}

/**
 * Normalizuje listę serwerów ICE użytkownika. Domyślnie pusta:
 * żaden obcy STUN/TURN nie jest wpisany na sztywno. Błędny wpis
 * zgłasza WebRtcError zamiast cichego zastąpienia cudzym serwerem.
 */
export function normalizeIceServers(servers) {
  if (servers === undefined || servers === null) return [];
  if (!Array.isArray(servers)) {
    throw new WebRtcError(
      'WebRTC: iceServers musi być listą {urls, username?, credential?}.',
    );
  }
  return servers.map((server) => {
    if (!server || typeof server !== 'object') {
      throw new WebRtcError(
        'WebRTC: wpis iceServers musi być obiektem {urls, ...}.',
      );
    }
    const normalized = { urls: normalizeIceUrls(server.urls) };
    if (server.username !== undefined && server.username !== null) {
      normalized.username = String(server.username);
    }
    if (server.credential !== undefined && server.credential !== null) {
      normalized.credential = String(server.credential);
    }
    return normalized;
  });
}

/**
 * Serwery ICE ze środowiska użytkownika: zmienna
 * COMMUNICATOR_WEBRTC_ICE_SERVERS jako lista JSON
 * ([{"urls":"turn:...","username":"...","credential":"..."}])
 * albo adresy rozdzielone przecinkami (stun:...,turn:...).
 * Brak zmiennej = pusta lista, żaden domyślny serwer.
 */
export function iceServersFromEnv(environ = process.env) {
  const raw = String(environ?.[WEBRTC_ENV_ICE_SERVERS] ?? '').trim();
  if (!raw) return [];
  if (raw.startsWith('[')) {
    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch {
      throw new WebRtcError(
        `WebRTC: ${WEBRTC_ENV_ICE_SERVERS} nie jest poprawnym JSON.`,
      );
    }
    return normalizeIceServers(parsed);
  }
  return normalizeIceServers(
    raw.split(',').map((url) => ({ urls: url.trim() })).filter(
      (server) => server.urls,
    ),
  );
}

/**
 * Backend z globalnego RTCPeerConnection (przeglądarka).
 * W Node zwraca null: silnik trzeba wstrzyknąć samemu.
 */
export function rtcBackendFromGlobal(globalObject = globalThis) {
  const PeerConnection = globalObject?.RTCPeerConnection;
  if (typeof PeerConnection !== 'function') return null;
  return (config) => new PeerConnection(config);
}

/**
 * Fałszywe połączenie do testów/demo: kształt RTCPeerConnection,
 * deterministyczne SDP wyraźnie oznaczone jako fake, zero sieci.
 */
export class FakeRtcPeerConnection {
  constructor(config = {}) {
    this.config = config;
    this.iceServers = config.iceServers ?? [];
    this.localDescription = null;
    this.remoteDescription = null;
    this.addedIceCandidates = [];
    this.closed = false;
    this.onicecandidate = null;
    this.counter = 0;
  }

  #requireOpen(action) {
    if (this.closed) {
      throw new WebRtcError(`FakeRtcPeerConnection: ${action} po close().`);
    }
  }

  async createOffer() {
    this.#requireOpen('createOffer');
    this.counter += 1;
    return { type: 'offer', sdp: `fake-offer-sdp-${this.counter}` };
  }

  async createAnswer() {
    this.#requireOpen('createAnswer');
    if (!this.remoteDescription) {
      throw new WebRtcError(
        'FakeRtcPeerConnection: createAnswer bez remoteDescription.',
      );
    }
    this.counter += 1;
    return { type: 'answer', sdp: `fake-answer-sdp-${this.counter}` };
  }

  async setLocalDescription(description) {
    this.#requireOpen('setLocalDescription');
    this.localDescription = { ...description };
  }

  async setRemoteDescription(description) {
    this.#requireOpen('setRemoteDescription');
    this.remoteDescription = { ...description };
  }

  async addIceCandidate(candidate) {
    this.#requireOpen('addIceCandidate');
    this.addedIceCandidates.push(candidate ?? null);
  }

  /** Pomoc testowa: udaje kandydata ICE z backendu. */
  emitIceCandidate(candidate) {
    this.onicecandidate?.({ candidate });
  }

  close() {
    this.closed = true;
  }
}

/** Fałszywy backend do testów: zbiera utworzone połączenia. */
export class FakeRtcBackend {
  constructor() {
    this.connections = [];
  }

  createPeerConnection(config) {
    const connection = new FakeRtcPeerConnection(config);
    this.connections.push(connection);
    return connection;
  }

  /** Fabryka w kształcie wymaganym przez WebRtcTransport. */
  get factory() {
    return (config) => this.createPeerConnection(config);
  }
}

function normalizeBackend(backend) {
  if (backend === undefined || backend === null) return null;
  if (typeof backend === 'function') return backend;
  if (typeof backend.createPeerConnection === 'function') {
    return (config) => backend.createPeerConnection(config);
  }
  throw new WebRtcError(
    'WebRTC: backend musi być fabryką (config) => peerConnection '
    + 'albo obiektem z createPeerConnection(config).',
  );
}

function normalizeDescription(description, expectedType) {
  const type = description?.type;
  const sdp = description?.sdp;
  if (type !== expectedType || typeof sdp !== 'string' || !sdp) {
    throw new WebRtcError(
      `WebRTC: nieprawidłowy opis SDP (oczekiwano type=${expectedType} `
      + 'i niepustego sdp). Nic nie zostało wysłane.',
    );
  }
  return { type, sdp };
}

function normalizeCandidate(candidate) {
  if (candidate === null || candidate === undefined) return null;
  // Przeglądarkowy RTCIceCandidate ma toJSON(); zwykły obiekt też działa.
  const value = typeof candidate.toJSON === 'function'
    ? candidate.toJSON() : candidate;
  if (!value || typeof value.candidate !== 'string') {
    throw new WebRtcError(
      'WebRTC: nieprawidłowy kandydat ICE (brak pola candidate).',
    );
  }
  const normalized = { candidate: value.candidate };
  if (value.sdpMid !== undefined && value.sdpMid !== null) {
    normalized.sdpMid = String(value.sdpMid);
  }
  if (value.sdpMLineIndex !== undefined && value.sdpMLineIndex !== null) {
    normalized.sdpMLineIndex = Number(value.sdpMLineIndex);
  }
  return normalized;
}

/**
 * Transport WebRTC jednej sesji 1:1 ze znajomym.
 *
 * Wymaga sesji (Session albo równoważny obiekt: book, peerId,
 * audioAllowed, call.callId, transport.sendControl, consent,
 * voiceRouter). Sygnalizacja idzie wstrzykniętym kanałem sesji:
 * opcja signaling (funkcja albo {send}) albo domyślnie
 * session.transport.sendControl. Komunikaty:
 *   {type: 'webrtc_offer', callId, description: {type, sdp}}
 *   {type: 'webrtc_answer', callId, description: {type, sdp}}
 *   {type: 'webrtc_ice', callId, candidate | null}
 */
export class WebRtcTransport {
  /**
   * @param {object} options
   * @param {object} options.session sesja ze znajomym (Session)
   * @param {Function|object} [options.backend] wstrzyknięty silnik:
   *   fabryka (config) => peerConnection albo obiekt
   *   z createPeerConnection; brak = WebRTC niedostępny
   *   (Node nie ma RTCPeerConnection), nic nie wychodzi
   * @param {Array} [options.iceServers] serwery STUN/TURN tylko
   *   od użytkownika; pominięte = środowisko
   *   (COMMUNICATOR_WEBRTC_ICE_SERVERS), jawne [] = bez serwerów
   * @param {object} [options.environ] środowisko (testy)
   * @param {Function|object} [options.signaling] wstrzyknięty
   *   kanał sygnalizacji sesji; domyślnie transport sesji
   * @param {object} [options.consent] bramka zgody nadawcy;
   *   domyślnie session.consent
   * @param {object} [options.voiceRouter] kanał odbiorcy;
   *   domyślnie session.voiceRouter
   */
  constructor({
    session,
    backend = null,
    iceServers = undefined,
    environ = process.env,
    signaling = null,
    consent = null,
    voiceRouter = null,
  } = {}) {
    if (!session || !session.book || !session.peerId) {
      throw new WebRtcError(
        'WebRTC: wymagana sesja ze znajomym (book, peerId, '
        + 'audioAllowed, transport, consent).',
      );
    }
    this.session = session;
    this.peerId = session.peerId;
    this.backendFactory = normalizeBackend(backend);
    this.iceServers = iceServers === undefined
      ? iceServersFromEnv(environ)
      : normalizeIceServers(iceServers);
    this.signaling = signaling;
    this.consent = consent ?? session.consent ?? null;
    this.voiceRouter = voiceRouter ?? session.voiceRouter ?? null;
    this.enabled = false; // zgoda lokalnego właściciela, domyślnie off
    this.peerConnection = null;
    // Kandydaci ICE backendu przed wysłaniem offer/answer czekają
    // w kolejce, żeby nie wyprzedzić sygnalizacji SDP.
    this.signalingSent = false;
    this.pendingIce = [];
    // zgoda wylacz zamyka WebRTC i gasi włączenie, bez wznowienia.
    this.consent?.onDisable?.((kind) => {
      if (kind === 'all') this.close();
    });
  }

  /** Czy wstrzyknięto backend (w Node bez niego: niedostępny). */
  get available() {
    return this.backendFactory !== null;
  }

  get active() {
    return Boolean(this.peerConnection && !this.peerConnection.closed);
  }

  /** Stan bez sekretów: credential TURN nigdy nie wychodzi. */
  status() {
    return {
      available: this.available,
      enabled: this.enabled,
      active: this.active,
      peerId: this.peerId,
      iceServers: this.iceServers.map((server) => ({
        urls: server.urls,
        hasUsername: Boolean(server.username),
        hasCredential: Boolean(server.credential),
      })),
    };
  }

  /**
   * Jawne włączenie WebRTC przez lokalnego właściciela w
   * zaakceptowanym połączeniu ze znajomym: to zgoda nadawcy na
   * ten strumień. Przed akceptacją / dla nie-znajomego /
   * bez backendu zgłasza WebRtcError i nic nie wychodzi.
   * Samo włączenie niczego nie wysyła; offer robi start().
   */
  enable() {
    this.#requireAvailable();
    this.#requireAcceptedFriend();
    this.enabled = true;
    return this.status();
  }

  /**
   * Wyłączenie i zamknięcie w każdej chwili (też zgoda wylacz):
   * połączenie zamykane, włączenie gaśnie, nic nie wznawia się
   * po cichu. Idempotentne.
   */
  close() {
    if (this.peerConnection) {
      try {
        this.peerConnection.onicecandidate = null;
        this.peerConnection.close();
      } catch {
        // Zamknięcie ma działać zawsze, także przy błędzie backendu.
      }
      this.peerConnection = null;
    }
    this.signalingSent = false;
    this.pendingIce = [];
    this.enabled = false;
    return this.status();
  }

  /** Wyłączenie przez użytkownika to samo co close(). */
  disable() {
    return this.close();
  }

  /**
   * Start jako nadawca offera: wymaga wcześniejszego enable()
   * (zgoda), zaakceptowanego połączenia ze znajomym i backendu.
   * Wysyła webrtc_offer kanałem sesji; kandydaci ICE backendu
   * idą jako webrtc_ice, dopóki WebRTC jest włączony i aktywny.
   * Zwraca wysłany opis {type: 'offer', sdp}.
   */
  async start() {
    this.#requireEnabled();
    const pc = this.#ensurePeerConnection();
    const description = normalizeDescription(
      await pc.createOffer(), 'offer',
    );
    await pc.setLocalDescription(description);
    // Token jawnej komendy przed wysyłką sygnalizacji.
    this.#authorizeSignaling();
    this.#sendSignal({
      type: 'webrtc_offer',
      callId: this.session.call?.callId ?? null,
      description,
    });
    this.#flushPendingIce();
    return description;
  }

  /**
   * Sygnalizacja od rozmówcy (offer/answer/ice). Zwraca
   * {kind, description?} po obsłużeniu albo null, gdy odrzucona:
   * obcy/nie-znajomy, brak akceptacji, WebRTC niewłączony u
   * siebie, zły callId/komunikat — wtedy nic się nie zmienia
   * i nic nie wychodzi. Na offer odpowiada webrtc_answer.
   */
  async receiveSignal(senderSelector, message) {
    let sender = null;
    try {
      sender = this.session.book.resolveUser(senderSelector);
    } catch {
      sender = null; // nieprawidłowy adres/numer = obcy
    }
    if (!sender || sender.id !== this.peerId || !sender.canConnect) {
      return null;
    }
    if (!this.enabled || !this.session.audioAllowed) return null;
    if (!message || typeof message !== 'object') return null;
    if (message.callId !== undefined && message.callId !== null
        && message.callId !== this.session.call?.callId) {
      return null;
    }
    if (message.type === 'webrtc_offer') {
      let description;
      try {
        description = normalizeDescription(message.description, 'offer');
      } catch {
        return null; // nieprawidłowe SDP: nic się nie zmienia
      }
      const pc = this.#ensurePeerConnection();
      await pc.setRemoteDescription(description);
      const answer = normalizeDescription(
        await pc.createAnswer(), 'answer',
      );
      await pc.setLocalDescription(answer);
      this.#authorizeSignaling();
      this.#sendSignal({
        type: 'webrtc_answer',
        callId: this.session.call?.callId ?? null,
        description: answer,
      });
      this.#flushPendingIce();
      return { kind: 'offer', description: answer };
    }
    if (message.type === 'webrtc_answer') {
      if (!this.active) return null;
      let description;
      try {
        description = normalizeDescription(message.description, 'answer');
      } catch {
        return null;
      }
      await this.peerConnection.setRemoteDescription(description);
      return { kind: 'answer', description };
    }
    if (message.type === 'webrtc_ice') {
      if (!this.active) return null;
      let candidate;
      try {
        candidate = normalizeCandidate(message.candidate ?? null);
      } catch {
        return null;
      }
      await this.peerConnection.addIceCandidate(candidate);
      return { kind: 'ice', candidate };
    }
    return null;
  }

  /**
   * Zdalne audio z WebRTC do kanału odbiorcy (słuchawki/V2K):
   * bramka znajomy + akceptacja + przełącznik odbiorcy jak przy
   * receiveAudioFrame sesji; wyciszony kanał blokuje bez
   * cichego fallbacku.
   */
  receiveRemoteAudio(pcm) {
    if (!this.voiceRouter) {
      return { status: 'blocked', channel: null, reason: 'brak kanału odbiorcy' };
    }
    return this.voiceRouter.deliverPcm(pcm, {
      senderId: this.peerId,
      canConnect: this.session.book.canConnect(this.peerId),
      audioAllowed: Boolean(this.session.audioAllowed && this.enabled),
    });
  }

  #requireAvailable() {
    if (!this.available) {
      throw new WebRtcError(
        'WebRTC niedostępny: Node nie ma wbudowanego '
        + 'RTCPeerConnection; wstrzyknij backend (przeglądarkowy '
        + 'RTCPeerConnection albo pakiet użytkownika). '
        + 'Nic nie zostało wysłane.',
      );
    }
  }

  #requireAcceptedFriend() {
    if (!this.session.audioAllowed) {
      throw new WebRtcError(
        'WebRTC tylko w zaakceptowanym połączeniu ze znajomym: '
        + 'przed akceptacją sygnalizacja nie wychodzi.',
      );
    }
    if (!this.session.book.canConnect(this.peerId)) {
      throw new WebRtcError(
        `Brak połączenia z ${this.peerId}: WebRTC tylko do aktywnego `
        + 'znajomego z książki. Nic nie zostało wysłane.',
      );
    }
  }

  #requireEnabled() {
    this.#requireAvailable();
    this.#requireAcceptedFriend();
    if (!this.enabled) {
      throw new WebRtcError(
        'Brak zgody nadawcy na WebRTC: domyślnie wyłączony, włącz '
        + 'jawnie (enable) w zaakceptowanym połączeniu. '
        + 'Nic nie zostało wysłane.',
      );
    }
  }

  // Bramka zgody przed wysyłką sygnalizacji: jednorazowy token
  // jawnej komendy (rodzaj call), jak zadzwon. Kandydaci ICE
  // należą do tego samego jawnie włączonego strumienia i są
  // bramkowani stanem enabled/active przy każdej wysyłce.
  #authorizeSignaling() {
    if (!this.consent) {
      throw new WebRtcError(
        'Brak bramki zgody nadawcy: sygnalizacja WebRTC nie wychodzi.',
      );
    }
    const token = this.consent.grantExplicit('call');
    this.consent.authorize('call', { token });
  }

  #ensurePeerConnection() {
    if (this.active) return this.peerConnection;
    const pc = this.backendFactory({
      iceServers: normalizeIceServers(this.iceServers),
    });
    if (!pc || typeof pc.createOffer !== 'function'
        || typeof pc.close !== 'function') {
      throw new WebRtcError(
        'WebRTC: backend nie zwrócił połączenia o kształcie '
        + 'RTCPeerConnection. Nic nie zostało wysłane.',
      );
    }
    pc.onicecandidate = (event) => {
      // Kandydat po wyłączeniu/zamknięciu/rozłączeniu nie wychodzi.
      if (!this.enabled || this.peerConnection !== pc
          || !this.session.audioAllowed
          || !this.session.book.canConnect(this.peerId)) {
        return;
      }
      let candidate;
      try {
        candidate = normalizeCandidate(event?.candidate ?? null);
      } catch {
        return; // nieprawidłowy kandydat backendu: pomiń, nie wysyłaj
      }
      const message = {
        type: 'webrtc_ice',
        callId: this.session.call?.callId ?? null,
        candidate,
      };
      if (!this.signalingSent) {
        this.pendingIce.push(message);
        return;
      }
      this.#sendSignal(message);
    };
    this.peerConnection = pc;
    return pc;
  }

  #flushPendingIce() {
    this.signalingSent = true;
    const pending = this.pendingIce;
    this.pendingIce = [];
    for (const message of pending) this.#sendSignal(message);
  }

  #sendSignal(message) {
    if (typeof this.signaling === 'function') {
      this.signaling(message);
    } else if (this.signaling
        && typeof this.signaling.send === 'function') {
      this.signaling.send(message);
    } else if (this.session.transport
        && typeof this.session.transport.sendControl === 'function') {
      this.session.transport.sendControl(message);
    } else {
      throw new WebRtcError(
        'WebRTC: brak kanału sygnalizacji sesji (signaling albo '
        + 'session.transport.sendControl). Nic nie zostało wysłane.',
      );
    }
  }
}
