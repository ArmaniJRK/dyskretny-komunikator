//! Identyfikatory użytkownika: podstawowe ID to adres sieciowy,
//! numer telefonu to tylko opcjonalne ID alternatywne.
//!
//! Reguła (Armani, 2026-12-23): podstawowe ID użytkownika to
//! adres sieciowy (MAC/IP/pager-capcode itd.), jak pager bez
//! numeru telefonu — wpis działa bez telefonu. Numer telefonu
//! jest opcjonalnym alternatywnym ID: własny numer użytkownika
//! i numer wpisany przy kontakcie w książce innego użytkownika;
//! rozpoznawanie/łączenie po numerze działa tak samo jak po
//! adresie sieciowym. Telefon nigdy nie jest wymagany, nie
//! zastępuje adresu sieciowego, a sam numer nie daje połączenia
//! obcemu (nadal obowiązuje friend+enabled i akceptacja).
//!
//! Katalog typów ID (rozszerzenie Armaniego, 2026-12-23): każdy
//! typ z [`ID_TYPE_CATALOG`] jest podstawowym adresem sieciowym
//! na równi z MAC (telefon tylko alternatywny), z walidacją
//! formatu i jedną postacią kanoniczną — tą samą w Pythonie,
//! Node i Rust:
//! - MAC: `AA:BB:CC:DD:EE:FF` (też `mac:AA:...`, myślniki ok)
//! - IP: `192.168.1.50` / skompresowany IPv6 (też `ip:...`)
//! - pager/capcode: `pager:<1-7 cyfr>` (`capcode:` to alias,
//!   zera wiodące zachowane)
//! - FLEX: `flex:<7-10 cyfr>`
//! - two-tone: `twotone:<freqA>-<freqB>`, 250-3500 Hz, maks.
//!   1 miejsce po przecinku, kanonicznie bez zbędnego `.0`,
//!   A != B
//! - APRS: `aprs:SP3ABC-9` (znak 3-7 znaków alfanum. z co
//!   najmniej jedną cyfrą + opcjonalne SSID 0-15)
//! - Meshtastic: `meshtastic:!a1b2c3d4` (8 hex małymi, wejście
//!   z `!` albo bez)
//! - LoRa/DevEUI: `lora:<16 hex wielkimi>` (`deveui:` to alias,
//!   separatory `:`/`-` usuwane)
//! - Bluetooth: `bluetooth:AA:BB:CC:DD:EE:FF` (`ble:` to alias)
//! - Zigbee/Thread EUI-64: `zigbee:<16 hex wielkimi>`,
//!   `thread:<16 hex wielkimi>`
//! - NFC UID: `nfc:<8/14/20 hex wielkimi>`
//! - RFID EPC: `rfid:<24 hex wielkimi>` (też 16 i 32)
//! - komórkowe: `imsi:<14-15 cyfr>`, `iccid:<19-20 cyfr,
//!   Luhn>`, `imei:<15 cyfr, Luhn>`
//! - satelitarne: `satphone:+8816...` (dowolna sieć),
//!   `iridium:+8816/+8817...`, `globalstar:+8818/+8819...`,
//!   `inmarsat:+870...`, `thuraya:+88216...` (konkretna sieć
//!   odrzuca numer innej sieci), `isn:<9-15 cyfr>`,
//!   `esn:<8 hex wielkimi>`, `meid:<14 hex wielkimi>`; goły
//!   numer satelitarny `+8816...` to kanonicznie `satphone:...`
//! - IoT właściciela: `mqtt:`/`coap:`/`rtsp:`/`onvif:`/
//!   `modbus:`/`bacnet:`/`upnp:`/`telnet:` w formacie
//!   `rodzaj:host[:port][/sciezka]` (bez `@`/spacji, opcjonalne
//!   `//`, port 1-65535, domyślny port pomijany, modbus po `/`
//!   jednostka 0-247, bacnet po `/` Device Instance 0-4194303,
//!   całość ASCII maks. 45 znaków)
//! - radiowe/dispatch: `sip:uzytkownik@domena[:port]` (maks.
//!   45 znaków), `xcap:uzytkownik@domena` (XCAP, RFC 4825;
//!   walidacja jak SIP, maks. 45 znaków),
//!   `p25:<1..16777215>` (dziesiętnie albo `0x`),
//!   `mdc1200:<4 hex wielkimi>`, `fleetsync:<flota>-<jednostka>`,
//!   `nxdn:<liczba >0, maks. 8 cyfr>`, `dmr:<jak nxdn>`
//! - telefon (tylko alternatywne): `phone:+48600100200`,
//!   `msisdn:+48600100200` albo gołe `+48...` (E.164; polski
//!   9-cyfrowy numer dostaje prefiks +48)
//!
//! Same cyfry bez prefiksu są odrzucane jako niejednoznaczne
//! (IMSI/ICCID/IMEI/capcode wyglądają podobnie) — typ trzeba
//! nazwać wprost. Wyjątkiem jest numer telefonu rozpoznawany
//! osobno przez [`normalize_phone_number`] oraz gołe
//! `!<8 hex>` Meshtastica, które jest jednoznaczne.

use std::fmt;
use std::net::IpAddr;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NetworkIdError {
    /// Nieprawidłowy numer telefonu/MSISDN.
    InvalidPhone(String),
    /// Nieprawidłowe ID użytkownika (adres sieciowy).
    InvalidNetworkId(String),
    /// Telefon próbowano ustawić jako podstawowe ID.
    PhoneNotPrimary(String),
}

