package pl.armani.komunikator.core

// Maszyna stanów połączenia 1:1. Domyślnie disabled (idle), audio
// dopiero po akceptacji odbiorcy, rozłączenie w każdej chwili.
// Odpowiednik CallManager z communicator.py i node/src/call.js.
//
// Czas (now) to sekundy monotoniczne podawane przez wywołującego —
// testy ustawiają go ręcznie, bez zegara ściennego.

enum class CallState(val wireName: String) {
    IDLE("idle"), // disabled: brak połączenia
    RINGING("ringing"), // dzwonię, czekam na decyzję odbiorcy
    INCOMING("incoming"), // połączenie przychodzące, dzwoneczek
    ACTIVE("active"), // zaakceptowane, audio dozwolone
    ENDED("ended"), // zakończone/odrzucone/wygasłe; można dzwonić od nowa
}

class CallManager(
    peerId: String,
    val ringTimeoutSeconds: Double = 30.0,
) {
    val peerId: String = peerId.lowercase()

    var state: CallState = CallState.IDLE
        private set

    var callId: String? = null
        private set

    /** Nie przeszkadzać: dzwoneczek cichy, połączenie nadal przychodzi. */
    var doNotDisturb: Boolean = false

    private var deadline: Double? = null
    private var counter: Int = 0

    /** Audio płynie wyłącznie po akceptacji połączenia. */
    val audioAllowed: Boolean
        get() = state == CallState.ACTIVE

    val shouldRing: Boolean
        get() = state == CallState.INCOMING && !doNotDisturb

    fun toggleDnd(): Boolean {
        doNotDisturb = !doNotDisturb
        return doNotDisturb
    }

    /** Inicjuje połączenie wychodzące; zwraca callId. */
    fun initiate(now: Double = 0.0): String {
        if (state != CallState.IDLE && state != CallState.ENDED) {
            throw IllegalArgumentException(
                "Nie można inicjować połączenia w stanie ${state.wireName}. " +
                    "Najpierw zakończ bieżące (rozlacz).",
            )
        }
        counter += 1
        val newCallId = "call-$peerId-$counter"
        callId = newCallId
        state = CallState.RINGING
        deadline = now + ringTimeoutSeconds
        return newCallId
    }

    /**
     * Przychodzące zaproszenie. Zwraca "ring" | "duplicate" |
     * "accept-again" | "busy".
     */
    fun onInvite(callId: String, now: Double = 0.0): String {
        if (state == CallState.IDLE || state == CallState.ENDED) {
            this.callId = callId
            state = CallState.INCOMING
            deadline = now + ringTimeoutSeconds
            return "ring"
        }
        if (this.callId == callId) {
            return if (state == CallState.INCOMING) "duplicate" else "accept-again"
        }
        return "busy"
    }

    /** Odbiorca akceptuje połączenie przychodzące; zwraca callId. */
    fun accept(): String {
        if (state != CallState.INCOMING) {
            throw IllegalArgumentException(
                "Brak połączenia przychodzącego do zaakceptowania.",
            )
        }
        state = CallState.ACTIVE
        deadline = null
        return callId!!
    }

    /** Odbiorca odrzuca połączenie przychodzące; zwraca callId. */
    fun reject(): String {
        if (state != CallState.INCOMING) {
            throw IllegalArgumentException(
                "Brak połączenia przychodzącego do odrzucenia.",
            )
        }
        val rejectedCallId = callId!!
        endInternal()
        return rejectedCallId
    }

    /** Druga strona zaakceptowała nasze dzwonienie. */
    fun onAccept(callId: String): Boolean {
        if (state == CallState.RINGING && this.callId == callId) {
            state = CallState.ACTIVE
            deadline = null
            return true
        }
        return false
    }

    /** Druga strona odrzuciła nasze dzwonienie. */
    fun onReject(callId: String): Boolean {
        if (state == CallState.RINGING && this.callId == callId) {
            endInternal()
            return true
        }
        return false
    }

    /**
     * Rozłączenie w każdej chwili (także przed akceptacją).
     * Zwraca callId zakończonego połączenia albo null, gdy nie było
     * żadnego (idle/ended) — wielokrotne rozłączenie jest bezpieczne.
     */
    fun end(): String? {
        if (state == CallState.IDLE || state == CallState.ENDED) {
            return null
        }
        val endedCallId = callId
        endInternal()
        return endedCallId
    }

    fun onRemoteEnd(callId: String): Boolean {
        if (state != CallState.IDLE && state != CallState.ENDED &&
            this.callId == callId
        ) {
            endInternal()
            return true
        }
        return false
    }

    /** Timeout dzwonienia; zwraca true, gdy połączenie wygasło. */
    fun tick(now: Double = 0.0): Boolean {
        val currentDeadline = deadline
        if ((state == CallState.RINGING || state == CallState.INCOMING) &&
            currentDeadline != null && now >= currentDeadline
        ) {
            endInternal()
            return true
        }
        return false
    }

    private fun endInternal() {
        state = CallState.ENDED
        callId = null
        deadline = null
    }
}
