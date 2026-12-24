package pl.armani.komunikator.core

// Sesja 1:1 ze znajomym: połączenie, wiadomości tekstowe, przepływ
// myśli, kanał głosu odbiorcy, RTT (tekst na żywo, Rtt.kt)
// i interfejs WebRTC (WebRtc.kt). Odpowiednik rdzenia klasy
// Communicator z communicator.py i node/src/session.js (bez sieci
// i audio sprzętowego — transport i syntezator są interfejsami).
//
// Reguły bez zmian: sesja tylko dla friend+enabled z książki
// (rozpoznanie po id, adresie sieciowym albo numerze telefonu —
// sam numer nie daje prawa połączenia obcemu), audio dopiero
// po akceptacji odbiorcy, rozłączenie w każdej chwili.
//
// Bramka zgody nadawcy (SenderConsent.kt): żadna transmisja
// wychodząca bez zgody lokalnego właściciela. Jawna komenda
// (zadzwon/mysl/wiadomosc/odbierz/odrzuc/rozlacz) = zgoda na tę
// jedną transmisję. Automatyczne/w tle (myśl ze źródła
// automatycznego i jej kolejka po czasie, ponowna wysyłka,
// telemetria, automatyczne odpowiedzi sygnalizacyjne) wymaga
// osobnego świadomego włączenia kanału, domyślnie wyłączone.
// Wyłączenie zgody czyści kolejkę myśli i nic nie wznawia się
// po cichu; resetuje też RTT (historia znika) i zamyka WebRTC.
// RTT i WebRTC są domyślnie wyłączone: jawne włączenie przez
// właściciela w zaakceptowanym połączeniu (rtt wlacz /
// webRtc.enable()) jest zgodą na ten strumień, automatyczne
// w tle nie istnieją. Właściciel/root jest zawsze lokalny: każdy
// użytkownik u siebie jest „Armanim" swojego systemu, nie ma
// globalnego administratora ani zdalnej komendy zgody.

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
 * @param book książka adresowa lokalnego właściciela
 * @param peerId id / adres sieciowy / numer telefonu znajomego;
 *   obcy jest odrzucany od razu (requireFriend)
 * @param voiceProfile profil głosu nadawcy (klon) do syntezy myśli
 * @param deliveryRouter kanał głosu odbiorcy (słuchawki/V2K)
 * @param telemetry opcjonalna telemetria (domyślnie instancja
 *   procesu; biała lista atrybutów, bez treści, nazw, IP i ID).
 *   Sesja podstawia jej swoją zgodę nadawcy, więc rekordy
 *   wychodzą tylko po `zgoda wlacz telemetria`.
 * @param consent bramka zgody nadawcy lokalnego właściciela;
 *   domyślnie wszystkie kanały w tle wyłączone.
 * @param webRtcBackend wstrzyknięty stos WebRTC (np. org.webrtc
 *   w android/); bez niego WebRTC jest niedostępny z powodem.
 * @param webRtcConfig serwery ICE tylko od użytkownika;
 *   domyślnie żaden obcy STUN/TURN.
 */
