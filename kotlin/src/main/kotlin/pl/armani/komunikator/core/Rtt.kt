package pl.armani.komunikator.core

// RTT — Real-Time Text, tekst na żywo znak po znaku.
//
// Jak opcja połączeń RTT w telefonie: podczas zaakceptowanego
// połączenia ze znajomym znaki pojawiają się u odbiorcy w trakcie
// pisania, nie dopiero po wysłaniu całej wiadomości. Wzorcem jest
// RFC 4103 (RTP payload for text conversation), ale to własna
// implementacja w protokole komunikatora (ramki kontrolne sesji),
// NIE zgodność z operatorem komórkowym ani z systemowym RTT
// telefonu. Odpowiednik rtt.py (Python).
//
// Reguły komunikatora obowiązują RTT tak samo jak głos i myśli:
// - tylko znajomy z książki adresowej (friend+enabled),
// - nic przed akceptacją połączenia przez odbiorcę
//   (Session.audioAllowed); włączenie przed akceptacją to wyjątek
//   i nic nie wychodzi,
// - domyślnie wyłączony u obu stron; jawne włączenie przez
//   użytkownika (`rtt wlacz`, Session.setRttEnabled) jest zgodą
//   nadawcy na ten strumień (bramka SenderConsent.kt),
//   automatyczny RTT w tle nie istnieje,
// - wysyłka tylko gdy obie strony włączyły RTT (localEnabled
//   i peerEnabled); odbiorca i nadawca mogą wyłączyć w każdej
//   chwili (`rtt wylacz` wysyła rtt_state enabled=false),
//   wyłączenie zatrzymuje strumień natychmiast i czyści bieżący
//   tekst, historię i bufory lokalnie,
// - historia RTT żyje tylko w sesji i znika przy rozłączeniu,
//   odrzuceniu, timeoucie i `zgoda wylacz`; telemetria rtt.frame
//   widzi tylko direction i length_bucket, nigdy treści,
// - chatbot RTT nie dotyczy: bot odpowiada całościowo i zawsze
//   jest oznaczony jako bot, nie człowiek.
//
// Ramki RTT mają numer sekwencji (seq od 0); odbiorca odtwarza
// kolejność buforem, odrzuca duplikaty, a przy luce większej niż
// okno przeskakuje do najstarszej ramki z bufora, żeby tekst nie
// stanął na zawsze na zgubionym pakiecie. Operacje: insert
// (tekst), backspace (liczba znaków), newline (zamknięcie linii
// do historii sesji), clear (wyczyszczenie bieżącej linii).
// Limity: chunk maks. 32 znaki, bieżąca linia maks. 1000 znaków,
// historia maks. 100 linii, tempo wysyłki maks. 100 znaków/s
// wg zegara sesji (Session.setNow). Znaki liczone są w punktach
// kodowych Unicode, jak len() w Pythonie.
//
// Rtt.kt jest czystym Kotlinem bez java.net.http, więc wchodzi
// do android/ przez sourceSets tak jak inne pliki rdzenia.

const val RTT_OP_INSERT: String = "insert"
const val RTT_OP_BACKSPACE: String = "backspace"
const val RTT_OP_NEWLINE: String = "newline"
const val RTT_OP_CLEAR: String = "clear"

val RTT_OPS: Set<String> = setOf(
    RTT_OP_INSERT, RTT_OP_BACKSPACE, RTT_OP_NEWLINE, RTT_OP_CLEAR,
)

const val RTT_MAX_CHUNK_CHARS: Int = 32 // maks. znaków w jednej ramce
const val RTT_MAX_LINE_CHARS: Int = 1000 // maks. długość bieżącej linii
const val RTT_MAX_HISTORY_LINES: Int = 100 // historia tylko w sesji
const val RTT_MAX_CHARS_PER_SECOND: Int = 100 // limit tempa wysyłki
const val RTT_REORDER_WINDOW: Int = 32 // bufor kolejności / próg przeskoku

