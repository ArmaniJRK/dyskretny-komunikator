"""Mindshare CSS (VoIP/dispatch radiowy) — tryb offline w komunikatorze.

Wzorzec: CSS-Mindshare, rozproszona konsola dyspozytorska VoIP/P25
(css-mindshare.com): kanały Select/Unselect/Mute, PTT globalny i per
linia, Cross-Patch, Simulcast, ANI (MDC1200 i Fleetsync), dekodowanie
Emergency, Instant Recall, tony alarmowe, voter, interfejs radiowy
P25 (CSSI/DFSI) oraz stos telefonii SIP (PBX: Asterisk/Avaya/Cisco).

Tutaj: czysta logika konsoli działająca OFFLINE (mindshare-offline) —
bez serwera i bez sieci. Rzeczywisty sprzęt radiowy (MRI, radio P25,
centrala SIP) podpina się jako backend; logika kanałów, ANI, patchy,
votera i recall jest gotowa i przetestowana. Zasady komunikatora bez
zmian: kanał może zawierać tylko znajomych z książki (friend), obcy
ANI jest odrzucany, audio tylko po akceptacji — dispatch nie omija
zgody, tylko organizuje rozmowy z już zaakceptowanymi znajomymi.
Nadanie dispatch (PTT/simulcast/cross-patch) to transmisja
automatyczna właściciela lokalnego systemu: z podpiętą bramką
zgody nadawcy (sender_consent.py, kategoria mindshare) cele PTT
i routing audio działają tylko przy świadomym zgoda wlacz;
domyślnie bramka blokuje nadanie. Bez bramki moduł jest tylko
lokalną logiką konsoli i sam nic nie transmituje.
"""
from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import dataclass, field

# --- Identyfikatory dispatch / radiowe / SIP (network_id) -----------------
DISPATCH_ID_TYPES = ("sip", "p25", "mdc1200", "fleetsync", "nxdn", "dmr")

_SIP_RE = re.compile(
    r"^(?:sip:)?([A-Za-z0-9._%+\-]+)@([A-Za-z0-9.\-]+)"
    r"(?::(\d{1,5}))?$")


def normalize_dispatch_id(kind: str, raw: str) -> str:
    """Postać kanoniczna ID dispatch; błędne ID -> ValueError."""
    raw = raw.strip()
    if kind == "sip":
        match = _SIP_RE.match(raw if raw.lower().startswith("sip:")
                              else "sip:" + raw)
        if not match:
            raise ValueError(
                f"Nieprawidłowy adres SIP: {raw!r}. "
                "Podaj sip:uzytkownik@domena (opcjonalnie :port).")
        user, host, port = match.groups()
        if port and not (1 <= int(port) <= 65535):
            raise ValueError(f"Nieprawidłowy port SIP: {raw!r}.")
        suffix = f":{int(port)}" if port else ""
        canonical = f"sip:{user}@{host.lower()}{suffix}"
        if len(canonical.encode("ascii")) > 45:
            # nagłówek pakietu mieści 45 bajtów network_id
            raise ValueError(
                "Adres SIP za długi (max 45 znaków w nagłówku): "
                f"{canonical!r}.")
        return canonical
    if kind == "p25":
        # P25 Unit ID: 24 bity (1..16777215), dziesiętnie albo 0x...
        try:
            unit = int(raw, 0)
        except ValueError:
            raise ValueError(f"P25 Unit ID to liczba: {raw!r}.") from None
        if not 1 <= unit <= 0xFFFFFF:
            raise ValueError(
                f"P25 Unit ID poza zakresem 1..16777215: {raw!r}.")
        return f"p25:{unit}"
    if kind == "mdc1200":
        # MDC1200 ANI: 4 cyfry hex (ID jednostki).
        digits = raw.upper().removeprefix("0X")
        if not re.fullmatch(r"[0-9A-F]{4}", digits):
            raise ValueError(
                f"MDC1200 ANI ma 4 cyfry hex: {raw!r}.")
        return f"mdc1200:{digits}"
    if kind == "fleetsync":
        # Fleetsync: flota-jednostka, np. 100-1234.
        match = re.fullmatch(r"(\d{1,3})[-/](\d{1,4})", raw)
        if not match:
            raise ValueError(
                f"Fleetsync ID to flota-jednostka, np. 100-1234: {raw!r}.")
        return f"fleetsync:{int(match[1])}-{int(match[2])}"
    if kind in ("nxdn", "dmr"):
        # NXDN Unit ID / DMR Radio ID: liczby dziesiętne.
        if not re.fullmatch(r"\d{1,8}", raw) or int(raw) == 0:
            raise ValueError(f"{kind.upper()} ID to liczba > 0: {raw!r}.")
        return f"{kind}:{int(raw)}"
    raise ValueError(f"Nieznany typ ID dispatch: {kind!r}.")