class Session(
    val book: AddressBook,
    peerId: String,
    val transport: Transport = InMemoryTransport(),
    val synthesizer: VoiceSynthesizer = NoSynthesizer(),
    val voiceProfile: SenderVoiceProfile? = null,
    val deliveryRouter: VoiceDeliveryRouter = VoiceDeliveryRouter(),
    val telemetry: Telemetry = getTelemetry(),
    val consent: SenderConsent = SenderConsent(),
    webRtcBackend: WebRtcBackend? = null,
    webRtcConfig: WebRtcConfig = WebRtcConfig(),
) {
    init {
        // Jedna zgoda lokalnego właściciela bramkuje też telemetrię.
        telemetry.consent = consent
    }

    /** Id znajomego po rozpoznaniu selektora w książce. */
    val peerId: String = book.requireFriend(peerId).id

    val call: CallManager = CallManager(this.peerId)
    val thoughts: ThoughtQueue = ThoughtQueue()
    val messages: MutableList<TextMessage> = mutableListOf()

    /** Kanał RTT tej sesji (domyślnie wyłączony u obu stron). */
    val rtt: RttChannel = RttChannel()

    /**
     * Transport WebRTC tej sesji: sygnalizacja transportem
     * kontrolnym, zdalne audio kanałem odbiorcy, bramki
     * znajomy + akceptacja + jawne włączenie właściciela.
     * Bez wstrzykniętego backendu niedostępny z jasnym powodem.
     */
    val webRtc: WebRtcTransport = WebRtcTransport(
        book = book,
        peerId = this.peerId,
        backend = webRtcBackend ?: NoWebRtcBackend(),
        config = webRtcConfig,
        consent = consent,
        deliveryRouter = deliveryRouter,
        signaling = { message -> transport.sendControl(message) },
        callAccepted = { audioAllowed },
        callIdProvider = { call.callId },
    )

    /** Alias nazwy z Node (voiceRouter). */
    val voiceRouter: VoiceDeliveryRouter
        get() = deliveryRouter

    var now: Double = 0.0
        private set

    // Jawna zgoda właściciela na bieżące połączenie (zadzwon albo
    // odbierz, ewentualnie włączony kanał tła przy ponownej
    // wysyłce/myśli automatycznej): ramki audio wychodzą tylko
    // w ramach tego połączenia i po akceptacji odbiorcy.
    private var senderCallConsent: Boolean = false

    /** Zegar monotoniczny sesji (sekundy); testy ustawiają ręcznie. */
    fun setNow(now: Double) {
        this.now = now
    }

    val state: CallState
        get() = call.state

    val audioAllowed: Boolean
        get() = call.audioAllowed

    /** Read-only view for the Android JNI policy bridge; cannot grant consent. */
    val senderConsentActive: Boolean
        get() = senderCallConsent

    /**
     * Dzwonienie do znajomego. Domyślnie jawna komenda zadzwon =
     * zgoda na tę jedną transmisję. [TransmissionOrigin.AUTOMATIC]
     * to ponowne dzwonienie w tle i wymaga kanału RETRY
     * (`zgoda wlacz ponowna`), inaczej nic nie wychodzi.
     */
    fun initiateCall(
        origin: TransmissionOrigin = TransmissionOrigin.EXPLICIT_COMMAND,
    ): String = initiateCallGated(origin, BackgroundChannel.RETRY)

    /** Ponowne dzwonienie w tle: bez kanału RETRY zablokowane. */
    fun retryCall(): String = initiateCall(TransmissionOrigin.AUTOMATIC)

    private fun initiateCallGated(
        origin: TransmissionOrigin,
        automaticChannel: BackgroundChannel,
    ): String {
        consent.require(origin, automaticChannel, "połączenie wychodzące")
        // Książka mogła się zmienić od utworzenia sesji: reguła
        // friend+enabled obowiązuje przy każdym dzwonieniu.
        book.requireFriend(peerId)
        // Nowe połączenie zaczyna z czystym RTT i zamkniętym
        // WebRTC: oba włącza się jawnie dopiero po akceptacji.
        rtt.reset()
        webRtc.close()
        val callId = call.initiate(now)
        senderCallConsent = true
        telemetry.record("call.initiate", "ringing")
        transport.sendControl(mapOf("type" to "invite", "callId" to callId))
        return callId
    }

    fun onInvite(callId: String): String {
        val action = call.onInvite(callId, now)
        if (action == "ring") {
            rtt.reset()
            webRtc.close()
        }
        // Automatyczna odpowiedź sygnalizacyjna (ringing/busy) to
        // transmisja wychodząca bez jawnej komendy: wychodzi tylko
        // przy włączonym kanale SIGNALING. Bez niego dzwonek działa
        // lokalnie, a właściciel decyduje jawnie odbierz/odrzuc.
        if (consent.allows(
                TransmissionOrigin.AUTOMATIC,
                BackgroundChannel.SIGNALING,
            )
        ) {
            val reply = when (action) {
                "ring" -> "ringing"
                "duplicate" -> "ringing"
                "accept-again" -> "accept"
                else -> "busy"
            }
            transport.sendControl(mapOf("type" to reply, "callId" to callId))
        }
        return action
    }

    /** Jawna komenda odbierz: zgoda na to połączenie i odpowiedź. */
    fun acceptCall(): String {
        val callId = call.accept()
        senderCallConsent = true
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

    /** Jawna komenda odrzuc. */
    fun rejectCall(): String {
        val callId = call.reject()
        senderCallConsent = false
        telemetry.record("call.reject", "ok")
        transport.sendControl(mapOf("type" to "reject", "callId" to callId))
        thoughts.clear("połączenie odrzucone")
        resetRttAndWebRtc()
        return callId
    }

    fun onReject(callId: String): Boolean {
        if (!call.onReject(callId)) return false
        senderCallConsent = false
        thoughts.clear("połączenie odrzucone przez rozmówcę")
        resetRttAndWebRtc()
        return true
    }

    /**
     * Rozłączenie w każdej chwili; czyści kolejkę myśli,
     * resetuje RTT (historia tylko sesji znika) i zamyka WebRTC.
     */
    fun endCall(): String? {
        val callId = call.end()
        if (callId == null) {
            resetRttAndWebRtc()
            return null
        }
        senderCallConsent = false
        telemetry.record("call.end", "ended")
        transport.sendControl(mapOf("type" to "end", "callId" to callId))
        thoughts.clear("połączenie zakończone")
        resetRttAndWebRtc()
        return callId
    }

    fun onRemoteEnd(callId: String): Boolean {
        if (!call.onRemoteEnd(callId)) return false
        senderCallConsent = false
        telemetry.record("call.remote_end", "ended")
        thoughts.clear("połączenie zakończone przez rozmówcę")
        resetRttAndWebRtc()
        return true
    }

    /** Timeout dzwonienia i kolejki myśli względem zegara sesji. */
    fun tick(): Boolean {
        val expiredCall = call.tick(now)
        if (expiredCall) {
            senderCallConsent = false
            thoughts.clear("timeout dzwonienia")
            resetRttAndWebRtc()
        }
        return expiredCall
    }

    /**
     * Świadome włączenie kanału tła przez lokalnego właściciela
     * (CLI `zgoda wlacz [kanal]`; bez kanału wszystkie).
     * Włączenie nie odtwarza kolejki wyczyszczonej przy wyłączeniu.
     */
    fun enableBackgroundConsent(channel: BackgroundChannel? = null) {
        if (channel == null) consent.enableAll() else consent.enable(channel)
    }

    /**
     * Wyłączenie zgody na tło (CLI `zgoda wylacz [kanal]`; bez
     * kanału wszystkie). Zawsze czyści kolejkę myśli: nic z niej
     * nie wyjdzie później po cichu, także po ponownym włączeniu.
     * Resetuje też RTT (historia sesji znika; rozmówca dostaje
     * rtt_state enabled=false, żeby przestał wysyłać) i zamyka
     * WebRTC. Zwraca wyczyszczone myśli.
     */
    fun disableBackgroundConsent(
        channel: BackgroundChannel? = null,
    ): List<ThoughtDelivery> {
        if (channel == null) consent.disableAll() else consent.disable(channel)
        if (rtt.localEnabled && call.audioAllowed) {
            // Jawna komenda zgoda wylacz właściciela: jedno
            // powiadomienie zatrzymujące strumień rozmówcy.
            transport.sendControl(
                mapOf(
                    "type" to "rtt_state",
                    "callId" to call.callId,
                    "enabled" to false,
                ),
            )
        }
        resetRttAndWebRtc()
        return thoughts.clear("zgoda nadawcy na tło wyłączona")
    }

    // RTT i WebRTC żyją tylko w zaakceptowanym połączeniu:
    // koniec/odrzucenie/timeout/zgoda wylacz gaszą oba i czyszczą
    // historię RTT. Nic nie wznawia się po cichu.
    private fun resetRttAndWebRtc() {
        rtt.reset()
        webRtc.close()
    }

    /**
     * Wiadomość tekstowa tylko do znajomego; nie otwiera audio.
     * Zwraca status "sent"; wiadomość ląduje też w [messages].
     */
    fun sendTextMessage(
        text: String?,
        origin: TransmissionOrigin = TransmissionOrigin.EXPLICIT_COMMAND,
    ): String {
        // Jawna komenda wiadomosc = zgoda na tę jedną; automatyczna
        // (ponowna) wysyłka wymaga kanału RETRY.
        consent.require(
            origin,
            BackgroundChannel.RETRY,
            "wiadomość tekstowa",
        )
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

    /** Ponowna wysyłka wiadomości w tle: bez kanału RETRY nic nie leci. */
    fun resendTextMessage(text: String?): String =
        sendTextMessage(text, TransmissionOrigin.AUTOMATIC)

    /**
     * Myśl jako tekst: dzwoni do znajomego, czeka w kolejce na
     * akceptację, po odebraniu rozmówca słyszy ją głosem nadawcy
     * (syntezator) albo jako tekst/TTS systemowy (fallback).
     * Przed akceptacją nic nie leci: ani audio, ani synteza.
     */
    fun sendThought(
        text: String?,
        origin: TransmissionOrigin = TransmissionOrigin.EXPLICIT_COMMAND,
    ): ThoughtDelivery {
        // Jawna komenda mysl = zgoda na tę jedną transmisję (także
        // gdy czeka w kolejce na akceptację odbiorcy). Myśl
        // automatyczna wymaga kanału QUEUED_THOUGHT przed
        // dzwonieniem i przed kolejką: bez zgody nic nie wychodzi
        // i nic nie zostaje w kolejce.
        consent.require(
            origin,
            BackgroundChannel.QUEUED_THOUGHT,
            "myśl ze źródła automatycznego",
        )
        val cleaned = validateThoughtText(text)
        if (!book.canConnect(peerId)) {
            throw IllegalArgumentException(
                "Brak połączenia z $peerId: myśl może pójść tylko do " +
                    "aktywnego znajomego (friend+enabled) z książki.",
            )
        }
        if (call.state == CallState.IDLE || call.state == CallState.ENDED) {
            initiateCallGated(origin, BackgroundChannel.QUEUED_THOUGHT)
        }
        var mode: String? = null
        val status = thoughts.submit(
            text = cleaned,
            peerId = peerId,
            canConnect = true,
            audioAllowed = call.audioAllowed,
            now = now,
            origin = origin,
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
            origin = origin,
        )
    }

    /** Myśl ze źródła automatycznego: bez kanału kolejki zablokowana. */
    fun submitAutomaticThought(text: String?): ThoughtDelivery =
        sendThought(text, TransmissionOrigin.AUTOMATIC)

    /**
     * Pobiera jedną myśl ze źródła automatycznego (plik/zewnętrzne)
     * i zgłasza ją jak myśl automatyczną. Bramka jest PRZED poll:
     * bez zgody źródło nie jest nawet odpytywane, więc myśl nie
     * ginie po cichu i nic nie wychodzi. Zwraca null, gdy źródło
     * nie ma myśli.
     */
    fun pollThoughtSource(source: ThoughtSource): ThoughtDelivery? {
        consent.require(
            TransmissionOrigin.AUTOMATIC,
            BackgroundChannel.QUEUED_THOUGHT,
            "myśl ze źródła automatycznego",
        )
        val text = source.poll() ?: return null
        return submitAutomaticThought(text)
    }

    /**
     * Ramka audio do rozmówcy: wysyłana dopiero po akceptacji.
     * Przed nią zgłasza wyjątek i nic nie wysyła.
     */
    fun sendAudioFrame(pcm: ByteArray): Boolean {
        if (!senderCallConsent) {
            throw SenderConsentDenied(
                "Brak zgody nadawcy na ramkę audio: połączenie nie " +
                    "zaczęło się jawną komendą właściciela (zadzwon/" +
                    "odbierz) ani włączonym kanałem tła. Nic nie wysłano.",
            )
        }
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

    // -- RTT: tekst na żywo znak po znaku (Rtt.kt) --------------------
    //
    // Tylko w aktywnej sesji ze znajomym po akceptacji
    // (audioAllowed), domyślnie wyłączony u obu stron. Jawne
    // włączenie przez użytkownika (rtt wlacz) jest zgodą nadawcy
    // na ten strumień; automatyczny RTT w tle nie istnieje.
    // Wysyłka tylko gdy obie strony włączyły RTT. Wyłączenie
    // przez odbiorcę albo nadawcę zatrzymuje strumień natychmiast.

    /**
     * Jawne włączenie/wyłączenie RTT przez lokalnego właściciela
     * (CLI `rtt wlacz|wylacz`). Włączenie przed akceptacją
     * połączenia to wyjątek i nic nie wychodzi; w połączeniu
     * wysyła rtt_state do rozmówcy. Wyłączenie w każdej chwili:
     * w połączeniu wysyła rtt_state enabled=false (nadawca
     * przestaje), lokalnie czyści bieżący tekst, historię
     * i bufory. Zwraca stan RTT po zmianie.
     */
    fun setRttEnabled(enabled: Boolean): RttStatus {
        if (!enabled) {
            val inCall = call.audioAllowed
            rtt.setLocalEnabled(false)
            if (inCall) {
                // Jawna komenda rtt wylacz = zgoda na to jedno
                // powiadomienie zatrzymujące strumień.
                consent.require(
                    TransmissionOrigin.EXPLICIT_COMMAND, null,
                    "powiadomienie rtt_state",
                )
                transport.sendControl(
                    mapOf(
                        "type" to "rtt_state",
                        "callId" to call.callId,
                        "enabled" to false,
                    ),
                )
            }
            return rtt.status()
        }
        if (!call.audioAllowed) {
            throw RttError(
                "RTT dopiero po akceptacji połączenia przez " +
                    "odbiorcę: włączenie przed akceptacją odrzucone, " +
                    "nic nie wysłano.",
            )
        }
        if (!book.canConnect(peerId)) {
            throw RttError(
                "Brak połączenia z $peerId: RTT tylko do aktywnego " +
                    "znajomego (friend+enabled) z książki. Nic nie wysłano.",
            )
        }
        if (!senderCallConsent) {
            throw SenderConsentDenied(
                "Brak zgody nadawcy na RTT: połączenie nie zaczęło " +
                    "się jawną komendą właściciela (zadzwon/odbierz) " +
                    "ani włączonym kanałem tła. Nic nie wysłano.",
            )
        }
        // Jawne rtt wlacz właściciela = zgoda na ten strumień
        // (jednorazowy permit na włączenie; wyłączenie w każdej
        // chwili zatrzymuje strumień natychmiast).
        consent.requirePermit(consent.issueExplicitPermit("rtt"))
        rtt.setLocalEnabled(true)
        transport.sendControl(
            mapOf(
                "type" to "rtt_state",
                "callId" to call.callId,
                "enabled" to true,
            ),
        )
        return rtt.status()
    }

    /**
     * Stan RTT zgłoszony przez rozmówcę (ramka rtt_state z jego
     * transportu; sesja jest 1:1, więc nadawcą jest peer).
     * Włączenie liczy się tylko w zaakceptowanym połączeniu ze
     * znajomym; wyłączenie zawsze zatrzymuje strumień rozmówcy
     * i czyści jego bieżącą linię oraz bufor kolejności.
     */
    fun onRttState(enabled: Boolean): RttStatus {
        if (!enabled) {
            rtt.setPeerEnabled(false)
        } else if (call.audioAllowed && book.canConnect(peerId)) {
            rtt.setPeerEnabled(true)
        }
        return rtt.status()
    }

    /**
     * Tekst pisany na żywo: ramki insert w chunkach maks. 32
     * znaki {type: "rtt", callId, seq, op: "insert", text}.
     * Tylko gdy obie strony włączyły RTT, połączenie jest
     * zaakceptowane, a peer to friend+enabled; inaczej wyjątek
     * i nic nie wychodzi. Limity linii (1000) i tempa
     * (100 znaków/s wg zegara sesji) też: nadmiar = wyjątek
     * i nic nie wychodzi dla tego wywołania. Zwraca wysłane ramki.
     */
    fun sendRttText(text: String?): List<Map<String, Any?>> {
        requireRttSendGate()
        val frames = rtt.makeInsertFrames(text, now)
        return frames.map { frame -> sendRttFrame(frame) }
    }

    /** Backspace na żywo: ramka {type: "rtt", callId, seq, op, count}. */
    fun sendRttBackspace(count: Int = 1): Map<String, Any?> {
        requireRttSendGate()
        return sendRttFrame(rtt.makeBackspaceFrame(count))
    }

    /** Koniec linii RTT: linia ląduje w historii tylko tej sesji. */
    fun sendRttNewline(): Map<String, Any?> {
        requireRttSendGate()
        return sendRttFrame(rtt.makeNewlineFrame())
    }

    /** Wyczyszczenie bieżącej linii RTT u obu stron. */
    fun sendRttClear(): Map<String, Any?> {
        requireRttSendGate()
        return sendRttFrame(rtt.makeClearFrame())
    }

    /**
     * Ramka RTT od rozmówcy: snapshot bieżącej linii i historii
     * sesji do wyświetlenia na żywo, albo null (obcy/nie-peer,
     * brak akceptacji, lokalny RTT wyłączony, rozmówca nie
     * włączył RTT, zły callId/format, duplikat, ramka czeka
     * w buforze kolejności na brakującą).
     */
    fun receiveRttFrame(
        senderSelector: String,
        frame: Map<String, Any?>,
    ): RttSnapshot? {
        if (!call.audioAllowed || !rtt.localEnabled || !rtt.peerEnabled) {
            return null
        }
        val sender: User? = try {
            book.resolveUser(senderSelector)
        } catch (error: Exception) {
            null // nieprawidłowy adres/numer = obcy
        }
        if (sender == null || sender.id != peerId || !sender.canConnect) {
            return null
        }
        if (frame["type"] != "rtt" || frame["callId"] != call.callId) {
            return null
        }
        val parsed = RttFrame.fromMap(frame) ?: return null
        val snapshot = rtt.applyFrame(parsed) ?: return null
        telemetry.record(
            "rtt.frame",
            "delivered",
            mapOf(
                "direction" to "in",
                "length_bucket" to lengthBucket(codePointLength(parsed.text)),
            ),
        )
        return snapshot
    }

    /** Stan RTT sesji (obie strony, linie na żywo, historia sesji). */
    fun rttStatus(): RttStatus = rtt.status()

    private fun requireRttSendGate() {
        if (!call.audioAllowed) {
            throw RttError(
                "RTT dopiero po akceptacji połączenia przez " +
                    "odbiorcę: nic nie wysłano.",
            )
        }
        if (!book.canConnect(peerId)) {
            throw RttError(
                "Brak połączenia z $peerId: RTT tylko do aktywnego " +
                    "znajomego (friend+enabled) z książki. Nic nie wysłano.",
            )
        }
        if (!senderCallConsent) {
            throw SenderConsentDenied(
                "Brak zgody nadawcy na RTT: połączenie nie zaczęło " +
                    "się jawną komendą właściciela (zadzwon/odbierz) " +
                    "ani włączonym kanałem tła. Nic nie wysłano.",
            )
        }
        if (!rtt.localEnabled) {
            throw RttError(
                "RTT wyłączony lokalnie (domyślnie): jawne rtt wlacz " +
                    "właściciela jest zgodą na ten strumień. Nic nie wysłano.",
            )
        }
        if (!rtt.peerEnabled) {
            throw RttError(
                "Rozmówca nie włączył RTT (albo wyłączył): strumień " +
                    "wymaga włączenia u obu stron. Nic nie wysłano.",
            )
        }
    }

    private fun sendRttFrame(frame: RttFrame): Map<String, Any?> {
        val message = frame.toMap(call.callId)
        transport.sendControl(message)
        // Telemetria RTT: tylko kierunek i przedział długości,
        // nigdy treść, nazwa ani ID.
        telemetry.record(
            "rtt.frame",
            "sent",
            mapOf(
                "direction" to "out",
                "length_bucket" to lengthBucket(codePointLength(frame.text)),
            ),
        )
        return message
    }

    private fun flushThoughts(): List<ThoughtDelivery> =
        thoughts.flush(
            audioAllowed = call.audioAllowed,
            now = now,
            // Bramka w chwili dostarczenia: myśl automatyczna bez
            // włączonego kanału kolejki jest czyszczona, nie wysyłana.
            canDeliver = { origin ->
                consent.allows(origin, BackgroundChannel.QUEUED_THOUGHT)
            },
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
