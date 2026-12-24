## 2026-12-24 — GUI: diagnostyka WebRTC i sterowanie audio

- Dodano panel jakości połączenia: RTT, jitter, utrata pakietów, kodek, bitrate, trasa P2P/TURN oraz stany ICE/DTLS. Wartości są pobierane z RTCStats; brak próbki jest pokazywany jako „—”, a bitrate wymaga dwóch odczytów.
- Dodano status torów audio oraz suwaki lokalnego wzmocnienia mikrofonu, głośności odtwarzania i progu VAD. Ustawienia mają ograniczone zakresy i działają lokalnie.
- Odświeżono responsywny wygląd GUI, hierarchię przycisków i dodano menu kontekstowe kontaktu z akcjami połączenia, wiadomości i kopiowania ID.
- Ograniczenia: statystyki szczegółowe są dostępne wyłącznie dla aktywnego transportu aiortc i zależą od danych raportowanych przez przeglądarkowy stos RTC; prawdziwe testy NAT/TURN wymagają skonfigurowanego serwera i dwóch urządzeń.

## 2026-12-24 — Jarvis / WebRTC (testy)

- Dodano testy brzegowe mostu PCM: niepełne ramki, backpressure i odrzucanie najstarszych ramek, izolacja sesji oraz błąd transportu. Zakres i ograniczenia testów opisano w `docs/JARVIS_WEBRTC_TESTS.md`.

# Changelog — Dyskretny komunikator głosowy

[English version](CHANGELOG.en.md)

Pełna historia zmian prototypu od startu projektu 2026-12-12.
Wpisy są ułożone chronologicznie, najnowsze na górze. Zasada
nadrzędna projektu nie zmieniła się od pierwszego dnia: **nikt
nieznajomy nie może mówić do użytkownika** — połączenie jest możliwe
wyłącznie ze znajomym z własnej książki adresowej, wszyscy domyślnie
są wyłączeni (`disabled`), a audio płynie dopiero po akceptacji
połączenia przez odbiorcę.

## 2026-12-23

- **RTT — tekst na żywo znak po znaku** (`rtt.py`,
  `communicator.py`, `gui.py`, rdzenie Rust/Node/Kotlin, Android):
  jak opcja połączeń RTT w telefonie, znaki pojawiają się
  u odbiorcy w trakcie pisania w zaakceptowanym połączeniu ze
  znajomym. Domyślnie wyłączony u obu stron; `rtt wlacz` u obu,
  `rtt wylacz` w każdej chwili zatrzymuje strumień natychmiast,
  `rtt status`, `rtt <tekst>` w terminalu, pole na żywo w GUI
  i w aplikacji Android. Jawne włączenie to zgoda nadawcy na ten
  strumień, nic przed akceptacją ani do obcego, historia tylko
  w sesji, telemetria bez treści (`rtt.frame`). Ramki
  z numerami sekwencji, kolejność i duplikaty obsłużone, limity
  chunk 32 / linia 1000 / tempo 100 znaków/s. Wzorzec RFC 4103,
  własna implementacja w protokole komunikatora, nie zgodność
  z operatorem; chatbot RTT nie dotyczy. Systemowe RTT Androida
  tylko notatka/interfejs, nieprzetestowane.

- **WebRTC poza LAN** (`webrtc_transport.py`, `--transport webrtc`,
  rdzenie Rust/Node/Kotlin): ICE przez NAT, STUN/TURN tylko
  z konfiguracji użytkownika (`--stun-url`, `--turn-url`,
  `COMMUNICATOR_STUN_URL` / `COMMUNICATOR_TURN_URL` itd.), żaden
  obcy serwer domyślnie, sygnalizacja SDP/ICE szyfrowanym
  kanałem sesji tylko do znajomego po akceptacji, bramka zgody
  nadawcy i kanał odbiorcy obowiązują, `zgoda wylacz` zamyka
  transport. Prawdziwy stos w Pythonie to opcjonalny aiortc
  (`requirements-webrtc.txt`); bez niego komunikator działa jak
  dotychczas. Rdzenie mają interfejs z fałszywym backendem,
  prawdziwy stos wymaga zewnętrznej biblioteki i jest oznaczony
  jako niedostępny. Prawdziwy NAT/TURN i rozmowa dwóch urządzeń
  nieprzetestowane bez serwera użytkownika.

- **Android dokończony w kodzie** (`android/`): książka adresowa
  z zapisem lokalnym, dzwonek z akceptacją/odrzuceniem (audio
  dopiero po akceptacji), fizyczny przycisk PTT (klawisz
  głośności, przycisk Bluetooth), audio Bluetooth, Opus przez
  MediaCodec z fallbackiem PCM, pole RTT na żywo, zgoda nadawcy
  i chatbot (bot oznaczony) w UI, instrukcja budowy
  w `android/README.md`. APK debug zbudowane ręcznie bez Gradle (962 KB, podpis
  debug), nieinstalowane ani nietestowane na urządzeniu.
  Lista „Następne kroki” w README jest pusta w kodzie; zostają
  tylko weryfikacje na prawdziwym sprzęcie/serwerach użytkownika.