impl fmt::Display for NetworkIdError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            NetworkIdError::InvalidPhone(value) => write!(
                f,
                "Nieprawidłowy numer telefonu/MSISDN: '{value}'. \
                 Podaj format E.164, np. +48600100200, albo polski \
                 numer 9-cyfrowy."
            ),
            NetworkIdError::InvalidNetworkId(value) => write!(
                f,
                "Nieprawidłowe ID użytkownika: '{value}'. Podaj adres \
                 sieciowy z katalogu typów ID (MAC, IP, pager:<capcode>, \
                 flex:, twotone:, aprs:, meshtastic:, lora:, bluetooth:, \
                 zigbee:, thread:, nfc:, rfid:, imsi:/iccid:/imei:, \
                 satphone:/iridium:/globalstar:/inmarsat:/thuraya:/\
                 isn:/esn:/meid:, sip:/xcap:/p25:/mdc1200:/fleetsync:/\
                 nxdn:/dmr:, mqtt:/coap:/rtsp:/onvif:/modbus:/bacnet:/\
                 upnp:/telnet:). Telefon to \
                 tylko opcjonalne ID alternatywne (phone:+48...), nie \
                 podstawowe."
            ),
            NetworkIdError::PhoneNotPrimary(value) => write!(
                f,
                "Numer telefonu '{value}' nie jest podstawowym ID: \
                 podstawowe ID to adres sieciowy (MAC/IP/pager/...), \
                 telefon ustaw jako opcjonalne ID alternatywne."
            ),
        }
    }
}

impl std::error::Error for NetworkIdError {}

/// Katalog typów ID: (typ, opis, przykład w postaci kanonicznej).
///
/// Każdy typ poza `phone`/`msisdn` jest podstawowym adresem
/// sieciowym na równi z MAC; telefon jest tylko opcjonalnym ID
/// alternatywnym. Przykład każdego typu normalizuje się do
/// samego siebie.
pub const ID_TYPE_CATALOG: &[(&str, &str, &str)] = &[
    ("mac", "Adres MAC karty sieciowej", "AA:BB:CC:DD:EE:FF"),
    ("ip", "Stały adres IP (v4/v6)", "192.168.1.50"),
    (
        "pager",
        "Pager: capcode/RIC 1-7 cyfr (alias capcode:)",
        "pager:1234567",
    ),
    ("flex", "Pager FLEX: adres 7-10 cyfr", "flex:1234567"),
    (
        "twotone",
        "Two-tone (selektywne wywołanie): dwie częstotliwości Hz",
        "twotone:871-1050",
    ),
    (
        "aprs",
        "APRS: znak wywoławczy + opcjonalne SSID 0-15",
        "aprs:SP3ABC-9",
    ),
    (
        "meshtastic",
        "Meshtastic: ID węzła, 8 hex z !",
        "meshtastic:!a1b2c3d4",
    ),
    (
        "lora",
        "LoRaWAN DevEUI: 16 hex (alias deveui:)",
        "lora:0011223344556677",
    ),
    (
        "bluetooth",
        "Bluetooth/BLE: adres MAC (alias ble:)",
        "bluetooth:AA:BB:CC:DD:EE:FF",
    ),
    (
        "zigbee",
        "Zigbee: EUI-64, 16 hex",
        "zigbee:00124B0001ABCDEF",
    ),
    (
        "thread",
        "Thread: EUI-64, 16 hex",
        "thread:00124B0001ABCDEF",
    ),
    ("nfc", "NFC: UID 8/14/20 hex", "nfc:04A1B2C3D4E5F6"),
    (
        "rfid",
        "RFID: EPC 24 hex (też 16 i 32)",
        "rfid:3014257BF7194E4000000001",
    ),
    ("imsi", "IMSI karty SIM: 14-15 cyfr", "imsi:260010123456789"),
    (
        "iccid",
        "ICCID karty SIM: 19-20 cyfr + Luhn",
        "iccid:8948001234567890120",
    ),
    (
        "imei",
        "IMEI urządzenia: 15 cyfr + Luhn",
        "imei:356938035643809",
    ),
    (
        "satphone",
        "Numer telefonu satelitarnego (dowolna sieć)",
        "satphone:+881612345678",
    ),
    ("iridium", "Numer Iridium (+8816/+8817)", "iridium:+881612345678"),
    (
        "globalstar",
        "Numer Globalstar (+8818/+8819)",
        "globalstar:+881812345678",
    ),
    ("inmarsat", "Numer Inmarsat (+870)", "inmarsat:+870123456789"),
    ("thuraya", "Numer Thuraya (+88216)", "thuraya:+882161234567"),
    ("isn", "Inmarsat Serial Number: 9-15 cyfr", "isn:123456789"),
    ("esn", "ESN terminala satelitarnego: 8 hex", "esn:A1B2C3D4"),
    (
        "meid",
        "MEID terminala satelitarnego: 14 hex",
        "meid:A1000012345678",
    ),
    (
        "sip",
        "SIP: uzytkownik@domena[:port], maks. 45 znaków",
        "sip:armani@pbx.local",
    ),
    (
        "xcap",
        "XCAP (RFC 4825): uzytkownik@domena, maks. 45 znaków",
        "xcap:armani@example.org",
    ),
    ("p25", "P25 Unit ID: 1..16777215", "p25:1234567"),
    ("mdc1200", "MDC1200 ANI: 4 hex", "mdc1200:1A2B"),
    (
        "fleetsync",
        "Fleetsync: flota-jednostka",
        "fleetsync:100-1234",
    ),
    ("nxdn", "NXDN Unit ID: liczba >0, maks. 8 cyfr", "nxdn:1234"),
    ("dmr", "DMR Radio ID: liczba >0, maks. 8 cyfr", "dmr:2601234"),
    (
        "mqtt",
        "IoT właściciela: broker MQTT host[:port][/sciezka]",
        "mqtt:broker.local",
    ),
    (
        "coap",
        "IoT właściciela: urządzenie CoAP host[:port][/sciezka]",
        "coap:czujnik.local",
    ),
    (
        "rtsp",
        "IoT właściciela: kamera RTSP host[:port][/sciezka]",
        "rtsp:kamera.local/stream1",
    ),
    (
        "onvif",
        "IoT właściciela: kamera ONVIF host[:port][/sciezka]",
        "onvif:kamera.local",
    ),
    (
        "modbus",
        "IoT właściciela: Modbus host[:port][/jednostka 0-247]",
        "modbus:plc.local/1",
    ),
    (
        "bacnet",
        "IoT właściciela: BACnet host[:port][/instance 0-4194303]",
        "bacnet:sterownik.local/1234",
    ),
    (
        "upnp",
        "IoT właściciela: urządzenie UPnP host[:port][/sciezka]",
        "upnp:router.local",
    ),
    (
        "telnet",
        "IoT właściciela: urządzenie Telnet host[:port][/sciezka]",
        "telnet:urzadzenie.local",
    ),
    (
        "phone",
        "Telefon E.164 — tylko opcjonalne ID alternatywne",
        "phone:+48600100200",
    ),
    (
        "msisdn",
        "MSISDN E.164 — tylko opcjonalne ID alternatywne",
        "msisdn:+48600100200",
    ),
];

