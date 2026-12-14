"""Obrona własnych urządzeń IoT: hasła, audyt usług, checklista.

Moduł czysto obronny, do użycia na WŁASNYCH urządzeniach i we
własnej sieci:

1. assess_password() — ocena siły hasła, które użytkownik sam
   podaje dla własnego urządzenia: długość, klasy znaków oraz
   wykrycie typowych słabych/domyślnych haseł IoT. To NIE jest
   łamanie haseł ani atak słownikowy — hasło jest tylko
   porównywane z krótką listą znanych złych wyborów, żeby
   właściciel wiedział, że ma je zmienić.
2. audit_own_device() — dla JEDNEGO adresu IP/hostu podanego
   przez użytkownika sprawdza typowe porty IoT z iot_catalog.py
   (TCP connect, krótki timeout) i raportuje ryzyka z
   zaleceniami. Bez skanowania zakresów adresów, bez prób
   logowania, bez wysyłania czegokolwiek poza nawiązaniem
   połączenia TCP. Używaj wyłącznie na własnym sprzęcie.
3. security_checklist() — lista zabezpieczeń do odhaczenia.

Zasady komunikatora bez zmian: łączyć mogą się tylko znajomi
z książki (relation="friend", enabled=true) i tylko po
akceptacji odbiorcy. Ten moduł nikomu nie daje prawa połączenia.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass

from iot_catalog import IOT_PROTOCOLS

# --- 1. Ocena siły hasła własnego urządzenia -------------------------------

# Typowe słabe/domyślne hasła spotykane w urządzeniach IoT.
# Lista służy WYŁĄCZNIE wykryciu, że właściciel nadal używa
# domyślnego hasła na własnym urządzeniu — nie do logowania.
COMMON_WEAK_PASSWORDS = frozenset({
    "admin", "administrator", "root", "user", "guest", "default",
    "password", "pass", "haslo", "1234", "12345", "123456",
    "1234567", "12345678", "123456789", "111111", "000000",
    "qwerty", "abc123", "letmein", "changeme", "camera", "ipcam",
    "hikvision", "dahua", "ubnt", "cisco", "dlink", "tplink",
    "netgear", "linksys", "admin123", "root123", "support",
    "service", "supervisor", "operator", "test", "demo",
    "1234qwer", "1q2w3e4r", "zxcvbnm", "iloveyou", "monkey",
    "dragon", "football", "sunshine", "master", "shadow",
    "superman", "trustno1", "welcome", "login", "passw0rd",
    "p@ssw0rd", "adminadmin", "0000", "9999", "8888", "6666",
    "4321", "654321", "123123", "112233", "121212", "123321",
    "666666", "7777777", "88888888", "qwerty123", "1qaz2wsx",
    "zxcv1234", "kamera", "router", "modem", "internet",
    "wifi", "wireless", "home", "dom", "armani",
})


@dataclass(frozen=True)
class PasswordAssessment:
    score: int            # 0 (bardzo słabe) .. 4 (mocne)
    label: str            # opis słownie po polsku
    length: int
    classes: tuple[str, ...]   # użyte klasy znaków
    is_common_weak: bool  # na liście typowych słabych/default
    warnings: tuple[str, ...]
    recommendations: tuple[str, ...]


_LABELS = ("bardzo słabe", "słabe", "średnie", "dobre", "mocne")


def assess_password(password: str) -> PasswordAssessment:
    """Oceń siłę hasła własnego urządzenia. Bez łamania czegokolwiek.

    Zwraca wynik 0-4, ostrzeżenia i zalecenia. Hasło nie jest
    nigdzie wysyłane ani zapisywane.
    """
    if not isinstance(password, str):
        raise TypeError("Hasło musi być tekstem.")
    warnings: list[str] = []
    recommendations: list[str] = []

    lowered = password.lower()
    is_common = lowered in COMMON_WEAK_PASSWORDS
    if is_common:
        warnings.append(
            "To typowe słabe/domyślne hasło IoT — automaty "
            "sprawdzają je jako pierwsze. Zmień je od razu.")

    classes = []
    if any(c.islower() for c in password):
        classes.append("małe litery")
    if any(c.isupper() for c in password):
        classes.append("wielkie litery")
    if any(c.isdigit() for c in password):
        classes.append("cyfry")
    if any(not c.isalnum() and not c.isspace() for c in password):
        classes.append("znaki specjalne")
    if any(c.isspace() for c in password):
        classes.append("spacje")

    length = len(password)
    if length < 8:
        warnings.append("Hasło jest krótsze niż 8 znaków.")
    if len(classes) < 3:
        warnings.append(
            "Mało klas znaków — dodaj wielkie litery, cyfry "
            "i znaki specjalne.")
    if re.search(r"(.)\1\1", password):
        warnings.append("Powtarzające się znaki (np. aaa) osłabiają hasło.")
    if re.search(r"(0123|1234|2345|3456|4567|5678|6789|abcd|qwer)",
                 lowered):
        warnings.append("Sekwencja klawiaturowa/liczbowa w haśle.")
    if password.isdigit():
        warnings.append("Same cyfry — PIN, nie hasło.")

    score = 0
    if length >= 8:
        score += 1
    if length >= 12:
        score += 1
    if length >= 16:
        score += 1
    if len(classes) >= 3:
        score += 1
    if is_common or length < 6:
        score = 0
    elif warnings and score > 2:
        score = 2
    score = min(score, 4)

    if length < 12:
        recommendations.append(
            "Użyj co najmniej 12, a najlepiej 16+ znaków "
            "(długa fraza jest lepsza niż krótki zlepek).")
    if len(classes) < 3:
        recommendations.append(
            "Mieszaj małe i wielkie litery, cyfry oraz znaki specjalne.")
    recommendations.append(
        "Unikalne hasło dla każdego urządzenia — nie to samo co "
        "do Wi-Fi, poczty czy banku.")
    recommendations.append(
        "Zapisz hasła w menedżerze haseł, nie na kartce przy routerze.")

    return PasswordAssessment(
        score=score, label=_LABELS[score], length=length,
        classes=tuple(classes), is_common_weak=is_common,
        warnings=tuple(warnings),
        recommendations=tuple(recommendations))


# --- 2. Audyt usług własnego urządzenia ------------------------------------

# Zalecenia dla protokołów, których wystawienie jest ryzykiem.
_PROTOCOL_ADVICE = {
    "telnet": ("krytyczne",
               "Wyłącz Telnet — hasła idą otwartym tekstem. "
               "Używaj SSH, jeśli urządzenie je ma."),
    "ftp": ("wysokie",
            "Wyłącz FTP (nieszyfrowany) albo zamień na SFTP/FTPS."),
    "http": ("średnie",
             "Panel WWW po HTTP: zmień domyślne hasło, wyłącz "
             "zdalny dostęp spoza sieci domowej, preferuj HTTPS."),
    "upnp": ("wysokie",
             "Wyłącz UPnP na routerze — urządzenia same otwierają "
             "porty do internetu."),
    "snmp": ("wysokie",
             "SNMP: zmień community string z public/private albo "
             "wyłącz, jeśli nie używasz."),
    "mqtt": ("średnie",
             "MQTT bez TLS: włącz uwierzytelnianie i port 8883 "
             "(TLS), nie wystawiaj brokera do internetu."),
    "modbus": ("krytyczne",
               "Modbus TCP nie ma uwierzytelniania — trzymaj PLC "
               "w osobnej sieci, bez dostępu z internetu."),
    "bacnet": ("wysokie",
               "BACnet/IP bez zabezpieczeń — segmentuj sieć "
               "automatyki, bez internetu."),
    "rtsp": ("średnie",
             "RTSP kamery: silne hasło, wyłącz dostęp zdalny/"
             "chmurę producenta, jeśli nie potrzebujesz."),
    "onvif": ("średnie",
              "ONVIF: silne hasło, aktualny firmware kamery."),
    "smb": ("wysokie",
            "SMB wystawione na urządzeniu: ogranicz do sieci "
            "domowej, wyłącz SMBv1, silne hasło."),
    "rdp": ("wysokie",
            "RDP: nie wystawiaj do internetu, używaj VPN."),
    "vnc": ("wysokie",
            "VNC: silne hasło, tylko przez VPN, nie do internetu."),
    "ssh": ("niskie",
            "SSH: logowanie kluczem, wyłącz hasła roota, "
            "aktualizuj firmware."),
    "https": ("niskie",
              "HTTPS: sprawdź, czy certyfikat i firmware są aktualne."),
}


@dataclass(frozen=True)
class PortFinding:
    port: int
    protocol: str        # klucz protokołu z iot_catalog
    service: str
    risk: str            # krytyczne/wysokie/średnie/niskie/info
    advice: str


@dataclass(frozen=True)
class DeviceAudit:
    host: str
    open_ports: tuple[int, ...]
    findings: tuple[PortFinding, ...]
    recommendations: tuple[str, ...]


def _tcp_ports_from_catalog() -> dict[int, tuple[str, str]]:
    """Port TCP -> (klucz protokołu, usługa) z katalogu IoT."""
    ports: dict[int, tuple[str, str]] = {}
    for protocol in IOT_PROTOCOLS:
        for entry in protocol.ports:
            if entry.transport == "tcp":
                ports.setdefault(entry.port, (protocol.key, entry.service))
    return ports


def _validate_audit_host(host: str) -> str:
    """Jeden host podany przez użytkownika; zakresy są zabronione."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("Podaj adres IP albo nazwę własnego urządzenia.")
    host = host.strip()
    if "/" in host or "-" in host and host.replace("-", "").replace(
            ".", "").isdigit():
        raise ValueError(
            "Audyt działa tylko dla JEDNEGO własnego urządzenia — "
            "zakresy adresów (np. 192.168.1.0/24) są zabronione.")
    if any(c.isspace() for c in host) or "@" in host:
        raise ValueError("Nieprawidłowy host audytu.")
    try:
        return ipaddress.ip_address(host).compressed
    except ValueError:
        pass
    if not re.match(r"^[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}"
                    r"[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}"
                    r"[A-Za-z0-9])?)*$", host):
        raise ValueError(f"Nieprawidłowa nazwa hosta: {host!r}.")
    return host.lower()


