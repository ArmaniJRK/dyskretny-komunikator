// Identyfikatory użytkownika (reguła ID z 2026-12-23).
//
// Podstawowe ID użytkownika to adres sieciowy: MAC, IP, pager/capcode,
// FLEX, two-tone, APRS, Meshtastic, LoRa, Bluetooth, Zigbee, Thread,
// NFC, RFID, IMSI/ICCID/IMEI, satelitarne (satphone/Iridium/Globalstar/
// Inmarsat/Thuraya/ISN/ESN/MEID), SIP, XCAP, radiowe (P25/MDC1200/
// Fleetsync/NXDN/DMR) i IoT właściciela (MQTT/CoAP/RTSP/ONVIF/Modbus/
// BACnet/UPnP/Telnet) — jak pager bez numeru telefonu: konto i wpis
// w książce adresowej działają bez telefonu. Każdy typ ma walidację
// formatu i jedną postać kanoniczną (tę samą co w Pythonie, Rust
// i Node); katalog typów z przykładami: ID_TYPE_CATALOG /
// listNetworkIdTypes().
//
// Numer telefonu to tylko OPCJONALNE alternatywne ID: użytkownik może
// ustawić własny numer, a inny może wpisać go przy kontakcie
// i rozpoznawać/łączyć po numerze tak samo jak po adresie sieciowym.
// Telefon nigdy nie jest wymagany i nie zastępuje adresu sieciowego;
// samo ID (także capcode pagera) nie daje prawa połączenia obcemu
// (friend+enabled i akceptacja bez zmian). ID nie trafia do telemetrii.
//
// Czwarty rdzeń komunikatora (po Pythonie, Rust i Node): czysty
// Kotlin/JVM, bez zależności Androida ani zewnętrznych bibliotek.
// Odpowiednik node/src/network-id.js (walidacja odwzorowana wiernie,
// błędy jako IllegalArgumentException zamiast Error z Node).
// IPv6 kanonizujemy własnym parserem/kompresją (RFC 5952: najdłuższy
// ciąg zer, min. 2 grupy, małe litery), bo java.net.InetAddress
// nie kompresuje zer w getHostAddress().

package pl.armani.komunikator.core

private val MAC_RE = Regex("""(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}""")

/** Wpis katalogu typów ID: typ kanoniczny, opis i przykład. */
data class IdTypeEntry(
    val type: String,
    val description: String,
    val example: String,
)

/**
 * Katalog typów ID: typ kanoniczny, opis i przykład w postaci
 * kanonicznej (przykład przechodzi normalizeNetworkId bez zmian).
 * Aliasy wejścia (capcode:, deveui:, ble:) nie są osobnymi typami —
 * normalizują się do pager:/lora:/bluetooth:.
 */
