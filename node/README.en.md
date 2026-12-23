# Discreet communicator — Node.js port

[Wersja polska](README.md)

A port of the communicator core from Python to Node.js, in its own
`node/` directory of the repository — another core next to the Rust
port (`rust/`). Only `node:` modules, zero external dependencies,
Node >= 18, ES modules (`"type": "module"`). Runs offline, with no
network and no hardware audio:

```bash
cd node
node --test                 # or: npm test
node src/main.js ksiazka
node src/main.js zadzwon do bakita
node src/main.js "mysl czesc; odbierz; rozlacz"
node src/main.js            # stdin REPL, koniec quits
```

On a phone (Termux): `pkg install nodejs`, then the same
`cd node && node --test` / `node src/main.js`.

The CLI demo has an example address book (Armani/Bakita/Ewa/Jan)
and commands: `ksiazka` (book), `zadzwon do <id|address|number>`
(call), `odbierz`/`odrzuc`/`rozlacz` (accept/reject/hang up),
`mysl <text>` (thought), `powiedz <text>` (say),
`wiadomosc [do <target>] <text>` (text message),
`dodaj adres <id> <address>`, `dodaj telefon <id> <number>`,
`id telefon <number>`, `id adres <address>`,
`dodaj <id> [name] [znajomy]`, `usun <id>`,
`kanal sluchawki|v2k` (headphones/V2K channel),
`kanal wycisz|wlacz` (mute/unmute), `koniec` (quit).
Separate several argument commands with semicolons.

## Rules and the ID rule (2026-12-23)

- Connect only with a friend from the address book
  (friend+enabled); everyone is disabled by default. Audio only
  after the receiver accepts; hang up at any time. A stranger
  cannot interfere with someone else's book — there are no remote
  settings commands.
- A user's primary ID is a network address from the ID type
  catalog below (MAC/IP/pager-capcode/FLEX/two-tone/APRS/
  Meshtastic/LoRa/Bluetooth/Zigbee/Thread/NFC/RFID/IMSI/ICCID/
  IMEI/SIP/XCAP/radio) — like a pager with no phone number: the account
  and the book entry work without a phone. Every type has format
  validation and one canonical form (the same as in Python and
  Rust). An ID alone never lets a stranger connect — friend+enabled
  and receiver acceptance unchanged, and IDs never enter telemetry
  (this port has no telemetry).
- A phone number is an optional alternative ID: a user may set
  their own number (`id telefon <number>`), someone else may store
  it on the contact (`dodaj telefon <id> <number>`) and recognize/
  call by number exactly as by network address
  (`zadzwon do +48 600 100 200`). E.164 normalization, a Polish
  9-digit shortcut gets the +48 prefix, an invalid number is
  rejected. A phone is never required, never replaces the network
  address (`setNetworkId` rejects `phone:`/`msisdn:`), and a number
  alone never lets a stranger connect — friend+enabled unchanged.
  A legacy `networkId: "phone:+48..."` is migrated to the `phone`
  field on load.

Honestly: the prototype does not read thoughts and contains no
real V2K transmitter — thought sources and the V2K channel are
interfaces for future backends; today text and audio playback work
(in the demo the synthesizer is a `FakeSynthesizer` stub, not a
voice clone).

## ID type catalog

`ID_TYPE_CATALOG` (`{type, description, example}`) and
`listNetworkIdTypes()` in `src/network-id.js`. Input aliases
`capcode:`/`deveui:`/`ble:` normalize to `pager:`/`lora:`/
`bluetooth:`. Every type except `phone`/`msisdn` can be the
primary network address (`isPrimaryNetworkId`).

