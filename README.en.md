# Discreet voice communicator — a Python prototype

[Wersja polska](README.md)

A PTT (push-to-talk) communicator for people who **consciously** use
a microphone and an earpiece — for example a bone-conduction
headset. This is not a device for transmitting sound into someone
else's head.

## Przypał

The [`przypal/`](przypal/README.md) directory contains Przypał —
proximity alerts for address-book users flagged with dogs
(barking from the direction of the approaching person).
Details: [`przypal/README.md`](przypal/README.md).

## Definitions

- **V2K (Voice to Skull)** — a term for the alleged transmission of
  sound directly into the receiver's head, associated with the
  microwave auditory effect (the Frey effect). The effect itself
  has been described scientifically mainly as clicks/buzzing; a
  practical, covert communicator conveying intelligible speech by
  this method has not been publicly proven. This prototype uses an
  ordinary, safe audio path.
- **Bone conduction** — sound reaches the inner ear through the
  skull bones, without blocking the ear canal. The ear stays free
  and the conversation is discreet.
- **PTT (Push-To-Talk)** — transmitting only when switched on with a
  button, like a walkie-talkie. Here: Enter toggles transmitting.
- **VAD (Voice Activity Detection)** — sending only frames in which
  a voice is actually heard (the `--vad-threshold` threshold).
- **PCM16** — uncompressed audio: 16 kHz, mono, 16 bits per sample.
  A 20 ms frame is 640 bytes, i.e. about 256 kbit/s before UDP
  overhead.
- **AES-256-GCM** — authenticated encryption. Every frame has a
  random nonce, and the packet header is protected as associated
  data (AAD).
- **Jitter buffer** — a buffer that puts UDP packets in the right
  order and skips gaps that last too long.
- **Replay protection** — rejecting duplicates and old packets so
  recorded traffic cannot be played back again.

## Users and the address book

Every user is defined in the `address_book.json` file (example:
`address_book.example.json`):

```json
{
  "self": {"id": "armani", "display_name": "Armani"},
  "users": [
    {
      "id": "jan",
      "display_name": "Jan Kowalski",
      "relation": "friend",
      "address": "192.168.1.20",
      "port": 5005,
      "enabled": true,
      "passphrase_env": "COMMUNICATOR_PASSPHRASE_JAN"
    },
    {
      "id": "ewa",
      "display_name": "Ewa Nowak",
      "relation": "acquaintance",
      "address": "192.168.1.21",
      "port": 5005,
      "enabled": true
    }
  ]
}
```

User fields:

- `id` — a unique identifier (lowercase letters, digits, `-`, `_`,
  max. 16 characters),
- `display_name` — the displayed name,
- `relation` — `friend`, `acquaintance` (a contact, not a friend)
  or `blocked`,
- `address`, `port` — the user's UDP address,
- `enabled` — `false` temporarily disables the user,
- `passphrase_env` — an optional name of an environment variable
  holding a passphrase shared only by this pair of users
  (recommended instead of one passphrase for everyone).

### The no user-to-user connection rule

> A connection is possible **only** with a user defined in the
> address book as a friend (`relation: "friend"` and
> `enabled: true`).

In practice:

- `--user ewa`, `--user spam` and `--user nieznajomy` end with a
  refusal before any connection is opened,
- incoming packets from a person who is not the selected friend are
  rejected before decryption — including packets from other
  friends, because a session is a 1:1 conversation with one
  selected person,
- the sender identifier in the packet header is authenticated by
  AES-GCM, so it cannot be swapped without knowing the pair
  passphrase.

The list of users and who may connect is shown by:

```bash
python communicator.py --list-users
```

### Freely adding and removing users

Users can be added, removed and have their relation changed at any
time without editing JSON by hand. Changes are saved to the address
book immediately:

```bash
# dodaj znajomego (tylko friend może się łączyć)
python communicator.py --add-user zofia --display-name "Zofia Żak" \
    --relation friend --address 192.168.1.30 \
    --passphrase-env COMMUNICATOR_PASSPHRASE_ZOFIA

# dodaj kontakt bez prawa połączenia (domyślna relacja: acquaintance)
python communicator.py --add-user marek --address 192.168.1.31

# awansuj kontakt na znajomego / cofnij znajomego do zablokowanych
python communicator.py --set-relation marek friend
python communicator.py --set-relation marek blocked

# nadpisz istniejącą definicję i usuń użytkownika
python communicator.py --add-user zofia --relation friend \
    --address 192.168.1.35 --replace
python communicator.py --remove-user zofia
```

You create a new address book by giving yourself when adding the
first user:

```bash
python communicator.py --address-book address_book.json \
    --self-id armani --self-name Armani \
    --add-user jan --relation friend --address 192.168.1.20
```

The book owner cannot be removed or added as a contact.

### Marking a user: the Przypał dog flag

The book owner can mark **any** user in their address book with the
Przypał dog flag (`dog_flag`) — regardless of relation (`friend` /
`acquaintance` / `blocked`). When the marked person comes within
the alert distance (250 m by default), barking dogs are heard from
the direction of approach; the barking grows on approach, can be
muted at any time and ignores do-not-disturb mode like the call
bell. The marking lives only in your book — a stranger cannot
interfere with someone else's book or system, and the flag does
not change the connection rule (still only a friend may connect).

```bash
# oznacz użytkownika (dystans domyślnie 250 m) / własny dystans
python communicator.py --oznacz michal
python communicator.py --oznacz michal --alert-distance 300

# zdejmij flagę psów
python communicator.py --odznacz michal
```

In book mode (`ksiazka`) the commands `oznacz <id> [dystans]` and
`odznacz <id>` work. Marked users are visible in the list
(`--list-users`) with a `🐕 psy: <dystans> m` note, and the book
JSON stores the `dog_flag`, `alert_distance_m` and `alert_sound`
fields.

### Masking the address in packets (`--stealth`)

By default a packet carries the real `network_id` from the book,
and a packet with a different address is rejected. With the
`--stealth` flag the real address does not leave in packets:
instead a **pseudonym derived from the pair passphrase** is sent
(HMAC of the sender id and the current hourly epoch, in the format
of a locally administered MAC). Both sides compute the same
pseudonym independently, it changes every hour, and the receiver
accepts only the exact computed value (current epoch ±1 for the
hour boundary). A random masked MAC that does not derive from the
pair passphrase is rejected just like a foreign address — masking
does not weaken address checking and no test has to be skipped
because of it.

## Unique ID: network address and permissions

A user's primary identification ID is the network address
(MAC etc.), as on pagers of old, which had no phone number: the
account and the book entry work without a phone number, on the
network address alone, stored as `network_id`.

```bash
python communicator.py --set-network-id bakita AA:BB:CC:DD:EE:FF
python communicator.py --set-network-id bakita 192.168.1.20
python communicator.py --set-network-id bakita pager:1234567
python communicator.py --set-network-id bakita imsi:260010123456789
python communicator.py --set-network-id bakita iccid:8948001234567890120
python communicator.py --set-network-id bakita imei:356938035643809
python communicator.py --list-id-types
```

### ID type catalog

The primary ID can be of any type from the catalog (full list:
`python communicator.py --list-id-types`). Every type has format
validation and a canonical form; a contact by pager capcode works
the same as by MAC. Phone number and MSISDN are the only
non-primary types — alternative ID only.

