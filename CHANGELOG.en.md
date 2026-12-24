## 2026-12-24 — GUI: WebRTC diagnostics and audio controls

- Added a connection-quality panel for RTT, jitter, packet loss, codec, bitrate, P2P/TURN route, and ICE/DTLS states. Values come from RTCStats; unavailable samples display as “—”, and bitrate requires two samples.
- Added audio-path status and local sliders for microphone gain, playback volume, and VAD threshold. Inputs are range-validated and applied locally.
- Refreshed the responsive GUI, button hierarchy, and added contact context actions for calling, messaging, and copying the contact ID.
- Limitations: detailed statistics are available only with an active aiortc transport and depend on metrics reported by the RTC stack; real NAT/TURN validation requires a configured server and two devices.

## 2026-12-24 — Jarvis / WebRTC (tests)

- Added PCM bridge edge-case tests: incomplete frames, backpressure and oldest-frame dropping, session isolation, and transport failure. Test coverage and limitations are documented in `docs/JARVIS_WEBRTC_TESTS.en.md`.

# Changelog — Discreet voice communicator

[Wersja polska](CHANGELOG.md)

Full history of changes to the prototype since the project started
on 2026-12-12. Entries are in chronological order, newest first.
The project's governing principle has not changed since day one:
**no stranger may speak to the user** — a connection is possible
only with a friend from one's own address book, everyone defaults
to disabled, and audio flows only after the receiver accepts the
call.

## 2026-12-23

- **RTT — real-time text, character by character** (`rtt.py`,
  `communicator.py`, `gui.py`, Rust/Node/Kotlin cores, Android):
  like the RTT call option on a phone, characters appear on the
  receiver's side while being typed in an accepted call with a
  friend. Off by default on both sides; `rtt wlacz` on both,
  `rtt wylacz` at any time stops the stream immediately,
  `rtt status`, `rtt <text>` in the terminal, a live field in
  the GUI and in the Android app. Explicit enabling is the
  sender's consent to this stream, nothing before acceptance or
  to a stranger, history only in the session, telemetry without
  content (`rtt.frame`). Sequenced frames, ordering and
  duplicates handled, limits chunk 32 / line 1000 / rate 100
  characters/s. RFC 4103 as the model, our own implementation
  in the communicator protocol, not carrier compatibility; the
  chatbot is not part of RTT. Android system RTT is only a
  note/interface, untested.

- **WebRTC outside the LAN** (`webrtc_transport.py`,
  `--transport webrtc`, Rust/Node/Kotlin cores): ICE through NAT,
  STUN/TURN only from user configuration (`--stun-url`,
  `--turn-url`, `COMMUNICATOR_STUN_URL` /
  `COMMUNICATOR_TURN_URL` etc.), no third-party server by
  default, SDP/ICE signalling over the encrypted session channel
  only to the friend after acceptance, sender consent gate and
  receiver channel apply, `zgoda wylacz` closes the transport.
  The real Python stack is optional aiortc
  (`requirements-webrtc.txt`); without it the communicator works
  as before. The cores carry an interface with a fake backend;
  a real stack needs an external library and is marked
  unavailable. Real NAT/TURN and a two-device call are untested
  without a user server.

- **Android finished in code** (`android/`): address book with
  local storage, ring with accept/reject (audio only after
  acceptance), physical PTT button (volume key, Bluetooth
  button), Bluetooth audio, Opus via MediaCodec with PCM
  fallback, live RTT field, sender consent and chatbot (labelled
  bot) in the UI, build instructions in `android/README.md`.
  A debug APK was built manually without Gradle (962 KB,
  debug signature), not installed or tested on a device. The README "Next
  steps" list is empty in code; only verification on real
  hardware/user servers remains.


- **Documentation cleanup: stale plans removed from the READMEs**
  (README PL/EN, Rust/Node/Kotlin core READMEs,
  `android/README.md`): the Opus codec and QR/X25519 pairing are
  off "Next steps" because they are done (Opus the default at
  about 24 kbit/s with a PCM fallback, the compression test
  skipped without opuslib/libopus). The false "no Opus codec"
  limitation is gone. Outside the LAN is now described honestly:
  the Tor transport and Redis signalling already exist, WebRTC/
  TURN for direct UDP through NAT is what is missing. Android is
  described as a skeleton with an on-screen PTT button, Bluetooth
  only as a permission, PCM instead of Opus in the app and an
  unbuilt APK; only WebRTC/TURN and finishing Android remain in
  the plans. Core translation tables fixed: the sender consent
  gate and the chatbot have counterparts in all four languages,
  not "to be ported".

