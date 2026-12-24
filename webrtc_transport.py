#!/usr/bin/env python3
"""
Transport WebRTC 1:1 ze znajomym (opcjonalny, aiortc).

Po co: dzisiejszy transport UDP nie przechodzi przez NAT, więc
rozmowa działa praktycznie tylko w LAN. WebRTC z ICE potrafi
przejść przez NAT (kandydaci host/srflx), a przy symetrycznym NAT
pomaga TURN — ale tylko taki, który użytkownik sam poda.

Zasady (te same co w reszcie komunikatora, egzekwowane tutaj):

1. Żaden obcy serwer domyślnie. Lista ICE jest pusta, dopóki
   użytkownik sam nie poda STUN/TURN (argumenty WebRtcConfig albo
   zmienne COMMUNICATOR_STUN_URL / COMMUNICATOR_TURN_URL /
   COMMUNICATOR_TURN_USERNAME / COMMUNICATOR_TURN_CREDENTIAL).
   Bez konfiguracji działają tylko kandydaci host (LAN).
   Sygnalizacja idzie wyłącznie do znajomego, istniejącym kanałem
   sesji, przez callback send_signal wstrzyknięty przez
   wywołującego. Ten moduł nie łączy się z żadnym serwerem
   sygnalizacyjnym; pole config.signaling_url istnieje tylko po
   to, żeby wywołujący mógł zapisać adres własnego serwera
   użytkownika (bez wartości domyślnej) i sam go obsłużyć.

2. Tylko znajomy i dopiero po akceptacji. Wywołujący podaje
   can_connect: bool albo callable(peer_id) -> bool, które ma
   zwracać True tylko, gdy peer jest friend+enabled w książce
   ORAZ połączenie zostało zaakceptowane (odbiorca odebrał /
   nadawca dostał akceptację). Bramka jest sprawdzana przed
   każdą wysyłką sygnalizacji/audio/tekstu i przed przyjęciem
   każdego sygnału oraz ramki przychodzącej. audio_allowed
   (bool albo callable(peer_id)) to dodatkowa bramka samego
   audio, np. wyciszony kanał odbiorcy (voice_delivery.py);
   domyślnie równa can_connect. Sygnały od innego nadawcy niż
   peer_id są odrzucane.

3. Zgoda nadawcy (sender_consent.py). Wysyłka sygnalizacji,
   audio i tekstu wymaga jawnej zgody na tę transmisję:
   - albo token: gate.issue_explicit("webrtc", peer_id=peer_id)
     przekazany przez attach_consent_gate(gate, token)
     (sprawdzany przy każdej wysyłce, consume=False, bo jedna
     rozmowa to wiele ramek; close() token unieważnia),
   - albo flaga explicit: set_explicit_consent(True) wołane
     tylko z jawnej komendy użytkownika (zadzwon/odbierz).
   Domyślnie zgody nie ma i nic nie wychodzi. Komenda
   `zgoda wylacz` zamyka transport: attach_consent_gate
   rejestruje close() w gate.on_disable(...), więc wyłączenie
   zgody natychmiast zamyka peer connection i blokuje dalsze
   wysyłki, a ponowne włączenie zgody niczego samo nie wznawia
   (trzeba nowej jawnej komendy / nowego tokenu).

4. Opcjonalna zależność. Bez pakietu aiortc (requirements-
   webrtc.txt) moduł importuje się normalnie, transport zgłasza
   available=False z jasnym powodem (unavailable_reason),
   a komunikator działa jak dotychczas (UDP/Tor/Redis).
   Z aiortc: prawdziwy RTCPeerConnection, kanał danych do
   tekstu/RTT i ścieżka audio PCM16 16 kHz mono.

Podpięcie w communicator.py (szkic; integrację robi wywołujący):

    from webrtc_transport import WebRtcTransport, WebRtcConfig

    transport = WebRtcTransport(
        peer_id=friend_id,
        send_signal=lambda msg: session.send_control(
            {"type": "webrtc_signal", "signal": msg}),
        can_connect=lambda pid: (
            address_book.is_friend_enabled(pid)
            and call.state.name == "ACTIVE"),
        audio_allowed=lambda pid: not delivery.muted,
        on_audio_frame=delivery.deliver_pcm,   # PCM16 16 kHz
        on_text=handle_rtt_text,
        on_state=lambda state: gui.set_webrtc_state(state),
        config=WebRtcConfig.from_env(),
    )
    # jawna komenda zadzwon/odbierz = zgoda na tę rozmowę:
    token = consent_gate.issue_explicit("webrtc", peer_id=friend_id)
    transport.attach_consent_gate(consent_gate, token)
    transport.start_offer()          # po akceptacji odbiorcy
    # przychodzący pakiet sesji {"type": "webrtc_signal"}:
    transport.handle_signal(packet["signal"])
    transport.send_audio_frame(pcm)  # False = zablokowane bramką
    transport.send_text("...")       # kanał danych (RTT/tekst)
    transport.close()                # rozlacz; zgoda wylacz też

Sygnalizacja to słowniki JSON: {"type": "offer"|"answer",
"sdp": str} oraz {"type": "ice", "candidate": {...}|None},
z polami "to"/"from" doklejanymi przy wysyłce. aiortc zbiera
kandydatów ICE do SDP (non-trickle), więc zwykle wystarczą
offer/answer; sygnały ice są obsługiwane dla peerów, które
wysyłają kandydatów osobno.
"""

