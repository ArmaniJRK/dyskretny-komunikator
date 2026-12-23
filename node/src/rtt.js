// RTT — Real-Time Text, tekst na żywo znak po znaku.
// Odpowiednik rtt.py (te same stałe, operacje i semantyka kanału).
//
// Jak opcja połączeń RTT w telefonie: podczas zaakceptowanego
// połączenia ze znajomym znaki pojawiają się u odbiorcy w trakcie
// pisania, nie dopiero po wysłaniu całej wiadomości. Wzorcem jest
// RFC 4103 (RTP payload for text conversation), ale to własna
// implementacja w protokole komunikatora (ramki kontrolne sesji),
// NIE zgodność z operatorem komórkowym ani z systemowym RTT
// telefonu.
//
// Reguły komunikatora obowiązują RTT tak samo jak głos i myśli:
// tylko znajomy z książki (friend+enabled), nic przed akceptacją
// połączenia, domyślnie wyłączony u obu stron, jawne włączenie
// (rtt wlacz) jest zgodą nadawcy na ten strumień, automatyczny
// RTT w tle nie istnieje, odbiorca i nadawca mogą wyłączyć
// w każdej chwili, historia żyje tylko w sesji i znika przy
// rozłączeniu albo zgoda wylacz, telemetria nie widzi treści,
// chatbot RTT nie dotyczy (bot odpowiada całościowo i zawsze
// jest oznaczony jako bot, nie człowiek). Bramki sesji są
// w session.js; ten moduł to sam kanał: stan, ramki z numerem
// sekwencji, bufor kolejności, duplikaty, limity i tempo.
//
// Operacje: insert (tekst), backspace (liczba znaków), newline
// (zamknięcie linii do historii sesji), clear (wyczyszczenie
// bieżącej linii). Limity: chunk maks. 32 znaki, bieżąca linia
// maks. 1000 znaków, historia maks. 100 linii, tempo wysyłki
// maks. 100 znaków na sekundę (zegar sesji, setNow).

export const RTT_OP_INSERT = 'insert';
export const RTT_OP_BACKSPACE = 'backspace';
export const RTT_OP_NEWLINE = 'newline';
export const RTT_OP_CLEAR = 'clear';
export const RTT_OPS = Object.freeze([
  RTT_OP_INSERT, RTT_OP_BACKSPACE, RTT_OP_NEWLINE, RTT_OP_CLEAR,
]);

export const RTT_MAX_CHUNK_CHARS = 32; // maks. znaków w jednej ramce
export const RTT_MAX_LINE_CHARS = 1000; // maks. długość bieżącej linii
export const RTT_MAX_HISTORY_LINES = 100; // historia tylko w sesji
export const RTT_MAX_CHARS_PER_SECOND = 100; // limit tempa wysyłki
export const RTT_REORDER_WINDOW = 32; // bufor kolejności / próg przeskoku

/** RTT zablokowane albo ramka nieprawidłowa (rtt.py: RttError). */
export class RttError extends Error {}

// Znaki liczymy w punktach kodowych, jak len() w Pythonie.
function chars(text) {
  return [...String(text ?? '')];
}

function charLength(text) {
  return chars(text).length;
}

function dropLastChars(text, count) {
  if (count <= 0) return text;
  const list = chars(text);
  return list.slice(0, Math.max(0, list.length - count)).join('');
}

/**
 * Kanał RTT jednej sesji 1:1, strona lokalnego użytkownika.
 *
 * localEnabled ustawia tylko właściciel lokalny komendą
 * rtt wlacz/wylacz; peerEnabled to stan zgłoszony przez
 * rozmówcę ramką rtt_state. Wysyłka wymaga obu oraz
 * zaakceptowanego połączenia (sprawdza sesja). Wyłączenie
 * lokalne czyści bieżący tekst, historię i bufory; reset()
 * (rozłączenie / zgoda wylacz) gasi obie strony i numerację.
 */
