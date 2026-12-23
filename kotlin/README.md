# Dyskretny komunikator — rdzeń Kotlin

[English version](README.en.md)

Czwarty język rdzenia komunikatora, obok Pythona (root repo),
Rusta (`rust/`) i Node.js (`node/`). Czysty Kotlin/JVM, zero
zależności zewnętrznych, bez Gradle: kompilacja samym `kotlinc`.
Po co: natywna aplikacja Android bez Termuxa — ten sam rdzeń
działa na JVM (desktop/testy/CLI demo) i jest współdzielony
z aplikacją `android/` przez `sourceSets` w
`android/app/build.gradle` (wyłączone tylko `Main.kt`, CLI demo
JVM, oraz `XcapHttp.kt` i `ChatbotHttp.kt`, bo `java.net.http`
nie istnieje na Androidzie; aplikacja wstrzykuje własny transport
XCAP i własny backend chatbota).

```bash
cd kotlin
./run-tests.sh        # testy rdzenia (własny runner, bez JUnit)
./build.sh            # CLI demo do build/komunikator-kotlin.jar
java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar ksiazka
java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar "mysl czesc; odbierz; rozlacz"
# na telefonie w Termuxie: pkg install kotlin openjdk-17
```

Wymaga JDK 17+ i `kotlinc` w PATH. CLI demo ma przykładową
książkę (Armani/Bakita/Ewa/Jan) i komendy jak Node/Rust:
`ksiazka`, `zadzwon do <id|adres|numer>`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc [do <cel>] <tekst>`, `dodaj adres <id> <adres>`,
`dodaj telefon <id> <numer>`, `id telefon <numer>`,
`id adres <adres>`, `dodaj <id> [nazwa] [znajomy]`, `usun <id>`,
`kanal sluchawki|v2k`, `kanal wycisz|wlacz`, `zgoda`,
`zgoda wlacz|wylacz [kanal]`, `chatbot status`,
`chatbot wlacz|wylacz`, `chatbot <tekst>`,
`wiadomosc do chatbota <tekst>`, `rtt wlacz|wylacz|status`,
`rtt <tekst>`, `koniec`.
Kilka komend w argumentach rozdziel średnikiem.

## Reguły i reguła ID (2026-12-23)

Te same co w Pythonie/Rust/Node, egzekwowane w kodzie:

- Połączenie tylko ze znajomym z książki adresowej
  (friend+enabled); domyślnie każdy jest disabled. Audio dopiero
  po akceptacji odbiorcy, rozłączenie w każdej chwili. Obcy nie
  ingeruje w cudzą książkę — nie ma zdalnych komend ustawień.
- Właściciel/root jest zawsze lokalny: każdy użytkownik u siebie
  jest „Armanim" swojego systemu (przykładowa książka w demo ma
  Armaniego jako przykładowego lokalnego właściciela), nie ma
  globalnego administratora i nikt z zewnątrz nie ma
  ROOT_PERMISSION w cudzym systemie.
- Podstawowe ID użytkownika to adres sieciowy z katalogu 41
  typów ID (`ID_TYPE_CATALOG` w `NetworkId.kt`: MAC/IP/pager-
  capcode/FLEX/two-tone/APRS/Meshtastic/LoRa/Bluetooth/Zigbee/
  Thread/NFC/RFID/IMSI/ICCID/IMEI/satelitarne/SIP/XCAP/radiowe/
  IoT właściciela) — jak pager bez numeru telefonu: konto
  i wpis w książce działają bez telefonu. Każdy typ ma walidację
  formatu i postać kanoniczną tę samą co w Pythonie/Rust/Node.
  Samo ID nie daje prawa połączenia obcemu, a ID nie trafia do
  telemetrii (biała lista w `Telemetry.kt`).
- Numer telefonu to opcjonalne alternatywne ID: własny przez
  `id telefon <numer>`, przy kontakcie przez
  `dodaj telefon <id> <numer>`, rozpoznanie/łączenie po numerze
  jak po adresie sieciowym. Normalizacja E.164, polski 9-cyfrowy
  skrót dostaje +48, nieprawidłowy numer odrzucany. Telefon
  nigdy nie jest wymagany i nie zastępuje adresu sieciowego
  (`setNetworkId` odrzuca `phone:`/`msisdn:`). Stary zapis
  `networkId = "phone:+48..."` migruje do pola `phone`.

## Bramka zgody nadawcy (`SenderConsent.kt`)

Żadna transmisja wychodząca od użytkownika bez jego zgody,
egzekwowane przed transportem:

- Jawna komenda lokalnego właściciela (`zadzwon`, `mysl`,
  `wiadomosc`, `powiedz`, `odbierz`/`odrzuc`/`rozlacz`) to zgoda
  na tę jedną transmisję (`ExplicitPermit` jest jednorazowy);
  nie włącza niczego w tle. Myśl z jawnej komendy czekająca
  w kolejce na akceptację odbiorcy jest tą jedną transmisją.
- Automatyczne/w tle wymaga osobnego świadomego włączenia
  kanału, domyślnie wyłączone: `kolejka` (myśli ze źródła
  automatycznego/plikowego, dostarczane po czasie), `ponowna`
  (ponowna wysyłka/ponowne dzwonienie), `telemetria`, `xcap`,
  `sygnalizacja` (automatyczne ringing/busy na przychodzące
  zaproszenie; bez niej dzwonek działa lokalnie, a właściciel
  decyduje jawnie `odbierz`/`odrzuc`).
- CLI: `zgoda` (stan), `zgoda wlacz [kanal]`,
  `zgoda wylacz [kanal]` (bez kanału wszystkie). Wyłączenie
  czyści kolejkę myśli i nic nie wznawia się po cichu: stan
  zgody nie jest zapisywany w rdzeniu (nowy proces = tło
  wyłączone), a ponowne włączenie nie odtwarza kolejki.
- Telemetria ma podwójną bramkę: samo włączenie
  (`COMMUNICATOR_TELEMETRY=1`/`enabled`) bez `zgoda wlacz
  telemetria` nic nie wysyła. XCAP tak samo: sama konfiguracja
  serwera bez `zgoda wlacz xcap` nie wysyła żadnego żądania.
  Bramkę włącza tylko lokalny właściciel; nie ma zdalnej
  komendy zgody.

## Chatbot (`Chatbot.kt`, `ChatbotHttp.kt`)

Chatbot (np. DeepSeek) jako wyraźnie oznaczony bot, nie człowiek
i nie znajomy: id `chatbot`, etykieta „Chatbot (bot, nie
człowiek)", poza książką adresową (nie da się go dodać jako
znajomego ani do niego zadzwonić, w `ksiazka` jest osobną linią
poza książką). Domyślnie wyłączony; włącza/wyłącza tylko lokalny
właściciel (`chatbot wlacz|wylacz`), nie ma zdalnej komendy
włączenia. Rozmowa tylko z inicjatywy użytkownika:
`chatbot <tekst>` albo `wiadomosc do chatbota <tekst>`; bot nigdy
nie pisze ani nie dzwoni pierwszy (włączenie niczego nie wysyła,
nie ma polla ani timera) i nie ma dostępu do książki, lokalizacji
ani innych rozmów — do backendu idzie wyłącznie historia tej
rozmowy, trzymana tylko w pamięci sesji i czyszczona przy
`chatbot wylacz`. Pytanie maks. 1000 znaków. `ask()` wymaga
jawnego tokenu zgody nadawcy na dokładnie tę treść do odbiorcy
`chatbot` (jedna jawna komenda CLI = jeden jednorazowy token);
bez tokenu albo z tokenem na inną treść blokada i nic nie
wychodzi. Odpowiedź jest oznaczona jako chatbot, a jej głos to
`system_tts`, nigdy sklonowany głos użytkownika. Przy włączeniu
właściciel dostaje ostrzeżenie: backend zewnętrzny = treść
opuszcza urządzenie do zewnętrznego dostawcy, Ollama lokalnie =
treść zostaje na urządzeniu/sieci lokalnej.

Backend to interfejs `ChatbotBackend` (atrapa
`FakeChatbotBackend` do testów, bez sieci). Prawdziwy HTTP jest
w `ChatbotHttp.kt` tylko dla JVM (`java.net.http` jak
`XcapHttp.kt`): backend zgodny z OpenAI dla DeepSeek —
`DEEPSEEK_API_KEY` z env, model `deepseek-chat`, endpoint
konfigurowalny (`DEEPSEEK_API_URL`, model `DEEPSEEK_MODEL`) —
oraz lokalna Ollama (`OLLAMA_HOST`, `OLLAMA_MODEL`, bez klucza);
wybór wprost przez `COMMUNICATOR_CHATBOT_BACKEND=deepseek|ollama`.
Bez klucza backend zewnętrzny jest niedostępny z jasnym powodem
i `chatbot wlacz` odmawia; klucz nigdy nie trafia do logów,
statusu ani błędów (błąd HTTP pokazuje tylko kod statusu).
UWAGA `android/`: `ChatbotHttp.kt` trzeba wykluczyć ze źródeł
aplikacji tak samo jak `XcapHttp.kt` (sourceSets w
`android/app/build.gradle`) i wstrzyknąć własny backend; sam
`Chatbot.kt` jest czysty i działa też na Androidzie. Wywołania
backendu są synchroniczne, w aplikacji wołać poza wątkiem UI.

Uczciwie: prototyp nie czyta myśli i nie zawiera prawdziwego
nadajnika V2K — źródła myśli i kanał V2K to interfejsy pod
przyszłe backendy, dziś działa tekst i odtwarzanie audio
(w demo syntezator to atrapa `FakeSynthesizer`, nie klon głosu).

## RTT — tekst na żywo (`Rtt.kt`)

Real-Time Text jak opcja połączeń RTT w telefonie: podczas
zaakceptowanego połączenia ze znajomym znaki pojawiają się
u odbiorcy w trakcie pisania, nie dopiero po wysłaniu całej
wiadomości. Wzorcem jest RFC 4103 (RTP payload for text
conversation), ale to własna implementacja w protokole
komunikatora (ramki kontrolne sesji), NIE zgodność
z operatorem komórkowym ani z systemowym RTT telefonu.

- Tylko aktywna sesja ze znajomym po akceptacji
  (`Session.audioAllowed`); domyślnie wyłączony u obu stron.
  Jawne włączenie przez użytkownika (`rtt wlacz`,
  `Session.setRttEnabled(true)`) jest zgodą nadawcy na ten
  strumień (bramka `SenderConsent.kt`); automatyczny RTT
  w tle nie istnieje. Włączenie przed akceptacją to wyjątek
  i nic nie wychodzi.
- Wysyłka tylko gdy obie strony włączyły RTT
  (`localEnabled` i `peerEnabled`), połączenie jest
  zaakceptowane, a peer to friend+enabled. Odbiorca wyłącza
  u siebie (`rtt wylacz` wysyła `rtt_state` z `enabled=false`,
  nadawca przestaje), nadawca też może wyłączyć w każdej
  chwili; wyłączenie zatrzymuje strumień natychmiast i czyści
  bieżący tekst, historię i bufory lokalnie.
- API sesji: `setRttEnabled(enabled)`, `onRttState(enabled)`,
  `sendRttText(text)` (chunki maks. 32 znaki, ramki
  `{type: "rtt", callId, seq, op: "insert", text}`),
  `sendRttBackspace(count)`, `sendRttNewline()`,
  `sendRttClear()`, `receiveRttFrame(senderSelector, frame)`
  (snapshot bieżącej linii i historii albo null: obcy,
  brak akceptacji, wyłączony lokalnie/u rozmówcy, zły callId,
  duplikat, ramka czeka w buforze), `rttStatus()`.
- Ramki: `seq` od 0, operacje insert/backspace/newline/clear.
  Odbiór: duplikaty odrzucane, kolejność buforem (ramka
  z przyszłości czeka; luka >32 = przeskok do najstarszej).
  Limity: bieżąca linia maks. 1000 znaków, historia maks.
  100 linii, tempo maks. 100 znaków/s wg zegara sesji
  (`setNow`); nadmiar to wyjątek i nic nie wychodzi dla tego
  wywołania.
- Historia tylko w sesji: rozłączenie (`endCall`/
  `onRemoteEnd`), odrzucenie, timeout dzwonienia i `zgoda
  wylacz` resetują RTT i czyszczą historię. Telemetria
  `rtt.frame` widzi tylko `direction` i `length_bucket`,
  nigdy treści. Chatbot RTT nie dotyczy: bot odpowiada
  całościowo i zawsze jest oznaczony jako bot, nie człowiek.
- CLI: `rtt wlacz|wylacz|status`, `rtt <tekst>` (na żywo
  + newline), samo `rtt` = status. W demo CLI włączenie
  rozmówcy jest symulowane i oznaczone `[demo]`, jak
  symulowana akceptacja (`odbierz`).
- `Rtt.kt` jest czystym Kotlinem bez `java.net.http`, więc
  wchodzi do `android/` przez `sourceSets` tak jak inne pliki
  rdzenia; `android/app/build.gradle` nie wymaga zmiany
  (wykluczone są tylko `Main.kt`, `XcapHttp.kt`,
  `ChatbotHttp.kt`).

## WebRTC — interfejs transportu (`WebRtc.kt`)

Uczciwie: prawdziwy stos WebRTC na JVM/Androidzie wymaga
zewnętrznej biblioteki (np. `org.webrtc` na Androidzie),
a rdzeń Kotlin ma zero zależności. Tu jest więc interfejs
backendu i reguły komunikatora; backend wstrzykuje aplikacja
(`Session(webRtcBackend = ...)`, w `android/` np. `org.webrtc`,
odpowiednik opcjonalnego aiortc w Pythonie), a do testów jest
`FakeWebRtcBackend`. Bez backendu WebRTC jest niedostępny
z jasnym powodem i nic nie wychodzi. `WebRtc.kt` jest czystym
Kotlinem bez `java.net.http`, więc wchodzi do `android/`
przez `sourceSets` tak jak inne pliki rdzenia.

- Konfiguracja STUN/TURN tylko od użytkownika
  (`WebRtcConfig`/`IceServer`): domyślnie lista serwerów ICE
  jest pusta (tylko kandydaci host/LAN), żaden obcy/publiczny
  serwer STUN nie jest wpisany na sztywno ani używany po
  cichu. Dane TURN (username/credential) nigdy nie trafiają
  do statusu ani `toString`.
- Sygnalizacja SDP/ICE (offer/answer/ice, mapy
  `{type: "webrtc", callId, kind, sdp|candidate}`) tylko do
  znajomego z książki (friend+enabled) i tylko po akceptacji
  połączenia; przed akceptacją i dla obcego blokada i nic
  nie wychodzi, sygnalizacja od obcego jest odrzucana.
  API: `session.webRtc.enable()`, `createOfferAndSend()`,
  `receiveSignal(senderSelector, message)` (offer zwraca
  i wysyła answer), `sendAudioFrame(pcm)`, `close()`,
  `statusText()`.
- Bramka zgody nadawcy: domyślnie wyłączony, jawne włączenie
  przez lokalnego właściciela jest zgodą na ten strumień
  w tym połączeniu; kandydaty ICE backendu wychodzą tylko
  w ramach tego włączenia, `zgoda wylacz` zamyka WebRTC,
  rozłączenie też. Nie ma zdalnej komendy włączenia.
- Zdalne audio dostarcza kanał odbiorcy
  (`VoiceDeliveryRouter`: słuchawki/V2K, wyciszenie przez
  odbiorcę blokuje bez cichego fallbacku). SDP i kandydaci
  ICE mogą zawierać adresy IP: nie trafiają do telemetrii
  ani statusu. Wywołania backendu są synchroniczne,
  w aplikacji wołać poza wątkiem UI.

## Przeportowane

Moduły w `src/main/kotlin/pl/armani/komunikator/core/`:

- `NetworkId.kt` — katalog 41 typów ID, `normalizeNetworkId`,
  `normalizePhoneNumber`, `normalizeSatelliteId`,
  `normalizeIotId`, `networkIdType`, `isPrimaryNetworkId`,
  aliasy `capcode:`/`deveui:`/`ble:`.
- `AddressBook.kt` — `Relation`, `User` (enabled domyślnie
  false, networkId podstawowe, phone alternatywne, dogFlag,
  alertDistanceM), `AddressBook` (requireFriend,
  resolveSelection po id/adresie/numerze, unikalność adresu
  i telefonu, migracja `phone:`, `toMap`/`fromMap` zamiast JSON —
  zero zależności, więc bez parsera JSON).
- `Call.kt`, `Session.kt` — maszyna stanów
  idle/ringing/incoming/active/ended, dzwonienie tylko do
  friend, akceptacja/odrzucenie, timeout, ramki audio dopiero
  po akceptacji (przed nią wyjątek, jak w Node), wiadomości
  tekstowe tylko do znajomych (limit 1000 znaków).
- `Thought.kt`, `Voice.kt` — źródła myśli (typed/file/external
  placeholder), walidacja (niepusty, maks. 1000), kolejka limit
  20 i timeout 120 s przed akceptacją, syntezator głosu nadawcy
  jako interfejs (placeholder/fake, bez prawdziwego Fish/Piper).
- `VoiceDelivery.kt` — kanał odbiorcy słuchawki/V2K jako
  interfejs backendu, wybór kanału, wyciszenie przez odbiorcę
  w każdej chwili, wyłączony kanał blokuje bez cichego
  fallbacku, brak backendu V2K → fallback na słuchawki, bramka
  znajomy + akceptacja + przełącznik.
- `SenderConsent.kt` — bramka zgody nadawcy: jawna komenda =
  jedna transmisja, kanały tła (kolejka/ponowna/telemetria/
  XCAP/sygnalizacja) domyślnie wyłączone, `zgoda wlacz|wylacz`
  w CLI, wyłączenie czyści kolejkę myśli.
- `Xcap.kt`, `XcapHttp.kt` — klient XCAP RFC 4825, transport
  wstrzykiwany (pamięciowy do testów; HTTP przez
  `java.net.http` tylko na JVM, osobny plik), domyślnie
  wyłączony bez konfiguracji, bez transportu i bez zgody
  nadawcy (kanał XCAP), resource-lists
  i pres-rules (allow tylko friend+enabled, serwerowy allow dla
  obcego nie omija książki), ETag/If-Match z błędem 412.
  API synchroniczne (bez coroutines — zero zależności),
  w aplikacji wołać poza wątkiem UI.
- `Telemetry.kt` — telemetria rdzenia z białą listą atrybutów,
  domyślnie wyłączona; rekordy wychodzą tylko przy włączonej
  telemetrii i kanale zgody `telemetria`, bez treści/nazw/IP/ID,
  bez eksportera sieciowego.
- `Chatbot.kt`, `ChatbotHttp.kt` — chatbot jako oznaczony bot
  poza książką (domyślnie wyłączony, tylko `ask()` właściciela
  z tokenem zgody na dokładnie tę treść, historia tylko sesji
  czyszczona przy wyłączeniu, odpowiedź `system_tts`); backend
  jako interfejs + atrapa, HTTP OpenAI-compatible/DeepSeek
  (`DEEPSEEK_API_KEY` z env, `deepseek-chat`) i Ollama tylko
  na JVM w osobnym pliku, bez klucza niedostępny z powodem.
- `Rtt.kt` — RTT (tekst na żywo znak po znaku, wzorzec
  RFC 4103, nie zgodność z operatorem): kanał sesji
  local/peerEnabled, ramki seq insert/backspace/newline/clear,
  bufor kolejności i duplikaty, limity 32/1000/100/100 na s,
  historia tylko sesji; API w `Session.kt`, komendy `rtt ...`.
- `WebRtc.kt` — interfejs WebRTC: konfiguracja ICE tylko od
  użytkownika (domyślnie pusta), sygnalizacja offer/answer/ice
  tylko do znajomego po akceptacji, bramka zgody nadawcy,
  kanał odbiorcy dla zdalnego audio, zamknięcie przy
  `zgoda wylacz`; backend wstrzykiwany + `FakeWebRtcBackend`,
  prawdziwy stos (org.webrtc) poza rdzeniem.
- `Commands.kt`, `Main.kt`, `Transport.kt` — parser komend CLI
  (polskie znaki i bez), CLI demo, transport w pamięci.
- Testy `test/CoreTest.kt` — własny runner bez JUnit:
  katalog ID i formaty, książka i reguła ID, sesja/audio po
  akceptacji, kolejka myśli, kanał V2K/wyciszenie, komendy,
  telemetria biała lista, XCAP pres-rules, bramka zgody
  nadawcy (automatyczna bez zgody zablokowana, jawna przechodzi,
  wyłączenie czyści kolejkę, telemetria/XCAP bez zgody milczą),
  chatbot na atrapie backendu bez sieci (domyślnie wyłączony,
  nie pisze pierwszy, odpowiedź oznaczona, bez klucza
  niedostępny, zgoda blokuje, historia czyszczona, za długi
  tekst, klucz poza statusem/błędami), RTT (znaki na żywo
  przed końcem, blokada przed akceptacją, obcy odrzucony,
  wyłączenie przez odbiorcę i nadawcę, duplikaty/kolejność,
  czyszczenie po rozłączeniu i `zgoda wylacz`, limity tempa/
  linii/historii, telemetria bez treści), WebRTC na fałszywym
  backendzie (brak domyślnych serwerów ICE, blokada przed
  akceptacją/dla obcego/bez zgody, offer/answer/ice, zdalne
  audio kanałem odbiorcy, zamknięcie przy `zgoda wylacz`).

## Tabele tłumaczeń Kotlina

Rdzeń istnieje w czterech językach i tłumaczenia działają
w obie strony między każdą parą — dwanaście kierunków.
Tu jest sześć kierunków z Kotlinem; Py2node/Node2py/Rust2node/
Node2rust są w [`../node/README.md`](../node/README.md),
Py2rust/Rust2py w [`../rust/README.md`](../rust/README.md),
zbiorcza tabela w głównym [`../README.md`](../README.md).

### Tabela Kotlin2py

| Kotlin (`kotlin/.../core/`) | Python |
|---|---|
| `NetworkId.kt: normalizeNetworkId`, katalog 41 typów | `communicator.py: normalize_network_id`, `ID_TYPE_CATALOG` |
| `NetworkId.kt: normalizeSatelliteId` | `sat_telephony.py: normalize_satellite_id` |
| `NetworkId.kt: normalizeIotId` | `iot_catalog.py: normalize_iot_id` |
| `NetworkId.kt: normalizePhoneNumber` | `communicator.py: _normalize_phone` |
| `AddressBook.kt: AddressBook/User/Relation` | `communicator.py: AddressBook/UserProfile/Relation` |
| `Call.kt: CallManager` | `communicator.py: CallManager` |
| `Session.kt: Session` | `communicator.py: Communicator` (rdzeń sesji) |
| `Thought.kt: ThoughtQueue`, źródła myśli | `thought_voice.py: ThoughtVoicePipeline`, `ThoughtSource` |
| `Voice.kt: SenderVoiceProfile` | `voice_clone.py` (interfejs syntezy) |
| `VoiceDelivery.kt` | `voice_delivery.py` (te same nazwy) |
| `Xcap.kt: XcapClient` | `xcap.py: XcapClient` |
| `Telemetry.kt: Telemetry`, biała lista | `telemetry.py: Telemetry`, biała lista |
| `SenderConsent.kt: SenderConsent`, kanały tła, `zgoda wlacz|wylacz` | `sender_consent.py`: ta sama zasada (jawna komenda = jedna transmisja, tło domyślnie wyłączone) |
| `Chatbot.kt: Chatbot/ChatbotBackend`, `ChatbotHttp.kt` (DeepSeek/Ollama, JVM) | `chatbot.py`: bot poza książką, domyślnie wyłączony, token zgody na treść |
| `Rtt.kt: RttChannel/RttFrame`, API RTT w `Session.kt`, `rtt wlacz|wylacz|status`, `rtt <tekst>` | `rtt.py: RttChannel/RttFrame`, ta sama specyfikacja (obie strony, akceptacja, limity, historia sesji) |
| `WebRtc.kt: WebRtcTransport/WebRtcBackend/WebRtcConfig`, `session.webRtc` | `webrtc_transport.py`: interfejs + opcjonalny aiortc, ICE tylko od użytkownika, sygnalizacja po akceptacji |
| `Commands.kt: parseCommand/helpText` | `communicator.py: parse_thought_command/command_help_text` |
| `Transport.kt: InMemoryTransport` | transport w pamięci do testów w Pythonie |
| `test/CoreTest.kt` | `tests/test_*.py` |

### Tabela Py2kotlin (odwrotność Kotlin2py)

Python jest implementacją odniesienia i ma wszystko z rdzenia
Kotlin oraz więcej (kryptografia sieciowa, GUI, ASR, Fish/Piper/
sherpa, Przypał). Rdzeń Pythona wraca do Kotlina moduł w moduł
wg tabeli Kotlin2py czytanej od prawej do lewej; różnice
formatu: książka `toMap`/`fromMap` zamiast JSON, XCAP
synchroniczny z transportem wstrzykiwanym, telemetria bez
eksportera OTLP.

### Tabela Kotlin2rust

| Kotlin (`kotlin/.../core/`) | Rust (`rust/src/`) |
|---|---|
| `AddressBook.kt` | `address_book.rs` |
| `NetworkId.kt` (katalog 41 typów) | `network_id.rs` (katalog 41 typów) |
| `Call.kt` | `call.rs` |
| `Session.kt` | `session.rs` |
| `Thought.kt` | `thought.rs` |
| `Voice.kt` | `voice.rs` |
| `VoiceDelivery.kt` | `voice_delivery.rs` |
| `Xcap.kt: XcapClient` | `xcap.rs: XcapClient` (transport pamięciowy; HTTP bez crates nieprzeportowany) |
| `Telemetry.kt: Telemetry` | `telemetry.rs: Telemetry` |
| `SenderConsent.kt: SenderConsent` | `sender_consent.rs` |
| `Chatbot.kt`, `ChatbotHttp.kt` | `chatbot.rs` (interfejs + fake; HTTP bez crates nieprzeportowany) |
| `Transport.kt` | `transport.rs` |
| `Commands.kt` | `commands.rs` |
| `Main.kt` | `main.rs` |
| `test/CoreTest.kt` | `tests/core.rs`, `tests/parity.rs` |

### Tabela Rust2kotlin (odwrotność Kotlin2rust)

Moduł w moduł wg tabeli Kotlin2rust od prawej do lewej, te same
reguły i formaty kanoniczne ID. Różnice: Kotlin ma dodatkowo
transport HTTP XCAP na JVM (`XcapHttp.kt`), Rust ma go
nieprzeportowanego bez crates; oba rdzenie zero zależności.

### Tabela Kotlin2node

| Kotlin (`kotlin/.../core/`) | Node (`node/src/`) |
|---|---|
| `NetworkId.kt` | `network-id.js` (katalog 41 typów, te same formaty) |
| `AddressBook.kt` | `address-book.js` (`toMap`/`fromMap` zamiast toJSON/fromJSON) |
| `Call.kt` | `call.js` |
| `Session.kt` | `session.js` |
| `Thought.kt` | `thought.js` |
| `Voice.kt` | `voice.js` |
| `VoiceDelivery.kt` | `voice-delivery.js` |
| `Xcap.kt: XcapClient` | `xcap.js: XcapClient` (Kotlin synchroniczny, Node async) |
| `Telemetry.kt` | `telemetry.js` |
| `SenderConsent.kt` | `sender-consent.js` |
| `Chatbot.kt`, `ChatbotHttp.kt` | `chatbot.js` |
| `Transport.kt` | `transport.js` |
| `Commands.kt` | `commands.js` |
| `Main.kt` | `main.js` |
| `test/CoreTest.kt` | `test/core.test.js`, `test/parity.test.js` |

### Tabela Node2kotlin (odwrotność Kotlin2node)

Moduł w moduł wg tabeli Kotlin2node od prawej do lewej.
Różnice: XCAP w Node async (fetch), w Kotlinie synchroniczny
z transportem wstrzykiwanym; książka w Node toJSON/fromJSON,
w Kotlinie toMap/fromMap; telemetria Node ma dodatkowo
opentelemetry.js w GUI (`js/`), rdzeń Kotlina tylko białą listę.

## Nieprzeportowane (jeszcze)

- Kryptografia sieciowa i transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer,
  stealth. Zostawiony interfejs transportu z implementacją
  w pamięci. Szkielet `android/` ma własny UDP/AES-GCM PTT,
  jeszcze niepodłączony pod `Session` rdzenia.
- Audio sprzętowe (mikrofon/głośnik, Opus, VAD) w rdzeniu,
  ASR (Vosk/Moses), HarmoChrono, GUI, parowanie QR.
- Prawdziwa integracja Fish Audio, Piper TTS i sherpa-onnx
  (syntezator jest interfejsem z atrapą), profile głosu
  i nagrywanie próbki, antyspam, eksporter OTLP telemetrii,
  łącze satelitarne i konsola Mindshare dispatch jako takie,
  katalog i obrona IoT poza typami ID, Offline Protocol,
  Przypał (osobny katalog `przypal/` w Pythonie; tu tylko pola
  dogFlag/alertDistanceM w książce). Uprawnienia root są lokalne
  właściciela (bez globalnego administratora); rdzeń Kotlin nie
  ma osobnego modelu root/fakeroot ani zdalnej komendy zgody.
- Tokeny logowania, import
  kontaktów z komunikatorów, CLI z flagami jak w Pythonie;
  demo CLI używa przykładowej książki w kodzie.
- Prawdziwy stos WebRTC (org.webrtc/aiortc) i systemowy RTT
  operatora: rdzeń ma interfejs WebRTC z regułami i własny
  RTT w protokole sesji, bez zgodności z operatorem.
  Rust i Node nie mają jeszcze RTT ani WebRTC.
- Aplikacja `android/`: szkielet z ekranowym przyciskiem PTT
  współdzieli rdzeń przez sourceSets, ale książka w aplikacji,
  dzwonek z akceptacją/odrzuceniem, fizyczny przycisk PTT,
  obsługa audio Bluetooth (dziś tylko uprawnienie) i Opus
  w aplikacji (dziś PCM) są do dokończenia; budowa APK wymaga
  Android Studio/SDK i nie była tu robiona.

## Co przetestowano

- Tutaj, w tym środowisku: kotlinc 2.0.21 + OpenJDK 17
  (przenośne, pobrane do /tmp, bo w systemie nie było Javy ani
  kotlinc), `./run-tests.sh` — testy rdzenia przechodzą
  (490 asercji, w tym bramka zgody nadawcy, chatbot na atrapie
  backendu bez sieci, RTT i WebRTC na fałszywym backendzie),
  `./build.sh` i CLI demo (`ksiazka`
  z linią chatbota poza książką, scenariusz `mysl czesc; odbierz;
  kanal v2k; kanal wycisz; rozlacz`, odmowa dla kontaktu
  `ewa`, `zgoda; mysl czesc; zgoda wylacz; odbierz; rozlacz`,
  `chatbot status; chatbot wlacz` bez klucza = niedostępny
  z powodem, `zadzwon do chatbot` odmowa, `chatbot wlacz`
  z `OLLAMA_MODEL` = ostrzeżenie o lokalnym backendzie).
- Nie przetestowano: budowa APK `android/` (brak Android SDK
  w tym środowisku), Kotlin w Termuxie na G54, prawdziwa
  sieć/audio w rdzeniu (ich tu nie ma), prawdziwy serwer
  IMS/XCAP (tylko transport pamięciowy), transport HTTP XCAP
  na żywym serwerze, prawdziwy DeepSeek/Ollama (chatbot testowany
  na atrapie i wstrzykniętym transporcie HTTP bez sieci),
  wykluczenie `ChatbotHttp.kt` w `android/` (plików `android/`
  tu nie ruszano), prawdziwy backend WebRTC (org.webrtc)
  i połączenie przez prawdziwy serwer STUN/TURN użytkownika,
  RTT z operatorem/systemowym RTT telefonu (to własny
  protokół sesji, wzorzec RFC 4103).

To nie jest kompletny port 1:1 całego Pythona — to rdzeń
z tymi samymi regułami bezpieczeństwa, gotowy do rozbudowy
i do użycia w natywnej aplikacji Android.
