"""Offline Protocol 0.35: ulotny heartbeat lokalizacji, bez kolejki.

Heartbeat pozycji jest wysyłany raz, po żywym łączu bezpośrednim
(Bluetooth LE albo Wi-Fi Direct), z flagą ``ephemeral: true``:
bez outboxa, bez ponawiania i bez kopii u relaya. Bez żywego łącza
wysyłka po prostu się nie udaje i nic nie czeka w kolejce, więc stara
pozycja nigdy nie zalega za nowszą.

Zasady komunikatora obowiązują w pełni: pozycję udostępnia tylko sam
właściciel lokalnego systemu, za jego zgodą (bramka zgody nadawcy,
kategoria location, albo jednorazowy token na dokładnie tę pozycję
i odbiorcę), i tylko znajomemu z książki adresowej;
odbiorca przyjmuje heartbeat tylko od znajomego i nie zapisuje go
(ulotny: po ocenie alertu Przypała pozycja jest zapominana).
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass

PROTOCOL_VERSION = "0.35"
HEARTBEAT_TTL_SECONDS = 30.0


class LinkUnavailable(RuntimeError):
    """Brak żywego łącza bezpośredniego: wysyłka nieudana, bez kolejki."""


@dataclass(frozen=True)
class Position:
    lat: float
    lon: float

    def __post_init__(self) -> None:
        if not -90.0 <= self.lat <= 90.0:
            raise ValueError(f"Szerokość geograficzna poza zakresem: {self.lat}")
        if not -180.0 <= self.lon <= 180.0:
            raise ValueError(f"Długość geograficzna poza zakresem: {self.lon}")


def distance_m(a: Position, b: Position) -> float:
    """Odległość haversine w metrach."""
    radius = 6_371_000.0
    phi1, phi2 = math.radians(a.lat), math.radians(b.lat)
    dphi = math.radians(b.lat - a.lat)
    dlambda = math.radians(b.lon - a.lon)
    h = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
    return 2 * radius * math.asin(math.sqrt(h))


def bearing_deg(a: Position, b: Position) -> float:
    """Kierunek z a do b w stopniach (0 = północ, zgodnie z zegarem)."""
    phi1, phi2 = math.radians(a.lat), math.radians(b.lat)
    dlambda = math.radians(b.lon - a.lon)
    y = math.sin(dlambda) * math.cos(phi2)
    x = (math.cos(phi1) * math.sin(phi2)
         - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda))
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def stereo_pan(bearing: float, heading_deg: float = 0.0) -> float:
    """Panorama stereo -1..1 dla kierunku nadejścia względem kursu."""
    relative = math.radians((bearing - heading_deg + 540.0) % 360.0 - 180.0)
    return max(-1.0, min(1.0, math.sin(relative)))


@dataclass(frozen=True)
class EphemeralHeartbeat:
    sender_id: str
    position: Position
    sent_at: float
    ephemeral: bool = True
    protocol: str = PROTOCOL_VERSION

    def to_bytes(self) -> bytes:
        return json.dumps({
            "protocol": self.protocol,
            "type": "location_heartbeat",
            "ephemeral": True,
            "from": self.sender_id,
            "lat": self.position.lat,
            "lon": self.position.lon,
            "sent_at": self.sent_at,
        }, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "EphemeralHeartbeat":
        payload = json.loads(data.decode("utf-8"))
        if payload.get("type") != "location_heartbeat" \
                or payload.get("ephemeral") is not True:
            raise ValueError("To nie jest ulotny heartbeat lokalizacji "
                             "Offline Protocol 0.35.")
        return cls(
            sender_id=str(payload["from"]).lower(),
            position=Position(float(payload["lat"]), float(payload["lon"])),
            sent_at=float(payload["sent_at"]),
            ephemeral=True,
            protocol=str(payload.get("protocol", PROTOCOL_VERSION)),
        )

    def is_fresh(self, *, now: float | None = None,
                 ttl_seconds: float = HEARTBEAT_TTL_SECONDS) -> bool:
        age = (time.time() if now is None else now) - self.sent_at
        return 0.0 <= age <= ttl_seconds


class DirectLink:
    """Żywe łącze bezpośrednie do jednego odbiorcy.

    ``send`` ma wykonać dokładnie jedną próbę wysyłki i zgłosić
    LinkUnavailable, gdy łącza nie ma. Żadnej kolejki ani ponawiania:
    to jest istota Offline Protocol 0.35.
    """

    kind = "direct"

    def __init__(self, send_bytes=None) -> None:
        self._send_bytes = send_bytes
        self.attempts = 0

    @property
    def live(self) -> bool:
        return self._send_bytes is not None

    def send(self, data: bytes) -> None:
        self.attempts += 1
        if self._send_bytes is None:
            raise LinkUnavailable(
                f"Brak żywego łącza {self.kind}: heartbeat nie wysłany "
                "i nie czeka w kolejce.")
        self._send_bytes(data)


class BluetoothLELink(DirectLink):
    """Łącze Bluetooth LE; backend (np. bleak) wstrzykiwany z zewnątrz."""

    kind = "bluetooth-le"


class WifiDirectLink(DirectLink):
    """Łącze Wi-Fi Direct; backend wstrzykiwany z zewnątrz."""

    kind = "wifi-direct"


def send_heartbeat_once(address_book, peer_id: str, position: Position,
                        link: DirectLink, *, consent,
                        consent_token=None,
                        now: float | None = None) -> EphemeralHeartbeat:
    """Wysyła heartbeat pozycji raz, tylko do znajomego i za zgodą.

    consent: True (jawna zgoda na tę jedną wysyłkę, zgodność
    wsteczna) albo bramka SenderConsentGate — wtedy albo kategoria
    location jest włączona (zgoda wlacz; domyślnie wyłączona),
    albo consent_token to jednorazowy token bramki na dokładnie
    tę pozycję i odbiorcę. Bez zgody
    albo do nie-znajomego: odmowa przed wysyłką. Bez żywego łącza:
    LinkUnavailable po dokładnie jednej próbie, nic w kolejce.
    """
    if consent is not True:
        from sender_consent import (
            CATEGORY_LOCATION, SenderConsentGate)
        if isinstance(consent, SenderConsentGate):
            if consent_token is not None:
                consent.require_explicit(
                    consent_token, "location", peer_id=peer_id,
                    payload=(position.lat, position.lon))
            else:
                consent.require_automatic(CATEGORY_LOCATION)
        else:
            raise PermissionError(
                "Pozycji nie udostępniono: brak zgody użytkownika.")
    address_book.require_friend(peer_id)
    heartbeat = EphemeralHeartbeat(
        sender_id=address_book.self_user.id,
        position=position,
        sent_at=time.time() if now is None else now)
    link.send(heartbeat.to_bytes())
    return heartbeat


@dataclass(frozen=True)
class PrzypalAlert:
    """Ocena alertu Przypała z ulotnego heartbeata (pozycja niezapisana)."""

    user_id: str
    distance_m: float
    bearing_deg: float
    pan: float
    volume: float          # 0..1, rośnie przy zbliżaniu
    barking: bool          # czy psy mają szczekać


def receive_heartbeat(address_book, data: bytes, *,
                      my_position: Position,
                      heading_deg: float = 0.0,
                      dnd: bool = False,
                      dogs_muted: bool = False,
                      now: float | None = None) -> PrzypalAlert | None:
    """Przyjmuje heartbeat tylko od znajomego; zwraca alert Przypała.

    Pozycja nadawcy nie jest nigdzie zapisywana (ulotna). Psy szczekają
    tylko dla użytkownika oznaczonego flagą psów w tej książce, od jego
    dystansu powiadomienia do 0 m, głośniej przy zbliżaniu, z kierunku
    nadejścia; wyciszenie działa zawsze, DND tylko ścisza.
    """
    heartbeat = EphemeralHeartbeat.from_bytes(data)
    if not heartbeat.is_fresh(now=now):
        return None
    user = address_book.get(heartbeat.sender_id)
    if user is None or not address_book.can_connect(user.id):
        return None
    dist = distance_m(my_position, heartbeat.position)
    bearing = bearing_deg(my_position, heartbeat.position)
    barking = bool(user.dog_flag and not dogs_muted
                   and dist <= user.alert_distance_m)
    volume = 0.0
    if barking:
        volume = max(0.05, 1.0 - dist / user.alert_distance_m)
        if dnd:
            volume *= 0.35
    return PrzypalAlert(
        user_id=user.id, distance_m=dist, bearing_deg=bearing,
        pan=stereo_pan(bearing, heading_deg), volume=volume,
        barking=barking)