/// Nazwy typów ID z katalogu, w kolejności katalogu.
pub fn list_network_id_types() -> Vec<&'static str> {
    ID_TYPE_CATALOG.iter().map(|(kind, _, _)| *kind).collect()
}

/// Prefiksy typów przyjmowane na wejściu (kanoniczne + aliasy).
const TYPED_KINDS: &[&str] = &[
    "mac",
    "ip",
    "pager",
    "capcode",
    "flex",
    "twotone",
    "aprs",
    "meshtastic",
    "lora",
    "deveui",
    "bluetooth",
    "ble",
    "zigbee",
    "thread",
    "nfc",
    "rfid",
    "imsi",
    "iccid",
    "imei",
    "satphone",
    "iridium",
    "globalstar",
    "inmarsat",
    "thuraya",
    "isn",
    "esn",
    "meid",
    "sip",
    "xcap",
    "p25",
    "mdc1200",
    "fleetsync",
    "nxdn",
    "dmr",
    "mqtt",
    "coap",
    "rtsp",
    "onvif",
    "modbus",
    "bacnet",
    "upnp",
    "telnet",
    "phone",
    "msisdn",
];

/// Typy w postaci kanonicznej z prefiksem `typ:` (MAC i IP są
/// kanonicznie gołe, bez prefiksu).
const CANONICAL_PREFIX_KINDS: &[&str] = &[
    "pager",
    "flex",
    "twotone",
    "aprs",
    "meshtastic",
    "lora",
    "bluetooth",
    "zigbee",
    "thread",
    "nfc",
    "rfid",
    "imsi",
    "iccid",
    "imei",
    "satphone",
    "iridium",
    "globalstar",
    "inmarsat",
    "thuraya",
    "isn",
    "esn",
    "meid",
    "sip",
    "xcap",
    "p25",
    "mdc1200",
    "fleetsync",
    "nxdn",
    "dmr",
    "mqtt",
    "coap",
    "rtsp",
    "onvif",
    "modbus",
    "bacnet",
    "upnp",
    "telnet",
    "phone",
    "msisdn",
];

fn luhn_ok(digits: &str) -> bool {
    let mut total: u32 = 0;
    for (index, ch) in digits.chars().rev().enumerate() {
        let mut digit = match ch.to_digit(10) {
            Some(digit) => digit,
            None => return false,
        };
        if index % 2 == 1 {
            digit *= 2;
            if digit > 9 {
                digit -= 9;
            }
        }
        total += digit;
    }
    !digits.is_empty() && total % 10 == 0
}

fn digits_only(value: &str) -> String {
    value
        .chars()
        .filter(|c| !c.is_whitespace() && *c != '-')
        .collect()
}

fn is_digits(value: &str, min: usize, max: usize) -> bool {
    (min..=max).contains(&value.len())
        && value.chars().all(|c| c.is_ascii_digit())
}

/// Numer telefonu / MSISDN w postaci E.164, np. `+48600100200`.
///
/// Przyjmuje też prefiks `phone:`/`msisdn:` (postać kanoniczna
/// alternatywnego ID) oraz polski numer 9-cyfrowy bez
/// kierunkowego (dostaje +48) i zapis `00...` zamiast `+...`.
/// Telefon jest opcjonalny — ta funkcja tylko waliduje numer,
/// gdy użytkownik zdecyduje się go podać.
pub fn normalize_phone_number(
    value: &str,
) -> Result<String, NetworkIdError> {
    let original = value.trim();
    let mut raw = original;
    let lowered = original.to_lowercase();
    for kind in ["phone", "msisdn"] {
        for separator in [':', '='] {
            let prefix = format!("{kind}{separator}");
            if lowered.starts_with(&prefix) {
                raw = original[prefix.len()..].trim();
            }
        }
    }
    let cleaned: String = raw
        .chars()
        .filter(|c| !c.is_whitespace() && !matches!(c, '-' | '(' | ')' | '.'))
        .collect();
    let candidate = if is_digits(&cleaned, 9, 9) {
        // Polski numer bez kierunkowego.
        format!("+48{cleaned}")
    } else if let Some(rest) = cleaned.strip_prefix("00") {
        format!("+{rest}")
    } else {
        cleaned
    };
    let valid = candidate.strip_prefix('+').is_some_and(|digits| {
        is_digits(digits, 7, 15) && !digits.starts_with('0')
    });
    if valid {
        Ok(candidate)
    } else {
        Err(NetworkIdError::InvalidPhone(original.to_string()))
    }
}

