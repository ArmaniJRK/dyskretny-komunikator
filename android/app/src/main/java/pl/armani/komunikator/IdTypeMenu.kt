package pl.armani.komunikator

import android.content.Context
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner

// Podstawowe ID = adres sieciowy. Telefon tylko jako alternatywne.
data class IdType(val key: String, val label: String, val prefix: String, val example: String, val isAlternative: Boolean = false)

object IdTypes {
    val ALL = listOf(
        IdType("mac", "MAC chipa", "", "AA:BB:CC:DD:EE:FF"),
        IdType("ip", "Stały adres IP", "", "192.168.1.50"),
        IdType("pager", "POCSAG RIC / CAPCODE", "pager:", "1234567"),
        IdType("flex", "Pager FLEX", "flex:", "1234567"),
        IdType("twotone", "Two-tone", "twotone:", "871-1050"),
        IdType("aprs", "APRS", "aprs:", "SP3ABC-9"),
        IdType("meshtastic", "Meshtastic", "meshtastic:", "!a1b2c3d4"),
        IdType("lora", "DevEUI LoRaWAN", "lora:", "0011223344556677"),
        IdType("bluetooth", "Bluetooth / BLE", "bluetooth:", "AA:BB:CC:DD:EE:FF"),
        IdType("zigbee", "Zigbee EUI-64", "zigbee:", "00124B0001ABCDEF"),
        IdType("thread", "Thread EUI-64", "thread:", "00124B0001ABCDEF"),
        IdType("nfc", "UID NFC", "nfc:", "04A1B2C3D4E5F6"),
        IdType("rfid", "EPC RFID", "rfid:", "3014257BF7194E4000000001"),
        IdType("imsi", "IMSI", "imsi:", "260010123456789"),
        IdType("iccid", "ICCID", "iccid:", "8948001234567890120"),
        IdType("imei", "IMEI", "imei:", "356938035643809"),
        IdType("satphone", "Telefon satelitarny", "satphone:", "+881612345678"),
        IdType("iridium", "Iridium", "iridium:", "+881612345678"),
        IdType("globalstar", "Globalstar", "globalstar:", "+881812345678"),
        IdType("inmarsat", "Inmarsat", "inmarsat:", "+870123456789"),
        IdType("thuraya", "Thuraya", "thuraya:", "+882161234567"),
        IdType("isn", "Inmarsat SN", "isn:", "123456789"),
        IdType("esn", "ESN", "esn:", "A1B2C3D4"),
        IdType("meid", "MEID", "meid:", "A1000012345678"),
        IdType("sip", "SIP / PBX", "sip:", "armani@pbx.local"),
        IdType("xcap", "XCAP", "xcap:", "armani@example.org"),
        IdType("p25", "P25 Unit ID", "p25:", "1234567"),
        IdType("mdc1200", "MDC1200", "mdc1200:", "1A2B"),
        IdType("fleetsync", "FleetSync", "fleetsync:", "100-1234"),
        IdType("nxdn", "NXDN", "nxdn:", "1234"),
        IdType("dmr", "DMR", "dmr:", "2601234"),
        IdType("mqtt", "MQTT", "mqtt:", "broker.local"),
        IdType("coap", "CoAP", "coap:", "czujnik.local"),
        IdType("rtsp", "RTSP", "rtsp:", "kamera.local/stream1"),
        IdType("onvif", "ONVIF", "onvif:", "kamera.local"),
        IdType("modbus", "Modbus", "modbus:", "plc.local/1"),
        IdType("bacnet", "BACnet", "bacnet:", "sterownik.local/1234"),
        IdType("upnp", "UPnP", "upnp:", "router.local"),
        IdType("telnet", "Telnet", "telnet:", "urzadzenie.local"),
        IdType("phone", "[ALT] Telefon", "phone:", "+48600100200", true),
        IdType("msisdn", "[ALT] MSISDN", "msisdn:", "+48600100200", true),
    )
    val BY_KEY = ALL.associateBy { it.key }
    fun fromStored(stored: String?): IdType {
        if (stored.isNullOrBlank()) return BY_KEY["mac"]!!
        val pre = stored.substringBefore(":", "")
        if (pre == "capcode") return BY_KEY["pager"]!!
        if (pre in BY_KEY && stored.contains(":")) return BY_KEY[pre]!!
        if (stored.contains(".")) return BY_KEY["ip"]!!
        if (stored.contains(":")) return BY_KEY["mac"]!!
        return BY_KEY["mac"]!!
    }
    fun stripPrefix(stored: String?): String {
        if (stored.isNullOrBlank()) return ""
        val t = fromStored(stored)
        if (t.prefix.isNotEmpty() && stored.startsWith(t.prefix)) return stored.removePrefix(t.prefix)
        return stored
    }
    fun toStored(type: IdType, raw: String): String {
        var v = raw.trim()
        if (v.contains(":") && v.substringBefore(":") in BY_KEY) v = v.substringAfter(":")
        if (type.key in listOf("mac", "ip")) return v
        return "${type.prefix}$v"
    }
    fun makeSpinner(ctx: Context): Spinner {
        val s = Spinner(ctx)
        val labels = ALL.map { "${it.key} — ${it.label}" }
        val adapter = ArrayAdapter(ctx, android.R.layout.simple_spinner_item, labels)
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_item)
        s.adapter = adapter
        return s
    }
    fun select(spinner: Spinner, type: IdType) {
        spinner.setSelection(ALL.indexOf(type))
    }
    fun selected(spinner: Spinner): IdType = ALL[spinner.selectedItemPosition]
}
