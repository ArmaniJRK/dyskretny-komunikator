package pl.armani.komunikator
import pl.armani.komunikator.core.*
import java.net.InetAddress
import java.io.File

object IdResolver {
    // Zwraca mapę: co wyliczono z 1 ID. Puste = nic się nie dało.
    fun resolveAll(rawId: String): Map<String, String> {
        val out = linkedMapOf<String, String>()
        val canon = try { normalizeNetworkId(rawId) } catch (e: Exception) { return mapOf("blad" to (e.message ?: "zle ID")) }
        val type = try { networkIdType(canon) } catch (e: Exception) { "?" }
        out["typ"] = type
        out["kanoniczne"] = canon
        when (type) {
            "mac" -> {
                out["producent"] = vendorFromMac(canon) ?: "nieznany (OUI)"
                val ip = NetworkResolver.resolveByMac(canon)
                if (ip != null) out["ip"] = ip
            }
            "ip" -> {
                val mac = try { NetworkResolver.resolve(canon).mac } catch (e: Exception) { null }
                if (mac != null) out["mac"] = mac
                val host = try { InetAddress.getByName(canon).hostName } catch (e: Exception) { null }
                if (host != null && host != canon) out["hostname"] = host
            }
            "bluetooth" -> {
                val mac = canon.removePrefix("bluetooth:")
                out["producent"] = vendorFromMac(mac) ?: "nieznany (OUI)"
                // Bluetooth MAC to osobny MAC, nie wyliczamy z niego WiFi MAC
            }
            "imsi" -> {
                val d = canon.removePrefix("imsi:")
                val mcc = d.take(3)
                val mnc = d.drop(3).take(2)
                out["kraj_mcc"] = when (mcc) { "260" -> "Polska (260)"; "262" -> "Niemcy (262)"; "208" -> "Francja (208)"; "234" -> "Wlk. Brytania (234)"; "310" -> "USA (310)"; else -> "MCC $mcc" }
                if (mcc == "260") out["operator_mnc"] = when (mnc) { "01" -> "Plus"; "02" -> "T-Mobile PL"; "03" -> "Orange PL"; "06" -> "Play"; else -> "MNC $mnc" }
                out["uwaga"] = "IMSI nie daje IMEI/ICCID/telefonu"
            }
            "iccid" -> {
                val d = canon.removePrefix("iccid:")
                out["wydawca"] = when { d.startsWith("8948") -> "Polska (89=telekom, 48=PL)"; d.startsWith("89") -> "karta SIM, kraj z cyfr " + d.drop(2).take(2); else -> "nieznany" }
                out["luhn"] = "poprawny (sprawdzony w normalize)"
                out["uwaga"] = "ICCID nie daje IMSI/IMEI/telefonu"
            }
            "imei" -> {
                val d = canon.removePrefix("imei:")
                out["tac_model"] = tacModel(d.take(8))
                out["luhn"] = "poprawny"
                out["uwaga"] = "IMEI nie daje IMSI/telefonu"
            }
            "phone", "msisdn" -> {
                val num = canon.substringAfter(":")
                out["kraj"] = when { num.startsWith("+48") -> "Polska"; num.startsWith("+49") -> "Niemcy"; num.startsWith("+44") -> "Wlk. Brytania"; num.startsWith("+1") -> "USA/Kanada"; else -> "z prefiksu ${num.take(4)}" }
                out["uwaga"] = "Telefon nie daje MAC/IP/IMSI/IMEI"
            }
            "satphone", "iridium", "globalstar", "inmarsat", "thuraya" -> {
                val num = canon.substringAfter(":")
                out["siec"] = detectSatelliteNetwork(num) ?: type
                out["uwaga"] = "Numer nie daje ISN/ESN/MEID"
            }
            "aprs" -> {
                val call = canon.removePrefix("aprs:")
                out["kraj_prefiks"] = when { call.startsWith("SP") -> "Polska (SP)"; call.startsWith("DL") -> "Niemcy (DL)"; call.startsWith("F") -> "Francja (F)"; else -> "prefiks ${call.take(2)}" }
                if ("-" in call) out["ssid"] = call.substringAfter("-")
            }
            "dmr", "nxdn" -> {
                val d = canon.substringAfter(":")
                out["kraj"] = if (d.startsWith("260")) "Polska (260)" else "z prefiksu"
            }
            "mqtt", "coap", "rtsp", "onvif", "modbus", "bacnet", "upnp", "telnet" -> {
                // IoT host -> IP -> MAC : jedyny lancuszek
                val hostPort = canon.substringAfter(":")
                val host = hostPort.substringBefore("/").substringBefore(":")
                try {
                    val ip = InetAddress.getByName(host).hostAddress ?: ""
                    if (ip.isNotEmpty()) {
                        out["ip"] = ip
                        val mac = try { NetworkResolver.resolve(ip).mac } catch (e: Exception) { null }
                        if (mac != null) out["mac"] = mac
                    }
                } catch (e: Exception) { out["ip"] = "nie da sie rozwiazac DNS" }
            }
            "sip", "xcap" -> {
                val dom = canon.substringAfter("@")
                out["domena"] = dom
                try { out["ip_serwera"] = InetAddress.getByName(dom).hostAddress ?: "" } catch (e: Exception) {}
            }
            else -> out["uwaga"] = "Ten typ tylko walidujemy, nie wyliczamy z niego innych ID"
        }
        return out
    }

    val TAC_MAP = mapOf(
        "35693803" to "Samsung Galaxy (TAC)",
        "86000000" to "Xiaomi (TAC)",
        "86123456" to "Xiaomi Redmi (TAC)",
        "35000000" to "iPhone (TAC)",
        "01345678" to "Huawei (TAC)",
        "86200000" to "Samsung (TAC)"
    )
    fun tacModel(tac8: String): String = TAC_MAP[tac8] ?: "TAC $tac8 - nieznany w malej bazie, sprawdz na tacdb"

    fun vendorFromMac(mac: String): String? {
        val oui = mac.take(8).uppercase()
        return when (oui) {
            "DC:A6:32", "B8:27:EB", "E4:5F:01" -> "Raspberry Pi"
            "FC:A1:83", "34:CE:00" -> "Xiaomi"
            "18:87:40", "D0:1B:FC" -> "Samsung"
            "00:1A:11", "3C:5A:37" -> "Google"
            "AC:DE:48" -> "Apple"
            "F0:18:98" -> "Huawei"
            else -> null
        }
    }
}
