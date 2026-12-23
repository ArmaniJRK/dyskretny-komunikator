package pl.armani.komunikator.core

// Interfejs transportu sieciowego.
//
// Kryptografia sieciowa z Pythona (AES-256-GCM, X25519, UDP, Tor,
// Redis) NIE jest przeportowana do Kotlina: rdzeń zostawia interfejs
// transportu i implementację w pamięci do testów i demo CLI.
// Nie udajemy kompletnego portu 1:1 — lista braków jest w README.md.
//
// Komunikaty kontrolne (mapy z polem type):
//   invite / ringing / accept / reject / busy / end  { callId }
//   message { callId, text, voice }  tekst mówiony po akceptacji
//   text    { text }                wiadomość tekstowa bez połączenia
// Żadnych zdalnych komend ustawień: obcy nie ingeruje w cudzą książkę.

/** Transport: komunikaty kontrolne i ramki audio PCM16. */
interface Transport {
    fun sendControl(message: Map<String, Any?>)
    fun sendAudioFrame(pcm: ByteArray)
}

/** Transport w pamięci: zapisuje wysłane pakiety (testy, demo CLI). */
class InMemoryTransport : Transport {
    val control: MutableList<Map<String, Any?>> = mutableListOf()
    val audioFrames: MutableList<ByteArray> = mutableListOf()

    override fun sendControl(message: Map<String, Any?>) {
        control.add(message)
    }

    override fun sendAudioFrame(pcm: ByteArray) {
        // Kopia ramki, jak Buffer.from(pcm) w Node: późniejsza mutacja
        // tablicy nadawcy nie zmienia zapisanej ramki.
        audioFrames.add(pcm.copyOf())
    }
}