fn normalize_mac(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let parts: Vec<&str> = raw.split(|c| c == ':' || c == '-').collect();
    let valid = parts.len() == 6
        && parts.iter().all(|part| {
            part.len() == 2
                && part.chars().all(|c| c.is_ascii_hexdigit())
        });
    if valid {
        Ok(parts
            .iter()
            .map(|part| part.to_uppercase())
            .collect::<Vec<_>>()
            .join(":"))
    } else {
        Err(NetworkIdError::InvalidNetworkId(original.to_string()))
    }
}

fn normalize_ip(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    // Podstawowa walidacja v4/v6 przez bibliotekę standardową;
    // postać kanoniczna to skompresowany zapis adresu.
    raw.trim()
        .parse::<IpAddr>()
        .map(|ip| ip.to_string())
        .map_err(|_| {
            NetworkIdError::InvalidNetworkId(original.to_string())
        })
}

/// Hex ID o dozwolonych długościach (LoRa/Zigbee/Thread/NFC/
/// RFID): separatory `:`/`-` i białe znaki usuwane, postać
/// kanoniczna `typ:<HEX WIELKIMI>`.
fn normalize_hex_id(
    kind: &str,
    raw: &str,
    original: &str,
    lengths: &[usize],
) -> Result<String, NetworkIdError> {
    let hex: String = raw
        .trim()
        .chars()
        .filter(|c| !c.is_whitespace() && *c != ':' && *c != '-')
        .collect();
    if lengths.contains(&hex.len())
        && hex.chars().all(|c| c.is_ascii_hexdigit())
    {
        Ok(format!("{kind}:{}", hex.to_uppercase()))
    } else {
        Err(NetworkIdError::InvalidNetworkId(original.to_string()))
    }
}

/// Częstotliwość two-tone jako liczba dziesiątych Hz (bez f64,
/// żeby formatowanie nie dało np. 871.5000001): część całkowita
/// + opcjonalnie 1 miejsce po przecinku/kropce, zakres
/// 250-3500 Hz.
fn parse_frequency_tenths(raw: &str) -> Option<u32> {
    let raw = raw.trim();
    let (whole, fraction) = match raw.split_once(|c| c == '.' || c == ',')
    {
        Some((whole, fraction)) => (whole, Some(fraction)),
        None => (raw, None),
    };
    if !is_digits(whole, 1, 4) {
        return None;
    }
    let whole: u32 = whole.parse().ok()?;
    let fraction: u32 = match fraction {
        None => 0,
        Some(fraction) if is_digits(fraction, 1, 1) => {
            fraction.parse().ok()?
        }
        Some(_) => return None,
    };
    let tenths = whole * 10 + fraction;
    if (2500..=35000).contains(&tenths) {
        Some(tenths)
    } else {
        None
    }
}

/// Dziesiąte Hz -> zapis kanoniczny bez zbędnego `.0`,
/// formatowany ręcznie z części całkowitej i ułamkowej.
fn format_frequency_tenths(tenths: u32) -> String {
    if tenths % 10 == 0 {
        format!("{}", tenths / 10)
    } else {
        format!("{}.{}", tenths / 10, tenths % 10)
    }
}

fn normalize_twotone(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    let (freq_a, freq_b) = raw.split_once('-').ok_or_else(invalid)?;
    let freq_a = parse_frequency_tenths(freq_a).ok_or_else(invalid)?;
    let freq_b = parse_frequency_tenths(freq_b).ok_or_else(invalid)?;
    if freq_a == freq_b {
        return Err(invalid());
    }
    Ok(format!(
        "twotone:{}-{}",
        format_frequency_tenths(freq_a),
        format_frequency_tenths(freq_b)
    ))
}

fn normalize_aprs(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    let raw = raw.trim();
    let (callsign, ssid) = match raw.split_once('-') {
        Some((callsign, ssid)) => (callsign, Some(ssid)),
        None => (raw, None),
    };
    let callsign_ok = (3..=7).contains(&callsign.len())
        && callsign.chars().all(|c| c.is_ascii_alphanumeric())
        && callsign.chars().any(|c| c.is_ascii_digit());
    if !callsign_ok {
        return Err(invalid());
    }
    let suffix = match ssid {
        None => String::new(),
        Some(ssid) if is_digits(ssid, 1, 2) => {
            let ssid: u32 = ssid.parse().map_err(|_| invalid())?;
            if ssid > 15 {
                return Err(invalid());
            }
            format!("-{ssid}")
        }
        Some(_) => return Err(invalid()),
    };
    Ok(format!("aprs:{}{suffix}", callsign.to_uppercase()))
}

fn normalize_meshtastic(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let hex = raw.trim().strip_prefix('!').unwrap_or(raw.trim());
    if hex.len() == 8 && hex.chars().all(|c| c.is_ascii_hexdigit()) {
        Ok(format!("meshtastic:!{}", hex.to_lowercase()))
    } else {
        Err(NetworkIdError::InvalidNetworkId(original.to_string()))
    }
}

