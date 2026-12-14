"""Lista IoT w stylu kategorii/protokołów indeksowanych przez Shodan.

Katalog typów urządzeń IoT (kamery, routery, NAS, drukarki,
PLC/SCADA, automatyka budynkowa itd.) wraz z typowymi protokołami
i portami, na których takie urządzenia zwykle wystawiają usługi.

ZASTOSOWANIE I GRANICE:
    Lista służy identyfikacji WŁASNYCH urządzeń właściciela książki
    adresowej (np. „moja kamera w domu ma network_id rtsp:...") oraz
    nazywaniu ich w komunikatorze. Nie ma tu integracji z API
    Shodan, wyszukiwania cudzych urządzeń, skanowania sieci ani
    obchodzenia zabezpieczeń. Zasady komunikatora bez zmian:
    łączyć mogą się tylko znajomi z książki (relation="friend",
    enabled=true) i tylko po akceptacji odbiorcy — wpisanie
    urządzenia IoT do książki nie daje mu ani nikomu innemu prawa
    połączenia, dopóki właściciel świadomie nie oznaczy go jako
    znajomego. Obcy nie może się połączyć.

Identyfikatory IoT jako network_id (walidacja w normalize_iot_id):
    mqtt:broker.local            (broker MQTT, opcjonalnie :port/klient)
    coap:czujnik.local           (CoAP/UDP, opcjonalnie :port/sciezka)
    rtsp:kamera.local/stream1    (strumień kamery RTSP)
    onvif:kamera.local           (kamera ONVIF)
    modbus:plc.local/1           (Modbus TCP, po / adres jednostki 0-247)
    bacnet:sterownik.local/1234  (BACnet/IP, po / Device Instance)
    upnp:router.local            (UPnP/SSDP)
    telnet:urzadzenie.local      (Telnet — tylko identyfikacja;
                                  protokół jest nieszyfrowany)

Postać kanoniczna mieści się w 45 bajtach nagłówka pakietu.
Poświadczenia w ID (uzytkownik:haslo@host) są odrzucane — hasła
nie należą do książki adresowej ani do pakietów.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass


# --- Identyfikatory IoT (network_id) --------------------------------------
IOT_ID_TYPES = ("mqtt", "coap", "rtsp", "onvif", "modbus", "bacnet",
                "upnp", "telnet")

# Domyślne porty protokołów IoT (pomijane w postaci kanonicznej).
IOT_DEFAULT_PORTS = {
    "mqtt": 1883,     # MQTT; 8883 = MQTT over TLS
    "coap": 5683,     # CoAP/UDP; 5684 = CoAPS (DTLS)
    "rtsp": 554,      # RTSP (kamery IP)
    "onvif": 80,      # ONVIF zwykle po HTTP; discovery WS-Discovery 3702/UDP
    "modbus": 502,    # Modbus TCP
    "bacnet": 47808,  # BACnet/IP (UDP)
    "upnp": 1900,     # UPnP SSDP (UDP); opis urządzenia zwykle HTTP
    "telnet": 23,     # Telnet (nieszyfrowany)
}

_HOST_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*$")
_PATH_RE = re.compile(r"^[A-Za-z0-9._~\-]+(?:/[A-Za-z0-9._~\-]+)*$")


def _validate_host(host: str, original: str) -> str:
    """Host ID IoT: adres IP albo nazwa DNS; zwraca postać kanoniczną."""
    if not host or "@" in host or any(c.isspace() for c in host):
        raise ValueError(
            f"Nieprawidłowy host w ID IoT: {original!r}. "
            "Podaj adres IP albo nazwę, bez poświadczeń "
            "(uzytkownik:haslo@... jest zabronione).")
    try:
        return ipaddress.ip_address(host).compressed
    except ValueError:
        pass
    if not _HOST_RE.match(host):
        raise ValueError(
            f"Nieprawidłowa nazwa hosta w ID IoT: {original!r}.")
    return host.lower()


def normalize_iot_id(kind: str, raw: str) -> str:
    """Postać kanoniczna ID IoT; błędne ID -> ValueError.

    Format: rodzaj:host[:port][/sciezka]. Dla modbus po / adres
    jednostki (0-247), dla bacnet po / Device Instance
    (0-4194303). Domyślny port jest pomijany w postaci kanonicznej.
    """
    if kind not in IOT_ID_TYPES:
        raise ValueError(f"Nieznany typ ID IoT: {kind!r}.")
    original = f"{kind}:{raw}"
    text = raw.strip()
    if text.startswith("//"):  # postać URL: rtsp://kamera.local/...
        text = text[2:]
    if not text or any(c.isspace() for c in text) or "@" in text:
        raise ValueError(
            f"Nieprawidłowe ID IoT: {original!r}. Format: "
            f"{kind}:host[:port][/sciezka], bez poświadczeń.")
    hostport, _, path = text.partition("/")
    host, colon, port_text = hostport.rpartition(":")
    if not colon:  # brak portu
        host, port_text = hostport, ""
    elif host.startswith("[") and host.endswith("]"):
        host = host[1:-1]  # IPv6 w nawiasach, np. [::1]:1883
    elif ":" in host:  # goły adres IPv6 bez portu, np. mqtt:::1
        host, port_text = hostport, ""
    host = _validate_host(host, original)
    port = None
    if port_text:
        if not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
            raise ValueError(
                f"Nieprawidłowy port w ID IoT: {original!r}.")
        port = int(port_text)
    suffix = ""
    if path:
        if kind == "modbus":
            if not path.isdigit() or not 0 <= int(path) <= 247:
                raise ValueError(
                    "Adres jednostki Modbus to liczba 0-247: "
                    f"{original!r}.")
            suffix = f"/{int(path)}"
        elif kind == "bacnet":
            if not path.isdigit() or not 0 <= int(path) <= 4194303:
                raise ValueError(
                    "BACnet Device Instance to liczba 0-4194303: "
                    f"{original!r}.")
            suffix = f"/{int(path)}"
        elif _PATH_RE.match(path):
            suffix = "/" + path
        else:
            raise ValueError(
                f"Nieprawidłowa ścieżka w ID IoT: {original!r}.")
    port_part = ""
    if port is not None and port != IOT_DEFAULT_PORTS[kind]:
        port_part = f":{port}"
    canonical = f"{kind}:{host}{port_part}{suffix}"
    if len(canonical.encode("ascii", "ignore")) != len(canonical) \
            or len(canonical) > 45:
        # nagłówek pakietu mieści 45 bajtów network_id
        raise ValueError(
            "ID IoT za długie albo nie-ASCII (max 45 znaków "
            f"w nagłówku): {canonical!r}.")
    return canonical


# --- Katalog protokołów ----------------------------------------------------
@dataclass(frozen=True)
class IoTPort:
    port: int
    transport: str  # "tcp" / "udp"
    service: str


@dataclass(frozen=True)
class IoTProtocol:
    key: str
    name: str
    ports: tuple[IoTPort, ...]
    encrypted: bool | None  # None = zależy od wariantu/konfiguracji
    description: str


IOT_PROTOCOLS: tuple[IoTProtocol, ...] = (
    IoTProtocol("http", "HTTP (panel WWW urządzenia)",
                (IoTPort(80, "tcp", "http"),
                 IoTPort(8080, "tcp", "http-alt"),
                 IoTPort(8000, "tcp", "http-alt")),
                False, "Panele administracyjne kamer, routerów, NAS."),
    IoTProtocol("https", "HTTPS (panel WWW, TLS)",
                (IoTPort(443, "tcp", "https"),
                 IoTPort(8443, "tcp", "https-alt")),
                True, "Szyfrowany panel administracyjny."),
    IoTProtocol("telnet", "Telnet",
                (IoTPort(23, "tcp", "telnet"),),
                False, "Nieszyfrowana konsola; w IoT częsty cel "
                       "botnetów — na własnych urządzeniach wyłączać."),
    IoTProtocol("ssh", "SSH",
                (IoTPort(22, "tcp", "ssh"),),
                True, "Szyfrowana konsola administracyjna."),
    IoTProtocol("ftp", "FTP",
                (IoTPort(21, "tcp", "ftp"),),
                False, "Transfer plików (NAS, kamery, drukarki)."),
    IoTProtocol("rtsp", "RTSP (strumień wideo)",
                (IoTPort(554, "tcp", "rtsp"),
                 IoTPort(8554, "tcp", "rtsp-alt")),
                False, "Strumienie kamer IP i rejestratorów."),
    IoTProtocol("onvif", "ONVIF (kamery IP)",
                (IoTPort(80, "tcp", "onvif-http"),
                 IoTPort(3702, "udp", "ws-discovery")),
                None, "Standard współpracy kamer; wykrywanie "
                      "WS-Discovery, sterowanie po HTTP/SOAP."),
    IoTProtocol("mqtt", "MQTT",
                (IoTPort(1883, "tcp", "mqtt"),
                 IoTPort(8883, "tcp", "mqtts")),
                None, "Pub/sub dla czujników i automatyki; "
                      "8883 to wariant TLS."),
    IoTProtocol("coap", "CoAP",
                (IoTPort(5683, "udp", "coap"),
                 IoTPort(5684, "udp", "coaps")),
                None, "REST dla urządzeń o małej mocy; 5684 to DTLS."),
    IoTProtocol("modbus", "Modbus TCP",
                (IoTPort(502, "tcp", "modbus"),),
                False, "Automatyka przemysłowa (PLC, liczniki); "
                       "bez uwierzytelniania w standardzie."),
    IoTProtocol("bacnet", "BACnet/IP",
                (IoTPort(47808, "udp", "bacnet"),),
                False, "Automatyka budynkowa (HVAC, sterowniki)."),
    IoTProtocol("upnp", "UPnP / SSDP",
                (IoTPort(1900, "udp", "ssdp"),
                 IoTPort(5000, "tcp", "upnp-http")),
                False, "Wykrywanie i opis urządzeń w sieci lokalnej."),
    IoTProtocol("snmp", "SNMP",
                (IoTPort(161, "udp", "snmp"),),
                None, "Zarządzanie siecią; v1/v2c bez szyfrowania, "
                      "v3 z uwierzytelnianiem."),
    IoTProtocol("smb", "SMB (udostępnianie plików)",
                (IoTPort(445, "tcp", "smb"),
                 IoTPort(139, "tcp", "netbios-ssn")),
                None, "NAS i drukarki z udziałami plików."),
    IoTProtocol("rdp", "RDP (pulpit zdalny)",
                (IoTPort(3389, "tcp", "rdp"),),
                True, "Zdalny pulpit; na IoT rzadziej, na PC często."),
    IoTProtocol("vnc", "VNC",
                (IoTPort(5900, "tcp", "vnc"),),
                None, "Zdalny ekran (panele HMI, komputery)."),
    IoTProtocol("dns", "DNS",
                (IoTPort(53, "udp", "dns"), IoTPort(53, "tcp", "dns")),
                False, "Rozwiązywanie nazw; routery jako resolvery."),
    IoTProtocol("ntp", "NTP",
                (IoTPort(123, "udp", "ntp"),),
                False, "Synchronizacja czasu urządzeń."),
    IoTProtocol("sip", "SIP (telefonia VoIP)",
                (IoTPort(5060, "udp", "sip"),
                 IoTPort(5060, "tcp", "sip"),
                 IoTPort(5061, "tcp", "sips")),
                None, "Bramki i telefony VoIP; 5061 to TLS."),
    IoTProtocol("opcua", "OPC UA",
                (IoTPort(4840, "tcp", "opcua"),),
                None, "Przemysłowa wymiana danych z bezpieczeństwem."),
    IoTProtocol("s7", "Siemens S7",
                (IoTPort(102, "tcp", "s7"),),
                False, "Sterowniki PLC Siemens."),
    IoTProtocol("ethernet-ip", "EtherNet/IP",
                (IoTPort(44818, "tcp", "ethernet-ip"),
                 IoTPort(44818, "udp", "ethernet-ip")),
                False, "Automatyka przemysłowa (Allen-Bradley i in.)."),
    IoTProtocol("dnp3", "DNP3",
                (IoTPort(20000, "tcp", "dnp3"),),
                None, "Energetyka i infrastruktura krytyczna."),
    IoTProtocol("knx", "KNXnet/IP",
                (IoTPort(3671, "udp", "knx"),),
                False, "Automatyka budynkowa KNX."),
    IoTProtocol("ipp", "IPP / drukowanie sieciowe",
                (IoTPort(631, "tcp", "ipp"),
                 IoTPort(9100, "tcp", "jetdirect")),
                None, "Drukarki sieciowe (IPP, RAW/JetDirect)."),
    IoTProtocol("mdns", "mDNS / Bonjour",
                (IoTPort(5353, "udp", "mdns"),),
                False, "Wykrywanie usług w sieci lokalnej."),
)


# --- Katalog typów urządzeń -------------------------------------------------
@dataclass(frozen=True)
class IoTDeviceType:
    key: str
    name: str          # nazwa po polsku
    category: str      # kategoria w stylu indeksu Shodana
    protocols: tuple[str, ...]   # klucze z IOT_PROTOCOLS
    id_types: tuple[str, ...]    # pasujące typy network_id z IOT_ID_TYPES
    notes: str


IOT_DEVICE_TYPES: tuple[IoTDeviceType, ...] = (
    IoTDeviceType(
        "ip-camera", "Kamera IP", "kamery",
        ("rtsp", "onvif", "http", "https", "upnp", "telnet"),
        ("rtsp", "onvif"),
        "Strumień RTSP, sterowanie ONVIF, panel WWW."),
    IoTDeviceType(
        "nvr-dvr", "Rejestrator NVR/DVR", "kamery",
        ("rtsp", "http", "https", "telnet"),
        ("rtsp",),
        "Rejestrator kamer; często własny port WWW i RTSP."),
    IoTDeviceType(
        "router", "Router / punkt dostępowy", "sieć",
        ("http", "https", "ssh", "telnet", "dns", "upnp", "snmp"),
        ("upnp", "telnet"),
        "Panel WWW, DNS, UPnP; Telnet na własnych wyłączać."),
    IoTDeviceType(
        "nas", "NAS (dysk sieciowy)", "przechowywanie",
        ("http", "https", "smb", "ftp", "ssh"),
        (),
        "Panel WWW, udziały SMB, FTP/SFTP."),
    IoTDeviceType(
        "printer", "Drukarka sieciowa", "drukarki",
        ("ipp", "http", "https", "snmp", "ftp"),
        (),
        "IPP/JetDirect, panel WWW, SNMP."),
    IoTDeviceType(
        "plc", "Sterownik PLC", "przemysł / SCADA",
        ("modbus", "s7", "ethernet-ip", "opcua", "http"),
        ("modbus",),
        "Modbus TCP, S7, EtherNet/IP, OPC UA."),
    IoTDeviceType(
        "scada-hmi", "Panel HMI / SCADA", "przemysł / SCADA",
        ("vnc", "rdp", "http", "opcua", "modbus"),
        ("modbus",),
        "Wizualizacja procesu; VNC/RDP i protokoły przemysłowe."),
    IoTDeviceType(
        "building-automation", "Automatyka budynkowa (HVAC)",
        "automatyka budynkowa",
        ("bacnet", "knx", "modbus", "http"),
        ("bacnet", "modbus"),
        "BACnet/IP, KNXnet/IP, Modbus."),
    IoTDeviceType(
        "mqtt-broker", "Broker MQTT", "automatyka / czujniki",
        ("mqtt", "http"),
        ("mqtt",),
        "Broker pub/sub dla czujników i urządzeń smart home."),
    IoTDeviceType(
        "sensor", "Czujnik IoT", "automatyka / czujniki",
        ("coap", "mqtt", "http"),
        ("coap", "mqtt"),
        "CoAP/MQTT, czasem mini panel WWW."),
    IoTDeviceType(
        "smart-home-hub", "Centralka smart home", "smart home",
        ("http", "https", "mqtt", "upnp", "mdns"),
        ("mqtt", "upnp"),
        "Hub automatyki domowej, MQTT, wykrywanie usług."),
    IoTDeviceType(
        "voip-phone", "Telefon / bramka VoIP", "telefonia",
        ("sip", "http", "https", "telnet"),
        (),
        "SIP/RTP i panel WWW; ID telefoniczne: sip: w komunikatorze."),
    IoTDeviceType(
        "media-player", "Odtwarzacz multimediów / TV",
        "multimedia",
        ("upnp", "http", "mdns"),
        ("upnp",),
        "DLNA/UPnP, panel lub API HTTP."),
    IoTDeviceType(
        "network-switch", "Przełącznik zarządzalny", "sieć",
        ("http", "https", "ssh", "telnet", "snmp"),
        ("telnet",),
        "Panel WWW, SSH/Telnet, SNMP."),
)


def list_iot_protocols() -> tuple[IoTProtocol, ...]:
    """Wszystkie protokoły z katalogu IoT."""
    return IOT_PROTOCOLS


def get_iot_protocol(key: str) -> IoTProtocol:
    """Protokół po kluczu (np. "mqtt"); nieznany -> KeyError."""
    for protocol in IOT_PROTOCOLS:
        if protocol.key == key.lower():
            return protocol
    raise KeyError(f"Nieznany protokół IoT: {key!r}.")


def list_iot_device_types(
        category: str | None = None) -> tuple[IoTDeviceType, ...]:
    """Typy urządzeń IoT, opcjonalnie tylko z jednej kategorii."""
    if category is None:
        return IOT_DEVICE_TYPES
    wanted = category.lower()
    return tuple(device for device in IOT_DEVICE_TYPES
                 if device.category.lower() == wanted)


def get_iot_device_type(key: str) -> IoTDeviceType:
    """Typ urządzenia po kluczu (np. "ip-camera"); nieznany -> KeyError."""
    for device in IOT_DEVICE_TYPES:
        if device.key == key.lower():
            return device
    raise KeyError(f"Nieznany typ urządzenia IoT: {key!r}.")


def iot_categories() -> tuple[str, ...]:
    """Kategorie katalogu, w kolejności występowania."""
    seen: list[str] = []
    for device in IOT_DEVICE_TYPES:
        if device.category not in seen:
            seen.append(device.category)
    return tuple(seen)


def protocols_for_port(port: int,
                       transport: str | None = None
                       ) -> tuple[IoTProtocol, ...]:
    """Protokoły katalogu używające danego portu (własne urządzenia)."""
    return tuple(
        protocol for protocol in IOT_PROTOCOLS
        if any(p.port == port
               and (transport is None or p.transport == transport)
               for p in protocol.ports))


def device_types_for_port(port: int,
                          transport: str | None = None
                          ) -> tuple[IoTDeviceType, ...]:
    """Typy urządzeń, które typowo wystawiają usługę na tym porcie."""
    keys = {protocol.key
            for protocol in protocols_for_port(port, transport)}
    return tuple(device for device in IOT_DEVICE_TYPES
                 if keys.intersection(device.protocols))


def identify_own_device(open_ports) -> tuple[IoTDeviceType, ...]:
    """Podpowiedź, czym może być WŁASNE urządzenie, po jego portach.

    open_ports: iterowalne portów (int) albo par (port, "tcp"/"udp"),
    np. z panelu routera albo własnego skanu własnej sieci. Zwraca
    typy urządzeń posortowane od najlepiej pasujących (najwięcej
    wspólnych protokołów). To tylko identyfikacja do nazwania
    urządzenia w książce — nie daje nikomu prawa połączenia.
    """
    protocol_keys: set[str] = set()
    for item in open_ports:
        if isinstance(item, (tuple, list)):
            port, transport = item[0], item[1]
        else:
            port, transport = item, None
        protocol_keys.update(
            protocol.key
            for protocol in protocols_for_port(int(port), transport))
    scored = [
        (len(protocol_keys.intersection(device.protocols)), device)
        for device in IOT_DEVICE_TYPES]
    scored = [(score, device) for score, device in scored if score]
    scored.sort(key=lambda pair: -pair[0])
    return tuple(device for _, device in scored)