| Type | Canonical example | Format |
|---|---|---|
| `mac` | `AA:BB:CC:DD:EE:FF` | MAC address (also `mac:`) |
| `ip` | `192.168.1.20` | IPv4/IPv6 (also `ip:`) |
| `pager` | `pager:0123456` | POCSAG capcode/RIC, 1-7 digits, leading zeros kept (alias `capcode:`) |
| `flex` | `flex:1234567890` | FLEX address, 7-10 digits |
| `twotone` | `twotone:871-1050` | tone pair 250-3500 Hz, max 1 decimal place, no trailing `.0`, A != B |
| `aprs` | `aprs:SP3ABC-9` | callsign 3-7 alphanumeric chars with at least one digit, optional SSID 0-15, uppercase |
| `meshtastic` | `meshtastic:!a1b2c3d4` | node ID, 8 hex, input with or without `!`, lowercase |
| `lora` | `lora:70B3D57ED0001234` | DevEUI, 16 hex uppercase, `:`/`-` separators removed (alias `deveui:`) |
| `bluetooth` | `bluetooth:AA:BB:CC:DD:EE:FF` | Bluetooth/BLE MAC (alias `ble:`) |
| `zigbee` | `zigbee:00124B0001ABCDEF` | EUI-64, 16 hex uppercase |
| `thread` | `thread:00124B0001ABCDEF` | EUI-64, 16 hex uppercase |
| `nfc` | `nfc:04A1B2C3` | UID, 8/14/20 hex uppercase |
| `rfid` | `rfid:E20000112233445566778899` | EPC, 24 hex uppercase (also 16 and 32) |
| `imsi` | `imsi:260010123456789` | 14-15 digits |
| `iccid` | `iccid:8948001234567890120` | 19-20 digits, Luhn |
| `imei` | `imei:356938035643809` | 15 digits, Luhn |
| `sip` | `sip:armani@pbx.local` | SIP address |
| `xcap` | `xcap:armani@example.com` | XCAP address (RFC 4825), lowercase domain, max 45 chars |
| `p25` | `p25:1234567` | P25 Unit ID 1..16777215 (decimal or `0x`) |
| `mdc1200` | `mdc1200:1A2B` | ANI, 4 hex uppercase |
| `fleetsync` | `fleetsync:100-1234` | fleet-unit (1-3 digits - 1-4 digits) |
| `nxdn` | `nxdn:1234` | number > 0, max 8 digits |
| `dmr` | `dmr:2601234` | number > 0, max 8 digits |
| `satphone` | `satphone:+881612345678` | satellite number of any network (Iridium/Globalstar/Inmarsat/Thuraya) |
| `iridium`/`globalstar`/`inmarsat`/`thuraya` | `iridium:+881612345678` | a specific network's number, another network's rejected |
| `isn`/`esn`/`meid` | `isn:123456789` | ISN 9-15 digits, ESN 8 hex, MEID 14 hex |
| `mqtt`/`coap`/`onvif`/`upnp`/`telnet` | `mqtt:broker.local` | owner IoT device host[:port], default port omitted |
| `rtsp` | `rtsp:kamera.local/stream1` | owner RTSP camera host[:port][/path] |
| `modbus`/`bacnet` | `modbus:plc.local/1` | Modbus unit 0-247, BACnet instance 0-4194303 |
| `phone` | `phone:+48600100200` | alternative ID only |
| `msisdn` | `msisdn:+48600100200` | alternative ID only |

## Ported

- Identifiers (`src/network-id.js`): the ID type catalog
  `ID_TYPE_CATALOG` + `listNetworkIdTypes()` and
  `normalizeNetworkId` with format validation for every type in
  the table above (MAC, IPv4/IPv6, `pager:`/`capcode:` with
  leading zeros kept, `flex:`, `twotone:`, `aprs:`,
  `meshtastic:`, `lora:`/`deveui:`, `bluetooth:`/`ble:`,
  `zigbee:`, `thread:`, `nfc:`, `rfid:`, IMSI, ICCID/IMEI with
  Luhn, SIP, `xcap:`, `p25:`, `mdc1200:`, `fleetsync:`, `nxdn:`, `dmr:`,
  `phone:`/`msisdn:` as the alternative type),
  `normalizePhoneNumber` (E.164, Polish shortcut),
  `isPrimaryNetworkId` (false for phone/msisdn), `networkIdType`
  (canonical type, no aliases). The address book works with the
  new types with no rule changes: `setNetworkId` accepts them
  (still rejects phone), `findByNetworkId`/`resolveSelection`
  recognize capcode, APRS, Meshtastic, Bluetooth etc. like MAC.
- Address book (`src/address-book.js`): `Relation`, `User`
  (id, displayName, relation, enabled default false, primary
  networkId, alternative phone, dogFlag, alertDistanceM),
  `AddressBook` (selfUser, users, addUser with reserved all/noone,
  removeUser, get, setNetworkId rejects phone/msisdn, setPhone
  for self and contact, findByNetworkId, findByPhone,
  requireFriend, resolveSelection: all/noone/id/network
  address/phone number, networkId and phone uniqueness,
  `phone:` -> phone migration, toJSON/fromJSON).