- **Porządek w dokumentacji: nieaktualne plany usunięte z README**
  (README PL/EN, README rdzeni Rust/Node/Kotlin, `android/README.md`):
  kodek Opus i parowanie QR/X25519 zdjęte z „Następnych kroków”,
  bo są zrobione (Opus domyślny ok. 24 kbit/s z fallbackiem PCM,
  test kompresji pomijany bez opuslib/libopus). Z ograniczeń zniknął
  fałszywy „brak kodeka Opus”. Poza LAN opisane uczciwie: transport
  Tor i sygnalizacja Redis już są, brakuje WebRTC/TURN dla
  bezpośredniego UDP przez NAT. Android opisany jako szkielet
  z ekranowym PTT, Bluetooth tylko jako uprawnienie, PCM zamiast
  Opusa w aplikacji i niezbudowane APK; w planach zostały tylko
  WebRTC/TURN i dokończenie Androida. Tabele tłumaczeń rdzeni
  poprawione: bramka zgody nadawcy i chatbot mają odpowiedniki
  we wszystkich czterech językach, nie „do przeportowania”.

- **Chatbot jako osobny kontakt-bot** (`chatbot.py`,
  `communicator.py`, `gui.py`, rdzenie Rust/Node/Kotlin): opcja
  rozmowy z chatbotem, np. DeepSeek, innym endpointem zgodnym
  z OpenAI albo lokalnym Ollama, jak się komuś nudzi. Bot jest
  wyraźnie oznaczony (`relation="bot"`, „Chatbot (bot, nie
  człowiek)”), nie jest człowiekiem ani znajomym, domyślnie
  wyłączony, włącza go tylko właściciel lokalny (`chatbot wlacz`,
  przycisk GUI), rozmowa tylko jego komendą (`wiadomosc/mysl do
  chatbota <tekst>`, `chatbot <tekst>`), bot nigdy nie dzwoni ani
  nie pisze pierwszy, bez dostępu do książki, lokalizacji i innych
  rozmów. Odpowiedź oznaczona jako chatbot, głos systemowy, nigdy
  sklonowany głos użytkownika; historia tylko w sesji, czyszczona
  przy wyłączeniu/rozłączeniu/`zgoda wylacz`. Bramka zgody nadawcy
  na dokładnie tę wiadomość, telemetria bez treści i bez klucza.
  Klucz API tylko ze zmiennej środowiskowej (`DEEPSEEK_API_KEY`
  itd.), model/endpoint konfigurowalne (`--chatbot-provider`,
  `--chatbot-model`), bez klucza chatbot niedostępny z jasnym
  powodem. Ostrzeżenie wprost: treść do DeepSeek/API idzie do
  zewnętrznego dostawcy, Ollama lokalnie zostaje na urządzeniu.
  Testy z fałszywym backendem, bez sieci; prawdziwe API DeepSeek
  bez klucza użytkownika nieprzetestowane.

- **Bramka zgody nadawcy i właściciel lokalny** (`sender_consent.py`,
  `communicator.py`, `gui.py`, rdzenie Rust/Node/Kotlin): zasada
  symetryczna do zasady odbiorcy — żadna transmisja nie wychodzi od
  użytkownika bez jego zgody. Jawna komenda (`zadzwon`, `mysl`,
  `powiedz`, `wiadomosc`, `odbierz`, `rozlacz`, PTT) jest zgodą na tę
  jedną transmisję, wiązaną z rodzajem, odbiorcą i treścią; wszystko
  automatyczne/w tle (retransmisja, kolejka myśli ze źródła w tle,
  ponowna wysyłka, prezencja/heartbeat, telemetria, XCAP, lokalizacja
  Przypała, Mindshare, hostowane ASR) wymaga osobnego świadomego
  włączenia, domyślnie wyłączone. Komendy `zgoda wlacz|wylacz|status`
  (też GUI), `--zgoda-automatyczna` na start; `zgoda wylacz` czyści
  kolejkę myśli i ramek, gasi PTT i unieważnia tokeny, ponowne
  włączenie niczego nie odsyła po cichu. Ta sama bramka w Rust, Node
  i Kotlin z testami. Jednocześnie doprecyzowany model uprawnień:
  właściciel/root jest zawsze lokalny — każdy użytkownik u siebie jest
  tym „Armanim” z prawdziwym `ROOT_PERMISSION` tylko we własnym
  systemie, nie ma globalnego administratora ani zdalnej zgody, cudzy
  wpis z `ROOT_PERMISSION` nie daje władzy, `FAKEROOT_PERMISSION` to
  historyczna nazwa mapowana na root właściciela lokalnego.

- **Kotlin jako czwarty język rdzenia i tłumaczenia
  Kotlin2py/Kotlin2rust/Kotlin2node oraz odwrotnie**
  (`kotlin/`, `android/`, README): czysty Kotlin/JVM, zero
  zależności, bez Gradle (kompilacja `kotlinc`, testy własnym
  runnerem bez JUnit) — książka friend+enabled, reguła ID
  z katalogiem 41 typów i tą samą walidacją, sesja z audio po
  akceptacji, przepływ myśli z kolejką, kanał V2K/słuchawki
  wyłączalny przez odbiorcę, wiadomości tekstowe, klient XCAP
  (transport wstrzykiwany, synchroniczny; HTTP tylko na JVM
  w `XcapHttp.kt`), telemetria z białą listą domyślnie
  wyłączona, komendy CLI demo. Po co: natywna aplikacja
  Android bez Termuxa — rdzeń współdzielony z `android/`
  przez `sourceSets` (bez `Main.kt` i `XcapHttp.kt`), szkielet
  PTT korzysta z książki i sesji rdzenia. Tabele dwunastu
  kierunków tłumaczeń między Python, Rust, Node i Kotlin:
  sześć z Kotlinem w `kotlin/README.md`, zbiorcza w głównym
  README. CI GitHub/GitLab dostały job Kotlina. Poza rdzeniem
  dalej nieprzeportowane: kryptografia sieciowa, transport
  UDP/Tor/Redis, GUI, ASR, prawdziwe Fish/Piper/sherpa,
  audio/Opus, Przypał, eksporter OTLP. Budowa APK
  nieprzetestowana (brak Android SDK w środowisku budowy).

