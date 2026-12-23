package pl.armani.komunikator.core

// WebRTC — interfejs transportu mediów, odpowiednik
// webrtc_transport.py (Python, opcjonalny aiortc).
//
// Uczciwie: prawdziwy stos WebRTC na JVM/Androidzie wymaga
// zewnętrznej biblioteki (np. org.webrtc na Androidzie), a rdzeń
// Kotlin ma zero zależności. Tu jest więc interfejs backendu
// i reguły komunikatora; backend wstrzykuje aplikacja
// (android/ może podpiąć org.webrtc, JVM inny stos), a do testów
// jest FakeWebRtcBackend. Bez backendu WebRTC jest niedostępny
// z jasnym powodem i nic nie wychodzi. WebRtc.kt jest czystym
// Kotlinem bez java.net.http, więc wchodzi do android/ przez
// sourceSets tak jak inne pliki rdzenia.
//
// Reguły (te same co głos, myśli i RTT):
// - konfiguracja STUN/TURN tylko od użytkownika: domyślnie
//   lista serwerów ICE jest PUSTA (tylko kandydaci host/LAN),
//   żaden obcy/publiczny serwer STUN nie jest wpisany na sztywno
//   ani nie jest używany po cichu; dane TURN (username/
//   credential) nigdy nie trafiają do statusu ani toString,
// - sygnalizacja SDP/ICE (offer/answer/ice) tylko do znajomego
//   z książki (friend+enabled) i tylko po akceptacji połączenia
//   (Session.audioAllowed); przed akceptacją i dla obcego
//   blokada i nic nie wychodzi, ramki od obcego są odrzucane,
// - bramka zgody nadawcy (SenderConsent.kt): domyślnie
//   wyłączony, jawne włączenie przez lokalnego właściciela
//   (enable(), jednorazowy ExplicitPermit) jest zgodą na ten
//   strumień w tym połączeniu; automatyczne kandydaty ICE
//   backendu wychodzą tylko w ramach tego włączenia,
//   `zgoda wylacz` zamyka WebRTC (Session.disableBackgroundConsent),
//   rozłączenie też; nie ma zdalnej komendy włączenia,
// - zdalne audio dostarcza kanał odbiorcy (VoiceDeliveryRouter:
//   słuchawki/V2K, wyciszenie przez odbiorcę blokuje bez
//   cichego fallbacku),
// - SDP i kandydaci ICE mogą zawierać adresy IP: nie trafiają
//   do telemetrii ani statusu.

/**
 * Serwer ICE podany przez użytkownika (STUN/TURN). Rdzeń nie ma
 * żadnego domyślnego serwera: pustą listę w [WebRtcConfig] trzeba
 * świadomie uzupełnić własnym serwerem, inaczej działają tylko
 * kandydaci host (sieć lokalna).
 */
class IceServer(
    urls: List<String>,
    val username: String? = null,
    val credential: String? = null,
) {
    val urls: List<String> = urls.map { it.trim() }.filter { it.isNotEmpty() }

    init {
        if (this.urls.isEmpty()) {
            throw IllegalArgumentException(
                "Serwer ICE bez adresu: podaj stun:/turn: URL własnego serwera.",
            )
        }
        for (url in this.urls) {
            val scheme = url.substringBefore(':', "").lowercase()
            if (scheme !in setOf("stun", "stuns", "turn", "turns")) {
                throw IllegalArgumentException(
                    "Nieprawidłowy adres serwera ICE \"$url\": " +
                        "dozwolone stun:/stuns:/turn:/turns:.",
                )
            }
        }
    }

    /** Czy serwer ma dane logowania TURN (same dane nie wychodzą). */
    val hasCredentials: Boolean
        get() = !username.isNullOrEmpty() || !credential.isNullOrEmpty()

    // Bez username/credential: dane TURN nie trafiają do logów.
    override fun toString(): String =
        "IceServer(urls=$urls, hasCredentials=$hasCredentials)"
}

/**
 * Konfiguracja WebRTC. Domyślnie zero serwerów ICE — żaden obcy
 * STUN/TURN nie jest używany, dopóki użytkownik sam go nie poda.
 */
