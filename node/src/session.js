// Sesja 1:1 ze znajomym: połączenie, wiadomości tekstowe, przepływ
// myśli i kanał głosu odbiorcy. Odpowiednik rdzenia klasy
// Communicator z communicator.py i rust/src/session.rs (bez sieci
// i audio sprzętowego — transport i syntezator są interfejsami).
//
// Reguły bez zmian: sesja tylko dla friend+enabled z książki
// (rozpoznanie po id, adresie sieciowym albo numerze telefonu —
// sam numer nie daje prawa połączenia obcemu), audio dopiero
// po akceptacji odbiorcy, rozłączenie w każdej chwili.

import { CallManager, CallState } from './call.js';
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
   * @param {AddressBook} options.book książka adresowa właściciela
   * @param {string} options.peerSelector id / adres sieciowy / numer
   *   telefonu znajomego; obcy jest odrzucany od razu (requireFriend)
   * @param {object} [options.transport] sendControl/sendAudioFrame
   * @param {object} [options.synthesizer] interfejs z voice.js
   * @param {object} [options.voiceProfile] SenderVoiceProfile nadawcy
   * @param {VoiceDeliveryRouter} [options.voiceRouter] kanał odbiorcy
   * @param {Telemetry} [options.telemetry] opcjonalna telemetria
   *   (domyślnie wyłączona; biała lista atrybutów, bez treści,
   *   nazw, IP i ID — patrz telemetry.js)
   */
  constructor({
    book,
    peerSelector,
    transport = new InMemoryTransport(),
    synthesizer = new NoSynthesizer(),
    voiceProfile = null,
    voiceRouter = new VoiceDeliveryRouter(),
    telemetry = new Telemetry({ enabled: false }),
  } = {}) {
    this.book = book;
    this.peerId = book.requireFriend(peerSelector).id;
    this.call = new CallManager(this.peerId);
    this.transport = transport;
    this.synthesizer = synthesizer;
    this.voiceProfile = voiceProfile;
    this.voiceRouter = voiceRouter;
    this.telemetry = telemetry;
    this.thoughts = new ThoughtQueue();
    this.messages = [];
    this.now = 0;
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

  initiateCall() {
    // Książka mogła się zmienić od utworzenia sesji: reguła
    // friend+enabled obowiązuje przy każdym dzwonieniu.
    this.book.requireFriend(this.peerId);
    const callId = this.call.initiate(this.now);
    this.telemetry.record('call.initiate', 'ringing');
    this.transport.sendControl({ type: 'invite', callId });
    return callId;
  }

  onInvite(callId) {
    const action = this.call.onInvite(callId, this.now);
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
    this.telemetry.record('call.accept', 'accepted');
    this.transport.sendControl({ type: 'accept', callId });
    this.#flushThoughts();
    return callId;
  }

  onAccept(callId) {
    if (!this.call.onAccept(callId)) return false;
    this.telemetry.record('call.remote_accept', 'accepted');
    this.#flushThoughts();
    return true;
  }

  rejectCall() {
    const callId = this.call.reject();
    this.telemetry.record('call.reject', 'ok');
    this.transport.sendControl({ type: 'reject', callId });
    this.thoughts.clear('połączenie odrzucone');
    return callId;
  }

  onReject(callId) {
    if (!this.call.onReject(callId)) return false;
    this.thoughts.clear('połączenie odrzucone przez rozmówcę');
    return true;
  }

  /** Rozłączenie w każdej chwili; czyści kolejkę myśli. */
  endCall() {
    const callId = this.call.end();
    if (callId === null) return null;
    this.telemetry.record('call.end', 'ended');
    this.transport.sendControl({ type: 'end', callId });
    this.thoughts.clear('połączenie zakończone');
    return callId;
  }

  onRemoteEnd(callId) {
    if (!this.call.onRemoteEnd(callId)) return false;
    this.telemetry.record('call.remote_end', 'ended');
    this.thoughts.clear('połączenie zakończone przez rozmówcę');
    return true;
  }

  /** Timeout dzwonienia i kolejki myśli względem zegara sesji. */
  tick() {
    const expiredCall = this.call.tick(this.now);
    if (expiredCall) this.thoughts.clear('timeout dzwonienia');
    return expiredCall;
  }

  /** Wiadomość tekstowa tylko do znajomego; nie otwiera audio. */
  sendTextMessage(text) {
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
    const message = {
      from: this.book.selfUser.id,
      to: this.peerId,
      text: cleaned,
      direction: 'out',
    };
    this.messages.push(message);
    this.telemetry.record('message.text', 'sent', {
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
   */
  sendThought(text) {
    const cleaned = validateThoughtText(text);
    if (!this.book.canConnect(this.peerId)) {
      throw new Error(
        `Brak połączenia z ${this.peerId}: myśl może pójść tylko do `
        + 'aktywnego znajomego (friend+enabled) z książki.',
      );
    }
    if (this.call.state === CallState.IDLE
        || this.call.state === CallState.ENDED) {
      this.initiateCall();
    }
    const delivery = this.thoughts.submit({
      text: cleaned,
      peerId: this.peerId,
      canConnect: true,
      audioAllowed: this.call.audioAllowed,
      now: this.now,
      deliver: (thought) => this.#deliverSpokenText(thought),
    });
    this.telemetry.record('thought.submit', delivery.status, {
      source: 'typed',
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

  #flushThoughts() {
    return this.thoughts.flush({
      audioAllowed: this.call.audioAllowed,
      now: this.now,
      deliver: (thought) => this.#deliverSpokenText(thought),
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
