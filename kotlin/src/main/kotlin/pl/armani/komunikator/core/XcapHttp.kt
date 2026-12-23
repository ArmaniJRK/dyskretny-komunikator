package pl.armani.komunikator.core

// Transport HTTP klienta XCAP tylko dla JVM (desktop/testy).
// Osobny plik, bo java.net.http NIE istnieje na Androidzie:
// aplikacja android/ wyłącza ten plik ze źródeł i wstrzykuje
// własny XcapTransport (np. HttpURLConnection/OkHttp).

import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.nio.charset.StandardCharsets
import java.time.Duration

/**
 * Transport HTTP przez java.net.http.HttpClient (JDK 11+, zero
 * zależności). UWAGA: java.net.http NIE jest dostępny na Androidzie —
 * aplikacja Android musi wstrzyknąć własny XcapTransport (np. oparty
 * o HttpURLConnection albo OkHttp); ten transport jest tylko dla JVM
 * (desktop/testy). Wywoływany wyłącznie z jawnych operacji klienta.
 */
class HttpXcapTransport : XcapTransport {

    private val client: HttpClient = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(10))
        .build()

    override fun request(
        method: String,
        url: String,
        headers: Map<String, String>,
        body: String?,
    ): XcapResponse {
        val builder = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .timeout(Duration.ofSeconds(30))
        for ((name, value) in headers) builder.header(name, value)
        val publisher = if (body != null) {
            HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8)
        } else {
            HttpRequest.BodyPublishers.noBody()
        }
        builder.method(method, publisher)
        val response = client.send(
            builder.build(),
            HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8),
        )
        return XcapResponse(
            status = response.statusCode(),
            body = response.body() ?: "",
            etag = response.headers().firstValue("etag").orElse(null),
        )
    }
}