- **Chatbot as a separate bot contact** (`chatbot.py`,
  `communicator.py`, `gui.py`, Rust/Node/Kotlin cores): an option
  to talk to a chatbot, e.g. DeepSeek, another OpenAI-compatible
  endpoint, or a local Ollama, when someone is bored. The bot is
  clearly labelled (`relation="bot"`, "Chatbot (bot, nie
  człowiek)" — bot, not a human), is neither a human nor a friend,
  is off by default, is enabled only by the local owner
  (`chatbot wlacz`, GUI button), and talks only on the user's
  command (`wiadomosc/mysl do chatbota <text>`, `chatbot <text>`);
  it never calls or writes first and has no access to the address
  book, location or other conversations. Replies are labelled as
  chatbot, system voice, never the user's cloned voice; history
  lives only in the session and is cleared on disable/disconnect/
  `zgoda wylacz`. Sender consent gate on exactly that message,
  telemetry without content or key. API key only from an
  environment variable (`DEEPSEEK_API_KEY` etc.), model/endpoint
  configurable (`--chatbot-provider`, `--chatbot-model`); without
  a key the chatbot is unavailable with a clear reason. Plain
  warning: content to DeepSeek/API goes to the external provider,
  local Ollama stays on the device. Tests use a fake backend, no
  network; the real DeepSeek API is untested without a user key.

- **Sender consent gate and the local owner** (`sender_consent.py`,
  `communicator.py`, `gui.py`, the Rust/Node/Kotlin cores): the rule
  symmetric to the receiver rule — no transmission leaves the user
  without their consent. An explicit command (`zadzwon`, `mysl`,
  `powiedz`, `wiadomosc`, `odbierz`, `rozlacz`, PTT) is consent for
  that one transmission, bound to its kind, recipient and content;
  everything automatic/background (retransmission, queued thoughts
  from a background source, resends, presence/heartbeat, telemetry,
  XCAP, Przypał location, Mindshare, hosted ASR) requires separate
  conscious enabling and is off by default. Commands
  `zgoda wlacz|wylacz|status` (also in the GUI),
  `--zgoda-automatyczna` at startup; `zgoda wylacz` clears the
  thought and frame queues, turns PTT off and invalidates tokens,
  and re-enabling resends nothing silently. The same gate in Rust,
  Node and Kotlin, with tests. The permission model is clarified at
  the same time: the owner/root is always local — every user is the
  "Armani" of their own system with the true `ROOT_PERMISSION` only
  there, there is no global administrator and no remote consent, a
  foreign entry carrying `ROOT_PERMISSION` gives no power, and
  `FAKEROOT_PERMISSION` is a historical name mapped to the local
  owner's root.

- **Kotlin as the fourth core language and the
  Kotlin2py/Kotlin2rust/Kotlin2node translations and back**
  (`kotlin/`, `android/`, READMEs): pure Kotlin/JVM, zero
  dependencies, no Gradle (`kotlinc` compilation, tests via a
  small own runner without JUnit) — the friend+enabled book,
  the ID rule with the 41-type catalog and the same validation,
  the session with audio after acceptance, the thought flow
  with its queue, the receiver-switchable V2K/headphones
  channel, text messages, the XCAP client (injected transport,
  synchronous; HTTP only on JVM in `XcapHttp.kt`), allowlist
  telemetry off by default, CLI demo commands. Why: a native
  Android app without Termux — the core is shared with
  `android/` through `sourceSets` (without `Main.kt` and
  `XcapHttp.kt`), and the PTT skeleton uses the core book and
  session. Twelve translation directions between Python, Rust,
  Node and Kotlin: the six Kotlin ones in
  `kotlin/README.en.md`, the summary table in the main README.
  GitHub/GitLab CI gained a Kotlin job. Outside the core still
  not ported: network cryptography, UDP/Tor/Redis transport,
  GUI, ASR, real Fish/Piper/sherpa, audio/Opus, Przypał, the
  OTLP exporter. The APK build is untested (no Android SDK in
  the build environment).

