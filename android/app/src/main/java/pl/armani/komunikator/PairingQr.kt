package pl.armani.komunikator

import android.graphics.Bitmap
import android.graphics.Color
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import java.security.SecureRandom

// Automatyczne generowanie sekretu dla obu użytkowników
fun generatePairSecret(length: Int = 32): String {
    val chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    val rnd = SecureRandom()
    return (1..length).map { chars[rnd.nextInt(chars.length)] }.joinToString("")
}

// Payload QR: komunikator://pair?id=...&name=...&ip=...&port=...&secret=...&type=...
fun buildPairQrPayload(id: String, name: String, ip: String, port: String, secret: String, type: String): String {
    return "komunikator://pair?id=$id&name=$name&ip=$ip&port=$port&secret=$secret&type=$type"
}

fun parsePairQrPayload(text: String): Map<String, String>? {
    if (!text.startsWith("komunikator://pair?")) return null
    return try {
        text.substringAfter("?").split("&").associate {
            val parts = it.split("=", limit = 2)
            parts[0] to if (parts.size > 1) java.net.URLDecoder.decode(parts[1], "UTF-8") else ""
        }
    } catch (e: Exception) { null }
}

fun qrBitmap(text: String, size: Int = 512): Bitmap {
    val matrix = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, size, size)
    val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.RGB_565)
    for (x in 0 until size) for (y in 0 until size) {
        bmp.setPixel(x, y, if (matrix[x, y]) Color.BLACK else Color.WHITE)
    }
    return bmp
}
