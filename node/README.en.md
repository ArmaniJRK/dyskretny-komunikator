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

The CLI demo has an example address book (example user Armani as
the local owner, plus Bakita/Ewa/Jan) and commands: `ksiazka` (book), `zadzwon do <id|address|number>`
(call), `odbierz`/`odrzuc`/`rozlacz` (accept/reject/hang up),
`mysl <text>` (thought), `powiedz <text>` (say),
`wiadomosc [do <target>] <text>` (text message),
`dodaj adres <id> <address>`, `dodaj telefon <id> <number>`,
`id telefon <number>`, `id adres <address>`,
`dodaj <id> [name] [znajomy]`, `usun <id>`,
`kanal sluchawki|v2k` (headphones/V2K channel),
`kanal wycisz|wlacz` (mute/unmute), `zgoda` (consent status),
`zgoda wlacz [kind]` / `zgoda wylacz [kind]` (enable/disable
background transmissions), `chatbot wlacz|wylacz|status`,
`chatbot <text>`, `wiadomosc do chatbota <text>`,
`rtt wlacz|wylacz|status`, `rtt <text>`, `koniec` (quit).
Separate several argument commands with semicolons. The network
is touched only by the chatbot after a deliberate enable and a
user question (Chatbot section); the rest of the demo is offline.

## Rules and the ID rule (2026-12-23)

- Connect only with a friend from the address book
  (friend+enabled); everyone is disabled by default. Audio only
  after the receiver accepts; hang up at any time. A stranger
  cannot interfere with someone else's book — there are no remote
  settings commands.
- The owner/root is always local: every user on their own system
  is an "Armani" (owner/root of their own system); there is no
  global administrator and nobody from outside has ROOT_PERMISSION
  in someone else's system. The name Armani in examples is an
  example local user.
- No outgoing transmission without the sender's consent (see the
  Sender consent gate section): an explicit command is consent
  for that one transmission; automatic/background ones need a
  separate enable.
- A user's primary ID is a network address from the ID type
  catalog below (MAC/IP/pager-capcode/FLEX/two-tone/APRS/
  Meshtastic/LoRa/Bluetooth/Zigbee/Thread/NFC/RFID/IMSI/ICCID/
  IMEI/SIP/XCAP/radio) — like a pager with no phone number: the account
  and the book entry work without a phone. Every type has format
  validation and one canonical form (the same as in Python and
  Rust). An ID alone never lets a stranger connect — friend+enabled
  and receiver acceptance unchanged, and IDs never enter telemetry
  (`src/telemetry.js`, allowlist).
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
- Sender consent gate (`src/sender-consent.js`): one-shot token
  for an explicit command, automatic kinds off by default,
  disabling clears the thought queue — see the Sender consent
  gate section.
- XCAP (`src/xcap.js`): RFC 4825 client with an injected
  transport (in-memory for tests, HTTP via built-in fetch),
  disabled by default without configuration, resource-lists and
  pres-rules (allow only friend+enabled) — see the XCAP section.
- Chatbot (`src/chatbot.js`): a clearly labelled bot (id
  `chatbot`, label "Chatbot (bot, nie człowiek)" — bot, not a
  human), not a human and not a friend (the id is reserved in
  the address book), disabled by default, enabled only by the
  local owner, answering only an explicit user command with a
  consent token for exactly that content, never writing/calling
  first (no initiation API), with no access to the address
  book/location/other conversations; DeepSeek backend
  (OpenAI-compatible API, key only from `DEEPSEEK_API_KEY`,
  model `deepseek-chat`, configurable endpoint), local Ollama,
  or a fake for tests — see the Chatbot section.
- RTT (`src/rtt.js` + session API): live character-by-character
  text only in an accepted call with a friend, off by default
  on both sides — see the RTT section.
