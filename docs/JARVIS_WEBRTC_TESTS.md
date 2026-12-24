# Testy mostu audio Jarvis / WebRTC

[English version](JARVIS_WEBRTC_TESTS.en.md)

## Co sprawdzamy

- domyślne wyłączenie i izolację identyfikatora sesji;
- porcjowanie wejścia do ramek PCM16LE mono 16 kHz / 20 ms;
- buforowanie niepełnej ramki;
- ograniczoną kolejkę i odrzucanie najstarszych ramek przy przeciążeniu;
- blokadę TTS bez zgody, bez transportu i dla innej sesji;
- natychmiastowe odwołanie bramki po wyłączeniu mostu;
- odrzucenie niepoprawnego PCM i błędów transportu.

## Uruchomienie

```sh
python -m unittest discover -s tests -p 'test_jarvis_audio_bridge*.py' -v
```

## Granice testów

Testy jednostkowe nie zestawiają prawdziwego połączenia NAT/STUN/TURN, nie uruchamiają okna rozmowy Jarvisa i nie łączą Whisper → agent → TTS. Testy dwóch aplikacji wymagają uruchomienia obu endpointów oraz jawnej zgody uczestników. Zielony CI nie jest dowodem działania end-to-end.