from __future__ import annotations

import importlib.util
import os
import threading
from dataclasses import dataclass
from typing import Callable, Mapping, Protocol

# Zmienne środowiskowe konfiguracji użytkownika (świadoma decyzja;
# bez nich lista ICE jest pusta i żaden obcy serwer nie jest użyty).
ENV_STUN_URL = "COMMUNICATOR_STUN_URL"
ENV_TURN_URL = "COMMUNICATOR_TURN_URL"
ENV_TURN_USERNAME = "COMMUNICATOR_TURN_USERNAME"
ENV_TURN_CREDENTIAL = "COMMUNICATOR_TURN_CREDENTIAL"
ENV_SIGNALING_URL = "COMMUNICATOR_SIGNALING_URL"

# Audio: PCM16 mono 16 kHz, jak reszta komunikatora.
SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2

SIGNAL_OFFER = "offer"
SIGNAL_ANSWER = "answer"
SIGNAL_ICE = "ice"
SIGNAL_TYPES = frozenset({SIGNAL_OFFER, SIGNAL_ANSWER, SIGNAL_ICE})

# Stany połączenia (on_state / transport.state).
STATE_IDLE = "idle"
STATE_CONNECTING = "connecting"
STATE_CONNECTED = "connected"
STATE_CLOSED = "closed"
STATE_FAILED = "failed"
STATE_UNAVAILABLE = "unavailable"


class WebRtcError(RuntimeError):
    """Błąd transportu WebRTC."""


class WebRtcUnavailable(WebRtcError):
    """Backend aiortc niedostępny (brak pakietu); komunikator
    działa dalej na dotychczasowych transportach."""


# ---------------------------------------------------------------------------
# Konfiguracja: wyłącznie od użytkownika, bez domyślnych serwerów
# ---------------------------------------------------------------------------

def _split_urls(value) -> tuple[str, ...]:
    """Normalizuje URL-e ICE: str (przecinki) albo sekwencja str."""
    if value is None:
        return ()
    if isinstance(value, str):
        parts = [p.strip() for p in value.split(",")]
    else:
        parts = [str(p).strip() for p in value]
    return tuple(p for p in parts if p)


def _check_urls(urls: tuple[str, ...], schemes: tuple[str, ...],
                what: str) -> None:
    for url in urls:
        if not url.lower().startswith(schemes):
            raise ValueError(
                f"Nieprawidłowy adres {what}: {url!r} "
                f"(oczekiwano {'/'.join(schemes)}...).")


@dataclass(frozen=True)
class WebRtcConfig:
    """Konfiguracja ICE/sygnalizacji podana przez użytkownika.

    Wszystkie pola domyślnie puste: pusta lista ICE (tylko
    kandydaci host, czyli LAN), żaden serwer sygnalizacyjny.
    signaling_url moduł tylko przechowuje — połączenie z własnym
    serwerem użytkownika obsługuje wywołujący, transport sam
    nigdzie się nie łączy.
    """

    stun_urls: tuple[str, ...] = ()
    turn_urls: tuple[str, ...] = ()
    turn_username: str | None = None
    turn_credential: str | None = None
    signaling_url: str | None = None

    def __post_init__(self) -> None:
        # frozen dataclass: normalizacja przez object.__setattr__.
        object.__setattr__(self, "stun_urls",
                           _split_urls(self.stun_urls))
        object.__setattr__(self, "turn_urls",
                           _split_urls(self.turn_urls))
        _check_urls(self.stun_urls, ("stun:", "stuns:"), "STUN")
        _check_urls(self.turn_urls, ("turn:", "turns:"), "TURN")
        if bool(self.turn_username) != bool(self.turn_credential):
            raise ValueError(
                "TURN wymaga jednocześnie użytkownika i hasła "
                "(COMMUNICATOR_TURN_USERNAME i "
                "COMMUNICATOR_TURN_CREDENTIAL) albo żadnego z nich.")
        if self.turn_username and not self.turn_urls:
            raise ValueError(
                "Podano dane logowania TURN bez adresu TURN "
                "(COMMUNICATOR_TURN_URL).")
        if self.signaling_url is not None:
            url = self.signaling_url.strip()
            if not url.lower().startswith(
                    ("ws://", "wss://", "http://", "https://")):
                raise ValueError(
                    f"Nieprawidłowy adres sygnalizacji: {url!r} "
                    "(oczekiwano ws://, wss://, http:// albo "
                    "https:// własnego serwera użytkownika).")
            object.__setattr__(self, "signaling_url", url or None)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None
                 ) -> "WebRtcConfig":
        """Konfiguracja ze zmiennych środowiskowych użytkownika.

        Brak zmiennych = pusta konfiguracja (żaden obcy serwer).
        Wiele adresów STUN/TURN rozdziel przecinkami.
        """
        source = os.environ if env is None else env

        def get(name: str) -> str | None:
            value = (source.get(name) or "").strip()
            return value or None

        return cls(
            stun_urls=_split_urls(get(ENV_STUN_URL)),
            turn_urls=_split_urls(get(ENV_TURN_URL)),
            turn_username=get(ENV_TURN_USERNAME),
            turn_credential=get(ENV_TURN_CREDENTIAL),
            signaling_url=get(ENV_SIGNALING_URL),
        )

    def ice_servers(self) -> list[dict]:
        """Lista serwerów ICE dla backendu (pusta = tylko host).

        Format słowników jak RTCIceServer: {"urls": [...]} oraz
        dla TURN dodatkowo "username"/"credential".
        """
        servers: list[dict] = []
        if self.stun_urls:
            servers.append({"urls": list(self.stun_urls)})
        if self.turn_urls:
            server: dict = {"urls": list(self.turn_urls)}
            if self.turn_username:
                server["username"] = self.turn_username
                server["credential"] = self.turn_credential
            servers.append(server)
        return servers


