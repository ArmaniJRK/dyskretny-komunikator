#!/usr/bin/env python3
"""
Przepływ „myśl -> tekst -> głos nadawcy -> połączenie”.

Uczciwe ograniczenie: ten prototyp NIE czyta myśli. Odbiera tekst
z podłączonego źródła myśli (wpisany ręcznie, z pliku/kolejki albo
w przyszłości z zewnętrznego urządzenia, np. BCI), a prawdziwe
źródło myśli nie istnieje w tym kodzie. Interfejs źródła jest
miejscem, w które takie urządzenie mogłoby kiedyś oddawać gotowy
tekst — tak samo jak dziś oddaje go klawiatura.

Zasady komunikatora obowiązują bez zmian:
- połączenie tylko do friend+enabled z własnej książki adresowej,
- audio dopiero po odebraniu połączenia przez odbiorcę; myśl
  zgłoszona przed akceptacją czeka w kolejce z limitem i timeoutem,
- zgoda nadawcy (sender_consent.py): jawna komenda mysl to zgoda
  na tę jedną myśl (token związany z treścią i odbiorcą); myśli
  ze źródła odpytywanego w tle wymagają zgoda wlacz, a zgoda
  wylacz czyści kolejkę i unieważnia tokeny,
- synteza odbywa się lokalnie u nadawcy jego własnym, sklonowanym
  głosem (voice_clone.py, tylko własna próbka za zgodą); próbka
  głosu nigdy nie jest wysyłana do odbiorcy, odbiorca słyszy głos
  nadawcy, nie swój.
"""

from __future__ import annotations

import inspect
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

# Jak wiadomości tekstowe w communicator.py (MAX_TEXT_MESSAGE_CHARS).
MAX_THOUGHT_CHARS = 1000
# Kolejka myśli oczekujących na akceptację połączenia.
THOUGHT_QUEUE_LIMIT = 20
THOUGHT_QUEUE_TIMEOUT_SECONDS = 120.0