- **Backend binarny Pipera pod Androida/Termuxa:
  sherpa-onnx** (`piper_tts.py`, `scripts/piper-android.py`,
  flagi `--piper-backend` w `communicator.py` i `gui.py`):
  oryginalna binarka piper nie istnieje pod Androida
  (brak koła piper-tts, binarka glibc nie ruszy), więc
  modelem sklonowanego głosu offline syntetyzuje gotowa
  binarka `sherpa-onnx-offline-tts` z pakietu
  `sherpa-onnx-v1.13.8-android-aarch64-termux-static`
  (k2-fsa, Apache-2.0; v1.x celowo, bo v2.x usunął
  espeak-ng potrzebny modelowi Pipera). Instalator
  pobiera pakiet i `espeak-ng-data` z oficjalnych wydań
  do katalogu użytkownika poza repo, przygotowuje kopię
  prywatnego modelu (metadane sherpa w kopii
  `.sherpa.onnx` + `tokens.txt` z `.onnx.json`, oryginał
  bez zmian, model nigdy w repo/paczkach), testuje
  syntezę do WAV i wypisuje zmienne środowiskowe;
  `--dry-run` nic nie pobiera. Backend `auto` sam bierze
  sherpa-onnx, gdy nie ma binarki piper; kolejność
  syntezy, reguły friend+akceptacja i telemetria bez
  treści bez zmian. Testy z fałszywą binarką sherpa;
  prawdziwa binarka na G54 nieprzetestowana.

- **Odwrotności tłumaczeń Node2py, Node2rust, Py2rust i Rust2py
  oraz parzystość rdzenia** (`node/`, `rust/`, README):
  audyt rdzenia w trzech językach i uzupełnienie braków —
  katalog typów ID kompletny 41 typów w Node i Rust (dopisane
  satelitarne satphone/iridium/globalstar/inmarsat/thuraya/
  isn/esn/meid i IoT właściciela mqtt/coap/rtsp/onvif/modbus/
  bacnet/upnp/telnet z tą samą walidacją co Python), klient
  XCAP w Rust (`rust/src/xcap.rs`, transport pamięciowy,
  pres-rules na friend+enabled; HTTP bez crates
  nieprzeportowany), telemetria z białą listą w rdzeniu Node
  (`node/src/telemetry.js`) i Rust (`rust/src/telemetry.rs`),
  domyślnie wyłączona, bez treści/nazw/IP/ID. Tabele sześciu
  kierunków tłumaczeń: Py2node, Node2py, Rust2node, Node2rust
  w `node/README.md`, Py2rust i Rust2py w `rust/README.md`,
  zbiorcza tabela w głównym README. Poza rdzeniem dalej
  nieprzeportowane do Node/Rust: kryptografia sieciowa,
  transport UDP/Tor/Redis, GUI, ASR, prawdziwe Fish/Piper,
  audio/Opus, Przypał, eksporter OTLP. Testy: Node 51,
  Rust 52 (`cargo test --offline`), Python i Przypał bez zmian.

- **Node.js, reguła ID użytkownika, katalog typów ID i XCAP**
  (`node/`, `communicator.py`, `xcap.py`, `rust/`): podstawowym
  ID identyfikacji użytkownika jest adres sieciowy (MAC itd.),
  jak kiedyś na pagerach bez numeru telefonu — konto i wpis
  w książce działają bez telefonu. Numer telefonu zawsze
  alternatywnie jako ID: własny (`id telefon +48...`) i wpisany
  przy kontakcie w książce innego użytkownika
  (`dodaj telefon <id> <numer>`, `--set-phone`), normalizacja
  E.164, unikalność w książce, rozpoznawanie po numerze jak po
  adresie, ale sam numer nie daje połączenia obcemu
  (friend+enabled i akceptacja bez zmian), numer nigdy nie jest
  wymagany, nie zastępuje adresu sieciowego i nie trafia do
  telemetrii; stare książki z `network_id` phone:/msisdn:
  migrują numer do pola telefonu. Katalog typów ID z walidacją
  formatu każdego (`--list-id-types`, 41 typów w Pythonie):
  pager capcode/RIC POCSAG, flex, twotone, aprs, meshtastic,
  lora DevEUI, bluetooth, zigbee/thread EUI-64, nfc, rfid EPC,
  radiowe sip/p25/mdc1200/fleetsync/nxdn/dmr, komórkowe
  i satelitarne, IoT właściciela oraz xcap; kontakt po capcode
  działa jak po MAC. Rdzeń komunikatora w Node.js w katalogu
  `node/` (zero zależności, Node >= 18, `node --test`): książka,
  reguła i katalog ID, sesja z audio po akceptacji, myśli,
  kanał V2K/słuchawki, komendy CLI; tabele tłumaczeń Py2node
  i Rust2node oraz lista przeportowane/nieprzeportowane
  w `node/README.md`. Ta sama reguła i katalog ID w rdzeniu
  Rust (`rust/src/network_id.rs`). XCAP (RFC 4825): klient
  w Pythonie (`xcap.py`) i Node (`node/src/xcap.js`),
  resource-lists i pres-rules mapowane na friend+enabled,
  transport pamięciowy i HTTP bez nowych zależności, domyślnie
  wyłączone, serwer tylko wskazany przez użytkownika, brak
  synchronizacji w tle; prawdziwy serwer IMS/XCAP
  nieprzetestowany, w Rust tylko typ ID `xcap:`. CI GitHub
  i GitLab uruchamia też `node --test`. Testy:
  `tests/test_user_id.py`, `tests/test_xcap.py`,
  `node/test/`, `rust/tests/core.rs`.