# ---------------------------------------------------------------------------
# Dostępność backendu aiortc (opcjonalna zależność)
# ---------------------------------------------------------------------------

def aiortc_available() -> bool:
    """True, gdy pakiet aiortc jest zainstalowany."""
    try:
        return importlib.util.find_spec("aiortc") is not None
    except (ImportError, ValueError):
        return False


def unavailable_reason() -> str | None:
    """Powód niedostępności backendu albo None, gdy dostępny."""
    if aiortc_available():
        return None
    return ("Brak pakietu aiortc: transport WebRTC niedostępny. "
            "Zainstaluj opcjonalne zależności z "
            "requirements-webrtc.txt, jeśli chcesz rozmów WebRTC; "
            "bez nich komunikator działa jak dotychczas "
            "(UDP/Tor/Redis).")


# ---------------------------------------------------------------------------
# Backend peer connection (prawdziwy aiortc albo fake w testach)
# ---------------------------------------------------------------------------

class PeerBackend(Protocol):
    """Synchroniczny interfejs backendu jednego peer connection.

    Fabryka backendu dostaje listę serwerów ICE z konfiguracji
    użytkownika (WebRtcConfig.ice_servers()) i zwraca obiekt
    z tymi metodami. Callbacki ustawia transport przez
    set_callbacks: on_audio_frame(pcm), on_text(str),
    on_ice_candidate(dict|None), on_state(str).
    """

    def set_callbacks(self, *, on_audio_frame, on_text,
                      on_ice_candidate, on_state) -> None:
        ...

    def create_offer(self) -> dict:
        """{"type": "offer", "sdp": str} po zebraniu ICE."""
        ...

    def create_answer(self) -> dict:
        """{"type": "answer", "sdp": str} po zebraniu ICE."""
        ...

    def set_remote_description(self, description: dict) -> None:
        ...

    def add_ice_candidate(self, candidate: dict | None) -> None:
        ...

    def send_audio_frame(self, pcm: bytes) -> None:
        ...

    def send_text(self, text: str) -> None:
        ...

    def close(self) -> None:
        ...


def _gate_allows(gate, peer_id: str) -> bool:
    """Bramka bool albo callable(peer_id); błąd bramki = odmowa."""
    try:
        if callable(gate):
            return bool(gate(peer_id))
        return bool(gate)
    except Exception:
        return False


def _validate_signal(message) -> dict:
    """Walidacja typów sygnału; ValueError dla źle zbudowanego.

    Zwraca znormalizowany słownik. Odrzucenie z powodu bramki
    (obcy/przed akceptacją/bez zgody) to osobna sprawa i kończy
    się False z handle_signal, nie wyjątkiem — obcy pakiet nie
    może wywalić sesji.
    """
    if not isinstance(message, dict):
        raise ValueError(
            f"Sygnał WebRTC musi być słownikiem JSON, nie "
            f"{type(message).__name__}.")
    kind = message.get("type")
    if kind not in SIGNAL_TYPES:
        raise ValueError(
            f"Nieznany typ sygnału WebRTC: {kind!r} "
            f"(dostępne: {', '.join(sorted(SIGNAL_TYPES))}).")
    for field_name in ("from", "to"):
        value = message.get(field_name)
        if value is not None and not isinstance(value, str):
            raise ValueError(
                f"Pole {field_name!r} sygnału WebRTC musi być "
                "tekstem.")
    if kind in (SIGNAL_OFFER, SIGNAL_ANSWER):
        sdp = message.get("sdp")
        if not isinstance(sdp, str) or not sdp.strip():
            raise ValueError(
                f"Sygnał {kind} wymaga niepustego pola 'sdp' "
                "(tekst).")
        return {"type": kind, "sdp": sdp,
                "from": message.get("from"),
                "to": message.get("to")}
    candidate = message.get("candidate")
    if candidate is not None:
        if not isinstance(candidate, dict):
            raise ValueError(
                "Pole 'candidate' sygnału ice musi być słownikiem "
                "albo None (koniec kandydatów).")
        text = candidate.get("candidate")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                "Kandydat ICE wymaga niepustego pola 'candidate' "
                "(tekst).")
        mid = candidate.get("sdpMid")
        if mid is not None and not isinstance(mid, str):
            raise ValueError("Pole 'sdpMid' kandydata ICE musi "
                             "być tekstem albo None.")
        index = candidate.get("sdpMLineIndex")
        if index is not None and (not isinstance(index, int)
                                  or isinstance(index, bool)):
            raise ValueError("Pole 'sdpMLineIndex' kandydata ICE "
                             "musi być liczbą całkowitą albo None.")
        candidate = {"candidate": text, "sdpMid": mid,
                     "sdpMLineIndex": index}
    return {"type": kind, "candidate": candidate,
            "from": message.get("from"), "to": message.get("to")}


