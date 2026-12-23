// Identyfikatory użytkownika (reguła ID z 2026-12-23).
//
// Podstawowe ID użytkownika to adres sieciowy: MAC, IP, pager/capcode,
// FLEX, two-tone, APRS, Meshtastic, LoRa, Bluetooth, Zigbee, Thread,
// NFC, RFID, IMSI/ICCID/IMEI, satelitarne (satphone/Iridium/Globalstar/
// Inmarsat/Thuraya/ISN/ESN/MEID), SIP, XCAP, radiowe (P25/MDC1200/
// Fleetsync/NXDN/DMR) i IoT lokalnego właściciela (własne urządzenia; MQTT/CoAP/RTSP/ONVIF/Modbus/
// BACnet/UPnP/Telnet) — jak pager bez numeru telefonu: konto i wpis
// w książce adresowej działają bez telefonu. Każdy typ ma walidację
// formatu i jedną postać kanoniczną (tę samą co w Pythonie i Rust);
// katalog typów z przykładami: ID_TYPE_CATALOG / listNetworkIdTypes().
//
// Numer telefonu to tylko OPCJONALNE alternatywne ID: użytkownik może
// ustawić własny numer, a inny może wpisać go przy kontakcie
// i rozpoznawać/łączyć po numerze tak samo jak po adresie sieciowym.
// Telefon nigdy nie jest wymagany i nie zastępuje adresu sieciowego;
// samo ID (także capcode pagera) nie daje prawa połączenia obcemu
// (friend+enabled i akceptacja bez zmian). ID nie trafia do telemetrii.
//
// Odpowiednik normalize_network_id / _normalize_phone /
// network_id_type z communicator.py i mindshare_dispatch.py oraz
// normalize_satellite_id z sat_telephony.py i normalize_iot_id
// z iot_catalog.py (walidacja odwzorowana wiernie).

import { isIP } from 'node:net';