- **Piper TTS z modelem sklonowanego głosu** (`piper_tts.py`,
  `requirements-piper.txt`): lokalny backend syntezy myśli
  i `powiedz`, w którym modelem Pipera (`.onnx` + `.onnx.json`)
  jest sklonowany głos nadawcy z własnej próbki/nagrań za zgodą.
  Kolejność w trybie `auto`: Piper-klon (offline, prywatnie,
  bez chmury) -> Fish Audio -> TTS systemowy -> tekst;
  `--tts piper|system|auto` (też `COMMUNICATOR_TTS`), ścieżki
  `--piper-bin`/`--piper-model` albo
  `COMMUNICATOR_PIPER_BIN`/`COMMUNICATOR_PIPER_MODEL`.
  Model głosu jest prywatny: nigdy w repo, zipie ani paczkach
  (`.gitignore`: `*.onnx`, `*.onnx.json`, `voice_models/`),
  model innego użytkownika nie jest pobierany ani używany,
  kod nic nie ściąga z sieci. Bez binarki/modelu backend jest
  niedostępny i tor działa jak dotychczas; błąd/timeout
  Pipera kończy się fallbackiem. Telemetria: tryb
  `piper_cloned_voice`, bez treści. Uczciwie: kod przyjmuje
  gotowy model i syntetyzuje nim lokalnie; trening modelu
  (piper-train, własne nagrania z transkrypcjami, poza
  telefonem) nie dzieje się w tym kodzie i nie jest jedną
  próbką 20 s jak Fish Audio. Gotowy polski model z katalogu
  (`rhasspy/piper-voices`) tylko do testów toru, nie jest
  sklonowanym głosem. Testy: `tests/test_piper_tts.py`
  (fałszywa binarka i atrapa modelu, bez sieci).

- **Telemetria OpenTelemetry w Pythonie i JS** (`telemetry.py`,
  `js/telemetry.js`, `requirements-telemetry.txt`,
  `js/package.json`): opcjonalna instrumentacja
  opentelemetry-api/sdk i opentelemetry.js, domyślnie wyłączona,
  włączana świadomie (`--telemetry` /
  `COMMUNICATOR_TELEMETRY=1`, strona GUI `?telemetry=1`).
  Eksporter domyślnie konsolowy (lokalny, bez sieci); OTLP tylko
  na endpoint podany przez użytkownika. Spany i licznik
  `communicator.events`: dzwonienie, akceptacja/odrzucenie,
  rozłączenie, myśl od kolejki do dostarczenia, synteza głosu,
  kanał sluchawki/v2k/wyciszony, wiadomość tekstowa. Prywatność
  bezwzględnie: bez treści myśli i wiadomości, próbek głosu,
  nazw kontaktów, adresów IP i identyfikatorów urządzeń —
  biała lista atrybutów odrzuca wszystko inne. Bez pakietów
  komunikator działa jak dotychczas. Testy:
  `tests/test_telemetry.py`.

- **Myśli jako tekst i kanał głosu odbiorcy V2K/słuchawki**
  (`thought_voice.py`, `voice_delivery.py`): przepływ „użytkownik
  coś myśli → komunikator odbiera myśli w formie tekstowej → w TTS
  podłożony sklonowany profil głosu nadawcy → komunikacja
  z użytkownikiem, który odbierze połączenie”, a komunikacja
  z innym użytkownikiem też w sposób V2K lub podobnie działającym
  systemie. Źródło myśli to interfejs (`ThoughtSource`): wpisywane
  ręcznie (komenda `mysl <tekst>`, też `thought`, terminal i GUI),
  z pliku (`FileThoughtSource`) i miejsce na przyszłe zewnętrzne
  źródło, np. BCI (`ExternalThoughtSource`). Myśl idzie tylko do
  friend+enabled, bez połączenia sama inicjuje dzwonienie i czeka
  w kolejce (limit 20, timeout 120 s) na akceptację odbiorcy;
  przed akceptacją żadne audio, odrzucenie/rozłączenie/timeout
  czyszczą kolejkę. Po akceptacji synteza lokalnie u nadawcy jego
  domyślnym głosem (Fish Audio, próbka nie leci do odbiorcy),
  fallback TTS systemowy i tekst. Kanał odbiorcy
  (`VoiceDeliveryChannel`): `v2k` albo słuchawki/głośnik, wybór
  `--voice-delivery` (domyślnie słuchawki) i komendą
  `kanal sluchawki|v2k`, odbiorca wyłącza/wycisza w każdej chwili
  (`kanal wycisz`), wyłączony kanał blokuje dostarczenie. Uczciwie:
  prototyp nie czyta myśli i nie zawiera prawdziwego nadajnika
  V2K — to interfejsy pod przyszłe backendy, dziś działa tekst ze
  źródła i odtwarzanie audio; bez backendu V2K głos wraca na
  słuchawki. Testy: `tests/test_thought_voice.py` (fałszywe źródło,
  syntezator i backend, bez sieci).