/// SIP jak w mindshare_dispatch.py: `uzytkownik@domena[:port]`,
/// domena małymi literami, port 1-65535, całość maks. 45 znaków
/// (nagłówek pakietu mieści 45 bajtów network_id). XCAP
/// (RFC 4825) ma tę samą walidację, ale format
/// `xcap:uzytkownik@domena` bez portu; sam klient XCAP
/// (resource-lists/pres-rules) jest w module `crate::xcap`.
fn normalize_user_at_host(
    kind: &str,
    raw: &str,
    original: &str,
    allow_port: bool,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    let (user, host_port) = raw.trim().split_once('@').ok_or_else(invalid)?;
    let user_ok = !user.is_empty()
        && user.chars().all(|c| {
            c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '%' | '+' | '-')
        });
    if !user_ok {
        return Err(invalid());
    }
    let (host, port) = match host_port.split_once(':') {
        Some((host, port)) if allow_port => (host, Some(port)),
        // Bez portu (XCAP) dwukropek w domenie to błąd formatu:
        // host z ':' nie przejdzie walidacji znaków niżej.
        _ => (host_port, None),
    };
    let host_ok = !host.is_empty()
        && host
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-'));
    if !host_ok {
        return Err(invalid());
    }
    let suffix = match port {
        None => String::new(),
        Some(port) if is_digits(port, 1, 5) => {
            let port: u32 = port.parse().map_err(|_| invalid())?;
            if !(1..=65535).contains(&port) {
                return Err(invalid());
            }
            format!(":{port}")
        }
        Some(_) => return Err(invalid()),
    };
    let canonical =
        format!("{kind}:{user}@{}{suffix}", host.to_lowercase());
    if canonical.len() > 45 {
        return Err(invalid());
    }
    Ok(canonical)
}

fn normalize_p25(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    let raw = raw.trim();
    let unit: u32 = if let Some(hex) = raw
        .strip_prefix("0x")
        .or_else(|| raw.strip_prefix("0X"))
    {
        if hex.is_empty() || !hex.chars().all(|c| c.is_ascii_hexdigit()) {
            return Err(invalid());
        }
        u32::from_str_radix(hex, 16).map_err(|_| invalid())?
    } else if is_digits(raw, 1, 8) {
        raw.parse().map_err(|_| invalid())?
    } else {
        return Err(invalid());
    };
    if (1..=16777215).contains(&unit) {
        Ok(format!("p25:{unit}"))
    } else {
        Err(invalid())
    }
}

fn normalize_fleetsync(
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    let (fleet, unit) = raw
        .trim()
        .split_once(|c| c == '-' || c == '/')
        .ok_or_else(invalid)?;
    if !is_digits(fleet, 1, 3) || !is_digits(unit, 1, 4) {
        return Err(invalid());
    }
    let fleet: u32 = fleet.parse().map_err(|_| invalid())?;
    let unit: u32 = unit.parse().map_err(|_| invalid())?;
    Ok(format!("fleetsync:{fleet}-{unit}"))
}

/// NXDN Unit ID / DMR Radio ID: liczba dziesiętna >0,
/// maks. 8 cyfr (zera wiodące znikają w postaci kanonicznej).
fn normalize_decimal_radio_id(
    kind: &str,
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    let raw = raw.trim();
    if !is_digits(raw, 1, 8) {
        return Err(invalid());
    }
    let unit: u32 = raw.parse().map_err(|_| invalid())?;
    if unit == 0 {
        return Err(invalid());
    }
    Ok(format!("{kind}:{unit}"))
}

/// Typy ID satelitarnych (jak `SATELLITE_ID_TYPES`
/// w sat_telephony.py).
pub const SATELLITE_ID_TYPES: &[&str] = &[
    "satphone",
    "iridium",
    "globalstar",
    "inmarsat",
    "thuraya",
    "isn",
    "esn",
    "meid",
];

/// Sieci satelitarne: (nazwa, prefiksy E.164 bez `+`,
/// min/max cyfr abonenta po prefiksie) — jak
/// `SATELLITE_NETWORKS` w sat_telephony.py.
const SATELLITE_NETWORKS: &[(&str, &[&str], usize, usize)] = &[
    ("iridium", &["8816", "8817"], 8, 8),
    ("globalstar", &["8818", "8819"], 8, 12),
    ("inmarsat", &["870"], 9, 12),
    ("thuraya", &["88216"], 7, 9),
];

/// Nazwa sieci satelitarnej dla numeru E.164 albo `None`
/// (jak `detect_satellite_network` w sat_telephony.py):
/// Iridium +8816/+8817, Globalstar +8818/+8819,
/// Inmarsat +870, Thuraya +88216, z długością numeru
/// abonenta właściwą dla sieci.
pub fn detect_satellite_network(number: &str) -> Option<&'static str> {
    let cleaned: String = number
        .trim()
        .chars()
        .filter(|c| !c.is_whitespace() && !matches!(c, '-' | '(' | ')'))
        .collect();
    let digits = cleaned.trim_start_matches('+');
    if digits.is_empty() || !digits.chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    for &(name, prefixes, low, high) in SATELLITE_NETWORKS {
        for prefix in prefixes {
            if let Some(rest) = digits.strip_prefix(prefix) {
                if (low..=high).contains(&rest.len()) {
                    return Some(name);
                }
            }
        }
    }
    None
}