- Call and session (`src/call.js`, `src/session.js`): state
  machine idle/ringing/incoming/active/ended, calling friends
  only, accept/reject, ring timeout, audio frames sent/received
  only after acceptance, hang up at any time, text messages to
  friends only (1000-char limit, does not open audio).
- Thought flow (`src/thought.js`, `src/voice.js`): thought source
  as an interface (typed/file/external placeholder), text
  validation (non-empty, max 1000), queue limit 20 and 120 s
  timeout before acceptance, after acceptance synthesis through
  the sender-voice synthesizer interface (placeholder/fake, no
  real Fish/Piper), delivery through the receiver's channel.
- Receiver voice channel (`src/voice-delivery.js`):
  headphones/V2K as a backend interface, channel selection,
  mute/unmute by the receiver at any time, a disabled channel
  blocks with no silent fallback, no V2K backend -> fallback to
  headphones, friend + acceptance + switch gate.
- CLI commands (`src/commands.js`, `src/main.js`) and an in-memory
  transport for tests/demo (`src/transport.js`).
- XCAP (`src/xcap.js`): RFC 4825 client with an injected
  transport (in-memory for tests, HTTP via built-in fetch),
  disabled by default without configuration, resource-lists and
  pres-rules (allow only friend+enabled) — see the XCAP section.
- Tests (`test/core.test.js`, `node:test` + `node:assert`):
  stranger rejected, no audio before acceptance, thought delivered
  after acceptance, muted V2K channel blocks, empty thought text
  rejected, user with no phone on MAC only, contact by phone
  number, bad number rejected, number does not let a stranger
  connect, pager/capcode, valid and invalid formats of the new ID
  types, the type catalog, contact by capcode like by MAC, lookup
  by APRS/Meshtastic/Bluetooth, stranger with only a capcode
  rejected, thought queue/timeout, command parser. XCAP tests
  (`test/xcap.test.js`): xcap ID validation, no configuration =
  disabled with zero transport calls, contact-list round-trip,
  pres-rules reject strangers, HTTP transport on a fetch stub.

## XCAP (RFC 4825)

The XCAP client in `src/xcap.js`, ID type `xcap:user@domain`
(lowercase domain, max 45 chars, same format as Python). Disabled
by default: without deliberate configuration (server URL + user)
it does nothing and never calls the transport, and nothing is
sent without an explicit `get*`/`put*` call — no auto-sync, IDs
never enter telemetry.

```js
import { XcapClient } from './src/index.js';
const xcap = new XcapClient({
  serverUrl: 'https://xcap.example.com/xcap-root',
  user: 'xcap:armani@example.com',
  // transport optional: HTTP via fetch by default (Node >= 18);
  // InMemoryXcapTransport for tests
});
await xcap.putResourceLists([{ uri: 'sip:bakita@example.com', displayName: 'Bakita' }]);
const contacts = await xcap.getResourceLists();
await xcap.putPresRulesFromAddressBook(book); // allow only friend+enabled
const rules = await xcap.getPresRules();
```

Operations: `getDocument`/`putDocument` (any AUID, ETag/If-Match),
`getResourceLists`/`putResourceLists` (resource-lists, RFC 4826),
`getPresRules`/`putPresRules`/`putPresRulesFromAddressBook`
(pres-rules, RFC 5025). Pres-rules map onto friend+enabled: allow
only for an active friend; acquaintance/disabled/blocked/stranger
is denied, and a server allow rule for a stranger does not bypass
the address book (`presRulesAllow(rules, identity, book)`). XML is
built and parsed by a minimal parser for just these two formats
(regex + entity escaping) — not a general XML parser. Limitation:
a real IMS/XCAP server is untested; tests use the in-memory
transport and a fetch stub.

## Py2node table

