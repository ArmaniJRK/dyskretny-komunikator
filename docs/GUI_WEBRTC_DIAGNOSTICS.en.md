# WebRTC diagnostics and audio controls

## Connection quality panel

The GUI refreshes diagnostics with the `/api/state` endpoint. The panel displays:
- RTT in milliseconds from `candidate-pair.currentRoundTripTime`;
- inbound audio jitter in milliseconds;
- inbound packet-loss percentage from RTP packet counters;
- audio codec resolved from `codecId` to the codec report;
- send and receive bitrate calculated from byte-counter deltas between samples;
- P2P or TURN route inferred from the selected ICE candidate pair;
- ICE and DTLS states plus local audio-path activity.

Unavailable samples display as “—”, never as a fabricated zero. The first bitrate sample is empty because a delta requires two samples. RTCStats metrics are not shown without an active WebRTC connection.

## Audio settings

The sliders act locally on the device:
- microphone gain: 0–200%;
- playback volume: 0–200%;
- VAD threshold: 0–3000; zero disables the additional GUI threshold.

Changes are sent to the local `/api/settings` endpoint, validated by the backend, and applied to subsequent PCM frames. They do not remotely control the other participant's device.

## Contact context menu

The context menu (right-click or ⋯ button) provides call, message, and copy-ID actions. Call and message actions retain the existing authorization rule for eligible friends.

## Limitations and validation

- aiortc is optional; detailed RTCStats are unavailable without it.
- Reports may not yet include a selected ICE pair, codec, or counters in the first samples.
- Real P2P/TURN switching, network-loss recovery, and two-device behavior must be validated in an environment with suitable STUN/TURN configuration.
- Microphone/playback status reflects local audio-path startup; send/receive status is based on RTP activity, not merely the connection state.