val ID_TYPE_CATALOG: List<IdTypeEntry> = listOf(
    IdTypeEntry("mac", "Adres MAC", "AA:BB:CC:DD:EE:FF"),
    IdTypeEntry("ip", "Stały adres IP (IPv4/IPv6)", "192.168.1.20"),
    IdTypeEntry("pager", "Capcode/RIC pagera POCSAG, 1-7 cyfr, zera wiodące zachowane (alias capcode:)", "pager:0123456"),
    IdTypeEntry("flex", "Adres pagera FLEX, 7-10 cyfr", "flex:1234567890"),
    IdTypeEntry("twotone", "Two-tone (Quick Call), para tonów 250-3500 Hz", "twotone:871-1050"),
    IdTypeEntry("aprs", "Znak wywoławczy APRS z opcjonalnym SSID 0-15", "aprs:SP3ABC-9"),
    IdTypeEntry("meshtastic", "Node ID Meshtastic, 8 cyfr hex", "meshtastic:!a1b2c3d4"),
    IdTypeEntry("lora", "DevEUI LoRaWAN, 16 cyfr hex (alias deveui:)", "lora:70B3D57ED0001234"),
    IdTypeEntry("bluetooth", "Adres MAC Bluetooth/BLE (alias ble:)", "bluetooth:AA:BB:CC:DD:EE:FF"),
    IdTypeEntry("zigbee", "EUI-64 Zigbee, 16 cyfr hex", "zigbee:00124B0001ABCDEF"),
    IdTypeEntry("thread", "EUI-64 Thread, 16 cyfr hex", "thread:00124B0001ABCDEF"),
    IdTypeEntry("nfc", "UID NFC, 8/14/20 cyfr hex", "nfc:04A1B2C3"),
    IdTypeEntry("rfid", "EPC RFID, 24 cyfry hex (też 16 i 32)", "rfid:E20000112233445566778899"),
    IdTypeEntry("imsi", "IMSI karty SIM, 14-15 cyfr", "imsi:260010123456789"),
    IdTypeEntry("iccid", "ICCID karty SIM, 19-20 cyfr z cyfrą Luhn", "iccid:8948001234567890120"),
    IdTypeEntry("imei", "IMEI telefonu, 15 cyfr z cyfrą Luhn", "imei:356938035643809"),
    IdTypeEntry("satphone", "Numer telefonu satelitarnego (dowolna sieć)", "satphone:+881612345678"),
    IdTypeEntry("iridium", "Numer Iridium (+8816/+8817)", "iridium:+881612345678"),
    IdTypeEntry("globalstar", "Numer Globalstar (+8818/+8819)", "globalstar:+881812345678"),
    IdTypeEntry("inmarsat", "Numer Inmarsat (+870)", "inmarsat:+870123456789"),
    IdTypeEntry("thuraya", "Numer Thuraya (+88216)", "thuraya:+882161234567"),
    IdTypeEntry("isn", "Inmarsat Serial Number, 9-15 cyfr", "isn:123456789"),
    IdTypeEntry("esn", "ESN terminala satelitarnego, 8 znaków hex", "esn:A1B2C3D4"),
    IdTypeEntry("meid", "MEID terminala satelitarnego, 14 znaków hex", "meid:A1000012345678"),
    IdTypeEntry("sip", "Adres SIP uzytkownik@domena", "sip:armani@pbx.local"),
    IdTypeEntry("xcap", "Adres XCAP uzytkownik@domena (RFC 4825), maks. 45 znaków", "xcap:armani@example.com"),
    IdTypeEntry("p25", "P25 Unit ID, 1..16777215", "p25:1234567"),
    IdTypeEntry("mdc1200", "ANI MDC1200, 4 cyfry hex", "mdc1200:1A2B"),
    IdTypeEntry("fleetsync", "Fleetsync flota-jednostka", "fleetsync:100-1234"),
    IdTypeEntry("nxdn", "NXDN Unit ID, liczba > 0, maks. 8 cyfr", "nxdn:1234"),
    IdTypeEntry("dmr", "DMR Radio ID, liczba > 0, maks. 8 cyfr", "dmr:2601234"),
    IdTypeEntry("mqtt", "Broker MQTT właściciela", "mqtt:broker.local"),
    IdTypeEntry("coap", "Urządzenie CoAP właściciela", "coap:czujnik.local"),
    IdTypeEntry("rtsp", "Kamera RTSP właściciela", "rtsp:kamera.local/stream1"),
    IdTypeEntry("onvif", "Kamera ONVIF właściciela", "onvif:kamera.local"),
    IdTypeEntry("modbus", "Urządzenie Modbus właściciela, jednostka 0-247", "modbus:plc.local/1"),
    IdTypeEntry("bacnet", "Urządzenie BACnet właściciela, Device Instance 0-4194303", "bacnet:sterownik.local/1234"),
    IdTypeEntry("upnp", "Urządzenie UPnP właściciela", "upnp:router.local"),
    IdTypeEntry("telnet", "Urządzenie Telnet właściciela", "telnet:urzadzenie.local"),
    IdTypeEntry("phone", "Numer telefonu E.164 — tylko alternatywne ID", "phone:+48600100200"),
    IdTypeEntry("msisdn", "MSISDN E.164 — tylko alternatywne ID", "msisdn:+48600100200"),
)

/** Typy kanoniczne z katalogu (bez aliasów capcode/deveui/ble). */
fun listNetworkIdTypes(): List<String> = ID_TYPE_CATALOG.map { it.type }

/** Prefiksy rozpoznawane na wejściu: typy kanoniczne i aliasy. */
val NETWORK_ID_TYPES: List<String> = listOf(
    "mac", "ip", "pager", "capcode", "flex", "twotone", "aprs",
    "meshtastic", "lora", "deveui", "bluetooth", "ble", "zigbee",
    "thread", "nfc", "rfid", "imsi", "iccid", "imei",
    "satphone", "iridium", "globalstar", "inmarsat", "thuraya",
    "isn", "esn", "meid",
    "phone", "msisdn", "sip", "xcap", "p25", "mdc1200", "fleetsync",
    "nxdn", "dmr",
    "mqtt", "coap", "rtsp", "onvif", "modbus", "bacnet", "upnp",
    "telnet",
)

/** Typy ID satelitarnych (sat_telephony.py: SATELLITE_ID_TYPES). */
val SATELLITE_ID_TYPES: List<String> = listOf(
    "satphone", "iridium", "globalstar", "inmarsat", "thuraya",
    "isn", "esn", "meid",
)

/** Sieć satelitarna: prefiksy E.164 (bez '+') i zakres cyfr abonenta. */
data class SatelliteNetwork(
    val prefixes: List<String>,
    val subscriberDigits: IntRange,
)

/**
 * Sieci satelitarne: prefiksy E.164 (bez '+') i zakres cyfr
 * abonenta po prefiksie (sat_telephony.py: SATELLITE_NETWORKS).
 * W Node subscriberDigits to para [min, max], tu IntRange.
 */
val SATELLITE_NETWORKS: Map<String, SatelliteNetwork> = linkedMapOf(
    "iridium" to SatelliteNetwork(listOf("8816", "8817"), 8..8),
    "globalstar" to SatelliteNetwork(listOf("8818", "8819"), 8..12),
    "inmarsat" to SatelliteNetwork(listOf("870"), 9..12),
    "thuraya" to SatelliteNetwork(listOf("88216"), 7..9),
)

/** Typy ID IoT właściciela (iot_catalog.py: IOT_ID_TYPES). */
val IOT_ID_TYPES: List<String> = listOf(
    "mqtt", "coap", "rtsp", "onvif", "modbus", "bacnet", "upnp",
    "telnet",
)

