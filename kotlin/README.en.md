# Discreet communicator — Kotlin core

[Wersja polska](README.md)

The fourth language of the communicator core, alongside Python (the repo
root), Rust (`rust/`) and Node.js (`node/`). Pure Kotlin/JVM, zero
external dependencies, no Gradle: compilation with `kotlinc` alone.
Why: a native Android app without Termux — the same core
runs on the JVM (desktop/tests/CLI demo) and is shared
with the `android/` app through `sourceSets` in
`android/app/build.gradle` (only `Main.kt`, the JVM CLI demo,
and `XcapHttp.kt` and `ChatbotHttp.kt` are excluded, because
`java.net.http` does not exist on Android; the app injects its own
XCAP transport and its own chatbot backend).

```bash
cd kotlin
./run-tests.sh        # core tests (own runner, no JUnit)
./build.sh            # CLI demo to build/komunikator-kotlin.jar
java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar ksiazka
java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar "mysl czesc; odbierz; rozlacz"
# on the phone in Termux: pkg install kotlin openjdk-17
```

Requires JDK 17+ and `kotlinc` in PATH. The CLI demo has a sample
address book (Armani/Bakita/Ewa/Jan) and commands like Node/Rust:
`ksiazka`, `zadzwon do <id|adres|numer>`, `odbierz`, `odrzuc`,
`rozlacz`, `mysl <tekst>`, `powiedz <tekst>`,
`wiadomosc [do <cel>] <tekst>`, `dodaj adres <id> <adres>`,
`dodaj telefon <id> <numer>`, `id telefon <numer>`,
`id adres <adres>`, `dodaj <id> [nazwa] [znajomy]`, `usun <id>`,
`kanal sluchawki|v2k`, `kanal wycisz|wlacz`, `zgoda`,
`zgoda wlacz|wylacz [kanal]`, `chatbot status`,
`chatbot wlacz|wylacz`, `chatbot <tekst>`,
`wiadomosc do chatbota <tekst>`, `rtt wlacz|wylacz|status`,
`rtt <tekst>`, `koniec`.
Separate several commands in the arguments with a semicolon.

## Rules and the ID rule (2026-12-23)

The same as in Python/Rust/Node, enforced in code:

- Connection only with a friend from the address book
  (friend+enabled); by default everyone is disabled. Audio only
  after the receiver accepts, hang up at any time. A stranger
  does not interfere with someone else's book — there are no
  remote settings commands.
- The owner/root is always local: every user is the "Armani" of
  their own system (the demo book has Armani as the example local
  owner), there is no global administrator, and nobody from
  outside has ROOT_PERMISSION in someone else's system.