export class RttChannel {
  constructor() {
    this.localEnabled = false;
    this.peerEnabled = false;
    this.nextSeq = 0;
    this.expectedSeq = 0;
    this.buffer = new Map(); // seq -> ramka czekająca na kolejność
    this.ownCurrent = '';
    this.peerCurrent = '';
    this.history = []; // linie rozmówcy (tylko sesja)
    this.ownHistory = [];
    this.rateWindowStart = 0;
    this.rateChars = 0;
  }

  setLocalEnabled(enabled) {
    this.localEnabled = Boolean(enabled);
    if (!this.localEnabled) this.#clear();
  }

  setPeerEnabled(enabled) {
    this.peerEnabled = Boolean(enabled);
    if (!this.peerEnabled) {
      // Rozmówca wyłączył RTT: jego bieżąca linia znika,
      // historia sesji zostaje do rozłączenia. Numeracja
      // ramek rozmówcy biegnie dalej po ponownym włączeniu,
      // więc expectedSeq zostaje.
      this.peerCurrent = '';
      this.buffer.clear();
    }
  }

  /** Rozłączenie / zgoda wylacz: RTT gaśnie, historia znika. */
  reset() {
    this.localEnabled = false;
    this.peerEnabled = false;
    this.#clear();
    this.nextSeq = 0;
    this.expectedSeq = 0;
  }

