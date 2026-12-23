package pl.armani.komunikator.core

// Sesja 1:1 ze znajomym: połączenie, wiadomości tekstowe, przepływ
// myśli i kanał głosu odbiorcy. Odpowiednik rdzenia klasy
// Communicator z communicator.py i node/src/session.js (bez sieci
// i audio sprzętowego — transport i syntezator są interfejsami).
//
// Reguły bez zmian: sesja tylko dla friend+enabled z książki
// (rozpoznanie po id, adresie sieciowym albo numerze telefonu —
// sam numer nie daje prawa połączenia obcemu), audio dopiero
// po akceptacji odbiorcy, rozłączenie w każdej chwili.

const val MAX_TEXT_MESSAGE_CHARS: Int = 1000

private const val PCM_FRAME_BYTES: Int = 640 // 20 ms PCM16 mono 16 kHz, jak w Pythonie

/** Wiadomość tekstowa zapisana w sesji (kierunek out/in). */
data class TextMessage(
    val from: String,
    val to: String,
    val text: String,
    val direction: String,
)

/**
 * @param book książka adresowa właściciela
 * @param peerId id / adres sieciowy / numer telefonu znajomego;
 *   obcy jest odrzucany od razu (requireFriend)
 * @param voiceProfile profil głosu nadawcy (klon) do syntezy myśli
 * @param deliveryRouter kanał głosu odbiorcy (słuchawki/V2K)
 * @param telemetry opcjonalna telemetria (domyślnie globalna;
 *   biała lista atrybutów, bez treści, nazw, IP i ID)
 */