- **Port Rust w osobnym katalogu `rust/`**: rdzeń komunikatora
  przeportowany z Pythona (książka adresowa friend+enabled,
  maszyna stanów sesji, wiadomości tekstowe tylko do znajomych,
  przepływ myśli z głosem nadawcy i kanałem V2K/słuchawki
  wyłączalnym przez odbiorcę, komendy CLI), tylko biblioteka
  standardowa, `cargo test` w CI GitHuba i GitLaba. Kryptografia
  sieciowa (AES-GCM, X25519), transport, audio sprzętowe, GUI
  i Android nie są jeszcze przeportowane — zakres i ograniczenia
  w [`rust/README.md`](rust/README.md).

## 2026-12-22

- **Przypał dołączony do repo komunikatora** jako katalog `przypal/`
  (powiadomienia o zbliżaniu się oznaczonych flagą psów użytkowników
  z książki adresowej: szczekanie z kierunku nadchodzącej osoby,
  coraz głośniej od dystansu powiadomienia do 0 m, słyszalne także
  w trybie „nie przeszkadzać”, wyciszalne w każdej chwili).
  Dokumentacja Przypała: [`przypal/README.md`](przypal/README.md).
  Lokalne kopie obu projektów nie mają commitów, więc pliki zostały
  skopiowane bez historii gita Przypała; prywatna konfiguracja
  (`config.json`, `*.local.json`) nie wchodzi do repo. Nagranie
  `przypal/barking_dogs_real.wav` ma wyjątek w `.gitignore`
  (rootowe `*.wav` chroni próbki głosu), a CI GitHuba i GitLaba
  uruchamia też testy Przypała.

## 2026-12-21

- Commit Armaniego „symulator przypala” na jego telefonie (Termux).
  Treści tego commita nie ma w lokalnej kopii repozytorium, więc
  szczegóły zmiany nie są tu opisane.
- Dokumentacja: dodano ten changelog (`CHANGELOG.md`) wraz z wersją
  angielską (`CHANGELOG.en.md`) oraz angielską wersję README
  (`README.en.md`), z linkami PL ↔ EN na górze każdej pary plików.

## 2026-12-18

- **GUI na telefon** (`gui.py`): lokalny serwer HTTP tylko ze stdlib,
  strona na `http://127.0.0.1:8765` zoptymalizowana pod telefon
  (Termux + przeglądarka). Lista książki adresowej z relacjami
  i flagami psów, przyciski Połącz / Odbierz / Odrzuć / Rozłącz /
  DND / PTT oraz pole komendy działające przez ten sam parser co
  terminal. Opcja `--user <friend>` tworzy sesję od razu, żeby można
  było odbierać połączenia przychodzące. Zasady bez zmian: łączyć się
  może tylko friend+enabled, audio dopiero po akceptacji, PTT
  zablokowane przed akceptacją. Ograniczenia: realne audio dwóch
  urządzeń i uruchomienie na Moto G54 w Termuxie są nietestowane;
  dzwonek przychodzący to tylko status na stronie (bez dźwięku
  dzwonka i zapowiedzi głosowej); Tor i Redis nie są wystawione
  w GUI; bez `sounddevice` GUI działa bez dźwięku i mówi o tym
  wprost w statusie.
- **Ikona aplikacji**: kremowa słuchawka telefoniczna na ciemnej
  zieleni (`assets/icon.png`), podpięta jako favicon GUI
  (`/icon.png`) oraz ikony launchera Androida (mipmap, wpis
  w manifeście).
- **Szyfrowane wiadomości tekstowe**: pakiety `text` / `text_ack`
  w tym samym kanale AES-256-GCM. Wiadomość nie wymaga połączenia
  głosowego i go nie otwiera; pisać może tylko friend+enabled,
  pakiety od obcych są odrzucane. Potwierdzenie dostarczenia zmienia
  status z `wyslana` na `dostarczona`. Komendy `wiadomosc <tekst>`
  i `napisz <tekst>` (ewentualnie `wiadomosc do bakita <tekst>`);
  `powiedz <tekst>` nadal znaczy tekst mówiony podczas
  zaakceptowanego połączenia. Limit 1000 znaków, duplikaty po
  `msg_id` odrzucane, antyspam działa jak przy `powiedz`. W GUI
  przycisk 💬 Napisz przy znajomym i historia tylko w pamięci sesji
  (nic nie zapisuje się na dysk, nie ma skrzynki offline — druga
  strona musi mieć uruchomioną sesję z wybranym nadawcą). Dwa
  prawdziwe telefony są nietestowane; testy przekazują prawdziwe
  zaszyfrowane pakiety bezpośrednio między sesjami.
- **`.gitlab-ci.yml`**: pipeline GitLaba uruchamia ten sam zestaw
  testów co GitHub Actions (`python -m unittest discover -s tests -v`
  na Pythonie 3.12, zależność tylko `cryptography`).
- Publikacja z Termuxa Armaniego na GitHub i GitLab do commita
  `dbc05ea` „wiadomosci” (wcześniej tego dnia m.in. `b723a90`,
  `b147327` z `.gitlab-ci.yml` i `10b738d` „icon”).

## 2026-12-14

- **Identyfikatory komórkowe jako `network_id`**: obok adresu MAC,
  stałego IP i numeru telefonu (`phone:+48...`) doszły prefiksy
  `imsi:` (14–15 cyfr), `iccid:` (19–20 cyfr, suma Luhn), `imei:`
  (15 cyfr, suma Luhn) i `msisdn:+48...` (format E.164). Same cyfry
  bez prefiksu są odrzucane jako niejednoznaczne. To wrażliwe
  identyfikatory — należą tylko do własnej książki adresowej.