# --- ANI / Emergency -------------------------------------------------------

@dataclass(frozen=True)
class AniEvent:
    """Zdekodowane ANI (Automatic Number Identification)."""
    source_id: str          # kanoniczne network_id nadawcy
    protocol: str           # mdc1200 / fleetsync / p25 / nxdn / dmr
    emergency: bool = False
    at: float = field(default_factory=time.time)


def decode_ani(protocol: str, raw: str,
               emergency: bool = False) -> AniEvent:
    """Dekoduje ANI z interfejsu radiowego do kanonicznego ID."""
    protocol = protocol.strip().lower()
    if protocol not in ("mdc1200", "fleetsync", "p25", "nxdn", "dmr"):
        raise ValueError(f"Nieznany protokół ANI: {protocol!r}.")
    return AniEvent(source_id=normalize_dispatch_id(protocol, raw),
                    protocol=protocol, emergency=emergency)


# --- Kanały konsoli --------------------------------------------------------

@dataclass
class DispatchChannel:
    """Linia konsoli: znajomy albo grupa znajomych (talkgroup)."""
    name: str
    members: tuple[str, ...] = ()   # id z książki adresowej
    selected: bool = False          # Select: słuchany + cel PTT
    muted: bool = False             # Mute: cisza na tej linii
    alert_tone: str | None = None   # np. "alert1" przed nadaniem


ALERT_TONES = ("alert1", "alert2", "alert3", "evacuation")