- A user's primary ID is a network address from the catalog of 41
  ID types (`ID_TYPE_CATALOG` in `NetworkId.kt`: MAC/IP/pager-
  capcode/FLEX/two-tone/APRS/Meshtastic/LoRa/Bluetooth/Zigbee/
  Thread/NFC/RFID/IMSI/ICCID/IMEI/satellite/SIP/XCAP/radio/
  owner's IoT) — like a pager without a phone number: the account
  and the book entry work without a phone. Each type has format
  validation and a canonical form the same as in Python/Rust/Node.
  An ID alone does not give a stranger the right to connect, and
  the ID does not go into telemetry (allowlist in `Telemetry.kt`).
- A phone number is an optional alternative ID: your own via
  `id telefon <numer>`, on a contact via
  `dodaj telefon <id> <numer>`, recognition/connecting by number
  as by network address. E.164 normalization, a Polish 9-digit
  shorthand gets +48, an invalid number is rejected. A phone
  is never required and does not replace the network address
  (`setNetworkId` rejects `phone:`/`msisdn:`). The old record
  `networkId = "phone:+48..."` migrates to the `phone` field.

## Sender consent gate (`SenderConsent.kt`)

No outgoing transmission from the user without their consent,
enforced before the transport:

- An explicit command from the local owner (`zadzwon`, `mysl`,
  `wiadomosc`, `powiedz`, `odbierz`/`odrzuc`/`rozlacz`) is consent
  for that one transmission (`ExplicitPermit` is single-use); it
  enables nothing in the background. A thought from an explicit
  command waiting in the queue for the receiver's acceptance is
  that one transmission.
- Automatic/background transmissions need a separate, conscious
  channel enable and are off by default: `kolejka` (thoughts from
  an automatic/file source, delivered later), `ponowna` (resend/
  redial), `telemetria`, `xcap`, `sygnalizacja` (automatic
  ringing/busy replies to an incoming invite; without it the bell
  works locally and the owner decides explicitly with
  `odbierz`/`odrzuc`).
- CLI: `zgoda` (status), `zgoda wlacz [kanal]`,
  `zgoda wylacz [kanal]` (no channel = all). Disabling clears the
  thought queue and nothing resumes silently: consent state is
  not persisted in the core (a new process = background off), and
  re-enabling does not restore the queue.
- Telemetry has a double gate: enabling it alone
  (`COMMUNICATOR_TELEMETRY=1`/`enabled`) without `zgoda wlacz
  telemetria` sends nothing. XCAP likewise: server configuration
  alone without `zgoda wlacz xcap` sends no request. Only the
  local owner opens the gate; there is no remote consent command.

## Chatbot (`Chatbot.kt`, `ChatbotHttp.kt`)

The chatbot (e.g. DeepSeek) as a clearly marked bot, not a human
and not a friend: id `chatbot`, label "Chatbot (bot, nie
człowiek)" (bot, not a human), outside the address book (it
cannot be added as a friend or called; in `ksiazka` it is a
separate line outside the book). Off by default; only the local
owner enables/disables it (`chatbot wlacz|wylacz`), there is no
remote enable command. Conversation only at the user's
initiative: `chatbot <tekst>` or `wiadomosc do chatbota <tekst>`;
the bot never writes or calls first (enabling sends nothing,
there is no poll or timer) and has no access to the book,
location or other conversations — only this conversation's
history goes to the backend, kept only in session memory and
cleared on `chatbot wylacz`. A question is at most 1000
characters. `ask()` requires an explicit sender-consent token
for exactly that content to the recipient `chatbot` (one explicit
CLI command = one single-use token); without a token or with a
token for other content it blocks and nothing goes out. The reply
is marked as the chatbot and its voice is `system_tts`, never the
user's cloned voice. On enabling, the owner gets a warning: an
external backend = the content leaves the device to an external
provider, local Ollama = the content stays on the device/local
network.

The backend is the `ChatbotBackend` interface (a
`FakeChatbotBackend` fake for tests, no network). Real HTTP is in
`ChatbotHttp.kt`, JVM only (`java.net.http` like `XcapHttp.kt`):
an OpenAI-compatible backend for DeepSeek — `DEEPSEEK_API_KEY`
from the env, model `deepseek-chat`, a configurable endpoint
(`DEEPSEEK_API_URL`, model `DEEPSEEK_MODEL`) — and local Ollama
(`OLLAMA_HOST`, `OLLAMA_MODEL`, no key); choose directly with
`COMMUNICATOR_CHATBOT_BACKEND=deepseek|ollama`. Without a key the
external backend is unavailable with a clear reason and
`chatbot wlacz` refuses; the key never goes into logs, status or
errors (an HTTP error shows only the status code). NOTE
`android/`: `ChatbotHttp.kt` must be excluded from the app
sources the same way as `XcapHttp.kt` (sourceSets in
`android/app/build.gradle`) with its own backend injected;
`Chatbot.kt` itself is pure and also runs on Android. Backend
calls are synchronous; in the app call them off the UI thread.

Honestly: the prototype does not read thoughts and contains no real
V2K transmitter — thought sources and the V2K channel are interfaces
for future backends; today text and audio playback work
(in the demo the synthesizer is a fake `FakeSynthesizer`, not a voice clone).

