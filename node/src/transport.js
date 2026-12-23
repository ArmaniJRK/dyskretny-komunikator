// Interfejs transportu sieciowego.
//
// Kryptografia sieciowa z Pythona (AES-256-GCM, X25519, UDP, Tor,
// Redis) NIE jest przeportowana do Node: rdzeń zostawia interfejs
// transportu i implementację w pamięci do testów i demo CLI.
// Nie udajemy kompletnego portu 1:1 — lista braków jest w README.md.
//
// Komunikaty kontrolne (obiekty z polem type):
//   invite / ringing / accept / reject / busy / end  { callId }
//   message { callId, text, voice }  tekst mówiony po akceptacji
//   text    { text }                wiadomość tekstowa bez połączenia
// Żadnych zdalnych komend ustawień: obcy nie ingeruje w cudzą książkę
// i nie ma ROOT_PERMISSION w cudzym systemie (owner/root tylko lokalnie).

/** Transport w pamięci: zapisuje wysłane pakiety (testy, demo CLI). */
export class InMemoryTransport {
  constructor() {
    this.control = [];
    this.audioFrames = [];
  }

  sendControl(message) {
    this.control.push(message);
  }

  sendAudioFrame(pcm) {
    this.audioFrames.push(Buffer.from(pcm));
  }
}