def audit_own_device(host: str, timeout: float = 0.4,
                     connect=None) -> DeviceAudit:
    """Sprawdź typowe porty IoT JEDNEGO własnego urządzenia.

    Tylko TCP connect z krótkim timeoutem, bez prób logowania
    i bez wysyłania danych. Używaj wyłącznie na własnym sprzęcie
    we własnej sieci. `connect` można podmienić w testach
    (funkcja (host, port, timeout) -> bool).
    """
    host = _validate_audit_host(host)
    if connect is None:
        def connect(h, port, t):
            try:
                with socket.create_connection((h, port), timeout=t):
                    return True
            except OSError:
                return False

    catalog_ports = _tcp_ports_from_catalog()
    open_ports: list[int] = []
    findings: list[PortFinding] = []
    for port in sorted(catalog_ports):
        if connect(host, port, timeout):
            open_ports.append(port)
            key, service = catalog_ports[port]
            risk, advice = _PROTOCOL_ADVICE.get(
                key, ("info",
                      "Usługa odpowiada — upewnij się, że jest Ci "
                      "potrzebna i ma silne hasło."))
            findings.append(PortFinding(port, key, service, risk, advice))

    recommendations = [
        "Zmień domyślne hasła administracyjne na silne i unikalne.",
        "Aktualizuj firmware urządzenia i routera.",
        "Wyłącz zdalny dostęp z internetu; do domu wchodź przez VPN.",
        "Segmentuj sieć: IoT na osobnym Wi-Fi/VLAN, bez dostępu "
        "do komputerów i NAS z danymi.",
        "Wyłącz usługi, których nie używasz (Telnet, FTP, UPnP, "
        "chmura producenta).",
    ]
    if not open_ports:
        recommendations.insert(
            0, "Żaden typowy port IoT nie odpowiada — dobrze, "
               "ale sprawdź też panel WWW i aplikację producenta.")
    return DeviceAudit(host=host, open_ports=tuple(open_ports),
                       findings=tuple(findings),
                       recommendations=tuple(recommendations))