/** Domyślne porty IoT, pomijane w postaci kanonicznej. */
val IOT_DEFAULT_PORTS: Map<String, Int> = linkedMapOf(
    "mqtt" to 1883,
    "coap" to 5683,
    "rtsp" to 554,
    "onvif" to 80,
    "modbus" to 502,
    "bacnet" to 47808,
    "upnp" to 1900,
    "telnet" to 23,
)

/** Typy alternatywne: numer telefonu, nigdy podstawowe ID. */
val ALTERNATIVE_ID_TYPES: List<String> = listOf("phone", "msisdn")

// JSON.stringify z Node w komunikatach błędów: cudzysłowy i ucieczki.
private fun jsonQuote(value: String): String {
    val out = StringBuilder("\"")
    for (ch in value) {
        when (ch) {
            '"' -> out.append("\\\"")
            '\\' -> out.append("\\\\")
            '\n' -> out.append("\\n")
            '\r' -> out.append("\\r")
            '\t' -> out.append("\\t")
            '\b' -> out.append("\\b")
            '\u000C' -> out.append("\\f")
            else -> if (ch < ' ') {
                out.append("\\u%04x".format(ch.code))
            } else {
                out.append(ch)
            }
        }
    }
    return out.append('"').toString()
}

private fun luhnOk(digits: String): Boolean {
    var total = 0
    val reversed = digits.reversed()
    for (index in reversed.indices) {
        var digit = reversed[index] - '0'
        if (index % 2 == 1) {
            digit *= 2
            if (digit > 9) digit -= 9
        }
        total += digit
    }
    return total % 10 == 0
}

/**
 * Numer telefonu / MSISDN w postaci E.164, np. +48600100200.
 * Polski 9-cyfrowy numer bez kierunkowego dostaje prefiks +48.
 * Akceptuje też zapis z prefiksem phone:/msisdn: (zwraca samo E.164).
 * Nieprawidłowy numer zgłasza IllegalArgumentException — telefon
 * jest opcjonalny, ale jeśli jest podany, musi być poprawny.
 */
fun normalizePhoneNumber(value: String): String {
    var raw = value.trim()
    val prefixed = Regex("""(?i)(?:phone|msisdn)[:=]""").find(raw)
    if (prefixed != null && prefixed.range.first == 0) {
        raw = raw.substring(prefixed.value.length).trim()
    }
    var digits = raw.replace(Regex("""[\s\-()]"""), "")
    if (Regex("""\d{9}""").matches(digits)) {
        digits = "+48$digits" // polski numer bez kierunkowego
    }
    if (!Regex("""\+[1-9]\d{6,14}""").matches(digits)) {
        throw IllegalArgumentException(
            "Nieprawidłowy numer telefonu/MSISDN: ${jsonQuote(value)}. " +
                "Podaj format E.164, np. +48600100200.",
        )
    }
    return digits
}

private fun normalizeMac(raw: String, original: String): String {
    if (!MAC_RE.matches(raw)) {
        throw IllegalArgumentException(
            "Nieprawidłowy adres MAC: ${jsonQuote(original)}.",
        )
    }
    return raw.replace('-', ':').uppercase()
}

// IPv4 jak ipaddress w Pythonie i isIP w Node: cztery oktety
// dziesiętne 0-255, bez zer wiodących (01 odrzucane).
private fun parseIpv4(raw: String): IntArray? {
    val parts = raw.split('.')
    if (parts.size != 4) return null
    val octets = IntArray(4)
    for ((index, part) in parts.withIndex()) {
        if (part.isEmpty() || part.length > 3) return null
        if (!part.all { it in '0'..'9' }) return null
        if (part.length > 1 && part.startsWith('0')) return null
        val value = part.toInt()
        if (value > 255) return null
        octets[index] = value
    }
    return octets
}

// Jedna strona adresu IPv6 (przed albo za "::"): grupy hex 1-4
// znaków; osadzony IPv4 tylko jako ostatnia grupa całości
// (liczy się za dwie grupy), jak w Node/Pythonie.
private fun parseIpv6Side(side: String, allowIpv4AtEnd: Boolean): List<Int>? {
    if (side.isEmpty()) return emptyList()
    val parts = side.split(':')
    val groups = mutableListOf<Int>()
    for ((index, part) in parts.withIndex()) {
        if (part.contains('.')) {
            if (!allowIpv4AtEnd || index != parts.lastIndex) return null
            val octets = parseIpv4(part) ?: return null
            groups.add((octets[0] shl 8) or octets[1])
            groups.add((octets[2] shl 8) or octets[3])
        } else {
            if (part.isEmpty() || part.length > 4) return null
            if (!part.all {
                    it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F'
                }
            ) {
                return null
            }
            groups.add(part.toInt(16))
        }
    }
    return groups
}

