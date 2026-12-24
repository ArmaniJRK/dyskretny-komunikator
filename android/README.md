# Komunikator na Androida

Wersja mobilna dyskretnego komunikatora: książka adresowa, dzwonek
z akceptacją/odrzuceniem, PTT (ekran, klawisze głośności, przycisk
zestawu Bluetooth), audio Bluetooth/głośnik/słuchawka, Opus przez
MediaCodec z fallbackiem PCM, RTT (tekst na żywo), bramka zgody
nadawcy i oznaczony chatbot. Transport UDP zgodny z wersją Python:
nagłówek V2K1 v4, AES-256-GCM, klucz PBKDF2 z sekretu pary,
ramki 20 ms 16 kHz mono z prefiksem kodeka (0 = PCM, 1 = Opus,
jak `opus_codec.py`).

Rdzeń jest współdzielony z katalogiem `kotlin/` (czysty Kotlin:
książka, sesja, RTT, zgoda nadawcy, chatbot, kanał odbiorcy):
`app/build.gradle` dokłada źródła rdzenia przez `sourceSets`,
wyłączając tylko `Main.kt` (CLI demo JVM) oraz `XcapHttp.kt`
i `ChatbotHttp.kt` (`java.net.http` nie istnieje na Androidzie —
aplikacja wstrzykuje własny transport UDP i backend chatbota
przez `HttpURLConnection`). Testy rdzenia bez Androida:
`cd ../kotlin && ./run-tests.sh`.

## Reguły (egzekwowane w kodzie)

- Połączenie tylko ze znajomym z książki adresowej
  (friend+enabled, `AddressBook.requireFriend`). Obcy, kontakt
  (acquaintance), zablokowany i disabled są odrzucani przed
  dzwonkiem i przed odszyfrowaniem. Nowy kontakt jest domyślnie
  disabled; włącza go tylko właściciel przełącznikiem na liście.
- Domyślnie disabled: dzwonek gra tylko dla znajomego, audio
  płynie dopiero po akceptacji odbiorcy (Odbierz), odrzucenie
  i rozłączenie działają w każdej chwili. Mikrofon działa tylko
  podczas nadawania PTT w zaakceptowanym połączeniu.
- Nadawanie tylko po akceptacji i w ramach zgody nadawcy:
  jawna komenda (zadzwon/odbierz/wiadomosc/rtt wlacz) to zgoda
  na tę jedną transmisję/strumień. Transmisje w tle
  (automatyczne odpowiedzi sygnalizacyjne ringing/busy,
  ponowna wysyłka zaproszenia, kolejka myśli, telemetria, XCAP)
  wymagają świadomego `zgoda wlacz` w UI i domyślnie są
  wyłączone. `zgoda wylacz` czyści kolejki i RTT — nic nie
  wznawia się po cichu.
- Kanał odbiorcy: `kanal sluchawki` albo `kanal v2k` (interfejs
  pod przyszły backend; bez backendu fallback na słuchawki —
  prototyp nie zawiera nadajnika V2K) oraz `kanal wycisz`.
  Wyłączony kanał blokuje głos bez cichego fallbacku.
- RTT: `rtt wlacz/wylacz` tylko w zaakceptowanym połączeniu ze
  znajomym, znaki lecą na żywo tylko przy RTT włączonym u obu
  stron (logika rdzenia `Session.setRttEnabled/sendRttText/
  receiveRttFrame`, format przewodu jak `rtt.py`). Historia RTT
  żyje tylko w sesji. Systemowy RTT Androida (Telecom
  `ConnectionService`/`RttTextStream`) to interfejs na
  przyszłość — nie jest zaimplementowany; RTT komunikatora
  działa własnym szyfrowanym kanałem UDP, niezależnie od
  operatora.