  #clear() {
    this.ownCurrent = '';
    this.peerCurrent = '';
    this.history = [];
    this.ownHistory = [];
    this.buffer.clear();
    this.rateChars = 0;
  }

  get canSend() {
    return this.localEnabled && this.peerEnabled;
  }

  status() {
    return {
      localEnabled: this.localEnabled,
      peerEnabled: this.peerEnabled,
      active: this.localEnabled && this.peerEnabled,
      current: this.peerCurrent,
      ownCurrent: this.ownCurrent,
      history: [...this.history],
      ownHistory: [...this.ownHistory],
    };
  }

  // -- wysyłka: ramki z numerem sekwencji -------------------------

  #checkRate(count, now) {
    if (now - this.rateWindowStart >= 1.0) {
      this.rateWindowStart = now;
      this.rateChars = 0;
    }
    if (this.rateChars + count > RTT_MAX_CHARS_PER_SECOND) {
      throw new RttError(
        `RTT: przekroczony limit tempa (${RTT_MAX_CHARS_PER_SECOND} `
        + 'znaków/s), nic nie wysłano.',
      );
    }
    this.rateChars += count;
  }

  /**
   * Ramki insert dla tekstu pisanego na żywo (chunki maks. 32
   * znaki). Limit linii albo tempa zgłasza RttError i żadna
   * ramka z tego wywołania nie powstaje (nic nie wychodzi).
   * now to zegar sesji w sekundach (Session.setNow).
   */
  makeInsertFrames(text, now = 0) {
    const value = String(text ?? '');
    if (!value) return [];
    const list = chars(value);
    if (charLength(this.ownCurrent) + list.length > RTT_MAX_LINE_CHARS) {
      throw new RttError(
        `RTT: bieżąca linia maks. ${RTT_MAX_LINE_CHARS} znaków, `
        + 'nic nie wysłano.',
      );
    }
    this.#checkRate(list.length, now);
    const frames = [];
    for (let start = 0; start < list.length; start += RTT_MAX_CHUNK_CHARS) {
      const chunk = list.slice(start, start + RTT_MAX_CHUNK_CHARS).join('');
      frames.push({
        seq: this.nextSeq, op: RTT_OP_INSERT, text: chunk, count: 0,
      });
      this.nextSeq += 1;
      this.ownCurrent += chunk;
    }
    return frames;
  }

  makeBackspaceFrame(count = 1) {
    const wanted = Number(count);
    if (!Number.isInteger(wanted) || wanted < 0) {
      throw new RttError('RTT: backspace wymaga liczby znaków >= 0.');
    }
    const applied = Math.min(wanted, charLength(this.ownCurrent));
    const frame = {
      seq: this.nextSeq, op: RTT_OP_BACKSPACE, text: '', count: applied,
    };
    this.nextSeq += 1;
    this.ownCurrent = dropLastChars(this.ownCurrent, applied);
    return frame;
  }

  makeNewlineFrame() {
    const frame = {
      seq: this.nextSeq, op: RTT_OP_NEWLINE, text: '', count: 0,
    };
    this.nextSeq += 1;
    if (this.ownCurrent) {
      this.ownHistory.push(this.ownCurrent);
      this.ownHistory = this.ownHistory.slice(-RTT_MAX_HISTORY_LINES);
      this.ownCurrent = '';
    }
    return frame;
  }

  makeClearFrame() {
    const frame = {
      seq: this.nextSeq, op: RTT_OP_CLEAR, text: '', count: 0,
    };
    this.nextSeq += 1;
    this.ownCurrent = '';
    return frame;
  }

  // -- odbiór: kolejność, duplikaty, snapshot na żywo --------------

  /**
   * Przyjmuje ramkę rozmówcy {seq, op, text?, count?}. Zwraca
   * snapshot {current, history} po zastosowaniu wszystkich
   * ramek, które dało się ułożyć w kolejności, albo null dla
   * duplikatu / ramki czekającej na brakującą / ramki
   * nieprawidłowej (nic się wtedy nie zmienia). Wywołujący
   * (sesja) sprawdza wcześniej: znajomy, akceptacja połączenia
   * i localEnabled.
   */
  applyFrame(frame) {
    const normalized = normalizeRttFrame(frame);
    if (!normalized) return null;
    if (normalized.seq < this.expectedSeq
        || this.buffer.has(normalized.seq)) {
      return null; // duplikat / już zastosowana
    }
    this.buffer.set(normalized.seq, normalized);
    let applied = this.#drainBuffer();
    if (!applied && this.buffer.size > RTT_REORDER_WINDOW) {
      // Duża luka: przeskok do najstarszej ramki, żeby tekst
      // nie stanął na zawsze na zgubionym pakiecie.
      this.expectedSeq = Math.min(...this.buffer.keys());
      applied = this.#drainBuffer();
    }
    if (!applied) return null;
    return { current: this.peerCurrent, history: [...this.history] };
  }

  #drainBuffer() {
    let applied = false;
    while (this.buffer.has(this.expectedSeq)) {
      const frame = this.buffer.get(this.expectedSeq);
      this.buffer.delete(this.expectedSeq);
      this.#apply(frame);
      this.expectedSeq += 1;
      applied = true;
    }
    return applied;
  }

  #apply(frame) {
    if (frame.op === RTT_OP_INSERT) {
      const room = RTT_MAX_LINE_CHARS - charLength(this.peerCurrent);
      if (room > 0) {
        this.peerCurrent += chars(frame.text).slice(0, room).join('');
      }
    } else if (frame.op === RTT_OP_BACKSPACE) {
      this.peerCurrent = dropLastChars(this.peerCurrent, frame.count);
    } else if (frame.op === RTT_OP_NEWLINE) {
      if (this.peerCurrent) {
        this.history.push(this.peerCurrent);
        this.history = this.history.slice(-RTT_MAX_HISTORY_LINES);
        this.peerCurrent = '';
      }
    } else if (frame.op === RTT_OP_CLEAR) {
      this.peerCurrent = '';
    }
  }
}

/**
 * Normalizuje ramkę z transportu do {seq, op, text, count}
 * albo zwraca null, gdy ramka jest nieprawidłowa. Tekst insert
 * jest przycinany do chunka 32 znaków, count do limitu linii
 * (jak RttFrame.from_dict w rtt.py).
 */
export function normalizeRttFrame(frame) {
  if (!frame || typeof frame !== 'object') return null;
  if (!RTT_OPS.includes(frame.op)) return null;
  if (!Number.isInteger(frame.seq) || frame.seq < 0) return null;
  const text = chars(frame.text ?? '')
    .slice(0, RTT_MAX_CHUNK_CHARS).join('');
  let count = Number.isInteger(frame.count) && frame.count > 0
    ? frame.count : 0;
  count = Math.min(count, RTT_MAX_LINE_CHARS);
  return { seq: frame.seq, op: frame.op, text, count };
}
