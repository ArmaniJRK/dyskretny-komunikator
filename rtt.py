#!/usr/bin/env python3
"""
RTT — Real-Time Text, tekst na żywo znak po znaku.

Jak opcja połączeń RTT w telefonie: podczas zaakceptowanego
połączenia ze znajomym znaki pojawiają się u odbiorcy w trakcie
pisania, nie dopiero po wysłaniu całej wiadomości. Wzorcem jest
RFC 4103 (RTP payload for text conversation), ale to własna
implementacja w protokole komunikatora (ramki kontrolne
szyfrowanego kanału sesji), NIE zgodność z operatorem
komórkowym ani z systemowym RTT telefonu.

Reguły komunikatora obowiązują RTT tak samo jak głos i myśli:
- tylko znajomy z książki adresowej (friend+enabled),
- nic przed akceptacją połączenia przez odbiorcę,
- domyślnie wyłączony u obu stron; jawne włączenie komendą
  `rtt wlacz` przez użytkownika jest zgodą nadawcy na ten
  strumień (bramka sender_consent.py), automatyczny RTT
  w tle nie istnieje,
- odbiorca i nadawca mogą wyłączyć RTT w każdej chwili
  (`rtt wylacz`); wyłączenie zatrzymuje strumień natychmiast,
- historia RTT żyje tylko w sesji i znika przy rozłączeniu
  albo `zgoda wylacz`; telemetria nie widzi treści,
- chatbot RTT nie dotyczy: bot odpowiada całościowo i zawsze
  jest oznaczony jako bot, nie człowiek.

Ramki RTT mają numer sekwencji; odbiorca odtwarza kolejność
buforem, odrzuca duplikaty, a przy dużej luce przeskakuje do
najstarszej ramki z bufora, żeby tekst nie stanął na zawsze.
Operacje: insert (tekst), backspace (liczba znaków), newline
(zamknięcie linii do historii sesji), clear (wyczyszczenie
bieżącej linii). Limity: chunk maks. 32 znaki, bieżąca linia
maks. 1000 znaków, historia maks. 100 linii, tempo wysyłki
maks. 100 znaków na sekundę.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

RTT_OP_INSERT = "insert"
RTT_OP_BACKSPACE = "backspace"
RTT_OP_NEWLINE = "newline"
RTT_OP_CLEAR = "clear"
RTT_OPS = frozenset({RTT_OP_INSERT, RTT_OP_BACKSPACE,
                     RTT_OP_NEWLINE, RTT_OP_CLEAR})

RTT_MAX_CHUNK_CHARS = 32        # maks. znaków w jednej ramce
RTT_MAX_LINE_CHARS = 1000       # maks. długość bieżącej linii
RTT_MAX_HISTORY_LINES = 100     # historia tylko w sesji
RTT_MAX_CHARS_PER_SECOND = 100  # limit tempa wysyłki
RTT_REORDER_WINDOW = 32         # bufor kolejności / próg przeskoku


class RttError(ValueError):
    """RTT zablokowane albo ramka nieprawidłowa."""


@dataclass(frozen=True)
class RttFrame:
    """Jedna ramka RTT w protokole sesji."""

    seq: int
    op: str
    text: str = ""
    count: int = 0

    def to_dict(self) -> dict:
        return {"rtt_seq": self.seq, "rtt_op": self.op,
                "text": self.text, "rtt_count": self.count}

    @classmethod
    def from_dict(cls, message: dict) -> "RttFrame":
        op = str(message.get("rtt_op", ""))
        if op not in RTT_OPS:
            raise RttError(f"Nieznana operacja RTT: {op!r}.")
        seq = message.get("rtt_seq")
        if not isinstance(seq, int) or seq < 0:
            raise RttError("Ramka RTT bez prawidłowego numeru.")
        text = str(message.get("text", ""))[:RTT_MAX_CHUNK_CHARS]
        count = message.get("rtt_count") or 0
        if not isinstance(count, int) or count < 0:
            count = 0
        return cls(seq=seq, op=op, text=text,
                   count=min(count, RTT_MAX_LINE_CHARS))


@dataclass
class RttSnapshot:
    """Stan RTT do wyświetlenia: bieżąca linia i historia sesji."""

    current: str
    history: list[str] = field(default_factory=list)


class RttChannel:
    """
    Kanał RTT jednej sesji 1:1, strona lokalnego użytkownika.

    local_enabled ustawia tylko właściciel lokalny komendą
    `rtt wlacz/wylacz`; peer_enabled to stan zgłoszony przez
    rozmówcę ramką rtt_state. Wysyłka wymaga obu oraz
    zaakceptowanego połączenia (sprawdza sesja). Wyłączenie
    lokalne czyści bieżący tekst, historię i bufory.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.local_enabled = False
        self.peer_enabled = False
        self._next_seq = 0
        self._expected_seq = 0
        self._buffer: dict[int, RttFrame] = {}
        self._own_current = ""
        self._peer_current = ""
        self._history: list[str] = []        # linie rozmówcy
        self._own_history: list[str] = []
        self._rate_window_start = 0.0
        self._rate_chars = 0

    # -- włączanie/wyłączanie ------------------------------------------

    def set_local_enabled(self, enabled: bool) -> None:
        with self._lock:
            self.local_enabled = bool(enabled)
            if not enabled:
                self._clear_locked()

    def set_peer_enabled(self, enabled: bool) -> None:
        with self._lock:
            self.peer_enabled = bool(enabled)
            if not enabled:
                # Rozmówca wyłączył RTT: jego bieżąca linia znika,
                # historia sesji zostaje do rozłączenia.
                self._peer_current = ""
                self._buffer.clear()
                # Numeracja ramek rozmówcy biegnie dalej po
                # ponownym włączeniu, więc _expected_seq zostaje.

    def reset(self) -> None:
        """Rozłączenie / zgoda wylacz: RTT gaśnie, historia znika."""
        with self._lock:
            self.local_enabled = False
            self.peer_enabled = False
            self._clear_locked()
            self._next_seq = 0
            self._expected_seq = 0

    def _clear_locked(self) -> None:
        self._own_current = ""
        self._peer_current = ""
        self._history = []
        self._own_history = []
        self._buffer.clear()
        self._rate_chars = 0

    @property
    def can_send(self) -> bool:
        with self._lock:
            return self.local_enabled and self.peer_enabled

    def status(self) -> dict:
        with self._lock:
            return {
                "local_enabled": self.local_enabled,
                "peer_enabled": self.peer_enabled,
                "active": self.local_enabled and self.peer_enabled,
                "current": self._peer_current,
                "own_current": self._own_current,
                "history": list(self._history),
                "own_history": list(self._own_history),
            }

    # -- wysyłka: ramki z numerem sekwencji -----------------------------

    def _check_rate(self, chars: int, now: float) -> None:
        if now - self._rate_window_start >= 1.0:
            self._rate_window_start = now
            self._rate_chars = 0
        if self._rate_chars + chars > RTT_MAX_CHARS_PER_SECOND:
            raise RttError(
                "RTT: przekroczony limit tempa "
                f"({RTT_MAX_CHARS_PER_SECOND} znaków/s), "
                "nic nie wysłano.")
        self._rate_chars += chars

    def make_insert_frames(self, text: str,
                           now: float | None = None) -> list[RttFrame]:
        """Ramki insert dla tekstu pisanego na żywo (chunki 32)."""
        text = str(text or "")
        if not text:
            return []
        if len(self._own_current) + len(text) > RTT_MAX_LINE_CHARS:
            raise RttError(
                f"RTT: bieżąca linia maks. {RTT_MAX_LINE_CHARS} "
                "znaków, nic nie wysłano.")
        with self._lock:
            self._check_rate(len(text),
                             time.monotonic() if now is None else now)
            frames = []
            for start in range(0, len(text), RTT_MAX_CHUNK_CHARS):
                chunk = text[start:start + RTT_MAX_CHUNK_CHARS]
                frames.append(RttFrame(seq=self._next_seq,
                                       op=RTT_OP_INSERT, text=chunk))
                self._next_seq += 1
                self._own_current += chunk
            return frames

    def make_backspace_frame(self, count: int = 1) -> RttFrame:
        with self._lock:
            count = max(0, min(int(count), len(self._own_current)))
            frame = RttFrame(seq=self._next_seq,
                             op=RTT_OP_BACKSPACE, count=count)
            self._next_seq += 1
            if count:
                self._own_current = self._own_current[:-count]
            return frame

    def make_newline_frame(self) -> RttFrame:
        with self._lock:
            frame = RttFrame(seq=self._next_seq, op=RTT_OP_NEWLINE)
            self._next_seq += 1
            if self._own_current:
                self._own_history.append(self._own_current)
                self._own_history = \
                    self._own_history[-RTT_MAX_HISTORY_LINES:]
                self._own_current = ""
            return frame

    def make_clear_frame(self) -> RttFrame:
        with self._lock:
            frame = RttFrame(seq=self._next_seq, op=RTT_OP_CLEAR)
            self._next_seq += 1
            self._own_current = ""
            return frame

    # -- odbiór: kolejność, duplikaty, snapshot na żywo ------------------

    def apply_frame(self, frame: RttFrame) -> RttSnapshot | None:
        """
        Przyjmuje ramkę rozmówcy. Zwraca snapshot po zastosowaniu
        wszystkich ramek, które dało się ułożyć w kolejności,
        albo None dla duplikatu / ramki czekającej na brakującą.
        Wywołujący (sesja) sprawdza wcześniej: znajomy,
        akceptacja połączenia i local_enabled.
        """
        with self._lock:
            if frame.seq < self._expected_seq \
                    or frame.seq in self._buffer:
                return None          # duplikat / już zastosowana
            self._buffer[frame.seq] = frame
            applied = False
            while self._expected_seq in self._buffer:
                self._apply_locked(
                    self._buffer.pop(self._expected_seq))
                self._expected_seq += 1
                applied = True
            if not applied and len(self._buffer) > RTT_REORDER_WINDOW:
                # Duża luka: przeskok do najstarszej ramki, żeby
                # tekst nie stanął na zawsze na zgubionym pakiecie.
                self._expected_seq = min(self._buffer)
                while self._expected_seq in self._buffer:
                    self._apply_locked(
                        self._buffer.pop(self._expected_seq))
                    self._expected_seq += 1
                applied = True
            if not applied:
                return None
            return RttSnapshot(current=self._peer_current,
                               history=list(self._history))

    def _apply_locked(self, frame: RttFrame) -> None:
        if frame.op == RTT_OP_INSERT:
            room = RTT_MAX_LINE_CHARS - len(self._peer_current)
            if room > 0:
                self._peer_current += frame.text[:room]
        elif frame.op == RTT_OP_BACKSPACE:
            if frame.count:
                self._peer_current = \
                    self._peer_current[:-frame.count]
        elif frame.op == RTT_OP_NEWLINE:
            if self._peer_current:
                self._history.append(self._peer_current)
                self._history = self._history[-RTT_MAX_HISTORY_LINES:]
                self._peer_current = ""
        elif frame.op == RTT_OP_CLEAR:
            self._peer_current = ""
