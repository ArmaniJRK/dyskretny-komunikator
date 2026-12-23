# Komunikator na Androida (szkielet)

Wersja mobilna dyskretnego komunikatora: przycisk PTT, UDP, AES-256-GCM,
ramki PCM16 16 kHz, zgodna z protokołem wersji Python (nagłówek V2K1).

Budowa: otwórz folder `android/` w Android Studio i uruchom na telefonie
(Moto G54). Przed pierwszym użyciem ustaw w `MainActivity.kt`: adres
znajomego, sekret pary z parowania QR/X25519 i własny adres sieciowy.

Do dokończenia: książka adresowa w aplikacji, dzwonek z akceptacją/
odrzuceniem, kodek Opus, obsługa słuchawki Bluetooth.

Rdzeń komunikatora jest współdzielony z katalogiem `kotlin/`
(czysty Kotlin, te same reguły friend+enabled, reguła ID, sesja,
myśli, kanał V2K/słuchawki, XCAP, telemetria): `app/build.gradle`
dokłada źródła rdzenia przez `sourceSets`, wyłączając tylko
`Main.kt` (CLI demo JVM) i `XcapHttp.kt` i `ChatbotHttp.kt` (`java.net.http` nie
istnieje na Androidzie — aplikacja wstrzykuje własny transport
XCAP). `MainActivity` korzysta już z `AddressBook` i `Session`
rdzenia; transport UDP/AES-GCM szkieletu jest jeszcze osobno
i docelowo ma być podłączony pod `Session`. Testy rdzenia bez
Androida: `cd ../kotlin && ./run-tests.sh`.