## RTT — real-time text (`Rtt.kt`)

Real-Time Text like the phone RTT call option: during an
accepted call with a friend, characters appear at the receiver
while typing, not only after the whole message is sent. The
model is RFC 4103 (RTP payload for text conversation), but
this is an own implementation in the communicator protocol
(session control frames), NOT carrier compliance and not the
phone's system RTT.

- Only an active session with a friend after acceptance
  (`Session.audioAllowed`); off by default on both sides.
  Explicitly enabling it (`rtt wlacz`,
  `Session.setRttEnabled(true)`) is the sender's consent for
  this stream (the `SenderConsent.kt` gate); automatic
  background RTT does not exist. Enabling before acceptance
  is an exception and nothing goes out.
- Sending only when both sides enabled RTT (`localEnabled`
  and `peerEnabled`), the call is accepted, and the peer is
  friend+enabled. The receiver disables it on their side
  (`rtt wylacz` sends `rtt_state` with `enabled=false`, the
  sender stops), the sender can also disable at any time;
  disabling stops the stream immediately and clears the
  current text, history and buffers locally.
- Session API: `setRttEnabled(enabled)`,
  `onRttState(enabled)`, `sendRttText(text)` (chunks of at
  most 32 characters, frames `{type: "rtt", callId, seq,
  op: "insert", text}`), `sendRttBackspace(count)`,
  `sendRttNewline()`, `sendRttClear()`,
  `receiveRttFrame(senderSelector, frame)` (a snapshot of the
  current line and history, or null: stranger, no acceptance,
  disabled locally/at the peer, wrong callId, duplicate,
  frame waiting in the reorder buffer), `rttStatus()`.
- Frames: `seq` from 0, operations
  insert/backspace/newline/clear. Receiving: duplicates
  rejected, ordering by buffer (a future frame waits; a gap
  >32 jumps to the oldest). Limits: current line at most
  1000 characters, history at most 100 lines, rate at most
  100 characters/s by the session clock (`setNow`); excess
  is an exception and nothing goes out for that call.
- History lives only in the session: hanging up (`endCall`/
  `onRemoteEnd`), rejecting, ring timeout and `zgoda wylacz`
  reset RTT and clear the history. `rtt.frame` telemetry
  sees only `direction` and `length_bucket`, never content.
  The chatbot is not covered by RTT: the bot replies as a
  whole and is always marked as a bot, not a human.
- CLI: `rtt wlacz|wylacz|status`, `rtt <tekst>` (live +
  newline), plain `rtt` = status. In the CLI demo the peer's
  enable is simulated and marked `[demo]`, like the simulated
  acceptance (`odbierz`).
- `Rtt.kt` is pure Kotlin with no `java.net.http`, so it
  enters `android/` through `sourceSets` like the other core
  files; `android/app/build.gradle` needs no change (only
  `Main.kt`, `XcapHttp.kt`, `ChatbotHttp.kt` are excluded).

## WebRTC — transport interface (`WebRtc.kt`)

Honestly: a real WebRTC stack on the JVM/Android needs an
external library (e.g. `org.webrtc` on Android), and the
Kotlin core has zero dependencies. So this is a backend
interface plus the communicator rules; the app injects the
backend (`Session(webRtcBackend = ...)`, in `android/` e.g.
`org.webrtc`, the counterpart of the optional aiortc in
Python), and tests use `FakeWebRtcBackend`. Without a
backend WebRTC is unavailable with a clear reason and
nothing goes out. `WebRtc.kt` is pure Kotlin with no
`java.net.http`, so it enters `android/` through
`sourceSets` like the other core files.

- STUN/TURN configuration only from the user
  (`WebRtcConfig`/`IceServer`): by default the ICE server
  list is empty (host/LAN candidates only), no stranger/
  public STUN server is hardcoded or used silently. TURN
  credentials (username/credential) never reach the status
  or `toString`.