- WebRTC (`src/webrtc.js`): interface and rules with an injected
  backend (Node has no built-in `RTCPeerConnection`), STUN/TURN
  only from user configuration, fake backend for tests — see
  the WebRTC section.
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
  Sender-consent tests (`test/sender-consent.test.js`): automatic
  without consent blocked, explicit command passes, disabling
  clears the queue with no resume, telemetry/XCAP send nothing
  until enabled, `zgoda` command parser. Chatbot tests
  (`test/chatbot.test.js`, fake backend and fetch stubs, no
  network): disabled by default and never writes first, owner-only
  enable, labelled reply in the system voice, unavailable without
  a key, consent blocks without a token/for other content,
  history cleared on disable, overlong text, DeepSeek/Ollama
  request shapes with the key kept out of status, command parser
  and the CLI demo. RTT tests (`test/rtt.test.js`): live
  characters before the message ends, blocking before
  acceptance and without both sides enabled, stranger rejected,
  disabling by receiver and sender, duplicates and ordering
  with a gap jump, clearing after hang-up/rejection/timeout/
  zgoda wylacz, chunk/rate/line/history limits, telemetry
  without content, the rtt command parser. WebRTC tests
  (`test/webrtc.test.js`): no default STUN/TURN servers,
  unavailable without a backend, blocking before acceptance/
  for a stranger/without consent, offer/answer/ice through the
  fake backend, closing on zgoda wylacz, receiver channel and
  injected signaling channel.

## XCAP (RFC 4825)

The XCAP client in `src/xcap.js`, ID type `xcap:user@domain`
(lowercase domain, max 45 chars, same format as Python). Disabled
by default: without deliberate configuration (server URL + user)
it does nothing and never calls the transport, and nothing is
sent without an explicit `get*`/`put*` call — no auto-sync, IDs
never enter telemetry. With the `consent` option (sender
consent gate) operations additionally need a deliberate
`zgoda wlacz xcap`; until enabled, nothing is sent.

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

## Sender consent gate

No outgoing transmission from the user without their consent
(`src/sender-consent.js`, `SenderConsent`). An explicit
`zadzwon`/`mysl`/`wiadomosc` command is consent for that one
transmission: the gate issues a one-shot token, consumed on send
(a thought queued waiting for the receiver's acceptance consumes
it on delivery); the token cannot be reused or used for another
kind. Automatic/background transmissions need a separate,
deliberate enable and are off by default: the thought queue from
a background source (`zgoda wlacz kolejka`), resend and automatic
redial (`zgoda wlacz ponowna`), session telemetry
(`zgoda wlacz telemetria`), XCAP through a client with the
`consent` option (`zgoda wlacz xcap`); `zgoda wlacz` with no kind
enables all of them, plain `zgoda` shows the state. In code:
`Session` with the `consent` option, `{automatic: true}` variants
of `sendThought`/`sendTextMessage`/`initiateCall`,
`enableAutomatic`/`disableAutomatic`. `zgoda wylacz` turns the
automatic kinds off, revokes tokens and clears the thought queue;
re-enabling resumes nothing silently. The gate stands next to the
friend+enabled and receiver-acceptance rules, it does not replace
them.

## Chatbot (a bot, not a human)

The chatbot interface in `src/chatbot.js` — a clearly labelled
bot (id `chatbot`, label "Chatbot (bot, nie człowiek)"), not a
human and not a friend: the id is reserved in the address book,
the bot has no friend relation and cannot be added as a contact.
Disabled by default; only the local owner of their own system
enables/disables it (`chatbot wlacz|wylacz|status`). Conversation
only at the user's initiative: `chatbot <text>` or
`wiadomosc do chatbota <text>`. The bot never writes or calls
first — the module deliberately has no initiation API
(send/call/initiate), no timer and no listener, and enabling and
status send nothing. The bot has no access to the address book,
location or other conversations: the constructor does not accept
them, and the backend receives only a fixed system prompt, this
chatbot session's history and the current text — no tools,
contacts, IDs or device metadata.

