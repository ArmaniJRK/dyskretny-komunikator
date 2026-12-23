# Discreet communicator — Rust port

[Wersja polska](README.md)

A port of the communicator core from Python to Rust, in the
separate `rust/` directory of the repository. Standard library
only, zero crates.io dependencies — the project builds and tests
offline:

```bash
cd rust
cargo test --offline
cargo run --offline
```

The demo CLI has an example book (Armani/Bakita) and stdin
commands: `ksiazka`, `zadzwon do bakita`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc <tekst>`, `kanal sluchawki|v2k`, `kanal wycisz|wlacz`,
`koniec`.

## Ported

- Address book (`src/address_book.rs`): friend/enabled, disabled
  by default, a stranger cannot connect, Przypał dog flags.
- Session state machine (`src/call.rs`): ringing, acceptance,
  rejection, timeout, audio only after acceptance.
- Text messages only to friends (`src/session.rs`), 1000
  character limit, without opening audio.
- Thought flow (`src/thought.rs`): thought text from a source
  (typed, file, a place for an external one e.g. a BCI) → a queue
  with a limit of 20 and a 120 s timeout before acceptance →
  after acceptance, synthesis in the sender's voice through the
  synthesizer interface (`src/voice.rs`, the sender's cloned
  voice profile) → delivery through the receiver's channel.
- Receiver voice channel (`src/voice_delivery.rs`): V2K or
  headphones/speaker, channel choice, switching off/muting by the
  receiver at any time, fallback to headphones without a V2K
  backend, friend + acceptance + switch gate.
- CLI commands (`src/commands.rs`, `src/main.rs`): equivalents
  of `zadzwon`, `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`,
  `kanal`.
- Tests (`tests/core.rs`): stranger rejected, no audio before
  acceptance, thought delivered after acceptance, V2K channel
  switched off by the receiver blocks, empty thought text
  rejected.

Honestly: the prototype does not read thoughts and contains no
real V2K transmitter — thought sources and the V2K channel are
interfaces for future backends; today text and audio playback
work.

## Not ported (yet)

- Network cryptography and transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer. A
  transport interface is left (`src/transport.rs`) with an
  in-memory implementation for tests; without crates.io
  dependencies the cryptography cannot be verified by tests here.
- Hardware audio (microphone/speaker, Opus, VAD), ASR
  (Vosk/Moses), HarmoChrono, GUI, Android, QR pairing.
- Real Fish Audio integration (the synthesizer is an interface),
  voice profiles and sample recording, anti-spam, stealth,
  network identifiers (MAC/IP/IMSI/...), satellite telephony,
  Mindshare dispatch, the IoT catalog and defense, the Offline
  Protocol, Przypał (the separate `przypal/` directory in
  Python).
- Loading the address book from JSON and the flag CLI like in
  Python; the demo CLI uses an example book in code.

This is not a complete 1:1 port of all the Python — it is the
core with the same safety rules, ready to grow.