def validate_thought_text(text: str,
                          max_chars: int = MAX_THOUGHT_CHARS) -> str:
    """Czyści i waliduje tekst myśli; zwraca tekst gotowy do syntezy."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Pusta myśl: brak tekstu do wypowiedzenia.")
    if len(cleaned) > max_chars:
        raise ValueError(
            f"Myśl za długa (maks. {max_chars} znaków).")
    return cleaned


# ---------------------------------------------------------------------------
# Źródła myśli: interfejs i implementacje
# ---------------------------------------------------------------------------

class ThoughtSource(Protocol):
    """Źródło myśli oddające gotowy tekst, jedna myśl na poll().

    poll() zwraca tekst kolejnej myśli albo None, gdy nic nie czeka.
    Źródło nie decyduje o połączeniu ani o głosie — od tego jest
    ThoughtVoicePipeline i sesja komunikatora.
    """

    name: str

    def poll(self) -> str | None:
        ...


class TypedThoughtSource:
    """Myśli wpisywane ręcznie (komenda mysl <tekst> albo GUI).

    submit() przyjmuje tekst tak, jakby przyszedł ze źródła myśli;
    poll() oddaje go dalej w kolejności zgłoszeń.
    """

    name = "typed"

    def __init__(self) -> None:
        self._queue: deque[str] = deque()
        self._lock = threading.Lock()

    def submit(self, text: str) -> str:
        cleaned = validate_thought_text(text)
        with self._lock:
            self._queue.append(cleaned)
        return cleaned

    def poll(self) -> str | None:
        with self._lock:
            return self._queue.popleft() if self._queue else None

    def __len__(self) -> int:
        with self._lock:
            return len(self._queue)


class FileThoughtSource:
    """Myśli z pliku tekstowego: jedna myśl na linię.

    poll() czyta tylko linie dopisane od poprzedniego odczytu, więc
    inny program (albo przyszłe urządzenie) może dopisywać myśli do
    pliku, a komunikator odbiera je po kolei. Puste linie są
    pomijane. Gdy plik zostanie skrócony/nadpisany, odczyt zaczyna
    się od początku.
    """

    name = "file"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._offset = 0
        self._pending: deque[str] = deque()

    def poll(self) -> str | None:
        if not self._pending:
            self._read_new_lines()
        return self._pending.popleft() if self._pending else None

    def _read_new_lines(self) -> None:
        try:
            size = self.path.stat().st_size
        except OSError:
            return
        if size < self._offset:
            self._offset = 0
        if size == self._offset:
            return
        with self.path.open("r", encoding="utf-8", errors="replace") \
                as handle:
            handle.seek(self._offset)
            chunk = handle.read()
            self._offset = handle.tell()
        for line in chunk.splitlines():
            cleaned = line.strip()
            if cleaned:
                self._pending.append(cleaned)


class ExternalThoughtSource:
    """Miejsce na przyszłe zewnętrzne źródło myśli (np. BCI).

    Samo urządzenie nie istnieje w tym kodzie i prototyp nie czyta
    myśli. Jeśli kiedyś pojawi się sprzęt oddający gotowy tekst,
    podpina się go jako callback zwracający tekst albo None;
    bez callbacka źródło jest niedostępne i poll() mówi o tym wprost.
    """

    name = "external"

    def __init__(self,
                 callback: Callable[[], str | None] | None = None
                 ) -> None:
        self._callback = callback

    @property
    def available(self) -> bool:
        return self._callback is not None

    def poll(self) -> str | None:
        if self._callback is None:
            raise RuntimeError(
                "Brak podłączonego zewnętrznego źródła myśli: "
                "prototyp nie czyta myśli, odbiera tylko tekst "
                "z wpisanego, plikowego albo podłączonego źródła.")
        text = self._callback()
        return validate_thought_text(text) if text else None


# ---------------------------------------------------------------------------
# Kolejka myśli przed akceptacją + pipeline dostarczenia
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class QueuedThought:
    text: str
    peer_id: str
    source: str
    queued_at: float
    deadline: float
    # Token zgody nadawcy na dokładnie tę myśl (sender_consent.py):
    # jawna komenda mysl daje zgodę na tę jedną transmisję, także
    # gdy czeka na akceptację odbiorcy. zgoda wylacz unieważnia
    # token i czyści kolejkę, więc myśl nie pójdzie po czasie.
    consent_token: object | None = None


@dataclass(frozen=True)
class ThoughtDelivery:
    """Wynik zgłoszenia myśli: queued / sent / expired / cleared."""

    status: str
    text: str
    peer_id: str
    mode: str | None = None      # cloned_voice / piper_cloned_voice / system_tts / text
    reason: str | None = None
    consent_token: object | None = None


# deliver(text) albo deliver(text, consent_token) wypowiada myśl
# w zaakceptowanym połączeniu i zwraca
# tryb: "cloned_voice" (sklonowany głos nadawcy), "piper_cloned_voice"
# (lokalny Piper offline, model sklonowanego głosu nadawcy),
# "system_tts"
# (tekst, który odbiorca usłyszy głosem systemowym) albo "text".
DeliverThought = Callable[[str], str]


@dataclass
class ThoughtVoicePipeline:
    """
    Kolejka i reguły przepływu myśli, bez sieci i bez syntezy.

    Sesja komunikatora dostarcza fakty (czy peer jest friend+enabled,
    czy audio jest dozwolone po akceptacji) oraz funkcję deliver(),
    która faktycznie wypowiada tekst. Pipeline egzekwuje: walidację,
    odmowę dla nie-znajomego, brak dostarczenia przed akceptacją,
    limit kolejki i timeout oczekiwania.
    """

    max_queue: int = THOUGHT_QUEUE_LIMIT
    queue_timeout_seconds: float = THOUGHT_QUEUE_TIMEOUT_SECONDS
    max_chars: int = MAX_THOUGHT_CHARS
    clock: Callable[[], float] = time.monotonic
    _queue: deque[QueuedThought] = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def submit(self, text: str, *, peer_id: str, can_connect: bool,
               audio_allowed: bool, deliver: DeliverThought,
               source: str = "typed",
               consent_token=None) -> ThoughtDelivery:
        cleaned = validate_thought_text(text, self.max_chars)
        if not can_connect:
            raise PermissionError(
                f"Brak połączenia z {peer_id}: myśl może pójść tylko "
                "do aktywnego znajomego (friend+enabled) z książki "
                "adresowej.")
        with self._lock:
            self._expire_locked()
            if audio_allowed:
                mode = self._deliver(deliver, cleaned, consent_token)
                return ThoughtDelivery("sent", cleaned, peer_id, mode,
                                       consent_token=consent_token)
            if len(self._queue) >= self.max_queue:
                raise RuntimeError(
                    f"Kolejka myśli pełna (limit {self.max_queue}); "
                    "poczekaj na akceptację połączenia albo rozłącz.")
            now = self.clock()
            self._queue.append(QueuedThought(
                text=cleaned, peer_id=peer_id, source=source,
                queued_at=now,
                deadline=now + self.queue_timeout_seconds,
                consent_token=consent_token))
            return ThoughtDelivery(
                "queued", cleaned, peer_id,
                reason="czeka na akceptację połączenia",
                consent_token=consent_token)

    def flush(self, *, audio_allowed: bool,
              deliver: DeliverThought) -> list[ThoughtDelivery]:
        """Po akceptacji wypowiada kolejkę po kolei; przed nią nic."""
        deliveries: list[ThoughtDelivery] = []
        with self._lock:
            deliveries.extend(self._expire_locked())
            if not audio_allowed:
                return deliveries
            while self._queue:
                thought = self._queue.popleft()
                mode = self._deliver(deliver, thought.text,
                                     thought.consent_token)
                deliveries.append(ThoughtDelivery(
                    "sent", thought.text, thought.peer_id, mode,
                    consent_token=thought.consent_token))
        return deliveries

    def clear(self, reason: str) -> list[ThoughtDelivery]:
        """Czyści kolejkę, np. po odrzuceniu albo rozłączeniu."""
        with self._lock:
            cleared = [ThoughtDelivery(
                "cleared", thought.text, thought.peer_id,
                reason=reason, consent_token=thought.consent_token)
                for thought in self._queue]
            self._queue.clear()
            return cleared

    @property
    def pending(self) -> int:
        with self._lock:
            self._expire_locked()
            return len(self._queue)

    @staticmethod
    def _deliver(deliver, text: str, consent_token) -> str:
        """deliver z tokenem zgody, jeśli funkcja go przyjmuje."""
        try:
            params = inspect.signature(deliver).parameters
            accepts_token = len(params) >= 2 or any(
                p.kind is inspect.Parameter.VAR_POSITIONAL
                for p in params.values())
        except (TypeError, ValueError):
            accepts_token = False
        if accepts_token:
            return deliver(text, consent_token)
        return deliver(text)

    def _expire_locked(self) -> list[ThoughtDelivery]:
        now = self.clock()
        expired = []
        while self._queue and self._queue[0].deadline <= now:
            thought = self._queue.popleft()
            expired.append(ThoughtDelivery(
                "expired", thought.text, thought.peer_id,
                reason="timeout oczekiwania na akceptację",
                consent_token=thought.consent_token))
        return expired
