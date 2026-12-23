// Przepływ „myśl -> tekst -> głos nadawcy -> połączenie”.
// Odpowiednik thought_voice.py i rust/src/thought.rs.
//
// Uczciwie: prototyp nie czyta myśli. Źródło myśli oddaje gotowy
// tekst (wpisany, z pliku albo w przyszłości z zewnętrznego
// urządzenia, np. BCI); prawdziwe źródło myśli nie istnieje
// w tym kodzie. Po akceptacji tekst wypowiada syntezator głosem
// nadawcy (interfejs z voice.js; prawdziwe Fish/Piper nie są
// przeportowane), a dostarczenie idzie kanałem odbiorcy
// (voice-delivery.js) po jego stronie połączenia. Wysyłka
// z kolejki przechodzi bramkę zgody nadawcy (sender-consent.js):
// jawna komenda mysl niesie jednorazowy token, źródło w tle
// wymaga osobnego włączenia zgody na kolejkę.

import { closeSync, openSync, readSync, statSync } from 'node:fs';

export const MAX_THOUGHT_CHARS = 1000;
export const THOUGHT_QUEUE_LIMIT = 20;
export const THOUGHT_QUEUE_TIMEOUT_SECONDS = 120;

export function validateThoughtText(text) {
  const cleaned = String(text ?? '').trim();
  if (!cleaned) {
    throw new Error('Pusta myśl: brak tekstu do wypowiedzenia.');
  }
  if ([...cleaned].length > MAX_THOUGHT_CHARS) {
    throw new Error(`Myśl za długa (maks. ${MAX_THOUGHT_CHARS} znaków).`);
  }
  return cleaned;
}

/**
 * Interfejs źródła myśli: name + poll() zwracające tekst jednej
 * myśli albo null, gdy nic nie czeka.
 */

/** Myśli wpisywane ręcznie (komenda mysl <tekst>). */
export class TypedThoughtSource {
  constructor() {
    this.name = 'typed';
    this.queue = [];
  }

  submit(text) {
    const cleaned = validateThoughtText(text);
    this.queue.push(cleaned);
    return cleaned;
  }

  poll() {
    return this.queue.shift() ?? null;
  }

  get pending() {
    return this.queue.length;
  }
}

/** Myśli z pliku tekstowego: jedna myśl na linię, tylko dopisane. */
export class FileThoughtSource {
  constructor(path) {
    this.name = 'file';
    this.path = path;
    this.offset = 0;
    this.pendingLines = [];
  }

  poll() {
    if (this.pendingLines.length === 0) this.#readNewLines();
    return this.pendingLines.shift() ?? null;
  }

  #readNewLines() {
    let size;
    try {
      size = statSync(this.path).size;
    } catch {
      return; // brak pliku = brak myśli, bez wyjątku
    }
    if (size < this.offset) this.offset = 0; // plik przycięty/nowy
    if (size === this.offset) return;
    const fd = openSync(this.path, 'r');
    try {
      const buffer = Buffer.alloc(size - this.offset);
      readSync(fd, buffer, 0, buffer.length, this.offset);
      this.offset = size;
      for (const line of buffer.toString('utf8').split(/\r?\n/)) {
        const cleaned = line.trim();
        if (cleaned) this.pendingLines.push(cleaned);
      }
    } finally {
      closeSync(fd);
    }
  }
}

/**
 * Miejsce na przyszłe zewnętrzne źródło myśli (np. BCI).
 * Bez callbacka źródło jest niedostępne i mówi o tym wprost.
 */
export class ExternalThoughtSource {
  constructor(callback = null) {
    this.name = 'external';
    this.callback = callback;
  }

  get available() {
    return this.callback !== null;
  }

  poll() {
    if (!this.callback) {
      throw new Error(
        'Brak podłączonego zewnętrznego źródła myśli: prototyp nie czyta '
        + 'myśli, odbiera tylko tekst z wpisanego, plikowego albo '
        + 'podłączonego źródła.',
      );
    }
    const text = this.callback();
    return text === null || text === undefined
      ? null
      : validateThoughtText(text);
  }
}

