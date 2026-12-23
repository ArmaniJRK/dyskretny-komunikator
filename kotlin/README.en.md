# Discreet communicator — Kotlin core

[Wersja polska](README.md)

The fourth language of the communicator core, alongside Python (the repo
root), Rust (`rust/`) and Node.js (`node/`). Pure Kotlin/JVM, zero
external dependencies, no Gradle: compilation with `kotlinc` alone.
Why: a native Android app without Termux — the same core
runs on the JVM (desktop/tests/CLI demo) and is shared
with the `android/` app through `sourceSets` in
`android/app/build.gradle` (only `Main.kt`, the JVM CLI demo,
and `XcapHttp.kt` are excluded, because `java.net.http` does not exist on
Android; the app injects its own XCAP transport).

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
`kanal sluchawki|v2k`, `kanal wycisz|wlacz`, `koniec`.
Separate several commands in the arguments with a semicolon.

## Rules and the ID rule (2026-12-23)

The same as in Python/Rust/Node, enforced in code:

- Connection only with a friend from the address book
  (friend+enabled); by default everyone is disabled. Audio only
  after the receiver accepts, hang up at any time. A stranger
  does not interfere with someone else's book — there are no
  remote settings commands.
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

Honestly: the prototype does not read thoughts and contains no real
V2K transmitter — thought sources and the V2K channel are interfaces
for future backends; today text and audio playback work
(in the demo the synthesizer is a fake `FakeSynthesizer`, not a voice clone).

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
- `Xcap.kt`, `XcapHttp.kt` — XCAP client RFC 4825, transport
  injected (in-memory for tests; HTTP via
  `java.net.http` only on the JVM, a separate file), disabled by
  default without configuration and without transport, resource-lists
  and pres-rules (allow only friend+enabled, a server-side allow for
  a stranger does not bypass the book), ETag/If-Match with a 412 error.
  Synchronous API (no coroutines — zero dependencies),
  in the app call it off the UI thread.
- `Telemetry.kt` — core telemetry with an attribute allowlist,
  disabled by default (`COMMUNICATOR_TELEMETRY=1` enables it),
  no content/names/IPs/IDs, no network exporter.
- `Commands.kt`, `Main.kt`, `Transport.kt` — CLI command parser
  (Polish characters and without), CLI demo, in-memory transport.
- Tests `test/CoreTest.kt` — own runner without JUnit:
  ID catalog and formats, book and the ID rule, session/audio after
  acceptance, thought queue, V2K channel/muting, commands,
  telemetry allowlist, XCAP pres-rules.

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
  dogFlag/alertDistanceM fields in the book).
- Root/fakeroot permissions, login tokens, importing
  contacts from messengers, a CLI with flags as in Python;
  the demo CLI uses a sample book in code.
- The `android/` app: the PTT skeleton shares the core through
  sourceSets, but the book in the app, ringing
  with accept/reject, Opus and Bluetooth remain to be finished;
  building the APK requires Android Studio/SDK and was not done here.

## What was tested

- Here, in this environment: kotlinc 2.0.21 + OpenJDK 17
  (portable, downloaded to /tmp, because the system had neither Java nor
  kotlinc), `./run-tests.sh` — core tests pass,
  `./build.sh` and the CLI demo (`ksiazka`, the scenario
  `mysl czesc; odbierz; kanal v2k; kanal wycisz; rozlacz`,
  refusal for the `ewa` contact).
- Not tested: building the `android/` APK (no Android SDK
  in this environment), Kotlin in Termux on the G54, real
  network/audio in the core (they are not here), a real
  IMS/XCAP server (only the in-memory transport), the XCAP HTTP transport
  on a live server.

This is not a complete 1:1 port of all of Python — it is a core
with the same security rules, ready to be expanded
and for use in a native Android app.
