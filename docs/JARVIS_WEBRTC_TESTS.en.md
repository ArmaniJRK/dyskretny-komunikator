# Jarvis / WebRTC audio bridge tests

[Polska wersja](JARVIS_WEBRTC_TESTS.md)

## Coverage

- disabled-by-default behavior and per-session isolation;
- PCM16LE mono 16 kHz / 20 ms frame chunking;
- buffering of incomplete input frames;
- bounded queue behavior and dropping the oldest frame under backpressure;
- TTS blocking without opt-in, without a bound transport, or for another session;
- revoking the bridge gate when disabled;
- malformed PCM and transport failure handling.

## Run

```sh
python -m unittest discover -s tests -p 'test_jarvis_audio_bridge*.py' -v
```

## Test boundaries

Unit tests do not establish a real NAT/STUN/TURN connection, launch the Jarvis call window, or connect Whisper → agent → TTS. Two-application tests require both endpoints to run and explicit participant consent. A green CI pipeline is not proof of end-to-end behavior.