# --- 3. Checklista zabezpieczeń ---------------------------------------------

SECURITY_CHECKLIST: tuple[dict, ...] = (
    {"id": "default-password",
     "title": "Zmień domyślne hasła",
     "detail": "Każde urządzenie IoT: silne (12+ znaków), unikalne "
               "hasło administracyjne zamiast admin/admin itp."},
    {"id": "firmware",
     "title": "Aktualizuj firmware",
     "detail": "Router, kamery, NAS i reszta IoT — włącz "
               "automatyczne aktualizacje, gdzie się da."},
    {"id": "remote-access",
     "title": "Wyłącz zdalny dostęp z internetu",
     "detail": "Bez przekierowań portów i chmury producenta, "
               "jeśli nie potrzebujesz; zdalnie tylko przez VPN."},
    {"id": "upnp",
     "title": "Wyłącz UPnP na routerze",
     "detail": "UPnP pozwala urządzeniom samym otwierać porty "
               "do internetu."},
    {"id": "telnet-ftp",
     "title": "Wyłącz Telnet i FTP",
     "detail": "Nieszyfrowane protokoły wysyłają hasła otwartym "
               "tekstem; używaj SSH/SFTP/HTTPS."},
    {"id": "segmentation",
     "title": "Segmentuj sieć",
     "detail": "IoT na osobnym Wi-Fi/VLAN, odcięte od komputerów, "
               "telefonów i NAS z ważnymi danymi."},
    {"id": "wifi",
     "title": "Silne hasło Wi-Fi i WPA2/WPA3",
     "detail": "Długie hasło Wi-Fi, wyłącz WPS, ukryj sieć "
               "gościnną od IoT."},
    {"id": "unused-services",
     "title": "Wyłącz nieużywane usługi",
     "detail": "SNMP, SMB, ONVIF, P2P kamery — co niepotrzebne, "
               "ma być wyłączone."},
    {"id": "accounts",
     "title": "Konta i 2FA",
     "detail": "Usuń konta gościnne/default, włącz 2FA w "
               "aplikacjach producentów i na poczcie."},
    {"id": "backup",
     "title": "Kopia konfiguracji i danych",
     "detail": "Backup ustawień routera/NAS poza urządzeniem; "
               "przetestuj odtworzenie."},
)


def security_checklist() -> tuple[dict, ...]:
    """Checklista zabezpieczeń własnych urządzeń IoT (kopia danych)."""
    return tuple(dict(item) for item in SECURITY_CHECKLIST)