/**
 * Kolejka myśli przed akceptacją: limit 20, timeout 120 s,
 * brak dostarczenia przed akceptacją, odmowa dla nie-znajomego.
 * Dostarczenie wykonuje callback deliver(text) -> mode (string),
 * wołany wyłącznie, gdy audioAllowed; w sesji callback syntezuje
 * głos nadawcy i wysyła ramki transportem do kanału odbiorcy.
 */
export class ThoughtQueue {
  constructor({
    maxQueue = THOUGHT_QUEUE_LIMIT,
    timeoutSeconds = THOUGHT_QUEUE_TIMEOUT_SECONDS,
  } = {}) {
    this.queue = [];
    this.maxQueue = maxQueue;
    this.timeoutSeconds = timeoutSeconds;
  }

  get pending() {
    return this.queue.length;
  }

  submit({
    text, peerId, canConnect, audioAllowed, now = 0, deliver,
    consentToken = null,
  }) {
    const cleaned = validateThoughtText(text);
    if (!canConnect) {
      throw new Error(
        `Brak połączenia z ${peerId}: myśl może pójść tylko do aktywnego `
        + 'znajomego (friend+enabled) z książki.',
      );
    }
    this.#expire(now);
    if (audioAllowed) {
      const mode = deliver(cleaned);
      return {
        status: 'sent', text: cleaned, peerId, mode, reason: null,
      };
    }
    if (this.queue.length >= this.maxQueue) {
      throw new Error(
        `Kolejka myśli pełna (limit ${this.maxQueue}); poczekaj na `
        + 'akceptację połączenia albo rozłącz.',
      );
    }
    this.queue.push({
      text: cleaned,
      peerId,
      deadline: now + this.timeoutSeconds,
      // Token zgody jawnej komendy mysl (sender-consent.js),
      // zużywany przy dostarczeniu; null = źródło w tle, wtedy
      // flush wymaga włączonej zgody na kolejkę (canDeliver).
      consentToken,
    });
    return {
      status: 'queued',
      text: cleaned,
      peerId,
      mode: null,
      reason: 'czeka na akceptację połączenia',
    };
  }

  /**
   * Po akceptacji wypowiada kolejkę po kolei; przed nią nic.
   * canDeliver(thought) to bramka zgody nadawcy przed wysyłką:
   * myśl bez zgody jest odrzucana (status blocked) i usuwana
   * z kolejki, bez cichego wznowienia po późniejszym włączeniu.
   */
  flush({ audioAllowed, now = 0, deliver, canDeliver = null }) {
    const deliveries = this.#expire(now);
    if (!audioAllowed) return deliveries;
    while (this.queue.length > 0) {
      const thought = this.queue.shift();
      if (canDeliver && !canDeliver(thought)) {
        deliveries.push({
          status: 'blocked',
          text: thought.text,
          peerId: thought.peerId,
          mode: null,
          reason: 'brak zgody nadawcy na wysyłkę z kolejki',
        });
        continue;
      }
      const mode = deliver(thought.text);
      deliveries.push({
        status: 'sent',
        text: thought.text,
        peerId: thought.peerId,
        mode,
        reason: null,
      });
    }
    return deliveries;
  }

  clear(reason) {
    const cleared = this.queue.map((thought) => ({
      status: 'cleared',
      text: thought.text,
      peerId: thought.peerId,
      mode: null,
      reason,
    }));
    this.queue = [];
    return cleared;
  }

  #expire(now) {
    const expired = [];
    this.queue = this.queue.filter((thought) => {
      if (thought.deadline > now) return true;
      expired.push({
        status: 'expired',
        text: thought.text,
        peerId: thought.peerId,
        mode: null,
        reason: 'timeout oczekiwania na akceptację',
      });
      return false;
    });
    return expired;
  }
}