- SDP/ICE signaling (offer/answer/ice, maps
  `{type: "webrtc", callId, kind, sdp|candidate}`) only to a
  friend from the book (friend+enabled) and only after call
  acceptance; before acceptance and for a stranger it blocks
  and nothing goes out, signaling from a stranger is
  rejected. API: `session.webRtc.enable()`,
  `createOfferAndSend()`,
  `receiveSignal(senderSelector, message)` (an offer returns
  and sends an answer), `sendAudioFrame(pcm)`, `close()`,
  `statusText()`.
- Sender consent gate: off by default, explicit enabling by
  the local owner is consent for this stream in this call;
  the backend's ICE candidates go out only within that
  enabling, `zgoda wylacz` closes WebRTC, hanging up too.
  There is no remote enable command.
- Remote audio is delivered through the receiver channel
  (`VoiceDeliveryRouter`: headphones/V2K, receiver muting
  blocks with no silent fallback). SDP and ICE candidates
  may contain IP addresses: they never reach telemetry or
  the status. Backend calls are synchronous; in the app call
  them off the UI thread.

## Ported

Modules in `src/main/kotlin/pl/armani/komunikator/core/`:

- `NetworkId.kt` — catalog of 41 ID types, `normalizeNetworkId`,
  `normalizePhoneNumber`, `normalizeSatelliteId`,
  `normalizeIotId`, `networkIdType`, `isPrimaryNetworkId`,
  aliases `capcode:`/`deveui:`/`ble:`.
- `AddressBook.kt` — `Relation`, `User` (enabled false by
  default, networkId primary, phone alternative, dogFlag,
  alertDistanceM), `AddressBook` (requireFriend,
  resolveSelection by id/address/number, uniqueness of address
  and phone, `phone:` migration, `toMap`/`fromMap` instead of JSON —
  zero dependencies, so no JSON parser).
- `Call.kt`, `Session.kt` — state machine
  idle/ringing/incoming/active/ended, calling only a
  friend, accept/reject, timeout, audio frames only
  after acceptance (before it an exception, as in Node), text
  messages only to friends (limit 1000 characters).
- `Thought.kt`, `Voice.kt` — thought sources (typed/file/external
  placeholder), validation (non-empty, max. 1000), queue limit
  20 and timeout 120 s before acceptance, the sender's voice
  synthesizer as an interface (placeholder/fake, no real Fish/Piper).
- `VoiceDelivery.kt` — the receiver's headphones/V2K channel as a
  backend interface, channel selection, muting by the receiver
  at any time, a disabled channel blocks with no silent
  fallback, no V2K backend → fallback to headphones, the gate
  friend + acceptance + switch.
- `SenderConsent.kt` — the sender consent gate: an explicit
  command = one transmission, background channels (queue/resend/
  telemetry/XCAP/signaling) off by default, `zgoda wlacz|wylacz`
  in the CLI, disabling clears the thought queue.
- `Xcap.kt`, `XcapHttp.kt` — XCAP client RFC 4825, transport
  injected (in-memory for tests; HTTP via
  `java.net.http` only on the JVM, a separate file), disabled by
  default without configuration, without transport and without
  sender consent (the XCAP channel), resource-lists
  and pres-rules (allow only friend+enabled, a server-side allow for
  a stranger does not bypass the book), ETag/If-Match with a 412 error.
  Synchronous API (no coroutines — zero dependencies),
  in the app call it off the UI thread.
- `Telemetry.kt` — core telemetry with an attribute allowlist,
  disabled by default; records go out only with telemetry enabled
  and the `telemetria` consent channel on, no content/names/IPs/
  IDs, no network exporter.
- `Chatbot.kt`, `ChatbotHttp.kt` — the chatbot as a marked bot
  outside the book (off by default, only the owner's `ask()` with
  a consent token for exactly that content, session-only history
  cleared on disable, `system_tts` replies); the backend as an
  interface plus a fake, OpenAI-compatible/DeepSeek HTTP
  (`DEEPSEEK_API_KEY` from the env, `deepseek-chat`) and Ollama
  on the JVM only in a separate file, unavailable with a reason
  without a key.
