#!/usr/bin/env python3
"""
Przypał — powiadomienia o zbliżaniu się użytkowników z książki adresowej.

Zasady:
- Każdy użytkownik może oznaczyć flagą psów ("dog_flag") dowolnego
  użytkownika w swojej książce adresowej, niezależnie od relacji.
- Głos szczekających psów jest ciągle słyszalny po przekroczeniu
  dystansu powiadomienia (np. 250 m) aż do 0 m; im bliżej, tym głośniej.
- Dźwięk jest odtwarzany z kierunku, z którego nadchodzi ta osoba
  (stereo: lewo/prawo względem ustawienia odbiorcy).
- Głos psów ignoruje regułę "nie przeszkadzać" tak jak dzwoneczek
  połączenia: w trybie DND nadal jest słyszalny (ciszej).
- W każdej chwili można wyciszyć głos psów (komenda "wycisz psy").

Przykład: Armani siedzi w domu. Michał mieszka 300 m od niego.
Dystans powiadomienia: 250 m. Od 250 m do 0 m Armani ciągle słyszy
szczekanie psów z kierunku, z którego nadchodzi Michał.

Ważne ograniczenie: położenie użytkownika jest znane tylko wtedy, gdy
sam je udostępnia (np. aplikacja z GPS za jego zgodą). Nie istnieje
usługa satelitarna śledząca ludzi bez ich urządzenia i zgody.
"""

from __future__ import annotations

import json
import math
import random
import struct
import wave
from dataclasses import dataclass, field
from pathlib import Path

EARTH_RADIUS_M = 6_371_000.0
SOUND_BARKING_DOGS = "barking_dogs"
# Prawdziwe nagranie szczekania (Wikimedia Commons, Amada44, CC BY-SA 3.0;
# szczegóły w CREDITS.md). Gdy pliku brakuje, działa syntezator zapasowy.
REAL_BARK_SAMPLE = Path(__file__).with_name("barking_dogs_real.wav")


@dataclass(frozen=True)
class Location:
    latitude: float
    longitude: float

    def offset(self, *, east_m: float = 0.0, north_m: float = 0.0) -> "Location":
        """Nowa lokalizacja przesunięta o metry na wschód/północ."""
        lat = self.latitude + math.degrees(north_m / EARTH_RADIUS_M)
        lon = self.longitude + math.degrees(
            east_m / (EARTH_RADIUS_M * math.cos(math.radians(self.latitude))))
        return Location(lat, lon)


def distance_m(a: Location, b: Location) -> float:
    """Odległość w metrach między dwoma punktami GPS (haversine)."""
    phi1, phi2 = math.radians(a.latitude), math.radians(b.latitude)
    dphi = math.radians(b.latitude - a.latitude)
    dlambda = math.radians(b.longitude - a.longitude)
    h = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def bearing_deg(a: Location, b: Location) -> float:
    """Azymut z punktu a do b: 0 = północ, 90 = wschód, 180 = południe."""
    phi1, phi2 = math.radians(a.latitude), math.radians(b.latitude)
    dlambda = math.radians(b.longitude - a.longitude)
    x = math.sin(dlambda) * math.cos(phi2)
    y = (math.cos(phi1) * math.sin(phi2)
         - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda))
    return (math.degrees(math.atan2(x, y)) + 360) % 360


_COMPASS_PL = ("północ", "północny wschód", "wschód", "południowy wschód",
               "południe", "południowy zachód", "zachód", "północny zachód")


