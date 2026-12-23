// Sesja 1:1 ze znajomym: połączenie, wiadomości tekstowe, przepływ
// myśli i kanał głosu odbiorcy. Odpowiednik rdzenia klasy
// Communicator z communicator.py i rust/src/session.rs (bez sieci
// i audio sprzętowego — transport i syntezator są interfejsami).
//
// Reguły bez zmian: sesja tylko dla friend+enabled z książki
// (rozpoznanie po id, adresie sieciowym albo numerze telefonu —
// sam numer nie daje prawa połączenia obcemu), audio dopiero
// po akceptacji odbiorcy, rozłączenie w każdej chwili.
//
// Bramka zgody nadawcy (sender-consent.js): żadna transmisja
// wychodząca bez zgody użytkownika. Jawne wywołanie
// initiateCall/sendThought/sendTextMessage to komenda
// użytkownika (zadzwon/mysl/wiadomosc) i niesie jednorazowy
// token na tę jedną transmisję. Wariant automatic: true
// (kolejka myśli ze źródła w tle, ponowna wysyłka, automatyczne
// oddzwonienie) oraz telemetria sesji wymagają osobnego
// świadomego włączenia zgody, domyślnie wyłączone; wyłączenie
// zgody czyści kolejkę myśli i niczego nie wznawia po cichu.
//
// RTT (rtt.js, tekst na żywo znak po znaku): tylko w aktywnej
// sesji ze znajomym po akceptacji, domyślnie wyłączony u obu
// stron. Jawne włączenie (rtt wlacz / setRttEnabled(true)) jest
// zgodą nadawcy na ten strumień; automatyczny RTT w tle nie
// istnieje. Wysyłka tylko gdy localEnabled i peerEnabled,
// połączenie zaakceptowane i peer friend+enabled; odbiorca
// i nadawca wyłączają w każdej chwili, wyłączenie czyści
// bieżący tekst/historię/bufory lokalnie, a rozłączenie,
// odrzucenie, timeout i zgoda wylacz resetują RTT bez cichego
// wznowienia. Chatbot RTT nie dotyczy.

import { CallManager, CallState } from './call.js';
import { RttChannel } from './rtt.js';
import { SenderConsent } from './sender-consent.js';
import { Telemetry, lengthBucket } from './telemetry.js';
import { ThoughtQueue, validateThoughtText } from './thought.js';
import { InMemoryTransport } from './transport.js';
import { NoSynthesizer } from './voice.js';
import { VoiceDeliveryRouter } from './voice-delivery.js';

export const MAX_TEXT_MESSAGE_CHARS = 1000;
const PCM_FRAME_BYTES = 640; // 20 ms PCM16 mono 16 kHz, jak w Pythonie

export class Session {
  /**
   * @param {object} options
   * @param {AddressBook} options.book książka adresowa lokalnego właściciela (owner/root u siebie)
   * @param {string} options.peerSelector id / adres sieciowy / numer
   *   telefonu znajomego; obcy jest odrzucany od razu (requireFriend)
   * @param {object} [options.transport] sendControl/sendAudioFrame
   * @param {object} [options.synthesizer] interfejs z voice.js
   * @param {object} [options.voiceProfile] SenderVoiceProfile nadawcy
   * @param {VoiceDeliveryRouter} [options.voiceRouter] kanał odbiorcy
   * @param {Telemetry} [options.telemetry] opcjonalna telemetria
   *   (domyślnie wyłączona; biała lista atrybutów, bez treści,
   *   nazw, IP i ID — patrz telemetry.js). Rekordy sesji idą
   *   tylko po włączeniu zgody na telemetrię (zgoda wlacz
   *   telemetria), nawet gdy sama telemetria jest włączona.
   * @param {SenderConsent} [options.consent] bramka zgody
   *   nadawcy; domyślnie nowa, z transmisjami automatycznymi
   *   wyłączonymi. Współdzielona bramka przeżywa przełączenie
   *   rozmówcy w CLI i jest nadrzędna: nic nie włącza się samo.
   *   Bez podanej bramki jawnie włączona telemetria
   *   (new Telemetry({enabled: true}) w kodzie lokalnego
   *   właściciela) liczy się jako świadome włączenie zgody
   *   na telemetrię; wyłączalna disableAutomatic('telemetria').
   */
  constructor({
    book,
    peerSelector,
    transport = new InMemoryTransport(),
    synthesizer = new NoSynthesizer(),
    voiceProfile = null,
    voiceRouter = new VoiceDeliveryRouter(),
    telemetry = new Telemetry({ enabled: false }),
    consent = null,
  } = {}) {
    this.book = book;
    this.peerId = book.requireFriend(peerSelector).id;
    this.call = new CallManager(this.peerId);
    this.transport = transport;
    this.synthesizer = synthesizer;
    this.voiceProfile = voiceProfile;
    this.voiceRouter = voiceRouter;
    this.telemetry = telemetry;
    this.consent = consent ?? new SenderConsent();
    if (!consent && telemetry.enabled) {
      // Lokalny właściciel świadomie włączył telemetrię w kodzie:
      // to jest osobne włączenie zgody na telemetrię. Podana
      // bramka zgody (np. CLI) jest nadrzędna i nic tu nie włącza.
      this.consent.enable('telemetry');
    }
    this.thoughts = new ThoughtQueue();
    this.messages = [];
    // RTT domyślnie wyłączony u obu stron (rtt.js); włącza go
    // tylko jawna komenda użytkownika w zaakceptowanym połączeniu.
    this.rtt = new RttChannel();
    this.now = 0;
    // Wyłączenie zgody (pełne albo kolejki) czyści kolejkę myśli:
    // nic zakolejkowanego nie wyjdzie później po cichu. Pełne
    // wyłączenie (zgoda wylacz) resetuje też RTT i jego historię.
    this.consent.onDisable((kind) => {
      const cleared = this.thoughts.clear('zgoda nadawcy wyłączona');
      if (kind === 'all') this.rtt.reset();
      return cleared;
    });
  }

