#!/usr/bin/env python3
"""
Bramka zgody nadawcy (sender consent).

Zasada: żadna transmisja wychodząca od użytkownika bez jego zgody.
Każdy użytkownik jest właścicielem/rootem tylko we własnym systemie
i zarządza tylko własną książką, zgodami i transmisjami; nikt z
zewnątrz nie ma ROOT_PERMISSION w cudzym systemie i nie ma
globalnego administratora nad innymi. Bramka dotyczy więc każdego
użytkownika u niego samego (lokalnie), analogicznie do bramki
kanału odbiorcy w voice_delivery.py.

Dwa rodzaje zgody:

1. Jawna komenda (zadzwon / mysl / powiedz / wiadomosc / odbierz /
   rozlacz / nadawanie PTT) to zgoda na TĘ JEDNĄ transmisję.
   Jawne `rtt wlacz` to zgoda na strumień RTT tego połączenia
   do wyłączenia (rtt wylacz / rozlacz / zgoda wylacz); token
   wiąże strumień z tym znajomym i tym połączeniem.
   Reprezentuje ją jednorazowy token związany z rodzajem transmisji,
   odbiorcą i skrótem treści (payload): token nie pasuje do innej
   treści, innego odbiorcy ani innego rodzaju i po użyciu wygasa.
   Myśl jawnie zgłoszona komendą `mysl <tekst>` może czekać w
   kolejce na akceptację odbiorcy — to nadal ta jedna, nakazana
   transmisja, a nie wysyłka w tle; wyłączenie zgody kolejkę czyści.

2. Transmisje automatyczne/w tle — ponowna wysyłka zaproszenia,
   kolejna osoba z "polacz all", prezencja (heartbeat Redis),
   telemetria, XCAP, lokalizacja Przypała (Offline Protocol),
   myśli ze źródła odpytywanego automatycznie, Mindshare/dispatch,
   audio mikrofonu do hostowanego ASR (Moses) —
   wymagają osobnego, świadomego włączenia (komenda `zgoda wlacz`),
   domyślnie są wyłączone i można je wyłączyć w każdej chwili
   komendą `zgoda wylacz` (też `transmisja wlacz/wylacz`).
   Świadomym włączeniem konkretnej kategorii jest też jej jawna
   konfiguracja przy starcie (np. --telemetry, --redis-url, adres
   serwera XCAP podany przez użytkownika) — bez takiej konfiguracji
   kategoria pozostaje wyłączona. Wyłączenie zgody natychmiast
   zatrzymuje wysyłki automatyczne, unieważnia wszystkie tokeny
   jawnych komend, czyści kolejkę myśli i kolejki wysyłki (przez
   callbacki on_disable) i nic nie wznawia się samo: ponowne
   `zgoda wlacz` nie odsyła wyczyszczonych myśli ani nie odtwarza
   tokenów, włącza tylko przyszłe transmisje automatyczne.

Wyjątek protokołu (świadomy, minimalny): odpowiedzi bez treści —
dzwonienie (ringing), zajętość (busy), potwierdzenie odbioru
wiadomości (text_ack), ponowna akceptacja duplikatu zaproszenia —
są odpowiedzią na transmisję znajomego w sesji, którą właściciel
sam uruchomił, i nie niosą treści, lokalizacji ani prezencji poza
samym potwierdzeniem. Działają tylko, dopóki właściciel nie wyłączy
zgody; po `zgoda wylacz` także one są blokowane.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
from dataclasses import dataclass
from typing import Callable

# Kategorie transmisji automatycznych/w tle. Każda wymaga osobnego
# świadomego włączenia; domyślnie wszystkie są wyłączone.
CATEGORY_RETRANSMISSION = "retransmission"    # ponowna wysyłka invite
CATEGORY_CALL_QUEUE = "call_queue"            # kolejna osoba z polacz all
CATEGORY_PRESENCE = "presence"                # heartbeat prezencji (Redis)
CATEGORY_TELEMETRY = "telemetry"              # telemetria OpenTelemetry
CATEGORY_XCAP = "xcap"                        # prezencja/kontakty XCAP
CATEGORY_LOCATION = "location"                # lokalizacja Przypała
CATEGORY_THOUGHT_SOURCE = "thought_source"    # myśli ze źródła w tle
CATEGORY_MINDSHARE = "mindshare"              # dispatch Mindshare
CATEGORY_CLOUD_STT = "cloud_stt"              # hostowane ASR (Moses)
AUTOMATIC_CATEGORIES = frozenset({
    CATEGORY_RETRANSMISSION, CATEGORY_CALL_QUEUE, CATEGORY_PRESENCE,
    CATEGORY_TELEMETRY, CATEGORY_XCAP, CATEGORY_LOCATION,
    CATEGORY_THOUGHT_SOURCE, CATEGORY_MINDSHARE, CATEGORY_CLOUD_STT,
})


class ConsentDenied(PermissionError):
    """Transmisja zablokowana przez bramkę zgody nadawcy."""


def _payload_digest(payload) -> str:
    """Skrót treści transmisji: token wiąże się z treścią, ale jej
    nie przechowuje (treść myśli/wiadomości nie zostaje w bramce)."""
    if payload is None:
        raw = b""
    elif isinstance(payload, bytes):
        raw = payload
    else:
        raw = repr(payload).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class ConsentToken:
    """Jednorazowa zgoda na jedną, jawnie nakazaną transmisję."""

    token_id: str
    kind: str                 # np. invite/text/message/thought/ptt
    peer_id: str | None       # odbiorca, do którego kazano wysłać
    payload_digest: str       # skrót dokładnie tej treści
    generation: int           # generacja bramki (wylacz unieważnia)


class SenderConsentGate:
    """
    Bramka zgody nadawcy jednego użytkownika w jego własnym systemie.

    automatic_enabled=False (domyślnie): transmisje automatyczne są
    zablokowane, jawne komendy przechodzą na jednorazowych tokenach.
    enable_automatic() włącza kategorie tła świadomie; disable()
    wyłącza wszystko automatyczne, unieważnia tokeny i woła
    callbacki czyszczenia (kolejka myśli, kolejka wysyłki, PTT).
    """

    def __init__(self, *, automatic_enabled: bool = False,
                 enabled_categories=()) -> None:
        self._lock = threading.RLock()
        self._automatic_enabled = bool(automatic_enabled)
        self._categories: set[str] = set()
        for category in enabled_categories:
            self._check_category(category)
            self._categories.add(category)
        # True dopiero po jawnym `zgoda wylacz`: blokuje też minimalne
        # odpowiedzi protokołu. Sam start z wyłączonym tłem ich nie
        # blokuje (sesję uruchomił właściciel, odpowiada znajomemu).
        self._explicitly_disabled = False
        self._generation = 0
        self._tokens: dict[str, ConsentToken] = {}
        self._on_disable: list[Callable[[], None]] = []

    # -- kategorie automatyczne -------------------------------------------

    @staticmethod
    def _check_category(category: str) -> None:
        if category not in AUTOMATIC_CATEGORIES:
            raise ValueError(
                f"Nieznana kategoria transmisji automatycznej: "
                f"{category!r} (dostępne: "
                f"{', '.join(sorted(AUTOMATIC_CATEGORIES))}).")

    @property
    def automatic_enabled(self) -> bool:
        with self._lock:
            return self._automatic_enabled

    @property
    def explicitly_disabled(self) -> bool:
        with self._lock:
            return self._explicitly_disabled

    def enable_automatic(self) -> None:
        """Świadome włączenie transmisji automatycznych (zgoda wlacz).

        Nie odtwarza tokenów ani wyczyszczonych kolejek — działa
        tylko na przyszłe wysyłki w tle."""
        with self._lock:
            self._automatic_enabled = True
            self._explicitly_disabled = False

    def enable_category(self, category: str) -> None:
        """Świadome włączenie jednej kategorii, np. przez jej jawną
        konfigurację przy starcie (--telemetry, --redis-url, serwer
        XCAP użytkownika). Bez konfiguracji kategoria jest wyłączona."""
        self._check_category(category)
        with self._lock:
            self._categories.add(category)
            self._explicitly_disabled = False

    def allows_automatic(self, category: str) -> bool:
        self._check_category(category)
        with self._lock:
            if self._explicitly_disabled:
                return False
            return self._automatic_enabled or category in self._categories

    def require_automatic(self, category: str) -> None:
        """Zgłasza ConsentDenied, gdy kategoria tła nie jest włączona."""
        if not self.allows_automatic(category):
            raise ConsentDenied(
                f"Transmisja automatyczna ({category}) zablokowana: "
                "brak zgody nadawcy. Włącz świadomie komendą "
                "zgoda wlacz, jeśli ma działać w tle.")

    def allows_protocol_response(self) -> bool:
        """Minimalna odpowiedź protokołu bez treści (ringing/busy/
        text_ack): dozwolona w sesji uruchomionej przez właściciela,
        blokowana po jawnym `zgoda wylacz`."""
        with self._lock:
            return not self._explicitly_disabled

    # -- jawne komendy: tokeny jednorazowe ---------------------------------

    def issue_explicit(self, kind: str, *, peer_id: str | None = None,
                       payload=None) -> ConsentToken:
        """Token zgody na jedną transmisję nakazaną jawną komendą:
        dokładnie ten rodzaj, ten odbiorca i ta treść."""
        with self._lock:
            token = ConsentToken(
                token_id=secrets.token_hex(16), kind=kind,
                peer_id=peer_id,
                payload_digest=_payload_digest(payload),
                generation=self._generation)
            self._tokens[token.token_id] = token
            return token

    def authorize_explicit(self, token: ConsentToken | None, kind: str,
                           *, peer_id: str | None = None, payload=None,
                           consume: bool = True) -> bool:
        """True tylko dla tokenu wydanego na dokładnie tę transmisję.

        Inna treść, inny odbiorca, inny rodzaj, token użyty albo
        unieważniony przez `zgoda wylacz` -> False. consume=False
        służy ramkom jednej transmisji (audio myśli/PTT): token
        dalej wiąże się z tą treścią/odbiorcą i gaśnie przy
        wyłączeniu zgody albo revoke()."""
        if token is None:
            return False
        with self._lock:
            issued = self._tokens.get(token.token_id)
            if issued is None or issued != token:
                return False
            if issued.generation != self._generation:
                return False
            if issued.kind != kind or issued.peer_id != peer_id:
                return False
            if issued.payload_digest != _payload_digest(payload):
                return False
            if consume:
                del self._tokens[token.token_id]
            return True

    def require_explicit(self, token: ConsentToken | None, kind: str,
                         *, peer_id: str | None = None, payload=None,
                         consume: bool = True) -> None:
        if not self.authorize_explicit(
                token, kind, peer_id=peer_id, payload=payload,
                consume=consume):
            raise ConsentDenied(
                f"Transmisja ({kind}) zablokowana: brak zgody "
                "nadawcy na dokładnie tę transmisję (jawna komenda "
                "daje zgodę tylko na to, co kazano).")

    def revoke(self, token: ConsentToken | None) -> None:
        """Unieważnia token, np. po zakończeniu transmisji audio."""
        if token is None:
            return
        with self._lock:
            self._tokens.pop(token.token_id, None)

    # -- wyłączenie: natychmiastowy stop ------------------------------------

    def on_disable(self, callback: Callable[[], None]) -> None:
        """Callback czyszczenia przy `zgoda wylacz` (kolejka myśli,
        kolejka wysyłki, nadawanie PTT). Wołany raz na wyłączenie."""
        with self._lock:
            if callback not in self._on_disable:
                self._on_disable.append(callback)

    def disable(self) -> None:
        """zgoda wylacz: stop dla tła, tokenów i kolejek, bez
        cichego wznowienia. Jawna komenda po wyłączeniu to nowa
        zgoda na tę jedną transmisję; tło zostaje wyłączone."""
        with self._lock:
            self._automatic_enabled = False
            self._categories.clear()
            self._explicitly_disabled = True
            self._generation += 1
            self._tokens.clear()
            callbacks = list(self._on_disable)
        for callback in callbacks:
            callback()

    def status(self) -> dict:
        """Stan bramki bez treści: do GUI i komendy zgoda status."""
        with self._lock:
            return {
                "automatic_enabled": self._automatic_enabled,
                "explicitly_disabled": self._explicitly_disabled,
                "categories": sorted(self._categories),
                "pending_tokens": len(self._tokens),
            }