class WebRtcConfig(
    val iceServers: List<IceServer> = emptyList(),
) {
    val hasIceServers: Boolean
        get() = iceServers.isNotEmpty()

    /** Opis konfiguracji bez danych logowania, np. do statusu. */
    fun statusText(): String =
        if (iceServers.isEmpty()) {
            "brak serwerów ICE (domyślnie żaden obcy STUN/TURN; " +
                "tylko kandydaci host/LAN)"
        } else {
            "serwery ICE użytkownika: " +
                iceServers.joinToString(", ") { it.urls.joinToString(" ") }
        }

    override fun toString(): String = "WebRtcConfig(${statusText()})"
}

/** Rodzaj sygnalizacji WebRTC (offer/answer/ice). */
enum class WebRtcSignalKind(val wireName: String) {
    OFFER("offer"),
    ANSWER("answer"),
    ICE("ice"),
    ;

    companion object {
        fun fromWire(value: String?): WebRtcSignalKind? =
            entries.firstOrNull { it.wireName == value?.trim()?.lowercase() }
    }
}

/**
 * Jedna wiadomość sygnalizacyjna WebRTC. Na drucie (transport
 * kontrolny sesji) to mapa {type: "webrtc", callId, kind,
 * sdp|candidate, sdpMid, sdpMLineIndex}. Kandydat ICE z pustym
 * candidate to znacznik końca kandydatów (end-of-candidates).
 */
data class WebRtcSignal(
    val kind: WebRtcSignalKind,
    val sdp: String? = null,
    val candidate: String? = null,
    val sdpMid: String? = null,
    val sdpMLineIndex: Int? = null,
) {
    fun toMap(callId: String?): Map<String, Any?> = when (kind) {
        WebRtcSignalKind.ICE -> mapOf(
            "type" to "webrtc", "callId" to callId, "kind" to kind.wireName,
            "candidate" to candidate, "sdpMid" to sdpMid,
            "sdpMLineIndex" to sdpMLineIndex,
        )
        else -> mapOf(
            "type" to "webrtc", "callId" to callId, "kind" to kind.wireName,
            "sdp" to sdp,
        )
    }

    companion object {
        /** Sygnał z mapy transportu; null dla nieprawidłowego. */
        fun fromMap(message: Map<String, Any?>): WebRtcSignal? {
            if (message["type"] != "webrtc") return null
            val kind = WebRtcSignalKind.fromWire(message["kind"] as? String)
                ?: return null
            return when (kind) {
                WebRtcSignalKind.ICE -> WebRtcSignal(
                    kind = kind,
                    candidate = message["candidate"] as? String,
                    sdpMid = message["sdpMid"] as? String,
                    sdpMLineIndex = (message["sdpMLineIndex"] as? Number)?.toInt(),
                )
                else -> {
                    val sdp = message["sdp"] as? String
                    if (sdp.isNullOrBlank()) {
                        null
                    } else {
                        WebRtcSignal(kind = kind, sdp = sdp)
                    }
                }
            }
        }
    }
}

/**
 * Backend prawdziwego stosu WebRTC, wstrzykiwany przez aplikację
 * (np. org.webrtc na Androidzie, aiortc odpowiednik w Pythonie).
 * Rdzeń nie zawiera stosu WebRTC i nie udaje, że go ma.
 *
 * Backend woła [onLocalIceCandidate] dla kandydatów lokalnych
 * (trickle ICE) i [onRemoteAudioFrame] dla zdalnych ramek PCM16;
 * [WebRtcTransport] bramkuje jedno i drugie regułami sesji.
 * Wywołania są synchroniczne (zero zależności, bez coroutines);
 * w aplikacji wołać poza wątkiem UI.
 */
interface WebRtcBackend {
    /** Nazwa backendu do statusu, np. "org.webrtc". */
    val name: String

    /** Czy backend da się użyć (jest biblioteka/platforma). */
    val available: Boolean

    /** Jasny powód niedostępności albo null. */
    val unavailableReason: String?

    var onLocalIceCandidate: ((WebRtcSignal) -> Unit)?
    var onRemoteAudioFrame: ((ByteArray) -> Unit)?