- `Rtt.kt` — RTT (real-time text character by character, the
  RFC 4103 model, not carrier compliance): the session
  channel local/peerEnabled, seq frames
  insert/backspace/newline/clear, reorder buffer and
  duplicates, limits 32/1000/100/100 per s, session-only
  history; API in `Session.kt`, `rtt ...` commands.
- `WebRtc.kt` — the WebRTC interface: ICE configuration only
  from the user (empty by default), offer/answer/ice
  signaling only to a friend after acceptance, the sender
  consent gate, the receiver channel for remote audio,
  closing on `zgoda wylacz`; an injected backend plus
  `FakeWebRtcBackend`, the real stack (org.webrtc) outside
  the core.
- `Commands.kt`, `Main.kt`, `Transport.kt` — CLI command parser
  (Polish characters and without), CLI demo, in-memory transport.
- Tests `test/CoreTest.kt` — own runner without JUnit:
  ID catalog and formats, book and the ID rule, session/audio after
  acceptance, thought queue, V2K channel/muting, commands,
  telemetry allowlist, XCAP pres-rules, the sender consent gate
  (automatic without consent blocked, explicit passes, disabling
  clears the queue, telemetry/XCAP silent without consent), the
  chatbot on a fake backend with no network (off by default,
  never writes first, reply marked, unavailable without a key,
  consent blocks, history cleared, overlong text, the key kept
  out of status/errors), RTT (live characters before the end,
  blocked before acceptance, stranger rejected, disabling by
  receiver and sender, duplicates/ordering, clearing after
  hangup and `zgoda wylacz`, rate/line/history limits,
  telemetry without content), WebRTC on a fake backend (no
  default ICE servers, blocked before acceptance/for a
  stranger/without consent, offer/answer/ice, remote audio
  through the receiver channel, closing on `zgoda wylacz`).

## Kotlin translation tables

The core exists in four languages and translations work
both ways between every pair — twelve directions.
Here are the six directions with Kotlin; Py2node/Node2py/Rust2node/
Node2rust are in [`../node/README.en.md`](../node/README.en.md),
Py2rust/Rust2py in [`../rust/README.en.md`](../rust/README.en.md),
the combined table in the main [`../README.en.md`](../README.en.md).

### Kotlin2py table

| Kotlin (`kotlin/.../core/`) | Python |
|---|---|
| `NetworkId.kt: normalizeNetworkId`, catalog of 41 types | `communicator.py: normalize_network_id`, `ID_TYPE_CATALOG` |
| `NetworkId.kt: normalizeSatelliteId` | `sat_telephony.py: normalize_satellite_id` |
| `NetworkId.kt: normalizeIotId` | `iot_catalog.py: normalize_iot_id` |
| `NetworkId.kt: normalizePhoneNumber` | `communicator.py: _normalize_phone` |
| `AddressBook.kt: AddressBook/User/Relation` | `communicator.py: AddressBook/UserProfile/Relation` |
| `Call.kt: CallManager` | `communicator.py: CallManager` |
| `Session.kt: Session` | `communicator.py: Communicator` (session core) |
| `Thought.kt: ThoughtQueue`, thought sources | `thought_voice.py: ThoughtVoicePipeline`, `ThoughtSource` |
| `Voice.kt: SenderVoiceProfile` | `voice_clone.py` (synthesis interface) |
| `VoiceDelivery.kt` | `voice_delivery.py` (the same names) |
| `Xcap.kt: XcapClient` | `xcap.py: XcapClient` |
| `Telemetry.kt: Telemetry`, allowlist | `telemetry.py: Telemetry`, allowlist |
| `SenderConsent.kt: SenderConsent`, background channels, `zgoda wlacz|wylacz` | `sender_consent.py`: the same rule (explicit command = one transmission, background off by default) |
| `Chatbot.kt: Chatbot/ChatbotBackend`, `ChatbotHttp.kt` (DeepSeek/Ollama, JVM) | `chatbot.py`: a bot outside the book, off by default, a consent token per content |
| `Rtt.kt: RttChannel/RttFrame`, the RTT API in `Session.kt`, `rtt wlacz|wylacz|status`, `rtt <tekst>` | `rtt.py: RttChannel/RttFrame`, the same specification (both sides, acceptance, limits, session history) |
| `WebRtc.kt: WebRtcTransport/WebRtcBackend/WebRtcConfig`, `session.webRtc` | `webrtc_transport.py`: interface + optional aiortc, ICE only from the user, signaling after acceptance |
| `Commands.kt: parseCommand/helpText` | `communicator.py: parse_thought_command/command_help_text` |
| `Transport.kt: InMemoryTransport` | in-memory transport for tests in Python |
| `test/CoreTest.kt` | `tests/test_*.py` |