// Osiem grup IPv6 albo null, gdy format nieprawidłowy.
// "::" co najwyżej raz i zastępuje co najmniej jedną grupę zer.
private fun parseIpv6(raw: String): IntArray? {
    val doubleColon = raw.indexOf("::")
    if (doubleColon != raw.lastIndexOf("::")) return null
    if (doubleColon < 0) {
        val groups = parseIpv6Side(raw, allowIpv4AtEnd = true) ?: return null
        if (groups.size != 8) return null
        return groups.toIntArray()
    }
    val left = parseIpv6Side(raw.substring(0, doubleColon), false)
        ?: return null
    val right = parseIpv6Side(raw.substring(doubleColon + 2), true)
        ?: return null
    if (left.size + right.size > 7) return null
    val groups = IntArray(8)
    left.forEachIndexed { index, group -> groups[index] = group }
    right.forEachIndexed { index, group ->
        groups[8 - right.size + index] = group
    }
    return groups
}

// Postać kanoniczna IPv6 (skompresowana, małe litery), jak URL
// w Node i ipaddress w Pythonie: najdłuższy ciąg co najmniej
// dwóch grup zerowych jako "::" (przy remisie pierwszy),
// pojedyncza grupa zerowa bez kompresji.
private fun formatIpv6(groups: IntArray): String {
    var bestStart = -1
    var bestLength = 0
    var index = 0
    while (index < 8) {
        if (groups[index] == 0) {
            var end = index
            while (end < 8 && groups[end] == 0) end++
            if (end - index > bestLength) {
                bestStart = index
                bestLength = end - index
            }
            index = end
        } else {
            index++
        }
    }
    if (bestLength < 2) bestStart = -1
    val out = StringBuilder()
    index = 0
    while (index < 8) {
        if (index == bestStart) {
            if (out.isEmpty() || out.last() != ':') out.append(':')
            out.append(':')
            index += bestLength
            if (index >= 8) break
            continue
        }
        if (out.isNotEmpty() && out.last() != ':') out.append(':')
        out.append(groups[index].toString(16))
        index++
    }
    return out.toString()
}

// Czy tekst jest adresem IP (IPv4 albo IPv6, też ze strefą %eth0);
// odpowiednik isIP z node:net.
private fun isIp(raw: String): Boolean {
    if (parseIpv4(raw) != null) return true
    val percent = raw.indexOf('%')
    val address = if (percent >= 0) raw.substring(0, percent) else raw
    if (percent >= 0) {
        val scope = raw.substring(percent + 1)
        if (scope.isEmpty() || scope.contains('%')) return false
    }
    return parseIpv6(address) != null
}

private fun normalizeIp(raw: String, original: String): String {
    if (parseIpv4(raw) != null) return raw
    // IPv6 też ze strefą (scope id), np. fe80::1%eth0: jak Python
    // i rdzeń Rust. Node przyjmuje ją w isIP, ale kanonizacja
    // przez URL zgłasza tam błąd — tu strefa jest zachowywana.
    val percent = raw.indexOf('%')
    val address = if (percent >= 0) raw.substring(0, percent) else raw
    val scope = if (percent >= 0) raw.substring(percent + 1) else null
    val groups = parseIpv6(address)
    if (groups == null || (scope != null &&
            (scope.isEmpty() || scope.contains('%')))
    ) {
        throw IllegalArgumentException(
            "Nieprawidłowy adres IP: ${jsonQuote(original)}.",
        )
    }
    val canonical = formatIpv6(groups)
    return if (scope != null) "$canonical%$scope" else canonical
}

private fun normalizePager(raw: String, original: String): String {
    val digits = raw.replace(Regex("""[\s-]"""), "")
    if (!Regex("""\d{1,7}""").matches(digits)) {
        throw IllegalArgumentException(
            "Capcode pagera ma 1-7 cyfr: ${jsonQuote(original)}.",
        )
    }
    // Postać kanoniczna: pager:<cyfry>, zera wiodące zachowane
    // (capcode 0123456 to inny adres niż 123456).
    return "pager:$digits"
}

private fun normalizeFlex(raw: String, original: String): String {
    val digits = raw.replace(Regex("""[\s-]"""), "")
    if (!Regex("""\d{7,10}""").matches(digits)) {
        throw IllegalArgumentException(
            "Adres FLEX ma 7-10 cyfr: ${jsonQuote(original)}.",
        )
    }
    return "flex:$digits"
}

private fun formatTone(value: Double): String {
    // Kanonicznie bez zbędnego .0: 871.0 -> "871", 871.5 -> "871.5".
    return if (value % 1.0 == 0.0) {
        value.toInt().toString()
    } else {
        "%.1f".format(java.util.Locale.ROOT, value)
    }
}

private fun normalizeTwotone(raw: String, original: String): String {
    val match = Regex("""(\d+(?:[.,]\d)?)-(\d+(?:[.,]\d)?)""")
        .matchEntire(raw.trim())
        ?: throw IllegalArgumentException(
            "Nieprawidłowe ID two-tone: ${jsonQuote(original)} " +
                "(oczekiwano twotone:<freqA>-<freqB>, np. twotone:871-1050).",
        )
    val freqA = match.groupValues[1].replace(',', '.').toDouble()
    val freqB = match.groupValues[2].replace(',', '.').toDouble()
    for (freq in listOf(freqA, freqB)) {
        if (freq < 250 || freq > 3500) {
            throw IllegalArgumentException(
                "Tony two-tone mają 250-3500 Hz: ${jsonQuote(original)}.",
            )
        }
    }
    if (freqA == freqB) {
        throw IllegalArgumentException(
            "Tony two-tone muszą być różne (A != B): " +
                "${jsonQuote(original)}.",
        )
    }
    return "twotone:${formatTone(freqA)}-${formatTone(freqB)}"
}