def compass_pl(bearing: float) -> str:
    return _COMPASS_PL[int((bearing + 22.5) // 45) % 8]


def stereo_pan(bearing: float, heading_deg: float = 0.0) -> float:
    """
    Panorama stereo dźwięku: -1 = z lewej, 0 = z przodu/tyłu, +1 = z prawej.
    heading_deg to kierunek, w który zwrócona jest osoba odbierająca
    (0 = północ).
    """
    return math.sin(math.radians(bearing - heading_deg))


@dataclass
class TrackedUser:
    """Użytkownik z książki adresowej poprzedniego projektu."""

    id: str
    display_name: str
    relation: str = "acquaintance"      # friend / acquaintance / blocked
    dog_flag: bool = False              # flaga psów: dowolny użytkownik
    alert_distance_m: float | None = None   # np. 250
    alert_sound: str = SOUND_BARKING_DOGS   # np. szczekanie psów
    dogs_muted: bool = False            # wyciszenie psów dla tego użytkownika
    location_sharing_consent: bool = False  # położenie tylko za zgodą
    location: Location | None = None


@dataclass(frozen=True)
class ProximityAlert:
    user_id: str
    display_name: str
    distance_m: float
    bearing_deg: float
    direction_pl: str
    stereo_pan: float
    sound: str
    volume: float = 1.0        # 0..1, rośnie od dystansu granicznego do 0 m
    muted: bool = False        # wyciszony przez odbiorcę
    dnd: bool = False          # tryb "nie przeszkadzać" (psy go ignorują)

    @property
    def audible(self) -> bool:
        return not self.muted and self.volume > 0

    @property
    def message(self) -> str:
        side = ("z prawej" if self.stereo_pan > 0.3
                else "z lewej" if self.stereo_pan < -0.3 else "z przodu")
        state = "wyciszone" if self.muted else f"głośność {self.volume:.0%}"
        return (f"{self.display_name} jest {self.distance_m:.0f} m od Ciebie. "
                f"Kierunek: {self.direction_pl} ({side}). "
                f"Szczekanie psów: {state}.")


@dataclass
class ProximityMonitor:
    """
    Monitor zbliżania się użytkowników do osoby odbierającej.

    Każdy użytkownik może oznaczyć flagą psów dowolnego użytkownika
    w swojej książce. Dla oznaczonego użytkownika głos szczekających
    psów jest ciągle słyszalny od przekroczenia dystansu powiadomienia
    (np. 250 m) aż do 0 m, coraz głośniej im bliżej. Psy ignorują
    tryb "nie przeszkadzać" (jak dzwoneczek połączenia): w DND są
    słyszalne ciszej, ale nie milkną. W każdej chwili można je
    wyciszyć komendą "wycisz psy".
    """

    receiver_location: Location
    heading_deg: float = 0.0
    dnd: bool = False               # "nie przeszkadzać" — psy go ignorują
    dogs_muted: bool = False        # globalne wyciszenie psów
    users: dict[str, TrackedUser] = field(default_factory=dict)

    def add_user(self, user: TrackedUser) -> None:
        self.users[user.id] = user

    def set_dog_flag(self, user_id: str, enabled: bool = True,
                     alert_distance_m: float | None = None) -> TrackedUser:
        """Oznacza/zdejmuje flagę psów dowolnemu użytkownikowi z książki."""
        user = self.users[user_id]
        user.dog_flag = enabled
        if alert_distance_m is not None:
            user.alert_distance_m = alert_distance_m
        return user

    def mute_dogs(self, user_id: str | None = None) -> None:
        """Wycisza głos psów: dla jednego użytkownika albo globalnie."""
        if user_id is None:
            self.dogs_muted = True
        else:
            self.users[user_id].dogs_muted = True

    def unmute_dogs(self, user_id: str | None = None) -> None:
        if user_id is None:
            self.dogs_muted = False
        else:
            self.users[user_id].dogs_muted = False

    def update_location(self, user_id: str,
                        location: Location) -> ProximityAlert | None:
        user = self.users[user_id]
        user.location = location
        if not user.dog_flag or user.alert_distance_m is None:
            return None
        if not user.location_sharing_consent:
            return None  # bez zgody nie znamy położenia
        dist = distance_m(self.receiver_location, location)
        if dist > user.alert_distance_m:
            return None
        # Ciągle słyszalne od dystansu granicznego do 0 m, coraz głośniej.
        closeness = 1.0 - dist / user.alert_distance_m
        volume = 0.3 + 0.7 * closeness
        if self.dnd:
            volume *= 0.35  # jak dzwoneczek: ciszej, ale słyszalnie
        bearing = bearing_deg(self.receiver_location, location)
        return ProximityAlert(
            user_id=user.id,
            display_name=user.display_name,
            distance_m=dist,
            bearing_deg=bearing,
            direction_pl=compass_pl(bearing),
            stereo_pan=stereo_pan(bearing, self.heading_deg),
            sound=user.alert_sound,
            volume=volume,
            muted=self.dogs_muted or user.dogs_muted,
            dnd=self.dnd,
        )

    @classmethod
    def from_config(cls, path: str | Path) -> "ProximityMonitor":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        receiver = data["receiver"]
        monitor = cls(
            receiver_location=Location(receiver["latitude"],
                                       receiver["longitude"]),
            heading_deg=receiver.get("heading_deg", 0.0),
        )
        for entry in data.get("users", []):
            monitor.add_user(TrackedUser(
                id=entry["id"],
                display_name=entry.get("display_name", entry["id"]),
                relation=entry.get("relation", "acquaintance"),
                dog_flag=entry.get(
                    "dog_flag",
                    entry.get("relation") == "blocked"
                    and entry.get("alert_distance_m") is not None),
                alert_distance_m=entry.get("alert_distance_m"),
                alert_sound=entry.get("alert_sound", SOUND_BARKING_DOGS),
                location_sharing_consent=entry.get(
                    "location_sharing_consent", False),
            ))
        return monitor


def render_barking_dogs_wav(path: str | Path, *, pan: float = 0.0,
                            volume: float = 1.0,
                            sample: str | Path = REAL_BARK_SAMPLE) -> Path:
    """
    Prawdziwe nagranie szczekających psów jako stereo WAV, z panoramą
    kierunku (pan -1..1) i głośnością zależną od dystansu.
    """
    sample = Path(sample)
    with wave.open(str(sample), "rb") as src:
        channels = src.getnchannels()
        width = src.getsampwidth()
        rate = src.getframerate()
        raw = src.readframes(src.getnframes())
    if width != 2:
        raise ValueError(f"próbka szczekania musi być 16-bit, jest {width * 8}-bit")
    values = struct.unpack(f"<{len(raw) // 2}h", raw)
    mono = [sum(values[i:i + channels]) / channels
            for i in range(0, len(values), channels)]
    pan = max(-1.0, min(1.0, pan))
    left_gain = math.sqrt((1 - pan) / 2) * volume
    right_gain = math.sqrt((1 + pan) / 2) * volume
    frames = b"".join(
        struct.pack("<hh",
                    max(-32768, min(32767, int(s * left_gain))),
                    max(-32768, min(32767, int(s * right_gain))))
        for s in mono)
    path = Path(path)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(frames)
    return path


def synthesize_barking_dogs_wav(path: str | Path, *, pan: float = 0.0,
                                volume: float = 1.0,
                                sample_rate: int = 16_000,
                                barks: int = 3) -> Path:
    """
    Dźwięk alertu psów: prawdziwe nagranie, gdy próbka jest na miejscu;
    syntezator tylko jako zapas, gdy pliku brakuje.
    """
    if REAL_BARK_SAMPLE.exists():
        return render_barking_dogs_wav(path, pan=pan, volume=volume)
    return _synthesize_barking_dogs_wav(
        path, pan=pan, volume=volume, sample_rate=sample_rate, barks=barks)


def _synthesize_barking_dogs_wav(path: str | Path, *, pan: float = 0.0,
                                 volume: float = 1.0,
                                 sample_rate: int = 16_000,
                                 barks: int = 3) -> Path:
    """Zapasowe syntetyczne szczekanie, gdy brakuje prawdziwej próbki."""
    rng = random.Random(42)
    frames: list[tuple[int, int]] = []
    left_gain = math.sqrt((1 - pan) / 2)
    right_gain = math.sqrt((1 + pan) / 2)
    for bark in range(barks):
        duration = 0.22
        count = int(sample_rate * duration)
        base_freq = 380 + bark * 60
        for i in range(count):
            t = i / sample_rate
            envelope = math.sin(math.pi * i / count) ** 2
            freq = base_freq * (1 - 0.55 * i / count)
            tone = math.sin(2 * math.pi * freq * t)
            noise = rng.uniform(-0.6, 0.6)
            sample = int(12_000 * volume * envelope * (0.7 * tone + 0.3 * noise))
            frames.append((int(sample * left_gain),
                           int(sample * right_gain)))
        frames.extend([(0, 0)] * int(sample_rate * 0.18))
    path = Path(path)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"".join(struct.pack("<hh", *f) for f in frames))
    return path


def _normalize(text: str) -> str:
    import unicodedata
    decomposed = unicodedata.normalize(
        "NFKD", text.lower().replace("ł", "l"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_dog_command(text: str) -> tuple[str, str | None] | None:
    """
    Komendy głosowe psów:
        "wycisz psy"          -> ("mute_dogs", None)
        "wycisz psy michal"   -> ("mute_dogs", "michal")
        "wlacz psy"           -> ("unmute_dogs", None)
        "oznacz michal"       -> ("set_dog_flag", "michal")
        "odznacz michal"      -> ("clear_dog_flag", "michal")
    """
    tokens = _normalize(text).split()
    if not tokens:
        return None
    if tokens[:2] == ["wycisz", "psy"]:
        return ("mute_dogs", tokens[2] if len(tokens) > 2 else None)
    if tokens[:2] in (["wlacz", "psy"], ["odcisz", "psy"]):
        return ("unmute_dogs", tokens[2] if len(tokens) > 2 else None)
    if tokens[0] == "oznacz" and len(tokens) > 1:
        return ("set_dog_flag", tokens[1])
    if tokens[0] == "odznacz" and len(tokens) > 1:
        return ("clear_dog_flag", tokens[1])
    return None
