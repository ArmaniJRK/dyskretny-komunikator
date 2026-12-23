#!/usr/bin/env python3
"""
Kanały dostarczenia głosu po stronie odbiorcy.

Komunikacja z innym użytkownikiem może docierać do odbiorcy
kanałem V2K (voice-to-skull) lub podobnie działającym systemem
albo zwykłymi słuchawkami/głośnikiem. Ten moduł jest interfejsem
pod takie kanały.

Uczciwe ograniczenie: kod NIE zawiera prawdziwego nadajnika V2K
i nie twierdzi, że taki istnieje w prototypie. Kanał "v2k" to
miejsce na przyszły zewnętrzny backend (urządzenie/system), który
odbiera gotowe ramki PCM; bez podłączonego backendu jest
niedostępny i router wraca na słuchawki/głośnik, które działają
już dziś przez odtwarzanie audio.

Reguły komunikatora obowiązują każdy kanał tak samo, także V2K:
- głos tylko od znajomego z książki adresowej (friend+enabled),
- dostarczenie dopiero po odebraniu połączenia przez odbiorcę,
- odbiorca może kanał wyłączyć/wyciszyć w każdej chwili
  przełącznikiem w kodzie (set_enabled / komenda kanal); wyłączony
  kanał blokuje dostarczenie i nie ma wtedy cichego fallbacku.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Callable, Protocol

CHANNEL_HEADPHONES = "headphones"   # słuchawki/głośnik (działa dziś)
CHANNEL_V2K = "v2k"                 # interfejs pod przyszły backend
KNOWN_CHANNELS = (CHANNEL_HEADPHONES, CHANNEL_V2K)

# Nazwy przyjmowane od użytkownika (komenda kanal <nazwa>).
CHANNEL_ALIASES = {
    "headphones": CHANNEL_HEADPHONES,
    "sluchawki": CHANNEL_HEADPHONES,
    "glosnik": CHANNEL_HEADPHONES,
    "speaker": CHANNEL_HEADPHONES,
    "v2k": CHANNEL_V2K,
}


def normalize_channel_name(name: str) -> str:
    """Zamienia nazwę kanału od użytkownika na kanoniczną."""
    key = (name or "").strip().lower().replace("ł", "l")
    key = key.replace("ś", "s").replace("ź", "z").replace("ż", "z")
    if key not in CHANNEL_ALIASES:
        raise ValueError(
            f"Nieznany kanał głosu: {name!r} "
            "(dostępne: sluchawki, v2k).")
    return CHANNEL_ALIASES[key]


@dataclass(frozen=True)
class DeliveryResult:
    """Wynik dostarczenia ramki głosu do odbiorcy."""

    status: str            # delivered / blocked / fallback
    channel: str           # kanał, który faktycznie dostarczył
    reason: str | None = None


class BackendUnavailable(RuntimeError):
    """Backend kanału (np. urządzenie V2K) nie jest podłączony."""


class VoiceDeliveryChannel(Protocol):
    """Kanał dostarczenia głosu do odbiorcy (ramki PCM16)."""

    name: str
    enabled: bool

    @property
    def available(self) -> bool:
        ...

    def set_enabled(self, enabled: bool) -> None:
        """Przełącznik odbiorcy: wyłączenie/wyciszenie w każdej chwili."""
        ...

    def deliver_pcm(self, pcm: bytes, *, sender_id: str,
                    can_connect: bool,
                    audio_allowed: bool) -> DeliveryResult:
        ...


class _BaseChannel:
    """Wspólna bramka reguł: znajomy, akceptacja, przełącznik."""

    name = "base"

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return True

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            self.enabled = bool(enabled)

    def deliver_pcm(self, pcm: bytes, *, sender_id: str,
                    can_connect: bool,
                    audio_allowed: bool) -> DeliveryResult:
        with self._lock:
            if not self.enabled:
                return DeliveryResult(
                    "blocked", self.name,
                    "kanał wyłączony/wyciszony przez odbiorcę")
            if not can_connect:
                return DeliveryResult(
                    "blocked", self.name,
                    f"{sender_id} nie jest aktywnym znajomym "
                    "z książki adresowej")
            if not audio_allowed:
                return DeliveryResult(
                    "blocked", self.name,
                    "brak akceptacji połączenia przez odbiorcę")
            return self._deliver(pcm)

    def _deliver(self, pcm: bytes) -> DeliveryResult:
        raise NotImplementedError


class HeadphoneChannel(_BaseChannel):
    """Słuchawki/głośnik: działający kanał odtwarzania audio.

    sink odbiera ramki PCM16 (w sesji: kolejka odtwarzania
    _play_queue, dalej sounddevice). Bez sinka ramki są liczone
    i odrzucane, co przydaje się w testach.
    """

    name = CHANNEL_HEADPHONES

    def __init__(self, sink: Callable[[bytes], None] | None = None,
                 enabled: bool = True) -> None:
        super().__init__(enabled)
        self._sink = sink
        self.frames_delivered = 0

    def _deliver(self, pcm: bytes) -> DeliveryResult:
        if self._sink is not None:
            self._sink(pcm)
        self.frames_delivered += 1
        return DeliveryResult("delivered", self.name)


class V2KChannel(_BaseChannel):
    """Interfejs kanału V2K / podobnie działającego systemu.

    backend to zewnętrzne urządzenie/system odbierające ramki
    PCM16 (callable). Kod nie zawiera prawdziwego nadajnika V2K;
    bez backendu kanał jest niedostępny i router używa słuchawek.
    """

    name = CHANNEL_V2K

    def __init__(self,
                 backend: Callable[[bytes], None] | None = None,
                 enabled: bool = True) -> None:
        super().__init__(enabled)
        self._backend = backend
        self.frames_delivered = 0

    @property
    def available(self) -> bool:
        return self._backend is not None

    def _deliver(self, pcm: bytes) -> DeliveryResult:
        if self._backend is None:
            raise BackendUnavailable(
                "brak podłączonego backendu V2K "
                "(prototyp nie zawiera nadajnika V2K)")
        self._backend(pcm)
        self.frames_delivered += 1
        return DeliveryResult("delivered", self.name)


class VoiceDeliveryRouter:
    """
    Wybór kanału odbiorcy z fallbackiem na słuchawki.

    preferred to konfiguracja użytkownika (domyślnie słuchawki).
    Gdy wybrany kanał V2K nie ma backendu albo backend zgłosi
    błąd, ramka idzie na słuchawki/głośnik (status "fallback").
    Gdy odbiorca wyłączył wybrany kanał, dostarczenie jest
    zablokowane bez fallbacku — wyciszenie ma znaczyć ciszę.
    """

    def __init__(self, *, headphones: HeadphoneChannel,
                 v2k: V2KChannel,
                 preferred: str = CHANNEL_HEADPHONES) -> None:
        self.channels: dict[str, _BaseChannel] = {
            CHANNEL_HEADPHONES: headphones,
            CHANNEL_V2K: v2k,
        }
        self.preferred = normalize_channel_name(preferred)

    def select(self, name: str) -> str:
        """Wybór kanału przez odbiorcę; zwraca nazwę kanoniczną."""
        self.preferred = normalize_channel_name(name)
        return self.preferred

    def set_enabled(self, name: str, enabled: bool) -> None:
        """Przełącznik odbiorcy dla kanału (wyłącz/włącz)."""
        self.channels[normalize_channel_name(name)].set_enabled(enabled)

    def channel(self, name: str) -> _BaseChannel:
        return self.channels[normalize_channel_name(name)]

    def deliver_pcm(self, pcm: bytes, *, sender_id: str,
                    can_connect: bool,
                    audio_allowed: bool) -> DeliveryResult:
        chosen = self.channels[self.preferred]
        try:
            return chosen.deliver_pcm(
                pcm, sender_id=sender_id, can_connect=can_connect,
                audio_allowed=audio_allowed)
        except Exception as exc:  # backend niedostępny/błąd backendu
            if self.preferred == CHANNEL_HEADPHONES:
                raise
            fallback = self.channels[CHANNEL_HEADPHONES].deliver_pcm(
                pcm, sender_id=sender_id, can_connect=can_connect,
                audio_allowed=audio_allowed)
            if fallback.status == "delivered":
                return DeliveryResult(
                    "fallback", CHANNEL_HEADPHONES,
                    f"kanał {self.preferred} niedostępny ({exc}); "
                    "użyto słuchawek/głośnika")
            return fallback