- **Piper binary backend for Android/Termux:
  sherpa-onnx** (`piper_tts.py`, `scripts/piper-android.py`,
  `--piper-backend` flags in `communicator.py` and
  `gui.py`): the original piper binary does not exist for
  Android (no piper-tts wheel, a glibc binary will not
  run), so the offline cloned-voice model is synthesized
  by the ready `sherpa-onnx-offline-tts` binary from the
  `sherpa-onnx-v1.13.8-android-aarch64-termux-static`
  package (k2-fsa, Apache-2.0; v1.x deliberately, because
  v2.x removed the espeak-ng a Piper model needs). The
  installer downloads the package and `espeak-ng-data`
  from the official releases into a user directory outside
  the repo, prepares a copy of the private model (sherpa
  metadata in a `.sherpa.onnx` copy plus `tokens.txt` from
  `.onnx.json`, original untouched, model never in the
  repo/packages), tests synthesis to WAV and prints the
  environment variables; `--dry-run` downloads nothing.
  The `auto` backend takes sherpa-onnx by itself when no
  piper binary exists; synthesis order, friend+accept
  rules and content-free telemetry unchanged. Tests use a
  fake sherpa binary; the real binary on the G54 is
  untested.

- **Reverse translations Node2py, Node2rust, Py2rust and Rust2py
  and core parity** (`node/`, `rust/`, READMEs): a core audit
  across the three languages and the gaps filled — the ID type
  catalog complete at 41 types in Node and Rust (satellite
  satphone/iridium/globalstar/inmarsat/thuraya/isn/esn/meid and
  owner IoT mqtt/coap/rtsp/onvif/modbus/bacnet/upnp/telnet
  added with the same validation as Python), the XCAP client
  in Rust (`rust/src/xcap.rs`, in-memory transport, pres-rules
  mapped to friend+enabled; HTTP without crates not ported),
  allowlist telemetry in the Node core (`node/src/telemetry.js`)
  and Rust (`rust/src/telemetry.rs`), off by default, with no
  content/names/IPs/IDs. Six-direction translation tables:
  Py2node, Node2py, Rust2node, Node2rust in `node/README.en.md`,
  Py2rust and Rust2py in `rust/README.en.md`, a combined table
  in the main README. Still outside the core, not ported to
  Node/Rust: network cryptography, UDP/Tor/Redis transport,
  GUI, ASR, real Fish/Piper, audio/Opus, Przypał, the OTLP
  exporter. Tests: Node 51, Rust 52 (`cargo test --offline`),
  Python and Przypał unchanged.

- **Node.js, the user ID rule, the ID type catalog and XCAP**
  (`node/`, `communicator.py`, `xcap.py`, `rust/`): a user's
  primary identification ID is the network address (MAC etc.),
  as on pagers of old with no phone number — the account and
  the book entry work without a phone. A phone number always
  alternatively as an ID: your own (`id telefon +48...`) and
  entered at a contact in another user's book
  (`dodaj telefon <id> <numer>`, `--set-phone`), E.164
  normalization, uniqueness in the book, recognition by number
  the same as by address, but the number alone gives a stranger
  no connection (friend+enabled and acceptance unchanged), the
  number is never required, does not replace the network
  address and never enters telemetry; old books with a
  phone:/msisdn: `network_id` migrate the number to the phone
  field. An ID type catalog with format validation for each
  (`--list-id-types`, 41 types in Python): pager capcode/RIC
  POCSAG, flex, twotone, aprs, meshtastic, lora DevEUI,
  bluetooth, zigbee/thread EUI-64, nfc, rfid EPC, radio
  sip/p25/mdc1200/fleetsync/nxdn/dmr, cellular and satellite,
  owner's IoT and xcap; a contact by capcode works like by MAC.
  The communicator core in Node.js in the `node/` directory
  (zero dependencies, Node >= 18, `node --test`): the book, the
  ID rule and catalog, a session with audio after acceptance,
  thoughts, the V2K/headphones channel, CLI commands; the
  Py2node and Rust2node translation tables and the
  ported/not-ported list in `node/README.en.md`. The same ID
  rule and catalog in the Rust core (`rust/src/network_id.rs`).
  XCAP (RFC 4825): a client in Python (`xcap.py`) and Node
  (`node/src/xcap.js`), resource-lists and pres-rules mapped
  onto friend+enabled, in-memory and HTTP transport with no new
  dependencies, off by default, the server only the one the
  user points to, no background synchronization; a real IMS/XCAP
  server untested, in Rust only the `xcap:` ID type. GitHub and
  GitLab CI also run `node --test`. Tests:
  `tests/test_user_id.py`, `tests/test_xcap.py`, `node/test/`,
  `rust/tests/core.rs`.

