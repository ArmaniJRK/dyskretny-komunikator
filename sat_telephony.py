"""Telefonia satelitarna: sieci, identyfikatory i łącze satelitarne.

Sieci i ich zakresy numerów (E.164):
    Iridium    +8816 / +8817 + 8 cyfr abonenta, zasięg globalny (LEO)
    Globalstar +8818 / +8819 (często numer lokalny kraju abonenta)
    Inmarsat   +870 (SNAC), satelity geostacjonarne, bez biegunów
    Thuraya    +88216, Europa/Afryka/Azja/Australia (GEO)

Identyfikatory terminali satelitarnych jako ID użytkownika:
    satphone:+8816...   numer telefonu satelitarnego (dowolna sieć)
    iridium:+8816...    numer Iridium
    inmarsat:+870...    numer Inmarsat (IMN)
    globalstar:+8818... numer Globalstar
    thuraya:+88216...   numer Thuraya
    isn:...             Inmarsat Serial Number terminalu (cyfry)
    esn:A1B2C3D4        Electronic Serial Number (8 znaków hex, CDMA/
                        Globalstar)
    meid:A1000012345678 Mobile Equipment Identifier (14 znaków hex)

Terminale satelitarne mają też zwykłe IMEI/IMSI/ICCID/MSISDN — te
obsługuje książka adresowa tak jak dla telefonii komórkowej.

Łącze satelitarne (SatelliteLink) działa jak inne żywe łącze
bezpośrednie Offline Protocol 0.35: jedna próba wysyłki, bez kolejki
i ponawiania; backend modemu (np. komendy AT przez port szeregowy)
wstrzykiwany z zewnątrz. Uwaga na opóźnienia: GEO ok. 0,5 s w obie
strony, LEO znacznie mniej; przepustowość głosu satelitarnego jest
niska, więc dla komunikatora sens ma głównie sygnalizacja/heartbeat
i mocno skompresowany głos (Opus), nie surowe PCM.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from offline_heartbeat import DirectLink


@dataclass(frozen=True)
class SatelliteNetwork:
    name: str
    prefixes: tuple[str, ...]      # prefiksy E.164 bez '+'
    subscriber_digits: tuple[int, int]  # min/max cyfr po prefiksie
    orbit: str                     # LEO / GEO
    coverage_pl: str


SATELLITE_NETWORKS: dict[str, SatelliteNetwork] = {
    "iridium": SatelliteNetwork(
        "Iridium", ("8816", "8817"), (8, 8), "LEO",
        "globalny, biegun do bieguna"),
    "globalstar": SatelliteNetwork(
        "Globalstar", ("8818", "8819"), (8, 12), "LEO",
        "duża część świata, zależnie od bram naziemnych"),
    "inmarsat": SatelliteNetwork(
        "Inmarsat", ("870",), (9, 12), "GEO",
        "globalny poza biegunami"),
    "thuraya": SatelliteNetwork(
        "Thuraya", ("88216",), (7, 9), "GEO",
        "Europa, Afryka, Azja, Australia"),
}


def detect_satellite_network(number: str) -> str | None:
    """Nazwa sieci satelitarnej dla numeru E.164 albo None."""
    digits = re.sub(r"[\s\-()]", "", number.strip()).lstrip("+")
    if not digits.isdigit():
        return None
    for name, network in SATELLITE_NETWORKS.items():
        for prefix in network.prefixes:
            if digits.startswith(prefix):
                rest = len(digits) - len(prefix)
                low, high = network.subscriber_digits
                if low <= rest <= high:
                    return name
    return None


def normalize_satellite_id(kind: str, raw: str) -> str:
    """Kanoniczna postać identyfikatora satelitarnego albo ValueError."""
    kind = kind.lower()
    value = re.sub(r"[\s\-()]", "", raw.strip())
    if kind == "esn":
        if not re.fullmatch(r"[0-9A-Fa-f]{8}", value):
            raise ValueError(f"ESN ma 8 znaków hex: {raw!r}.")
        return f"esn:{value.upper()}"
    if kind == "meid":
        if not re.fullmatch(r"[0-9A-Fa-f]{14}", value):
            raise ValueError(f"MEID ma 14 znaków hex: {raw!r}.")
        return f"meid:{value.upper()}"
    if kind == "isn":
        digits = value.lstrip("+")
        if not re.fullmatch(r"\d{9,15}", digits):
            raise ValueError(
                f"ISN (Inmarsat Serial Number) to 9-15 cyfr: {raw!r}.")
        return f"isn:{digits}"
    if kind in SATELLITE_NETWORKS or kind == "satphone":
        if not value.startswith("+"):
            value = "+" + value
        if not re.fullmatch(r"\+[1-9]\d{6,14}", value):
            raise ValueError(
                f"Nieprawidłowy numer satelitarny: {raw!r} (E.164).")
        detected = detect_satellite_network(value)
        if detected is None:
            raise ValueError(
                f"Numer {value} nie należy do żadnej sieci satelitarnej "
                "(Iridium +8816/+8817, Globalstar +8818/+8819, "
                "Inmarsat +870, Thuraya +88216).")
        if kind != "satphone" and detected != kind:
            raise ValueError(
                f"Numer {value} należy do sieci {detected}, nie {kind}.")
        return f"{kind}:{value}"
    raise ValueError(f"Nieznany identyfikator satelitarny: {kind!r}.")


SATELLITE_ID_TYPES = ("satphone", "iridium", "globalstar", "inmarsat",
                      "thuraya", "isn", "esn", "meid")


class SatelliteLink(DirectLink):
    """Żywe łącze satelitarne do heartbeata/sygnalizacji.

    Jedna próba wysyłki, bez kolejki i ponawiania (Offline Protocol
    0.35). Backend modemu wstrzykiwany z zewnątrz; bez niego łącze
    zgłasza brak żywego połączenia.
    """

    def __init__(self, network: str, send_bytes=None) -> None:
        if network not in SATELLITE_NETWORKS:
            raise ValueError(
                f"Nieznana sieć satelitarna: {network!r} "
                f"({', '.join(sorted(SATELLITE_NETWORKS))}).")
        super().__init__(send_bytes)
        self.network = network
        self.kind = f"satellite-{network}"

    @property
    def typical_latency_ms(self) -> int:
        """Typowe opóźnienie w obie strony: GEO ~500 ms, LEO ~50 ms."""
        return 500 if SATELLITE_NETWORKS[self.network].orbit == "GEO" \
            else 50
