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
`dodaj adres <id> <ID>`, `dodaj telefon <id> <numer>`,
`id telefon <numer>`, `koniec`.

## Reguła ID użytkownika

Podstawowe ID użytkownika to adres sieciowy (MAC/IP/
pager-capcode itd.), jak pager bez numeru telefonu — wpis
działa bez telefonu. Numer telefonu to opcjonalne
alternatywne ID: własny numer użytkownika i numer wpisany przy
kontakcie w książce innego użytkownika; rozpoznawanie/łączenie
po numerze działa tak samo jak po adresie sieciowym
(`zadzwon do +48...`, `find_by_phone`, `resolve_selection`).
Numer jest normalizowany do E.164 (polski 9-cyfrowy dostaje
+48) i walidowany, nigdy nie jest wymagany, nie zastępuje
adresu sieciowego (`set_network_id` odrzuca `phone:`/`msisdn:`),
a sam numer nie daje połączenia obcemu — nadal obowiązuje
friend+enabled i akceptacja odbiorcy. Stare `phone:`/`msisdn:`
wpisane jako `network_id` migruje do pola `phone`. Adres
sieciowy i numer telefonu muszą być unikalne w książce.

### Katalog typów ID

Każdy typ z katalogu (`ID_TYPE_CATALOG`,
`list_network_id_types()` w `src/network_id.rs`) jest
podstawowym adresem sieciowym na równi z MAC, z walidacją
formatu i jedną postacią kanoniczną (tą samą w Pythonie, Node
i Rust); telefon (`phone`/`msisdn`) jest tylko opcjonalnym ID
alternatywnym. Sam ID obcego nie łączy — nadal obowiązuje
friend+enabled i akceptacja odbiorcy.

| Typ | Opis | Przykład kanoniczny |
|---|---|---|
| `mac` | Adres MAC karty sieciowej | `AA:BB:CC:DD:EE:FF` |
| `ip` | Stały adres IP (v4/v6) | `192.168.1.50` |
| `pager` | Pager: capcode/RIC 1-7 cyfr (alias `capcode:`) | `pager:0001234` |
| `flex` | Pager FLEX: adres 7-10 cyfr | `flex:1234567` |
| `twotone` | Two-tone: dwie częstotliwości 250-3500 Hz | `twotone:871.5-1153.5` |
| `aprs` | APRS: znak + opcjonalne SSID 0-15 | `aprs:SP3ABC-9` |
| `meshtastic` | Meshtastic: ID węzła, 8 hex z `!` | `meshtastic:!a1b2c3d4` |
| `lora` | LoRaWAN DevEUI: 16 hex (alias `deveui:`) | `lora:0011223344556677` |
| `bluetooth` | Bluetooth/BLE: adres MAC (alias `ble:`) | `bluetooth:AA:BB:CC:DD:EE:FF` |
| `zigbee` | Zigbee: EUI-64, 16 hex | `zigbee:00124B0001ABCDEF` |
| `thread` | Thread: EUI-64, 16 hex | `thread:00124B0001ABCDEF` |
| `nfc` | NFC: UID 8/14/20 hex | `nfc:04A1B2C3D4E5F6` |
| `rfid` | RFID: EPC 24 hex (też 16 i 32) | `rfid:E28011606000020123456789` |
| `imsi` | IMSI karty SIM: 14-15 cyfr | `imsi:260010123456789` |
| `iccid` | ICCID karty SIM: 19-20 cyfr + Luhn | `iccid:8948001234567890120` |
| `imei` | IMEI urządzenia: 15 cyfr + Luhn | `imei:356938035643809` |
| `sip` | SIP: `uzytkownik@domena[:port]`, maks. 45 znaków | `sip:jan@example.com` |
| `xcap` | XCAP (RFC 4825): `uzytkownik@domena`, maks. 45 znaków | `xcap:jan@example.com` |
| `p25` | P25 Unit ID: 1..16777215 | `p25:12345` |
| `mdc1200` | MDC1200 ANI: 4 hex | `mdc1200:1A2B` |
| `fleetsync` | Fleetsync: flota-jednostka | `fleetsync:100-1234` |
| `nxdn` | NXDN Unit ID: liczba >0, maks. 8 cyfr | `nxdn:12345` |
| `dmr` | DMR Radio ID: liczba >0, maks. 8 cyfr | `dmr:1234567` |
| `satphone` | Numer satelitarny dowolnej sieci | `satphone:+881612345678` |
| `iridium`/`globalstar`/`inmarsat`/`thuraya` | Numer konkretnej sieci satelitarnej | `iridium:+881612345678` |
| `isn`/`esn`/`meid` | ISN 9-15 cyfr, ESN 8 hex, MEID 14 hex | `isn:123456789` |
| `mqtt`/`coap`/`onvif`/`upnp`/`telnet` | Urządzenie IoT właściciela host[:port] | `mqtt:broker.local` |
| `rtsp` | Kamera RTSP właściciela | `rtsp:kamera.local/stream1` |
| `modbus`/`bacnet` | Modbus 0-247, BACnet 0-4194303 | `modbus:plc.local/1` |
| `phone` | Telefon E.164 — tylko ID alternatywne | `phone:+48600100200` |
| `msisdn` | MSISDN E.164 — tylko ID alternatywne | `msisdn:+48600100200` |