- **Piper TTS with a cloned-voice model** (`piper_tts.py`,
  `requirements-piper.txt`): a local synthesis backend for
  thoughts and `powiedz` where the Piper model (`.onnx` +
  `.onnx.json`) is the sender's cloned voice from their own
  sample/recordings with consent. Order in `auto` mode: Piper
  clone (offline, privately, no cloud) -> Fish Audio ->
  system TTS -> text; `--tts piper|system|auto` (also
  `COMMUNICATOR_TTS`), paths via `--piper-bin`/`--piper-model`
  or `COMMUNICATOR_PIPER_BIN`/`COMMUNICATOR_PIPER_MODEL`. The
  voice model is private: never in the repo, the zip or any
  package (`.gitignore`: `*.onnx`, `*.onnx.json`,
  `voice_models/`), another user's model is never downloaded
  or used, and the code downloads nothing. Without the binary
  or model the backend is unavailable and the path works as
  before; a Piper error/timeout ends in a fallback. Telemetry:
  the `piper_cloned_voice` mode, without content. Honestly:
  the code accepts a ready model and synthesizes with it
  locally; training the model (piper-train, your own
  recordings with transcripts, off the phone) does not happen
  in this code and is not a single 20 s sample like Fish
  Audio. A ready Polish catalog model (`rhasspy/piper-voices`)
  is only for testing the path and is not a cloned voice.
  Tests: `tests/test_piper_tts.py` (fake binary and a dummy
  model, no network).

- **OpenTelemetry telemetry in Python and JS** (`telemetry.py`,
  `js/telemetry.js`, `requirements-telemetry.txt`,
  `js/package.json`): optional opentelemetry-api/sdk and
  opentelemetry.js instrumentation, off by default, enabled
  deliberately (`--telemetry` / `COMMUNICATOR_TELEMETRY=1`, GUI
  page `?telemetry=1`). Console exporter by default (local, no
  network); OTLP only to an endpoint provided by the user.
  Spans and the `communicator.events` counter: calling,
  accept/reject, disconnect, a thought from queue to delivery,
  voice synthesis, headphones/v2k/muted channel, text messages.
  Privacy is absolute: no thought or message content, voice
  samples, contact names, IP addresses or device identifiers —
  an attribute whitelist drops everything else. Without the
  packages the communicator works as before. Tests:
  `tests/test_telemetry.py`.

- **Thoughts as text and the receiver's V2K/headphones voice
  channel** (`thought_voice.py`, `voice_delivery.py`): the flow
  "the user thinks something → the communicator receives the
  thoughts in text form → the sender's cloned voice profile laid
  under the TTS → communication with the user who accepts the
  call", with communication with another user also in a V2K way
  or a similarly working system. The thought source is an
  interface (`ThoughtSource`): typed manually (the
  `mysl <tekst>` command, also `thought`, terminal and GUI), from
  a file (`FileThoughtSource`) and a place for a future external
  source, e.g. a BCI (`ExternalThoughtSource`). A thought goes
  only to a friend+enabled, with no call it starts ringing itself
  and waits in a queue (limit 20, 120 s timeout) for the receiver
  to accept; no audio before acceptance, rejection/hang-up/timeout
  clear the queue. After acceptance, synthesis locally at the
  sender in their default voice (Fish Audio, the sample never
  travels to the receiver), fallback system TTS and text. The
  receiver channel (`VoiceDeliveryChannel`): `v2k` or
  headphones/speaker, chosen with `--voice-delivery` (headphones
  by default) and the `kanal sluchawki|v2k` command; the receiver
  switches it off/mutes it at any time (`kanal wycisz`), and a
  disabled channel blocks delivery. Honestly: the prototype does
  not read thoughts and contains no real V2K transmitter — these
  are interfaces for future backends, today text from a source and
  audio playback work; without a V2K backend the voice falls back
  to headphones. Tests: `tests/test_thought_voice.py` (fake
  source, synthesizer and backend, no network).

