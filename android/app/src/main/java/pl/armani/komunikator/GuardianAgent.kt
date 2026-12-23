package pl.armani.komunikator
import java.net.Socket
import java.net.InetAddress

object GuardianAgent {
    // Sprawdza Twoja siec: otwarte porty bez hasla + domyslne hasla ktore SAM wpisales dla swoich sprzetow
    // Nic nie zgaduje, nic nie lamie. Tylko to co sam mu pokazales.
    fun scanOwnNetwork(onLog: (String) -> Unit): List<String> {
        val out = mutableListOf<String>()
        fun log(s: String) { out.add(s); onLog(s) }
        log("STRAZNIK: start, tylko wlasna siec")
        // 1. Sprawdz otwarte, niebezpieczne porty u siebie - telnet 23, rtsp bez auth, http 80
        val hosts = listOf("192.168.1.1", "192.168.0.1", "192.168.1.20")
        for (h in hosts) {
            for (port in listOf(23 to "TELNET - bez szyfrowania!", 80 to "HTTP - bez HTTPS", 554 to "RTSP - kamera?", 23 to "TELNET")) {
                try {
                    Socket().use { s -> s.connect(java.net.InetSocketAddress(h, port.first), 500) ; log("UWAGA: $h:${port.first} OTWARTY - ${port.second} - sprawdz czy to Twoje i czy ma haslo") }
                } catch (e: Exception) { }
            }
        }
        // 2. Domyslne hasla - tylko lista do sprawdzenia u siebie, bez probowania
        val zle = listOf("", "admin", "password", "123456", "1234", "admin/admin")
        log("STRAZNIK: sprawdz sam swoje sprzety - zle hasla to: ${zle.joinToString(", ")}")
        log("STRAZNIK: jak ktorys Twoj sprzet ma jedno z tych - zmien od razu")
        log("STRAZNIK: koniec")
        return out
    }
    fun checkOwnPassword(pw: String): String {
        if (pw.isEmpty()) return "BEZ HASLA - najgorzej, ustaw od razu!"
        if (pw in listOf("admin", "password", "123456", "1234", "admin"