/** RTT zablokowane albo ramka nieprawidłowa; nic nie wysłano. */
class RttError(message: String) : IllegalArgumentException(message)

/** Liczba znaków w punktach kodowych (jak len() w Pythonie). */
internal fun codePointLength(text: String): Int =
    text.codePointCount(0, text.length)

/** Pierwsze [maxChars] znaków (punktów kodowych) tekstu. */
internal fun takeCodePoints(text: String, maxChars: Int): String {
    if (codePointLength(text) <= maxChars) return text
    return text.substring(0, text.offsetByCodePoints(0, maxChars))
}

/** Tekst bez ostatnich [count] znaków (punktów kodowych). */
internal fun dropLastCodePoints(text: String, count: Int): String {
    val length = codePointLength(text)
    if (count <= 0) return text
    if (count >= length) return ""
    return text.substring(0, text.offsetByCodePoints(0, length - count))
}

/**
 * Jedna ramka RTT w protokole sesji. Na drucie (transport
 * kontrolny) to mapa: insert {type: "rtt", callId, seq,
 * op: "insert", text}, backspace {type, callId, seq, op, count},
 * newline/clear {type, callId, seq, op}.
 */
data class RttFrame(
    val seq: Int,
    val op: String,
    val text: String = "",
    val count: Int = 0,
) {
    fun toMap(callId: String?): Map<String, Any?> = when (op) {
        RTT_OP_INSERT -> mapOf(
            "type" to "rtt", "callId" to callId,
            "seq" to seq, "op" to op, "text" to text,
        )
        RTT_OP_BACKSPACE -> mapOf(
            "type" to "rtt", "callId" to callId,
            "seq" to seq, "op" to op, "count" to count,
        )
        else -> mapOf(
            "type" to "rtt", "callId" to callId, "seq" to seq, "op" to op,
        )
    }

    companion object {
        /**
         * Ramka z mapy transportu; null dla nieprawidłowej
         * (nieznana operacja, zły seq) — wejście z sieci nie
         * wywraca sesji. Tekst przycinany do chunka, count do
         * limitu linii, jak w rtt.py.
         */
        fun fromMap(message: Map<String, Any?>): RttFrame? {
            val op = message["op"] as? String ?: return null
            if (op !in RTT_OPS) return null
            val seq = (message["seq"] as? Number)?.toInt() ?: return null
            if (seq < 0) return null
            val text = takeCodePoints(
                message["text"] as? String ?: "", RTT_MAX_CHUNK_CHARS,
            )
            val rawCount = (message["count"] as? Number)?.toInt() ?: 0
            val count = rawCount.coerceIn(0, RTT_MAX_LINE_CHARS)
            return RttFrame(seq = seq, op = op, text = text, count = count)
        }
    }
}

/** Stan RTT do wyświetlenia: bieżąca linia rozmówcy i historia sesji. */
data class RttSnapshot(
    val current: String,
    val history: List<String> = emptyList(),
)

/** Pełny stan RTT sesji (obie strony, obie linie i historie). */
data class RttStatus(
    val localEnabled: Boolean,
    val peerEnabled: Boolean,
    val current: String,
    val ownCurrent: String,
    val history: List<String>,
    val ownHistory: List<String>,
) {
    /** Strumień może płynąć (obie strony włączyły RTT). */
    val active: Boolean
        get() = localEnabled && peerEnabled

    /** Stan RTT po polsku, np. do CLI `rtt status`. Bez zgadywania. */
    fun statusText(): String {
        fun onOff(value: Boolean): String = if (value) "włączony" else "wyłączony"
        val lines = mutableListOf(
            "RTT: lokalnie ${onOff(localEnabled)}, " +
                "rozmówca ${onOff(peerEnabled)}" +
                if (active) " (strumień aktywny)." else ".",
        )
        if (ownCurrent.isNotEmpty()) lines.add("Ty (na żywo): $ownCurrent")
        if (current.isNotEmpty()) lines.add("Rozmówca (na żywo): $current")
        for (line in ownHistory) lines.add("Ty: $line")
        for (line in history) lines.add("Rozmówca: $line")
        return lines.joinToString("\n")
    }
}