- **Rust port in the separate `rust/` directory**: the
  communicator core ported from Python (friend+enabled address
  book, session state machine, text messages only to friends, the
  thought flow with the sender's voice and the V2K/headphones
  channel switchable off by the receiver, CLI commands), standard
  library only, `cargo test` in GitHub and GitLab CI. Network
  cryptography (AES-GCM, X25519), transport, hardware audio, GUI
  and Android are not ported yet — scope and limitations in
  [`rust/README.en.md`](rust/README.en.md).

## 2026-12-22

- **Przypał joined the communicator repository** as the `przypal/`
  directory (proximity alerts for address-book users flagged with
  dogs: barking from the direction of the approaching person,
  growing louder from the alert distance down to 0 m, audible also
  in do-not-disturb mode, mutable at any time).
  Przypał documentation: [`przypal/README.md`](przypal/README.md).
  The local copies of both projects have no commits, so the files
  were copied without Przypał's git history; private configuration
  (`config.json`, `*.local.json`) does not enter the repository.
  The `przypal/barking_dogs_real.wav` recording has a `.gitignore`
  exception (the root `*.wav` rule protects voice samples), and
  GitHub and GitLab CI also run the Przypał tests.

## 2026-12-21

- Armani's commit "symulator przypala" on his phone (Termux). The
  contents of that commit are not in the local copy of the
  repository, so the details of the change are not described here.
- Documentation: added this changelog (`CHANGELOG.md`) with its
  English version (`CHANGELOG.en.md`) and an English version of the
  README (`README.en.md`), with PL ↔ EN links at the top of each
  pair of files.

## 2026-12-18

- **Phone GUI** (`gui.py`): a stdlib-only local HTTP server, a page
  at `http://127.0.0.1:8765` optimized for a phone (Termux +
  browser). Address-book list with relations and dog flags,
  Connect / Accept / Reject / Disconnect / DND / PTT buttons and a
  command field going through the same parser as the terminal.
  The `--user <friend>` option creates a session right away so
  incoming calls can be received. The rules are unchanged: only
  friend+enabled may connect, audio only after acceptance, PTT
  blocked before acceptance. Limitations: real two-device audio
  and running on the Moto G54 in Termux are untested; the incoming
  ring is only a status on the page (no ring sound or voice
  announcement); Tor and Redis are not exposed in the GUI; without
  `sounddevice` the GUI works without sound and says so plainly in
  the status.
- **App icon**: a cream telephone handset on dark green
  (`assets/icon.png`), wired as the GUI favicon (`/icon.png`) and
  as Android launcher icons (mipmap, manifest entry).
- **Encrypted text messages**: `text` / `text_ack` packets in the
  same AES-256-GCM channel. A message does not require a voice
  connection and does not open one; only friend+enabled may write,
  packets from strangers are rejected. The delivery acknowledgement
  changes the status from `wyslana` (sent) to `dostarczona`
  (delivered). Commands `wiadomosc <tekst>` and `napisz <tekst>`
  (optionally `wiadomosc do bakita <tekst>`); `powiedz <tekst>`
  still means spoken text during an accepted call. 1000-character
  limit, duplicates by `msg_id` rejected, anti-spam works as with
  `powiedz`. In the GUI, a 💬 Napisz (Write) button next to a friend
  and history only in session memory (nothing is saved to disk,
  there is no offline mailbox — the other side must have a session
  running with the sender selected). Two real phones are untested;
  the tests pass real encrypted packets directly between sessions.
- **`.gitlab-ci.yml`**: the GitLab pipeline runs the same test suite
  as GitHub Actions (`python -m unittest discover -s tests -v` on
  Python 3.12, `cryptography` as the only dependency).
- Published from Armani's Termux to GitHub and GitLab through commit
  `dbc05ea` "wiadomosci" (earlier that day, among others, `b723a90`,
  `b147327` with `.gitlab-ci.yml` and `10b738d` "icon").

## 2026-12-14

- **Cellular identifiers as `network_id`**: next to a MAC address,
  a static IP and a phone number (`phone:+48...`) came the prefixes
  `imsi:` (14–15 digits), `iccid:` (19–20 digits, Luhn check),
  `imei:` (15 digits, Luhn check) and `msisdn:+48...` (E.164
  format). Bare digits without a prefix are rejected as ambiguous.
  These are sensitive identifiers — they belong only in one's own
  address book.