| Type | Example | Description |
|---|---|---|
| mac | `AA:BB:CC:DD:EE:FF` | chip MAC address |
| ip | `192.168.1.50` | static IP address |
| pager | `pager:1234567` | POCSAG pager CAP code/RIC, 1-7 digits (alias `capcode:`) |
| flex | `flex:1234567` | FLEX pager address, 7-10 digits |
| twotone | `twotone:871-1050` | two-tone Quick Call II sequence, 250-3500 Hz |
| aprs | `aprs:SP3ABC-9` | APRS callsign with optional SSID 0-15 |
| meshtastic | `meshtastic:!a1b2c3d4` | Meshtastic node ID, 8 hex |
| lora | `lora:0011223344556677` | LoRaWAN DevEUI, 16 hex (alias `deveui:`) |
| bluetooth | `bluetooth:AA:BB:CC:DD:EE:FF` | Bluetooth/BLE MAC address (alias `ble:`) |
| zigbee | `zigbee:00124B0001ABCDEF` | Zigbee EUI-64, 16 hex |
| thread | `thread:00124B0001ABCDEF` | Thread EUI-64, 16 hex |
| nfc | `nfc:04A1B2C3D4E5F6` | NFC UID, 4/7/10 bytes |
| rfid | `rfid:3014257BF7194E4000000001` | RFID EPC, 96 bits |
| imsi / iccid / imei | `imsi:260010123456789` | cellular SIM/device data (ICCID/IMEI with Luhn) |
| satphone / iridium / globalstar / inmarsat / thuraya / isn / esn / meid | `iridium:+881612345678` | satellite telephony |
| sip | `sip:armani@pbx.local` | SIP/PBX address |
| xcap | `xcap:armani@example.org` | XCAP user address (RFC 4825) |
| p25 / mdc1200 / fleetsync / nxdn / dmr | `dmr:2601234` | dispatch radio IDs |
| mqtt / coap / rtsp / onvif / modbus / bacnet / upnp / telnet | `mqtt:broker.local` | owner's own IoT devices |
| phone / msisdn | `phone:+48600100200` | **alternative ID only**, not primary |

### Phone number as alternative ID

A user's phone number can always alternatively be entered as an
ID for them and in another user's book: your own number with
`id telefon +48600100200` (clearing: `id telefon usun`), a
contact's number in the book with
`dodaj telefon bakita +48600100200` (clearing:
`usun telefon bakita`), from the CLI
`--set-phone bakita +48600100200`. The number is normalized to
E.164 (a Polish 9-digit number gets +48), an invalid one is
rejected, and the same number cannot belong to two people in the
book. A contact can be recognized and selected by number the same
as by network address (`zadzwon do +48 600 100 200`), but the
number alone gives a stranger no right to connect: only
friend+enabled and the receiver's acceptance count. The number is
never required and does not replace the network address as the
primary ID: a friend with only a number, without a network
address, is found by number, but connecting still requires a
network address. Old books with a `phone:`/`msisdn:` `network_id`
load with the number migrated to the phone field. A phone number
is personal data: it never enters telemetry, is not sent to
strangers, and only the book owner sees it (contacts are printed
masked).

In the book it works the same: `dodaj adres bakita imei:...`. Bare
digits without a prefix are rejected as ambiguous (IMSI/ICCID/IMEI
look similar), ICCID and IMEI must have a valid Luhn check digit,
and phone/MSISDN the E.164 format (a Polish 9-digit number gets
+48). Note: IMSI/ICCID/IMEI/MSISDN are sensitive identifiers —
keep them only in your own book, and with `--stealth` the real ID
does not leave in packets (a pseudonym from the pair passphrase is
sent).

### Satellite telephony (`sat_telephony.py`)

Supported networks and their number ranges: **Iridium**
+8816/+8817 (global, LEO), **Globalstar** +8818/+8819 (LEO),
**Inmarsat** +870 (GEO, no poles), **Thuraya** +88216 (GEO,
Europe/Africa/Asia/Australia). As a user ID you can enter a
satellite number (`satphone:+8816...` or with the network name:
`iridium:`, `globalstar:`, `inmarsat:`, `thuraya:` — a number from
a different network is rejected) and terminal identifiers: `isn:`
(Inmarsat Serial Number), `esn:` (8 hex characters) and `meid:`
(14 hex characters). Satellite terminals also have ordinary
IMEI/IMSI/ICCID/MSISDN, handled as above.

`SatelliteLink` is a live link for the Offline Protocol 0.35
heartbeat: one send attempt, no queue and no retry, the modem
backend (e.g. AT commands) injected from outside. Remember the
latency (GEO about 0.5 s round trip, LEO much less) and the low
bandwidth of satellite voice — signaling/heartbeat and heavily
compressed voice (Opus) make sense, not raw PCM.

### Mindshare CSS — offline VoIP/radio dispatch (`mindshare_dispatch.py`)

Model: CSS-Mindshare (css-mindshare.com) — a distributed VoIP/P25
dispatch console. Here as an **offline** mode: pure console logic
without a server or network; radio hardware (an MRI interface, a
P25 CSSI/DFSI radio, a SIP/PBX exchange) plugs in as a backend.

- Channels/lines: **Select/Unselect/Mute**, global PTT (all selected
  channels = simulcast) and per-line PTT, alert tones.
- **Cross-Patch**: audio from one channel also goes to another.
- **ANI** (MDC1200, Fleetsync, P25, NXDN, DMR) and **Emergency**
  decoding — accepted only from friends in the book; foreign ANI,
  including alarm ANI, is rejected. A channel may contain only
  friends — dispatch does not bypass consent or the friend-only
  rule.
- **Instant Recall**: a buffer of the last 60 s of channel audio.
- **Voter**: choosing the receiver/site with the strongest signal,
  damaged sites skipped.
- Identifiers as `network_id`: `sip:uzytkownik@domena` (SIP/PBX
  telephony, a bare `uzytkownik@domena` also works), `p25:1234567`
  (P25 Unit ID), `mdc1200:1A2B`, `fleetsync:100-1234`, `nxdn:1234`,
  `dmr:2601234`.

### IoT list (`iot_catalog.py`)

A catalog of IoT device types in the style of the
categories/protocols indexed by Shodan: IP cameras and recorders,
routers, NAS, printers, PLC controllers and SCADA/HMI panels,
building automation, MQTT brokers, sensors, smart-home hubs, VoIP
phones, players/TVs and switches — each with typical protocols and
ports (MQTT 1883/8883, CoAP 5683/UDP, Modbus 502, BACnet
47808/UDP, RTSP 554, ONVIF 80 + 3702/UDP, UPnP 1900/UDP, Telnet 23,
HTTP/HTTPS, SSH, SNMP, SMB, OPC UA, S7, EtherNet/IP, DNP3, KNX,
IPP etc.).

**Limits:** the list is for identifying the book owner's **own**
devices and naming them in the communicator. There is no Shodan
API integration, no searching for other people's devices and no
scanning. The rules are unchanged: entering a device into the book
grants no connection right — only friends (`relation="friend"`,
`enabled=true`) may connect, and only after acceptance.

Identifiers of one's own devices as `network_id` (format
`rodzaj:host[:port][/sciezka]`, the default port omitted,
credentials `uzytkownik:haslo@host` rejected):

```bash
python communicator.py --set-network-id kamera rtsp:kamera.local/stream1
python communicator.py --set-network-id kamera onvif:kamera.local
python communicator.py --set-network-id broker mqtt:broker.local
python communicator.py --set-network-id czujnik coap:czujnik.local
python communicator.py --set-network-id plc modbus:plc.local/1
python communicator.py --set-network-id hvac bacnet:sterownik.local/1234
python communicator.py --set-network-id router upnp:router.local
```

In code: `list_iot_device_types()`, `list_iot_protocols()`,
`protocols_for_port()`, `device_types_for_port()` and
`identify_own_device(open_ports)` — a hint as to what one's own
device might be from its open ports (e.g. from the router panel).

### Defense of one's own IoT devices (`iot_defense.py`)

A purely defensive module, for use on **one's own** devices and in
one's own network:

- `assess_password(hasło)` — assessing the strength of a password
  given by the owner for their own device: length, character
  classes and detection of typical weak/default IoT passwords
  (admin, 123456 etc.), with recommendations. This is not password
  cracking or a dictionary attack — the password is only checked
  whether it is a known bad choice, and it is not sent anywhere.
- `audit_own_device(host)` — for **one** IP address/host of one's
  own device it checks the typical IoT ports from the catalog (TCP
  connect only, short timeout, no login attempts) and reports risks
  with recommendations: disable Telnet/UPnP, change the default
  password, update the firmware, segment the network, disable
  remote access from the internet. Address ranges are rejected —
  the audit concerns only one's own hardware.
- `security_checklist()` — an IoT security checklist (passwords,
  firmware, UPnP, segmentation, Wi-Fi, 2FA, backup).
