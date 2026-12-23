package pl.armani.komunikator.core

// Transport HTTP klienta XCAP tylko dla JVM (desktop/testy).
// Osobny plik, bo java.net.http NIE istnieje na Androidzie:
// aplikacja android/ wyłącza ten plik ze źródeł i wstrzykuje
// własny XcapTransport (np. HttpURLConnection/OkHttp).

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.nio.charset.StandardCharsets

/**
 * Transport HTTP przez java.net.http.HttpClient (JDK 11+, zero
 * zależności). UWAGA: java.net.http NIE jest dostępny na Androidzie —
 * aplikacja Android musi wstrzyknąć własny XcapTransport (np. oparty
 * o HttpURLConnection albo OkHttp); ten transport jest tylko dla JVM
 * (desktop/testy). Wywoływany wyłącznie z jawnych operacji klienta.
 */
class HttpXcapTransport : XcapTransport {
    override fun request(method: String, url: String, headers: Map<String, String>, body: String?): XcapResponse {
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 10_000
            readTimeout = 30_000
            for ((n, v) in headers) setRequestProperty(n, v)
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/xml; charset=utf-8")
                OutputStreamWriter(outputStream, StandardCharsets.UTF_8).use { it.write(body) }
            }
        }
        val status = conn.responseCode
        val stream = if (status in 200..299) conn.inputStream else conn.errorStream
        val text = if (stream != null) BufferedReader(InputStreamReader(stream, StandardCharsets.UTF_8)).use { it.readText() } else ""
        val etag = conn.getHeaderField("etag")
        conn.disconnect()
        return XcapResponse(status = status, body = text, etag = etag)
    }
}