- **Address masking `--stealth`**: the real `network_id` does not
  leave in packets; instead a pseudonym derived via HMAC from the
  pair passphrase, the sender id and the hourly epoch is sent
  (rotating every hour, the receiver accepts the current epoch ±1).
  A random masked MAC that does not derive from the pair passphrase
  is rejected — masking does not weaken address checking. Stealth
  is off by default and a packet with a mismatched address is
  rejected.
- **Przypał dog flag in the address book**: any user in one's own
  book can be marked with the dog flag (`dog_flag`,
  `alert_distance_m` defaulting to 250 m,
  `alert_sound="barking_dogs"`), regardless of relation. Book-mode
  commands `oznacz <id> [dystans]` / `odznacz <id>`, CLI `--oznacz`
  / `--odznacz` / `--alert-distance`, `--list-users` shows 🐕. The
  marking does not change the connection rule (still friends only)
  and lives only in one's own book.
- **Offline Protocol 0.35** (`offline_heartbeat.py`): a location
  heartbeat sent once over a live Bluetooth LE / Wi-Fi Direct link —
  no outbox, retry or relay; without a live link the send simply
  fails. The position is shared only by the user themselves, with
  consent and only to a friend; the receiver does not store the
  position and immediately evaluates the Przypał alert (dogs from
  the alert distance down to 0 m, louder on approach, stereo pan,
  mute always available, DND only quieter). The real BLE / Wi-Fi
  Direct backend still has to be injected on the device.
- **livekit-plugins-moses 0.2.0** (`moses_stt.py`): Polish speech
  recognition as a selectable ASR engine (`--asr-engine moses`,
  `language="pl"`, short utterances re-decoded in Polish). The
  recognized text goes to the same command parser as typed text.
  This is a hosted service — it needs the package, a
  `MOSES_API_KEY` key and network access; the default ASR remains
  the offline Vosk.
- **HarmoChrono** (`harmochrono_isolator.py`): `--voice-isolator` —
  local voice isolation (ONNX, CPU, no cloud) before STT, VAD and
  PTT transmission; without the package the audio passes through
  unchanged with a notice. The isolator does not authenticate the
  speaker — voice-profile verification is still needed.
- **Satellite telephony** (`sat_telephony.py`): the Iridium
  (+8816/+8817), Globalstar (+8818/+8819), Inmarsat (+870) and
  Thuraya (+88216) networks with number-range detection; the
  identifiers `satphone:`, `iridium:`, `globalstar:`, `inmarsat:`,
  `thuraya:`, `isn:`, `esn:` (8 hex characters), `meid:` (14 hex
  characters) as `network_id` (a number from the wrong network is
  rejected). `SatelliteLink` as a live Offline Protocol 0.35
  heartbeat link: one attempt, no queue, modem backend injected
  from outside; a real satellite modem is untested.
- **Mindshare dispatch** (`mindshare_dispatch.py`): an offline
  dispatch console in the CSS-Mindshare style — Select/Unselect/Mute
  channels, global PTT (simulcast) and per-line PTT, Cross-Patch,
  alert tones, ANI decoding (MDC1200, Fleetsync, P25, NXDN, DMR)
  with Emergency from friends only, Instant Recall 60 s, voter. New
  `network_id` types: `sip:`, `p25:`, `mdc1200:`, `fleetsync:`,
  `nxdn:`, `dmr:`. Real radio / P25 / SIP PBX hardware still has to
  be injected as a backend.
- **IoT catalog** (`iot_catalog.py`): 14 device types and 26
  protocols with ports and encryption flags, identifiers of one's
  own devices as `network_id` (`mqtt:`, `coap:`, `rtsp:`, `onvif:`,
  `modbus:`, `bacnet:`, `upnp:`, `telnet:`; credentials in an
  identifier are rejected). The catalog is only for naming one's
  own devices — no scanning of other people's; entering a device
  grants no connection right. No real IoT device was tested.
- **Defense of one's own IoT devices** (`iot_defense.py`):
  defensive only, for one's own hardware — assessing the strength
  of one's own password (the password is neither sent nor stored,
  common weak default passwords are detected), auditing the TCP
  ports of a single own device (no login attempts, address ranges
  rejected), a 10-point security checklist and a Termux CLI:
  `--siec` (NAT/CGNAT/DNS/internet/public-IP self-test),
  `--checklista`, `--haslo`, `--audyt`. An audit on a real device
  in Armani's network is untested; UDP ports are out of scope.