/**
 * Kanał RTT jednej sesji 1:1, strona lokalnego użytkownika.
 *
 * [localEnabled] ustawia tylko właściciel lokalny (`rtt wlacz/
 * wylacz` przez Session.setRttEnabled); [peerEnabled] to stan
 * zgłoszony przez rozmówcę ramką rtt_state. Wysyłka wymaga obu
 * oraz zaakceptowanego połączenia (sprawdza sesja). Wyłączenie
 * lokalne czyści bieżący tekst, historię i bufory.
 */
class RttChannel {
    var localEnabled: Boolean = false
        private set

    var peerEnabled: Boolean = false
        private set

    private var nextSeq: Int = 0
    private var expectedSeq: Int = 0
    private val buffer: MutableMap<Int, RttFrame> = mutableMapOf()
    private var ownCurrent: String = ""
    private var peerCurrent: String = ""
    private var history: List<String> = emptyList() // linie rozmówcy
    private var ownHistory: List<String> = emptyList()
    private var rateWindowStart: Double = 0.0
    private var rateChars: Int = 0

    /** Czy obie strony włączyły RTT (sesja dokłada akceptację). */
    val canSend: Boolean
        get() = localEnabled && peerEnabled

    fun setLocalEnabled(enabled: Boolean) {
        localEnabled = enabled
        if (!enabled) clearLocal()
    }

    fun setPeerEnabled(enabled: Boolean) {
        peerEnabled = enabled
        if (!enabled) {
            // Rozmówca wyłączył RTT: jego bieżąca linia znika,
            // historia sesji zostaje do rozłączenia. Numeracja
            // ramek rozmówcy biegnie dalej po ponownym włączeniu,
            // więc expectedSeq zostaje.
            peerCurrent = ""
            buffer.clear()
        }
    }

    /** Rozłączenie / zgoda wylacz: RTT gaśnie, historia znika. */
    fun reset() {
        localEnabled = false
        peerEnabled = false
        clearLocal()
        nextSeq = 0
        expectedSeq = 0
    }

    private fun clearLocal() {
        ownCurrent = ""
        peerCurrent = ""
        history = emptyList()
        ownHistory = emptyList()
        buffer.clear()
        rateChars = 0
    }

    fun status(): RttStatus = RttStatus(
        localEnabled = localEnabled,
        peerEnabled = peerEnabled,
        current = peerCurrent,
        ownCurrent = ownCurrent,
        history = history,
        ownHistory = ownHistory,
    )

    // -- wysyłka: ramki z numerem sekwencji ---------------------------

    private fun checkRate(chars: Int, now: Double) {
        if (now - rateWindowStart >= 1.0) {
            rateWindowStart = now
            rateChars = 0
        }
        if (rateChars + chars > RTT_MAX_CHARS_PER_SECOND) {
            throw RttError(
                "RTT: przekroczony limit tempa " +
                    "($RTT_MAX_CHARS_PER_SECOND znaków/s), nic nie wysłano.",
            )
        }
        rateChars += chars
    }

    /**
     * Ramki insert dla tekstu pisanego na żywo (chunki maks. 32
     * znaki). Limit linii i tempa sprawdzane dla całego wywołania
     * przed pierwszą ramką: nadmiar to wyjątek i nic nie wychodzi.
     * [now] to zegar sesji w sekundach (Session.setNow).
     */
    fun makeInsertFrames(text: String?, now: Double): List<RttFrame> {
        val value = text.orEmpty()
        if (value.isEmpty()) return emptyList()
        val chars = codePointLength(value)
        if (codePointLength(ownCurrent) + chars > RTT_MAX_LINE_CHARS) {
            throw RttError(
                "RTT: bieżąca linia maks. $RTT_MAX_LINE_CHARS " +
                    "znaków, nic nie wysłano.",
            )
        }
        checkRate(chars, now)
        val frames = mutableListOf<RttFrame>()
        var offset = 0
        while (offset < value.length) {
            val end = value.offsetByCodePoints(
                offset,
                minOf(
                    RTT_MAX_CHUNK_CHARS,
                    value.codePointCount(offset, value.length),
                ),
            )
            val chunk = value.substring(offset, end)
            frames.add(RttFrame(seq = nextSeq, op = RTT_OP_INSERT, text = chunk))
            nextSeq += 1
            ownCurrent += chunk
            offset = end
        }
        return frames
    }

