package pl.armani.komunikator
import java.io.File
import java.net.InetAddress
object NetworkResolver {
    fun resolveByMac(mac: String): String? {
        val want = mac.uppercase()
        try {
            for (line in java.io.File("/proc/net/arp").readLines()) {
                val parts = line.trim().split(Regex("\\s+"))
                if (parts.size >= 4 && parts[3].uppercase() == want) return parts[0]
            }
        } catch (e: Exception) {}
        return null
    }
    fun resolveByIp(ip: String): String? { return resolve(ip).mac }

    data class Resolved(val ip: String, val mac: String?, val hostname: String?, val vendor: String?)
    fun resolve(ip: String): Resolved {
        var mac: String? = null
        var host: String? = null
        try {
            val addr = InetAddress.getByName(ip)
            addr.isReachable(1500)
            host = try { addr.hostName } catch (e: Exception) { null }
            if (host == ip) host = null
            // ARP - tylko LAN
            Thread.sleep(300)
            val arp = File("/proc/net/arp").readText()
            for (line in arp.lines()) {
                val p = line.trim().split(Regex("\\s+"))
                if (p.size >= 4 && p[0] == ip) { mac = p[3].uppercase(); break }
            }
        } catch (e: Exception) {}
        return Resolved(ip, mac, host, mac?.let { vendorFromMac(it) })
    }
    fun vendorFromMac(mac: String): String? {
        // OUI - pierwsze 3 bajty, prosta mapka najpopularniejszych
        return when (mac.take(8)) {
            "DC:A6:32" -> "Raspberry Pi"
            "B8:27:EB" -> "Raspberry Pi"
            "FC:A1:83" -> "Xiaomi"
            "18:87:40" -> "Samsung"
            "00:1A:11" -> "Google"
            else -> null
        }
    }
}
