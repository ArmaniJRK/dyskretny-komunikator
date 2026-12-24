# Diagnostyka WebRTC i sterowanie audio

## Panel jakości połączenia

GUI odświeża diagnostykę razem z endpointem `/api/state`. Panel pokazuje:
- RTT w milisekundach z `candidate-pair.currentRoundTripTime`;
- jitter odbioru audio w milisekundach;
- procent utraconych pakietów na podstawie liczników inbound RTP;
- kodek audio z powiązania `codecId` do raportu codec;
- bitrate wysyłania i odbioru wyliczony z różnicy liczników bajtów w kolejnych próbkach;
- trasę P2P lub TURN na podstawie wybranej pary kandydatów ICE;
- stan ICE i DTLS oraz aktywność lokalnych torów audio.

Brak dostępnej próbki jest prezentowany jako „—”, nigdy jako sztuczne zero. Pierwszy odczyt bitrate jest pusty, ponieważ wymaga porównania dwóch próbek. Bez aktywnego połączenia WebRTC panel nie pokazuje metryk RTCStats.

## Ustawienia audio

Suwaki działają lokalnie na urządzeniu:
- wzmocnienie mikrofonu: 0–200%;
- głośność odtwarzania: 0–200%;
- próg VAD: 0–3000; wartość 0 wyłącza dodatkowy próg GUI.

Zmiany są wysyłane do lokalnego endpointu `/api/settings`, walidowane po stronie backendu i stosowane do kolejnych ramek PCM. Nie są zdalną regulacją urządzenia rozmówcy.

## Menu kontaktu

Menu kontekstowe (prawy przycisk myszy lub przycisk ⋯) oferuje połączenie, wiadomość i kopiowanie identyfikatora. Akcje połączenia i wiadomości zachowują istniejące ograniczenie do uprawnionych znajomych.

## Ograniczenia i weryfikacja

- aiortc jest opcjonalną zależnością; bez niego szczegółowe RTCStats nie są dostępne.
- Raporty mogą nie zawierać jeszcze wybranej pary ICE, kodeka lub liczników w pierwszych próbkach.
- Rzeczywiste przejście P2P/TURN, utratę sieci i zachowanie na dwóch urządzeniach trzeba sprawdzić w środowisku z odpowiednią konfiguracją STUN/TURN.
- Status mikrofonu/odtwarzania odzwierciedla stan uruchomienia lokalnego toru audio; wysyłanie/odbiór są oznaczane na podstawie aktywności RTP, nie samego stanu połączenia.
