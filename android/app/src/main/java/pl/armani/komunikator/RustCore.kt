package pl.armani.komunikator

import pl.armani.komunikator.core.Relation

/**
 * Rust core bridge. Android attempts native execution first; the existing
 * Kotlin policy remains the fail-safe fallback when ABI/library is missing.
 */
internal object RustCore {
    @Volatile private var loaded = false
    init {
        loaded = try {
            System.loadLibrary("dyskretny_komunikator")
            true
        } catch (_: UnsatisfiedLinkError) {
            false
        } catch (_: SecurityException) {
            false
        }
    }

    private external fun nativeProtocolVersion(): Int
    private external fun nativeCanConnect(isFriend: Boolean, enabled: Boolean): Boolean
    private external fun nativeCanTransmitAudio(callAccepted: Boolean, senderConsent: Boolean): Boolean

    val isLoaded: Boolean get() = loaded
    val protocolVersion: Int get() = if (loaded) runCatching { nativeProtocolVersion() }.getOrDefault(0) else 0

    fun canConnect(relation: Relation, enabled: Boolean): Boolean =
        if (loaded) runCatching { nativeCanConnect(relation == Relation.FRIEND, enabled) }
            .getOrElse { relation == Relation.FRIEND && enabled }
        else relation == Relation.FRIEND && enabled

    fun canTransmitAudio(callAccepted: Boolean, senderConsent: Boolean): Boolean =
        if (loaded) runCatching { nativeCanTransmitAudio(callAccepted, senderConsent) }
            .getOrElse { callAccepted && senderConsent }
        else callAccepted && senderConsent
}