private fun normalizeAprs(raw: String, original: String): String {
    val match = Regex("""([A-Za-z0-9]{3,7})(?:-(\d{1,2}))?""")
        .matchEntire(raw.trim())
    if (match == null || !match.groupValues[1].any { it in '0'..'9' }) {
        throw IllegalArgumentException(
            "Nieprawidłowy znak APRS: ${jsonQuote(original)} " +
                "(oczekiwano aprs:SP3ABC albo aprs:SP3ABC-9, znak 3-7 znaków " +
                "z co najmniej jedną cyfrą, SSID 0-15).",
        )
    }
    val callsign = match.groupValues[1].uppercase()
    val ssidText = match.groups[2]?.value ?: return "aprs:$callsign"
    val ssid = ssidText.toInt()
    if (ssid > 15) {
        throw IllegalArgumentException(
            "SSID APRS ma zakres 0-15: ${jsonQuote(original)}.",
        )
    }
    return "aprs:$callsign-$ssid"
}

private fun normalizeMeshtastic(raw: String, original: String): String {
    val match = Regex("""!?([0-9A-Fa-f]{8})""").matchEntire(raw.trim())
        ?: throw IllegalArgumentException(
            "Node ID Meshtastic ma 8 cyfr hex: ${jsonQuote(original)} " +
                "(np. meshtastic:!a1b2c3d4).",
        )
    return "meshtastic:!${match.groupValues[1].lowercase()}"
}

// Hex o stałej długości; separatory :/- usuwane tylko dla LoRa
// (DevEUI bywa zapisywany parami), reszta typów jest ścisła.
private fun normalizeHex(
    kind: String,
    raw: String,
    original: String,
    lengths: List<Int>,
    label: String,
    separators: Boolean = false,
): String {
    val digits = if (separators) {
        raw.replace(Regex("""[:\-]"""), "")
    } else {
        raw.trim()
    }
    if (!Regex("""[0-9A-Fa-f]+""").matches(digits) ||
        digits.length !in lengths
    ) {
        throw IllegalArgumentException(
            "$label ma ${lengths.joinToString("/")} cyfr hex: " +
                "${jsonQuote(original)}.",
        )
    }
    return "$kind:${digits.uppercase()}"
}

private fun normalizeBluetooth(raw: String, original: String): String {
    if (!MAC_RE.matches(raw.trim())) {
        throw IllegalArgumentException(
            "Nieprawidłowy adres Bluetooth: ${jsonQuote(original)} " +
                "(oczekiwano bluetooth:AA:BB:CC:DD:EE:FF).",
        )
    }
    return "bluetooth:${normalizeMac(raw.trim(), original)}"
}

private fun normalizeSip(raw: String, original: String): String {
    val match = Regex(
        """([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)""",
    ).matchEntire(raw.trim())
        ?: throw IllegalArgumentException(
            "Nieprawidłowy adres SIP: ${jsonQuote(original)} " +
                "(oczekiwano sip:uzytkownik@domena).",
        )
    return "sip:${match.groupValues[1]}@${match.groupValues[2].lowercase()}"
}

private fun normalizeXcap(raw: String, original: String): String {
    val match = Regex(
        """([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)""",
    ).matchEntire(raw.trim())
        ?: throw IllegalArgumentException(
            "Nieprawidłowy adres XCAP: ${jsonQuote(original)} " +
                "(oczekiwano xcap:uzytkownik@domena).",
        )
    // Domena kanonicznie małymi literami, nazwa użytkownika bez zmian.
    val canonical =
        "xcap:${match.groupValues[1]}@${match.groupValues[2].lowercase()}"
    if (canonical.length > 45) {
        throw IllegalArgumentException(
            "Adres XCAP ma maks. 45 znaków: ${jsonQuote(original)}.",
        )
    }
    return canonical
}

private fun normalizeP25(raw: String, original: String): String {
    val text = raw.trim()
    val unit: Long? = when {
        Regex("""\d+""").matches(text) -> text.toLongOrNull()
        Regex("""0[xX][0-9A-Fa-f]+""").matches(text) ->
            text.substring(2).toLongOrNull(16)
        else -> null
    }
    if (unit == null || unit < 1 || unit > 16777215) {
        throw IllegalArgumentException(
            "P25 Unit ID ma zakres 1..16777215 (dziesiętnie albo 0x): " +
                "${jsonQuote(original)}.",
        )
    }
    return "p25:$unit"
}

private fun normalizeMdc1200(raw: String, original: String): String {
    var digits = raw.trim().uppercase()
    if (digits.startsWith("0X")) digits = digits.substring(2)
    if (!Regex("""[0-9A-F]{4}""").matches(digits)) {
        throw IllegalArgumentException(
            "MDC1200 ANI ma 4 cyfry hex: ${jsonQuote(original)}.",
        )
    }
    return "mdc1200:$digits"
}