- **Contact import**: a `source` field (phone / messenger / whatsapp
  / signal / telegram) and import from an export file, e.g.
  `--import-contacts plik.vcf --source whatsapp`. Imported people
  enter without connection rights, duplicates are skipped.
- A **phoonnx** note in the README (alpha 13.4.1a1, an offline
  candidate to replace Fish Audio) — not wired into the
  communicator, consent rules unchanged.

## 2026-12-13

- **Tor transport** (`tor_transport.py`, `--transport tor`): control
  packets and audio go over a TCP connection through the local Tor
  SOCKS5 proxy (`127.0.0.1:9050`) to the friend's `.onion` address
  from the book; a missing `.onion` address ends with an error
  instead of a direct send. Receiving listens on the local TCP port
  the onion service points to; friend verification, decryption, the
  bell and acceptance work the same. Real use requires Tor on both
  sides. A note in the README: the Stem library is mostly
  unmaintained and should be treated as a dependency to replace; the
  current transport does not use it.
- **Redis signaling** (`redis_signaling.py`, `--redis-url`):
  presence with TTL (heartbeat every 10 s), an offline invite
  mailbox on Streams with ACK confirmation, ringing only from the
  selected friend from the book, audio still only after acceptance;
  when Redis is unavailable the session keeps working without
  signaling. Tested against an in-memory equivalent — a real Redis
  server is untested. Real use needs one's own Redis and
  `pip install redis` on both sides; acceptance returns via UDP /
  transport-tor.

## 2026-12-12 — project start

- **PTT prototype in Python** (`communicator.py`): push-to-talk over
  UDP, AES-256-GCM encryption (random nonce, header as AAD), jitter
  buffer, replay protection (duplicates and old packets rejected),
  optional VAD (default threshold `--vad-threshold 600.0`, `0`
  disables). PCM16 16 kHz mono audio; the prototype is meant for a
  local network, with no NAT traversal. Live audio between two
  computers was not tested in the build environment.
- **Friend-only address book**: a connection is possible only with a
  user with `relation="friend"` and `enabled=true` in one's own
  book; contacts, blocked users and strangers are refused outgoing,
  and their packets are dropped incoming. Free book management from
  the CLI (`--add-user`, `--remove-user`, `--set-relation`,
  `--list-users`, creating a new book); the book owner cannot be
  removed or added as a contact. Example book:
  `address_book.example.json`; the real book is gitignored and kept
  out of packages.
- **Call states and the bell**: everyone defaults to `disabled`
  (microphone off, no audio); anyone can initiate and end a call; an
  incoming call rings a bell even in do-not-disturb mode (quieter
  and rarer), with a short announcement of who is calling (the name
  only from the local book, system TTS, `--no-voice-announcement`
  disables it). The receiver chooses to accept or reject before any
  audio; 30 s of ringing with no answer returns to `disabled`.
- **Commands and aliases**: `polacz2user` (connect), `odbierz`
  (accept), `odrzuć` (reject), `rozlacz` (disconnect), `dnd`,
  `nadaj` (PTT), `koniec` (quit) and variants (`polacz`, `zadzwon`,
  `akceptuj`, `nie przeszkadzac`, `cisza`, `mow`, `ptt`),
  insensitive to case, Polish diacritics and spaces. Book mode via
  the `ksiazka` command (`polacz`, `dodaj`, `usun`, `dodaj adres`,
  exit with `wyjdz`); calling by name, e.g. `zadzwon do bakita`,
  friends only. `powiedz <tekst>` — text spoken to the peer via
  system TTS or one's own default voice. The program does not read
  thoughts and does not switch off voices heard outside it —
  commands are typed in the terminal or spoken into a microphone
  (ASR).
- **Collective definitions `all` / `noone`**: `all` = all active
  friends (contacts and blocked users excluded), `noone` = the
  empty set. `polacz all` calls each friend in sequence, moving on
  after a rejection/busy/no answer/remote end; `rozlacz` cancels
  the queue. `all` and `noone` are reserved identifiers.
