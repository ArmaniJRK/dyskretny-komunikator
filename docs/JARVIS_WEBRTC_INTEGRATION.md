# Jarvis ↔ Dyskretny Komunikator: integracja WebRTC

Status: projekt integracji / etap 1. Ten dokument nie oznacza jeszcze działającego mostu audio.

## Cel

Dostarczyć oba kierunki integracji:

1. Wspólny, wersjonowany kontrakt transportowy, aby Jarvis i Dyskretny Komunikator mogły współpracować bez udawania, że ich obecne mechanizmy sygnalizacji są identyczne.
2. Opcjonalnego uczestnika AI w rozmowie, który odbiera audio dopiero po świadomym włączeniu, przekazuje je do lokalnego STT/agent-a Jarvisa i odsyła odpowiedź przez TTS.

## Stan obecny — dwa osobne stosy

### Jarvis

- `packages/platform/src/collab/peer-link.ts`: PeerLink używa `werift` i zestawia uwierzytelnione WebRTC DataChannels między demonami (m.in. `ctl`, `chat`, `file`, `call`, `work`).
- `packages/desktop/renderer/call-window.ts`: właściwe media rozmowy są zestawiane osobnymi `RTCPeerConnection` w rendererze. Sygnalizacja przechodzi przez daemonowe API `call:*`; daemon weryfikuje podpisy i fingerprint DTLS.
- Lokalny głos Jarvisa (nagranie → Whisper → agent → TTS) jest osobną ścieżką. Nie jest automatycznie podłączony do audio rozmowy.

### Dyskretny Komunikator

- `webrtc_transport.py`: transport `aiortc`, sygnalizacja przekazywana callbackiem przez istniejącą sesję.
- Audio przychodzące i wychodzące ma format PCM16, mono, 16 kHz.
- Transport ma bramki znajomego, akceptacji połączenia i jawnej zgody nadawcy.

## Decyzja architektoniczna

Nie współdzielimy obiektu `RTCPeerConnection`, implementacji ICE ani wewnętrznych formatów sygnalizacji między procesami. WebRTC jest standardem, ale aktualne koperty Jarvisa i komunikatora mają różne formaty, tożsamości i reguły zaufania.

Wprowadzamy adaptery po obu stronach i wspólny kontrakt na poziomie sesji/audio:

- Jarvis pozostaje właścicielem tożsamości urządzenia, podpisywania sygnalizacji i kontroli uczestnictwa w swojej rozmowie.
- Komunikator pozostaje właścicielem swojej książki adresowej, zgody nadawcy i bramki friend+accepted.
- Każdy adapter mapuje lokalną sesję na identyfikator sesji integracyjnej. Identyfikator nie zastępuje uwierzytelnienia żadnej ze stron.
- Media idą bezpośrednio między endpointami WebRTC. Lokalny adapter audio może przekazywać ramki do procesu AI, ale nie może samodzielnie otworzyć mikrofonu ani wznowić zakończonej rozmowy.
- Nie używamy kanału PeerLink `work` ani `call` jako niejawnego tunelu surowego audio.

## Kontrakt audio v1

- Format wewnętrzny adaptera: PCM signed 16-bit little-endian, mono, 16 000 Hz.
- Granice ramek: porcje 20 ms (320 próbek / 640 bajtów); adapter może normalizować inne rozmiary wejściowe.
- Każda ramka jest związana z aktywnym `session_id` i kierunkiem (`inbound` lub `outbound`).
- Kolejka audio jest ograniczona; przy przeciążeniu odrzucamy najstarsze ramki zamiast zwiększać opóźnienie bez końca.
- Audio nie jest zapisywane do pliku ani wysyłane do zewnętrznego API przez sam adapter.
- Tekst rozpoznany przez STT i odpowiedź agenta są osobnymi zdarzeniami; ich przekazanie do zewnętrznego dostawcy wymaga osobnej konfiguracji i zgody.

## Uczestnik AI — wymagany cykl życia

1. Użytkownik jawnie włącza „Jarvis w rozmowie” dla konkretnej, już zaakceptowanej sesji.
2. Aplikacja pokazuje uczestnikom, że AI odbiera audio.
3. Adapter zaczyna odbierać wyłącznie audio z tej sesji i przekazuje PCM do lokalnego STT.
4. Wynik STT trafia do wybranego agenta Jarvisa z ograniczonym kontekstem tej rozmowy.
5. Odpowiedź TTS wraca jako osobna ścieżka audio do tej samej sesji.
6. Wyłączenie AI, mute, hangup, utrata heartbeat, utrata zgody albo błąd transportu natychmiast zatrzymuje wejście/wyjście audio, anuluje zadania i czyści kolejki.

AI nie może inicjować połączeń, aktywować mikrofonu użytkownika ani dołączać do innych rozmów samodzielnie. Nie wolno mieszać audio rozmowy z globalnym mikrofonem voice-hotkey.

## Bezpieczeństwo i prywatność

- Domyślnie AI jest wyłączone.
- Włączenie jest per sesja, jawne i odwoływalne w każdej chwili.
- Uczestnicy rozmowy muszą widzieć, że AI odbiera/przetwarza dźwięk.
- Nie przekazujemy książki adresowej, lokalizacji, kluczy ani historii innych rozmów agentowi.
- Zewnętrzny STT/LLM/TTS jest niedozwolony bez osobnej konfiguracji i czytelnego ostrzeżenia; preferowany jest lokalny Whisper/agent/TTS.
- Żadne sekrety, tokeny ani dane TURN nie trafiają do repozytorium lub logów.
- Zakończenie sesji musi zamykać wszystkie ścieżki audio i unieważniać powiązaną zgodę.

## Kolejność wdrożenia

1. Dodać testowalny kontrakt i adapter PCM w komunikatorze; testy formatu, backpressure, zgody i teardown.
2. Dodać adapter w Jarvisie w rendererze rozmowy, oparty na istniejących mediach rozmowy oraz jawnej zgodzie UI; nie zmieniać PeerLink.
3. Zintegrować lokalny STT → agent → TTS jako osobny uczestnik/tor audio.
4. Dodać test end-to-end dwóch aplikacji, w tym mute, hangup, utrata połączenia i odwołanie zgody.
5. Dopiero po testach rozważyć wspólny pakiet protokołu lub synchronizację submodułu. Nie zastępować `werift` ani `aiortc` bez pomiarów i kompatybilności.

## Kryteria akceptacji

- Brak transmisji audio przed jawnym włączeniem AI.
- Mute i hangup zatrzymują audio bez opóźnionych ramek po zamknięciu.
- Brak dostępu do audio innej sesji.
- Równa konwersja do PCM16 mono 16 kHz i ograniczona kolejka.
- Podpisy/fingerprinty Jarvisa oraz bramki zgody komunikatora pozostają aktywne.
- Testy regresji potwierdzają, że zwykłe rozmowy bez AI działają tak jak wcześniej.