class DispatchConsole:
    """Konsola dispatch offline: kanały, PTT, patch, simulcast, recall.

    `is_friend(user_id)` rozstrzyga, kto może być na kanale i czyje ANI
    jest przyjmowane — w komunikatorze to książka adresowa (friend).
    Bez tej funkcji konsola przyjmuje każdego (tryb testowy/lokalny).
    """

    def __init__(self, is_friend=None, recall_seconds: float = 60.0,
                 sender_consent=None):
        self._is_friend = is_friend or (lambda _uid: True)
        self._sender_consent = sender_consent
        self.channels: dict[str, DispatchChannel] = {}
        self._patches: set[frozenset[str]] = set()
        self._recall: deque[tuple[float, str, bytes]] = deque()
        self._recall_seconds = recall_seconds
        self.ani_log: list[AniEvent] = []
        self.emergencies: list[AniEvent] = []

    # kanały ------------------------------------------------------------
    def add_channel(self, name: str, members=()) -> DispatchChannel:
        members = tuple(members)
        for member in members:
            if not self._is_friend(member):
                raise PermissionError(
                    f"{member!r} nie jest znajomym — kanał dispatch "
                    "może zawierać tylko znajomych z książki.")
        channel = DispatchChannel(name=name, members=members)
        self.channels[name] = channel
        return channel

    def _channel(self, name: str) -> DispatchChannel:
        try:
            return self.channels[name]
        except KeyError:
            raise KeyError(f"Brak kanału dispatch: {name!r}.") from None

    def select(self, name: str) -> None:
        self._channel(name).selected = True

    def unselect(self, name: str) -> None:
        self._channel(name).selected = False

    def mute(self, name: str, muted: bool = True) -> None:
        self._channel(name).muted = muted

    def set_alert_tone(self, name: str, tone: str | None) -> None:
        if tone is not None and tone not in ALERT_TONES:
            raise ValueError(
                f"Ton alarmowy: {ALERT_TONES}, nie {tone!r}.")
        self._channel(name).alert_tone = tone

    def _consent_allows_dispatch(self) -> bool:
        if self._sender_consent is None:
            return True
        from sender_consent import CATEGORY_MINDSHARE
        return self._sender_consent.allows_automatic(
            CATEGORY_MINDSHARE)

    # PTT / simulcast -----------------------------------------------------
    def ptt_targets(self, channel: str | None = None) -> list[str]:
        """Do kogo idzie nadanie PTT.

        channel=None -> PTT globalny: wszystkie wybrane (Select) kanały.
        channel=nazwa -> PTT per linia, tylko ten kanał.
        Simulcast: nadanie na kilka kanałów naraz (globalny PTT).
        Zwraca id odbiorców bez duplikatów, w kolejności kanałów.
        Z bramką zgody nadawcy bez zgoda wlacz: pusta lista,
        nadanie zablokowane.
        """
        if not self._consent_allows_dispatch():
            return []
        if channel is not None:
            names = [channel]
        else:
            names = [name for name, ch in self.channels.items()
                     if ch.selected]
        targets: list[str] = []
        for name in names:
            for member in self._channel(name).members:
                if member not in targets:
                    targets.append(member)
        return targets

    def audible_channels(self) -> list[str]:
        """Kanały słyszalne: wybrane i niewyciszone."""
        return [name for name, ch in self.channels.items()
                if ch.selected and not ch.muted]

    # Cross-Patch ---------------------------------------------------------
    def cross_patch(self, first: str, second: str) -> None:
        """Łączy dwa kanały: audio z jednego idzie też na drugi."""
        self._channel(first)
        self._channel(second)
        if first == second:
            raise ValueError("Cross-patch wymaga dwóch różnych kanałów.")
        self._patches.add(frozenset((first, second)))

    def unpatch(self, first: str, second: str) -> None:
        self._patches.discard(frozenset((first, second)))

    def patched_with(self, name: str) -> list[str]:
        self._channel(name)
        return sorted(other for patch in self._patches if name in patch
                      for other in patch if other != name)

    def route_audio(self, source_channel: str) -> list[str]:
        """Kanały, na które trafia audio z kanału źródłowego (patch).

        Z bramką zgody nadawcy bez zgoda wlacz: pusta lista."""
        self._channel(source_channel)
        if not self._consent_allows_dispatch():
            return []
        return [source_channel] + self.patched_with(source_channel)

    # ANI / Emergency -----------------------------------------------------
    def receive_ani(self, event: AniEvent,
                    known_ids: dict[str, str] | None = None) -> bool:
        """Przyjmuje ANI tylko od znajomego.

        known_ids: mapa kanoniczne network_id -> id z książki. Bez mapy
        sprawdzane jest samo source_id. Obce ANI: odrzucone (False),
        emergency obcego też nie przechodzi — żaden obcy nie mówi.
        """
        user_id = (known_ids or {}).get(event.source_id, event.source_id)
        if not self._is_friend(user_id):
            return False
        self.ani_log.append(event)
        if event.emergency:
            self.emergencies.append(event)
        return True

    # Instant Recall ------------------------------------------------------
    def record_recall(self, channel: str, audio: bytes,
                      at: float | None = None) -> None:
        """Bufor Instant Recall: ostatnie N sekund audio kanałów."""
        self._channel(channel)
        now = time.time() if at is None else at
        self._recall.append((now, channel, bytes(audio)))
        self._trim_recall(now)

    def _trim_recall(self, now: float) -> None:
        while self._recall and \
                now - self._recall[0][0] > self._recall_seconds:
            self._recall.popleft()

    def instant_recall(self, channel: str | None = None,
                       at: float | None = None) -> list[bytes]:
        """Odtworzenie z bufora recall (opcjonalnie tylko jeden kanał)."""
        now = time.time() if at is None else at
        self._trim_recall(now)
        return [audio for _ts, name, audio in self._recall
                if channel is None or name == channel]


# --- Voter -----------------------------------------------------------------

def voter_choose(reports) -> str | None:
    """Voter: wybiera odbiornik/site z najsilniejszym sygnałem.

    reports: iterable (site_id, rssi_dbm, failed). Uszkodzone site'y
    (failed=True) są pomijane; brak sprawnych -> None.
    """
    best = None
    for site_id, rssi, failed in reports:
        if failed:
            continue
        if best is None or rssi > best[1]:
            best = (site_id, rssi)
    return best[0] if best else None
