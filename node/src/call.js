// Maszyna stanów połączenia 1:1. Domyślnie disabled (idle), audio
// dopiero po akceptacji odbiorcy, rozłączenie w każdej chwili.
// Odpowiednik CallManager z communicator.py i rust/src/call.rs
// (tam: Idle/Calling/Ringing/Connected; tu stany nazwane wprost:
// idle/ringing/incoming/active/ended).
//
// Czas (now) to sekundy monotoniczne podawane przez wywołującego —
// testy ustawiają go ręcznie, bez zegara ściennego.

export const CallState = Object.freeze({
  IDLE: 'idle', // disabled: brak połączenia
  RINGING: 'ringing', // dzwonię, czekam na decyzję odbiorcy
  INCOMING: 'incoming', // połączenie przychodzące, dzwoneczek
  ACTIVE: 'active', // zaakceptowane, audio dozwolone
  ENDED: 'ended', // zakończone/odrzucone/wygasłe; można dzwonić od nowa
});

export class CallManager {
  constructor(peerId, { ringTimeoutSeconds = 30 } = {}) {
    this.peerId = String(peerId).toLowerCase();
    this.state = CallState.IDLE;
    this.callId = null;
    this.dnd = false;
    this.ringTimeoutSeconds = ringTimeoutSeconds;
    this.deadline = null;
    this.counter = 0;
  }

  /** Audio płynie wyłącznie po akceptacji połączenia. */
  get audioAllowed() {
    return this.state === CallState.ACTIVE;
  }

  get shouldRing() {
    return this.state === CallState.INCOMING && !this.dnd;
  }

  toggleDnd() {
    this.dnd = !this.dnd;
    return this.dnd;
  }

  /** Inicjuje połączenie wychodzące; zwraca callId. */
  initiate(now = 0) {
    if (this.state !== CallState.IDLE && this.state !== CallState.ENDED) {
      throw new Error(
        `Nie można inicjować połączenia w stanie ${this.state}. `
        + 'Najpierw zakończ bieżące (rozlacz).',
      );
    }
    this.counter += 1;
    this.callId = `call-${this.peerId}-${this.counter}`;
    this.state = CallState.RINGING;
    this.deadline = now + this.ringTimeoutSeconds;
    return this.callId;
  }

  /**
   * Przychodzące zaproszenie. Zwraca 'ring' | 'duplicate' |
   * 'accept-again' | 'busy'.
   */
  onInvite(callId, now = 0) {
    if (this.state === CallState.IDLE || this.state === CallState.ENDED) {
      this.callId = callId;
      this.state = CallState.INCOMING;
      this.deadline = now + this.ringTimeoutSeconds;
      return 'ring';
    }
    if (this.callId === callId) {
      return this.state === CallState.INCOMING ? 'duplicate' : 'accept-again';
    }
    return 'busy';
  }

  /** Odbiorca akceptuje połączenie przychodzące. */
  accept() {
    if (this.state !== CallState.INCOMING) {
      throw new Error('Brak połączenia przychodzącego do zaakceptowania.');
    }
    this.state = CallState.ACTIVE;
    this.deadline = null;
    return this.callId;
  }

  /** Odbiorca odrzuca połączenie przychodzące. */
  reject() {
    if (this.state !== CallState.INCOMING) {
      throw new Error('Brak połączenia przychodzącego do odrzucenia.');
    }
    const { callId } = this;
    this.#end();
    return callId;
  }

  /** Druga strona zaakceptowała nasze dzwonienie. */
  onAccept(callId) {
    if (this.state === CallState.RINGING && this.callId === callId) {
      this.state = CallState.ACTIVE;
      this.deadline = null;
      return true;
    }
    return false;
  }

  /** Druga strona odrzuciła nasze dzwonienie. */
  onReject(callId) {
    if (this.state === CallState.RINGING && this.callId === callId) {
      this.#end();
      return true;
    }
    return false;
  }

  /**
   * Rozłączenie w każdej chwili (także przed akceptacją).
   * Zwraca callId zakończonego połączenia albo null, gdy nie było
   * żadnego (idle/ended) — wielokrotne rozłączenie jest bezpieczne.
   */
  end() {
    if (this.state === CallState.IDLE || this.state === CallState.ENDED) {
      return null;
    }
    const { callId } = this;
    this.#end();
    return callId;
  }

  onRemoteEnd(callId) {
    if (this.state !== CallState.IDLE && this.state !== CallState.ENDED
        && this.callId === callId) {
      this.#end();
      return true;
    }
    return false;
  }

  /** Timeout dzwonienia; zwraca true, gdy połączenie wygasło. */
  tick(now = 0) {
    if ((this.state === CallState.RINGING || this.state === CallState.INCOMING)
        && this.deadline !== null && now >= this.deadline) {
      this.#end();
      return true;
    }
    return false;
  }

  #end() {
    this.state = CallState.ENDED;
    this.callId = null;
    this.deadline = null;
  }
}
