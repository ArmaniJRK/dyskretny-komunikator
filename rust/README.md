# Dyskretny komunikator — port Rust

[English version](README.en.md)

Port rdzenia komunikatora z Pythona na Rust, w osobnym katalogu
`rust/` repozytorium. Tylko biblioteka standardowa, zero
zależności z crates.io — projekt kompiluje się i testuje offline:

```bash
cd rust
cargo test --offline
cargo run --offline
```

CLI demo ma przykładową książkę (Armani/Bakita) i komendy
z stdin: `ksiazka`, `zadzwon do bakita`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc <tekst>`, `kanal sluchawki|v2k`, `kanal wycisz|wlacz`,
`koniec`.

## Przeportowane

- Książka adresowa (`src/address_book.rs`): friend/enabled,
  domyślnie wyłączony, obcy nie może się połączyć, flagi psów
  Przypała.
- Maszyna stanów sesji (`src/call.rs`): dzwonienie, akceptacja,
  odrzucenie, timeout, audio dopiero po akceptacji.
- Wiadomości tekstowe tylko do znajomych (`src/session.rs`),
  limit 1000 znaków, bez otwierania audio.
- Przepływ myśli (`src/thought.rs`): tekst myśli ze źródła
  (wpisywane, plik, miejsce na zewnętrzne np. BCI) → kolejka
  z limitem 20 i timeoutem 120 s przed akceptacją → po akceptacji
  synteza głosem nadawcy przez interfejs syntezatora
  (`src/voice.rs`, profil sklonowanego głosu nadawcy) →
  dostarczenie kanałem odbiorcy.
- Kanał głosu odbiorcy (`src/voice_delivery.rs`): V2K albo
  słuchawki/głośnik, wybór kanału, wyłączanie/wyciszanie przez
  odbiorcę w każdej chwili, fallback na słuchawki bez backendu
  V2K, bramka znajomy + akceptacja + przełącznik.
- Komendy CLI (`src/commands.rs`, `src/main.rs`): odpowiedniki
  `zadzwon`, `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`, `kanal`.
- Testy (`tests/core.rs`): obcy odrzucony, brak audio przed
  akceptacją, myśl po akceptacji dostarczana, kanał V2K wyłączony
  przez odbiorcę blokuje, pusty tekst myśli odrzucony.

Uczciwie: prototyp nie czyta myśli i nie zawiera prawdziwego
nadajnika V2K — źródła myśli i kanał V2K to interfejsy pod
przyszłe backendy, dziś działa tekst i odtwarzanie audio.

## Nieprzeportowane (jeszcze)

- Kryptografia sieciowa i transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer.
  Zostawiony jest interfejs transportu (`src/transport.rs`)
  z implementacją w pamięci do testów; bez zależności
  z crates.io nie da się tu zweryfikować kryptografii testami.
- Audio sprzętowe (mikrofon/głośnik, Opus, VAD), ASR (Vosk/Moses),
  HarmoChrono, GUI, Android, parowanie QR.
- Prawdziwa integracja Fish Audio (syntezator jest interfejsem),
  profile głosu i nagrywanie próbki, antyspam, stealth,
  identyfikatory sieciowe (MAC/IP/IMSI/...), telefonia
  satelitarna, Mindshare dispatch, katalog i obrona IoT,
  Offline Protocol, Przypał (osobny katalog `przypal/` w Pythonie).
- Wczytywanie książki adresowej z JSON i CLI z flagami jak
  w Pythonie; demo CLI używa przykładowej książki w kodzie.

To nie jest kompletny port 1:1 całego Pythona — to rdzeń
z tymi samymi regułami bezpieczeństwa, gotowy do rozbudowy.