private fun normalizeFleetsync(raw: String, original: String): String {
    val match = Regex("""(\d{1,3})[-/](\d{1,4})""").matchEntire(raw.trim())
        ?: throw IllegalArgumentException(
            "Fleetsync ID to flota-jednostka, np. fleetsync:100-1234: " +
                "${jsonQuote(original)}.",
        )
    return "fleetsync:${match.groupValues[1].toInt()}" +
        "-${match.groupValues[2].toInt()}"
}

private fun normalizeRadioNumber(
    kind: String,
    raw: String,
    original: String,
): String {
    val text = raw.trim()
    if (!Regex("""\d{1,8}""").matches(text) || text.toInt() == 0) {
        throw IllegalArgumentException(
            "${kind.uppercase()} ID to liczba > 0, maks. 8 cyfr: " +
                "${jsonQuote(original)}.",
        )
    }
    return "$kind:${text.toInt()}"
}

/**
 * Nazwa sieci satelitarnej dla numeru E.164 albo null
 * (sat_telephony.py: detect_satellite_network). Separatory
 * spacja/-/() są usuwane, '+' na początku opcjonalny.
 */
fun detectSatelliteNetwork(number: String): String? {
    var digits = number.trim().replace(Regex("""[\s\-()]"""), "")
    if (digits.startsWith('+')) digits = digits.substring(1)
    if (!Regex("""\d+""").matches(digits)) return null
    for ((name, network) in SATELLITE_NETWORKS) {
        for (prefix in network.prefixes) {
            if (digits.startsWith(prefix)) {
                val rest = digits.length - prefix.length
                if (rest in network.subscriberDigits) return name
            }
        }
    }
    return null
}

/**
 * Kanoniczna postać identyfikatora satelitarnego
 * (sat_telephony.py: normalize_satellite_id). satphone przyjmuje
 * numer dowolnej sieci; konkretna sieć odrzuca numer innej sieci,
 * a numer spoza sieci satelitarnych jest odrzucany zawsze.
 */
fun normalizeSatelliteId(kind: String, raw: String): String {
    val type = kind.lowercase()
    val value = raw.trim().replace(Regex("""[\s\-()]"""), "")
    if (type == "esn") {
        if (!Regex("""[0-9A-Fa-f]{8}""").matches(value)) {
            throw IllegalArgumentException(
                "ESN ma 8 znaków hex: ${jsonQuote(raw)}.",
            )
        }
        return "esn:${value.uppercase()}"
    }
    if (type == "meid") {
        if (!Regex("""[0-9A-Fa-f]{14}""").matches(value)) {
            throw IllegalArgumentException(
                "MEID ma 14 znaków hex: ${jsonQuote(raw)}.",
            )
        }
        return "meid:${value.uppercase()}"
    }
    if (type == "isn") {
        val digits = value.trimStart('+')
        if (!Regex("""\d{9,15}""").matches(digits)) {
            throw IllegalArgumentException(
                "ISN (Inmarsat Serial Number) to 9-15 cyfr: " +
                    "${jsonQuote(raw)}.",
            )
        }
        return "isn:$digits"
    }
    if (type in SATELLITE_NETWORKS || type == "satphone") {
        val number = if (value.startsWith('+')) value else "+$value"
        if (!Regex("""\+[1-9]\d{6,14}""").matches(number)) {
            throw IllegalArgumentException(
                "Nieprawidłowy numer satelitarny: ${jsonQuote(raw)} (E.164).",
            )
        }
        val detected = detectSatelliteNetwork(number)
            ?: throw IllegalArgumentException(
                "Numer $number nie należy do żadnej sieci satelitarnej " +
                    "(Iridium +8816/+8817, Globalstar +8818/+8819, " +
                    "Inmarsat +870, Thuraya +88216).",
            )
        if (type != "satphone" && detected != type) {
            throw IllegalArgumentException(
                "Numer $number należy do sieci $detected, nie $type.",
            )
        }
        return "$type:$number"
    }
    throw IllegalArgumentException(
        "Nieznany identyfikator satelitarny: ${jsonQuote(kind)}.",
    )
}

private val IOT_HOST_RE = Regex(
    """(?=.{1,253}\z)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?""" +
        """(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*""",
)
private val IOT_PATH_RE =
    Regex("""[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*""")

// Host ID IoT: adres IP (postać kanoniczna) albo nazwa DNS
// (małymi literami); poświadczenia/@/spacje odrzucane.
private fun validateIotHost(host: String, original: String): String {
    if (host.isEmpty() || host.contains('@') ||
        host.any { it.isWhitespace() }
    ) {
        throw IllegalArgumentException(
            "Nieprawidłowy host w ID IoT: ${jsonQuote(original)}. " +
                "Podaj adres IP albo nazwę, bez poświadczeń " +
                "(uzytkownik:haslo@... jest zabronione).",
        )
    }
    if (isIp(host)) return normalizeIp(host, original)
    if (!IOT_HOST_RE.matches(host)) {
        throw IllegalArgumentException(
            "Nieprawidłowa nazwa hosta w ID IoT: ${jsonQuote(original)}.",
        )
    }
    return host.lowercase()
}

/**
 * Postać kanoniczna ID IoT właściciela (iot_catalog.py:
 * normalize_iot_id). Format rodzaj:host[:port][/sciezka],
 * opcjonalne // po prefiksie (postać URL), bez poświadczeń.
 * Domyślny port pomijany; modbus: ścieżka = jednostka 0-247,
 * bacnet: ścieżka = Device Instance 0-4194303, pozostałe
 * ścieżki wg IOT_PATH_RE. Całość ASCII, maks. 45 znaków.
 */
