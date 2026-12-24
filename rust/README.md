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

CLI demo ma przykładową książkę (Armani/Bakita; Armani to
tylko przykładowy lokalny właściciel) i komendy
z stdin: `ksiazka`, `zadzwon do bakita`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc <tekst>`, `kanal sluchawki|v2k`, `kanal wycisz|wlacz`,
`dodaj adres <id> <ID>`, `dodaj telefon <id> <numer>`,
`id telefon <numer>`, `zgoda wlacz|wylacz|status`,
`chatbot wlacz|wylacz|status`, `chatbot <tekst>`,
`wiadomosc do chatbota <tekst>`, `rtt wlacz|wylacz|status`,
`rtt <tekst>`, `koniec`.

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

## Bramka zgody nadawcy

Żadna transmisja wychodząca od użytkownika bez jego zgody
(`src/sender_consent.rs`, bramka w sesji przed każdą wysyłką
do transportu). Jawna komenda (`zadzwon`, `mysl`,
`wiadomosc`, `powiedz`, `odbierz`, `odrzuc`, `rozlacz`) to
zgoda na tę jedną transmisję i przechodzi zawsze; myśl
z jawnej komendy `mysl` niesie tę jednorazową zgodę
w kolejce, więc jej wypowiedzenie po akceptacji odbiorcy
jest dokończeniem tej samej transmisji. Automatyczne / w tle
— opróżnianie kolejki myśli przez mechanizm w tle (po
czasie), ponowna wysyłka, automatyczna odpowiedź kontrolna,
telemetria i XCAP — wymagają osobnego świadomego włączenia,
domyślnie są wyłączone. Włącza je lokalny właściciel
komendą `zgoda wlacz`, wyłącza `zgoda wylacz` (stan:
`zgoda status`); samo włączenie nic nie wysyła, wyłączenie
czyści kolejkę myśli i zapamiętaną ponowną wysyłkę, więc po
ponownym włączeniu nic nie wraca po cichu. Telemetria
i XCAP mają dodatkowo własne włączenie (domyślnie wyłączone
/ bez konfiguracji), a ich automatyczny eksport ma iść
przez funkcje bramki w `sender_consent.rs`.

Właściciel/root jest zawsze lokalny: każdy użytkownik
u siebie jest „Armanim” swojego systemu i tylko on zarządza
swoją książką i bramką zgody. Nie ma globalnego
administratora i nikt z zewnątrz nie ma ROOT_PERMISSION
w cudzym systemie; przykłady z imieniem Armani to tylko
przykładowy lokalny użytkownik.

## Chatbot (bot, nie człowiek)

Chatbot (np. DeepSeek) jest w rdzeniu Rust jako interfejs
(`src/chatbot.rs`), wyraźnie oznaczony bot: stałe id
`chatbot` (zarezerwowane w książce adresowej — nie da się
dodać go jako kontaktu ani do niego zadzwonić) i etykieta
„Chatbot (bot, nie człowiek)" przy każdej odpowiedzi,
wypowiadanej głosem systemowym (`system_tts`), nigdy
sklonowanym głosem użytkownika. Domyślnie wyłączony;
włącza go tylko lokalny właściciel (`chatbot wlacz`, stan:
`chatbot status`, wyłączenie: `chatbot wylacz`). Rozmowa
tylko z inicjatywy użytkownika: `chatbot <tekst>` albo
`wiadomosc do chatbota <tekst>`; bot nigdy nie pisze ani
nie dzwoni pierwszy (nie ma takiego API). Pytanie wymaga
jawnego tokenu zgody nadawcy na dokładnie tę treść do
odbiorcy `chatbot` i przechodzi przez bramkę zgody nadawcy
(w CLI token tworzy jawna komenda); bez tokenu nic nie
wychodzi. Backend dostaje wyłącznie tekst pytania
i historię sesji tego bota — bez książki adresowej,
lokalizacji i innych rozmów. Historia żyje tylko w sesji
w pamięci i jest czyszczona przy wyłączeniu/rozłączeniu;
limit pytania 1000 znaków, jak wiadomości.

Backend to trait `ChatbotBackend` z deterministycznym
fałszywym backendem do testów (`FakeChatbotBackend`; w CLI
jawnie przez `COMMUNICATOR_CHATBOT_BACKEND=fake`).
Prawdziwe API DeepSeek/OpenAI wymaga HTTPS (TLS), którego
biblioteka standardowa Rusta nie ma, a port nie używa
zależności z crates.io — dlatego w Ruście nie ma klienta
HTTP chatbota: prawdziwe API DeepSeek/OpenAI/Ollama jest
w Pythonie (`chatbot.py`), a tu jest interfejs, reguły
i status dostępności. Konfiguracja z env
(`DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_HOST`) jest
odczytywana wyłącznie do statusu: zapisywana jest tylko
flaga obecności klucza, nigdy sam klucz — nie trafia on do
statusu, logów ani `Debug`. Bez backendu/klucza chatbot
jest niedostępny z powodem w `chatbot status`.

## RTT (tekst na żywo)

RTT (Real-Time Text, `src/rtt.rs`, odpowiednik `rtt.py`):
tekst pisany znak po znaku pojawia się u odbiorcy w trakcie
pisania, jak opcja połączeń RTT w telefonie. Tylko
w zaakceptowanym połączeniu ze znajomym (friend+enabled),
domyślnie wyłączony u obu stron; jawne włączenie komendą
`rtt wlacz` jest zgodą nadawcy na ten strumień
(`TransmissionKind::ExplicitRtt`) do wyłączenia, rozłączenia
albo `zgoda wylacz`, automatyczny RTT w tle nie istnieje.
Wysyłka tylko, gdy oba końce włączyły RTT; odbiorca
i nadawca wyłączają w każdej chwili (`rtt wylacz` wysyła
`rtt_state off`, druga strona przestaje wysyłać), wyłączenie
czyści bieżący tekst, historię i bufory lokalnie. Ramki
(`ControlMessage::Rtt`/`RttState`) mają numer sekwencji od 0
i operacje insert/backspace/newline/clear; odbiorca
odrzuca duplikaty i odtwarza kolejność buforem (duża luka =
przeskok do najstarszej ramki z bufora). Limity: chunk maks.
32 znaki, bieżąca linia maks. 1000 znaków, historia maks.
100 linii tylko w sesji (znika przy rozłączeniu, odrzuceniu,
timeoutcie i `zgoda wylacz`, bez cichego wznowienia), tempo
wysyłki maks. 100 znaków/s wg zegara sesji. Komendy:
`rtt wlacz|wylacz|status` (gołe `rtt` = status) i
`rtt <tekst>` (tekst na żywo + newline). Telemetria zdarzenia
`rtt.frame` niesie tylko kierunek i przedział długości, bez
treści. Uczciwie: to własna implementacja wzorowana na
RFC 4103, nie zgodność z operatorem komórkowym ani
z systemowym RTT telefonu; chatbot RTT nie dotyczy (bot
odpowiada całościowo i zawsze jest oznaczony jako bot).

## WebRTC (interfejs, bez prawdziwego stosu)

WebRTC jest w rdzeniu Rust jako interfejs i reguły
(`src/webrtc.rs`), uczciwie BEZ prawdziwego stosu: prawdziwy
stos WebRTC (ICE/DTLS/SRTP, kodeki) w Rust bez zależności
z crates.io nie istnieje, a ten port używa tylko biblioteki
standardowej. Są typy sygnalizacji SDP/ICE
(`ControlMessage::WebRtcSignal`: offer/answer/kandydat ICE),
konfiguracja STUN/TURN wyłącznie od użytkownika (domyślnie
pusta lista ICE, żaden obcy serwer nie jest wpisany na stałe
i nic nie łączy się z siecią z własnej inicjatywy;
poświadczenia TURN nie trafiają do `Debug`/logów), bramka
zgody nadawcy (jawne uruchomienie przez użytkownika to zgoda
na strumień, `TransmissionKind::ExplicitWebRtc`, do
zamknięcia, rozłączenia albo `zgoda wylacz`, bez cichego
wznowienia), kanał odbiorcy dla audio (słuchawki/V2K,
wyciszenie w każdej chwili) i fałszywy backend do testów
(`FakeWebRtcBackend`, wyraźnie oznaczone fałszywe SDP, zero
sieci). Sygnalizacja tylko do znajomego (friend+enabled)
i tylko w zaakceptowanym połączeniu; obcy, nikt przed
akceptacją i nikt bez jawnego uruchomienia nie dostaje
offer/answer/ICE. Prawdziwy backend można wstrzyknąć przez
trait `WebRtcBackend` (`Session::start_webrtc_with_backend`),
gdy pojawi się implementacja. Status per język: Python ma
`webrtc_transport.py` z prawdziwym, opcjonalnym backendem
aiortc (bez pakietu transport zgłasza niedostępność), Rust ma
interfejs, reguły i fake backend; Node/Kotlin WebRTC nie mają.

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
- Bramka zgody nadawcy (`src/sender_consent.rs`, bramka
  w `src/session.rs` przed każdą wysyłką do transportu):
  jawna komenda to zgoda na tę jedną transmisję,
  automatyczne / w tle (kolejka myśli po czasie, ponowna
  wysyłka, telemetria, XCAP) domyślnie wyłączone,
  `zgoda wlacz/wylacz/status`, wyłączenie czyści kolejkę
  myśli bez cichego wznowienia (patrz „Bramka zgody
  nadawcy" wyżej).
- Chatbot (`src/chatbot.rs`): wyraźnie oznaczony bot (id
  `chatbot` zarezerwowane w książce, nie znajomy), domyślnie
  wyłączony, tylko `ask` użytkownika z tokenem zgody na
  dokładnie tę treść, nigdy nie pisze pierwszy, odpowiedź
  oznaczona i głosem systemowym, historia tylko w sesji;
  trait backendu + fake do testów, prawdziwe API
  DeepSeek/OpenAI/Ollama w Pythonie (patrz „Chatbot" wyżej).
- RTT (`src/rtt.rs`, ramki w `src/transport.rs`, sesja
  w `src/session.rs`): tekst na żywo znak po znaku tylko
  w zaakceptowanym połączeniu ze znajomym, domyślnie
  wyłączony u obu stron, `rtt wlacz/wylacz/status`,
  `rtt <tekst>`, seq/duplikaty/bufor kolejności, limity
  32/1000/100/100 znaków/s, historia tylko w sesji,
  telemetria `rtt.frame` bez treści (patrz „RTT" wyżej).
- WebRTC (`src/webrtc.rs`): interfejs i reguły bez
  prawdziwego stosu — pusta domyślna lista ICE (STUN/TURN
  tylko od użytkownika), sygnalizacja SDP/ICE tylko do
  znajomego po akceptacji i po jawnym uruchomieniu, kanał
  odbiorcy, zamknięcie przy `zgoda wylacz`, fałszywy backend
  do testów (patrz „WebRTC" wyżej).
- Komendy CLI (`src/commands.rs`, `src/main.rs`): odpowiedniki
  `zadzwon` (cel: id, adres sieciowy albo numer telefonu),
  `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`, `kanal`,
  `dodaj adres`, `dodaj telefon`, `id telefon`,
  `zgoda wlacz/wylacz/status`, `chatbot wlacz/wylacz/status`,
  `chatbot <tekst>`, `wiadomosc do chatbota <tekst>`,
  `rtt wlacz/wylacz/status`, `rtt <tekst>`.
- Klient XCAP (`src/xcap.rs`): resource-lists i pres-rules
  mapowane na friend+enabled, transport pamięciowy, ETag/
  If-Match, domyślnie wyłączony bez konfiguracji. Telemetria
  (`src/telemetry.rs`): biała lista atrybutów jak w Pythonie,
  domyślnie wyłączona, bez sieci.
- Testy (`tests/core.rs` 29 sztuk + `tests/parity.rs` 23 sztuki
  + `tests/sender_consent.rs` 9 sztuk + `tests/chatbot.rs`
  10 sztuk + `tests/rtt.rs` 8 sztuk + `tests/webrtc.rs`
  6 sztuk, razem 85, `cargo test --offline`): RTT (znaki na
  żywo przed końcem wiadomości, blokada przed akceptacją
  i do włączenia u obu stron, obcy nadawca odrzucony,
  wyłączenie przez odbiorcę i nadawcę, duplikaty/kolejność
  i przeskok przy luce, historia czyszczona po rozłączeniu
  i `zgoda wylacz`, limit tempa/długości, telemetria bez
  treści), WebRTC (brak domyślnych serwerów ICE, blokada
  przed akceptacją/dla obcego/bez jawnego uruchomienia,
  offer/answer/ICE przez fałszywy transport, zamknięcie przy
  `zgoda wylacz`, audio kanałem odbiorcy), chatbot
  domyślnie wyłączony i nieznajomy, nie pisze pierwszy,
  odpowiedź oznaczona głosem systemowym, bez backendu/klucza
  niedostępny z powodem, brak tokenu zgody blokuje, historia
  czyszczona po wyłączeniu, za długi tekst odrzucony; bramka
  zgody nadawcy (automatyczna
  bez zgody zablokowana, jawna komenda przechodzi, wyłączenie
  czyści kolejkę bez cichego wznowienia, telemetria/XCAP bez
  włączenia nic nie wysyłają), obcy odrzucony, brak audio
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
| `sender_consent.py: SenderConsentGate` | `sender_consent.rs: SenderConsentGate` (bramka zgody nadawcy) |
| `chatbot.py` (prawdziwe API DeepSeek/OpenAI/Ollama) | `chatbot.rs: Chatbot/ChatbotBackend` (interfejs + fake; HTTP/TLS bez crates nieprzeportowane) |
| `rtt.py: RttChannel/RttFrame` | `rtt.rs: RttChannel/RttFrame` (tekst na żywo; własna implementacja wzorowana na RFC 4103) |
| `webrtc_transport.py` (prawdziwy opcjonalny backend aiortc) | `webrtc.rs` (interfejs + fake backend; prawdziwy stos bez crates niedostępny) |
| `communicator.py: parse_thought_command` | `commands.rs` |
| transport w pamięci do testów | `transport.rs` |
| `tests/test_*.py` | `tests/core.rs`, `tests/parity.rs`, `tests/sender_consent.rs`, `tests/chatbot.rs`, `tests/rtt.rs`, `tests/webrtc.rs` |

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
| `sender_consent.rs: SenderConsentGate` | `sender_consent.py: SenderConsentGate` |
| `chatbot.rs: Chatbot/ChatbotBackend` (interfejs + fake) | `chatbot.py` (prawdziwe API DeepSeek/OpenAI/Ollama) |
| `rtt.rs: RttChannel/RttFrame` | `rtt.py: RttChannel/RttFrame` |
| `webrtc.rs` (interfejs + fake backend) | `webrtc_transport.py` (prawdziwy opcjonalny backend aiortc) |
| `commands.rs` | `communicator.py: parse_thought_command` |
| `transport.rs` | transport w pamięci do testów |
| `main.rs` / `lib.rs` | CLI / moduły Pythona w roocie repo |
| `tests/core.rs`, `tests/parity.rs`, `tests/sender_consent.rs`, `tests/chatbot.rs`, `tests/rtt.rs`, `tests/webrtc.rs` | `tests/test_*.py` |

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
| `sender_consent.rs` | `SenderConsent.kt: SenderConsent` |
| `chatbot.rs` (interfejs + fake) | `Chatbot.kt` + `ChatbotHttp.kt` (HTTP na JVM) |
| `rtt.rs` / `webrtc.rs` (interfejs + fake) | — (RTT/WebRTC w Kotlinie jeszcze nie ma) |
| `transport.rs` / `commands.rs` / `main.rs` | `Transport.kt` / `Commands.kt` / `Main.kt` |
| `tests/core.rs`, `tests/parity.rs`, `tests/sender_consent.rs`, `tests/chatbot.rs`, `tests/rtt.rs`, `tests/webrtc.rs` | `test/CoreTest.kt` |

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
  nieprzeportowany), prawdziwy klient HTTP chatbota
  DeepSeek/OpenAI/Ollama (interfejs i fake są w
  `src/chatbot.rs`, prawdziwe API w Pythonie `chatbot.py`;
  HTTPS/TLS bez crates niedostępne), eksporter OTLP
  telemetrii (rdzeń z białą
  listą jest w `src/telemetry.rs`), Offline Protocol, Przypał
  (osobny katalog `przypal/` w Pythonie).
- Wczytywanie książki adresowej z JSON i CLI z flagami jak
  w Pythonie; demo CLI używa przykładowej książki w kodzie.

To nie jest kompletny port 1:1 całego Pythona — to rdzeń
z tymi samymi regułami bezpieczeństwa, gotowy do rozbudowy.


## Dodatkowe porty reguła-po-regule (etap 1)

Poniższe moduły Rust odwzorowują reguły odpowiednich modułów Python i mają testy parzystości:

| Python | Rust | Zakres |
|---|---|---|
| `opus_codec.py` | `src/opus_codec.rs` | Prefiks kodeka, ramka PCM16 16 kHz/20 ms, fallback PCM, zachowanie przy błędzie dekodera; rzeczywisty Opus przez adapter backendu. |
| `speech_commands.py` | `src/speech_commands.rs` | Strumieniowy adapter ASR, ten sam parser komend, weryfikacja mówcy przed wykonaniem. Backend Vosk trzeba podłączyć osobno. |
| `sat_telephony.py` | `src/sat_telephony.rs` | Iridium/Globalstar/Inmarsat/Thuraya, walidacja E.164, ISN/ESN/MEID i opóźnienie LEO/GEO. |
| `tor_transport.py` | `src/tor_transport.rs` | SOCKS5 bez auth, adres .onion, ramkowanie TCP długość+payload, limity i dokładny odczyt. |
| `offline_heartbeat.py` | `src/offline_heartbeat.rs` | Geometria, TTL 30 s, znajomy+zgoda, jedno żywe wysłanie bez kolejki i retry. |
| `voice_clone.py` | `src/fish_audio.rs` + `src/voice.rs` | Fish Audio MessagePack, próbka WAV tylko w RAM, limit 120 s, zgoda, MP3 oraz adapter MP3→PCM przez ffmpeg. |

Rust nadal jest portem etapowym, a nie pełnym zamiennikiem całego środowiska Python. Pozostałe moduły wymagające osobnego portu lub adaptera: GUI (`gui.py`), X25519 i parowanie (`pairing.py`), profil/embedding głosu (`voice_profiles.py`), rzeczywisty stos WebRTC (`webrtc_transport.py`), backendy Vosk/Piper/Opus, dispatch radiowy (`mindshare_dispatch.py`), obrona IoT (`iot_defense.py`) oraz integracje sprzętowe. Nie udajemy, że fake backend jest prawdziwym transportem ani że interfejs trait oznacza gotowy backend.

Testy portowanych reguł:

```bash
cd rust
cargo test --offline
```

Dla Fish Audio adapter sieciowy `CurlFishAudioTransport` wymaga dostępnego programu `curl`; konwersja MP3 do PCM wymaga `ffmpeg`. Biblioteka nie zapisuje klucza API ani próbki głosu na dysku. Rzeczywisty backend mikrofonu i Vosk jest osobnym adapterem.

## Kotlin to Rust and RDZA

The Kotlin/JVM core has Rust counterparts for the address book, calls, commands, IDs, RTT, consent, sessions, telemetry, thoughts, transport, voice, WebRTC (policy/backend trait), XCAP and the additional Python-to-Rust modules. The Kotlin CallManager state machine port preserving state names and transitions is in src/kotlin_compat.rdza. The Android JNI bridge is in src/android_ffi.rdza.

.rdza is the project's source extension for Rust syntax; rdzac invokes rustc. The two new modules are loaded from .rdza through #[path], and Rust tests cover their rules. Cargo still needs small crate entry points lib.rs/main.rs.

Android loads the Rust library and uses it as an additional friend+enabled and accepted-call gate. Kotlin remains the UI and safe fallback. This does not claim that the entire Android UI has been replaced by Rust: that is a separate stage. WebRTC, Vosk/Opus and hardware adapters still need real implementations.