- `network_self_check()` / CLI `--siec` — a self-test of one's own
  connection, e.g. in Termux on the phone: the device address,
  NAT/CGNAT classification (100.64.0.0/10 = ordinary mobile-operator
  NAT, not proof of a sandbox/intranet), DNS, internet reachability
  and the public IP. `--offline` skips outgoing connections.

On the phone (Termux, pure Python, no extra libraries):

```bash
python iot_defense.py --siec
python iot_defense.py --checklista
python iot_defense.py --haslo          # hasło wpisywane ukryte
python iot_defense.py --audyt 192.168.1.1   # tylko własne urządzenie
```

```json
{
  "admin_id": "armani",
  "self": {
    "id": "armani",
    "display_name": "Armani",
    "network_id": "02:00:00:00:00:01",
    "permissions": ["ROOT_PERMISSION", "WRITE_EXTERNAL_STORAGE"]
  },
  "users": [
    {"id": "bakita", "relation": "friend",
     "network_id": "02:00:00:00:00:02"}
  ]
}
```

Rules:

- the network address must be **unique** across the whole address
  book,
- **every user freely adds addresses in their own system**, in
  their own address book,
- **the owner/root is always local**: every user who has this
  communicator is the "Armani" of their own system and holds the true
  `ROOT_PERMISSION` (+ `WRITE_EXTERNAL_STORAGE`) only there. There is
  no global Armani and no administrator over other users; nobody from
  outside holds `ROOT_PERMISSION` in someone else's system, and an
  entry of another user in someone else's book gives them no power.
  There is no admin transfer. `FAKEROOT_PERMISSION` is a historical
  name from the old model, mapped on loading an old book to the local
  owner's root. Examples using the name Armani in this documentation
  show an example local user — for every user, they themselves are
  the owner,
- **a foreign user cannot interfere with the settings of another
  user's book or system**: the protocol accepts only connection and
  message communications, no remote settings commands,
- a packet contains the sender's network address authenticated by
  AES-GCM; a packet with a friend's id but a different network
  address than in the book is rejected,
- a connection requires a network address on both sides.

```bash
# każdy użytkownik, w swoim systemie:
python communicator.py --set-network-id bakita 02:00:00:00:00:02
python communicator.py --set-network-id armani 192.168.1.10
python communicator.py --add-user zofia --relation friend \
    --address 192.168.1.30 --network-id 02:00:00:00:00:07

```

## Sender consent gate

The rule is symmetric: **no stranger may speak to the user, and no
transmission leaves the user without their consent**. Every user
manages only their own book, consents and transmissions at home;
there is no remote consent command.

- An explicit user command (`zadzwon`, `mysl`, `powiedz`,
  `wiadomosc`, `odbierz`, `rozlacz`, PTT) is consent for that one
  transmission — the gate binds it to the kind, the recipient and
  the content, so different content, a different recipient or reuse
  are blocked. A thought from an explicit `mysl` command may wait
  in the queue for the receiver's acceptance; it is still that one
  ordered transmission.