fun normalizeIotId(kind: String, raw: String): String {
    if (kind !in IOT_ID_TYPES) {
        throw IllegalArgumentException(
            "Nieznany typ ID IoT: ${jsonQuote(kind)}.",
        )
    }
    val original = "$kind:$raw"
    var text = raw.trim()
    if (text.startsWith("//")) text = text.substring(2) // rtsp://kamera...
    if (text.isEmpty() || text.any { it.isWhitespace() } ||
        text.contains('@')
    ) {
        throw IllegalArgumentException(
            "Nieprawidłowe ID IoT: ${jsonQuote(original)}. Format: " +
                "$kind:host[:port][/sciezka], bez poświadczeń.",
        )
    }
    val slash = text.indexOf('/')
    val hostport = if (slash < 0) text else text.substring(0, slash)
    val path = if (slash < 0) "" else text.substring(slash + 1)
    val colon = hostport.lastIndexOf(':')
    var host: String
    var portText: String
    if (colon < 0) {
        host = hostport
        portText = ""
    } else {
        host = hostport.substring(0, colon)
        portText = hostport.substring(colon + 1)
        if (host.startsWith('[') && host.endsWith(']')) {
            host = host.substring(1, host.length - 1) // [::1]:1883
        } else if (host.contains(':')) {
            host = hostport // goły adres IPv6 bez portu: mqtt:::1
            portText = ""
        }
    }
    host = validateIotHost(host, original)
    var port: Int? = null
    if (portText.isNotEmpty()) {
        val parsed = if (Regex("""\d+""").matches(portText)) {
            portText.toLongOrNull()
        } else {
            null
        }
        if (parsed == null || parsed < 1 || parsed > 65535) {
            throw IllegalArgumentException(
                "Nieprawidłowy port w ID IoT: ${jsonQuote(original)}.",
            )
        }
        port = parsed.toInt()
    }
    var suffix = ""
    if (path.isNotEmpty()) {
        when (kind) {
            "modbus" -> {
                val unit = if (Regex("""\d+""").matches(path)) {
                    path.toLongOrNull()
                } else {
                    null
                }
                if (unit == null || unit > 247) {
                    throw IllegalArgumentException(
                        "Adres jednostki Modbus to liczba 0-247: " +
                            "${jsonQuote(original)}.",
                    )
                }
                suffix = "/$unit"
            }
            "bacnet" -> {
                val instance = if (Regex("""\d+""").matches(path)) {
                    path.toLongOrNull()
                } else {
                    null
                }
                if (instance == null || instance > 4194303) {
                    throw IllegalArgumentException(
                        "BACnet Device Instance to liczba 0-4194303: " +
                            "${jsonQuote(original)}.",
                    )
                }
                suffix = "/$instance"
            }
            else -> {
                if (IOT_PATH_RE.matches(path)) {
                    suffix = "/$path"
                } else {
                    throw IllegalArgumentException(
                        "Nieprawidłowa ścieżka w ID IoT: " +
                            "${jsonQuote(original)}.",
                    )
                }
            }
        }
    }
    val portPart = if (port != null && port != IOT_DEFAULT_PORTS[kind]) {
        ":$port"
    } else {
        ""
    }
    val canonical = "$kind:$host$portPart$suffix"
    if (canonical.any { it.code > 0x7F } || canonical.length > 45) {
        // Nagłówek pakietu mieści 45 bajtów network_id.
        throw IllegalArgumentException(
            "ID IoT za długie albo nie-ASCII (max 45 znaków " +
                "w nagłówku): ${jsonQuote(canonical)}.",
        )
    }
    return canonical
}