    /** Tworzy lokalny offer SDP (po włączeniu i akceptacji). */
    fun createOffer(): String

    /** Tworzy answer SDP po setRemoteDescription(offer). */
    fun createAnswer(): String

    fun setRemoteDescription(kind: WebRtcSignalKind, sdp: String)

    fun addIceCandidate(signal: WebRtcSignal)

    /** Ramka PCM16 do rozmówcy przez połączenie WebRTC. */
    fun sendAudioFrame(pcm: ByteArray)

    /** Zamyka połączenie peer; ma być bezpieczne wielokrotnie. */
    fun close()
}

/** Brak backendu: WebRTC niedostępny, nic nie wychodzi. */
class NoWebRtcBackend : WebRtcBackend {
    override val name: String = "none"
    override val available: Boolean = false
    override val unavailableReason: String =
        "brak backendu WebRTC: prawdziwy stos wymaga zewnętrznej " +
            "biblioteki (np. org.webrtc na Androidzie), rdzeń ma " +
            "tylko interfejs i reguły"
    override var onLocalIceCandidate: ((WebRtcSignal) -> Unit)? = null
    override var onRemoteAudioFrame: ((ByteArray) -> Unit)? = null

    private fun unavailable(): Nothing =
        throw IllegalStateException("WebRTC niedostępny: $unavailableReason")

    override fun createOffer(): String = unavailable()
    override fun createAnswer(): String = unavailable()
    override fun setRemoteDescription(kind: WebRtcSignalKind, sdp: String) =
        unavailable()

    override fun addIceCandidate(signal: WebRtcSignal) = unavailable()
    override fun sendAudioFrame(pcm: ByteArray) = unavailable()
    override fun close() {
        // Nic do zamknięcia.
    }
}

/**
 * Atrapa backendu do testów: zapisuje wywołania, zwraca sztuczne
 * SDP i może zgłosić lokalnych kandydatów ICE po offer/answer.
 * To NIE jest prawdziwe WebRTC i nie łączy się z siecią.
 */
class FakeWebRtcBackend(
    /** Kandydaci zgłaszani przez emitLocalCandidates() (trickle). */
    val localCandidates: List<WebRtcSignal> = emptyList(),
) : WebRtcBackend {
    override val name: String = "fake"
    override val available: Boolean = true
    override val unavailableReason: String? = null
    override var onLocalIceCandidate: ((WebRtcSignal) -> Unit)? = null
    override var onRemoteAudioFrame: ((ByteArray) -> Unit)? = null

    val calls: MutableList<String> = mutableListOf()
    val remoteDescriptions: MutableList<Pair<WebRtcSignalKind, String>> =
        mutableListOf()
    val addedCandidates: MutableList<WebRtcSignal> = mutableListOf()
    val sentAudioFrames: MutableList<ByteArray> = mutableListOf()
    var closeCount: Int = 0
        private set

    override fun createOffer(): String {
        calls.add("createOffer")
        return "v=0 fake-offer"
    }

    override fun createAnswer(): String {
        calls.add("createAnswer")
        return "v=0 fake-answer"
    }

    override fun setRemoteDescription(kind: WebRtcSignalKind, sdp: String) {
        calls.add("setRemoteDescription:${kind.wireName}")
        remoteDescriptions.add(kind to sdp)
    }

    override fun addIceCandidate(signal: WebRtcSignal) {
        calls.add("addIceCandidate")
        addedCandidates.add(signal)
    }

    override fun sendAudioFrame(pcm: ByteArray) {
        calls.add("sendAudioFrame")
        sentAudioFrames.add(pcm.copyOf())
    }

    override fun close() {
        calls.add("close")
        closeCount += 1
    }

    /** Symuluje zdalną ramkę audio z połączenia (testy). */
    fun emitRemoteAudioFrame(pcm: ByteArray) {
        onRemoteAudioFrame?.invoke(pcm)
    }

    /** Zgłasza lokalnych kandydatów ICE (trickle, testy). */
    fun emitLocalCandidates() {
        for (candidate in localCandidates) {
            onLocalIceCandidate?.invoke(candidate)
        }
    }
}