- **Maskowanie adresu `--stealth`**: prawdziwy `network_id` nie
  wychodzi w pakietach; zamiast niego idzie pseudonim wyliczony
  przez HMAC z hasła pary, id nadawcy i epoki godzinowej (rotacja co
  godzinę, odbiorca przyjmuje epokę bieżącą ±1). Losowy zamaskowany
  MAC niewynikający z hasła pary jest odrzucany — maskowanie nie
  osłabia kontroli adresu. Domyślnie stealth jest wyłączony
  i pakiet z niezgodnym adresem jest odrzucany.
- **Flaga psa Przypała w książce adresowej**: dowolnego użytkownika
  własnej książki można oznaczyć flagą psów (`dog_flag`,
  `alert_distance_m` domyślnie 250 m, `alert_sound="barking_dogs"`),
  niezależnie od relacji. Komendy trybu książki `oznacz <id> [dystans]`
  / `odznacz <id>`, CLI `--oznacz` / `--odznacz` / `--alert-distance`,
  `--list-users` pokazuje 🐕. Oznaczenie nie zmienia reguły
  połączenia (dalej tylko znajomy) i żyje tylko we własnej książce.
- **Offline Protocol 0.35** (`offline_heartbeat.py`): heartbeat
  lokalizacji wysyłany raz po żywym łączu Bluetooth LE / Wi-Fi
  Direct — bez outboxa, ponawiania i relaya; bez żywego łącza wysyłka
  po prostu się nie udaje. Pozycję udostępnia tylko sam użytkownik,
  za zgodą i tylko znajomemu; odbiorca nie zapisuje pozycji
  i od razu ocenia alert Przypała (psy od dystansu powiadomienia
  do 0 m, głośniej przy zbliżaniu, panorama stereo, wyciszenie
  zawsze, DND tylko ścisza). Prawdziwy backend BLE / Wi-Fi Direct
  jest jeszcze do wstrzyknięcia na urządzeniu.
- **livekit-plugins-moses 0.2.0** (`moses_stt.py`): rozpoznawanie
  mowy po polsku jako silnik ASR do wyboru (`--asr-engine moses`,
  `language="pl"`, krótkie wypowiedzi dekodowane ponownie po
  polsku). Rozpoznany tekst idzie do tego samego parsera komend co
  wpisywany. To usługa hostowana — wymaga pakietu, klucza
  `MOSES_API_KEY` i sieci; domyślnym ASR pozostaje offline'owy Vosk.
- **HarmoChrono** (`harmochrono_isolator.py`): `--voice-isolator` —
  lokalna izolacja głosu (ONNX, CPU, bez chmury) przed STT, VAD
  i nadawaniem PTT; bez pakietu dźwięk przechodzi bez zmian
  z komunikatem. Izolator nie uwierzytelnia mówcy — weryfikacja
  profilu głosu nadal jest potrzebna.
- **Telefonia satelitarna** (`sat_telephony.py`): sieci Iridium
  (+8816/+8817), Globalstar (+8818/+8819), Inmarsat (+870)
  i Thuraya (+88216) z wykrywaniem zakresu numeru; identyfikatory
  `satphone:`, `iridium:`, `globalstar:`, `inmarsat:`, `thuraya:`,
  `isn:`, `esn:` (8 znaków hex), `meid:` (14 znaków hex) jako
  `network_id` (numer z innej sieci jest odrzucany). `SatelliteLink`
  jako żywe łącze heartbeata Offline Protocol 0.35: jedna próba,
  bez kolejki, backend modemu wstrzykiwany z zewnątrz; prawdziwy
  modem satelitarny nietestowany.
- **Mindshare dispatch** (`mindshare_dispatch.py`): konsola
  dyspozytorska offline w stylu CSS-Mindshare — kanały
  Select/Unselect/Mute, PTT globalny (simulcast) i per linia,
  Cross-Patch, tony alarmowe, dekodowanie ANI (MDC1200, Fleetsync,
  P25, NXDN, DMR) z Emergency tylko od znajomych, Instant Recall
  60 s, voter. Nowe typy `network_id`: `sip:`, `p25:`, `mdc1200:`,
  `fleetsync:`, `nxdn:`, `dmr:`. Prawdziwy sprzęt radiowy / P25 /
  centrala SIP jest jeszcze do wstrzyknięcia jako backend.
- **Katalog IoT** (`iot_catalog.py`): 14 typów urządzeń i 26
  protokołów z portami i flagami szyfrowania, identyfikatory
  własnych urządzeń jako `network_id` (`mqtt:`, `coap:`, `rtsp:`,
  `onvif:`, `modbus:`, `bacnet:`, `upnp:`, `telnet:`; poświadczenia
  w identyfikatorze odrzucane). Katalog służy wyłącznie nazywaniu
  własnych urządzeń — bez skanowania cudzych; wpisanie urządzenia
  nie daje prawa połączenia. Żadne prawdziwe urządzenie IoT nie
  było testowane.
- **Obrona własnych urządzeń IoT** (`iot_defense.py`): wyłącznie
  obronnie, na własny sprzęt — ocena siły własnego hasła (hasło nie
  jest wysyłane ani zapisywane, wykrywanie typowych słabych haseł
  domyślnych), audyt portów TCP jednego własnego urządzenia (bez
  prób logowania, zakresy adresów odrzucane), 10-punktowa checklista
  zabezpieczeń oraz CLI do Termuxa: `--siec` (autotest NAT/CGNAT/
  DNS/internetu/publicznego IP), `--checklista`, `--haslo`,
  `--audyt`. Audyt na prawdziwym urządzeniu w sieci Armaniego
  nietestowany; porty UDP poza zakresem.