- Chatbot to oznaczony bot, nie człowiek i nie znajomy
  (`chatbot wlacz/wylacz`, domyślnie wyłączony, nie pisze
  pierwszy). Backend w aplikacji przez `HttpURLConnection`:
  zewnętrzny zgodny z OpenAI (DeepSeek, klucz API właściciela,
  treść opuszcza urządzenie) albo lokalna Ollama (bez klucza;
  cleartext HTTP tylko do 127.0.0.1/localhost). Bez konfiguracji
  chatbot jest niedostępny z jasnym powodem i nic nie wysyła.
- Książka adresowa, adresy UDP znajomych, sekrety par i
  ustawienia zapisują się tylko lokalnie w prywatnych plikach
  aplikacji (`filesDir/address_book.json`, format mapy rdzenia
  plus sekcje aplikacji) i nie są wysyłane na zewnątrz.
  Uczciwie: sekrety leżą tam bez dodatkowego szyfrowania
  Keystore — chroni je sandbox Androida (`allowBackup=false`),
  ale root/backup je odsłoni. TODO: Android Keystore.

## Co jest w kodzie

- `MainActivity.kt` — UI i wiring: lista znajomych (dodawanie,
  enabled/disabled, wybór, usuwanie), formularz kontaktu
  (relacja, adres sieciowy, telefon jako alternatywne ID, adres
  UDP, sekret pary), moje dane, Zadzwon/Odbierz/Odrzuć/Rozłącz,
  PTT ekranowy, wiadomość tekstowa, pole RTT na żywo z bieżącą
  linią rozmówcy, przełączniki zgoda/chatbot, trasa audio,
  kanał odbiorcy, dnd, uprawnienia, dziennik. Odbiór UDP:
  weryfikacja nadawcy w książce, odszyfrowanie AES-GCM,
  ochrona przed powtórkami, dzwonek, audio tylko po akceptacji
  i przy włączonym kanale odbiorcy.
- `AddressBookStore.kt` — lokalny zapis książki/konfiguracji.
- `UdpTransport.kt` — `PacketCrypto` (V2K1/AES-GCM/PBKDF2 zgodne
  z `communicator.py`), ochrona przed powtórkami, transport
  jednej pary implementujący `Transport` rdzenia (w tym
  tłumaczenie kluczy RTT rdzenia na format przewodu Pythona).
- `OpusCodecAndroid.kt` — Opus przez MediaCodec (`audio/opus`,
  API 29+, 24 kbit/s), fallback PCM przy braku kodeka/API.
- `AudioEngine.kt` — AudioRecord/AudioTrack, trasy Bluetooth
  SCO/BLE (`setCommunicationDevice` API 31+, `startBluetoothSco`
  starsze), głośnik, słuchawka, dzwonek i wibracja.
- `RttAndroid.kt` — tłumaczenie formatu przewodu RTT na mapy
  rdzenia i notatka o systemowym RTT Androida.
- `ChatbotAndroid.kt` — backend chatbota przez
  `HttpURLConnection` (DeepSeek/Ollama).
- Fizyczny PTT: klawisze głośności po włączeniu przełącznika
  w UI (wyłączony = normalna głośność) oraz przycisk zestawu
  Bluetooth (headset hook/media button przez `MediaSession`
  i `dispatchKeyEvent`; klik = start, klik = stop).

## Uprawnienia

`RECORD_AUDIO` (PTT), `INTERNET` (UDP i backend chatbota),
`BLUETOOTH_CONNECT` (trasa Bluetooth; na Androidzie 12+
runtime — bez niego audio idzie na głośnik/słuchawkę),
`MODIFY_AUDIO_SETTINGS` (trasa audio), `VIBRATE` (dzwonek).
Brak uprawnienia nie wywala aplikacji: UI pokazuje, co jest
niedostępne.

## Budowa

Wymagania: JDK 17, Android SDK (platforma 34, build-tools 34),
Gradle 8.7+ (albo Android Studio z wbudowanym Gradle).

Android Studio: otwórz folder `android/`, poczekaj na sync,
uruchom na telefonie (minSdk 26, Opus od API 29).

Z linii komend (przy zainstalowanym SDK i Gradle):

