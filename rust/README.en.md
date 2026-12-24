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

The demo CLI has an example book (Armani/Bakita; Armani is
only an example local owner) and stdin
commands: `ksiazka`, `zadzwon do bakita`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc <tekst>`, `kanal sluchawki|v2k`, `kanal wycisz|wlacz`,
`dodaj adres <id> <ID>`, `dodaj telefon <id> <number>`,
`id telefon <number>`, `zgoda wlacz|wylacz|status`,
`chatbot wlacz|wylacz|status`, `chatbot <tekst>`,
`wiadomosc do chatbota <tekst>`, `rtt wlacz|wylacz|status`,
`rtt <tekst>`, `koniec`.

## User ID rule

A user's primary ID is a network address (MAC/IP/pager-capcode
etc.), like a pager without a phone number — an entry works
without a phone. A phone number is an optional alternative ID:
the user's own number and the number entered for a contact in
another user's book; recognizing/connecting by number works
the same as by network address (`zadzwon do +48...`,
`find_by_phone`, `resolve_selection`). The number is normalized
to E.164 (a Polish 9-digit number gets +48) and validated, is
never required, does not replace the network address
(`set_network_id` rejects `phone:`/`msisdn:`), and a number
alone does not let a stranger connect — friend+enabled and
receiver acceptance still apply. A legacy `phone:`/`msisdn:`
entered as `network_id` migrates to the `phone` field. The
network address and the phone number must be unique in the
book.

### ID type catalog

Every type in the catalog (`ID_TYPE_CATALOG`,
`list_network_id_types()` in `src/network_id.rs`) is a primary
network address on a par with a MAC, with format validation
and one canonical form (the same in Python, Node and Rust);
the phone (`phone`/`msisdn`) is only an optional alternative
ID. An ID alone does not let a stranger connect —
friend+enabled and receiver acceptance still apply.

| Type | Description | Canonical example |
|---|---|---|
| `mac` | Network card MAC address | `AA:BB:CC:DD:EE:FF` |
| `ip` | Fixed IP address (v4/v6) | `192.168.1.50` |
| `pager` | Pager: capcode/RIC, 1-7 digits (alias `capcode:`) | `pager:0001234` |
| `flex` | FLEX pager: 7-10 digit address | `flex:1234567` |
| `twotone` | Two-tone: two frequencies, 250-3500 Hz | `twotone:871.5-1153.5` |
| `aprs` | APRS: callsign + optional SSID 0-15 | `aprs:SP3ABC-9` |
| `meshtastic` | Meshtastic: node ID, 8 hex with `!` | `meshtastic:!a1b2c3d4` |
| `lora` | LoRaWAN DevEUI: 16 hex (alias `deveui:`) | `lora:0011223344556677` |
| `bluetooth` | Bluetooth/BLE: MAC address (alias `ble:`) | `bluetooth:AA:BB:CC:DD:EE:FF` |
| `zigbee` | Zigbee: EUI-64, 16 hex | `zigbee:00124B0001ABCDEF` |
| `thread` | Thread: EUI-64, 16 hex | `thread:00124B0001ABCDEF` |
| `nfc` | NFC: UID, 8/14/20 hex | `nfc:04A1B2C3D4E5F6` |
| `rfid` | RFID: EPC, 24 hex (also 16 and 32) | `rfid:E28011606000020123456789` |
| `imsi` | SIM card IMSI: 14-15 digits | `imsi:260010123456789` |
| `iccid` | SIM card ICCID: 19-20 digits + Luhn | `iccid:8948001234567890120` |
| `imei` | Device IMEI: 15 digits + Luhn | `imei:356938035643809` |
| `sip` | SIP: `user@domain[:port]`, max 45 characters | `sip:jan@example.com` |
| `xcap` | XCAP (RFC 4825): `user@domain`, max 45 characters | `xcap:jan@example.com` |
| `p25` | P25 Unit ID: 1..16777215 | `p25:12345` |
| `mdc1200` | MDC1200 ANI: 4 hex | `mdc1200:1A2B` |
| `fleetsync` | Fleetsync: fleet-unit | `fleetsync:100-1234` |
| `nxdn` | NXDN Unit ID: number >0, max 8 digits | `nxdn:12345` |
| `dmr` | DMR Radio ID: number >0, max 8 digits | `dmr:1234567` |
| `satphone` | Satellite number, any network | `satphone:+881612345678` |
| `iridium`/`globalstar`/`inmarsat`/`thuraya` | A specific satellite network's number | `iridium:+881612345678` |
| `isn`/`esn`/`meid` | ISN 9-15 digits, ESN 8 hex, MEID 14 hex | `isn:123456789` |
| `mqtt`/`coap`/`onvif`/`upnp`/`telnet` | Owner IoT device host[:port] | `mqtt:broker.local` |
| `rtsp` | Owner RTSP camera | `rtsp:kamera.local/stream1` |
| `modbus`/`bacnet` | Modbus 0-247, BACnet 0-4194303 | `modbus:plc.local/1` |
| `phone` | E.164 phone — alternative ID only | `phone:+48600100200` |
| `msisdn` | E.164 MSISDN — alternative ID only | `msisdn:+48600100200` |

## Sender consent gate

No outgoing transmission from the user without their consent
(`src/sender_consent.rs`, a gate in the session before every
send to the transport). An explicit command (`zadzwon`,
`mysl`, `wiadomosc`, `powiedz`, `odbierz`, `odrzuc`,
`rozlacz`) is consent for that one transmission and always
passes; a thought from an explicit `mysl` command carries
that one-shot consent in the queue, so speaking it after the
receiver accepts completes the same transmission. Automatic
/ background transmissions — draining the thought queue by a
background mechanism (after time), resending, an automatic
control reply, telemetry and XCAP — require a separate
conscious enabling and are off by default. The local owner
enables them with `zgoda wlacz` and disables them with
`zgoda wylacz` (state: `zgoda status`); enabling alone sends
nothing, disabling clears the thought queue and the stored
resend, so nothing comes back silently after re-enabling.
Telemetry and XCAP additionally have their own enabling (off
by default / unconfigured), and their automatic export goes
through the gate functions in `sender_consent.rs`.

The owner/root is always local: every user is the "Armani"
of their own system and only they manage their book and
consent gate. There is no global administrator and nobody
from outside has ROOT_PERMISSION in someone else's system;
examples named Armani are only an example local user.

## Chatbot (a bot, not a human)

The chatbot (e.g. DeepSeek) is in the Rust core as an
interface (`src/chatbot.rs`), a clearly labelled bot: the
fixed id `chatbot` (reserved in the address book — it
cannot be added as a contact or called) and the label
"Chatbot (bot, nie człowiek)" on every reply, spoken in
the system voice (`system_tts`), never the user's cloned
voice. Off by default; only the local owner enables it
(`chatbot wlacz`, state: `chatbot status`, off:
`chatbot wylacz`). Conversation only at the user's
initiative: `chatbot <tekst>` or
`wiadomosc do chatbota <tekst>`; the bot never writes or
calls first (there is no such API). A question requires an
explicit sender-consent token for exactly that content to
the recipient `chatbot` and passes the sender consent gate
(in the CLI the explicit command creates the token);
without a token nothing goes out. The backend receives
only the question text and this bot's session history — no
address book, location or other conversations. History
lives only in the in-memory session and is cleared on
disable/disconnect; the question limit is 1000 characters,
like text messages.

The backend is the `ChatbotBackend` trait with a
deterministic fake backend for tests (`FakeChatbotBackend`;
in the CLI explicitly via
`COMMUNICATOR_CHATBOT_BACKEND=fake`). The real
DeepSeek/OpenAI API needs HTTPS (TLS), which Rust's
standard library does not have, and the port uses no
crates.io dependencies — so Rust has no chatbot HTTP
client: the real DeepSeek/OpenAI/Ollama API is in Python
(`chatbot.py`), and here there is the interface, the rules
and availability status. Env configuration
(`DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_HOST`) is
read only for status: only a key-presence flag is stored,
never the key itself — it never reaches status, logs or
`Debug`. Without a backend/key the chatbot is unavailable
with a reason in `chatbot status`.

## RTT (real-time text)

RTT (Real-Time Text, `src/rtt.rs`, the counterpart of
`rtt.py`): text typed character by character appears at the
receiver while typing, like the phone RTT call option. Only
in an accepted call with a friend (friend+enabled), off by
default on both sides; explicitly enabling it with
`rtt wlacz` is the sender's consent for that stream
(`TransmissionKind::ExplicitRtt`) until disabling,
disconnecting or `zgoda wylacz`; there is no automatic
background RTT. Sending only when both ends enabled RTT; the
receiver and the sender can disable it at any time
(`rtt wylacz` sends `rtt_state off`, the other side stops
sending), and disabling clears the current text, history and
buffers locally. Frames (`ControlMessage::Rtt`/`RttState`)
carry a sequence number from 0 and insert/backspace/newline/
clear operations; the receiver rejects duplicates and
restores order with a buffer (a large gap skips to the oldest
buffered frame). Limits: chunks of at most 32 characters, the
current line at most 1000 characters, history at most 100
lines in the session only (gone on disconnect, rejection,
timeout and `zgoda wylacz`, with no silent resume), a send
rate of at most 100 characters/s by the session clock.
Commands: `rtt wlacz|wylacz|status` (bare `rtt` = status)
and `rtt <tekst>` (live text + newline). The `rtt.frame`
telemetry event carries only direction and a length bucket,
never content. Honestly: this is an own implementation
modelled on RFC 4103, not carrier/mobile-operator compliance
and not the phone's system RTT; the chatbot is not covered by
RTT (the bot replies as a whole and is always labelled a bot).

## WebRTC (interface, no real stack)

WebRTC is in the Rust core as an interface and rules
(`src/webrtc.rs`), honestly WITHOUT a real stack: a real
WebRTC stack (ICE/DTLS/SRTP, codecs) in Rust without
crates.io dependencies does not exist, and this port uses the
standard library only. There are SDP/ICE signaling types
(`ControlMessage::WebRtcSignal`: offer/answer/ICE candidate),
STUN/TURN configuration from the user only (the ICE list is
empty by default, no third-party server is hard-coded and
nothing connects to the network on its own; TURN credentials
never reach `Debug`/logs), the sender consent gate
(explicitly starting it is consent for the stream,
`TransmissionKind::ExplicitWebRtc`, until closing,
disconnecting or `zgoda wylacz`, with no silent resume), the
receiver channel for audio (headphones/V2K, mutable at any
time) and a fake backend for tests (`FakeWebRtcBackend`,
clearly labelled fake SDP, zero network). Signaling only to
a friend (friend+enabled) and only in an accepted call; a
stranger, anyone before acceptance and anyone without an
explicit start gets no offer/answer/ICE. A real backend can
be injected through the `WebRtcBackend` trait
(`Session::start_webrtc_with_backend`) once an implementation
exists. Status per language: Python has `webrtc_transport.py`
with a real, optional aiortc backend (without the package the
transport reports unavailable), Rust has the interface, rules
and a fake backend; Node/Kotlin do not have WebRTC.

## Ported

- Address book (`src/address_book.rs`): friend/enabled, disabled
  by default, a stranger cannot connect, Przypał dog flags,
  a primary network address plus an optional phone number as
  an alternative ID (see "User ID rule" above).
- Network identifiers (`src/network_id.rs`): the ID type
  catalog (`ID_TYPE_CATALOG`, `list_network_id_types()`) with
  normalization and format validation of every type — MAC, IP
  (v4/v6), pager/capcode, FLEX, two-tone, APRS, Meshtastic,
  LoRa/DevEUI, Bluetooth, Zigbee/Thread EUI-64, NFC, RFID,
  IMSI/ICCID/IMEI, the radio/dispatch SIP/XCAP/P25/MDC1200/
  Fleetsync/NXDN/DMR (see the "ID type catalog" table above),
  and phone/MSISDN in E.164 as an optional alternative ID.
  The book accepts every catalog type as `network_id` with the
  rules unchanged.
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
- Sender consent gate (`src/sender_consent.rs`, a gate in
  `src/session.rs` before every send to the transport): an
  explicit command is consent for that one transmission,
  automatic / background transmissions (thought queue after
  time, resend, telemetry, XCAP) are off by default,
  `zgoda wlacz/wylacz/status`, disabling clears the thought
  queue with no silent resume (see "Sender consent gate"
  above).
- Chatbot (`src/chatbot.rs`): a clearly labelled bot (the
  `chatbot` id reserved in the book, not a friend), off by
  default, only the user's `ask` with a consent token for
  exactly that content, never writes first, replies
  labelled and in the system voice, history in the session
  only; backend trait + fake for tests, the real
  DeepSeek/OpenAI/Ollama API in Python (see "Chatbot"
  above).
- RTT (`src/rtt.rs`, frames in `src/transport.rs`, session in
  `src/session.rs`): live text character by character only in
  an accepted call with a friend, off by default on both
  sides, `rtt wlacz/wylacz/status`, `rtt <tekst>`,
  seq/duplicates/reorder buffer, 32/1000/100/100-chars-per-s
  limits, session-only history, `rtt.frame` telemetry without
  content (see "RTT" above).
- WebRTC (`src/webrtc.rs`): interface and rules without a
  real stack — an empty default ICE list (STUN/TURN from the
  user only), SDP/ICE signaling only to a friend after
  acceptance and an explicit start, the receiver channel,
  closing on `zgoda wylacz`, a fake backend for tests (see
  "WebRTC" above).
- CLI commands (`src/commands.rs`, `src/main.rs`): equivalents
  of `zadzwon` (target: id, network address or phone number),
  `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`, `kanal`,
  `dodaj adres`, `dodaj telefon`, `id telefon`,
  `zgoda wlacz/wylacz/status`, `chatbot wlacz/wylacz/status`,
  `chatbot <tekst>`, `wiadomosc do chatbota <tekst>`,
  `rtt wlacz/wylacz/status`, `rtt <tekst>`.
- XCAP client (`src/xcap.rs`): resource-lists and pres-rules
  mapped to friend+enabled, in-memory transport, ETag/If-Match,
  off by default without configuration. Telemetry
  (`src/telemetry.rs`): the same attribute allowlist as Python,
  off by default, no network.
- Tests (`tests/core.rs` 29 + `tests/parity.rs` 23
  + `tests/sender_consent.rs` 9 + `tests/chatbot.rs` 10
  + `tests/rtt.rs` 8 + `tests/webrtc.rs` 6,
  85 total, `cargo test --offline`): RTT (live characters
  before the message ends, blocked before acceptance and
  until both sides enable, a stranger sender rejected,
  disabling by the receiver and the sender, duplicates/order
  and the gap skip, history cleared on disconnect and
  `zgoda wylacz`, rate/length limits, telemetry without
  content), WebRTC (no default ICE servers, blocked before
  acceptance/for a stranger/without an explicit start,
  offer/answer/ICE through the fake transport, closing on
  `zgoda wylacz`, audio through the receiver channel), the
  chatbot off by
  default and not a friend, never writes first, replies
  labelled in the system voice, unavailable with a reason
  without a backend/key, a missing consent token blocks,
  history cleared on disable, over-long text rejected; the
  sender consent gate (automatic
  without consent blocked, an explicit command passes,
  disabling clears the queue with no silent resume,
  telemetry/XCAP without enabling send nothing), stranger
  rejected, no
  audio before acceptance, thought delivered after acceptance,
  V2K channel switched off by the receiver blocks, empty
  thought text rejected, an entry on MAC alone without a
  phone, a contact by number, a bad number and a duplicate
  phone rejected, a stranger's number does not connect,
  pager/capcode, `set_network_id` rejects `phone:`, valid and
  invalid formats of every catalog ID type (XCAP included),
  catalog examples canonical, a contact by capcode like by
  MAC, lookup by APRS/Meshtastic/Bluetooth, a stranger with
  only a capcode does not connect.

Honestly: the prototype does not read thoughts and contains no
real V2K transmitter — thought sources and the V2K channel are
interfaces for future backends; today text and audio playback
work.


## Py2rust table

| Python | Rust (`rust/src/`) |
|---|---|
| `communicator.py: AddressBook/UserProfile/Relation` | `address_book.rs` |
| `communicator.py: normalize_network_id`, 41-type catalog | `network_id.rs: normalize_network_id`, `ID_TYPE_CATALOG` |
| `sat_telephony.py: normalize_satellite_id` | `network_id.rs` (satellite types) |
| `iot_catalog.py: normalize_iot_id` | `network_id.rs` (owner IoT types) |
| `communicator.py: CallManager` | `call.rs` |
| `communicator.py: Communicator` (session core) | `session.rs` |
| `thought_voice.py` (sources, thought queue) | `thought.rs` |
| `voice_clone.py` (synthesis interface) | `voice.rs` |
| `voice_delivery.py` | `voice_delivery.rs` |
| `xcap.py: XcapClient` | `xcap.rs: XcapClient` (in-memory transport; HTTP without crates not ported) |
| `telemetry.py: Telemetry`, allowlist | `telemetry.rs: Telemetry`, allowlist |
| `sender_consent.py: SenderConsentGate` | `sender_consent.rs: SenderConsentGate` (sender consent gate) |
| `chatbot.py` (real DeepSeek/OpenAI/Ollama API) | `chatbot.rs: Chatbot/ChatbotBackend` (interface + fake; HTTP/TLS without crates not ported) |
| `rtt.py: RttChannel/RttFrame` | `rtt.rs: RttChannel/RttFrame` (live text; own implementation modelled on RFC 4103) |
| `webrtc_transport.py` (real optional aiortc backend) | `webrtc.rs` (interface + fake backend; a real stack without crates is unavailable) |
| `communicator.py: parse_thought_command` | `commands.rs` |
| in-memory test transport | `transport.rs` |
| `tests/test_*.py` | `tests/core.rs`, `tests/parity.rs`, `tests/sender_consent.rs`, `tests/chatbot.rs`, `tests/rtt.rs`, `tests/webrtc.rs` |

## Rust2py table (the reverse of Py2rust)

| Rust (`rust/src/`) | Python |
|---|---|
| `address_book.rs` | `communicator.py: AddressBook/UserProfile/Relation` |
| `network_id.rs` (41-type catalog) | `communicator.py: normalize_network_id`, `ID_TYPE_CATALOG` |
| `call.rs` | `communicator.py: CallManager` |
| `session.rs` | `communicator.py: Communicator` (session core) |
| `thought.rs` | `thought_voice.py` |
| `voice.rs` | `voice_clone.py` (synthesis interface) |
| `voice_delivery.rs` | `voice_delivery.py` |
| `xcap.rs: XcapClient` | `xcap.py: XcapClient` |
| `telemetry.rs: Telemetry` | `telemetry.py: Telemetry` |
| `sender_consent.rs: SenderConsentGate` | `sender_consent.py: SenderConsentGate` |
| `chatbot.rs: Chatbot/ChatbotBackend` (interface + fake) | `chatbot.py` (real DeepSeek/OpenAI/Ollama API) |
| `rtt.rs: RttChannel/RttFrame` | `rtt.py: RttChannel/RttFrame` |
| `webrtc.rs` (interface + fake backend) | `webrtc_transport.py` (real optional aiortc backend) |
| `commands.rs` | `communicator.py: parse_thought_command` |
| `transport.rs` | in-memory test transport |
| `main.rs` / `lib.rs` | CLI / Python modules in the repo root |
| `tests/core.rs`, `tests/parity.rs`, `tests/sender_consent.rs`, `tests/chatbot.rs`, `tests/rtt.rs`, `tests/webrtc.rs` | `tests/test_*.py` |

Python is the reference implementation and has more than the
Rust core: network cryptography, UDP/Tor/Redis transport, GUI,
ASR, real Fish/Piper, audio/Opus and Przypał (list below).

## Rust2kotlin and Kotlin2rust tables

The fourth core language is Kotlin (`kotlin/`, pure JVM, zero
dependencies, shared with the `android/` app). The Kotlin2py,
Py2kotlin, Kotlin2rust, Rust2kotlin, Kotlin2node and
Node2kotlin tables live in
[`../kotlin/README.en.md`](../kotlin/README.en.md); here is the
Rust2kotlin short form (module for module, same rules and
canonical ID formats; Kotlin additionally has an HTTP XCAP
transport on JVM, Rust does not port it without crates):

| Rust (`rust/src/`) | Kotlin (`kotlin/.../core/`) |
|---|---|
| `network_id.rs` (41-type catalog) | `NetworkId.kt` |
| `address_book.rs` | `AddressBook.kt` |
| `call.rs` / `session.rs` | `Call.kt` / `Session.kt` |
| `thought.rs` / `voice.rs` | `Thought.kt` / `Voice.kt` |
| `voice_delivery.rs` | `VoiceDelivery.kt` |
| `xcap.rs: XcapClient` | `Xcap.kt: XcapClient` (+ `XcapHttp.kt` on JVM) |
| `telemetry.rs` | `Telemetry.kt` |
| `sender_consent.rs` | `SenderConsent.kt: SenderConsent` |
| `chatbot.rs` (interface + fake) | `Chatbot.kt` + `ChatbotHttp.kt` (HTTP on the JVM) |
| `rtt.rs` / `webrtc.rs` (interface + fake) | — (no RTT/WebRTC in Kotlin yet) |
| `transport.rs` / `commands.rs` / `main.rs` | `Transport.kt` / `Commands.kt` / `Main.kt` |
| `tests/core.rs`, `tests/parity.rs`, `tests/sender_consent.rs`, `tests/chatbot.rs`, `tests/rtt.rs`, `tests/webrtc.rs` | `test/CoreTest.kt` |

## Not ported (yet)

- Network cryptography and transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer. A
  transport interface is left (`src/transport.rs`) with an
  in-memory implementation for tests; without crates.io
  dependencies the cryptography cannot be verified by tests here.
- Hardware audio (microphone/speaker, Opus, VAD), ASR
  (Vosk/Moses), HarmoChrono, GUI, Android, QR pairing.
- Real Fish Audio and Piper integration (the synthesizer is an
  interface), voice profiles and sample recording, anti-spam,
  stealth, the satellite link and the IoT catalog/defense
  beyond ID types (the 41-type catalog is complete, satellite
  and owner IoT included), the Mindshare dispatch console as
  such (the radio ID types from the catalog are ported, not
  the console logic), the XCAP client's HTTP transport (the
  client with an in-memory transport is in `src/xcap.rs`; HTTP
  without crates is not ported), the real
  DeepSeek/OpenAI/Ollama chatbot HTTP client (the interface
  and fake are in `src/chatbot.rs`, the real API in Python
  `chatbot.py`; HTTPS/TLS unavailable without crates), the
  telemetry OTLP exporter
  (the allowlist core is in `src/telemetry.rs`), the Offline
  Protocol, Przypał (the separate `przypal/` directory in
  Python), a real WebRTC stack (ICE/DTLS/SRTP; Rust has the
  interface, rules and a fake backend in `src/webrtc.rs`, the
  real optional aiortc backend is in Python).
- Loading the address book from JSON and the flag CLI like in
  Python; the demo CLI uses an example book in code.

This is not a complete 1:1 port of all the Python — it is the
core with the same safety rules, ready to grow.


## Additional rule-by-rule ports (stage 1)

The following Rust modules mirror rules from the corresponding Python modules and have parity tests:

| Python | Rust | Scope |
|---|---|---|
| `opus_codec.py` | `src/opus_codec.rs` | Codec prefix, PCM16 16 kHz/20 ms frame, PCM fallback, decoder-error behavior; real Opus through a backend adapter. |
| `speech_commands.py` | `src/speech_commands.rs` | Streaming ASR adapter, shared command parser, speaker verification before execution. Vosk backend must be connected separately. |
| `sat_telephony.py` | `src/sat_telephony.rs` | Iridium/Globalstar/Inmarsat/Thuraya, E.164 validation, ISN/ESN/MEID and LEO/GEO latency. |
| `tor_transport.py` | `src/tor_transport.rs` | SOCKS5 without auth, .onion addresses, TCP length+payload framing, bounds and exact reads. |
| `offline_heartbeat.py` | `src/offline_heartbeat.rs` | Geospatial math, 30 s TTL, friend+consent, one live send with no queue or retry. |
| `voice_clone.py` | `src/fish_audio.rs` + `src/voice.rs` | Fish Audio MessagePack, RAM-only WAV sample, 120 s cap, consent, MP3 and ffmpeg MP3→PCM adapter. |

Rust is still a staged port, not yet a complete replacement for the entire Python environment. Remaining modules requiring a separate port or adapter include GUI (`gui.py`), X25519 pairing (`pairing.py`), voice profile/embedding (`voice_profiles.py`), a real WebRTC stack (`webrtc_transport.py`), Vosk/Piper/Opus backends, radio dispatch (`mindshare_dispatch.py`), IoT defense (`iot_defense.py`) and hardware integrations. A fake backend is not represented as a real transport, and a trait interface is not a finished backend.

Tests for the ported rules:

```bash
cd rust
cargo test --offline
```

The Fish Audio network adapter `CurlFishAudioTransport` requires the `curl` executable; MP3-to-PCM conversion requires `ffmpeg`. The library does not write the API key or voice sample to disk. A real microphone and Vosk backend are separate adapters.

## Kotlin-to-Rust port and RDZA

The shared Kotlin/JVM core modules have Rust counterparts: address book, call state, chatbot policy, commands, network IDs, RTT, sender consent, session, telemetry, thoughts, transport, voice, voice delivery, WebRTC policy/backend interface and XCAP. The Kotlin CallManager state machine is ported with matching states and transitions in src/kotlin_compat.rdza. Android JNI policy gates live in src/android_ffi.rdza.

RDZA is the project's source extension for Rust syntax. The rdzac driver invokes rustc, and the two new modules are compiled from .rdza through #[path] attributes. Cargo's crate entry points remain .rs bootstrap files. Android builds an arm64-v8a cdylib and calls Rust first for connection/audio policy gates; Kotlin remains the UI and safe fallback. This is not a claim that the entire UI or all platform HTTP/hardware adapters have been rewritten in Rust.