class WebRtcTransport:
    """Transport WebRTC do jednego znajomego (1:1).

    Parametry bramkowe są celowo domyślnie zamknięte:
    can_connect=False i brak zgody oznaczają, że nic nie
    wychodzi ani nie jest przyjmowane, dopóki wywołujący nie
    podepnie prawdziwych sprawdzeń (friend+enabled+akceptacja
    oraz jawna komenda/token zgody).

    Metody wysyłki zwracają True/False (False = zablokowane
    bramką zgody/znajomego/akceptacji albo transport zamknięty),
    ValueError dla źle zbudowanych danych i WebRtcUnavailable,
    gdy backend aiortc jest niedostępny.
    """

    def __init__(self, peer_id: str, *,
                 send_signal: Callable[[dict], None],
                 can_connect=False,
                 audio_allowed=None,
                 on_audio_frame: Callable[[bytes], None] | None = None,
                 on_text: Callable[[str], None] | None = None,
                 on_state: Callable[[str], None] | None = None,
                 config: WebRtcConfig | None = None,
                 explicit_consent: bool = False,
                 consent_gate=None,
                 consent_token=None,
                 local_id: str | None = None,
                 peer_connection_factory:
                     Callable[[list[dict]], PeerBackend] | None = None,
                 ) -> None:
        if not isinstance(peer_id, str) or not peer_id:
            raise ValueError("peer_id musi być niepustym tekstem "
                             "(identyfikator znajomego z książki).")
        if not callable(send_signal):
            raise ValueError("send_signal musi być callbackiem "
                             "wysyłającym sygnał kanałem sesji.")
        self.peer_id = peer_id
        self.local_id = local_id
        self.config = config if config is not None else WebRtcConfig()
        self._send_signal = send_signal
        self._can_connect = can_connect
        self._audio_allowed = audio_allowed
        self._on_audio_frame = on_audio_frame
        self._on_text = on_text
        self._on_state = on_state
        self._factory = peer_connection_factory
        self._lock = threading.RLock()
        self._peer: PeerBackend | None = None
        self._closed = False
        self.last_error: str | None = None
        # Zgoda: flaga explicit (None = nieużywana, True/False =
        # ustawiona jawną komendą / wyłączeniem) i/lub token bramki.
        self._explicit_consent: bool | None = (
            True if explicit_consent else None)
        self._consent_gate = None
        self._consent_token = None
        if self._factory is None and not aiortc_available():
            self._state = STATE_UNAVAILABLE
        else:
            self._state = STATE_IDLE
        if consent_gate is not None:
            self.attach_consent_gate(consent_gate, consent_token)

    # -- stan i dostępność -------------------------------------------------

    @property
    def available(self) -> bool:
        """Czy backend da się uruchomić (aiortc albo wstrzyknięty)."""
        return self._factory is not None or aiortc_available()

    @property
    def unavailable_reason(self) -> str | None:
        if self.available:
            return None
        return unavailable_reason()

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def is_connected(self) -> bool:
        return self.state == STATE_CONNECTED

    def _set_state(self, state: str) -> None:
        with self._lock:
            if self._state == state:
                return
            self._state = state
            callback = self._on_state
        if callback is not None:
            try:
                callback(state)
            except Exception as exc:  # callback GUI nie może
                self.last_error = str(exc)  # wywalić transportu

    # -- zgoda nadawcy ------------------------------------------------------

    def set_explicit_consent(self, granted: bool) -> None:
        """Jawna zgoda z komendy użytkownika (zadzwon/odbierz).

        True włącza wysyłkę na tę rozmowę; False (zgoda wylacz /
        rozlacz) blokuje wysyłkę i zamyka transport.
        """
        if granted:
            with self._lock:
                self._explicit_consent = True
                self._closed = False
                if self._state == STATE_CLOSED:
                    self._state = (STATE_IDLE if self.available
                                   else STATE_UNAVAILABLE)
        else:
            with self._lock:
                self._explicit_consent = False
            self.close()

    def attach_consent_gate(self, gate, token=None) -> None:
        """Podpina bramkę sender_consent i token tej rozmowy.

        Token: gate.issue_explicit("webrtc", peer_id=peer_id).
        Rejestruje close() w gate.on_disable(...), więc komenda
        `zgoda wylacz` natychmiast zamyka transport. Token jest
        sprawdzany przy każdej wysyłce (consume=False) i
        unieważniany przy close().
        """
        with self._lock:
            self._consent_gate = gate
            self._consent_token = token
            if token is not None:
                self._closed = False
        on_disable = getattr(gate, "on_disable", None)
        if callable(on_disable):
            on_disable(self._on_consent_disabled)

    def _on_consent_disabled(self) -> None:
        """Callback bramki przy `zgoda wylacz`: stop i zamknięcie."""
        with self._lock:
            self._explicit_consent = False
        self.close()

    def _consent_allows(self) -> bool:
        """True tylko przy jawnej zgodzie na tę transmisję."""
        with self._lock:
            flag = self._explicit_consent
            gate = self._consent_gate
            token = self._consent_token
        if flag is False:
            return False
        if token is not None:
            authorize = getattr(gate, "authorize_explicit", None)
            if not callable(authorize):
                return False
            try:
                return bool(authorize(
                    token, "webrtc", peer_id=self.peer_id,
                    payload=None, consume=False))
            except Exception:
                return False
        return flag is True

    # -- bramki znajomego/akceptacji ---------------------------------------

    def _can_connect_now(self) -> bool:
        return _gate_allows(self._can_connect, self.peer_id)

    def _audio_allowed_now(self) -> bool:
        if self._audio_allowed is None:
            return self._can_connect_now()
        return _gate_allows(self._audio_allowed, self.peer_id)

    def _send_allowed(self, *, audio: bool = False) -> bool:
        with self._lock:
            if self._closed:
                return False
        if not self._consent_allows():
            return False
        if not self._can_connect_now():
            return False
        if audio and not self._audio_allowed_now():
            return False
        return True

    # -- backend ------------------------------------------------------------

    def _ensure_peer(self) -> PeerBackend:
        with self._lock:
            if self._peer is not None:
                return self._peer
            factory = self._factory or _make_aiortc_peer
            peer = factory(self.config.ice_servers())
            peer.set_callbacks(
                on_audio_frame=self._handle_remote_audio,
                on_text=self._handle_remote_text,
                on_ice_candidate=self._handle_local_ice,
                on_state=self._handle_backend_state)
            self._peer = peer
            self._closed = False
            return peer

    def _require_available(self) -> None:
        if not self.available:
            raise WebRtcUnavailable(self.unavailable_reason)

    def stats(self) -> dict:
        """Migawka RTCStats bez treści rozmowy."""
        with self._lock:
            peer, state = self._peer, self._state
        if peer is None:
            return {"state": state, "available": self.available}
        getter = getattr(peer, "get_stats", None)
        if not callable(getter):
            return {"state": state, "available": self.available, "metrics_available": False}
        try:
            return {"state": state, "available": self.available, "metrics_available": True, **getter()}
        except Exception as exc:
            return {"state": state, "available": self.available, "metrics_available": False, "error": str(exc)}

    # -- sygnalizacja wychodząca -------------------------------------------

    def _emit_signal(self, signal: dict) -> None:
        message = dict(signal)
        message["to"] = self.peer_id
        if self.local_id is not None:
            message["from"] = self.local_id
        self._send_signal(message)

    def start_offer(self) -> bool:
        """Tworzy offer i wysyła go znajomemu kanałem sesji.

        False, gdy bramka zgody/znajomego/akceptacji blokuje
        (nic wtedy nie wychodzi). WebRtcUnavailable bez aiortc.
        """
        self._require_available()
        if not self._send_allowed():
            return False
        peer = self._ensure_peer()
        self._set_state(STATE_CONNECTING)
        offer = peer.create_offer()
        # Bramka mogła się zamknąć w trakcie zbierania ICE.
        if not self._send_allowed():
            return False
        self._emit_signal({"type": SIGNAL_OFFER,
                           "sdp": offer["sdp"]})
        return True

    def _handle_local_ice(self, candidate: dict | None) -> None:
        """Kandydat ICE z backendu: wychodzi tylko przy zgodzie
        i akceptacji, wyłącznie do znajomego (send_signal)."""
        if not self._send_allowed():
            return
        try:
            self._emit_signal({"type": SIGNAL_ICE,
                               "candidate": candidate})
        except Exception as exc:
            self.last_error = str(exc)

    # -- sygnalizacja przychodząca ------------------------------------------

    def handle_signal(self, message) -> bool:
        """Przyjmuje sygnał offer/answer/ice od znajomego.

        True = obsłużony. False = odrzucony: obcy nadawca,
        przed akceptacją (can_connect False), bez zgody albo
        transport zamknięty — nic wtedy nie trafia do backendu
        i żadna odpowiedź nie wychodzi. ValueError dla źle
        zbudowanego sygnału (walidacja typów).
        """
        signal = _validate_signal(message)
        self._require_available()
        sender = signal.get("from")
        if sender is not None and sender != self.peer_id:
            return False
        recipient = signal.get("to")
        if (recipient is not None and self.local_id is not None
                and recipient != self.local_id):
            return False
        if not self._send_allowed():
            return False
        kind = signal["type"]
        with self._lock:
            peer = self._peer
        if kind == SIGNAL_OFFER:
            peer = self._ensure_peer()
            self._set_state(STATE_CONNECTING)
            peer.set_remote_description(
                {"type": SIGNAL_OFFER, "sdp": signal["sdp"]})
            answer = peer.create_answer()
            if not self._send_allowed():
                return False
            self._emit_signal({"type": SIGNAL_ANSWER,
                               "sdp": answer["sdp"]})
            return True
        if peer is None:
            # answer/ice bez rozpoczętej sesji: nie ma do czego
            # podpiąć, odrzuć zamiast tworzyć peer na ślepo.
            return False
        if kind == SIGNAL_ANSWER:
            peer.set_remote_description(
                {"type": SIGNAL_ANSWER, "sdp": signal["sdp"]})
            return True
        peer.add_ice_candidate(signal["candidate"])
        return True

    # -- audio i tekst -------------------------------------------------------

    def send_audio_frame(self, pcm) -> bool:
        """Wysyła ramkę PCM16 16 kHz mono. False = zablokowana
        bramką (zgoda/znajomy/akceptacja/kanał audio) albo brak
        rozpoczętej sesji; nic wtedy nie wychodzi."""
        if not isinstance(pcm, (bytes, bytearray, memoryview)):
            raise ValueError("Ramka audio musi być bajtami PCM16.")
        data = bytes(pcm)
        if not data or len(data) % SAMPLE_WIDTH:
            raise ValueError(
                "Ramka audio PCM16 musi mieć parzystą, niezerową "
                "liczbę bajtów.")
        self._require_available()
        if not self._send_allowed(audio=True):
            return False
        with self._lock:
            peer = self._peer
        if peer is None:
            return False
        peer.send_audio_frame(data)
        return True

    def send_text(self, text: str) -> bool:
        """Wysyła tekst kanałem danych (RTT/wiadomość w rozmowie).
        False = zablokowany bramką albo brak rozpoczętej sesji."""
        if not isinstance(text, str) or not text:
            raise ValueError("Tekst do wysyłki musi być niepustym "
                             "tekstem.")
        self._require_available()
        if not self._send_allowed():
            return False
        with self._lock:
            peer = self._peer
        if peer is None:
            return False
        peer.send_text(text)
        return True

    def _handle_remote_audio(self, pcm: bytes) -> None:
        """Ramka od peera: do odbiorcy tylko przy akceptacji,
        zgodzie i otwartym kanale audio; inaczej porzucona."""
        if not self._send_allowed(audio=True):
            return
        if self._on_audio_frame is not None:
            try:
                self._on_audio_frame(bytes(pcm))
            except Exception as exc:
                self.last_error = str(exc)

    def _handle_remote_text(self, text: str) -> None:
        if not self._send_allowed():
            return
        if self._on_text is not None:
            try:
                self._on_text(str(text))
            except Exception as exc:
                self.last_error = str(exc)

    def _handle_backend_state(self, state: str) -> None:
        mapping = {
            "connected": STATE_CONNECTED,
            "connecting": STATE_CONNECTING,
            "new": STATE_CONNECTING,
            "disconnected": STATE_CONNECTING,
            "failed": STATE_FAILED,
            "closed": STATE_CLOSED,
        }
        mapped = mapping.get(str(state), str(state))
        with self._lock:
            if self._closed and mapped != STATE_CLOSED:
                return
        self._set_state(mapped)

    # -- zamknięcie -----------------------------------------------------------

    def close(self) -> None:
        """Zamyka peer connection i kończy zgodę na tę rozmowę.

        Idempotentne. Po close() wysyłki zwracają False, dopóki
        wywołujący nie da nowej jawnej zgody (komenda/token);
        samo `zgoda wlacz` transportu nie wznawia.
        """
        with self._lock:
            peer = self._peer
            self._peer = None
            self._closed = True
            gate, token = self._consent_gate, self._consent_token
            self._consent_token = None
            if self._explicit_consent:
                self._explicit_consent = False
        if peer is not None:
            try:
                peer.close()
            except Exception as exc:
                self.last_error = str(exc)
        if gate is not None and token is not None:
            revoke = getattr(gate, "revoke", None)
            if callable(revoke):
                try:
                    revoke(token)
                except Exception:
                    pass
        self._set_state(STATE_CLOSED if self.available
                        else STATE_UNAVAILABLE)