```sh
cd android
export ANDROID_HOME=$HOME/Android/Sdk   # ścieżka Twojego SDK
gradle assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Po pierwszym zbudowaniu warto wygenerować wrapper
(`gradle wrapper`), żeby kolejne budowy szły przez `./gradlew`.
Aplikacja nie ma zależności zewnętrznych (czysty
`android.app.Activity`, zero AndroidX), więc jedyne pobieranie
przy budowie Gradle to pluginy AGP/Kotlin.

Budowa ręczna bez Gradle (tak zbudowano APK przy tej zmianie,
w środowisku, w którym Java nie mogła pobrać pluginów Gradle
przez proxy — `assembleDebug` nie przeszedł na pobieraniu
pluginów, nie na kodzie): JDK 17 + Android SDK 34 + kotlinc
2.0.20, kompilacja źródeł aplikacji i rdzenia przeciw
`android.jar`, potem `aapt2 compile/link`, `d8` z
`kotlin-stdlib.jar`, `zipalign` i `apksigner` kluczem debug.
Wynik: `komunikator-debug.apk` (962 KB, podpis debug, weryfikacja
apksigner OK, minSdk 26 / targetSdk 34) — APK jest zbudowane,
ale nieinstalowane ani nietestowane na urządzeniu.

## Uczciwie: co nieprzetestowane

Kod jest kompletny w zakresie opisanym wyżej, ale w środowisku
budowy nie było fizycznego telefonu ani emulatora z audio, więc
na urządzeniu nieprzetestowane są: rozmowa dwustronna
Android<->Python/Android, Opus MediaCodec (csd dekodera,
opóźnienie enkodera), audio Bluetooth SCO i przełączanie trasy
w trakcie połączenia, fizyczny PTT (klawisze głośności i przycisk
zestawu — system może oddać przycisk odtwarzaczowi muzyki),
dzwonek, RTT na żywo między urządzeniami oraz backend chatbota.
Aplikacja działa w pierwszym planie: nie ma usługi
pierwszoplanowej ani powiadomień, więc połączenie przychodzące
zadzwoni tylko przy uruchomionej aplikacji, a zaproszenie bez
`zgoda wlacz` (ponowna wysyłka) leci raz — zgubiony pakiet UDP
oznacza timeout dzwonienia po 30 s. Parowanie QR/X25519 nie jest
w aplikacji: adres UDP i sekret pary wpisuje się ręcznie
w formularzu kontaktu (ten sam sekret u obu stron, min. 12
znaków). Strona Python ma używać domyślnego kodeka Opus
(ramki Androida zawsze mają prefiks kodeka; tryb `--codec pcm`
w Pythonie wysyła surowy PCM bez prefiksu i nie jest zgodny
z tym formatem). Backend WebRTC rdzenia nie jest wstrzyknięty
w aplikacji Android (transport to UDP jak wyżej).


## Interfejs Android

Wersja Android korzysta z ciemnej, leśnozielonej palety z miętowymi akcentami, zaokrąglonymi polami i przyciskami, kartami statusu i kontaktów oraz własną ikoną aplikacji. Interfejs zachowuje dotychczasowe akcje połączeń, PTT, książki adresowej, identyfikatorów i transportów, RTT, chatbota oraz ustawień audio. To przeprojektowanie wizualne istniejącego ekranu; nie dodaje niezaimplementowanych kart ani nowych protokołów.

## Rust core / RDZA

Android now attempts to load the Rust native library libdyskretny_komunikator.so (arm64-v8a). The Rust JNI bridge provides the protocol version and core gates for friend+enabled and accepted-call audio. The Kotlin Session still performs its full sender-consent checks; Rust is an additional policy gate, not a bypass. If the native library is unavailable, the app safely falls back to the existing Kotlin checks and reports that state in diagnostics.

Build prerequisites: Rust stable, Android NDK, and cargo-ndk:

```sh
cargo install cargo-ndk --locked
cd android
gradle assembleDebug
```

Gradle compiles the Rust core for arm64-v8a into app/src/main/jniLibs.