const MAC_RE = /^(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$/;

/**
 * Katalog typów ID: typ kanoniczny, opis i przykład w postaci
 * kanonicznej (przykład przechodzi normalizeNetworkId bez zmian).
 * Aliasy wejścia (capcode:, deveui:, ble:) nie są osobnymi typami —
 * normalizują się do pager:/lora:/bluetooth:.
 */
export const ID_TYPE_CATALOG = Object.freeze([
  { type: 'mac', description: 'Adres MAC', example: 'AA:BB:CC:DD:EE:FF' },
  { type: 'ip', description: 'Stały adres IP (IPv4/IPv6)', example: '192.168.1.20' },
  { type: 'pager', description: 'Capcode/RIC pagera POCSAG, 1-7 cyfr, zera wiodące zachowane (alias capcode:)', example: 'pager:0123456' },
  { type: 'flex', description: 'Adres pagera FLEX, 7-10 cyfr', example: 'flex:1234567890' },
  { type: 'twotone', description: 'Two-tone (Quick Call), para tonów 250-3500 Hz', example: 'twotone:871-1050' },
  { type: 'aprs', description: 'Znak wywoławczy APRS z opcjonalnym SSID 0-15', example: 'aprs:SP3ABC-9' },
  { type: 'meshtastic', description: 'Node ID Meshtastic, 8 cyfr hex', example: 'meshtastic:!a1b2c3d4' },
  { type: 'lora', description: 'DevEUI LoRaWAN, 16 cyfr hex (alias deveui:)', example: 'lora:70B3D57ED0001234' },
  { type: 'bluetooth', description: 'Adres MAC Bluetooth/BLE (alias ble:)', example: 'bluetooth:AA:BB:CC:DD:EE:FF' },
  { type: 'zigbee', description: 'EUI-64 Zigbee, 16 cyfr hex', example: 'zigbee:00124B0001ABCDEF' },
  { type: 'thread', description: 'EUI-64 Thread, 16 cyfr hex', example: 'thread:00124B0001ABCDEF' },
  { type: 'nfc', description: 'UID NFC, 8/14/20 cyfr hex', example: 'nfc:04A1B2C3' },
  { type: 'rfid', description: 'EPC RFID, 24 cyfry hex (też 16 i 32)', example: 'rfid:E20000112233445566778899' },
  { type: 'imsi', description: 'IMSI karty SIM, 14-15 cyfr', example: 'imsi:260010123456789' },
  { type: 'iccid', description: 'ICCID karty SIM, 19-20 cyfr z cyfrą Luhn', example: 'iccid:8948001234567890120' },
  { type: 'imei', description: 'IMEI telefonu, 15 cyfr z cyfrą Luhn', example: 'imei:356938035643809' },
  { type: 'satphone', description: 'Numer telefonu satelitarnego (dowolna sieć)', example: 'satphone:+881612345678' },
  { type: 'iridium', description: 'Numer Iridium (+8816/+8817)', example: 'iridium:+881612345678' },
  { type: 'globalstar', description: 'Numer Globalstar (+8818/+8819)', example: 'globalstar:+881812345678' },
  { type: 'inmarsat', description: 'Numer Inmarsat (+870)', example: 'inmarsat:+870123456789' },
  { type: 'thuraya', description: 'Numer Thuraya (+88216)', example: 'thuraya:+882161234567' },
  { type: 'isn', description: 'Inmarsat Serial Number, 9-15 cyfr', example: 'isn:123456789' },
  { type: 'esn', description: 'ESN terminala satelitarnego, 8 znaków hex', example: 'esn:A1B2C3D4' },
  { type: 'meid', description: 'MEID terminala satelitarnego, 14 znaków hex', example: 'meid:A1000012345678' },
  { type: 'sip', description: 'Adres SIP uzytkownik@domena', example: 'sip:armani@pbx.local' },
  { type: 'xcap', description: 'Adres XCAP uzytkownik@domena (RFC 4825), maks. 45 znaków', example: 'xcap:armani@example.com' },
  { type: 'p25', description: 'P25 Unit ID, 1..16777215', example: 'p25:1234567' },
  { type: 'mdc1200', description: 'ANI MDC1200, 4 cyfry hex', example: 'mdc1200:1A2B' },
  { type: 'fleetsync', description: 'Fleetsync flota-jednostka', example: 'fleetsync:100-1234' },
  { type: 'nxdn', description: 'NXDN Unit ID, liczba > 0, maks. 8 cyfr', example: 'nxdn:1234' },
  { type: 'dmr', description: 'DMR Radio ID, liczba > 0, maks. 8 cyfr', example: 'dmr:2601234' },
  { type: 'mqtt', description: 'Broker MQTT właściciela', example: 'mqtt:broker.local' },
  { type: 'coap', description: 'Urządzenie CoAP właściciela', example: 'coap:czujnik.local' },
  { type: 'rtsp', description: 'Kamera RTSP właściciela', example: 'rtsp:kamera.local/stream1' },
  { type: 'onvif', description: 'Kamera ONVIF właściciela', example: 'onvif:kamera.local' },
  { type: 'modbus', description: 'Urządzenie Modbus właściciela, jednostka 0-247', example: 'modbus:plc.local/1' },
  { type: 'bacnet', description: 'Urządzenie BACnet właściciela, Device Instance 0-4194303', example: 'bacnet:sterownik.local/1234' },
  { type: 'upnp', description: 'Urządzenie UPnP właściciela', example: 'upnp:router.local' },
  { type: 'telnet', description: 'Urządzenie Telnet właściciela', example: 'telnet:urzadzenie.local' },
  { type: 'phone', description: 'Numer telefonu E.164 — tylko alternatywne ID', example: 'phone:+48600100200' },
  { type: 'msisdn', description: 'MSISDN E.164 — tylko alternatywne ID', example: 'msisdn:+48600100200' },
].map((entry) => Object.freeze(entry)));

/** Typy kanoniczne z katalogu (bez aliasów capcode/deveui/ble). */
export function listNetworkIdTypes() {
  return ID_TYPE_CATALOG.map((entry) => entry.type);
}

/** Prefiksy rozpoznawane na wejściu: typy kanoniczne i aliasy. */
export const NETWORK_ID_TYPES = Object.freeze([
  'mac', 'ip', 'pager', 'capcode', 'flex', 'twotone', 'aprs',
  'meshtastic', 'lora', 'deveui', 'bluetooth', 'ble', 'zigbee',
  'thread', 'nfc', 'rfid', 'imsi', 'iccid', 'imei',
  'satphone', 'iridium', 'globalstar', 'inmarsat', 'thuraya',
  'isn', 'esn', 'meid',
  'phone', 'msisdn', 'sip', 'xcap', 'p25', 'mdc1200', 'fleetsync',
  'nxdn', 'dmr',
  'mqtt', 'coap', 'rtsp', 'onvif', 'modbus', 'bacnet', 'upnp',
  'telnet',
]);

/** Typy ID satelitarnych (sat_telephony.py: SATELLITE_ID_TYPES). */
export const SATELLITE_ID_TYPES = Object.freeze([
  'satphone', 'iridium', 'globalstar', 'inmarsat', 'thuraya',
  'isn', 'esn', 'meid',
]);

/**
 * Sieci satelitarne: prefiksy E.164 (bez '+') i zakres cyfr
 * abonenta po prefiksie (sat_telephony.py: SATELLITE_NETWORKS).
 */
export const SATELLITE_NETWORKS = Object.freeze({
  iridium: Object.freeze({ prefixes: Object.freeze(['8816', '8817']), subscriberDigits: Object.freeze([8, 8]) }),
  globalstar: Object.freeze({ prefixes: Object.freeze(['8818', '8819']), subscriberDigits: Object.freeze([8, 12]) }),
  inmarsat: Object.freeze({ prefixes: Object.freeze(['870']), subscriberDigits: Object.freeze([9, 12]) }),
  thuraya: Object.freeze({ prefixes: Object.freeze(['88216']), subscriberDigits: Object.freeze([7, 9]) }),
});

/** Typy ID IoT właściciela (iot_catalog.py: IOT_ID_TYPES). */
export const IOT_ID_TYPES = Object.freeze([
  'mqtt', 'coap', 'rtsp', 'onvif', 'modbus', 'bacnet', 'upnp',
  'telnet',
]);

/** Domyślne porty IoT, pomijane w postaci kanonicznej. */
export const IOT_DEFAULT_PORTS = Object.freeze({
  mqtt: 1883,
  coap: 5683,
  rtsp: 554,
  onvif: 80,
  modbus: 502,
  bacnet: 47808,
  upnp: 1900,
  telnet: 23,
});

/** Typy alternatywne: numer telefonu, nigdy podstawowe ID. */
export const ALTERNATIVE_ID_TYPES = Object.freeze(['phone', 'msisdn']);

function luhnOk(digits) {
  let total = 0;
  const reversed = [...digits].reverse();
  for (let index = 0; index < reversed.length; index += 1) {
    let digit = Number(reversed[index]);
    if (index % 2 === 1) {
      digit *= 2;
      if (digit > 9) digit -= 9;
    }
    total += digit;
  }
  return total % 10 === 0;
}

/**
 * Numer telefonu / MSISDN w postaci E.164, np. +48600100200.
 * Polski 9-cyfrowy numer bez kierunkowego dostaje prefiks +48.
 * Akceptuje też zapis z prefiksem phone:/msisdn: (zwraca samo E.164).
 * Nieprawidłowy numer zgłasza Error — telefon jest opcjonalny,
 * ale jeśli jest podany, musi być poprawny.
 */
export function normalizePhoneNumber(value) {
  if (typeof value !== 'string') {
    throw new Error(`Nieprawidłowy numer telefonu/MSISDN: ${value}.`);
  }
  let raw = value.trim();
  const prefixed = /^(?:phone|msisdn)[:=]/i.exec(raw);
  if (prefixed) raw = raw.slice(prefixed[0].length).trim();
  let digits = raw.replace(/[\s\-()]/g, '');
  if (/^\d{9}$/.test(digits)) {
    digits = `+48${digits}`; // polski numer bez kierunkowego
  }
  if (!/^\+[1-9]\d{6,14}$/.test(digits)) {
    throw new Error(
      `Nieprawidłowy numer telefonu/MSISDN: ${JSON.stringify(value)}. `
      + 'Podaj format E.164, np. +48600100200.',
    );
  }
  return digits;
}

function normalizeMac(raw, original) {
  if (!MAC_RE.test(raw)) {
    throw new Error(`Nieprawidłowy adres MAC: ${JSON.stringify(original)}.`);
  }
  return raw.replace(/-/g, ':').toUpperCase();
}

function normalizeIp(raw, original) {
  const version = isIP(raw);
  if (version === 0) {
    throw new Error(`Nieprawidłowy adres IP: ${JSON.stringify(original)}.`);
  }
  if (version === 4) {
    // Jak ipaddress w Pythonie: odrzucamy zera wiodące w oktetach.
    for (const octet of raw.split('.')) {
      if (octet.length > 1 && octet.startsWith('0')) {
        throw new Error(`Nieprawidłowy adres IP: ${JSON.stringify(original)}.`);
      }
    }
    return raw;
  }
  // IPv6: postać kanoniczna (skompresowana, małe litery) przez URL.
  return new URL(`http://[${raw}]/`).hostname.replace(/^\[|\]$/g, '');
}

function normalizePager(raw, original) {
  const digits = raw.replace(/[\s-]/g, '');
  if (!/^\d{1,7}$/.test(digits)) {
    throw new Error(
      `Capcode pagera ma 1-7 cyfr: ${JSON.stringify(original)}.`,
    );
  }
  // Postać kanoniczna: pager:<cyfry>, zera wiodące zachowane
  // (capcode 0123456 to inny adres niż 123456).
  return `pager:${digits}`;
}

function normalizeFlex(raw, original) {
  const digits = raw.replace(/[\s-]/g, '');
  if (!/^\d{7,10}$/.test(digits)) {
    throw new Error(
      `Adres FLEX ma 7-10 cyfr: ${JSON.stringify(original)}.`,
    );
  }
  return `flex:${digits}`;
}

function formatTone(value) {
  // Kanonicznie bez zbędnego .0: 871.0 -> "871", 871.5 -> "871.5".
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

function normalizeTwotone(raw, original) {
  const match = /^(\d+(?:[.,]\d)?)-(\d+(?:[.,]\d)?)$/.exec(raw.trim());
  if (!match) {
    throw new Error(
      `Nieprawidłowe ID two-tone: ${JSON.stringify(original)} `
      + '(oczekiwano twotone:<freqA>-<freqB>, np. twotone:871-1050).',
    );
  }
  const freqA = Number(match[1].replace(',', '.'));
  const freqB = Number(match[2].replace(',', '.'));
  for (const freq of [freqA, freqB]) {
    if (freq < 250 || freq > 3500) {
      throw new Error(
        `Tony two-tone mają 250-3500 Hz: ${JSON.stringify(original)}.`,
      );
    }
  }
  if (freqA === freqB) {
    throw new Error(
      `Tony two-tone muszą być różne (A != B): `
      + `${JSON.stringify(original)}.`,
    );
  }
  return `twotone:${formatTone(freqA)}-${formatTone(freqB)}`;
}

function normalizeAprs(raw, original) {
  const match = /^([A-Za-z0-9]{3,7})(?:-(\d{1,2}))?$/.exec(raw.trim());
  if (!match || !/\d/.test(match[1])) {
    throw new Error(
      `Nieprawidłowy znak APRS: ${JSON.stringify(original)} `
      + '(oczekiwano aprs:SP3ABC albo aprs:SP3ABC-9, znak 3-7 znaków '
      + 'z co najmniej jedną cyfrą, SSID 0-15).',
    );
  }
  const callsign = match[1].toUpperCase();
  if (match[2] === undefined) return `aprs:${callsign}`;
  const ssid = Number(match[2]);
  if (ssid > 15) {
    throw new Error(
      `SSID APRS ma zakres 0-15: ${JSON.stringify(original)}.`,
    );
  }
  return `aprs:${callsign}-${ssid}`;
}

function normalizeMeshtastic(raw, original) {
  const match = /^!?([0-9A-Fa-f]{8})$/.exec(raw.trim());
  if (!match) {
    throw new Error(
      `Node ID Meshtastic ma 8 cyfr hex: ${JSON.stringify(original)} `
      + '(np. meshtastic:!a1b2c3d4).',
    );
  }
  return `meshtastic:!${match[1].toLowerCase()}`;
}

// Hex o stałej długości; separatory :/- usuwane tylko dla LoRa
// (DevEUI bywa zapisywany parami), reszta typów jest ścisła.
function normalizeHex(kind, raw, original, lengths, label, separators = false) {
  const digits = separators ? raw.replace(/[:\-]/g, '') : raw.trim();
  if (!/^[0-9A-Fa-f]+$/.test(digits) || !lengths.includes(digits.length)) {
    throw new Error(
      `${label} ma ${lengths.join('/')} cyfr hex: `
      + `${JSON.stringify(original)}.`,
    );
  }
  return `${kind}:${digits.toUpperCase()}`;
}

function normalizeBluetooth(raw, original) {
  if (!MAC_RE.test(raw.trim())) {
    throw new Error(
      `Nieprawidłowy adres Bluetooth: ${JSON.stringify(original)} `
      + '(oczekiwano bluetooth:AA:BB:CC:DD:EE:FF).',
    );
  }
  return `bluetooth:${normalizeMac(raw.trim(), original)}`;
}

function normalizeSip(raw, original) {
  const match = /^([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)$/
    .exec(raw.trim());
  if (!match) {
    throw new Error(
      `Nieprawidłowy adres SIP: ${JSON.stringify(original)} `
      + '(oczekiwano sip:uzytkownik@domena).',
    );
  }
  return `sip:${match[1]}@${match[2].toLowerCase()}`;
}

function normalizeXcap(raw, original) {
  const match = /^([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)$/
    .exec(raw.trim());
  if (!match) {
    throw new Error(
      `Nieprawidłowy adres XCAP: ${JSON.stringify(original)} `
      + '(oczekiwano xcap:uzytkownik@domena).',
    );
  }
  // Domena kanonicznie małymi literami, nazwa użytkownika bez zmian.
  const canonical = `xcap:${match[1]}@${match[2].toLowerCase()}`;
  if (canonical.length > 45) {
    throw new Error(
      `Adres XCAP ma maks. 45 znaków: ${JSON.stringify(original)}.`,
    );
  }
  return canonical;
}

function normalizeP25(raw, original) {
  const text = raw.trim();
  let unit = null;
  if (/^\d+$/.test(text)) unit = Number(text);
  else if (/^0[xX][0-9A-Fa-f]+$/.test(text)) unit = parseInt(text, 16);
  if (unit === null || unit < 1 || unit > 16777215) {
    throw new Error(
      `P25 Unit ID ma zakres 1..16777215 (dziesiętnie albo 0x): `
      + `${JSON.stringify(original)}.`,
    );
  }
  return `p25:${unit}`;
}

function normalizeMdc1200(raw, original) {
  const digits = raw.trim().toUpperCase().replace(/^0X/, '');
  if (!/^[0-9A-F]{4}$/.test(digits)) {
    throw new Error(
      `MDC1200 ANI ma 4 cyfry hex: ${JSON.stringify(original)}.`,
    );
  }
  return `mdc1200:${digits}`;
}

function normalizeFleetsync(raw, original) {
  const match = /^(\d{1,3})[-/](\d{1,4})$/.exec(raw.trim());
  if (!match) {
    throw new Error(
      `Fleetsync ID to flota-jednostka, np. fleetsync:100-1234: `
      + `${JSON.stringify(original)}.`,
    );
  }
  return `fleetsync:${Number(match[1])}-${Number(match[2])}`;
}

function normalizeRadioNumber(kind, raw, original) {
  const text = raw.trim();
  if (!/^\d{1,8}$/.test(text) || Number(text) === 0) {
    throw new Error(
      `${kind.toUpperCase()} ID to liczba > 0, maks. 8 cyfr: `
      + `${JSON.stringify(original)}.`,
    );
  }
  return `${kind}:${Number(text)}`;
}

/**
 * Nazwa sieci satelitarnej dla numeru E.164 albo null
 * (sat_telephony.py: detect_satellite_network). Separatory
 * spacja/-/() są usuwane, '+' na początku opcjonalny.
 */
export function detectSatelliteNetwork(number) {
  const digits = String(number ?? '').trim()
    .replace(/[\s\-()]/g, '').replace(/^\+/, '');
  if (!/^\d+$/.test(digits)) return null;
  for (const [name, network] of Object.entries(SATELLITE_NETWORKS)) {
    for (const prefix of network.prefixes) {
      if (digits.startsWith(prefix)) {
        const rest = digits.length - prefix.length;
        const [low, high] = network.subscriberDigits;
        if (rest >= low && rest <= high) return name;
      }
    }
  }
  return null;
}

/**
 * Kanoniczna postać identyfikatora satelitarnego
 * (sat_telephony.py: normalize_satellite_id). satphone przyjmuje
 * numer dowolnej sieci; konkretna sieć odrzuca numer innej sieci,
 * a numer spoza sieci satelitarnych jest odrzucany zawsze.
 */
export function normalizeSatelliteId(kind, raw) {
  const type = String(kind ?? '').toLowerCase();
  const value = String(raw ?? '').trim().replace(/[\s\-()]/g, '');
  if (type === 'esn') {
    if (!/^[0-9A-Fa-f]{8}$/.test(value)) {
      throw new Error(`ESN ma 8 znaków hex: ${JSON.stringify(raw)}.`);
    }
    return `esn:${value.toUpperCase()}`;
  }
  if (type === 'meid') {
    if (!/^[0-9A-Fa-f]{14}$/.test(value)) {
      throw new Error(`MEID ma 14 znaków hex: ${JSON.stringify(raw)}.`);
    }
    return `meid:${value.toUpperCase()}`;
  }
  if (type === 'isn') {
    const digits = value.replace(/^\++/, '');
    if (!/^\d{9,15}$/.test(digits)) {
      throw new Error(
        `ISN (Inmarsat Serial Number) to 9-15 cyfr: `
        + `${JSON.stringify(raw)}.`,
      );
    }
    return `isn:${digits}`;
  }
  if (type in SATELLITE_NETWORKS || type === 'satphone') {
    const number = value.startsWith('+') ? value : `+${value}`;
    if (!/^\+[1-9]\d{6,14}$/.test(number)) {
      throw new Error(
        `Nieprawidłowy numer satelitarny: ${JSON.stringify(raw)} (E.164).`,
      );
    }
    const detected = detectSatelliteNetwork(number);
    if (detected === null) {
      throw new Error(
        `Numer ${number} nie należy do żadnej sieci satelitarnej `
        + '(Iridium +8816/+8817, Globalstar +8818/+8819, '
        + 'Inmarsat +870, Thuraya +88216).',
      );
    }
    if (type !== 'satphone' && detected !== type) {
      throw new Error(
        `Numer ${number} należy do sieci ${detected}, nie ${type}.`,
      );
    }
    return `${type}:${number}`;
  }
  throw new Error(
    `Nieznany identyfikator satelitarny: ${JSON.stringify(kind)}.`,
  );
}

const IOT_HOST_RE = /^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$/;
const IOT_PATH_RE = /^[A-Za-z0-9._~-]+(?:\/[A-Za-z0-9._~-]+)*$/;

// Host ID IoT: adres IP (postać kanoniczna) albo nazwa DNS
// (małymi literami); poświadczenia/@/spacje odrzucane.
function validateIotHost(host, original) {
  if (!host || host.includes('@') || /\s/.test(host)) {
    throw new Error(
      `Nieprawidłowy host w ID IoT: ${JSON.stringify(original)}. `
      + 'Podaj adres IP albo nazwę, bez poświadczeń '
      + '(uzytkownik:haslo@... jest zabronione).',
    );
  }
  if (isIP(host) !== 0) return normalizeIp(host, original);
  if (!IOT_HOST_RE.test(host)) {
    throw new Error(
      `Nieprawidłowa nazwa hosta w ID IoT: ${JSON.stringify(original)}.`,
    );
  }
  return host.toLowerCase();
}

/**
 * Postać kanoniczna ID IoT właściciela (iot_catalog.py:
 * normalize_iot_id). Format rodzaj:host[:port][/sciezka],
 * opcjonalne // po prefiksie (postać URL), bez poświadczeń.
 * Domyślny port pomijany; modbus: ścieżka = jednostka 0-247,
 * bacnet: ścieżka = Device Instance 0-4194303, pozostałe
 * ścieżki wg IOT_PATH_RE. Całość ASCII, maks. 45 znaków.
 */
export function normalizeIotId(kind, raw) {
  if (!IOT_ID_TYPES.includes(kind)) {
    throw new Error(`Nieznany typ ID IoT: ${JSON.stringify(kind)}.`);
  }
  const original = `${kind}:${raw}`;
  let text = String(raw ?? '').trim();
  if (text.startsWith('//')) text = text.slice(2); // rtsp://kamera...
  if (!text || /\s/.test(text) || text.includes('@')) {
    throw new Error(
      `Nieprawidłowe ID IoT: ${JSON.stringify(original)}. Format: `
      + `${kind}:host[:port][/sciezka], bez poświadczeń.`,
    );
  }
  const slash = text.indexOf('/');
  const hostport = slash === -1 ? text : text.slice(0, slash);
  const path = slash === -1 ? '' : text.slice(slash + 1);
  const colon = hostport.lastIndexOf(':');
  let host;
  let portText;
  if (colon === -1) {
    host = hostport;
    portText = '';
  } else {
    host = hostport.slice(0, colon);
    portText = hostport.slice(colon + 1);
    if (host.startsWith('[') && host.endsWith(']')) {
      host = host.slice(1, -1); // IPv6 w nawiasach: [::1]:1883
    } else if (host.includes(':')) {
      host = hostport; // goły adres IPv6 bez portu: mqtt:::1
      portText = '';
    }
  }
  host = validateIotHost(host, original);
  let port = null;
  if (portText) {
    if (!/^\d+$/.test(portText)
        || Number(portText) < 1 || Number(portText) > 65535) {
      throw new Error(
        `Nieprawidłowy port w ID IoT: ${JSON.stringify(original)}.`,
      );
    }
    port = Number(portText);
  }
  let suffix = '';
  if (path) {
    if (kind === 'modbus') {
      if (!/^\d+$/.test(path) || Number(path) > 247) {
        throw new Error(
          `Adres jednostki Modbus to liczba 0-247: `
          + `${JSON.stringify(original)}.`,
        );
      }
      suffix = `/${Number(path)}`;
    } else if (kind === 'bacnet') {
      if (!/^\d+$/.test(path) || Number(path) > 4194303) {
        throw new Error(
          `BACnet Device Instance to liczba 0-4194303: `
          + `${JSON.stringify(original)}.`,
        );
      }
      suffix = `/${Number(path)}`;
    } else if (IOT_PATH_RE.test(path)) {
      suffix = `/${path}`;
    } else {
      throw new Error(
        `Nieprawidłowa ścieżka w ID IoT: ${JSON.stringify(original)}.`,
      );
    }
  }
  const portPart = port !== null && port !== IOT_DEFAULT_PORTS[kind]
    ? `:${port}` : '';
  const canonical = `${kind}:${host}${portPart}${suffix}`;
  if (/[^\x00-\x7F]/.test(canonical) || canonical.length > 45) {
    // Nagłówek pakietu mieści 45 bajtów network_id.
    throw new Error(
      'ID IoT za długie albo nie-ASCII (max 45 znaków '
      + `w nagłówku): ${JSON.stringify(canonical)}.`,
    );
  }
  return canonical;
}

function normalizeTyped(kind, raw, original) {
  switch (kind) {
    case 'mac':
      return normalizeMac(raw, original);
    case 'ip':
      return normalizeIp(raw, original);
    case 'pager':
    case 'capcode':
      return normalizePager(raw, original);
    case 'flex':
      return normalizeFlex(raw, original);
    case 'twotone':
      return normalizeTwotone(raw, original);
    case 'aprs':
      return normalizeAprs(raw, original);
    case 'meshtastic':
      return normalizeMeshtastic(raw, original);
    case 'lora':
    case 'deveui':
      return normalizeHex('lora', raw, original, [16], 'DevEUI LoRa', true);
    case 'bluetooth':
    case 'ble':
      return normalizeBluetooth(raw, original);
    case 'zigbee':
      return normalizeHex('zigbee', raw, original, [16], 'EUI-64 Zigbee');
    case 'thread':
      return normalizeHex('thread', raw, original, [16], 'EUI-64 Thread');
    case 'nfc':
      return normalizeHex('nfc', raw, original, [8, 14, 20], 'UID NFC');
    case 'rfid':
      return normalizeHex('rfid', raw, original, [16, 24, 32], 'EPC RFID');
    case 'phone':
    case 'msisdn':
      // Alternatywne ID: zachowujemy typ, numer w E.164.
      return `${kind}:${normalizePhoneNumber(raw)}`;
    case 'sip':
      return normalizeSip(raw, original);
    case 'xcap':
      return normalizeXcap(raw, original);
    case 'p25':
      return normalizeP25(raw, original);
    case 'mdc1200':
      return normalizeMdc1200(raw, original);
    case 'fleetsync':
      return normalizeFleetsync(raw, original);
    case 'nxdn':
    case 'dmr':
      return normalizeRadioNumber(kind, raw, original);
    case 'imsi': {
      const digits = raw.replace(/[\s-]/g, '');
      if (!/^\d{14,15}$/.test(digits)) {
        throw new Error(`IMSI ma 14-15 cyfr: ${JSON.stringify(original)}.`);
      }
      return `imsi:${digits}`;
    }
    case 'iccid': {
      const digits = raw.replace(/[\s-]/g, '');
      if (!/^\d{19,20}$/.test(digits) || !luhnOk(digits)) {
        throw new Error(
          `ICCID ma 19-20 cyfr i cyfrę kontrolną Luhn: `
          + `${JSON.stringify(original)}.`,
        );
      }
      return `iccid:${digits}`;
    }
    case 'imei': {
      const digits = raw.replace(/[\s-]/g, '');
      if (!/^\d{15}$/.test(digits) || !luhnOk(digits)) {
        throw new Error(
          `IMEI ma 15 cyfr i cyfrę kontrolną Luhn: `
          + `${JSON.stringify(original)}.`,
        );
      }
      return `imei:${digits}`;
    }
    case 'satphone':
    case 'iridium':
    case 'globalstar':
    case 'inmarsat':
    case 'thuraya':
    case 'isn':
    case 'esn':
    case 'meid':
      return normalizeSatelliteId(kind, raw);
    case 'mqtt':
    case 'coap':
    case 'rtsp':
    case 'onvif':
    case 'modbus':
    case 'bacnet':
    case 'upnp':
    case 'telnet':
      return normalizeIotId(kind, raw);
    default:
      throw new Error(`Nieznany typ ID: ${JSON.stringify(kind)}.`);
  }
}

/**
 * Normalizuje ID użytkownika do postaci kanonicznej.
 *
 * Podstawowe ID (adres sieciowy, katalog: ID_TYPE_CATALOG):
 *   MAC        AA:BB:CC:DD:EE:FF      (albo mac:AA:...)
 *   IP         192.168.1.20 / IPv6    (albo ip:...)
 *   pager      pager:0123456          (capcode 1-7 cyfr, zera
 *                                      wiodące zachowane, też capcode:)
 *   flex       flex:1234567890        (7-10 cyfr)
 *   twotone    twotone:871-1050       (250-3500 Hz, maks. 1 miejsce
 *                                      po przecinku, A != B)
 *   aprs       aprs:SP3ABC-9          (znak 3-7 znaków z cyfrą,
 *                                      SSID 0-15 opcjonalne)
 *   meshtastic meshtastic:!a1b2c3d4   (8 hex, ! opcjonalne na wejściu)
 *   lora       lora:70B3D57ED0001234  (DevEUI 16 hex, też deveui:,
 *                                      separatory :/- usuwane)
 *   bluetooth  bluetooth:AA:BB:...    (MAC, też ble:)
 *   zigbee     zigbee:<16 hex>        (EUI-64)
 *   thread     thread:<16 hex>        (EUI-64)
 *   nfc        nfc:<8/14/20 hex>      (UID)
 *   rfid       rfid:<24 hex>          (EPC, też 16 i 32 hex)
 *   komórkowe  imsi:/iccid:/imei:     (ICCID/IMEI z cyfrą Luhn)
 *   satelitarne satphone:+881612345678 (dowolna sieć; też iridium:/
 *              globalstar:/inmarsat:/thuraya: z kontrolą sieci,
 *              isn: 9-15 cyfr, esn: 8 hex, meid: 14 hex;
 *              goły numer satelitarny +8816... -> satphone:)
 *   SIP/XCAP   sip:/xcap:uzytkownik@domena (xcap maks. 45 znaków)
 *   radio      p25:/mdc1200:/fleetsync:/nxdn:/dmr:
 *   IoT        mqtt:broker.local / rtsp:kamera.local/stream1 /
 *              modbus:plc.local/1 / bacnet:sterownik.local/1234
 *              (też coap:/onvif:/upnp:/telnet:, host[:port][/sciezka],
 *              domyślny port pomijany, maks. 45 znaków ASCII)
 *
 * Alternatywne ID (opcjonalny numer telefonu, nigdy podstawowe):
 *   phone:+48600100200 / msisdn:+48600100200 / samo +48...
 *
 * Same cyfry bez prefiksu są odrzucane jako niejednoznaczne
 * (pager/FLEX/IMSI/ICCID/IMEI wyglądają podobnie) — typ trzeba nazwać
 * wprost. Wyjątek: polski 9-cyfrowy numer rozpoznaje
 * normalizePhoneNumber i książka adresowa, nie ta funkcja.
 *
 * Uwaga: IMSI/ICCID/IMEI/MSISDN to wrażliwe identyfikatory — trzymaj
 * je tylko we własnej książce. ID nie trafia do telemetrii.
 */
export function normalizeNetworkId(value) {
  if (typeof value !== 'string' || !value.trim()) {
    throw new Error(`Nieprawidłowe ID użytkownika: ${JSON.stringify(value)}.`);
  }
  const trimmed = value.trim();
  const lowered = trimmed.toLowerCase();
  for (const kind of NETWORK_ID_TYPES) {
    for (const separator of [':', '=']) {
      if (lowered.startsWith(kind + separator)) {
        const raw = trimmed.slice(kind.length + 1).trim();
        return normalizeTyped(kind, raw, trimmed);
      }
    }
  }
  if (MAC_RE.test(trimmed)) return normalizeMac(trimmed, trimmed);
  if (trimmed.startsWith('+')) {
    // Goły numer satelitarny to podstawowe ID satphone:, nie phone:
    // (jak w Pythonie); zwykły numer to alternatywne phone:.
    if (detectSatelliteNetwork(trimmed)) {
      return `satphone:${normalizePhoneNumber(trimmed)}`;
    }
    return `phone:${normalizePhoneNumber(trimmed)}`;
  }
  if (trimmed.includes('@')) return normalizeSip(trimmed, trimmed);
  if (isIP(trimmed) !== 0) return normalizeIp(trimmed, trimmed);
  throw new Error(
    `Nieprawidłowe ID użytkownika: ${JSON.stringify(trimmed)}. Podaj adres `
    + 'sieciowy: MAC (AA:BB:CC:DD:EE:FF), stały adres IP, pager:<capcode>, '
    + 'flex:/twotone:/aprs:/meshtastic:/lora:/bluetooth:/zigbee:/thread:/'
    + 'nfc:/rfid:/imsi:/iccid:/imei:/satphone:/iridium:/globalstar:/'
    + 'inmarsat:/thuraya:/isn:/esn:/meid:/sip:/xcap:/p25:/mdc1200:/'
    + 'fleetsync:/nxdn:/dmr:/mqtt:/coap:/rtsp:/onvif:/modbus:/bacnet:/'
    + 'upnp:/telnet:, albo opcjonalny numer telefonu (phone:+48...).',
  );
}

/**
 * Typ ID (kanoniczny, bez aliasów): mac/ip/pager/flex/twotone/aprs/
 * meshtastic/lora/bluetooth/zigbee/thread/nfc/rfid/imsi/iccid/imei/
 * satphone/iridium/globalstar/inmarsat/thuraya/isn/esn/meid/sip/xcap/
 * p25/mdc1200/fleetsync/nxdn/dmr/mqtt/coap/rtsp/onvif/modbus/bacnet/
 * upnp/telnet/phone/msisdn.
 */
export function networkIdType(value) {
  const canonical = normalizeNetworkId(value);
  for (const kind of listNetworkIdTypes()) {
    if (kind === 'mac' || kind === 'ip') continue;
    if (canonical.startsWith(`${kind}:`)) return kind;
  }
  return MAC_RE.test(canonical) ? 'mac' : 'ip';
}

/**
 * Czy ID może być podstawowym ID użytkownika (adresem sieciowym).
 * false dla phone/msisdn — numer telefonu jest tylko alternatywnym ID.
 * Nieprawidłowe ID zgłasza Error, jak normalizeNetworkId.
 */
export function isPrimaryNetworkId(value) {
  return !ALTERNATIVE_ID_TYPES.includes(networkIdType(value));
}