### Py2kotlin table (the inverse of Kotlin2py)

Python is the reference implementation and has everything from the
Kotlin core and more (network cryptography, GUI, ASR, Fish/Piper/
sherpa, Przypał). The Python core returns to Kotlin module by module
per the Kotlin2py table read right to left; format
differences: the book `toMap`/`fromMap` instead of JSON, XCAP
synchronous with an injected transport, telemetry without an
OTLP exporter.

### Kotlin2rust table

| Kotlin (`kotlin/.../core/`) | Rust (`rust/src/`) |
|---|---|
| `AddressBook.kt` | `address_book.rs` |
| `NetworkId.kt` (catalog of 41 types) | `network_id.rs` (catalog of 41 types) |
| `Call.kt` | `call.rs` |
| `Session.kt` | `session.rs` |
| `Thought.kt` | `thought.rs` |
| `Voice.kt` | `voice.rs` |
| `VoiceDelivery.kt` | `voice_delivery.rs` |
| `Xcap.kt: XcapClient` | `xcap.rs: XcapClient` (in-memory transport; HTTP without crates not ported) |
| `Telemetry.kt: Telemetry` | `telemetry.rs: Telemetry` |
| `SenderConsent.kt: SenderConsent` | `sender_consent.rs` |
| `Chatbot.kt`, `ChatbotHttp.kt` | `chatbot.rs` (interface + fake; HTTP without crates not ported) |
| `Transport.kt` | `transport.rs` |
| `Commands.kt` | `commands.rs` |
| `Main.kt` | `main.rs` |
| `test/CoreTest.kt` | `tests/core.rs`, `tests/parity.rs` |

### Rust2kotlin table (the inverse of Kotlin2rust)

Module by module per the Kotlin2rust table right to left, the same
rules and canonical ID formats. Differences: Kotlin additionally has
an XCAP HTTP transport on the JVM (`XcapHttp.kt`), Rust has it
not ported without crates; both cores zero dependencies.

### Kotlin2node table

| Kotlin (`kotlin/.../core/`) | Node (`node/src/`) |
|---|---|
| `NetworkId.kt` | `network-id.js` (catalog of 41 types, the same formats) |
| `AddressBook.kt` | `address-book.js` (`toMap`/`fromMap` instead of toJSON/fromJSON) |
| `Call.kt` | `call.js` |
| `Session.kt` | `session.js` |
| `Thought.kt` | `thought.js` |
| `Voice.kt` | `voice.js` |
| `VoiceDelivery.kt` | `voice-delivery.js` |
| `Xcap.kt: XcapClient` | `xcap.js: XcapClient` (Kotlin synchronous, Node async) |
| `Telemetry.kt` | `telemetry.js` |
| `SenderConsent.kt` | `sender-consent.js` |
| `Chatbot.kt`, `ChatbotHttp.kt` | `chatbot.js` |
| `Transport.kt` | `transport.js` |
| `Commands.kt` | `commands.js` |
| `Main.kt` | `main.js` |
| `test/CoreTest.kt` | `test/core.test.js`, `test/parity.test.js` |