  /** Świadome włączenie transmisji automatycznych (zgoda wlacz). */
  enableAutomatic(kind = 'all') {
    return this.consent.enable(kind);
  }

  /**
   * Wyłączenie transmisji automatycznych (zgoda wylacz): gasi
   * rodzaje, unieważnia tokeny i czyści kolejkę myśli; pełne
   * wyłączenie (bez rodzaju) resetuje też RTT i jego historię
   * sesji, bez cichego wznowienia. Zwraca {disabled, cleared}.
   */
  disableAutomatic(kind = 'all') {
    return this.consent.disable(kind);
  }

  /** Zegar monotoniczny sesji (sekundy); testy ustawiają ręcznie. */
  setNow(now) {
    this.now = now;
  }

  get state() {
    return this.call.state;
  }

  get audioAllowed() {
    return this.call.audioAllowed;
  }

  /**
   * Dzwonienie jawną komendą zadzwon (zgoda na tę jedną
   * transmisję). Wariant automatic: true to automatyczne
   * oddzwonienie/w tle: wymaga włączonej zgody na ponowną
   * wysyłkę (zgoda wlacz ponowna), bez niej nic nie wychodzi.
   */
  initiateCall({ automatic = false } = {}) {
    if (automatic) {
      this.consent.authorize('retry');
    } else {
      const token = this.consent.grantExplicit('call');
      this.consent.authorize('call', { token });
    }
    return this.#initiateCall();
  }

