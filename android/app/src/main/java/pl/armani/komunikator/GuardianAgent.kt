package pl.armani.komunikator

import java.net.Socket

object GuardianAgent {
    // Skanuje wyłącznie wskazane, prywatne adresy lokalnej sieci.
    fun scanOwnNetwork(onLog: (String) -> Unit): List<String> {
        val out = mutableListOf<String>()
        fun log(message: String) {
            out.add(message)
            onLog(message)
        }

        log("STRAŻNIK: start — sprawdzanie lokalnych urządzeń")
        val hosts = listOf("192.168.1.1", "192.168.0.1", "192.168.1.20")
        val ports = listOf(
            23 to "TELNET — nieszyfrowany",
            80 to "HTTP — sprawdź, czy panel wymaga HTTPS",
            554 to "RTSP — sprawdź, czy kamera wymaga uwierzytelnienia",
        )
        for (host in hosts) {
            for ((port, description) in ports) {
                try {
                    Socket().use { socket ->
                        socket.connect(java.net.InetSocketAddress(host, port), 500)
                    }
                    log("UWAGA: $host:$port dostępny ($description)")
                } catch (_: Exception) {
                    // Brak odpowiedzi lub zamknięty port.
                }
            }
        }
        log("STRAŻNIK: sprawdź ręcznie, czy urządzenia używają silnych haseł.")
        log("STRAŻNIK: koniec")
        return out
    }

    fun checkOwnPassword(password: String): String {
        if (password.isEmpty()) return "BRAK HASŁA — ustaw hasło."
        if (password in listOf("admin", "password", "123456", "1234", "admin/admin")) {
            return "SŁABE HASŁO — zmień je."
        }
        return "Hasło nie znajduje się na krótkiej liście popularnych haseł."
    }
}