- **Import kontaktów**: pole `source` (phone / messenger / whatsapp /
  signal / telegram) i import z pliku eksportu, np.
  `--import-contacts plik.vcf --source whatsapp`. Zaimportowane
  osoby wchodzą bez prawa połączenia, duplikaty są pomijane.
- Notatka o **phoonnx** w README (alfa 13.4.1a1, offline'owy
  kandydat na zamiennik Fish Audio) — niepodpięty pod komunikator,
  zasady zgody bez zmian.

## 2026-12-13

- **Transport Tor** (`tor_transport.py`, `--transport tor`): pakiety
  kontrolne i audio idą połączeniem TCP przez lokalny proxy SOCKS5
  Tora (`127.0.0.1:9050`) do adresu `.onion` znajomego z książki;
  brak adresu `.onion` kończy się błędem zamiast wysyłki bezpośredniej.
  Odbiór nasłuchuje na lokalnym porcie TCP, na który wskazuje usługa
  onion; weryfikacja znajomego, deszyfrowanie, dzwonek i akceptacja
  działają tak samo. Prawdziwe użycie wymaga Tora po obu stronach.
  Notatka w README: biblioteka Stem jest w większości bez opieki
  i ma być traktowana jako zależność do wymiany; obecny transport
  jej nie używa.
- **Sygnalizacja Redis** (`redis_signaling.py`, `--redis-url`):
  presence z TTL (heartbeat co 10 s), skrzynka zaproszeń offline na
  Streamach z potwierdzeniem ACK, dzwonienie tylko od wybranego
  znajomego z książki, audio dalej dopiero po akceptacji; gdy Redis
  jest niedostępny, sesja działa dalej bez sygnalizacji. Testowane
  na odpowiedniku in-memory — prawdziwy serwer Redis nietestowany.
  Prawdziwe użycie wymaga własnego Redisa i `pip install redis` po
  obu stronach; akceptacja wraca przez UDP / transport-tor.

## 2026-12-12 — start projektu

- **Prototyp PTT w Pythonie** (`communicator.py`): push-to-talk przez
  UDP, szyfrowanie AES-256-GCM (losowy nonce, nagłówek jako AAD),
  jitter buffer, ochrona przed replayem (duplikaty i stare pakiety
  odrzucane), opcjonalny VAD (domyślny próg `--vad-threshold 600.0`,
  `0` wyłącza). Dźwięk PCM16 16 kHz mono; prototyp przeznaczony do
  sieci lokalnej, bez przechodzenia przez NAT. Żywe audio między
  dwoma komputerami nie było testowane w środowisku budowy.
- **Książka adresowa friend-only**: połączenie wyłącznie
  z użytkownikiem `relation="friend"` i `enabled=true` we własnej
  książce; kontakty, zablokowani i nieznajomi są odrzucani
  wychodząco, a ich pakiety odrzucane przychodząco. Swobodne
  zarządzanie książką z CLI (`--add-user`, `--remove-user`,
  `--set-relation`, `--list-users`, tworzenie nowej książki);
  właściciela książki nie da się usunąć ani dodać jako kontaktu.
  Przykładowa książka: `address_book.example.json`; prawdziwa
  książka jest gitignorowana i poza paczkami.
- **Stany połączenia i dzwonek**: wszyscy domyślnie `disabled`
  (mikrofon wyłączony, brak audio); każdy może inicjować i kończyć
  połączenie; połączenie przychodzące dzwoni dzwonkiem także
  w trybie „nie przeszkadzać” (ciszej i rzadziej), z krótką
  zapowiedzią kto dzwoni (nazwa wyłącznie z lokalnej książki, TTS
  systemowy, `--no-voice-announcement` wyłącza). Odbiorca wybiera
  akceptację albo odrzucenie przed jakimkolwiek audio; 30 s
  dzwonienia bez odpowiedzi wraca do `disabled`.
- **Komendy i aliasy**: `polacz2user` (połącz), `odbierz`, `odrzuć`,
  `rozlacz`, `dnd`, `nadaj` (PTT), `koniec` oraz warianty (`polacz`,
  `zadzwon`, `akceptuj`, `nie przeszkadzac`, `cisza`, `mow`, `ptt`),
  niewrażliwe na wielkość liter, polskie znaki i spacje. Tryb
  książki komendą `ksiazka` (`polacz`, `dodaj`, `usun`,
  `dodaj adres`, wyjście `wyjdz`); dzwonienie po nazwie, np.
  `zadzwon do bakita`, tylko do znajomych. `powiedz <tekst>` —
  tekst mówiony do rozmówcy przez TTS systemowy albo własny głos
  domyślny. Program nie czyta myśli i nie wyłącza głosów słyszanych
  poza nim — komendy wpisuje się w terminalu albo wypowiada do
  mikrofonu (ASR).
- **Definicje zbiorcze `all` / `noone`**: `all` = wszyscy aktywni
  znajomi (kontakty i zablokowani pomijani), `noone` = pusty zbiór.
  `polacz all` dzwoni kolejno do każdego znajomego, przechodząc
  dalej po odrzuceniu/zajętości/braku odpowiedzi/zakończeniu;
  `rozlacz` przerywa kolejkę. `all` i `noone` to zarezerwowane
  identyfikatory.
- **Uprawnienia ROOT / FAKEROOT**: Armani ma prawdziwe
  `ROOT_PERMISSION` (+ `WRITE_EXTERNAL_STORAGE`); każdy inny
  użytkownik jest rootem tylko we własnym systemie
  (`FAKEROOT_PERMISSION` + `WRITE_EXTERNAL_STORAGE`, ma je właściciel
  książki u siebie), a wpis w cudzej książce nie niesie ani roota,
  ani fakeroota. Nie ma przekazywania administracji i nikt nie może
  ingerować w cudzy system ani książkę — protokół nie przyjmuje
  zdalnych komend ustawień.