Sender consent: `ask(text, {token})` requires a one-shot
explicit-command token bound to exactly that content and the
recipient `chatbot` (`consent.grantExplicit('text',
{recipientId: 'chatbot', text})`; the token holds only a SHA-256
hash of the content). Without a token, with a token for other
content/recipient, or with a spent token — blocked, and the
backend is not called; the CLI issues the token from the explicit
command. History lives only in session memory (max 20 messages),
is cleared on disable, and the text limit is 1000 characters.
The reply is labelled as the chatbot (`from`/`label`/`isBot`)
and uses the system voice (`voice: 'system_tts'`), never the
user's cloned voice.

A backend is an interface (`kind`/`name`/`model`/`external`,
`available`/`reason`, `status()`, `async complete(messages)`),
zero dependencies, HTTP via the global fetch (Node >= 18):

- DeepSeek (`DeepSeekChatbotBackend`, OpenAI-compatible API):
  key only from the `DEEPSEEK_API_KEY` environment variable
  (never from options, status or logs), model `deepseek-chat`
  by default (`DEEPSEEK_MODEL`), configurable endpoint
  (`DEEPSEEK_ENDPOINT`/`DEEPSEEK_BASE_URL`, default
  `https://api.deepseek.com`, requests to `/chat/completions`).
  Without a key/endpoint the backend is unavailable with a clear
  reason and nothing is sent. The generic variant is
  `OpenAICompatibleChatbotBackend` (key from `apiKeyEnv`).
- Local Ollama (`OllamaChatbotBackend`): endpoint
  `http://127.0.0.1:11434` by default (`OLLAMA_ENDPOINT`/
  `OLLAMA_BASE_URL`/`OLLAMA_HOST`, requests to `/api/chat`),
  model `llama3.2` by default (`OLLAMA_MODEL`), no API key.
- `FakeChatbotBackend` for tests/demo, no network.

In the CLI the environment picks the backend: `CHATBOT_BACKEND=
deepseek|ollama|fake` (fake only when explicit); with no choice,
DeepSeek when a key is present, Ollama when `OLLAMA_*` is set,
otherwise DeepSeek unavailable without a key. The enable-time
warning says it plainly: content sent to DeepSeek/an API goes to
an external provider, local Ollama stays on the device (a remote
Ollama endpoint is marked external).

```js
import { Chatbot, DeepSeekChatbotBackend, SenderConsent } from './src/index.js';
const consent = new SenderConsent();
const chatbot = new Chatbot({
  backend: new DeepSeekChatbotBackend(), // key only from DEEPSEEK_API_KEY
  consent,
  ownerId: book.selfUser.id, // the local owner
});
chatbot.enable(book.selfUser.id); // returns the warning; sends nothing
const text = 'cześć, kim jesteś?';
const token = consent.grantExplicit('text', { recipientId: 'chatbot', text });
const reply = await chatbot.ask(text, { token }); // labelled, system_tts
chatbot.disable(book.selfUser.id); // clears the session history
```

Limitation: the real DeepSeek API and a real Ollama server are
untested (no key/server in this environment); tests use the fake
backend and fetch stubs, with no network.

## RTT (Real-Time Text, live text)

Live character-by-character text in `src/rtt.js` (the
`RttChannel` channel, counterpart of `rtt.py`) and the session
API in `src/session.js`, like the phone-call RTT option: during
an accepted call with a friend, characters appear at the
receiver while typing, not only after the whole message is
sent. Honestly: this is an own implementation modelled on
RFC 4103 (RTP payload for text conversation) in the
communicator protocol (session control frames), not carrier or
system phone-RTT compliance. The chatbot is not covered by
RTT: the bot replies as a whole and is always labelled as a
bot, not a human.