/**
 * Transport WebRTC jednej sesji 1:1 ze znajomym: bramki reguł
 * wokół wstrzykniętego backendu. Sygnalizacja idzie istniejącym
 * transportem kontrolnym sesji ([signaling]), zdalne audio
 * kanałem odbiorcy ([deliveryRouter]).
 *
 * @param book książka adresowa lokalnego właściciela
 * @param peerId id/adres/numer znajomego (requireFriend)
 * @param backend wstrzyknięty stos WebRTC; domyślnie brak
 * @param config serwery ICE tylko od użytkownika (domyślnie brak)
 * @param consent bramka zgody nadawcy lokalnego właściciela
 * @param callAccepted czy połączenie jest zaakceptowane
 *   (Session.audioAllowed); bez tego sygnalizacja jest blokowana
 * @param callIdProvider bieżące callId sesji do map sygnalizacji
 */
class WebRtcTransport(
    val book: AddressBook,
    peerId: String,
    val backend: WebRtcBackend = NoWebRtcBackend(),
    val config: WebRtcConfig = WebRtcConfig(),
    val consent: SenderConsent = SenderConsent(),
    val deliveryRouter: VoiceDeliveryRouter = VoiceDeliveryRouter(),
    private val signaling: (Map<String, Any?>) -> Unit = {},
    private val callAccepted: () -> Boolean = { false },
    private val callIdProvider: () -> String? = { null },
) {
    /** Id znajomego po rozpoznaniu selektora w książce. */
    val peerId: String = book.requireFriend(peerId).id

    /** Czy właściciel jawnie włączył WebRTC w tym połączeniu. */
    var enabled: Boolean = false
        private set

    /** Wynik dostarczenia ostatniej zdalnej ramki audio. */
    var lastRemoteDelivery: DeliveryResult? = null
        private set

    /** Kandydaci ICE odrzuceni bramką (przed włączeniem/akceptacją). */
    var droppedLocalCandidates: Int = 0
        private set

    init {
        backend.onLocalIceCandidate = { signal -> forwardLocalCandidate(signal) }
        backend.onRemoteAudioFrame = { pcm -> deliverRemoteAudio(pcm) }
    }

    val available: Boolean
        get() = backend.available

    /**
     * Jawne włączenie WebRTC przez lokalnego właściciela: zgoda
     * nadawcy na ten strumień w zaakceptowanym połączeniu ze
     * znajomym. Przed akceptacją, dla nie-znajomego albo bez
     * backendu wyjątek i nic nie wychodzi.
     */
    fun enable() {
        if (enabled) return
        requireGate("włączenie WebRTC")
        // Jedna jawna komenda = jedna zgoda na ten strumień;
        // ponowne włączenie po zamknięciu wymaga nowej komendy.
        consent.requirePermit(consent.issueExplicitPermit("webrtc"))
        enabled = true
    }

    /** Wyłączenie/zamknięcie w każdej chwili; backend zamykany. */
    fun close() {
        if (!enabled) return
        enabled = false
        backend.close()
    }

    /** Alias wyłączenia przez właściciela (jak rtt wylacz). */
    fun disable() = close()

    /**
     * Offer do znajomego: backend tworzy SDP, sygnalizacja
     * wychodzi transportem sesji. Bez włączenia/akceptacji/
     * znajomego wyjątek i nic nie wychodzi.
     */
    fun createOfferAndSend(): WebRtcSignal {
        requireEnabledGate("offer WebRTC")
        val signal = WebRtcSignal(
            kind = WebRtcSignalKind.OFFER, sdp = backend.createOffer(),
        )
        signaling(signal.toMap(callIdProvider()))
        return signal
    }

    /**
     * Sygnalizacja od rozmówcy (offer/answer/ice). Zwraca answer
     * do wysłania przy offerze (już wysłany transportem sesji),
     * null dla answer/ice oraz dla odrzuconych: obcy, nie-peer,
     * przed akceptacją, WebRTC wyłączony, zły callId/format.
     * Odpowiedź answer wychodzi tylko w ramach jawnego włączenia
     * właściciela — zdalna strona nie włącza WebRTC za niego.
     */
    fun receiveSignal(
        senderSelector: String,
        message: Map<String, Any?>,
    ): WebRtcSignal? {
        if (!enabled || !callAccepted() || !book.canConnect(peerId)) return null
        val sender: User? = try {
            book.resolveUser(senderSelector)
        } catch (error: Exception) {
            null // nieprawidłowy adres/numer = obcy
        }
        if (sender == null || sender.id != peerId || !sender.canConnect) {
            return null
        }
        val callId = callIdProvider()
        if (callId != null && message["callId"] != callId) return null
        val signal = WebRtcSignal.fromMap(message) ?: return null
        return when (signal.kind) {
            WebRtcSignalKind.OFFER -> {
                backend.setRemoteDescription(signal.kind, signal.sdp!!)
                val answer = WebRtcSignal(
                    kind = WebRtcSignalKind.ANSWER,
                    sdp = backend.createAnswer(),
                )
                signaling(answer.toMap(callId))
                answer
            }
            WebRtcSignalKind.ANSWER -> {
                backend.setRemoteDescription(signal.kind, signal.sdp!!)
                null
            }
            WebRtcSignalKind.ICE -> {
                backend.addIceCandidate(signal)
                null
            }
        }
    }

    /**
     * Ramka audio do rozmówcy przez WebRTC: tylko po jawnym
     * włączeniu, akceptacji i do znajomego; inaczej wyjątek
     * i nic nie wychodzi.
     */
    fun sendAudioFrame(pcm: ByteArray): Boolean {
        requireEnabledGate("ramka audio WebRTC")
        backend.sendAudioFrame(pcm.copyOf())
        return true
    }

    /** Stan WebRTC po polsku; bez SDP, kandydatów i danych TURN. */
    fun statusText(): String {
        val state = when {
            !backend.available ->
                "niedostępny (${backend.unavailableReason})"
            enabled -> "włączony przez właściciela"
            else -> "wyłączony (domyślnie)"
        }
        return "WebRTC: $state; backend: ${backend.name}; " +
            "${config.statusText()}."
    }

    // Kandydaty trickle ICE backendu to transmisje wychodzące:
    // wychodzą tylko w ramach jawnego włączenia właściciela,
    // po akceptacji i do znajomego; reszta jest odrzucana.
    private fun forwardLocalCandidate(signal: WebRtcSignal) {
        if (!enabled || !callAccepted() || !book.canConnect(peerId)) {
            droppedLocalCandidates += 1
            return
        }
        signaling(signal.toMap(callIdProvider()))
    }

    // Zdalne audio kanałem odbiorcy: znajomy + akceptacja +
    // przełącznik/wyciszenie odbiorcy (VoiceDeliveryRouter).
    private fun deliverRemoteAudio(pcm: ByteArray) {
        lastRemoteDelivery = deliveryRouter.deliverPcm(
            pcm,
            senderId = peerId,
            canConnect = enabled && book.canConnect(peerId),
            audioAllowed = callAccepted(),
        )
    }

    private fun requireGate(what: String) {
        if (!backend.available) {
            throw IllegalStateException(
                "WebRTC niedostępny: ${backend.unavailableReason}. " +
                    "Nic nie wysłano.",
            )
        }
        if (!book.canConnect(peerId)) {
            throw IllegalArgumentException(
                "Brak połączenia z $peerId: $what tylko do aktywnego " +
                    "znajomego (friend+enabled) z książki. Nic nie wysłano.",
            )
        }
        if (!callAccepted()) {
            throw IllegalArgumentException(
                "Brak akceptacji połączenia przez odbiorcę: $what " +
                    "dopiero po akceptacji. Nic nie wysłano.",
            )
        }
    }

    private fun requireEnabledGate(what: String) {
        if (!enabled) {
            throw SenderConsentDenied(
                "Brak zgody nadawcy: WebRTC jest wyłączony " +
                    "(domyślnie); jawne włączenie przez właściciela " +
                    "jest zgodą na ten strumień. Nic nie wysłano ($what).",
            )
        }
        requireGate(what)
    }
}