- Everything automatic or in the background — invite retransmission,
  queued thoughts from a background source, resends, presence and
  heartbeat, telemetry, XCAP, Przypał location, Mindshare, hosted
  ASR — requires separate, conscious enabling and is off by
  default. Conscious configuration (e.g. `--telemetry`,
  `--redis-url`, one's own XCAP server) enables only its category
  and only to the user's own endpoint/server.
- Commands: `zgoda wlacz`, `zgoda wylacz`, `zgoda status`
  (aliases `transmisja wlacz|wylacz`, `consent on|off`) in the
  terminal, voice commands and the GUI Command field; the GUI also
  has a "Zgoda na transmisje w tle" (background transmission
  consent) button. Enabling the background at startup:
  `--zgoda-automatyczna`.
- `zgoda wylacz` acts immediately: it clears the thought and audio
  frame queues, turns PTT off, invalidates tokens and stops
  automatic sends. Turning consent back on resends and replays
  nothing silently — it resumes only future transmissions.
- The same gate is in the Rust (`zgoda wlacz|wylacz|status`), Node
  and Kotlin (`zgoda wlacz|wylacz [channel]`) cores, with tests in
  every language. An honest protocol exception in Python: minimal
  content-free replies (`ringing`/`busy`/`text_ack`, the anti-spam
  kick) work in a session started by the owner until
  `zgoda wylacz`; they carry no content or location, but they do
  confirm presence/receipt to a friend.

## Chatbot (a bot, not a human; off by default)

If someone is bored, they can talk to a chatbot, e.g. DeepSeek,
another OpenAI-compatible endpoint, or a local Ollama. The chatbot
is a separate bot contact in the address book (`relation="bot"`, id
`chatbot`), clearly labelled as **a bot, not a human and not a
friend**: it grants no user-to-user call right, has no access to
the address book, location or other conversations, and never calls
or writes first.

- Off by default. Only the local owner enables it with
  `chatbot wlacz` (also the GUI button or `zadzwon do chatbota`);
  `chatbot wylacz` disables it, `chatbot status` shows the state.
  Conversation only on the user's initiative:
  `wiadomosc do chatbota <text>`, `mysl do chatbota <text>` or
  `chatbot <text>`.
- Replies are always labelled "Chatbot (bot, nie człowiek)"
  (bot, not a human) and spoken with the system voice, never the
  user's cloned voice. Bot history lives only in the session
  (20-message limit) and is cleared on `chatbot wylacz`,
  `rozlacz` and `zgoda wylacz`; one message is capped at
  1000 characters.
- Sending to the bot is an outgoing transmission: the sender
  consent gate applies, an explicit command to the bot consents to
  exactly that one message. Telemetry sees at most a
  `chatbot.message` event and a length bucket, no content, no key.
- **Privacy:** content sent to DeepSeek or another API goes to that
  external provider under its rules. A local Ollama stays on the
  device. The communicator shows this warning plainly on enable.
- Configuration, key only from an environment variable, never in
  the repo or packages:
  - DeepSeek: `DEEPSEEK_API_KEY`, model `deepseek-chat` by default
    (`DEEPSEEK_MODEL`), endpoint `https://api.deepseek.com`
    (`DEEPSEEK_BASE_URL`).
  - Another OpenAI-compatible endpoint: `OPENAI_API_KEY`,
    `OPENAI_MODEL`, `OPENAI_BASE_URL`.
  - Local Ollama (offline):
    `COMMUNICATOR_CHATBOT_PROVIDER=ollama`, `OLLAMA_HOST`
    (default `http://127.0.0.1:11434`), `OLLAMA_MODEL`
    (default `llama3.2:3b`).
  - Selection: `--chatbot-provider deepseek|openai|ollama`,
    `--chatbot-model <model>`, or
    `COMMUNICATOR_CHATBOT_PROVIDER` / `COMMUNICATOR_CHATBOT_MODEL`.
  Without a key/endpoint the chatbot is unavailable with a clear
  reason and the communicator works as before. No new dependencies
  (HTTP via urllib). The Rust/Node/Kotlin cores carry a chatbot
  interface with the same labelling and consent rule; see their
  READMEs.

## RTT — real-time text

Like the RTT call option on a phone: in an accepted call with a
friend, characters appear on the receiver's side **while they are
being typed**, not only after the whole message is sent. RFC 4103
is the model, but this is our own implementation in the
communicator protocol (control frames of the encrypted session
channel, module `rtt.py`), not carrier or phone-system RTT
compatibility.

- **Off by default on both sides.** Enabling works only in an
  accepted call: `rtt wlacz` on your side and on the peer's side;
  explicit enabling is the sender's consent to this stream
  (sender consent gate); there is no automatic background RTT.
- Typing: the GUI "RTT" field sends characters as you type
  (Enter closes the line); in the terminal `rtt <text>` types
  live and closes the line. Status: `rtt status`.
- Receiver and sender can switch it off at any time with
  `rtt wylacz` (also a GUI button); switching off stops the
  stream immediately and clears the current text. Nothing flows
  before call acceptance or to a stranger — friend+enabled
  from the address book only.
- Frames carry sequence numbers; the receiver restores order
  and drops duplicates. Limits: 32-character chunks, 1000-character
  line, 100 characters/s. RTT history lives only in the session
  (max. 100 lines) and disappears on disconnect and on
  `zgoda wylacz`. Telemetry sees at most an `rtt.frame` event
  and a length bucket, no content. An RTT failure does not break
  the voice call. The chatbot is not part of RTT: the bot answers
  as a whole and is always labelled as a bot.
- The Rust/Node/Kotlin cores carry the same RTT interface
  (`rtt.rs` / `rtt.js` / `Rtt.kt`) with these rules; Android has
  an RTT field in the app and a note on system RTT (untested on
  a device).

## The free call-management rule

Every user can **initiate** a connection themselves and **end** it
themselves at any moment. The states are:

| State | Meaning |
|---|---|
| `disabled` (default) | no audio connection, microphone off |
| outgoing ringing | the initiator waits for the other side's acceptance |
| incoming ringing | the bell is heard, we wait for a decision |
| connected | connection accepted, audio allowed (PTT) |
| `nie przeszkadzać` (do not disturb, DND) | like `disabled`, but on a call from a friend the bell is still heard — quieter and rarer |

Rules:

- **Default = disabled** for all users: nobody is connected
  automatically and no audio flows before acceptance.
- The bell exception: when a friend initiates a connection, the
  called person hears the bell also in do-not-disturb mode — and
  only the bell, without the caller's voice. The bell is accompanied
  by a short note of who is trying to connect, e.g. "Połączenie
  przychodzące od: Jan Kowalski (jan). odbierz albo odrzuć." The
  message is printed in the terminal and — if the system has a
  speech synthesizer (`espeak-ng`/`espeak`, `say` or Windows SAPI) —
  spoken aloud before the bell. The name comes only from the local
  address book. Disabling the voice: `--no-voice-announcement`.
- The called person always has the option to **accept** or
  **reject**.
- Either side can end the connection in any state; after ending,
  rejection or 30 seconds of ringing with no answer, both sides
  return to the `disabled` state.
- The address-book rule still applies: only a friend may call.

Terminal control — a letter or a short command alias (spoken in
thoughts, typed and confirmed with Enter; the same phrases are
ready for future microphone speech recognition):

```text
c + Enter  /  polacz2user   inicjuj połączenie ze znajomym
a + Enter  /  odbierz       akceptuj połączenie przychodzące
r + Enter  /  odrzuć        odrzuć połączenie przychodzące
e + Enter  /  rozlacz       zakończ połączenie
d + Enter  /  dnd           włącz/wyłącz tryb "nie przeszkadzać"
Enter      /  nadaj         nadawanie PTT (tylko po akceptacji połączenia)
q + Enter  /  koniec        koniec programu
```

The aliases also work in variants: `polacz`, `zadzwon`, `akceptuj`,
`nie przeszkadzac`, `cisza`, `mow`, `ptt`. The `wyjdz` command
exits the address book, and `koniec` ends the program. Case, Polish
diacritics and spaces do not matter (`połącz 2 user` also works).
The program does not read thoughts — an alias is the name of a
command you type or will in the future speak into a microphone.

Starting right away in DND or with a call initiated:

```bash
python communicator.py --user jan --dnd
python communicator.py --user jan --call
```

## User voice profiles (immutable default)

The short commands (`polacz2user`, `odbierz`, `odrzuć`, `rozlacz`,
`dnd`, `nadaj`, `koniec`) are meant to be spoken — ultimately ASR
(speech-to-text) recognizes them, and the voice profile helps
determine **who** spoke them. TTS (text-to-speech) is the opposite
direction: the program speaks the bell announcement in a system
voice, not the user's cloned voice.

For every user we define an immutable default voice profile, e.g.
for Adam:

```text
set Adam.voice == {domyślny głos Adama}
```

In practice this is a `voice_profiles/adam.voice.json` file with a
voice feature vector (spectral embedding), a sample hash and
metadata, marked `immutable: true`. We take the sample only from
the user themselves, with their consent — recorded with a
microphone or supplied as their own WAV file. We do not fetch other
people's voice samples from the network and we do not clone voices.

```bash
# Adam musi istnieć w książce adresowej; nagraj jego próbkę (5 s komend)
python communicator.py --enroll-voice adam --record-voice-sample

# albo użyj własnego pliku WAV PCM16 przekazanego przez Adama
python communicator.py --enroll-voice adam --voice-sample probki/adam.wav

# lista profili i weryfikacja nowej próbki względem profilu domyślnego
python communicator.py --list-voice-profiles
python communicator.py --verify-voice adam --voice-sample probki/adam2.wav
```

After enrollment, `"voice_profile": "adam.voice"` appears next to
the user in the address book. An existing profile cannot be
overwritten by accident — it requires the explicit
`--replace-voice-profile` flag. This is a speaker-identification
prototype, not biometric authentication with password strength:
treat the verification result as a hint, not proof.

## Target conversation flow

1. **No stranger can speak to you** in this communicator: a
   connection only with a friend from the address book, `disabled`
   by default, audio only after your acceptance. Packets from
   others are rejected.
2. Before connecting you say the **`ksiazka`** command — you enter
   the address book and only there do you have access to the
   `polacz`, `dodaj` (add_user), `usun` (remove_user) and
   `dodaj adres` (add_USER_network_id) commands. Leaving the book
   with the **`wyjdz`** command. In the book you think/say/type
   **`polacz bakita`** (`zadzwon do bakita` also works) — Bakita
   gets a bell notification with a note of who is trying to connect
   and chooses: `odbierz` or `odrzuć`.
3. After acceptance you talk: by voice through a microphone and
   earpiece (PTT) or by text with the **`powiedz <tekst>`** command
   — the peer will see the text and hear it through TTS in a system
   voice or in the sender's default voice. A thought as text
   (`mysl <tekst>`) rings the friend, waits in a queue for
   acceptance and, once accepted, the peer hears it in the
   sender's cloned voice, through the V2K channel or headphones
   (the "Thoughts as text and the receiver's voice channel"
   section).
4. You finish with the **`rozlacz`** command — both sides return to
   `disabled` and that is the last anyone heard of you.

An honest limitation: the program does not read thoughts and does
not switch off voices heard outside it. You type commands in the
terminal, and ultimately speak them into a microphone (ASR). The
stranger block concerns connections in the communicator.

## Architecture

```text
Sygnalizacja: invite -> ringing (dzwoneczek) -> accept / reject / busy / end
Mikrofon -> PCM16 16 kHz -> (VAD) -> AES-256-GCM -> UDP   [tylko po akceptacji]
UDP -> kontrola książki adresowej -> AES-256-GCM -> replay protection
    -> jitter buffer -> słuchawka
```

## Installation

Python 3.10+ is required.

```bash
cd dyskretny-komunikator
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

On Linux the PortAudio library may also be needed, e.g. on
Debian/Ubuntu:

```bash
sudo apt install libportaudio2
```

## Checking without a microphone

```bash
python communicator.py --self-test
python -m unittest discover -s tests -v
```

## A conversation between two computers

First copy the example address book and enter yourself and your
friends in it (on both sides — everyone has their own book, in
which the other person must be marked as `friend`):

```bash
cp address_book.example.json address_book.json
python communicator.py --list-users
```

Both people use the same long passphrase for their pair (min. 12
characters; better a sentence of several words). If you set
`passphrase_env` in the address book, you give the passphrase
through that environment variable:

```bash
export COMMUNICATOR_PASSPHRASE_JAN="dlugie haslo tylko dla mnie i Jana"
```

Armani's computer, a conversation with his friend Jan from the
address book:

```bash
python communicator.py --user jan --port 5005
```

Jan's computer (in his address book Armani is also a `friend`):

```bash
python communicator.py --user armani --port 5005
```

An attempt to connect with a person outside the friends list:

```bash
$ python communicator.py --user ewa
Brak połączenia: użytkownik 'ewa' nie jest oznaczony jako znajomy (relation=acquaintance).
```

After starting, both sides are in the `disabled` state. One person
presses `c` + `Enter`, at the other the bell rings and they decide:
`a` + `Enter` (acceptance) or `r` + `Enter` (rejection). After
acceptance, `Enter` toggles PTT transmitting, and `e` + `Enter`
ends the connection from either side.

Options useful with a Bluetooth bone-conduction earpiece:

```bash
python communicator.py --list-devices
python communicator.py --user jan \
    --input-device 2 --output-device 5 --vad-threshold 600
```

Remember to allow UDP traffic on the chosen port in the system
firewall. The prototype is meant for a local network; do not expose
the port directly to the internet.

## Phone GUI (Termux + browser)

`gui.py` is a local HTTP server using only the stdlib (no new
dependencies), serving one page optimized for a phone: the
address-book list (name, relation, enabled, 🐕 dog_flag),
Connect/Accept/Reject/Disconnect/DND buttons, PTT transmitting,
connection status and a text command field working through the same
parser as the terminal (`parse_thought_command` + `BookMode`, so
e.g. first `ksiazka`, then `polacz bakita`). The rules are
unchanged: only friend+enabled may connect, audio flows only after
acceptance, a stranger has no entry.

In Termux, in the repo directory:

```bash
python gui.py
```

Then in the phone browser open `http://127.0.0.1:8765`. The server
listens only on 127.0.0.1 — do not expose it outside. Options:
`--port` (GUI port, default 8765), `--listen-port` (session UDP
port, default 5005), `--address-book`, `--passphrase`, `--dnd` and
`--user ID` — a session with a friend created right away, e.g. to
receive incoming calls; without `--user` the session is created at
the first press of Connect.

## Text messages

A real text chat between friends over the same encrypted control
channel (AES-256-GCM, `text`/`text_ack` packets). A message does
not require a voice connection and does not open one — audio still
flows only after acceptance. Only friend+enabled from the book may
write; packets from strangers/disabled users are rejected as with
calls. The receiver sends back a delivery acknowledgement, so your
own message changes status from `wyslana` to `dostarczona`. The
conversation history is only in session memory (max. 1000 characters
per message), anti-spam works the same as with `powiedz`.

In the GUI: a **💬 Napisz** button next to a friend in the book,
then a message field in the "Wiadomości" (Messages) section
(history with sender, time and status). By command:
`wiadomosc <tekst>` or `napisz <tekst>` to the selected friend,
optionally `wiadomosc do bakita <tekst>`. `powiedz <tekst>` still
means spoken text (TTS/default voice) during an accepted
connection.

Audio: if `sounddevice` is available, the GUI opens the microphone
and speaker like `Communicator.run()`; without it, signaling and
commands work, and the status on the page says plainly that there
is no sound. Ctrl+C in Termux ends the GUI.

## WebRTC — calls outside the LAN (NAT, user STUN/TURN)

The `--transport webrtc` transport (`webrtc_transport.py`) for
calls outside the local network: ICE traverses NAT, and TURN
helps with symmetric NAT. The rules are unchanged: friend+enabled
only, SDP/ICE signalling over the existing encrypted session
channel only to that friend and only after call acceptance, the
sender consent gate and the receiver channel apply, and
`zgoda wylacz` closes the transport.

- **No third-party server by default.** STUN/TURN only as supplied
  by the user: `--stun-url stun:...`, `--turn-url turn:...` or
  `COMMUNICATOR_STUN_URL`, `COMMUNICATOR_TURN_URL`,
  `COMMUNICATOR_TURN_USERNAME`, with the password only in
  `COMMUNICATOR_TURN_CREDENTIAL`. Without configuration the ICE
  list is empty (host candidates only, i.e. LAN). Signalling goes
  through no server by default; the user's own signalling server
  can be recorded in `COMMUNICATOR_SIGNALING_URL`.
- The real stack is the optional **aiortc** dependency
  (`pip install -r requirements-webrtc.txt`): a data channel for
  text/RTT and a PCM16 16 kHz audio path. Without aiortc the
  transport reports unavailability with a clear reason and the
  communicator works as before (UDP/Tor/Redis). WebRTC audio
  flows only with a connected peer, with no silent UDP fallback.
- The Rust/Node/Kotlin cores carry a WebRTC interface with these
  rules and a fake backend for tests; a real stack there needs an
  external library (Node: browser `RTCPeerConnection` or a user
  package, Kotlin: `org.webrtc`, Rust: a crate) and is honestly
  marked unavailable in the core. See the core READMEs.
- Untested: real NAT/TURN traversal without a user server and a
  two-device WebRTC call.

## Android (app on the Kotlin core)

The `android/` app on the shared Kotlin core: address book with
local storage, ring with accept/reject (audio only after
acceptance, disabled by default), physical PTT button (volume
key and Bluetooth button), Bluetooth audio, Opus via MediaCodec
with PCM fallback, a live RTT field, and sender-consent and
chatbot (labelled bot) switches in the UI. Build and details:
`android/README.md`. A debug APK was built manually without Gradle (962 KB,
  debug signature, details in `android/README.md`), but it has
  not been installed or tested on a device; Android system RTT (Telecom) is only a
note/interface for the future.

## Prototype limitations

- The Opus codec is done and the default (`--codec opus`, about
  24 kbit/s instead of 256 kbit/s PCM), but it needs `opuslib` +
  libopus; without the library the PCM fallback applies and the
  Opus compression test is skipped, not passed.
- Outside the local network: the Tor transport works
  (`--transport tor`, the friend's `.onion` address; needs a
  running Tor and an onion service on the receiver's side),
  WebRTC works (`--transport webrtc`, optional aiortc, user
  STUN/TURN only; real NAT/TURN traversal untested without a
  user server), and Redis provides presence and an invite
  mailbox — Redis is not an audio relay. Direct UDP alone does
  not traverse NAT.
- The sender's identity is confirmed by the pair secret from
  QR/X25519 pairing or a separate `passphrase_env` per pair; no
  forward secrecy. With one general passphrase for all friends,
  any of them could impersonate another — which is why the QR
  pairing pair secret or a separate `passphrase_env` is
  recommended.
- Metadata (IP addresses, packet times and sizes) is visible to
  the network; the Tor transport hides both sides' IP addresses.
- Android `android/` on the Kotlin core has the book, ring with
  acceptance, physical PTT, Bluetooth audio, Opus and RTT in
  code, a manually built debug APK is untested on a device; Android
  system RTT is only a note for the future.

## Next steps

The plan list is empty in code: Opus, QR/X25519 pairing, RTT,
WebRTC and Android are implemented. What remains is only
verification on real hardware and user servers, which cannot be
done in this environment: a WebRTC call through a real user
NAT/TURN, a built APK tested on a phone, and Android system RTT.

## The user's default voice (Fish Audio)

The `voice_clone.py` library adds every user's default voice:

- The **`nagraj probke glosu`** command activates recording a sample
  once (about 20 s, the program shows a text to read). The sample
  becomes the user's default voice, e.g.
  `set Armani.voice == {domyślny głos: Armani}`.
- **The default voice cannot be changed.** A second recording for
  the same user is rejected before recording.
- Every user records the sample themselves, on their own device and
  with their own consent. The program does not fetch samples from
  other users and does not send the sample to the peer.
- The `powiedz <tekst>` command synthesizes the sentence in the
  sender's default voice via Fish Audio (model `s3-pro-free`) and
  transmits the audio over the encrypted channel; the peer hears
  the sender's voice, not a system voice. Without a sample or
  without a key the old mode applies: text + system TTS.
- API key: the `FISH_API_KEY` environment variable (a fish.audio
  account, API Keys section). `ffmpeg` is needed to decode audio to
  PCM.
- Samples lie in `voice_samples/` and are excluded from git and
  packages as biometric data. List: `--list-default-voices`,
  recording from the CLI: `--record-default-voice`.

### Offline alternative: phoonnx

The **phoonnx** package in alpha version **13.4.1a1** clones a
speaker from a reference recording and works without a network
(after downloading voices/models), so it is a candidate for a local
replacement of Fish Audio for the user's default voice. Installing
the alpha version:

```bash
pip install --pre phoonnx
```

The consent rules are unchanged: we clone only the user's own
sample, recorded by themselves on their device. phoonnx is not yet
wired into the communicator — this is a note for a possible
integration.

## Piper TTS: a cloned-voice model, local synthesis

Yes, Piper is useful in this code — as the **first synthesis
path for thoughts and `powiedz`**, because the Piper model
is the **sender's cloned voice**: a private `.onnx` +
`.onnx.json` file trained from the user's own sample/
recordings, with their consent, under the same immutable
default-sample rule. Synthesis happens locally at the sender,
offline and privately, with no cloud and no API key; the
receiver gets finished audio over the encrypted channel, as
with Fish Audio. Module: `piper_tts.py`.

Synthesis order (`--tts`, default `auto`, also the
`COMMUNICATOR_TTS` environment variable):

1. **Piper clone** — local Piper with the sender's
   cloned-voice model (offline).
2. **Fish Audio** — the cloud clone from the one-time sample.
3. **System TTS** — text the receiver hears in the system
   voice (espeak-ng/say/SAPI).
4. **Plain text** when no TTS is available.

`--tts piper` skips the cloud (Piper, then system/text),
`--tts system` skips Piper and Fish. A Piper error or timeout
ends in a fallback, not a dropped call. Rules unchanged:
friend only, audio only after acceptance, the receiver's
channel can be muted. Telemetry sees the
`piper_cloned_voice` mode, without any text content.

The voice model is **private** (biometric data, like the
sample): never in the repo, the zip or any package, its path
only in the user's own configuration. `.gitignore` covers
`*.onnx`, `*.onnx.json` and the `voice_models/`,
`piper_models/` and `models/` directories. Every user has
their own model from their own sample; another user's model
is never downloaded or used. The code downloads nothing.

Configuration (flags or environment variables):

```sh
pip install -r requirements-piper.txt   # optional: piper-tts
export COMMUNICATOR_PIPER_MODEL=$HOME/voice_models/armani-klon.onnx
python communicator.py --user bakita --tts auto
# or: --piper-model ~/voice_models/armani-klon.onnx
# binary outside PATH: --piper-bin /path/piper
#                      or COMMUNICATOR_PIPER_BIN
```

Without the binary or the model the backend is unavailable
and the communicator works as before (Fish/system/text).

Honest limitation — **training the model**: this code accepts
a ready Piper model and synthesizes with it locally. Training
the model itself (piper-train) does not happen in this code
and is **not a single 20 s sample** like instant cloning in
Fish Audio. Realistically it takes: your own voice recordings
with transcripts (a training set, not one sample), training
off the phone (a computer/GPU, the OHF-Voice/piper1-gpl
project, formerly rhasspy/piper), and copying the resulting
`.onnx` + `.onnx.json` onto the device locally. We promise
neither clone quality nor training on the phone (G54). A
ready Polish catalog model (e.g. `pl_PL-gosia-medium` or
`pl_PL-darkman-medium` from the `rhasspy/piper-voices`
repository on Hugging Face) is only for **testing the path**
and is explicitly **not the user's cloned voice**.

Installing Piper: the PyPI package `piper-tts`
(`requirements-piper.txt`, version 1.9.2; wheels for
Windows/macOS/Linux glibc, no Android/Termux wheel) or a
binary from the Piper project.

**Binary backend for Android/Termux (sherpa-onnx).** The
original piper binary does not exist for Android, and a
Linux glibc arm64 binary will not run on Android.
sherpa-onnx (k2-fsa, Apache-2.0) ships ready Termux
aarch64 binaries: the
`sherpa-onnx-v1.13.8-android-aarch64-termux-static.tar.bz2`
package from the official GitHub releases contains
`bin/sherpa-onnx-offline-tts`, which synthesizes Piper
VITS models offline with `tokens.txt` and an
`espeak-ng-data` directory. v1.13.8 is deliberate:
sherpa-onnx v2.x removed espeak-ng, and a Piper model
needs its phonemization. The installer
`scripts/piper-android.py` downloads the package and
`espeak-ng-data.tar.bz2` from the official k2-fsa releases
into a user directory outside the repo
(`~/.local/share/komunikator/sherpa-onnx`), prepares a
copy of the private model for sherpa-onnx (metadata in a
`.sherpa.onnx` copy plus `tokens.txt` from `.onnx.json`,
original untouched) and tests synthesis to WAV. It
downloads no voice models. On the G54 in Termux:

```sh
python3 scripts/piper-android.py --dry-run
python3 scripts/piper-android.py --model $HOME/voice_models/armani-klon.onnx
export COMMUNICATOR_PIPER_BACKEND=sherpa
export COMMUNICATOR_SHERPA_BIN=$HOME/.local/share/komunikator/sherpa-onnx/bin/sherpa-onnx-offline-tts
export COMMUNICATOR_ESPEAK_DATA_DIR=$HOME/.local/share/komunikator/sherpa-onnx/espeak-ng-data
export COMMUNICATOR_PIPER_MODEL=$HOME/voice_models/armani-klon.sherpa.onnx
export COMMUNICATOR_PIPER_TOKENS=$HOME/voice_models/tokens.txt
python communicator.py --user bakita --tts piper
```

The backend is chosen with `--piper-backend auto|piper|sherpa`
or `COMMUNICATOR_PIPER_BACKEND`; in `auto` mode without a
piper binary the communicator takes sherpa-onnx from PATH
or the installer directory by itself. Synthesis order and
rules unchanged. Honestly: tested here with a fake
sherpa-onnx binary, model preparation and installer
dry-run; the real binary on the G54 and clone quality are
not tested yet. Without a binary the path falls back to
Fish/system/text.

## Thoughts as text and the receiver's voice channel (V2K / headphones)

The flow described by Armani: the user thinks something, the
communicator receives the thoughts in text form, the voice profile
(cloned, set for each user) is laid under the TTS, and in that form
communication is established with the user who accepts the call.
Communication with another user also happens in a V2K way or a
similarly working system.

How it works in code (`thought_voice.py`, `voice_delivery.py`):

1. **Thought source** (`ThoughtSource`) hands over ready thought
   text. Implementations: typed manually (the `mysl <tekst>`
   command, also `thought`, works in the terminal and in the GUI
   command field), from a file (`FileThoughtSource`, one thought
   per line, appended lines) and a place for a future external
   source, e.g. a BCI (`ExternalThoughtSource`, backend plugged
   in as a callback).
2. **Validation and anti-spam**: empty text and text longer than
   1000 characters (like text messages) are rejected.
3. **Connection**: a thought goes only to a friend+enabled from
   the book. With no active call, the thought itself starts
   ringing the selected friend and waits in a queue (limit 20
   thoughts, 120 s timeout) for the receiver to accept. No audio
   flows before acceptance; rejection, hang-up or timeout clear
   the queue and the thoughts are not sent.
4. **Sender's voice**: after acceptance the text is synthesized
   in the sender's cloned voice, in this order: local Piper
   with the cloned-voice model (offline, see the Piper TTS
   section) -> Fish Audio (only their own sample with consent;
   the sample never travels to the receiver) -> text the
   receiver hears in the system TTS, or sees as text without
   TTS. A synthesis error also ends as text.
5. **Receiver channel** (`VoiceDeliveryChannel`): the voice
   reaches the receiver through a V2K (voice-to-skull) channel or
   a similarly working system, or through headphones/speaker. The
   channel choice is user configuration
   (`--voice-delivery headphones|v2k`, headphones by default;
   during a call the `kanal sluchawki` / `kanal v2k` command).
   The receiver can switch the channel off or mute it at any time
   with `kanal wycisz` (again: `kanal wlacz`) — a disabled channel
   blocks voice delivery, with no silent fallback.

Honest limitations: the prototype **does not read thoughts** — it
receives text from a connected source, and no real thought source
exists in this code. The code **contains no real V2K transmitter**
and does not claim one exists in the prototype: the `v2k` channel
is an interface for a future external backend, and without a
connected backend the voice automatically falls back to
headphones/speaker, which already work today through audio
playback. The rules are unchanged for the V2K channel too: only a
friend from the book, delivery only after the receiver accepts the
call, and the receiver can switch the channel off at any time.

## Rust port (the rust/ directory)

The communicator core ported from Python to Rust in the separate
[`rust/`](rust/README.en.md) directory: the address book
(friend+enabled), the session state machine with audio only after
acceptance, text messages only to friends, the thought flow
(text → sender's voice → V2K/headphones channel switchable off by
the receiver) and CLI commands (`zadzwon`, `rozlacz`, `mysl`,
`wiadomosc`, `ksiazka`, `kanal`). Standard library only, zero
dependencies — `cd rust && cargo test --offline`. Network
cryptography (AES-GCM, X25519), UDP/Tor/Redis transport, hardware
audio, GUI and Android are not ported yet; the ported/not-ported
list is in [`rust/README.en.md`](rust/README.en.md).

## Node.js (the node/ directory) and translations between Python, Node, Rust and Kotlin

The communicator core in Node.js in the separate
[`node/`](node/README.en.md) directory: the address book
(friend+enabled), the ID rule (network address primary, phone
alternative, ID type catalog with pager/capcode), the session
state machine with audio only after acceptance, the thought
flow, the V2K/headphones channel switchable off by the receiver,
the XCAP client and CLI commands (`zadzwon`, `rozlacz`, `mysl`,
`wiadomosc`, `ksiazka`, `kanal`). Zero external dependencies,
Node >= 18:

```sh
cd node && node --test        # core tests
node src/main.js ksiazka      # CLI demo
# on the phone in Termux: pkg install nodejs
```

The Py2node, Node2py, Rust2node and Node2rust translation
tables are in [`node/README.en.md`](node/README.en.md), and
Py2rust and Rust2py in [`rust/README.en.md`](rust/README.en.md).
Network cryptography (AES-GCM, X25519), UDP/Tor/Redis
transport, GUI, ASR, real Fish/Piper backends, hardware
audio/Opus and Przypał are not ported to Node. The `js/`
directory with GUI OpenTelemetry stays separate.
## Kotlin (the kotlin/ directory) and the Android app

The fourth core language: pure Kotlin/JVM in the separate
[`kotlin/`](kotlin/README.en.md) directory, zero dependencies,
no Gradle (plain `kotlinc` compilation). Why: a native Android
app without Termux — the same core (friend+enabled book, the ID
rule with the 41-type catalog, the session with audio after
acceptance, the thought flow, the receiver-switchable
V2K/headphones channel, the XCAP client, allowlist telemetry,
CLI commands) runs on the JVM and is shared with the
`android/` app through `sourceSets` in
`android/app/build.gradle` (only the CLI demo `Main.kt` and
`XcapHttp.kt` are excluded, because `java.net.http` does not
exist on Android). The `android/` app uses the core book and
session: in-app book with local storage, ring with acceptance,
physical PTT button, Bluetooth audio handling, Opus, RTT,
sender consent and chatbot in the UI are in code; building the
APK needs Android Studio/SDK and the manually built debug APK is untested on a
device (details: `android/README.md`). The Rust/Node/Kotlin
cores also carry RTT and a WebRTC interface with the Python
rules.

```sh
cd kotlin && ./run-tests.sh   # core tests (no JUnit)
./build.sh                    # CLI demo to build/komunikator-kotlin.jar
java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar ksiazka
# on the phone in Termux: pkg install kotlin openjdk-17
```

The Kotlin2py, Py2kotlin, Kotlin2rust, Rust2kotlin,
Kotlin2node and Node2kotlin tables are in
[`kotlin/README.en.md`](kotlin/README.en.md). Network
cryptography, UDP/Tor/Redis transport, GUI, ASR, real
Fish/Piper/sherpa backends, hardware audio/Opus and Przypał
are not ported to the Kotlin core.

### Core translations in every direction

The communicator core exists in four languages (Python in the
repo root, `node/`, `rust/`, `kotlin/`) and translations work
both ways between every pair — twelve directions:

| Direction | From → to | Table location | Core status |
|---|---|---|---|
| Py2node | Python → Node | [`node/README.en.md`](node/README.en.md) | book, 41 ID types, session, thoughts, channel, XCAP, telemetry, CLI |
| Node2py | Node → Python | [`node/README.en.md`](node/README.en.md) | Python has the whole Node core and more |
| Rust2node | Rust → Node | [`node/README.en.md`](node/README.en.md) | module by module, same rules |
| Node2rust | Node → Rust | [`node/README.en.md`](node/README.en.md) | module by module; Rust XCAP has no HTTP transport |
| Py2rust | Python → Rust | [`rust/README.en.md`](rust/README.en.md) | book, 41 ID types, session, thoughts, channel, XCAP, telemetry, CLI |
| Rust2py | Rust → Python | [`rust/README.en.md`](rust/README.en.md) | Python has the whole Rust core and more |
| Kotlin2py | Kotlin → Python | [`kotlin/README.en.md`](kotlin/README.en.md) | Python has the whole Kotlin core and more |
| Py2kotlin | Python → Kotlin | [`kotlin/README.en.md`](kotlin/README.en.md) | book, 41 ID types, session, thoughts, channel, XCAP, telemetry, CLI |
| Kotlin2rust | Kotlin → Rust | [`kotlin/README.en.md`](kotlin/README.en.md) | module by module; Rust XCAP has no HTTP transport |
| Rust2kotlin | Rust → Kotlin | [`kotlin/README.en.md`](kotlin/README.en.md) | module by module, same rules |
| Kotlin2node | Kotlin → Node | [`kotlin/README.en.md`](kotlin/README.en.md) | module by module; Node XCAP async, Kotlin synchronous |
| Node2kotlin | Node → Kotlin | [`kotlin/README.en.md`](kotlin/README.en.md) | module by module, same rules |

Core parity (2026-12-23): the friend+enabled book, the ID rule
(network address primary like a pager, phone alternative, the
41-type catalog with the same validation), the session with
audio after acceptance, the thought flow with its queue and
the receiver-switchable V2K/headphones channel, text messages
to friends, CLI commands, the XCAP client, allowlist telemetry, the
sender consent gate and the labelled chatbot bot contact are
in all four languages. Outside the core and not
ported to Node/Rust/Kotlin: network cryptography (AES-GCM, X25519),
UDP/Tor/Redis transport, GUI, ASR, real Fish/Piper backends,
hardware audio/Opus, Przypał, plus the telemetry OTLP exporter
and the Rust XCAP HTTP transport (no crates). This is not 1:1
parity with all of Python.



## XCAP (RFC 4825, off by default)

XCAP is used in IMS/SIP to keep contact lists (resource-lists),
presence authorization rules (pres-rules) and user settings on a
server, edited over HTTP/XML. The `xcap.py` module (equivalent
`node/src/xcap.js`) is an XCAP client with an injected transport:
an in-memory implementation for tests and HTTP (urllib in
Python, built-in fetch in Node), with no new dependencies.
Operations: get/put the contact list (resource-lists XML),
get/put presence rules mapped onto friend+enabled from the book
(allow only an active friend, a stranger rejected even with a
server-side allow), ETag/If-Match with a 412 conflict reported as
an error. The XCAP user address is also an ID type in the
catalog: `xcap:armani@example.org`.

Off by default: without deliberate configuration
(`COMMUNICATOR_XCAP_URL` + `COMMUNICATOR_XCAP_USER` or client
parameters) nothing is sent and there is no background
synchronization; the XCAP server is only the one the user points
to, and the contact list goes out only on an explicit put. Phone
numbers and IDs never enter telemetry. Honestly: a real IMS/XCAP
server is untested — tests run on an in-memory/fake transport.
In Rust the XCAP client is not ported, only the `xcap:` ID type
exists.

## OpenTelemetry telemetry (Python and JS, off by default)

Optional OpenTelemetry instrumentation: the `telemetry.py`
module in Python and the `js/telemetry.js` module in the GUI
page (opentelemetry.js, the [`js/`](js/README.md) directory).
The communicator works without these libraries exactly as
before — the import is optional and missing packages only
produce a message.

Enabling is deliberate and it is off by default:

```sh
pip install -r requirements-telemetry.txt   # only if you enable it
python communicator.py --telemetry          # console exporter, local
COMMUNICATOR_TELEMETRY=1 python gui.py       # or the env variable
# network OTLP exporter only to your own endpoint:
python communicator.py --telemetry --telemetry-exporter otlp \
    --telemetry-endpoint http://127.0.0.1:4318
```

GUI page: `http://127.0.0.1:8765/?telemetry=1` (browser
console), and with `telemetryExporter=otlp` plus
`telemetryEndpoint=...` only to an endpoint you provide.
Without the parameter the page works as before, also offline.

Only event types and outcomes are collected, as spans plus the
`communicator.events` counter: calling, accept/reject,
disconnect, a thought from queue to delivery, voice synthesis,
the delivery channel (headphones/v2k/muted), text messages.
The privacy rule is absolute: telemetry contains **no thought
or message content, no voice samples, no contact names or
identifiers, no IP addresses and no device identifiers** —
only the event type, outcome (ok/rejected/timeout), channel,
synthesis mode, thought source, text length bucket, durations
and counters. An attribute whitelist in `telemetry.py` and
`js/telemetry.js` enforces this: an unknown key or a value
outside the allowed set is dropped, so content cannot reach a
span. An endpoint alone, without enabling, sends nothing.

## Anti-spam: kick for repeating a word

The program analyzes written words from `powiedz` messages (and
words spoken aloud when future speech recognition passes them
through `feed_spoken_words()`):

- If the same user says/writes **the same word 3 times within 3
  minutes**, they are **kicked from the connection**: the connection
  ends, and for the next 3 minutes their connection attempts are
  rejected (busy) without a bell.
- Words are normalized (case, Polish diacritics and punctuation do
  not matter), each user's counter is separate, and repetitions
  older than the time window do not add up.
- Your own messages are also analyzed: a spamming message is blocked
  before sending.
- Settings: `--spam-limit` (default 3, `0` disables anti-spam),
  `--spam-window-seconds` (default 180), `--spam-kick-seconds`
  (default 180). Note: a limit of 3 is strict — in a normal
  conversation a word like "nie" is easy to repeat 3 times in 3
  minutes.
- Phrases specially covered by anti-spam (`WATCHED_PHRASES`):
  `dokładnie`, `skurwysyn`, `*paweł*`, `*nie ma pieniędzy*`,
  `*nie wierzę*`, `przypał*`, `*dziwk*`. The asterisk is a wildcard
  (`*paweł*` = a word containing "pawel", `przypał*` = a word
  starting with "przypal", `*dziwk*` = a word containing "dziwk"),
  and multi-word phrases are detected as a whole. Every occurrence
  of such a phrase counts toward the limit just like a word
  repetition: 3 occurrences within 3 minutes = kick.

## Collective definitions: everyone and no one

- **`all` = everyone**: all active friends from the address book
  (`relation="friend"`, `enabled=true`). Contacts and blocked users
  are not included — the friends-only connection rule still
  applies.
- **`noone` = no one**: the empty set, no connection with anyone.
- Usage: `--user all`, `--user noone` and the commands `polacz all`
  and `polacz noone` (also `zadzwon do all`).
- `polacz all` calls each friend **in sequence**: after a rejection,
  busy, no answer or the other side ending the conversation, the
  program moves on to the next one. The `rozlacz` command interrupts
  the whole queue.
- `all` and `noone` are reserved identifiers: you cannot add a user
  with such an id.

## Opus codec, voice commands, QR pairing, Android

- **Opus** (`--codec opus`, default): a 640 B PCM frame compressed
  to about 46 B (~24 kbit/s); requires `opuslib` + libopus, without
  it PCM applies.
- **Voice commands** (`--asr`): offline Vosk speech recognition (the
  Polish model in `VOSK_MODEL_DIR`); the recognized text goes to the
  same parser as typed commands, and the speaker's voice is verified
  against the owner's default voice profile.
- **QR/X25519 pairing**: `--pairing-code` shows your own QR code,
  `--pair KOD` adds a friend and derives a shared pair secret
  instead of a manual passphrase. Private key: `pairing_key.json`
  (outside git).
- **Android**: the app in `android/` (book, ring with acceptance,
  physical PTT, Bluetooth audio, Opus, RTT, consent and chatbot
  UI), built in Android Studio; manually built debug APK untested on a device.

## The transport-tor rule

With `--transport tor` the communicator's traffic goes through the
**Tor** network instead of direct UDP:

- UDP does not pass through Tor, so packets go over a TCP connection
  through the local Tor SOCKS5 proxy (`127.0.0.1:9050`) to the
  friend's `.onion` address, with a frame-length prefix
  (`tor_transport.py`),
- AES-256-GCM encryption, the friends-only rule, the bell and
  acceptance work the same; Tor adds hiding both sides' IP
  addresses,
- it requires a working Tor (Tor Browser or the `tor` service) and
  an onion service on the receiver's side pointing at the
  communicator port,
- `--transport tor` is wired into the session: sending goes through
  SOCKS5 to the friend's `.onion` address from the book, receiving
  listens on the local TCP port of the onion service.

> **A note on Stem:** the Stem library for controlling Tor is mostly
> unmaintained, and its latest version 1.8.1 came out in September
> 2022. For a new Tor-control feature in the communicator, treat
> Stem as a dependency to replace, not a foundation. The current
> transport-tor does not use Stem — it connects directly through
> SOCKS5.

## Redis signaling (presence + invite mailbox)

`redis_signaling.py` adds Redis/PSYNC ideas to the communicator:

- **presence with TTL** (`presence:<user>`, 30 s): before calling you
  can see whether a friend is online; the key expires by itself
  after disconnecting,
- **an invite mailbox on Streams** (`invite:<user>`) with ACK
  receipt confirmation: an invite waits for the receiver also
  offline, like the backlog in PSYNC partial resynchronization, and
  disappears only after ACK,
- enabling: `--redis-url redis://127.0.0.1:6379/0` (the `redis`
  package, `pip install redis`); the session refreshes presence
  every 10 s, when calling shows whether the friend is online and
  leaves an invite in their mailbox, and checks its own mailbox
  every 2 s — an invite rings only from the selected friend from the
  book (a stranger is rejected and acknowledged with ACK), audio
  still only after acceptance; when Redis is unavailable, the
  session keeps working without signaling,
- without a server the module works on an in-memory equivalent
  (tests/one process),
- Redis sees only signaling metadata; audio and content are still
  encrypted by AES-256-GCM, so it is best to run your own Redis.

## Introduced technologies

### Offline Protocol 0.35 — position without a queue (`offline_heartbeat.py`)

Introduced. A location heartbeat is sent **once** over a live
Bluetooth LE or Wi-Fi Direct link (`ephemeral: true`): no outbox,
retry or relay copy, so an old position does not pile up behind a
newer one, and without a live link the send simply fails
(`LinkUnavailable` after exactly one attempt) and nothing waits in
a queue. The position is shared only by the user themselves, with
their consent (`consent=True`), and only to a friend from the
address book. The receiver accepts a heartbeat only from a friend,
does not store the position (ephemeral, 30 s freshness) and
immediately evaluates the Przypał alert: dogs bark for a dog-flagged
person from their alert distance down to 0 m, louder on approach,
from the direction of approach (stereo pan); mute always works, DND
only quietens.

### livekit-plugins-moses 0.2.0 — Polish speech recognition (`moses_stt.py`)

Introduced as a selectable ASR engine: `--asr-engine moses`
(by default `--asr` = offline Vosk). Recognition is set to Polish
with the `language="pl"` parameter; short utterances recognized
first as English are decoded again in Polish — useful for short
commands like "rozlacz". The recognized text goes to the same
command parser as typed text and executes the same way (ksiazka,
polacz, rozlacz, oznacz...). Note: this is a hosted service (in
Germany, requires a `MOSES_API_KEY` API key, the
`livekit-plugins-moses` package and network access), unlike the
offline Vosk; without the package/key the program reports
unavailability and keeps working on typed commands.

### HarmoChrono — live voice isolation (`harmochrono_isolator.py`)

Introduced: `--voice-isolator`. A streaming 16/48 kHz voice isolator
running locally on the CPU (pure ONNX, no PyTorch and no cloud),
suppressing bystanders' voices, reverberation and street noise. It
cleans the microphone audio before command recognition (STT), VAD
and PTT transmission. Installation: `pip install harmochrono` (or
the `livekit-plugins-harmochrono` plugin); without the package the
audio passes through unchanged and the program reports that. Note:
the model picks foreground speech based on acoustic cues — it does
not authenticate the speaker and does not guarantee it will keep a
particular voice, so verification against the owner's voice profile
is still needed. Code/plugin Apache-2.0, model weights
CC-BY-NC-SA-4.0 (research/non-commercial use).
