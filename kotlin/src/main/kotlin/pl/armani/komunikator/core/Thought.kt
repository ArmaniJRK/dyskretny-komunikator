package pl.armani.komunikator.core

import java.io.File
import java.io.RandomAccessFile

// Przepływ „myśl -> tekst -> głos nadawcy -> połączenie”.
// Odpowiednik thought_voice.py i node/src/thought.js.
//
// Uczciwie: prototyp nie czyta myśli. Źródło myśli oddaje gotowy
// tekst (wpisany, z pliku albo w przyszłości z zewnętrznego
// urządzenia, np. BCI); prawdziwe źródło myśli nie istnieje
// w tym kodzie i nie ma tu nadajnika V2K. Po akceptacji tekst
// wypowiada syntezator głosem nadawcy (interfejs z Voice.kt;
// prawdziwe Fish/Piper nie są przeportowane), a dostarczenie idzie
// kanałem odbiorcy (VoiceDelivery.kt) po jego stronie połączenia.

const val MAX_THOUGHT_CHARS: Int = 1000
const val THOUGHT_QUEUE_LIMIT: Int = 20
const val THOUGHT_QUEUE_TIMEOUT_SECONDS: Int = 120

fun validateThoughtText(text: String?): String {
    val cleaned = text?.trim().orEmpty()
    if (cleaned.isEmpty()) {
        throw IllegalArgumentException("Pusta myśl: brak tekstu do wypowiedzenia.")
    }
    // Liczba znaków jak [...cleaned].length w Node (punkty kodowe).
    if (cleaned.codePointCount(0, cleaned.length) > MAX_THOUGHT_CHARS) {
        throw IllegalArgumentException("Myśl za długa (maks. $MAX_THOUGHT_CHARS znaków).")
    }
    return cleaned
}

/**
 * Interfejs źródła myśli: [poll] zwraca tekst jednej myśli albo
 * null, gdy nic nie czeka.
 */
interface ThoughtSource {
    val name: String
    fun poll(): String?
}

/** Myśli wpisywane ręcznie (komenda mysl <tekst>). */
class TypedThoughtSource : ThoughtSource {
    override val name: String = "typed"
    private val queue: ArrayDeque<String> = ArrayDeque()

    fun submit(text: String): String {
        val cleaned = validateThoughtText(text)
        queue.addLast(cleaned)
        return cleaned
    }

    override fun poll(): String? = queue.removeFirstOrNull()

    val pending: Int
        get() = queue.size
}

/** Myśli z pliku tekstowego: jedna myśl na linię, tylko dopisane. */
class FileThoughtSource(val path: String) : ThoughtSource {
    override val name: String = "file"
    private var offset: Long = 0
    private val pendingLines: ArrayDeque<String> = ArrayDeque()

    override fun poll(): String? {
        if (pendingLines.isEmpty()) readNewLines()
        return pendingLines.removeFirstOrNull()
    }

    private fun readNewLines() {
        val file = File(path)
        if (!file.isFile) return // brak pliku = brak myśli, bez wyjątku
        val size = file.length()
        if (size < offset) offset = 0 // plik przycięty/nowy
        if (size == offset) return
        RandomAccessFile(file, "r").use { raf ->
            val buffer = ByteArray((size - offset).toInt())
            raf.seek(offset)
            raf.readFully(buffer)
            offset = size
            for (line in String(buffer, Charsets.UTF_8).split(Regex("\r?\n"))) {
                val cleaned = line.trim()
                if (cleaned.isNotEmpty()) pendingLines.addLast(cleaned)
            }
        }
    }
}

/**
 * Miejsce na przyszłe zewnętrzne źródło myśli (np. BCI).
 * Bez callbacka źródło jest niedostępne i mówi o tym wprost.
 */
class ExternalThoughtSource(
    private val callback: (() -> String?)? = null,
) : ThoughtSource {
    override val name: String = "external"

    val available: Boolean
        get() = callback != null

    override fun poll(): String? {
        val activeCallback = callback ?: throw IllegalArgumentException(
            "Brak podłączonego zewnętrznego źródła myśli: prototyp nie czyta " +
                "myśli, odbiera tylko tekst z wpisanego, plikowego albo " +
                "podłączonego źródła.",
        )
        val text = activeCallback() ?: return null
        return validateThoughtText(text)
    }
}

/** Wynik obsługi jednej myśli w kolejce (status jak w Node). */
data class ThoughtDelivery(
    val status: String, // sent | queued | expired | cleared
    val text: String,
    val peerId: String,
    val mode: String? = null,
    val reason: String? = null,
    // Jawna komenda mysl albo źródło automatyczne (bramka zgody).
    val origin: TransmissionOrigin = TransmissionOrigin.EXPLICIT_COMMAND,
)

