package pl.armani.komunikator
import java.io.File
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executors
data class FoundDevice(val ip: String, val mac: String?, val hostname: String?, val openPorts: List<Int>)
object NetworkScanner {
    fun getLocalPrefix(): String? {
        try {
            val ifs = java.net.NetworkInterface.getNetworkInterfaces()
            while (ifs.hasMoreElements()) {
                val ni = ifs.nextElement()
                for (addr in ni.inetAddresses) {
                    val ip = addr.hostAddress ?: continue
                    if (ip.startsWith("192.168.") || ip.startsWith("10.") || ip.startsWith("172.")) {
                        return ip.substringBeforeLast(".") + "."
                    }
                }
            }
        } catch (e: Exception) {}
        return null
    }
    fun readArp(): Map<String, String> {
        val m = mutableMapOf<String, String>()
        try {
            for (line in File("/proc/net/arp").readLines()) {
                val p = line.trim().split(Regex("\\s+"))
                if (p.size >= 4 && p[0].contains(".")) m[p[0]] = p[3].uppercase()
            }
        } catch (e: Exception) {}
        return m
    }
    fun scanLan(onFound: (FoundDevice) -> Unit, onDone: () -> Unit) {
        val prefix = getLocalPrefix() ?: run { onDone(); return }
        val pool = Executors.newFixedThreadPool(30)
        val ports = listOf(5005, 80, 443, 22, 8080)
        for (i in 1..254) {
            pool.execute {
                val ip = "$prefix$i"
                try {
                    if (InetAddress.getByName(ip).isReachable(600)) {
                        val open = mutableListOf<Int>()
                        for (port in ports) {
                            try { Socket().apply { connect(InetSocketAddress(ip, port), 300); close(); open.add(port) } } catch (e: Exception) {}
                        }
                        val host = try { InetAddress.getByName(ip).hostName } catch (e: Exception) { null }
                        onFound(FoundDevice(ip, readArp()[ip], if (host == ip) null else host, open))
                    }
                } catch (e: Exception) {}
            }
        }
        pool.shutdown()
        Thread { while (!pool.isTerminated) Thread.sleep(200); onDone() }.start()
    }
    fun trySystemNmap(prefix: String): String? {
        // bonus: jak masz w Termuxie `nmap`, użyj go
        return try {
            val p = Runtime.getRuntime().exec(arrayOf("nmap", "-sn", "$prefix" + "0/24"))
            p.inputStream.bufferedReader().readText().takeIf { it.isNotBlank() }
        } catch (e: Exception) { null }
    }
}