Rules: only an active session with a friend after acceptance
(`audioAllowed`), off by default on both sides
(`localEnabled`/`peerEnabled`); the user's explicit enable
(`rtt wlacz`, `session.setRttEnabled(true)`) is the sender's
consent for this stream (consent-gate token); there is no
background automatic RTT. Enabling before acceptance throws
and nothing is sent; in a call an
`{type: 'rtt_state', callId, enabled}` frame goes out. Sending
requires both sides enabled, an accepted call, and a
friend+enabled peer. Receiver and sender can disable at any
time (`rtt wylacz` sends `rtt_state` with `enabled: false`,
the sender stops); disabling stops the stream immediately and
clears the current text, history, and buffers locally. History
lives only in the session: hang-up, rejection, ring timeout,
and `zgoda wylacz` reset RTT with no silent resume, and a new
call starts with a clean channel and numbering from 0.
Telemetry for the `rtt.frame` event sees only `direction` and
`length_bucket`, never content.

Frames `{type: 'rtt', callId, seq, op, text?/count?}`, `seq`
from 0, operations `insert`/`backspace`/`newline`/`clear`.
Session API: `setRttEnabled(enabled)`, `onRttState(enabled)`,
`sendRttText(text)` (chunks of at most 32 chars),
`sendRttBackspace(count)`, `sendRttNewline()`,
`sendRttClear()`, `receiveRttFrame(senderSelector, frame)`
(a `{current, history}` snapshot, or `null` for a stranger, no
acceptance, RTT off locally, a duplicate, or a frame waiting
for a missing one — nothing changes then), `rttStatus()`.
Reception restores order with a buffer: a future frame waits,
duplicates are rejected, a gap over 32 frames jumps to the
oldest buffered one. Limits: current line at most 1000 chars,
history at most 100 lines, send rate at most 100 chars/s by
the session clock (`setNow`); excess throws and nothing from
that call is sent.

CLI: `rtt wlacz|wylacz|status`, `rtt <text>` (live +
newline), plain `rtt` is status. In the CLI demo, enabling
also simulates the peer enabling on their side (like `odbierz`
simulates acceptance) and says so in the log; a real peer
enables RTT on their own side with their own command.

## WebRTC (interface, injected backend)

`src/webrtc.js` (`WebRtcTransport`), the counterpart of the
`webrtc_transport.py` rules (optional aiortc there). Honestly:
Node has no built-in `RTCPeerConnection` (that is a browser
API), so the module does not pretend to be complete WebRTC and
has no dependencies — the backend is injected by the user: a
browser `RTCPeerConnection` (`rtcBackendFromGlobal()`, returns
`null` in Node) or a user package as a
`(config) => peerConnection` factory shaped like
`RTCPeerConnection` (`createOffer`/`createAnswer`/
`setLocalDescription`/`setRemoteDescription`/
`addIceCandidate`/`close`, `onicecandidate`). Tests use
`FakeRtcBackend` with deterministic SDP labelled as fake, no
network. Without an injected backend WebRTC is unavailable and
nothing is sent.

STUN/TURN configuration comes only from the user: the
`iceServers` argument or the `COMMUNICATOR_WEBRTC_ICE_SERVERS`
environment variable (a JSON list or comma-separated
addresses). No stranger server is a default: with no
configuration the list is empty, an invalid entry throws
instead of silently substituting someone else's server, and
status never shows the TURN credential.