## Przeportowane

- Książka adresowa (`src/address_book.rs`): friend/enabled,
  domyślnie wyłączony, obcy nie może się połączyć, flagi psów
  Przypała, podstawowy adres sieciowy + opcjonalny telefon
  jako ID alternatywne (patrz „Reguła ID użytkownika" wyżej).
- Identyfikatory sieciowe (`src/network_id.rs`): katalog
  typów ID (`ID_TYPE_CATALOG`, `list_network_id_types()`)
  z normalizacją i walidacją formatu każdego typu — MAC, IP
  (v4/v6), pager/capcode, FLEX, two-tone, APRS, Meshtastic,
  LoRa/DevEUI, Bluetooth, Zigbee/Thread EUI-64, NFC, RFID,
  IMSI/ICCID/IMEI, radiowe/dispatch SIP/XCAP/P25/MDC1200/
  Fleetsync/NXDN/DMR (patrz tabela „Katalog typów ID" wyżej)
  oraz telefonu/MSISDN w E.164 jako opcjonalnego ID
  alternatywnego. Książka przyjmuje każdy typ katalogu jako
  `network_id` bez zmian reguł.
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
  `zadzwon` (cel: id, adres sieciowy albo numer telefonu),
  `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`, `kanal`,
  `dodaj adres`, `dodaj telefon`, `id telefon`.
- Klient XCAP (`src/xcap.rs`): resource-lists i pres-rules
  mapowane na friend+enabled, transport pamięciowy, ETag/
  If-Match, domyślnie wyłączony bez konfiguracji. Telemetria
  (`src/telemetry.rs`): biała lista atrybutów jak w Pythonie,
  domyślnie wyłączona, bez sieci.
- Testy (`tests/core.rs` 29 sztuk + `tests/parity.rs` 23 sztuki,
  razem 52, `cargo test --offline`): obcy odrzucony, brak audio
  przed akceptacją, myśl po akceptacji dostarczana, kanał V2K
  wyłączony przez odbiorcę blokuje, pusty tekst myśli
  odrzucony, wpis na samym MAC bez telefonu, kontakt po
  numerze, zły numer i duplikat telefonu odrzucone, numer
  obcego nie łączy, pager/capcode, `set_network_id` odrzuca
  `phone:`, poprawne i błędne formaty wszystkich typów
  z katalogu ID (w tym XCAP), przykłady katalogu kanoniczne,
  kontakt po capcode jak po MAC, wyszukiwanie po
  APRS/Meshtastic/Bluetooth, obcy z samym capcode nie łączy
  się.

Uczciwie: prototyp nie czyta myśli i nie zawiera prawdziwego
nadajnika V2K — źródła myśli i kanał V2K to interfejsy pod
przyszłe backendy, dziś działa tekst i odtwarzanie audio.


## Tabela Py2rust

| Python | Rust (`rust/src/`) |
|---|---|
| `communicator.py: AddressBook/UserProfile/Relation` | `address_book.rs` |
| `communicator.py: normalize_network_id`, katalog 41 typów | `network_id.rs: normalize_network_id`, `ID_TYPE_CATALOG` |
| `sat_telephony.py: normalize_satellite_id` | `network_id.rs` (typy satelitarne) |
| `iot_catalog.py: normalize_iot_id` | `network_id.rs` (typy IoT właściciela) |
| `communicator.py: CallManager` | `call.rs` |
| `communicator.py: Communicator` (rdzeń sesji) | `session.rs` |
| `thought_voice.py` (źródła, kolejka myśli) | `thought.rs` |
| `voice_clone.py` (interfejs syntezy) | `voice.rs` |
| `voice_delivery.py` | `voice_delivery.rs` |
| `xcap.py: XcapClient` | `xcap.rs: XcapClient` (transport pamięciowy; HTTP bez crates nieprzeportowany) |
| `telemetry.py: Telemetry`, biała lista | `telemetry.rs: Telemetry`, biała lista |
| `communicator.py: parse_thought_command` | `commands.rs` |
| transport w pamięci do testów | `transport.rs` |
| `tests/test_*.py` | `tests/core.rs`, `tests/parity.rs` |

## Tabela Rust2py (odwrotność Py2rust)

| Rust (`rust/src/`) | Python |
|---|---|
| `address_book.rs` | `communicator.py: AddressBook/UserProfile/Relation` |
| `network_id.rs` (katalog 41 typów) | `communicator.py: normalize_network_id`, `ID_TYPE_CATALOG` |
| `call.rs` | `communicator.py: CallManager` |
| `session.rs` | `communicator.py: Communicator` (rdzeń sesji) |
| `thought.rs` | `thought_voice.py` |
| `voice.rs` | `voice_clone.py` (interfejs syntezy) |
| `voice_delivery.rs` | `voice_delivery.py` |
| `xcap.rs: XcapClient` | `xcap.py: XcapClient` |
| `telemetry.rs: Telemetry` | `telemetry.py: Telemetry` |
| `commands.rs` | `communicator.py: parse_thought_command` |
| `transport.rs` | transport w pamięci do testów |
| `main.rs` / `lib.rs` | CLI / moduły Pythona w roocie repo |
| `tests/core.rs`, `tests/parity.rs` | `tests/test_*.py` |

Python jest implementacją odniesienia i ma więcej niż rdzeń
Rust: kryptografię sieciową, transport UDP/Tor/Redis, GUI, ASR,
prawdziwe Fish/Piper, audio/Opus i Przypał (lista poniżej).

## Tabela Rust2kotlin i Kotlin2rust

Czwarty język rdzenia to Kotlin (`kotlin/`, czysty JVM, zero
zależności, współdzielony z aplikacją `android/`). Tabele
Kotlin2py, Py2kotlin, Kotlin2rust, Rust2kotlin, Kotlin2node
i Node2kotlin są w [`../kotlin/README.md`](../kotlin/README.md);
tu skrót Rust2kotlin (moduł w moduł, te same reguły i formaty
kanoniczne ID; Kotlin ma dodatkowo transport HTTP XCAP na JVM,
Rust ma go nieprzeportowanego bez crates):

| Rust (`rust/src/`) | Kotlin (`kotlin/.../core/`) |
|---|---|
| `network_id.rs` (katalog 41 typów) | `NetworkId.kt` |
| `address_book.rs` | `AddressBook.kt` |
| `call.rs` / `session.rs` | `Call.kt` / `Session.kt` |
| `thought.rs` / `voice.rs` | `Thought.kt` / `Voice.kt` |
| `voice_delivery.rs` | `VoiceDelivery.kt` |
| `xcap.rs: XcapClient` | `Xcap.kt: XcapClient` (+ `XcapHttp.kt` na JVM) |
| `telemetry.rs` | `Telemetry.kt` |
| `transport.rs` / `commands.rs` / `main.rs` | `Transport.kt` / `Commands.kt` / `Main.kt` |
| `tests/core.rs`, `tests/parity.rs` | `test/CoreTest.kt` |

## Nieprzeportowane (jeszcze)

- Kryptografia sieciowa i transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer.
  Zostawiony jest interfejs transportu (`src/transport.rs`)
  z implementacją w pamięci do testów; bez zależności
  z crates.io nie da się tu zweryfikować kryptografii testami.
- Audio sprzętowe (mikrofon/głośnik, Opus, VAD), ASR (Vosk/Moses),
  HarmoChrono, GUI, Android, parowanie QR.
- Prawdziwa integracja Fish Audio i Piper (syntezator jest
  interfejsem), profile głosu i nagrywanie próbki, antyspam,
  stealth, łącze satelitarne i katalog/obrona IoT poza typami
  ID (katalog 41 typów jest kompletny, w tym satelitarne
  i IoT właściciela), konsola Mindshare dispatch jako taka
  (przeportowane są radiowe typy ID z katalogu, nie logika
  konsoli), transport HTTP klienta XCAP (klient z transportem
  pamięciowym jest w `src/xcap.rs`; HTTP bez crates
  nieprzeportowany), eksporter OTLP telemetrii (rdzeń z białą
  listą jest w `src/telemetry.rs`), Offline Protocol, Przypał
  (osobny katalog `przypal/` w Pythonie).
- Wczytywanie książki adresowej z JSON i CLI z flagami jak
  w Pythonie; demo CLI używa przykładowej książki w kodzie.

To nie jest kompletny port 1:1 całego Pythona — to rdzeń
z tymi samymi regułami bezpieczeństwa, gotowy do rozbudowy.