  // Samo zaproszenie; zgoda sprawdzona przez wywołującego
  // (jawna komenda zadzwon albo mysl, która dzwoni w ramach
  // swojej jednej transmisji).
  #initiateCall() {
    // Książka mogła się zmienić od utworzenia sesji: reguła
    // friend+enabled obowiązuje przy każdym dzwonieniu.
    this.book.requireFriend(this.peerId);
    // Nowe połączenie to czysty RTT: nic z poprzedniego nie wraca.
    this.rtt.reset();
    const callId = this.call.initiate(this.now);
    this.#recordTelemetry('call.initiate', 'ringing');
    this.transport.sendControl({ type: 'invite', callId });
    return callId;
  }

  onInvite(callId) {
    const action = this.call.onInvite(callId, this.now);
    // Nowe połączenie przychodzące to czysty RTT (duplikat
    // zaproszenia w trakcie połączenia niczego nie kasuje).
    if (action === 'ring') this.rtt.reset();
    const reply = {
      ring: 'ringing',
      duplicate: 'ringing',
      'accept-again': 'accept',
      busy: 'busy',
    }[action];
    this.transport.sendControl({ type: reply, callId });
    return action;
  }

  acceptCall() {
    const callId = this.call.accept();
    this.#recordTelemetry('call.accept', 'accepted');
    this.transport.sendControl({ type: 'accept', callId });
    this.#flushThoughts();
    return callId;
  }

  onAccept(callId) {
    if (!this.call.onAccept(callId)) return false;
    this.#recordTelemetry('call.remote_accept', 'accepted');
    this.#flushThoughts();
    return true;
  }

  rejectCall() {
    const callId = this.call.reject();
    this.#recordTelemetry('call.reject', 'ok');
    this.transport.sendControl({ type: 'reject', callId });
    this.thoughts.clear('połączenie odrzucone');
    this.rtt.reset();
    return callId;
  }

  onReject(callId) {
    if (!this.call.onReject(callId)) return false;
    this.thoughts.clear('połączenie odrzucone przez rozmówcę');
    this.rtt.reset();
    return true;
  }

  /**
   * Rozłączenie w każdej chwili; czyści kolejkę myśli oraz RTT
   * i jego historię sesji (bez cichego wznowienia).
   */
  endCall() {
    const callId = this.call.end();
    this.rtt.reset();
    if (callId === null) return null;
    this.#recordTelemetry('call.end', 'ended');
    this.transport.sendControl({ type: 'end', callId });
    this.thoughts.clear('połączenie zakończone');
    return callId;
  }

  onRemoteEnd(callId) {
    if (!this.call.onRemoteEnd(callId)) return false;
    this.#recordTelemetry('call.remote_end', 'ended');
    this.thoughts.clear('połączenie zakończone przez rozmówcę');
    this.rtt.reset();
    return true;
  }

  /** Timeout dzwonienia i kolejki myśli względem zegara sesji. */
  tick() {
    const expiredCall = this.call.tick(this.now);
    if (expiredCall) {
      this.thoughts.clear('timeout dzwonienia');
      this.rtt.reset();
    }
    return expiredCall;
  }

  /**
   * Wiadomość tekstowa tylko do znajomego; nie otwiera audio.
   * Jawna komenda wiadomosc = zgoda na tę jedną transmisję.
   * Wariant automatic: true (ponowna wysyłka w tle) wymaga
   * włączonej zgody na ponowną wysyłkę, bez niej nic nie wychodzi.
   */
  sendTextMessage(text, { automatic = false } = {}) {
    const cleaned = String(text ?? '').trim();
    if (!cleaned) throw new Error('Pusta wiadomość.');
    if ([...cleaned].length > MAX_TEXT_MESSAGE_CHARS) {
      throw new Error(
        `Wiadomość za długa (maks. ${MAX_TEXT_MESSAGE_CHARS} znaków).`,
      );
    }
    if (!this.book.canConnect(this.peerId)) {
      throw new Error(
        `Brak połączenia z ${this.peerId}: wiadomość tylko do aktywnego `
        + 'znajomego z książki.',
      );
    }
    // Bramka zgody przed wysyłką: jawna komenda albo włączona
    // zgoda na ponowną wysyłkę; brak zgody = Error, nic nie leci.
    if (automatic) {
      this.consent.authorize('retry');
    } else {
      const token = this.consent.grantExplicit('text');
      this.consent.authorize('text', { token });
    }
    const message = {
      from: this.book.selfUser.id,
      to: this.peerId,
      text: cleaned,
      direction: 'out',
    };
    this.messages.push(message);
    this.#recordTelemetry('message.text', 'sent', {
      direction: 'out',
      length_bucket: lengthBucket([...cleaned].length),
    });
    this.transport.sendControl({ type: 'text', text: cleaned });
    return message;
  }

  /**
   * Myśl jako tekst: dzwoni do znajomego, czeka w kolejce na
   * akceptację, po odebraniu rozmówca słyszy ją głosem nadawcy
   * (syntezator) albo jako tekst/TTS systemowy (fallback).
   * Przed akceptacją nic nie leci: ani audio, ani synteza.
   *
   * Zgoda nadawcy: jawna komenda mysl niesie jednorazowy token
   * na tę jedną transmisję (zaproszenie + dostarczenie po
   * akceptacji; token zużywany przy dostarczeniu). Wariant
   * automatic: true (źródło w tle: plik/BCI, wysyłka po czasie)
   * wymaga włączonej zgody na kolejkę myśli (zgoda wlacz
   * kolejka); bez niej nic nie wychodzi — ani zaproszenie,
   * ani wpis do kolejki.
   */
  sendThought(text, { automatic = false } = {}) {
    const cleaned = validateThoughtText(text);
    if (!this.book.canConnect(this.peerId)) {
      throw new Error(
        `Brak połączenia z ${this.peerId}: myśl może pójść tylko do `
        + 'aktywnego znajomego (friend+enabled) z książki.',
      );
    }
    let token = null;
    if (automatic) {
      this.consent.authorize('queued-thought');
    } else {
      token = this.consent.grantExplicit('thought');
    }
    try {
      if (this.call.state === CallState.IDLE
          || this.call.state === CallState.ENDED) {
        this.#initiateCall();
      }
      // Natychmiastowe dostarczenie zużywa token od razu;
      // zakolejkowana myśl trzyma go do akceptacji odbiorcy.
      if (token && this.call.audioAllowed) {
        this.consent.authorize('thought', { token });
        token = null;
      }
    } catch (error) {
      if (token) this.consent.revoke(token);
      throw error;
    }
    const delivery = this.thoughts.submit({
      text: cleaned,
      peerId: this.peerId,
      canConnect: true,
      audioAllowed: this.call.audioAllowed,
      now: this.now,
      deliver: (thought) => this.#deliverSpokenText(thought),
      consentToken: token,
    });
    this.#recordTelemetry('thought.submit', delivery.status, {
      source: automatic ? 'external' : 'typed',
      length_bucket: lengthBucket([...cleaned].length),
      queue_size: this.thoughts.pending,
    });
    return delivery;
  }

  /**
   * Ramka audio do rozmówcy: wysyłana dopiero po akceptacji.
   * Przed nią zgłasza Error i nic nie wysyła.
   */
  sendAudioFrame(pcm) {
    if (!this.call.audioAllowed) {
      throw new Error(
        'Brak akceptacji połączenia przez odbiorcę: audio nie płynie '
        + 'przed akceptacją.',
      );
    }
    this.transport.sendAudioFrame(Buffer.from(pcm));
    return true;
  }

  /**
   * Odebrana ramka głosu: dostarczenie kanałem odbiorcy
   * (słuchawki/V2K) z bramką znajomy + akceptacja + wyciszenie.
   * Nadawcę można wskazać id, adresem sieciowym albo numerem
   * telefonu — liczy się wpis friend+enabled w książce.
   */
  receiveAudioFrame(senderSelector, pcm) {
    let sender = null;
    try {
      sender = this.book.resolveUser(senderSelector);
    } catch {
      sender = null; // nieprawidłowy adres/numer = obcy
    }
    const canConnect = Boolean(
      sender && sender.id === this.peerId && sender.canConnect,
    );
    return this.voiceRouter.deliverPcm(pcm, {
      senderId: sender?.id ?? String(senderSelector),
      canConnect,
      audioAllowed: this.call.audioAllowed,
    });
  }

  // -- RTT: tekst na żywo znak po znaku (rtt.js) -------------------
  //
  // Tylko w aktywnej sesji ze znajomym po akceptacji, domyślnie
  // wyłączony u obu stron. Jawne włączenie przez użytkownika
  // (rtt wlacz) jest zgodą nadawcy na ten strumień: niesie
  // jednorazowy token bramki zgody (rodzaj text), a każda
  // wysyłka ramek też przechodzi przez token jawnej komendy.
  // Automatyczny RTT w tle nie istnieje.

  /**
   * Jawne włączenie/wyłączenie RTT u siebie (rtt wlacz/wylacz).
   * Włączenie przed akceptacją połączenia albo dla nie-znajomego
   * zgłasza Error i nic nie wychodzi. W połączeniu wysyła
   * {type: 'rtt_state', callId, enabled}. Wyłączenie działa
   * zawsze: zatrzymuje strumień natychmiast, czyści bieżący
   * tekst/historię/bufory lokalnie i — w połączeniu — wysyła
   * rtt_state enabled: false, żeby nadawca przestał. Zwraca
   * rttStatus().
   */
  setRttEnabled(enabled) {
    if (enabled) {
      if (!this.call.audioAllowed) {
        throw new Error(
          'RTT tylko w zaakceptowanym połączeniu ze znajomym: '
          + 'przed akceptacją nic nie wychodzi.',
        );
      }
      if (!this.book.canConnect(this.peerId)) {
        throw new Error(
          `Brak połączenia z ${this.peerId}: RTT tylko do aktywnego `
          + 'znajomego z książki.',
        );
      }
      // Jawna komenda rtt wlacz = zgoda na ten strumień.
      const token = this.consent.grantExplicit('text');
      this.consent.authorize('text', { token });
      this.rtt.setLocalEnabled(true);
      this.transport.sendControl({
        type: 'rtt_state', callId: this.call.callId, enabled: true,
      });
    } else {
      this.rtt.setLocalEnabled(false);
      if (this.call.audioAllowed) {
        // Sygnał stop do rozmówcy: jak rozłączenie/wyciszenie,
        // działa zawsze i bramka zgody go nie blokuje.
        this.transport.sendControl({
          type: 'rtt_state', callId: this.call.callId, enabled: false,
        });
      }
    }
    return this.rttStatus();
  }

  /**
   * Stan RTT zgłoszony przez rozmówcę (ramka rtt_state).
   * Włączenie przed akceptacją albo od nie-znajomego jest
   * ignorowane (nic nie uzbraja się po cichu); wyłączenie
   * zawsze działa i nadawca przestaje wysyłać. Zwraca rttStatus().
   */
  onRttState(enabled) {
    if (enabled
        && (!this.call.audioAllowed
          || !this.book.canConnect(this.peerId))) {
      return this.rttStatus();
    }
    this.rtt.setPeerEnabled(Boolean(enabled));
    return this.rttStatus();
  }

  /** Stan RTT: obie strony, bieżące linie i historia sesji. */
  rttStatus() {
    const status = this.rtt.status();
    return {
      ...status,
      canSend: status.active && this.call.audioAllowed
        && this.book.canConnect(this.peerId),
    };
  }

  /**
   * Tekst RTT na żywo: ramki insert maks. 32 znaki
   * {type: 'rtt', callId, seq, op: 'insert', text}, seq od 0.
   * Tylko gdy obie strony włączyły RTT w zaakceptowanym
   * połączeniu ze znajomym; limit linii/tempa (100 znaków/s wg
   * zegara sesji) zgłasza Error i nic nie wychodzi dla tego
   * wywołania. Zwraca wysłane ramki.
   */
  sendRttText(text) {
    this.#requireRttSend();
    const frames = this.rtt.makeInsertFrames(text, this.now);
    if (frames.length === 0) return [];
    return this.#sendRttFrames(frames);
  }

  /** Backspace RTT: usuwa count znaków bieżącej linii u odbiorcy. */
  sendRttBackspace(count = 1) {
    this.#requireRttSend();
    return this.#sendRttFrames([this.rtt.makeBackspaceFrame(count)])[0];
  }

  /** Nowa linia RTT: bieżąca linia trafia do historii sesji. */
  sendRttNewline() {
    this.#requireRttSend();
    return this.#sendRttFrames([this.rtt.makeNewlineFrame()])[0];
  }

  /** Wyczyszczenie bieżącej linii RTT u odbiorcy. */
  sendRttClear() {
    this.#requireRttSend();
    return this.#sendRttFrames([this.rtt.makeClearFrame()])[0];
  }

  /**
   * Ramka RTT od rozmówcy: zwraca snapshot {current, history}
   * po zastosowaniu w kolejności albo null (duplikat, ramka
   * czekająca na brakującą, obcy/nie-znajomy, brak akceptacji,
   * RTT wyłączony u siebie, zły callId/ramka) — wtedy nic się
   * nie zmienia. Nadawcę można wskazać id, adresem sieciowym
   * albo numerem telefonu; liczy się wpis friend+enabled.
   */
  receiveRttFrame(senderSelector, frame) {
    let sender = null;
    try {
      sender = this.book.resolveUser(senderSelector);
    } catch {
      sender = null; // nieprawidłowy adres/numer = obcy
    }
    if (!sender || sender.id !== this.peerId || !sender.canConnect) {
      return null;
    }
    if (!this.call.audioAllowed || !this.rtt.localEnabled) return null;
    if (!frame || typeof frame !== 'object') return null;
    if (frame.type !== undefined && frame.type !== 'rtt') return null;
    if (frame.callId !== undefined
        && frame.callId !== this.call.callId) {
      return null;
    }
    const snapshot = this.rtt.applyFrame(frame);
    if (snapshot) {
      this.#recordTelemetry('rtt.frame', 'ok', {
        direction: 'in',
        length_bucket: lengthBucket(
          frame.op === 'insert'
            ? [...String(frame.text ?? '')].length
            : (frame.op === 'backspace' ? frame.count ?? 0 : 0),
        ),
      });
    }
    return snapshot;
  }

  // Bramka wysyłki RTT: akceptacja + znajomy + obie strony włączone.
  #requireRttSend() {
    if (!this.call.audioAllowed) {
      throw new Error(
        'RTT tylko w zaakceptowanym połączeniu ze znajomym: '
        + 'przed akceptacją nic nie wychodzi.',
      );
    }
    if (!this.book.canConnect(this.peerId)) {
      throw new Error(
        `Brak połączenia z ${this.peerId}: RTT tylko do aktywnego `
        + 'znajomego z książki.',
      );
    }
    if (!this.rtt.localEnabled) {
      throw new Error(
        'RTT wyłączony u Ciebie: włącz jawnie komendą rtt wlacz. '
        + 'Nic nie zostało wysłane.',
      );
    }
    if (!this.rtt.peerEnabled) {
      throw new Error(
        'RTT wyłączony u rozmówcy: wysyłka tylko gdy obie strony '
        + 'włączyły RTT. Nic nie zostało wysłane.',
      );
    }
  }

  // Ramki kanału -> transport, z tokenem jawnej komendy i
  // telemetrią rtt.frame (tylko direction i length_bucket).
  #sendRttFrames(frames) {
    const token = this.consent.grantExplicit('text');
    this.consent.authorize('text', { token });
    const wire = frames.map((frame) => {
      const message = {
        type: 'rtt', callId: this.call.callId,
        seq: frame.seq, op: frame.op,
      };
      if (frame.op === 'insert') message.text = frame.text;
      if (frame.op === 'backspace') message.count = frame.count;
      return message;
    });
    for (const message of wire) {
      this.transport.sendControl(message);
      this.#recordTelemetry('rtt.frame', 'ok', {
        direction: 'out',
        length_bucket: lengthBucket(
          message.op === 'insert'
            ? [...message.text].length
            : (message.op === 'backspace' ? message.count : 0),
        ),
      });
    }
    return wire;
  }

  // Telemetria to transmisja w tle: rekord idzie tylko po
  // świadomym włączeniu zgody na telemetrię (zgoda wlacz
  // telemetria), niezależnie od włączenia samej telemetrii.
  #recordTelemetry(name, outcome, attributes) {
    if (!this.consent.isEnabled('telemetry')) return;
    this.telemetry.record(name, outcome, attributes);
  }

  #flushThoughts() {
    return this.thoughts.flush({
      audioAllowed: this.call.audioAllowed,
      now: this.now,
      deliver: (thought) => this.#deliverSpokenText(thought),
      // Bramka zgody przed wysyłką z kolejki: jawna myśl zużywa
      // swój jednorazowy token, myśl ze źródła w tle wymaga
      // nadal włączonej zgody na kolejkę. Bez zgody myśl jest
      // odrzucana i znika z kolejki (bez cichego wznowienia).
      canDeliver: (thought) => {
        try {
          if (thought.consentToken) {
            this.consent.authorize('thought', {
              token: thought.consentToken,
            });
          } else {
            this.consent.authorize('queued-thought');
          }
          return true;
        } catch {
          return false;
        }
      },
    });
  }

  // Wypowiada tekst w zaakceptowanym połączeniu; zwraca tryb.
  // Sklonowany głos nadawcy -> tekst/TTS systemowy u odbiorcy.
  // Ramki audio idą transportem; kanał odbiorcy (V2K/słuchawki)
  // dostarcza je po jego stronie (receiveAudioFrame).
  #deliverSpokenText(text) {
    const callId = this.call.callId;
    const pcm = this.voiceProfile && this.synthesizer.available
      ? this.synthesizer.synthesizePcm16(text, this.voiceProfile)
      : null;
    if (pcm) {
      this.transport.sendControl({
        type: 'message', callId, text, voice: true,
      });
      for (let offset = 0; offset < pcm.length; offset += PCM_FRAME_BYTES) {
        this.transport.sendAudioFrame(
          pcm.subarray(offset, offset + PCM_FRAME_BYTES),
        );
      }
      return this.synthesizer.mode ?? 'cloned_voice';
    }
    this.transport.sendControl({
      type: 'message', callId, text, voice: false,
    });
    return 'system_tts';
  }
}