# ---------------------------------------------------------------------------
# Prawdziwy backend aiortc (import tylko przy użyciu)
# ---------------------------------------------------------------------------

def _make_aiortc_peer(ice_servers: list[dict]) -> PeerBackend:
    """Fabryka backendu aiortc; import dopiero tutaj, więc bez
    pakietu moduł działa jako niedostępny z jasnym powodem."""
    try:
        import aiortc  # noqa: F401
    except ImportError as exc:
        raise WebRtcUnavailable(
            f"{unavailable_reason()} (import: {exc})") from exc
    return _AiortcPeer(ice_servers)


class _AiortcPeer:
    """Adapter RTCPeerConnection do synchronicznego interfejsu.

    aiortc jest asyncio; adapter trzyma własną pętlę w wątku
    demona, a metody synchroniczne czekają na korutyny z limitem
    czasu. ICE: tylko serwery z konfiguracji użytkownika (pusta
    lista = wyłącznie kandydaci host). aiortc zbiera kandydatów
    do SDP przed setLocalDescription (non-trickle), więc
    offer/answer niosą kandydatów; osobne sygnały ice też są
    przyjmowane (addIceCandidate).
    """

    _TIMEOUT = 30.0  # zbieranie ICE z TURN użytkownika może trwać

    def __init__(self, ice_servers: list[dict]) -> None:
        import asyncio
        import collections

        from aiortc import (RTCConfiguration, RTCIceServer,
                            RTCPeerConnection)
        from aiortc.mediastreams import MediaStreamTrack

        self._asyncio = asyncio
        self._callbacks: dict = {}
        self._channel = None
        self._pending_text: list[str] = []
        self._receive_tasks: set = set()
        self._closed = False
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop, name="webrtc-aiortc",
            daemon=True)
        self._thread.start()

        audio_queue: collections.deque = collections.deque()
        audio_lock = threading.Lock()

        class PcmAudioTrack(MediaStreamTrack):
            """Ścieżka audio PCM16 16 kHz mono z kolejki ramek.

            Bez ramek wysyła ciszę w tempie 20 ms, żeby RTP nie
            stawał; kolejka ograniczona (najstarsze ramki lecą),
            żeby opóźnienie nie rosło bez końca.
            """

            kind = "audio"

            def __init__(self) -> None:
                super().__init__()
                self._pts = 0
                self._next_time: float | None = None

            def push(self, pcm: bytes) -> None:
                with audio_lock:
                    audio_queue.append(pcm)
                    while len(audio_queue) > 100:
                        audio_queue.popleft()

            async def recv(self):
                import av

                with audio_lock:
                    pcm = (audio_queue.popleft() if audio_queue
                           else b"\x00\x00" * (SAMPLE_RATE // 50))
                samples = len(pcm) // SAMPLE_WIDTH
                frame = av.AudioFrame(format="s16", layout="mono",
                                      samples=samples)
                frame.sample_rate = SAMPLE_RATE
                frame.pts = self._pts
                frame.time_base = _fraction(1, SAMPLE_RATE)
                frame.planes[0].update(pcm)
                self._pts += samples
                # Tempo rzeczywiste: jedna ramka na jej czas trwania.
                now = self._loop_time()
                duration = samples / SAMPLE_RATE
                if self._next_time is None or self._next_time < now:
                    self._next_time = now + duration
                else:
                    await asyncio.sleep(self._next_time - now)
                    self._next_time += duration
                return frame

            @staticmethod
            def _loop_time() -> float:
                return asyncio.get_event_loop().time()

        self._track = PcmAudioTrack()

        async def build() -> RTCPeerConnection:
            servers = [RTCIceServer(
                urls=server["urls"],
                username=server.get("username"),
                credential=server.get("credential"))
                for server in ice_servers]
            pc = RTCPeerConnection(
                RTCConfiguration(iceServers=servers))
            pc.addTrack(self._track)
            self._register_events(pc)
            return pc

        self._pc = self._run(build())

    # -- pętla asyncio -------------------------------------------------------

    def _run_loop(self) -> None:
        self._asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _run(self, coroutine, timeout: float | None = None):
        future = self._asyncio.run_coroutine_threadsafe(
            coroutine, self._loop)
        return future.result(timeout or self._TIMEOUT)

    # -- zdarzenia aiortc ------------------------------------------------------

    def _register_events(self, pc) -> None:
        @pc.on("connectionstatechange")
        async def _on_connection_state() -> None:
            callback = self._callbacks.get("on_state")
            if callback is not None:
                callback(pc.connectionState)

        @pc.on("datachannel")
        def _on_datachannel(channel) -> None:
            self._adopt_channel(channel)

        @pc.on("track")
        def _on_track(track) -> None:
            if track.kind == "audio":
                task = self._loop.create_task(
                    self._receive_audio(track))
                self._receive_tasks.add(task)
                task.add_done_callback(self._receive_tasks.discard)

        # aiortc zwykle nie trickluje (kandydaci są w SDP), ale
        # gdyby backend zgłosił kandydata, przekaż go transportowi.
        try:
            @pc.on("icecandidate")
            def _on_ice_candidate(candidate) -> None:
                callback = self._callbacks.get("on_ice_candidate")
                if callback is None:
                    return
                if candidate is None:
                    callback(None)
                    return
                from aiortc.sdp import candidate_to_sdp
                callback({
                    "candidate": "candidate:"
                                 + candidate_to_sdp(candidate),
                    "sdpMid": getattr(candidate, "sdpMid", None),
                    "sdpMLineIndex": getattr(
                        candidate, "sdpMLineIndex", None),
                })
        except Exception:
            pass

    def _adopt_channel(self, channel) -> None:
        self._channel = channel

        @channel.on("open")
        def _on_open() -> None:
            pending, self._pending_text = self._pending_text, []
            for text in pending:
                channel.send(text)

        @channel.on("message")
        def _on_message(message) -> None:
            callback = self._callbacks.get("on_text")
            if callback is None:
                return
            if isinstance(message, bytes):
                message = message.decode("utf-8", "replace")
            callback(str(message))

        if channel.readyState == "open":
            _on_open()

    async def _receive_audio(self, track) -> None:
        """Audio zdalne -> PCM16 16 kHz mono dla odbiorcy."""
        from av.audio.resampler import AudioResampler
        from aiortc.mediastreams import MediaStreamError

        resampler = AudioResampler(format="s16", layout="mono",
                                   rate=SAMPLE_RATE)
        try:
            while not self._closed:
                frame = await track.recv()
                for out in resampler.resample(frame):
                    # Bufor płaszczyzny może mieć padding; bierz
                    # dokładnie samples * 2 bajty (mono s16).
                    pcm = bytes(out.planes[0])[
                        :out.samples * SAMPLE_WIDTH]
                    callback = self._callbacks.get("on_audio_frame")
                    if pcm and callback is not None:
                        callback(pcm)
        except (MediaStreamError, self._asyncio.CancelledError):
            return
        except Exception:
            return

    # -- interfejs PeerBackend -------------------------------------------------

    def set_callbacks(self, *, on_audio_frame, on_text,
                      on_ice_candidate, on_state) -> None:
        self._callbacks = {
            "on_audio_frame": on_audio_frame,
            "on_text": on_text,
            "on_ice_candidate": on_ice_candidate,
            "on_state": on_state,
        }

    def create_offer(self) -> dict:
        async def _offer() -> dict:
            if self._channel is None:
                self._adopt_channel(
                    self._pc.createDataChannel("text"))
            offer = await self._pc.createOffer()
            await self._pc.setLocalDescription(offer)
            local = self._pc.localDescription
            return {"type": local.type, "sdp": local.sdp}

        return self._run(_offer())

    def create_answer(self) -> dict:
        async def _answer() -> dict:
            answer = await self._pc.createAnswer()
            await self._pc.setLocalDescription(answer)
            local = self._pc.localDescription
            return {"type": local.type, "sdp": local.sdp}

        return self._run(_answer())

    def set_remote_description(self, description: dict) -> None:
        from aiortc import RTCSessionDescription

        async def _set() -> None:
            await self._pc.setRemoteDescription(
                RTCSessionDescription(sdp=description["sdp"],
                                      type=description["type"]))

        self._run(_set())

    def add_ice_candidate(self, candidate: dict | None) -> None:
        if candidate is None:
            return
        from aiortc.sdp import candidate_from_sdp

        text = candidate["candidate"]
        if text.startswith("candidate:"):
            text = text[len("candidate:"):]
        parsed = candidate_from_sdp(text)
        parsed.sdpMid = candidate.get("sdpMid")
        parsed.sdpMLineIndex = candidate.get("sdpMLineIndex")

        async def _add() -> None:
            await self._pc.addIceCandidate(parsed)

        self._run(_add())

    def send_audio_frame(self, pcm: bytes) -> None:
        self._track.push(pcm)

    def get_stats(self) -> dict:
        """Raport RTCStats; bitrate liczone z kolejnych próbek."""
        async def collect():
            report = await self._pc.getStats()
            items = list(report.values())
            by_id = {getattr(x, "id", ""): x for x in items}
            inbound = next((x for x in items if getattr(x, "type", "") == "inbound-rtp" and getattr(x, "kind", getattr(x, "mediaType", "")) == "audio"), None)
            outbound = next((x for x in items if getattr(x, "type", "") == "outbound-rtp" and getattr(x, "kind", getattr(x, "mediaType", "")) == "audio"), None)
            pair = next((x for x in items if getattr(x, "type", "") == "candidate-pair" and (getattr(x, "selected", False) or (getattr(x, "nominated", False) and getattr(x, "state", "") == "succeeded"))), None)
            local = by_id.get(getattr(pair, "localCandidateId", ""))
            remote = by_id.get(getattr(pair, "remoteCandidateId", ""))
            codecs = {getattr(x, "id", ""): getattr(x, "mimeType", None) for x in items if getattr(x, "type", "") == "codec"}
            codec = codecs.get(getattr(inbound, "codecId", "")) or codecs.get(getattr(outbound, "codecId", ""))
            import time
            now = time.monotonic()
            sent, received = getattr(outbound, "bytesSent", None), getattr(inbound, "bytesReceived", None)
            old = getattr(self, "_stats_previous", None)
            tx = rx = None
            if old and now > old[0]:
                if sent is not None and old[1] is not None: tx = max(0, (sent-old[1])*8/(now-old[0]))
                if received is not None and old[2] is not None: rx = max(0, (received-old[2])*8/(now-old[0]))
            self._stats_previous = (now, sent, received)
            dtls = []
            for transceiver in self._pc.getTransceivers():
                transport = getattr(getattr(transceiver, "sender", None), "transport", None)
                transport = getattr(transport, "transport", transport)
                state = getattr(transport, "state", None)
                if state and state not in dtls: dtls.append(state)
            relay = getattr(local, "candidateType", "") == "relay" or getattr(remote, "candidateType", "") == "relay"
            return {"ice_state": self._pc.iceConnectionState,
                    "dtls_state": ", ".join(dtls) if dtls else "unknown",
                    "rtt_ms": round(pair.currentRoundTripTime*1000,1) if pair is not None and getattr(pair,"currentRoundTripTime",None) is not None else None,
                    "jitter_ms": round(inbound.jitter*1000,1) if inbound is not None and getattr(inbound,"jitter",None) is not None else None,
                    "packets_lost": getattr(inbound,"packetsLost",None),
                    "packets_received": getattr(inbound,"packetsReceived",None),
                    "packets_sent": getattr(outbound,"packetsSent",None),
                    "codec": codec, "bitrate_in_bps": round(rx) if rx is not None else None,
                    "bitrate_out_bps": round(tx) if tx is not None else None,
                    "route": "TURN" if relay else ("P2P" if pair is not None else None)}
        return self._run(collect(), timeout=5.0)

    def send_text(self, text: str) -> None:
        def _send() -> None:
            channel = self._channel
            if channel is not None and channel.readyState == "open":
                channel.send(text)
            else:
                # Kanał jeszcze się otwiera: wyślij po "open".
                self._pending_text.append(text)

        self._loop.call_soon_threadsafe(_send)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True

        async def _shutdown() -> None:
            for task in list(self._receive_tasks):
                task.cancel()
            if self._receive_tasks:
                await self._asyncio.gather(
                    *self._receive_tasks, return_exceptions=True)
            await self._pc.close()

        try:
            self._run(_shutdown(), timeout=5.0)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=5.0)


def _fraction(numerator: int, denominator: int):
    from fractions import Fraction

    return Fraction(numerator, denominator)


__all__ = [
    "ENV_STUN_URL", "ENV_TURN_URL", "ENV_TURN_USERNAME",
    "ENV_TURN_CREDENTIAL", "ENV_SIGNALING_URL",
    "SAMPLE_RATE", "CHANNELS", "SAMPLE_WIDTH",
    "SIGNAL_OFFER", "SIGNAL_ANSWER", "SIGNAL_ICE", "SIGNAL_TYPES",
    "STATE_IDLE", "STATE_CONNECTING", "STATE_CONNECTED",
    "STATE_CLOSED", "STATE_FAILED", "STATE_UNAVAILABLE",
    "WebRtcError", "WebRtcUnavailable", "WebRtcConfig",
    "WebRtcTransport", "PeerBackend",
    "aiortc_available", "unavailable_reason",
]