private fun normalizeTyped(
    kind: String,
    raw: String,
    original: String,
): String {
    return when (kind) {
        "mac" -> normalizeMac(raw, original)
        "ip" -> normalizeIp(raw, original)
        "pager", "capcode" -> normalizePager(raw, original)
        "flex" -> normalizeFlex(raw, original)
        "twotone" -> normalizeTwotone(raw, original)
        "aprs" -> normalizeAprs(raw, original)
        "meshtastic" -> normalizeMeshtastic(raw, original)
        "lora", "deveui" ->
            normalizeHex("lora", raw, original, listOf(16), "DevEUI LoRa", true)
        "bluetooth", "ble" -> normalizeBluetooth(raw, original)
        "zigbee" ->
            normalizeHex("zigbee", raw, original, listOf(16), "EUI-64 Zigbee")
        "thread" ->
            normalizeHex("thread", raw, original, listOf(16), "EUI-64 Thread")
        "nfc" ->
            normalizeHex("nfc", raw, original, listOf(8, 14, 20), "UID NFC")
        "rfid" ->
            normalizeHex("rfid", raw, original, listOf(16, 24, 32), "EPC RFID")
        "phone", "msisdn" ->
            // Alternatywne ID: zachowujemy typ, numer w E.164.
            "$kind:${normalizePhoneNumber(raw)}"
        "sip" -> normalizeSip(raw, original)
        "xcap" -> normalizeXcap(raw, original)
        "p25" -> normalizeP25(raw, original)
        "mdc1200" -> normalizeMdc1200(raw, original)
        "fleetsync" -> normalizeFleetsync(raw, original)
        "nxdn", "dmr" -> normalizeRadioNumber(kind, raw, original)
        "imsi" -> {
            val digits = raw.replace(Regex("""[\s-]"""), "")
            if (!Regex("""\d{14,15}""").matches(digits)) {
                throw IllegalArgumentException(
                    "IMSI ma 14-15 cyfr: ${jsonQuote(original)}.",
                )
            }
            "imsi:$digits"
        }
        "iccid" -> {
            val digits = raw.replace(Regex("""[\s-]"""), "")
            if (!Regex("""\d{19,20}""").matches(digits) || !luhnOk(digits)) {
                throw IllegalArgumentException(
                    "ICCID ma 19-20 cyfr i cyfrę kontrolną Luhn: " +
                        "${jsonQuote(original)}.",
                )
            }
            "iccid:$digits"
        }
        "imei" -> {
            val digits = raw.replace(Regex("""[\s-]"""), "")
            if (!Regex("""\d{15}""").matches(digits) || !luhnOk(digits)) {
                throw IllegalArgumentException(
                    "IMEI ma 15 cyfr i cyfrę kontrolną Luhn: " +
                        "${jsonQuote(original)}.",
                )
            }
            "imei:$digits"
        }
        "satphone", "iridium", "globalstar", "inmarsat", "thuraya",
        "isn", "esn", "meid" -> normalizeSatelliteId(kind, raw)
        "mqtt", "coap", "rtsp", "onvif", "modbus", "bacnet", "upnp",
        "telnet" -> normalizeIotId(kind, raw)
        else -> throw IllegalArgumentException(
            "Nieznany typ ID: ${jsonQuote(kind)}.",
        )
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
fun normalizeNetworkId(value: String): String {
    if (value.isBlank()) {
        throw IllegalArgumentException(
            "Nieprawidłowe ID użytkownika: ${jsonQuote(value)}.",
        )
    }
    val trimmed = value.trim()
    val lowered = trimmed.lowercase()
    for (kind in NETWORK_ID_TYPES) {
        for (separator in listOf(':', '=')) {
            if (lowered.startsWith(kind + separator)) {
                val raw = trimmed.substring(kind.length + 1).trim()
                return normalizeTyped(kind, raw, trimmed)
            }
        }
    }
    if (MAC_RE.matches(trimmed)) return normalizeMac(trimmed, trimmed)
    if (trimmed.startsWith('+')) {
        // Goły numer satelitarny to podstawowe ID satphone:, nie phone:
        // (jak w Pythonie); zwykły numer to alternatywne phone:.
        if (detectSatelliteNetwork(trimmed) != null) {
            return "satphone:${normalizePhoneNumber(trimmed)}"
        }
        return "phone:${normalizePhoneNumber(trimmed)}"
    }
    if (trimmed.contains('@')) return normalizeSip(trimmed, trimmed)
    if (isIp(trimmed)) return normalizeIp(trimmed, trimmed)
    throw IllegalArgumentException(
        "Nieprawidłowe ID użytkownika: ${jsonQuote(trimmed)}. Podaj adres " +
            "sieciowy: MAC (AA:BB:CC:DD:EE:FF), stały adres IP, pager:<capcode>, " +
            "flex:/twotone:/aprs:/meshtastic:/lora:/bluetooth:/zigbee:/thread:/" +
            "nfc:/rfid:/imsi:/iccid:/imei:/satphone:/iridium:/globalstar:/" +
            "inmarsat:/thuraya:/isn:/esn:/meid:/sip:/xcap:/p25:/mdc1200:/" +
            "fleetsync:/nxdn:/dmr:/mqtt:/coap:/rtsp:/onvif:/modbus:/bacnet:/" +
            "upnp:/telnet:, albo opcjonalny numer telefonu (phone:+48...).",
    )
}

/**
 * Typ ID (kanoniczny, bez aliasów): mac/ip/pager/flex/twotone/aprs/
 * meshtastic/lora/bluetooth/zigbee/thread/nfc/rfid/imsi/iccid/imei/
 * satphone/iridium/globalstar/inmarsat/thuraya/isn/esn/meid/sip/xcap/
 * p25/mdc1200/fleetsync/nxdn/dmr/mqtt/coap/rtsp/onvif/modbus/bacnet/
 * upnp/telnet/phone/msisdn.
 */
fun networkIdType(value: String): String {
    val canonical = normalizeNetworkId(value)
    for (kind in listNetworkIdTypes()) {
        if (kind == "mac" || kind == "ip") continue
        if (canonical.startsWith("$kind:")) return kind
    }
    return if (MAC_RE.matches(canonical)) "mac" else "ip"
}

/**
 * Czy ID może być podstawowym ID użytkownika (adresem sieciowym).
 * false dla phone/msisdn — numer telefonu jest tylko alternatywnym ID.
 * Nieprawidłowe ID zgłasza IllegalArgumentException, jak
 * normalizeNetworkId.
 */
fun isPrimaryNetworkId(value: String): Boolean =
    networkIdType(value) !in ALTERNATIVE_ID_TYPES