| Python | Node |
|---|---|
| `communicator.py: normalize_network_id` | `src/network-id.js: normalizeNetworkId` (ID type catalog) |
| `mindshare_dispatch.py: normalize_dispatch_id` | `src/network-id.js` (sip/p25/mdc1200/fleetsync/nxdn/dmr) |
| ID type catalog 2026-12-23 | `src/network-id.js: ID_TYPE_CATALOG`, `listNetworkIdTypes` |
| XCAP resource-lists/pres-rules (RFC 4825) | `src/xcap.js: XcapClient` |
| `communicator.py: _normalize_phone` | `src/network-id.js: normalizePhoneNumber` |
| `communicator.py: network_id_type` | `src/network-id.js: networkIdType` |
| ID rule 2026-12-23 (alternative phone) | `src/network-id.js: isPrimaryNetworkId`, `AddressBook.setPhone` |
| `communicator.py: Relation` | `src/address-book.js: Relation` |
| `communicator.py: UserProfile` | `src/address-book.js: User` (core fields) |
| `communicator.py: AddressBook` | `src/address-book.js: AddressBook` |
| `AddressBook.require_friend` / `resolve_selection` | `requireFriend` / `resolveSelection` (also address and number) |
| `AddressBook.set_network_id` | `setNetworkId` (rejects phone/msisdn) |
| `communicator.py: CallManager` | `src/call.js: CallManager` |
| `communicator.py: Communicator` (session core) | `src/session.js: Session` |
| `thought_voice.py: validate_thought_text` | `src/thought.js: validateThoughtText` |
| `thought_voice.py: Typed/File/ExternalThoughtSource` | `src/thought.js: Typed/File/ExternalThoughtSource` |
| `thought_voice.py: ThoughtVoicePipeline` | `src/thought.js: ThoughtQueue` + `Session.sendThought` |
| `voice_delivery.py: HeadphoneChannel/V2KChannel/VoiceDeliveryRouter` | `src/voice-delivery.js` (same names) |
| `voice_clone.py` (synthesis interface) | `src/voice.js: SenderVoiceProfile`, synthesizer interface |
| `communicator.py: parse_thought_command` | `src/commands.js: parseCommand` |
| `communicator.py: command_help_text` | `src/commands.js: helpText` |

## Rust2node table

| Rust (`rust/src/`) | Node (`node/src/`) |
|---|---|
| `address_book.rs` | `address-book.js` (+ ID rule, alternative phone) |
| `network_id.rs` | `network-id.js` (same canonical formats, ID type catalog) |
| `call.rs` (Idle/Calling/Ringing/Connected) | `call.js` (idle/ringing/incoming/active/ended) |
| `session.rs` | `session.js` |
| `thought.rs` | `thought.js` |
| `voice.rs` | `voice.js` (+ `FakeSynthesizer`) |
| `voice_delivery.rs` | `voice-delivery.js` |
| `transport.rs` | `transport.js` |
| `commands.rs` | `commands.js` (+ dodaj adres/telefon, id telefon) |
| `main.rs` | `main.js` (arguments or REPL) |
| `lib.rs` | `index.js` |
| `tests/core.rs` | `test/core.test.js` |


## Node2py table (the reverse of Py2node)

The Node core maps back to Python module by module; Python is
the reference implementation and has everything in the Node
core and more (network cryptography, GUI, ASR, Fish/Piper,
Przypał).

| Node (`node/src/`) | Python |
|---|---|
| `network-id.js: normalizeNetworkId`, 41-type catalog | `communicator.py: normalize_network_id`, `ID_TYPE_CATALOG` |
| `network-id.js: normalizeSatelliteId` | `sat_telephony.py: normalize_satellite_id` |
| `network-id.js: normalizeIotId` | `iot_catalog.py: normalize_iot_id` |
| `network-id.js: normalizePhoneNumber` | `communicator.py: _normalize_phone` |
| `address-book.js: AddressBook/User/Relation` | `communicator.py: AddressBook/UserProfile/Relation` |
| `call.js: CallManager` | `communicator.py: CallManager` |
| `session.js: Session` | `communicator.py: Communicator` (session core) |
| `thought.js: ThoughtQueue`, thought sources | `thought_voice.py: ThoughtVoicePipeline`, `ThoughtSource` |
| `voice.js: SenderVoiceProfile` | `voice_clone.py` (synthesis interface) |
| `voice-delivery.js` | `voice_delivery.py` (same names) |
| `xcap.js: XcapClient` | `xcap.py: XcapClient` |
| `telemetry.js: Telemetry`, allowlist | `telemetry.py: Telemetry`, allowlist |
| `commands.js: parseCommand/helpText` | `communicator.py: parse_thought_command/command_help_text` |
| `transport.js: InMemoryTransport` | in-memory test transport in Python |
| `test/*.test.js` | `tests/test_*.py` |

