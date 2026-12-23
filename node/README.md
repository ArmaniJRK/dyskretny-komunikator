# Dyskretny komunikator — port Node.js

[English version](README.en.md)

Port rdzenia komunikatora z Pythona na Node.js, w osobnym katalogu
`node/` repozytorium — kolejny rdzeń obok portu Rust (`rust/`).
Tylko moduły `node:`, zero zależności zewnętrznych, Node >= 18,
ES modules (`"type": "module"`). Działa offline, bez sieci
i bez audio sprzętowego:

```bash
cd node
node --test                 # albo: npm test
node src/main.js ksiazka
node src/main.js zadzwon do bakita
node src/main.js "mysl czesc; odbierz; rozlacz"
node src/main.js            # REPL ze stdin, komenda koniec kończy
```

Na telefonie (Termux): `pkg install nodejs`, potem tak samo
`cd node && node --test` / `node src/main.js`.

CLI demo ma przykładową książkę (Armani/Bakita/Ewa/Jan) i komendy:
`ksiazka`, `zadzwon do <id|adres|numer>`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc [do <cel>] <tekst>`, `dodaj adres <id> <adres>`,
`dodaj telefon <id> <numer>`, `id telefon <numer>`,
`id adres <adres>`, `dodaj <id> [nazwa] [znajomy]`, `usun <id>`,
`kanal sluchawki|v2k`, `kanal wycisz|wlacz`, `koniec`.
Kilka komend w argumentach rozdziel średnikiem.

## Reguły i reguła ID (2026-12-23)

- Połączenie tylko ze znajomym z książki adresowej
  (friend+enabled); domyślnie każdy jest disabled. Audio dopiero
  po akceptacji odbiorcy, rozłączenie w każdej chwili. Obcy nie
  ingeruje w cudzą książkę — nie ma zdalnych komend ustawień.
- Podstawowe ID użytkownika to adres sieciowy z katalogu typów ID
  poniżej (MAC/IP/pager-capcode/FLEX/two-tone/APRS/Meshtastic/LoRa/
  Bluetooth/Zigbee/Thread/NFC/RFID/IMSI/ICCID/IMEI/SIP/XCAP/radiowe)
  — jak pager bez numeru telefonu: konto i wpis w książce działają
  bez telefonu. Każdy typ ma walidację formatu i postać kanoniczną
  (tę samą co w Pythonie i Rust). Samo ID nie daje prawa połączenia
  obcemu — friend+enabled i akceptacja odbiorcy bez zmian, a ID nie
  trafia do telemetrii (`src/telemetry.js`, biała lista).
- Numer telefonu to opcjonalne alternatywne ID: użytkownik może
  ustawić własny numer (`id telefon <numer>`), inny może wpisać go
  przy kontakcie (`dodaj telefon <id> <numer>`) i rozpoznawać/łączyć
  po numerze tak samo jak po adresie sieciowym
  (`zadzwon do +48 600 100 200`). Normalizacja E.164, polski
  9-cyfrowy skrót dostaje prefiks +48, nieprawidłowy numer jest
  odrzucany. Telefon nigdy nie jest wymagany, nie zastępuje adresu
  sieciowego (`setNetworkId` odrzuca `phone:`/`msisdn:`), a sam
  numer nie daje prawa połączenia obcemu — friend+enabled bez zmian.
  Stary zapis `networkId: "phone:+48..."` jest przy wczytaniu
  migrowany do pola `phone`.

Uczciwie: prototyp nie czyta myśli i nie zawiera prawdziwego
nadajnika V2K — źródła myśli i kanał V2K to interfejsy pod
przyszłe backendy, dziś działa tekst i odtwarzanie audio
(w demo syntezator to atrapa `FakeSynthesizer`, nie klon głosu).

## Katalog typów ID

`ID_TYPE_CATALOG` (`{type, description, example}`) i
`listNetworkIdTypes()` w `src/network-id.js`. Aliasy wejścia
`capcode:`/`deveui:`/`ble:` normalizują się do `pager:`/`lora:`/
`bluetooth:`. Wszystkie typy poza `phone`/`msisdn` mogą być
podstawowym adresem sieciowym (`isPrimaryNetworkId`).

| Typ | Przykład kanoniczny | Format |
|---|---|---|
| `mac` | `AA:BB:CC:DD:EE:FF` | adres MAC (też `mac:`) |
| `ip` | `192.168.1.20` | IPv4/IPv6 (też `ip:`) |
| `pager` | `pager:0123456` | capcode/RIC POCSAG 1-7 cyfr, zera wiodące zachowane (alias `capcode:`) |
| `flex` | `flex:1234567890` | adres FLEX 7-10 cyfr |
| `twotone` | `twotone:871-1050` | para tonów 250-3500 Hz, maks. 1 miejsce po przecinku, bez zbędnego `.0`, A != B |
| `aprs` | `aprs:SP3ABC-9` | znak 3-7 znaków alfanum. z co najmniej jedną cyfrą, SSID 0-15 opcjonalne, wielkie litery |
| `meshtastic` | `meshtastic:!a1b2c3d4` | node ID 8 hex, wejście z `!` albo bez, małe litery |
| `lora` | `lora:70B3D57ED0001234` | DevEUI 16 hex wielkimi, separatory `:`/`-` usuwane (alias `deveui:`) |
| `bluetooth` | `bluetooth:AA:BB:CC:DD:EE:FF` | MAC Bluetooth/BLE (alias `ble:`) |
| `zigbee` | `zigbee:00124B0001ABCDEF` | EUI-64, 16 hex wielkimi |
| `thread` | `thread:00124B0001ABCDEF` | EUI-64, 16 hex wielkimi |
| `nfc` | `nfc:04A1B2C3` | UID 8/14/20 hex wielkimi |
| `rfid` | `rfid:E20000112233445566778899` | EPC 24 hex wielkimi (też 16 i 32) |
| `imsi` | `imsi:260010123456789` | 14-15 cyfr |
| `iccid` | `iccid:8948001234567890120` | 19-20 cyfr, Luhn |
| `imei` | `imei:356938035643809` | 15 cyfr, Luhn |
| `sip` | `sip:armani@pbx.local` | adres SIP |
| `xcap` | `xcap:armani@example.com` | adres XCAP (RFC 4825), domena małymi, maks. 45 znaków |
| `p25` | `p25:1234567` | P25 Unit ID 1..16777215 (dziesiętnie albo `0x`) |
| `mdc1200` | `mdc1200:1A2B` | ANI, 4 hex wielkimi |
| `fleetsync` | `fleetsync:100-1234` | flota-jednostka (1-3 cyfry - 1-4 cyfry) |
| `nxdn` | `nxdn:1234` | liczba > 0, maks. 8 cyfr |
| `dmr` | `dmr:2601234` | liczba > 0, maks. 8 cyfr |
| `satphone` | `satphone:+881612345678` | numer satelitarny dowolnej sieci (Iridium/Globalstar/Inmarsat/Thuraya) |
| `iridium`/`globalstar`/`inmarsat`/`thuraya` | `iridium:+881612345678` | numer konkretnej sieci, numer innej odrzucany |
| `isn`/`esn`/`meid` | `isn:123456789` | ISN 9-15 cyfr, ESN 8 hex, MEID 14 hex |
| `mqtt`/`coap`/`onvif`/`upnp`/`telnet` | `mqtt:broker.local` | urządzenie IoT właściciela host[:port], domyślny port pomijany |
| `rtsp` | `rtsp:kamera.local/stream1` | kamera RTSP właściciela host[:port][/sciezka] |
| `modbus`/`bacnet` | `modbus:plc.local/1` | Modbus jednostka 0-247, BACnet instance 0-4194303 |
| `phone` | `phone:+48600100200` | tylko alternatywne ID |
| `msisdn` | `msisdn:+48600100200` | tylko alternatywne ID |

## Przeportowane

- Identyfikatory (`src/network-id.js`): katalog typów ID
  `ID_TYPE_CATALOG` + `listNetworkIdTypes()` i `normalizeNetworkId`
  z walidacją formatu każdego typu z tabeli powyżej (MAC, IPv4/IPv6,
  `pager:`/`capcode:` z zerami wiodącymi, `flex:`, `twotone:`,
  `aprs:`, `meshtastic:`, `lora:`/`deveui:`, `bluetooth:`/`ble:`,
  `zigbee:`, `thread:`, `nfc:`, `rfid:`, IMSI, ICCID/IMEI z Luhn,
  SIP, `xcap:`, `p25:`, `mdc1200:`, `fleetsync:`, `nxdn:`, `dmr:`,
  `phone:`/`msisdn:` jako typ alternatywny), `normalizePhoneNumber`
  (E.164, polski skrót), `isPrimaryNetworkId` (false dla
  phone/msisdn), `networkIdType` (typ kanoniczny, bez aliasów).
  Książka adresowa działa z nowymi typami bez zmian reguł:
  `setNetworkId` je przyjmuje (telefon dalej odrzuca),
  `findByNetworkId`/`resolveSelection` rozpoznają po capcode, APRS,
  Meshtastic, Bluetooth itd. tak jak po MAC.
- Książka adresowa (`src/address-book.js`): `Relation`, `User`
  (id, displayName, relation, enabled domyślnie false, networkId
  podstawowe, phone alternatywne, dogFlag, alertDistanceM),
  `AddressBook` (selfUser, users, addUser z reserved all/noone,
  removeUser, get, setNetworkId odrzuca phone/msisdn, setPhone
  dla self i kontaktu, findByNetworkId, findByPhone, requireFriend,
  resolveSelection: all/noone/id/adres sieciowy/numer telefonu,
  unikalność networkId i telefonu, migracja `phone:` -> phone,
  toJSON/fromJSON).
- Połączenie i sesja (`src/call.js`, `src/session.js`): maszyna
  stanów idle/ringing/incoming/active/ended, dzwonienie tylko
  do friend, akceptacja/odrzucenie, timeout, ramki audio
  wysyłane/przyjmowane dopiero po akceptacji, rozłączenie
  w każdej chwili, wiadomości tekstowe tylko do znajomych
  (limit 1000 znaków, bez otwierania audio).
- Przepływ myśli (`src/thought.js`, `src/voice.js`): źródło myśli
  jako interfejs (typed/file/external placeholder), walidacja
  tekstu (niepusty, maks. 1000), kolejka limit 20 i timeout 120 s
  przed akceptacją, po akceptacji synteza interfejsem syntezatora
  głosu nadawcy (placeholder/fake, bez prawdziwego Fish/Piper),
  dostarczenie kanałem odbiorcy.
- Kanał głosu odbiorcy (`src/voice-delivery.js`): słuchawki/V2K
  jako interfejs backendu, wybór kanału, wyciszenie/włączenie
  przez odbiorcę w każdej chwili, wyłączony kanał blokuje bez
  cichego fallbacku, brak backendu V2K -> fallback na słuchawki,
  bramka znajomy + akceptacja + przełącznik.
- Komendy CLI (`src/commands.js`, `src/main.js`) i transport
  w pamięci do testów/demo (`src/transport.js`).
- XCAP (`src/xcap.js`): klient RFC 4825 z transportem wstrzykiwanym
  (pamięciowy do testów, HTTP przez wbudowany fetch), domyślnie
  wyłączony bez konfiguracji, resource-lists i pres-rules
  (allow tylko friend+enabled) — szczegóły w sekcji XCAP.
- Testy (`test/core.test.js`, `node:test` + `node:assert`):
  obcy odrzucony, brak audio przed akceptacją, myśl po akceptacji
  dostarczana, kanał V2K wyłączony blokuje, pusty tekst myśli
  odrzucony, użytkownik bez telefonu na samym MAC, kontakt
  po numerze telefonu, zły numer odrzucony, numer nie daje
  połączenia obcemu, pager/capcode, poprawne i błędne formaty
  nowych typów ID, katalog typów, kontakt po capcode jak po MAC,
  wyszukiwanie po APRS/Meshtastic/Bluetooth, obcy z samym capcode
  odrzucony, kolejka/timeout myśli, parser komend. Testy XCAP
  (`test/xcap.test.js`): walidacja ID xcap:, brak konfiguracji =
  wyłączone i zero wywołań transportu, round-trip listy kontaktów,
  pres-rules odrzucają obcego, transport HTTP na atrapie fetch.

## XCAP (RFC 4825)

Klient XCAP w `src/xcap.js`, typ ID `xcap:uzytkownik@domena`
(domena małymi literami, maks. 45 znaków, ten sam format co
w Pythonie). Domyślnie wyłączony: bez świadomej konfiguracji
(URL serwera + użytkownik) nic nie robi i nie woła transportu,
a nic nie leci bez jawnego wywołania `get*`/`put*` — nie ma
auto-synchronizacji, ID nie trafia do telemetrii.

```js
import { XcapClient } from './src/index.js';
const xcap = new XcapClient({
  serverUrl: 'https://xcap.example.com/xcap-root',
  user: 'xcap:armani@example.com',
  // transport opcjonalny: domyślnie HTTP przez fetch (Node >= 18);
  // do testów InMemoryXcapTransport
});
await xcap.putResourceLists([{ uri: 'sip:bakita@example.com', displayName: 'Bakita' }]);
const contacts = await xcap.getResourceLists();
await xcap.putPresRulesFromAddressBook(book); // allow tylko friend+enabled
const rules = await xcap.getPresRules();
```

Operacje: `getDocument`/`putDocument` (dowolny AUID, ETag/If-Match),
`getResourceLists`/`putResourceLists` (resource-lists, RFC 4826),
`getPresRules`/`putPresRules`/`putPresRulesFromAddressBook`
(pres-rules, RFC 5025). Pres-rules mapują się na friend+enabled:
allow tylko dla aktywnego znajomego, kontakt/wyłączony/zablokowany/
obcy dostaje odmowę, a reguła allow z serwera dla obcego nie omija
książki (`presRulesAllow(rules, identity, book)`). XML buduje
i parsuje własny minimalny parser tylko dla tych dwóch formatów
(regex + escapowanie encji) — to nie jest ogólny parser XML.
Ograniczenie: prawdziwy serwer IMS/XCAP nieprzetestowany; testy
używają transportu pamięciowego i atrapy fetch.

## Tabela Py2node

| Python | Node |
|---|---|
| `communicator.py: normalize_network_id` | `src/network-id.js: normalizeNetworkId` (katalog typów ID) |
| `mindshare_dispatch.py: normalize_dispatch_id` | `src/network-id.js` (sip/p25/mdc1200/fleetsync/nxdn/dmr) |
| katalog typów ID 2026-12-23 | `src/network-id.js: ID_TYPE_CATALOG`, `listNetworkIdTypes` |
| XCAP resource-lists/pres-rules (RFC 4825) | `src/xcap.js: XcapClient` |
| `communicator.py: _normalize_phone` | `src/network-id.js: normalizePhoneNumber` |
| `communicator.py: network_id_type` | `src/network-id.js: networkIdType` |
| reguła ID 2026-12-23 (telefon alternatywny) | `src/network-id.js: isPrimaryNetworkId`, `AddressBook.setPhone` |
| `communicator.py: Relation` | `src/address-book.js: Relation` |
| `communicator.py: UserProfile` | `src/address-book.js: User` (pola rdzenia) |
| `communicator.py: AddressBook` | `src/address-book.js: AddressBook` |
| `AddressBook.require_friend` / `resolve_selection` | `requireFriend` / `resolveSelection` (też adres i numer) |
| `AddressBook.set_network_id` | `setNetworkId` (odrzuca phone/msisdn) |
| `communicator.py: CallManager` | `src/call.js: CallManager` |
| `communicator.py: Communicator` (rdzeń sesji) | `src/session.js: Session` |
| `thought_voice.py: validate_thought_text` | `src/thought.js: validateThoughtText` |
| `thought_voice.py: Typed/File/ExternalThoughtSource` | `src/thought.js: Typed/File/ExternalThoughtSource` |
| `thought_voice.py: ThoughtVoicePipeline` | `src/thought.js: ThoughtQueue` + `Session.sendThought` |
| `voice_delivery.py: HeadphoneChannel/V2KChannel/VoiceDeliveryRouter` | `src/voice-delivery.js` (te same nazwy) |
| `voice_clone.py` (interfejs syntezy) | `src/voice.js: SenderVoiceProfile`, syntezator jako interfejs |
| `communicator.py: parse_thought_command` | `src/commands.js: parseCommand` |
| `communicator.py: command_help_text` | `src/commands.js: helpText` |

## Tabela Rust2node

| Rust (`rust/src/`) | Node (`node/src/`) |
|---|---|
| `address_book.rs` | `address-book.js` (+ reguła ID, telefon alternatywny) |
| `network_id.rs` | `network-id.js` (te same formaty kanoniczne, katalog typów ID) |
| `call.rs` (Idle/Calling/Ringing/Connected) | `call.js` (idle/ringing/incoming/active/ended) |
| `session.rs` | `session.js` |
| `thought.rs` | `thought.js` |
| `voice.rs` | `voice.js` (+ `FakeSynthesizer`) |
| `voice_delivery.rs` | `voice-delivery.js` |
| `transport.rs` | `transport.js` |
| `commands.rs` | `commands.js` (+ dodaj adres/telefon, id telefon) |
| `main.rs` | `main.js` (argumenty albo REPL) |
| `lib.rs` | `index.js` |
| `tests/core.rs` | `test/core.test.js` |


## Tabela Node2py (odwrotność Py2node)

Rdzeń Node wraca do Pythona moduł w moduł; Python jest
implementacją odniesienia i ma wszystko z rdzenia Node oraz
więcej (kryptografia sieciowa, GUI, ASR, Fish/Piper, Przypał).

| Node (`node/src/`) | Python |
|---|---|
| `network-id.js: normalizeNetworkId`, katalog 41 typów | `communicator.py: normalize_network_id`, `ID_TYPE_CATALOG` |
| `network-id.js: normalizeSatelliteId` | `sat_telephony.py: normalize_satellite_id` |
| `network-id.js: normalizeIotId` | `iot_catalog.py: normalize_iot_id` |
| `network-id.js: normalizePhoneNumber` | `communicator.py: _normalize_phone` |
| `address-book.js: AddressBook/User/Relation` | `communicator.py: AddressBook/UserProfile/Relation` |
| `call.js: CallManager` | `communicator.py: CallManager` |
| `session.js: Session` | `communicator.py: Communicator` (rdzeń sesji) |
| `thought.js: ThoughtQueue`, źródła myśli | `thought_voice.py: ThoughtVoicePipeline`, `ThoughtSource` |
| `voice.js: SenderVoiceProfile` | `voice_clone.py` (interfejs syntezy) |
| `voice-delivery.js` | `voice_delivery.py` (te same nazwy) |
| `xcap.js: XcapClient` | `xcap.py: XcapClient` |
| `telemetry.js: Telemetry`, biała lista | `telemetry.py: Telemetry`, biała lista |
| `commands.js: parseCommand/helpText` | `communicator.py: parse_thought_command/command_help_text` |
| `transport.js: InMemoryTransport` | transport w pamięci do testów w Pythonie |
| `test/*.test.js` | `tests/test_*.py` |

## Tabela Node2rust (odwrotność Rust2node)

| Node (`node/src/`) | Rust (`rust/src/`) |
|---|---|
| `address-book.js` | `address_book.rs` |
| `network-id.js` (katalog 41 typów) | `network_id.rs` (katalog 41 typów) |
| `call.js` | `call.rs` |
| `session.js` | `session.rs` |
| `thought.js` | `thought.rs` |
| `voice.js` | `voice.rs` |
| `voice-delivery.js` | `voice_delivery.rs` |
| `xcap.js: XcapClient` | `xcap.rs: XcapClient` (transport pamięciowy; HTTP bez crates nieprzeportowany) |
| `telemetry.js: Telemetry` | `telemetry.rs: Telemetry` |
| `transport.js` | `transport.rs` |
| `commands.js` | `commands.rs` |
| `main.js` | `main.rs` |
| `index.js` | `lib.rs` |
| `test/core.test.js`, `test/parity.test.js` | `tests/core.rs`, `tests/parity.rs` |

## Tabela Node2kotlin i Kotlin2node

Czwarty język rdzenia to Kotlin (`kotlin/`, czysty JVM, zero
zależności, współdzielony z aplikacją `android/`). Tabele
Kotlin2py, Py2kotlin, Kotlin2rust, Rust2kotlin, Kotlin2node
i Node2kotlin są w [`../kotlin/README.md`](../kotlin/README.md);
tu skrót Node2kotlin (moduł w moduł, te same reguły i formaty
kanoniczne ID; XCAP w Kotlinie synchroniczny z transportem
wstrzykiwanym, książka toMap/fromMap zamiast toJSON/fromJSON):

| Node (`node/src/`) | Kotlin (`kotlin/.../core/`) |
|---|---|
| `network-id.js` (katalog 41 typów) | `NetworkId.kt` |
| `address-book.js` | `AddressBook.kt` |
| `call.js` / `session.js` | `Call.kt` / `Session.kt` |
| `thought.js` / `voice.js` | `Thought.kt` / `Voice.kt` |
| `voice-delivery.js` | `VoiceDelivery.kt` |
| `xcap.js: XcapClient` | `Xcap.kt: XcapClient` (+ `XcapHttp.kt` na JVM) |
| `telemetry.js` | `Telemetry.kt` |
| `transport.js` / `commands.js` / `main.js` | `Transport.kt` / `Commands.kt` / `Main.kt` |
| `test/core.test.js`, `test/parity.test.js` | `test/CoreTest.kt` |

## Nieprzeportowane (jeszcze)

- Kryptografia sieciowa i transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer,
  maskowanie adresu w pakietach (stealth). Zostawiony jest
  interfejs transportu z implementacją w pamięci.
- Audio sprzętowe (mikrofon/głośnik, Opus, VAD), ASR (Vosk/Moses),
  HarmoChrono, GUI, Android, parowanie QR.
- Prawdziwa integracja Fish Audio i Piper TTS (syntezator jest
  interfejsem z atrapą), profile głosu i nagrywanie próbki,
  antyspam, eksporter OTLP telemetrii (rdzeń telemetrii z białą
  listą jest w `src/telemetry.js`, OpenTelemetry GUI to `js/`),
  łącze satelitarne i konsola Mindshare dispatch jako takie,
  katalog i obrona IoT poza typami ID, Offline Protocol,
  Przypał (osobny katalog `przypal/` w Pythonie; tu są tylko
  pola dogFlag/alertDistanceM w książce).
- Katalog typów ID jest kompletny: 41 typów jak w Pythonie
  i Rust, w tym satelitarne (satphone/iridium/...) i IoT
  właściciela (mqtt/coap/...), z tą samą walidacją formatu.
- Uprawnienia root/fakeroot, tokeny logowania, import kontaktów
  z komunikatorów, CLI z flagami jak w Pythonie; demo CLI używa
  przykładowej książki w kodzie (książka ma toJSON/fromJSON,
  ale demo jej nie wczytuje z pliku).

## Co przetestowano

- Tutaj, w tym środowisku (Node v24): `node --test` — 51 testów,
  wszystkie przechodzą; `node src/main.js ksiazka`, scenariusz
  `mysl ...; odbierz; kanal v2k; kanal wycisz; rozlacz`,
  `zadzwon do +48 600 100 200`, odmowa dla kontaktu (`ewa`)
  i REPL ze stdin.
- Nie przetestowano: G54/Termux (instalacja `pkg install nodejs`
  i uruchomienie na telefonie), inne wersje Node (deklarowane
  >= 18), prawdziwa sieć/audio — ich w tym porcie nie ma,
  prawdziwy serwer IMS/XCAP (tylko transport pamięciowy
  i atrapa fetch).

To nie jest kompletny port 1:1 całego Pythona — to rdzeń
z tymi samymi regułami bezpieczeństwa, gotowy do rozbudowy.