Rules as for voice, thoughts, and RTT: SDP/ICE signaling
(`webrtc_offer`/`webrtc_answer`/`webrtc_ice` with `callId`)
only to a friend from the book (friend+enabled) and only after
call acceptance, through the injected session channel (the
`signaling` option or the session transport). Off by default;
the local owner's explicit `enable()` in an accepted call is
the sender's consent for this stream, `start()` and the offer
answer carry a one-shot consent-gate token, and there is no
background automatic WebRTC. `zgoda wylacz` closes the
connection and clears the enable with no silent resume;
`close()`/`disable()` work at any time. Signaling from a
stranger, before acceptance, without a local enable, or with
invalid SDP/ICE is rejected (`null`, nothing changes). Remote
audio is delivered through the session receiver channel
(`receiveRemoteAudio`: headphones/V2K, receiver mute blocks
with no silent fallback). The chatbot is not covered by
WebRTC: the bot is not a human or a friend and has no call
session. Limitation: a real backend (browser/package) and a
real ICE/TURN network are untested; tests use the fake backend.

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
| sender consent gate 2026-12-23 | `src/sender-consent.js: SenderConsent` |
| `chatbot.py: Chatbot` | `src/chatbot.js: Chatbot` (DeepSeek/Ollama bot) |
| `rtt.py: RttChannel` + session API | `src/rtt.js: RttChannel`, `src/session.js` (live RTT) |
| `webrtc_transport.py` (optional aiortc) | `src/webrtc.js: WebRtcTransport` (interface + injected backend; Node has no RTCPeerConnection engine, fake for tests) |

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
| `sender_consent.rs: SenderConsentGate` | `sender-consent.js` (sender consent gate) |
| `chatbot.rs: Chatbot` (interface + fake) | `chatbot.js` (labelled DeepSeek/Ollama bot) |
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
| `sender-consent.js: SenderConsent` | sender consent gate (Python counterpart) |
| `chatbot.js: Chatbot`, DeepSeek/Ollama/fake backends | `chatbot.py: Chatbot`, DeepSeek/OpenAI/Ollama backends |
| `rtt.js: RttChannel` + RTT session API | `rtt.py: RttChannel` + session API |
| `webrtc.js: WebRtcTransport`, fake backend | `webrtc_transport.py` (optional aiortc; engine injected in Node) |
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
| `sender-consent.js: SenderConsent` | sender consent gate (Rust counterpart) |
| `chatbot.js: Chatbot`, DeepSeek/Ollama/fake backends | `chatbot.rs: Chatbot` (interface + fake; no HTTP/TLS without crates) |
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
| `sender-consent.js: SenderConsent` | sender consent gate (Kotlin counterpart) |
| `chatbot.js: Chatbot`, DeepSeek/Ollama/fake backends | `Chatbot.kt` + `ChatbotHttp.kt` (DeepSeek/Ollama, JVM) |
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
  Rust, including satellite (satphone/iridium/...) and local-owner
  IoT (mqtt/coap/...), with the same format validation.
- Login tokens, messenger contact import, the flagged CLI from
  Python. Owner/root permissions are local by design (every user
  on their own system is an "Armani"; no global administrator,
  nobody from outside has ROOT_PERMISSION in someone else's
  system) — there is no global root/fakeroot to port. The demo
  CLI uses an
  example book in code (the book has toJSON/fromJSON, but the demo
  does not load it from a file).

## What was tested

- Here, in this environment (Node v24): `node --test` — 92 tests,
  all passing; `node src/main.js ksiazka`, the
  `mysl ...; odbierz; kanal v2k; kanal wycisz; rozlacz` scenario,
  `zgoda; mysl czesc; zgoda wylacz; odbierz; rozlacz` (queue
  cleared, nothing delivered),
  `zgoda wlacz telemetria; wiadomosc cześć; zgoda wylacz telemetria`,
  `zadzwon do +48 600 100 200`, refusal for a contact (`ewa`),
  the chatbot on the fake backend (`chatbot status; chatbot
  wlacz; chatbot cześć; wiadomosc do chatbota hej; chatbot
  wylacz`), RTT in the demo (`zadzwon do bakita; odbierz;
  rtt wlacz; rtt czesc na zywo; rtt status; rtt wylacz;
  rozlacz`), and the stdin REPL.
- Not tested: G54/Termux (`pkg install nodejs` and running on the
  phone), other Node versions (declared >= 18), real audio, a
  real IMS/XCAP server (in-memory transport and a fetch stub
  only), the real DeepSeek API (no key) and a real Ollama server
  (fake backend and fetch stubs only, no network), carrier/system
  phone RTT (own implementation modelled on RFC 4103,
  in-memory transport only), a real WebRTC backend
  (browser/user package) and an ICE/STUN/TURN network (fake
  backend only).

This is not a complete 1:1 port of all of Python — it is the core
with the same safety rules, ready to extend.