- **`network_id`**: unikalny adres sieciowy użytkownika w
  uwierzytelnionym nagłówku pakietu, sprawdzany względem książki
  (adres MAC chipa, stały IP, numer telefonu; identyfikatory
  komórkowe, satelitarne, radiowe i IoT doszły 2026-12-14).
  Połączenie wymaga adresu sieciowego po obu stronach.
- **Profile głosu** (`voice_profiles.py`): niezmienny domyślny profil
  głosu każdego użytkownika (np. `Adam.voice`), zapisywany wyłącznie
  z próbki nagranej/przekazanej przez samego użytkownika za jego
  zgodą, do identyfikacji mówcy wypowiadającego komendy. Profil to
  nie klonowanie głosu ani silne uwierzytelnianie biometryczne;
  nadpisanie wymaga świadomej flagi `--replace-voice-profile`.
- **Domyślny głos Fish Audio** (`voice_clone.py`, model
  `s3-pro-free`, klucz w `FISH_API_KEY`): komenda
  `nagraj probke glosu` jednorazowo nagrywa własną próbkę
  użytkownika na jego urządzeniu jako niezmienny głos domyślny
  (drugie nagranie odrzucane). Próbki nigdy nie są pobierane od
  innych użytkowników ani wysyłane do rozmówcy; nadawca syntezuje
  `powiedz` własnym głosem lokalnie i wysyła zaszyfrowane audio PCM,
  a bez próbki/klucza działa tekst + TTS systemowy. Próbki
  (`voice_samples/`) i profile (`voice_profiles/`) są gitignorowane
  i poza paczkami.
- **Kodek Opus** (`opus_codec.py`): domyślnie `--codec opus`
  (ramka 640 B PCM → ok. 46 B, ~24 kbit/s zamiast ~256 kbit/s),
  `--codec pcm` wraca do PCM; bez `opuslib`/libopus automatyczny
  fallback do PCM.
- **Rozpoznawanie komend Vosk** (`speech_commands.py`, `--asr`):
  offline'owe rozpoznawanie mowy po polsku (wymaga pakietu `vosk`
  i polskiego modelu), rozpoznany tekst idzie do tego samego parsera
  co komendy wpisywane, a głos mówcy jest weryfikowany względem
  profilu domyślnego właściciela przed wykonaniem.
- **Parowanie QR / X25519** (`pairing.py`): `--pairing-code` pokazuje
  własny kod QR (terminalowy, jeśli jest pakiet `qrcode`), `--pair KOD`
  dodaje znajomego i wylicza wspólny sekret pary zamiast ręcznego
  hasła. Klucz prywatny (`pairing_key.json`) poza gitem i paczką.
- **Szkielet Androida** (`android/`): przycisk PTT, UDP, AES-256-GCM,
  ten sam protokół, pod Moto G54. Książka adresowa,
  dzwonienie/akceptacja, Opus i Bluetooth pozostają do dokończenia;
  żaden APK nie został skompilowany (brak Android SDK w środowisku
  budowy).
- **Antyspam**: to samo słowo 3 razy w ciągu 3 minut (z `powiedz`
  albo słów przekazanych przez `feed_spoken_words()`) kickuje
  rozmówcę i odrzuca jego zaproszenia (busy, bez dzwonka) przez
  3 minuty; własny spam blokowany przed wysłaniem. Ustawienia:
  `--spam-limit` (domyślnie 3, `0` wyłącza), `--spam-window-seconds`,
  `--spam-kick-seconds`. Frazy obserwowane z wildcardami:
  `dokładnie`, `skurwysyn`, `*paweł*`, `*nie ma pieniędzy*`,
  `*nie wierzę*`, `przypał*`, `*dziwk*`.
- **Logowanie tokenem**: losowy token logowania (przechowywany tylko
  jego hash, pokazywany raz) z auto-login (`--generate-token`,
  `--login`, `--auto-login`; plik sesji gitignorowany).
- **Repozytorium i CI**: projekt przygotowany pod Git (branch
  `main`), GitHub Actions (`.github/workflows/testy.yml`) uruchamia
  testy przy pushu i pull requeście; `.gitignore` chroni prawdziwą
  książkę adresową, profile i próbki głosu, klucz parowania i plik
  sesji. Repo publiczne na GitHubie (`ArmaniJRK/dyskretny-komunikator`)
  i na GitLabie w prywatnej grupie `c4hwdp-group`.

## Stan i uczciwe ograniczenia

- Realne audio dwóch urządzeń, GUI na G54 w Termuxie, wiadomości
  między dwoma prawdziwymi telefonami, prawdziwy Redis, prawdziwy
  Tor po obu stronach, backendy BLE / Wi-Fi Direct, modem
  satelitarny, sprzęt radiowy/P25/SIP i audyt prawdziwego urządzenia
  IoT pozostają nietestowane albo wymagają wstrzykniętego backendu,
  tak jak zaznaczono przy poszczególnych wpisach.
- Android to szkielet bez skompilowanego APK.
- Brak przechodzenia przez NAT (brak STUN/TURN); tożsamość nadawcy
  potwierdza znajomość hasła pary (brak forward secrecy), dlatego
  zalecane jest osobne `passphrase_env` dla każdej pary; metadane
  (adresy IP, czasy i rozmiary pakietów) są widoczne dla sieci.