- **ROOT / FAKEROOT permissions**: Armani holds the true
  `ROOT_PERMISSION` (+ `WRITE_EXTERNAL_STORAGE`); every other user
  is root only in their own system (`FAKEROOT_PERMISSION` +
  `WRITE_EXTERNAL_STORAGE`, held by the book owner at home), and an
  entry in someone else's book carries neither root nor fakeroot.
  There is no admin transfer and nobody can interfere with another
  user's system or book — the protocol accepts no remote settings
  commands.
- **`network_id`**: a unique network address of the user in the
  authenticated packet header, checked against the book (chip MAC
  address, static IP, phone number; cellular, satellite, radio and
  IoT identifiers arrived on 2026-12-14). A connection requires a
  network address on both sides.
- **Voice profiles** (`voice_profiles.py`): an immutable default
  voice profile for each user (e.g. `Adam.voice`), enrolled only
  from a sample recorded/supplied by that user with their consent,
  for identifying the speaker of spoken commands. A profile is not
  voice cloning or strong biometric authentication; overwriting
  requires the explicit `--replace-voice-profile` flag.
- **Fish Audio default voice** (`voice_clone.py`, model
  `s3-pro-free`, key in `FISH_API_KEY`): the `nagraj probke glosu`
  command records the user's own sample once, on their own device,
  as their immutable default voice (a second recording is refused).
  Samples are never fetched from other users or sent to the peer;
  the sender synthesizes `powiedz` in their own voice locally and
  sends encrypted PCM audio, and without a sample/key the text +
  system TTS mode applies. Samples (`voice_samples/`) and profiles
  (`voice_profiles/`) are gitignored and kept out of packages.
- **Opus codec** (`opus_codec.py`): `--codec opus` by default (a
  640 B PCM frame → about 46 B, ~24 kbit/s instead of ~256 kbit/s),
  `--codec pcm` reverts to PCM; without `opuslib`/libopus there is
  an automatic PCM fallback.
- **Vosk command recognition** (`speech_commands.py`, `--asr`):
  offline Polish speech recognition (requires the `vosk` package and
  the Polish model), the recognized text goes to the same parser as
  typed commands, and the speaker's voice is verified against the
  owner's default profile before execution.
- **QR / X25519 pairing** (`pairing.py`): `--pairing-code` shows
  one's own QR code (in the terminal, if the `qrcode` package is
  present), `--pair KOD` adds a friend and derives a shared pair
  secret instead of a manual passphrase. The private key
  (`pairing_key.json`) stays out of git and packages.
- **Android skeleton** (`android/`): PTT button, UDP, AES-256-GCM,
  the same protocol, for the Moto G54. The address book,
  ringing/acceptance, Opus and Bluetooth remain to be finished; no
  APK was compiled (no Android SDK in the build environment).
- **Anti-spam**: the same word 3 times within 3 minutes (from
  `powiedz` or words fed via `feed_spoken_words()`) kicks the peer
  and rejects their invites (busy, no bell) for 3 minutes; one's
  own spam is blocked before sending. Settings: `--spam-limit`
  (default 3, `0` disables), `--spam-window-seconds`,
  `--spam-kick-seconds`. Watched phrases with wildcards: `dokładnie`,
  `skurwysyn`, `*paweł*`, `*nie ma pieniędzy*`, `*nie wierzę*`,
  `przypał*`, `*dziwk*`.
- **Token login**: a random login token (only its hash stored, shown
  once) with auto-login (`--generate-token`, `--login`,
  `--auto-login`; the session file is gitignored).
- **Repository and CI**: the project prepared for Git (branch
  `main`), GitHub Actions (`.github/workflows/testy.yml`) runs the
  tests on push and pull request; `.gitignore` protects the real
  address book, voice profiles and samples, the pairing key and the
  session file. The repo is public on GitHub
  (`ArmaniJRK/dyskretny-komunikator`) and on GitLab in the private
  `c4hwdp-group` group.

## State and honest limitations

- Real two-device audio, the GUI on the G54 in Termux, messages
  between two real phones, a real Redis, real Tor on both sides,
  BLE / Wi-Fi Direct backends, a satellite modem, radio/P25/SIP
  hardware and an audit of a real IoT device remain untested or
  require an injected backend, as noted at the individual entries.
- Android is a skeleton with no compiled APK.
- No NAT traversal (no STUN/TURN); the sender's identity is
  confirmed by knowledge of the pair passphrase (no forward
  secrecy), which is why a separate `passphrase_env` per pair is
  recommended; metadata (IP addresses, packet times and sizes) is
  visible to the network.
