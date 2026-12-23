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
`dodaj adres <id> <ID>`, `dodaj telefon <id> <number>`,
`id telefon <number>`, `koniec`.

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
- CLI commands (`src/commands.rs`, `src/main.rs`): equivalents
  of `zadzwon` (target: id, network address or phone number),
  `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`, `kanal`,
  `dodaj adres`, `dodaj telefon`, `id telefon`.
- XCAP client (`src/xcap.rs`): resource-lists and pres-rules
  mapped to friend+enabled, in-memory transport, ETag/If-Match,
  off by default without configuration. Telemetry
  (`src/telemetry.rs`): the same attribute allowlist as Python,
  off by default, no network.
- Tests (`tests/core.rs` 29 + `tests/parity.rs` 23, 52 total,
  `cargo test --offline`): stranger rejected, no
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
| `communicator.py: parse_thought_command` | `commands.rs` |
| in-memory test transport | `transport.rs` |
| `tests/test_*.py` | `tests/core.rs`, `tests/parity.rs` |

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
| `commands.rs` | `communicator.py: parse_thought_command` |
| `transport.rs` | in-memory test transport |
| `main.rs` / `lib.rs` | CLI / Python modules in the repo root |
| `tests/core.rs`, `tests/parity.rs` | `tests/test_*.py` |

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
| `transport.rs` / `commands.rs` / `main.rs` | `Transport.kt` / `Commands.kt` / `Main.kt` |
| `tests/core.rs`, `tests/parity.rs` | `test/CoreTest.kt` |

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
  without crates is not ported), the telemetry OTLP exporter
  (the allowlist core is in `src/telemetry.rs`), the Offline
  Protocol, Przypał (the separate `przypal/` directory in
  Python).
- Loading the address book from JSON and the flag CLI like in
  Python; the demo CLI uses an example book in code.

This is not a complete 1:1 port of all the Python — it is the
core with the same safety rules, ready to grow.
