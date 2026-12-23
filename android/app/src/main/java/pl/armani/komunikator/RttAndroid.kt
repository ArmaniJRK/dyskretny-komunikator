package pl.armani.komunikator

import org.json.JSONObject

// RTT (Real-Time Text) w aplikacji Android: tekst na żywo znak
// po znaku podczas zaakceptowanego połączenia ze znajomym.
//
// Logika RTT jest w rdzeniu Kotlin (kotlin/.../core/Rtt.kt
// i Session.setRttEnabled / sendRttText / sendRttBackspace /
// sendRttNewline / receiveRttFrame / onRttState / rttStatus):
// domyślnie wyłączony u obu stron, jawne rtt wlacz właściciela
// to zgoda nadawcy na ten strumień, wysyłka tylko po akceptacji
// i przy włączonym RTT rozmówcy, historia tylko w sesji.
// UI w MainActivity woła to API rdzenia; ten plik tylko tłumaczy
// format przewodu.
//
// Format przewodu (communicator.py / rtt.py): komunikaty
// kontrolne typu "rtt" z polami rtt_seq, rtt_op, text, rtt_count
// oraz "rtt_state" z rtt_enabled. Mapy rdzenia używają kluczy
// seq/op/count/enabled — tłumaczenie w obie strony robi
// UdpTransport (wychodzące) i funkcje poniżej (przychodzące),
// więc Android rozmawia RTT także z wersją Python.
//
// Systemowy RTT Androida (Telecom ConnectionService,
// Connection.RttTextStream, API 28+) dotyczy połączeń
// telefonicznych operatora i wymaga własnej usługi połączeń
// (ConnectionService + PhoneAccount) — to interfejs na
// przyszłość, NIE jest tu zaimplementowany ani przetestowany.
// RTT komunikatora działa własnym szyfrowanym kanałem UDP,
// niezależnie od operatora, jak w wersji Python.

/**
 * Komunikat kontrolny RTT z przewodu -> mapa dla
 * Session.receiveRttFrame rdzenia. Przyjmuje też klucze
 * w postaci rdzenia (seq/op/count), gdyby rozmówca je wysłał.
 */
fun rttControlToCoreMap(message: JSONObject): Map<String, Any?> =
    linkedMapOf(
        "type" to "rtt",
        "callId" to message.optString("call_id"),
        "seq" to when {
            message.has("rtt_seq") -> message.optInt("rtt_seq", -1)
            message.has("seq") -> message.optInt("seq", -1)
            else -> -1
        },
        "op" to message.optString(
            "rtt_op", message.optString("op"),
        ),
        "text" to message.optString("text"),
        "count" to when {
            message.has("rtt_count") -> message.optInt("rtt_count", 0)
            message.has("count") -> message.optInt("count", 0)
            else -> 0
        },
    )

/** Stan RTT rozmówcy z komunikatu rtt_state (obie postaci klucza). */
fun rttStateEnabled(message: JSONObject): Boolean = when {
    message.has("rtt_enabled") -> message.optBoolean("rtt_enabled")
    message.has("enabled") -> message.optBoolean("enabled")
    else -> false
}