    fun makeBackspaceFrame(count: Int = 1): RttFrame {
        val clamped = count.coerceIn(0, codePointLength(ownCurrent))
        val frame = RttFrame(seq = nextSeq, op = RTT_OP_BACKSPACE, count = clamped)
        nextSeq += 1
        if (clamped > 0) ownCurrent = dropLastCodePoints(ownCurrent, clamped)
        return frame
    }

    fun makeNewlineFrame(): RttFrame {
        val frame = RttFrame(seq = nextSeq, op = RTT_OP_NEWLINE)
        nextSeq += 1
        if (ownCurrent.isNotEmpty()) {
            ownHistory = (ownHistory + ownCurrent).takeLast(RTT_MAX_HISTORY_LINES)
            ownCurrent = ""
        }
        return frame
    }

    fun makeClearFrame(): RttFrame {
        val frame = RttFrame(seq = nextSeq, op = RTT_OP_CLEAR)
        nextSeq += 1
        ownCurrent = ""
        return frame
    }

    // -- odbiór: kolejność, duplikaty, snapshot na żywo ----------------

    /**
     * Przyjmuje ramkę rozmówcy. Zwraca snapshot po zastosowaniu
     * wszystkich ramek, które dało się ułożyć w kolejności, albo
     * null dla duplikatu / ramki czekającej na brakującą. Luka
     * większa niż okno (bufor > 32) przeskakuje do najstarszej
     * ramki z bufora. Wywołujący (sesja) sprawdza wcześniej:
     * znajomy, akceptacja połączenia i localEnabled.
     */
    fun applyFrame(frame: RttFrame): RttSnapshot? {
        if (frame.seq < expectedSeq || frame.seq in buffer) {
            return null // duplikat / już zastosowana
        }
        buffer[frame.seq] = frame
        var applied = false
        while (buffer.containsKey(expectedSeq)) {
            applyLocked(buffer.remove(expectedSeq)!!)
            expectedSeq += 1
            applied = true
        }
        if (!applied && buffer.size > RTT_REORDER_WINDOW) {
            // Duża luka: przeskok do najstarszej ramki, żeby tekst
            // nie stanął na zawsze na zgubionym pakiecie.
            expectedSeq = buffer.keys.min()
            while (buffer.containsKey(expectedSeq)) {
                applyLocked(buffer.remove(expectedSeq)!!)
                expectedSeq += 1
            }
            applied = true
        }
        if (!applied) return null
        return RttSnapshot(current = peerCurrent, history = history)
    }

    private fun applyLocked(frame: RttFrame) {
        when (frame.op) {
            RTT_OP_INSERT -> {
                val room = RTT_MAX_LINE_CHARS - codePointLength(peerCurrent)
                if (room > 0) peerCurrent += takeCodePoints(frame.text, room)
            }
            RTT_OP_BACKSPACE -> {
                if (frame.count > 0) {
                    peerCurrent = dropLastCodePoints(peerCurrent, frame.count)
                }
            }
            RTT_OP_NEWLINE -> {
                if (peerCurrent.isNotEmpty()) {
                    history = (history + peerCurrent)
                        .takeLast(RTT_MAX_HISTORY_LINES)
                    peerCurrent = ""
                }
            }
            RTT_OP_CLEAR -> peerCurrent = ""
        }
    }
}
