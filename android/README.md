# Komunikator na Androida (szkielet)

Wersja mobilna dyskretnego komunikatora: przycisk PTT, UDP, AES-256-GCM,
ramki PCM16 16 kHz, zgodna z protokołem wersji Python (nagłówek V2K1).

Budowa: otwórz folder `android/` w Android Studio i uruchom na telefonie
(Moto G54). Przed pierwszym użyciem ustaw w `MainActivity.kt`: adres
znajomego, sekret pary z parowania QR/X25519 i własny adres sieciowy.

Do dokończenia: książka adresowa w aplikacji, dzwonek z akceptacją/
odrzuceniem, kodek Opus, obsługa słuchawki Bluetooth.