## Node2rust table (the reverse of Rust2node)

| Node (`node/src/`) | Rust (`rust/src/`) |
|---|---|
| `address-book.js` | `address_book.rs` |
| `network-id.js` (41-type catalog) | `network_id.rs` (41-type catalog) |
| `call.js` | `call.rs` |
| `session.js` | `session.rs` |
| `thought.js` | `thought.rs` |
| `voice.js` | `voice.rs` |
| `voice-delivery.js` | `voice_delivery.rs` |
| `xcap.js: XcapClient` | `xcap.rs: XcapClient` (in-memory transport; HTTP without crates not ported) |
| `telemetry.js: Telemetry` | `telemetry.rs: Telemetry` |
| `transport.js` | `transport.rs` |
| `commands.js` | `commands.rs` |
| `main.js` | `main.rs` |
| `index.js` | `lib.rs` |
| `test/core.test.js`, `test/parity.test.js` | `tests/core.rs`, `tests/parity.rs` |

## Node2kotlin and Kotlin2node tables

The fourth core language is Kotlin (`kotlin/`, pure JVM, zero
dependencies, shared with the `android/` app). The Kotlin2py,
Py2kotlin, Kotlin2rust, Rust2kotlin, Kotlin2node and
Node2kotlin tables live in
[`../kotlin/README.en.md`](../kotlin/README.en.md); here is the
Node2kotlin short form (module for module, same rules and
canonical ID formats; XCAP in Kotlin is synchronous with an
injected transport, the book uses toMap/fromMap instead of
toJSON/fromJSON):

| Node (`node/src/`) | Kotlin (`kotlin/.../core/`) |
|---|---|
| `network-id.js` (41-type catalog) | `NetworkId.kt` |
| `address-book.js` | `AddressBook.kt` |
| `call.js` / `session.js` | `Call.kt` / `Session.kt` |
| `thought.js` / `voice.js` | `Thought.kt` / `Voice.kt` |
| `voice-delivery.js` | `VoiceDelivery.kt` |
| `xcap.js: XcapClient` | `Xcap.kt: XcapClient` (+ `XcapHttp.kt` on JVM) |
| `telemetry.js` | `Telemetry.kt` |
| `transport.js` / `commands.js` / `main.js` | `Transport.kt` / `Commands.kt` / `Main.kt` |
| `test/core.test.js`, `test/parity.test.js` | `test/CoreTest.kt` |

## Not ported (yet)

- Network cryptography and transport: AES-256-GCM, X25519,
  UDP/TCP, Tor, Redis, replay protection, jitter buffer, packet
  address masking (stealth). A transport interface with an
  in-memory implementation is left in place.
- Hardware audio (microphone/speaker, Opus, VAD), ASR
  (Vosk/Moses), HarmoChrono, GUI, Android, QR pairing.
- Real Fish Audio and Piper TTS integration (the synthesizer is
  an interface with a stub), voice profiles and sample recording,
  antispam, the telemetry OTLP exporter (the allowlist telemetry
  core is in `src/telemetry.js`, GUI OpenTelemetry is `js/`),
  the satellite link and the Mindshare dispatch console as such,
  the IoT catalog/defense beyond ID types, Offline Protocol,
  Przypał (its own `przypal/` directory in Python; here only
  the dogFlag/alertDistanceM book fields).
- The ID type catalog is complete: 41 types like Python and
  Rust, including satellite (satphone/iridium/...) and owner
  IoT (mqtt/coap/...), with the same format validation.
- Root/fakeroot permissions, login tokens, messenger contact
  import, the flagged CLI from Python; the demo CLI uses an
  example book in code (the book has toJSON/fromJSON, but the demo
  does not load it from a file).

## What was tested

- Here, in this environment (Node v24): `node --test` — 51 tests,
  all passing; `node src/main.js ksiazka`, the
  `mysl ...; odbierz; kanal v2k; kanal wycisz; rozlacz` scenario,
  `zadzwon do +48 600 100 200`, refusal for a contact (`ewa`),
  and the stdin REPL.
- Not tested: G54/Termux (`pkg install nodejs` and running on the
  phone), other Node versions (declared >= 18), real network/
  audio — this port has none, a real IMS/XCAP server (in-memory
  transport and a fetch stub only).

This is not a complete 1:1 port of all of Python — it is the core
with the same safety rules, ready to extend.