### Node2kotlin table (the inverse of Kotlin2node)

Module by module per the Kotlin2node table right to left.
Differences: XCAP in Node async (fetch), in Kotlin synchronous
with an injected transport; the book in Node toJSON/fromJSON,
in Kotlin toMap/fromMap; Node telemetry additionally has
opentelemetry.js in the GUI (`js/`), the Kotlin core only the allowlist.

## Not ported (yet)

- Network cryptography and transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer,
  stealth. Left as a transport interface with an in-memory
  implementation. The `android/` skeleton has its own UDP/AES-GCM PTT,
  not yet connected to the core `Session`.
- Hardware audio (microphone/speaker, Opus, VAD) in the core,
  ASR (Vosk/Moses), HarmoChrono, GUI, QR pairing.
- Real Fish Audio, Piper TTS and sherpa-onnx integration
  (the synthesizer is an interface with a fake), voice profiles
  and sample recording, antispam, the telemetry OTLP exporter,
  the satellite link and the Mindshare dispatch console as such,
  the IoT catalog and defense beyond ID types, Offline Protocol,
  Przypał (a separate `przypal/` directory in Python; here only the
  dogFlag/alertDistanceM fields in the book). Root permissions are
  the local owner's (no global administrator); the Kotlin core has
  no separate root/fakeroot model and no remote consent command.
- Login tokens, importing
  contacts from messengers, a CLI with flags as in Python;
  the demo CLI uses a sample book in code.
- A real WebRTC stack (org.webrtc/aiortc) and carrier system
  RTT: the core has the WebRTC interface with the rules and
  its own RTT in the session protocol, without carrier
  compliance. Rust and Node do not have RTT or WebRTC yet.
- The `android/` app: the skeleton with an on-screen PTT button
  shares the core through sourceSets, but the book in the app,
  ringing with accept/reject, a physical PTT button, Bluetooth
  audio handling (today only the permission) and Opus in the app
  (today PCM) remain to be finished; building the APK requires
  Android Studio/SDK and was not done here.

## What was tested

- Here, in this environment: kotlinc 2.0.21 + OpenJDK 17
  (portable, downloaded to /tmp, because the system had neither Java nor
  kotlinc), `./run-tests.sh` — core tests pass (490 assertions,
  including the sender consent gate, the chatbot on a fake
  backend with no network, RTT and WebRTC on a fake backend),
  `./build.sh` and the CLI demo
  (`ksiazka` with the chatbot line outside the book, the scenario
  `mysl czesc; odbierz; kanal v2k; kanal wycisz; rozlacz`, refusal
  for the `ewa` contact, `zgoda; mysl czesc; zgoda wylacz;
  odbierz; rozlacz`, `chatbot status; chatbot wlacz` without a
  key = unavailable with a reason, `zadzwon do chatbot` refused,
  `chatbot wlacz` with `OLLAMA_MODEL` = the local-backend
  warning, `zadzwon do bakita; odbierz; rtt wlacz;
  rtt czesc bakita; rtt status; rtt wylacz; rozlacz`, plain
  `rtt wlacz` before acceptance = refused with a reason).
- Not tested: building the `android/` APK (no Android SDK
  in this environment), Kotlin in Termux on the G54, real
  network/audio in the core (they are not here), a real
  IMS/XCAP server (only the in-memory transport), the XCAP HTTP transport
  on a live server, real DeepSeek/Ollama (the chatbot was tested
  on a fake and an injected HTTP transport with no network),
  excluding `ChatbotHttp.kt` in `android/` (the `android/` files
  were not touched here), a real WebRTC backend (org.webrtc)
  and a connection through a real user STUN/TURN server, RTT
  with a carrier/the phone's system RTT (this is an own
  session protocol, the RFC 4103 model).

This is not a complete 1:1 port of all of Python — it is a core
with the same security rules, ready to be expanded
and for use in a native Android app.
