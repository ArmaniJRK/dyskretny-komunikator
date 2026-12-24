package pl.armani.komunikator

import java.security.SecureRandom

/**
 * Generates a locally administered unicast MAC candidate.
 *
 * Android apps cannot set the Wi-Fi interface MAC on ordinary devices.
 * Android 10+ owns per-network Wi-Fi MAC randomization; changing the
 * candidate here never changes the hardware/interface address.
 */
internal object MacChanger {
    private val random = SecureRandom()

    @Synchronized
    fun generateCandidate(): String {
        val bytes = ByteArray(6)
        random.nextBytes(bytes)
        // Locally administered (bit 1 = 1), unicast (bit 0 = 0).
        bytes[0] = ((bytes[0].toInt() and 0xFC) or 0x02).toByte()
        return bytes.joinToString(":") { "%02X".format(it.toInt() and 0xFF) }
    }

    fun isValidLocalUnicast(value: String): Boolean {
        val parts = value.split(":")
        if (parts.size != 6 || parts.any { it.length != 2 || it.toIntOrNull(16) == null }) return false
        val first = parts.first().toInt(16)
        return (first and 0x02) != 0 && (first and 0x01) == 0
    }
}