/// Kanoniczna postać identyfikatora satelitarnego albo błąd
/// (jak `normalize_satellite_id` w sat_telephony.py):
/// `esn:` 8 hex wielkimi, `meid:` 14 hex wielkimi,
/// `isn:` 9-15 cyfr, a dla numerów E.164 konkretna sieć
/// (`iridium:`/`globalstar:`/`inmarsat:`/`thuraya:`) odrzuca
/// numer innej sieci, `satphone:` przyjmuje dowolną sieć
/// satelitarną (ale nie zwykły numer telefonu). Spacje,
/// myślniki i nawiasy w wejściu są usuwane.
pub fn normalize_satellite_id(
    kind: &str,
    raw: &str,
) -> Result<String, NetworkIdError> {
    let kind = kind.to_lowercase();
    let original = format!("{kind}:{raw}");
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.clone());
    let value: String = raw
        .trim()
        .chars()
        .filter(|c| !c.is_whitespace() && !matches!(c, '-' | '(' | ')'))
        .collect();
    match kind.as_str() {
        "esn" => {
            if value.len() == 8
                && value.chars().all(|c| c.is_ascii_hexdigit())
            {
                Ok(format!("esn:{}", value.to_uppercase()))
            } else {
                Err(invalid())
            }
        }
        "meid" => {
            if value.len() == 14
                && value.chars().all(|c| c.is_ascii_hexdigit())
            {
                Ok(format!("meid:{}", value.to_uppercase()))
            } else {
                Err(invalid())
            }
        }
        "isn" => {
            let digits = value.trim_start_matches('+');
            if is_digits(digits, 9, 15) {
                Ok(format!("isn:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "satphone" | "iridium" | "globalstar" | "inmarsat"
        | "thuraya" => {
            let value = if value.starts_with('+') {
                value
            } else {
                format!("+{value}")
            };
            // E.164: +[1-9] i łącznie 7-15 cyfr.
            let e164_ok = value.strip_prefix('+').is_some_and(|digits| {
                is_digits(digits, 7, 15) && !digits.starts_with('0')
            });
            if !e164_ok {
                return Err(invalid());
            }
            match detect_satellite_network(&value) {
                None => Err(invalid()),
                Some(detected)
                    if kind != "satphone" && detected != kind =>
                {
                    Err(invalid())
                }
                Some(_) => Ok(format!("{kind}:{value}")),
            }
        }
        _ => Err(invalid()),
    }
}

/// Typy ID IoT właściciela (jak `IOT_ID_TYPES`
/// w iot_catalog.py).
pub const IOT_ID_TYPES: &[&str] = &[
    "mqtt", "coap", "rtsp", "onvif", "modbus", "bacnet", "upnp",
    "telnet",
];

/// Domyślne porty protokołów IoT, pomijane w postaci
/// kanonicznej (jak `IOT_DEFAULT_PORTS` w iot_catalog.py).
pub const IOT_DEFAULT_PORTS: &[(&str, u16)] = &[
    ("mqtt", 1883),
    ("coap", 5683),
    ("rtsp", 554),
    ("onvif", 80),
    ("modbus", 502),
    ("bacnet", 47808),
    ("upnp", 1900),
    ("telnet", 23),
];

/// Postać skompresowana IPv6 jak `ipaddress` w Pythonie
/// (najdłuższy ciąg zerowych hekstetów jako `::`, hekstety
/// hex małymi bez zer wiodących; adres mapowany z IPv4 też
/// hekstetami, np. `::ffff:c0a8:101`, inaczej niż Display
/// std).
fn format_ipv6_compressed(addr: std::net::Ipv6Addr) -> String {
    let segments = addr.segments();
    let (mut best_start, mut best_len) = (usize::MAX, 0usize);
    let (mut run_start, mut run_len) = (0usize, 0usize);
    for (index, segment) in segments.iter().enumerate() {
        if *segment == 0 {
            if run_len == 0 {
                run_start = index;
            }
            run_len += 1;
            if run_len > best_len {
                best_start = run_start;
                best_len = run_len;
            }
        } else {
            run_len = 0;
        }
    }
    if best_len < 2 {
        best_start = usize::MAX;
        best_len = 0;
    }
    let mut parts: Vec<String> = Vec::new();
    let mut index = 0;
    while index < segments.len() {
        if index == best_start {
            parts.push(String::new());
            if index == 0 {
                parts.push(String::new());
            }
            index += best_len;
            if index >= segments.len() {
                parts.push(String::new());
            }
        } else {
            parts.push(format!("{:x}", segments[index]));
            index += 1;
        }
    }
    parts.join(":")
}

/// Host ID IoT: adres IP (postać skompresowana jak
/// `ipaddress` w Pythonie, IPv6 też ze strefą `%eth0`)
/// albo nazwa DNS małymi literami. Nazwa: etykiety 1-63
/// znaki alfanumeryczne/myślniki, etykieta nie zaczyna się
/// ani nie kończy myślnikiem, całość maks. 253 znaki
/// (odpowiednik `_HOST_RE` z iot_catalog.py).
fn validate_iot_host(
    host: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    if host.is_empty()
        || host.contains('@')
        || host.chars().any(|c| c.is_whitespace())
    {
        return Err(invalid());
    }
    if let Ok(ip) = host.parse::<IpAddr>() {
        return Ok(match ip {
            IpAddr::V4(ip) => ip.to_string(),
            IpAddr::V6(ip) => format_ipv6_compressed(ip),
        });
    }
    // IPv6 ze strefą (scope id), np. fe80::1%eth0: Python
    // ipaddress przyjmuje, std nie parsuje.
    if let Some((addr, scope)) = host.split_once('%') {
        if !scope.is_empty() && !scope.contains('%') {
            if let Ok(ip) = addr.parse::<std::net::Ipv6Addr>() {
                return Ok(format!(
                    "{}%{scope}",
                    format_ipv6_compressed(ip)
                ));
            }
        }
    }
    let name_ok = host.len() <= 253
        && host.split('.').all(|label| {
            (1..=63).contains(&label.len())
                && label
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || c == '-')
                && label
                    .chars()
                    .next()
                    .is_some_and(|c| c.is_ascii_alphanumeric())
                && label
                    .chars()
                    .last()
                    .is_some_and(|c| c.is_ascii_alphanumeric())
        });
    if name_ok {
        Ok(host.to_lowercase())
    } else {
        Err(invalid())
    }
}

/// Ścieżka ID IoT wg `_PATH_RE` z iot_catalog.py: segmenty
/// `[A-Za-z0-9._~-]+` rozdzielone pojedynczym `/`.
fn iot_path_ok(path: &str) -> bool {
    !path.is_empty()
        && path.split('/').all(|segment| {
            !segment.is_empty()
                && segment.chars().all(|c| {
                    c.is_ascii_alphanumeric()
                        || matches!(c, '.' | '_' | '~' | '-')
                })
        })
}

/// Postać kanoniczna ID IoT albo błąd (jak
/// `normalize_iot_id` w iot_catalog.py). Format
/// `rodzaj:host[:port][/sciezka]`: bez `@` (poświadczenia
/// zabronione) i bez spacji, opcjonalny prefiks `//`
/// (postać URL), port 1-65535 z domyślnym pomijanym
/// w postaci kanonicznej, dla `modbus` po `/` adres
/// jednostki 0-247, dla `bacnet` po `/` Device Instance
/// 0-4194303, pozostałe ścieżki wg `_PATH_RE`. Całość musi
/// być ASCII i mieścić się w 45 znakach nagłówka pakietu.
/// Służy identyfikacji własnych urządzeń właściciela;
/// wpis do książki nie daje prawa połączenia bez
/// friend+enabled i akceptacji.
pub fn normalize_iot_id(
    kind: &str,
    raw: &str,
) -> Result<String, NetworkIdError> {
    let original = format!("{kind}:{raw}");
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.clone());
    if !IOT_ID_TYPES.contains(&kind) {
        return Err(invalid());
    }
    let mut text = raw.trim();
    if let Some(rest) = text.strip_prefix("//") {
        text = rest;
    }
    if text.is_empty()
        || text.chars().any(|c| c.is_whitespace())
        || text.contains('@')
    {
        return Err(invalid());
    }
    let (hostport, path) = match text.split_once('/') {
        Some((hostport, path)) => (hostport, path),
        None => (text, ""),
    };
    // Jak w Pythonie: ostatni dwukropek oddziela port, chyba
    // że host jest IPv6 w nawiasach ([::1]:1883) albo gołym
    // IPv6 bez portu (mqtt:::1).
    let (host, port_text) = match hostport.rsplit_once(':') {
        None => (hostport, ""),
        Some((host, port_text))
            if host.starts_with('[') && host.ends_with(']') =>
        {
            (&host[1..host.len() - 1], port_text)
        }
        Some((host, _)) if host.contains(':') => (hostport, ""),
        Some((host, port_text)) => (host, port_text),
    };
    let host = validate_iot_host(host, &original)?;
    let mut port: Option<u32> = None;
    if !port_text.is_empty() {
        if !port_text.chars().all(|c| c.is_ascii_digit()) {
            return Err(invalid());
        }
        let parsed: u32 = port_text.parse().map_err(|_| invalid())?;
        if !(1..=65535).contains(&parsed) {
            return Err(invalid());
        }
        port = Some(parsed);
    }
    let mut suffix = String::new();
    if !path.is_empty() {
        match kind {
            "modbus" | "bacnet" => {
                let max: u32 = if kind == "modbus" {
                    247
                } else {
                    4194303
                };
                if !path.chars().all(|c| c.is_ascii_digit()) {
                    return Err(invalid());
                }
                let unit: u32 =
                    path.parse().map_err(|_| invalid())?;
                if unit > max {
                    return Err(invalid());
                }
                suffix = format!("/{unit}");
            }
            _ if iot_path_ok(path) => {
                suffix = format!("/{path}");
            }
            _ => return Err(invalid()),
        }
    }
    let default_port = IOT_DEFAULT_PORTS
        .iter()
        .find(|(name, _)| *name == kind)
        .map(|(_, port)| u32::from(*port));
    let port_part = match port {
        Some(port) if Some(port) != default_port => {
            format!(":{port}")
        }
        _ => String::new(),
    };
    let canonical = format!("{kind}:{host}{port_part}{suffix}");
    if !canonical.is_ascii() || canonical.len() > 45 {
        return Err(invalid());
    }
    Ok(canonical)
}

fn normalize_typed(
    kind: &str,
    raw: &str,
    original: &str,
) -> Result<String, NetworkIdError> {
    let invalid =
        || NetworkIdError::InvalidNetworkId(original.to_string());
    match kind {
        "mac" => normalize_mac(raw.trim(), original),
        "ip" => normalize_ip(raw, original),
        "phone" | "msisdn" => Ok(format!(
            "{kind}:{}",
            normalize_phone_number(raw)?
        )),
        "pager" | "capcode" => {
            // Capcode/RIC: 1-7 cyfr, zera wiodące zachowane.
            let digits = digits_only(raw.trim());
            if is_digits(&digits, 1, 7) {
                Ok(format!("pager:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "flex" => {
            let digits = digits_only(raw.trim());
            if is_digits(&digits, 7, 10) {
                Ok(format!("flex:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "twotone" => normalize_twotone(raw, original),
        "aprs" => normalize_aprs(raw, original),
        "meshtastic" => normalize_meshtastic(raw, original),
        "lora" | "deveui" => {
            normalize_hex_id("lora", raw, original, &[16])
        }
        "bluetooth" | "ble" => Ok(format!(
            "bluetooth:{}",
            normalize_mac(raw.trim(), original)?
        )),
        "zigbee" => normalize_hex_id("zigbee", raw, original, &[16]),
        "thread" => normalize_hex_id("thread", raw, original, &[16]),
        "nfc" => normalize_hex_id("nfc", raw, original, &[8, 14, 20]),
        "rfid" => normalize_hex_id("rfid", raw, original, &[16, 24, 32]),
        "imsi" => {
            let digits = digits_only(raw.trim());
            if is_digits(&digits, 14, 15) {
                Ok(format!("imsi:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "iccid" => {
            let digits = digits_only(raw.trim());
            if is_digits(&digits, 19, 20) && luhn_ok(&digits) {
                Ok(format!("iccid:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "imei" => {
            let digits = digits_only(raw.trim());
            if is_digits(&digits, 15, 15) && luhn_ok(&digits) {
                Ok(format!("imei:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "sip" => normalize_user_at_host("sip", raw, original, true),
        "xcap" => normalize_user_at_host("xcap", raw, original, false),
        "p25" => normalize_p25(raw, original),
        "mdc1200" => {
            let digits = raw.trim().to_uppercase();
            let digits = digits.strip_prefix("0X").unwrap_or(&digits);
            if digits.len() == 4
                && digits.chars().all(|c| c.is_ascii_hexdigit())
            {
                Ok(format!("mdc1200:{digits}"))
            } else {
                Err(invalid())
            }
        }
        "fleetsync" => normalize_fleetsync(raw, original),
        "nxdn" | "dmr" => normalize_decimal_radio_id(kind, raw, original),
        "satphone" | "iridium" | "globalstar" | "inmarsat"
        | "thuraya" | "isn" | "esn" | "meid" => {
            normalize_satellite_id(kind, raw)
                .map_err(|_| invalid())
        }
        "mqtt" | "coap" | "rtsp" | "onvif" | "modbus" | "bacnet"
        | "upnp" | "telnet" => {
            normalize_iot_id(kind, raw).map_err(|_| invalid())
        }
        _ => Err(invalid()),
    }
}

/// Normalizuje ID użytkownika do postaci kanonicznej.
///
/// Podstawowe ID to adres sieciowy z katalogu typów ID
/// ([`ID_TYPE_CATALOG`]: MAC/IP/pager/flex/twotone/aprs/
/// meshtastic/lora/bluetooth/zigbee/thread/nfc/rfid/
/// imsi/iccid/imei/satphone/iridium/globalstar/inmarsat/
/// thuraya/isn/esn/meid/sip/xcap/p25/mdc1200/fleetsync/nxdn/
/// dmr/mqtt/coap/rtsp/onvif/modbus/bacnet/upnp/telnet);
/// `phone:`/`msisdn:`/gołe `+48...` normalizują się do postaci
/// alternatywnej `phone:+48...`/`msisdn:+48...`, ale nie są
/// podstawowym ID (patrz [`is_primary_network_id`]). Goły
/// numer satelitarny (`+8816...` itd.) normalizuje się do
/// podstawowego `satphone:+8816...`, jak w Pythonie.
pub fn normalize_network_id(
    value: &str,
) -> Result<String, NetworkIdError> {
    let value = value.trim();
    if value.is_empty() {
        return Err(NetworkIdError::InvalidNetworkId(
            value.to_string(),
        ));
    }
    // Prefiks typu: "mac:", "pager=", ... Pierwszy segment MAC-a
    // ani IPv6 nie jest nazwą typu, więc nie ma kolizji.
    if let Some((kind, raw)) = value.split_once(|c| c == ':' || c == '=') {
        let kind = kind.trim().to_lowercase();
        if TYPED_KINDS.contains(&kind.as_str()) {
            return normalize_typed(&kind, raw, value);
        }
    }
    if value.starts_with('+') {
        // Goły numer satelitarny to podstawowe ID satphone:,
        // nie alternatywny telefon (jak w Pythonie).
        if detect_satellite_network(value).is_some() {
            return normalize_satellite_id("satphone", value)
                .map_err(|_| {
                    NetworkIdError::InvalidNetworkId(
                        value.to_string(),
                    )
                });
        }
        return Ok(format!(
            "phone:{}",
            normalize_phone_number(value)?
        ));
    }
    // Gołe !<8 hex> to jednoznacznie Meshtastic.
    if value.starts_with('!') {
        return normalize_meshtastic(value, value);
    }
    if let Ok(mac) = normalize_mac(value, value) {
        return Ok(mac);
    }
    if let Ok(ip) = normalize_ip(value, value) {
        return Ok(ip);
    }
    Err(NetworkIdError::InvalidNetworkId(value.to_string()))
}

/// Typ ID z katalogu: mac/ip/pager/flex/twotone/aprs/
/// meshtastic/lora/bluetooth/zigbee/thread/nfc/rfid/
/// imsi/iccid/imei/satphone/iridium/globalstar/inmarsat/
/// thuraya/isn/esn/meid/sip/xcap/p25/mdc1200/fleetsync/nxdn/
/// dmr/mqtt/coap/rtsp/onvif/modbus/bacnet/upnp/telnet/
/// phone/msisdn (aliasy capcode/deveui/ble dają typ kanoniczny).
pub fn network_id_type(
    value: &str,
) -> Result<&'static str, NetworkIdError> {
    let canonical = normalize_network_id(value)?;
    for &kind in CANONICAL_PREFIX_KINDS {
        if canonical.starts_with(&format!("{kind}:")) {
            return Ok(kind);
        }
    }
    if normalize_mac(&canonical, &canonical).is_ok() {
        Ok("mac")
    } else {
        Ok("ip")
    }
}

/// Czy ID jest podstawowym ID (adresem sieciowym z katalogu
/// typów ID, na równi z MAC).
///
/// `false` dla telefonu (`phone:`/`msisdn:`/gołe `+48...`) —
/// telefon to tylko opcjonalne ID alternatywne — oraz dla
/// wartości nieprawidłowych.
pub fn is_primary_network_id(value: &str) -> bool {
    matches!(
        network_id_type(value),
        Ok(kind) if kind != "phone" && kind != "msisdn"
    )
}

/// Numer E.164 z alternatywnego ID `phone:`/`msisdn:` (albo
/// gołego `+48...`); `None` dla podstawowych adresów sieciowych.
pub fn phone_from_network_id(value: &str) -> Option<String> {
    let canonical = normalize_network_id(value).ok()?;
    for kind in ["phone", "msisdn"] {
        if let Some(number) = canonical.strip_prefix(&format!("{kind}:")) {
            return Some(number.to_string());
        }
    }
    None
}