class Session(
    val book: AddressBook,
    peerId: String,
    val transport: Transport = InMemoryTransport(),
    val synthesizer: VoiceSynthesizer = NoSynthesizer(),
    val voiceProfile: SenderVoiceProfile? = null,
    val deliveryRouter: VoiceDeliveryRouter = VoiceDeliveryRouter(),
    val telemetry: Telemetry = getTelemetry(),
) {
    /** Id znajomego po rozpoznaniu selektora w książce. */
    val peerId: String = book.requireFriend(peerId).id

    val call: CallManager = CallManager(this.peerId)
    val thoughts: ThoughtQueue = ThoughtQueue()
    val messages: MutableList<TextMessage> = mutableListOf()

    /** Alias nazwy z Node (voiceRouter). */
    val voiceRouter: VoiceDeliveryRouter
        get() = deliveryRouter

    var now: Double = 0.0
        private set

    /** Zegar monotoniczny sesji (sekundy); testy ustawiają ręcznie. */
    fun setNow(now: Double) {
        this.now = now
    }

    val state: CallState
        get() = call.state

    val audioAllowed: Boolean
        get() = call.audioAllowed

    fun initiateCall(): String {
        // Książka mogła się zmienić od utworzenia sesji: reguła
        // friend+enabled obowiązuje przy każdym dzwonieniu.
        book.requireFriend(peerId)
        val callId = call.initiate(now)
        telemetry.record("call.initiate", "ringing")
        transport.sendControl(mapOf("type" to "invite", "callId" to callId))
        return callId
    }

    fun onInvite(callId: String): String {
        val action = call.onInvite(callId, now)
        val reply = when (action) {
            "ring" -> "ringing"
            "duplicate" -> "ringing"
            "accept-again" -> "accept"
            else -> "busy"
        }
        transport.sendControl(mapOf("type" to reply, "callId" to callId))
        return action
    }

    fun acceptCall(): String {
        val callId = call.accept()
        telemetry.record("call.accept", "accepted")
        transport.sendControl(mapOf("type" to "accept", "callId" to callId))
        flushThoughts()
        return callId
    }

    fun onAccept(callId: String): Boolean {
        if (!call.onAccept(callId)) return false
        telemetry.record("call.remote_accept", "accepted")
        flushThoughts()
        return true
    }

    fun rejectCall(): String {
        val callId = call.reject()
        telemetry.record("call.reject", "ok")
        transport.sendControl(mapOf("type" to "reject", "callId" to callId))
        thoughts.clear("połączenie odrzucone")
        return callId
    }

    fun onReject(callId: String): Boolean {
        if (!call.onReject(callId)) return false
        thoughts.clear("połączenie odrzucone przez rozmówcę")
        return true
    }

    /** Rozłączenie w każdej chwili; czyści kolejkę myśli. */
    fun endCall(): String? {
        val callId = call.end() ?: return null
        telemetry.record("call.end", "ended")
        transport.sendControl(mapOf("type" to "end", "callId" to callId))
        thoughts.clear("połączenie zakończone")
        return callId
    }

    fun onRemoteEnd(callId: String): Boolean {
        if (!call.onRemoteEnd(callId)) return false
        telemetry.record("call.remote_end", "ended")
        thoughts.clear("połączenie zakończone przez rozmówcę")
        return true
    }

    /** Timeout dzwonienia i kolejki myśli względem zegara sesji. */
    fun tick(): Boolean {
        val expiredCall = call.tick(now)
        if (expiredCall) thoughts.clear("timeout dzwonienia")
        return expiredCall
    }

    /**
     * Wiadomość tekstowa tylko do znajomego; nie otwiera audio.
     * Zwraca status "sent"; wiadomość ląduje też w [messages].
     */
    fun sendTextMessage(text: String?): String {
        val cleaned = text?.trim().orEmpty()
        if (cleaned.isEmpty()) {
            throw IllegalArgumentException("Pusta wiadomość.")
        }
        val length = cleaned.codePointCount(0, cleaned.length)
        if (length > MAX_TEXT_MESSAGE_CHARS) {
            throw IllegalArgumentException(
                "Wiadomość za długa (maks. $MAX_TEXT_MESSAGE_CHARS znaków).",
            )
        }
        if (!book.canConnect(peerId)) {
            throw IllegalArgumentException(
                "Brak połączenia z $peerId: wiadomość tylko do aktywnego " +
                    "znajomego z książki.",
            )
        }
        messages.add(
            TextMessage(
                from = book.selfUser.id,
                to = peerId,
                text = cleaned,
                direction = "out",
            ),
        )
        telemetry.record(
            "message.text",
            "sent",
            mapOf(
                "direction" to "out",
                "length_bucket" to lengthBucket(length),
            ),
        )
        transport.sendControl(mapOf("type" to "text", "text" to cleaned))
        return "sent"
    }

    /**
     * Myśl jako tekst: dzwoni do znajomego, czeka w kolejce na
     * akceptację, po odebraniu rozmówca słyszy ją głosem nadawcy
     * (syntezator) albo jako tekst/TTS systemowy (fallback).
     * Przed akceptacją nic nie leci: ani audio, ani synteza.
     */
    fun sendThought(text: String?): ThoughtDelivery {
        val cleaned = validateThoughtText(text)
        if (!book.canConnect(peerId)) {
            throw IllegalArgumentException(
                "Brak połączenia z $peerId: myśl może pójść tylko do " +
                    "aktywnego znajomego (friend+enabled) z książki.",
            )
        }
        if (call.state == CallState.IDLE || call.state == CallState.ENDED) {
            initiateCall()
        }
        var mode: String? = null
        val status = thoughts.submit(
            text = cleaned,
            peerId = peerId,
            canConnect = true,
            audioAllowed = call.audioAllowed,
            now = now,
            deliver = { thought -> mode = deliverSpokenText(thought) },
        )
        telemetry.record(
            "thought.submit",
            status,
            mapOf(
                "source" to "typed",
                "length_bucket" to lengthBucket(
                    cleaned.codePointCount(0, cleaned.length),
                ),
                "queue_size" to thoughts.pending,
            ),
        )
        return ThoughtDelivery(
            status = status,
            text = cleaned,
            peerId = peerId,
            mode = mode,
            reason = if (status == "queued") "czeka na akceptację połączenia" else null,
        )
    }

    /**
     * Ramka audio do rozmówcy: wysyłana dopiero po akceptacji.
     * Przed nią zgłasza wyjątek i nic nie wysyła.
     */
    fun sendAudioFrame(pcm: ByteArray): Boolean {
        if (!call.audioAllowed) {
            throw IllegalArgumentException(
                "Brak akceptacji połączenia przez odbiorcę: audio nie płynie " +
                    "przed akceptacją.",
            )
        }
        transport.sendAudioFrame(pcm.copyOf())
        return true
    }

    /**
     * Odebrana ramka głosu: dostarczenie kanałem odbiorcy
     * (słuchawki/V2K) z bramką znajomy + akceptacja + wyciszenie.
     * Nadawcę można wskazać id, adresem sieciowym albo numerem
     * telefonu — liczy się wpis friend+enabled w książce.
     */
    fun receiveAudioFrame(senderSelector: String, pcm: ByteArray): DeliveryResult {
        val sender: User? = try {
            book.resolveUser(senderSelector)
        } catch (error: Exception) {
            null // nieprawidłowy adres/numer = obcy
        }
        val canConnect = sender != null && sender.id == peerId && sender.canConnect
        return deliveryRouter.deliverPcm(
            pcm,
            senderId = sender?.id ?: senderSelector,
            canConnect = canConnect,
            audioAllowed = call.audioAllowed,
        )
    }

    private fun flushThoughts(): List<ThoughtDelivery> =
        thoughts.flush(
            audioAllowed = call.audioAllowed,
            now = now,
            deliver = { thought -> deliverSpokenText(thought) },
        )

    // Wypowiada tekst w zaakceptowanym połączeniu; zwraca tryb.
    // Sklonowany głos nadawcy -> tekst/TTS systemowy u odbiorcy.
    // Ramki audio idą transportem; kanał odbiorcy (V2K/słuchawki)
    // dostarcza je po jego stronie (receiveAudioFrame).
    private fun deliverSpokenText(text: String): String {
        val callId = call.callId
        val profile = voiceProfile
        val pcm = if (profile != null && synthesizer.available) {
            synthesizer.synthesizePcm16(text, profile)
        } else {
            null
        }
        if (pcm != null) {
            transport.sendControl(
                mapOf(
                    "type" to "message",
                    "callId" to callId,
                    "text" to text,
                    "voice" to true,
                ),
            )
            var offset = 0
            while (offset < pcm.size) {
                val end = minOf(offset + PCM_FRAME_BYTES, pcm.size)
                transport.sendAudioFrame(pcm.copyOfRange(offset, end))
                offset += PCM_FRAME_BYTES
            }
            return synthesizer.mode
        }
        transport.sendControl(
            mapOf(
                "type" to "message",
                "callId" to callId,
                "text" to text,
                "voice" to false,
            ),
        )
        return "system_tts"
    }
}