/**
 * Kolejka myśli przed akceptacją: limit 20, timeout 120 s,
 * brak dostarczenia przed akceptacją, odmowa dla nie-znajomego.
 * Dostarczenie wykonuje callback deliver(text), wołany wyłącznie,
 * gdy audioAllowed; w sesji callback syntezuje głos nadawcy
 * i wysyła ramki transportem do kanału odbiorcy.
 */
class ThoughtQueue(
    val limit: Int = THOUGHT_QUEUE_LIMIT,
    val timeoutSeconds: Double = THOUGHT_QUEUE_TIMEOUT_SECONDS.toDouble(),
) {
    private data class QueuedThought(
        val text: String,
        val peerId: String,
        val deadline: Double,
        val origin: TransmissionOrigin,
    )

    private val queue: MutableList<QueuedThought> = mutableListOf()

    val pending: Int
        get() = queue.size

    /**
     * Zgłasza myśl; zwraca status "sent" (po akceptacji, dostarczona
     * od razu) albo "queued" (czeka na akceptację połączenia).
     */
    fun submit(
        text: String,
        peerId: String,
        canConnect: Boolean,
        audioAllowed: Boolean,
        now: Double = 0.0,
        origin: TransmissionOrigin = TransmissionOrigin.EXPLICIT_COMMAND,
        deliver: (String) -> Unit,
    ): String {
        val cleaned = validateThoughtText(text)
        if (!canConnect) {
            throw IllegalArgumentException(
                "Brak połączenia z $peerId: myśl może pójść tylko do aktywnego " +
                    "znajomego (friend+enabled) z książki.",
            )
        }
        expire(now)
        if (audioAllowed) {
            deliver(cleaned)
            return "sent"
        }
        if (queue.size >= limit) {
            throw IllegalArgumentException(
                "Kolejka myśli pełna (limit $limit); poczekaj na " +
                    "akceptację połączenia albo rozłącz.",
            )
        }
        queue.add(QueuedThought(cleaned, peerId, now + timeoutSeconds, origin))
        return "queued"
    }

    /**
     * Po akceptacji wypowiada kolejkę po kolei; przed nią nic.
     * [canDeliver] to bramka zgody nadawcy sprawdzana w chwili
     * dostarczenia: myśl automatyczna bez włączonego kanału
     * kolejki jest czyszczona (status cleared), nie wysyłana
     * i nie zostaje na później. Myśl z jawnej komendy przechodzi
     * jako ta jedna zgoda właściciela.
     */
    fun flush(
        audioAllowed: Boolean,
        now: Double = 0.0,
        canDeliver: (TransmissionOrigin) -> Boolean = { true },
        deliver: (String) -> Unit,
    ): List<ThoughtDelivery> {
        val deliveries = expire(now).toMutableList()
        if (!audioAllowed) return deliveries
        while (queue.isNotEmpty()) {
            val thought = queue.removeAt(0)
            if (!canDeliver(thought.origin)) {
                deliveries.add(
                    ThoughtDelivery(
                        status = "cleared",
                        text = thought.text,
                        peerId = thought.peerId,
                        mode = null,
                        reason = "brak zgody nadawcy na kolejkę myśli " +
                            "w tle (zgoda wlacz kolejka)",
                        origin = thought.origin,
                    ),
                )
                continue
            }
            deliver(thought.text)
            deliveries.add(
                ThoughtDelivery(
                    status = "sent",
                    text = thought.text,
                    peerId = thought.peerId,
                    mode = null,
                    reason = null,
                    origin = thought.origin,
                ),
            )
        }
        return deliveries
    }

    fun clear(reason: String): List<ThoughtDelivery> {
        val cleared = queue.map { thought ->
            ThoughtDelivery(
                status = "cleared",
                text = thought.text,
                peerId = thought.peerId,
                mode = null,
                reason = reason,
                origin = thought.origin,
            )
        }
        queue.clear()
        return cleared
    }

    private fun expire(now: Double): List<ThoughtDelivery> {
        val expired = mutableListOf<ThoughtDelivery>()
        val iterator = queue.iterator()
        while (iterator.hasNext()) {
            val thought = iterator.next()
            if (thought.deadline <= now) {
                expired.add(
                    ThoughtDelivery(
                        status = "expired",
                        text = thought.text,
                        peerId = thought.peerId,
                        mode = null,
                        reason = "timeout oczekiwania na akceptację",
                        origin = thought.origin,
                    ),
                )
                iterator.remove()
            }
        }
        return expired
    }
}
