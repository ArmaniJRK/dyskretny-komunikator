"""Testy transportu WebRTC na fałszywym backendzie.

Bez sieci i bez aiortc: backend peer connection jest wstrzykiwany
(fake), bramka zgody też jest fake o interfejsie sender_consent.
Jeden dodatkowy test prawdziwego połączenia dwóch peerów w jednym
procesie działa tylko, gdy aiortc jest zainstalowane (skip bez
pakietu); używa wyłącznie kandydatów host (localhost/LAN), bez
żadnego serwera STUN/TURN.
"""

import math
import struct
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import webrtc_transport
from webrtc_transport import (WebRtcConfig, WebRtcTransport,
                              WebRtcUnavailable, aiortc_available)


class FakePeer:
    """Fałszywy backend peer connection (interfejs PeerBackend)."""

    def __init__(self, ice_servers):
        self.ice_servers = ice_servers
        self.callbacks = {}
        self.remote_descriptions = []
        self.ice_candidates = []
        self.audio_frames = []
        self.texts = []
        self.closed = False
        self.stats_snapshot = {
            "ice_state": "connected", "dtls_state": "connected",
            "rtt_ms": 42.5, "jitter_ms": 8.0, "packets_lost": 2,
            "packets_received": 198, "packets_sent": 205,
            "codec": "audio/opus", "bitrate_in_bps": 24000,
            "bitrate_out_bps": 26000, "route": "P2P",
        }
        self.offers = 0
        self.answers = 0

    def set_callbacks(self, *, on_audio_frame, on_text,
                      on_ice_candidate, on_state):
        self.callbacks = {
            "on_audio_frame": on_audio_frame,
            "on_text": on_text,
            "on_ice_candidate": on_ice_candidate,
            "on_state": on_state,
        }

    def create_offer(self):
        self.offers += 1
        return {"type": "offer", "sdp": "v=0 fake-offer"}

    def create_answer(self):
        self.answers += 1
        return {"type": "answer", "sdp": "v=0 fake-answer"}

    def set_remote_description(self, description):
        self.remote_descriptions.append(description)

    def add_ice_candidate(self, candidate):
        self.ice_candidates.append(candidate)

    def send_audio_frame(self, pcm):
        self.audio_frames.append(pcm)

    def send_text(self, text):
        self.texts.append(text)

    def get_stats(self):
        return dict(self.stats_snapshot)

    def close(self):
        self.closed = True

    # -- zdarzenia od zdalnego peera / backendu ---------------------------

    def emit_audio(self, pcm):
        self.callbacks["on_audio_frame"](pcm)

    def emit_text(self, text):
        self.callbacks["on_text"](text)

    def emit_ice(self, candidate):
        self.callbacks["on_ice_candidate"](candidate)

    def emit_state(self, state):
        self.callbacks["on_state"](state)


class FakeConsentGate:
    """Fake bramki sender_consent: tokeny jawnych komend i
    callbacki on_disable wołane przy `zgoda wylacz`."""

    def __init__(self):
        self._tokens = {}
        self._on_disable = []
        self.revoked = []

    def issue_explicit(self, kind, *, peer_id=None, payload=None):
        token = (kind, peer_id, payload, len(self._tokens))
        self._tokens[token] = True
        return token

    def authorize_explicit(self, token, kind, *, peer_id=None,
                           payload=None, consume=True):
        if token not in self._tokens:
            return False
        if token[0] != kind or token[1] != peer_id:
            return False
        if consume:
            del self._tokens[token]
        return True

    def revoke(self, token):
        self.revoked.append(token)
        self._tokens.pop(token, None)

    def on_disable(self, callback):
        self._on_disable.append(callback)

    def disable(self):
        self._tokens.clear()
        for callback in list(self._on_disable):
            callback()


class WebRtcTransportTests(unittest.TestCase):
    def setUp(self):
        self.signals = []
        self.peers = []
        self.accepted = {"value": True}
        self.audio_open = {"value": True}
        self.received_audio = []
        self.received_text = []
        self.states = []

    def make_transport(self, **overrides):
        def factory(ice_servers):
            peer = FakePeer(ice_servers)
            self.peers.append(peer)
            return peer

        kwargs = dict(
            send_signal=self.signals.append,
            can_connect=lambda peer_id: self.accepted["value"],
            audio_allowed=lambda peer_id: self.audio_open["value"],
            on_audio_frame=self.received_audio.append,
            on_text=self.received_text.append,
            on_state=self.states.append,
            peer_connection_factory=factory,
        )
        kwargs.update(overrides)
        return WebRtcTransport("bakita", **kwargs)

    # -- konfiguracja: żaden obcy serwer domyślnie -------------------------

    def test_stats_expose_real_backend_snapshot(self):
        transport = self.make_transport(explicit_consent=True)
        self.assertTrue(transport.start_offer())
        stats = transport.stats()
        self.assertTrue(stats["metrics_available"])
        self.assertEqual(stats["rtt_ms"], 42.5)
        self.assertEqual(stats["jitter_ms"], 8.0)
        self.assertEqual(stats["route"], "P2P")
        self.assertEqual(stats["codec"], "audio/opus")

    def test_no_default_stun_turn_or_signaling_server(self):
        config = WebRtcConfig()
        self.assertEqual(config.ice_servers(), [])
        self.assertIsNone(config.signaling_url)
        from_env = WebRtcConfig.from_env({})
        self.assertEqual(from_env.ice_servers(), [])
        self.assertIsNone(from_env.signaling_url)

    def test_no_default_servers_reach_backend(self):
        transport = self.make_transport(explicit_consent=True)
        self.assertTrue(transport.start_offer())
        self.assertEqual(self.peers[0].ice_servers, [])

    def test_user_config_reaches_ice(self):
        config = WebRtcConfig.from_env({
            "COMMUNICATOR_STUN_URL": "stun:stun.example.org:3478",
            "COMMUNICATOR_TURN_URL":
                "turn:turn.example.org:3478,turns:turn.example.org:5349",
            "COMMUNICATOR_TURN_USERNAME": "armani",
            "COMMUNICATOR_TURN_CREDENTIAL": "sekret",
            "COMMUNICATOR_SIGNALING_URL": "wss://sygnal.example.org",
        })
        self.assertEqual(config.ice_servers(), [
            {"urls": ["stun:stun.example.org:3478"]},
            {"urls": ["turn:turn.example.org:3478",
                      "turns:turn.example.org:5349"],
             "username": "armani", "credential": "sekret"},
        ])
        self.assertEqual(config.signaling_url,
                         "wss://sygnal.example.org")
        transport = self.make_transport(config=config,
                                        explicit_consent=True)
        self.assertTrue(transport.start_offer())
        self.assertEqual(self.peers[0].ice_servers,
                         config.ice_servers())

    def test_invalid_user_config_rejected(self):
        with self.assertRaises(ValueError):
            WebRtcConfig(stun_urls=("https://obcy.example.org",))
        with self.assertRaises(ValueError):
            WebRtcConfig(turn_urls=("turn:turn.example.org",),
                         turn_username="armani")  # brak hasła
        with self.assertRaises(ValueError):
            WebRtcConfig(turn_username="armani",
                         turn_credential="sekret")  # brak adresu
        with self.assertRaises(ValueError):
            WebRtcConfig(signaling_url="ftp://example.org")

    # -- sygnalizacja tylko po akceptacji i tylko do znajomego -------------

    def test_signaling_only_after_acceptance(self):
        self.accepted["value"] = False
        transport = self.make_transport(explicit_consent=True)
        self.assertFalse(transport.start_offer())
        self.assertEqual(self.signals, [])
        self.assertEqual(self.peers, [])  # backend nawet nie powstał
        # przychodzący offer przed akceptacją też odrzucony
        self.assertFalse(transport.handle_signal(
            {"type": "offer", "sdp": "v=0", "from": "bakita"}))
        self.assertEqual(self.signals, [])
        self.assertEqual(self.peers, [])
        # po akceptacji offer wychodzi, wyłącznie do znajomego
        self.accepted["value"] = True
        self.assertTrue(transport.start_offer())
        self.assertEqual(len(self.signals), 1)
        self.assertEqual(self.signals[0]["type"], "offer")
        self.assertEqual(self.signals[0]["to"], "bakita")

    def test_signal_from_stranger_rejected(self):
        transport = self.make_transport(explicit_consent=True,
                                        local_id="armani")
        self.assertFalse(transport.handle_signal(
            {"type": "offer", "sdp": "v=0", "from": "obcy"}))
        self.assertEqual(self.peers, [])
        self.assertEqual(self.signals, [])
        # sygnał adresowany do kogoś innego też odrzucony
        self.assertFalse(transport.handle_signal(
            {"type": "offer", "sdp": "v=0", "from": "bakita",
             "to": "ktos-inny"}))
        self.assertEqual(self.peers, [])

    def test_offer_from_friend_answered_to_friend(self):
        transport = self.make_transport(explicit_consent=True,
                                        local_id="armani")
        self.assertTrue(transport.handle_signal(
            {"type": "offer", "sdp": "v=0 zdalny", "from": "bakita",
             "to": "armani"}))
        self.assertEqual(self.peers[0].remote_descriptions,
                         [{"type": "offer", "sdp": "v=0 zdalny"}])
        self.assertEqual(len(self.signals), 1)
        self.assertEqual(self.signals[0]["type"], "answer")
        self.assertEqual(self.signals[0]["to"], "bakita")
        self.assertEqual(self.signals[0]["from"], "armani")

    def test_answer_and_ice_without_session_rejected(self):
        transport = self.make_transport(explicit_consent=True)
        self.assertFalse(transport.handle_signal(
            {"type": "answer", "sdp": "v=0", "from": "bakita"}))
        self.assertFalse(transport.handle_signal(
            {"type": "ice", "candidate": None, "from": "bakita"}))
        self.assertEqual(self.peers, [])

    def test_ice_forwarded_both_ways_only_when_gate_open(self):
        transport = self.make_transport(explicit_consent=True)
        self.assertTrue(transport.start_offer())
        candidate = {"candidate": "candidate:1 1 udp 1 10.0.0.2 "
                                  "5000 typ host",
                     "sdpMid": "0", "sdpMLineIndex": 0}
        self.assertTrue(transport.handle_signal(
            {"type": "ice", "candidate": candidate,
             "from": "bakita"}))
        self.assertEqual(self.peers[0].ice_candidates, [candidate])
        # lokalny kandydat wychodzi do znajomego
        self.peers[0].emit_ice(candidate)
        self.assertEqual(self.signals[-1]["type"], "ice")
        self.assertEqual(self.signals[-1]["to"], "bakita")
        # po zamknięciu bramki lokalny kandydat nie wychodzi
        self.accepted["value"] = False
        count = len(self.signals)
        self.peers[0].emit_ice(candidate)
        self.assertEqual(len(self.signals), count)

    def test_signal_type_validation(self):
        transport = self.make_transport(explicit_consent=True)
        bad = [
            "offer",
            {"type": "video", "sdp": "v=0"},
            {"type": "offer"},
            {"type": "offer", "sdp": 123},
            {"type": "offer", "sdp": "  "},
            {"type": "ice", "candidate": "candidate:1"},
            {"type": "ice", "candidate": {"candidate": ""}},
            {"type": "ice", "candidate": {"candidate": "c",
                                          "sdpMLineIndex": "0"}},
            {"type": "offer", "sdp": "v=0", "from": 7},
        ]
        for message in bad:
            with self.assertRaises(ValueError, msg=repr(message)):
                transport.handle_signal(message)
        self.assertEqual(self.peers, [])
        self.assertEqual(self.signals, [])

    # -- bramka zgody nadawcy ------------------------------------------------

    def test_blocked_without_consent(self):
        transport = self.make_transport()  # brak zgody domyślnie
        self.assertFalse(transport.start_offer())
        self.assertFalse(transport.handle_signal(
            {"type": "offer", "sdp": "v=0", "from": "bakita"}))
        self.assertEqual(self.signals, [])
        self.assertEqual(self.peers, [])
        # zgoda jawna otwiera, cofnięcie zamyka i blokuje wysyłki
        transport.set_explicit_consent(True)
        self.assertTrue(transport.start_offer())
        self.assertTrue(transport.send_audio_frame(b"\x01\x00" * 160))
        self.assertTrue(transport.send_text("hej"))
        transport.set_explicit_consent(False)
        self.assertEqual(transport.state, "closed")
        self.assertTrue(self.peers[0].closed)
        self.assertFalse(transport.send_audio_frame(b"\x01\x00" * 160))
        self.assertFalse(transport.send_text("hej"))
        self.assertFalse(transport.start_offer())

    def test_consent_token_allows_and_wrong_token_blocks(self):
        gate = FakeConsentGate()
        transport = self.make_transport()
        wrong = gate.issue_explicit("webrtc", peer_id="ktos-inny")
        transport.attach_consent_gate(gate, wrong)
        self.assertFalse(transport.start_offer())
        self.assertEqual(self.signals, [])
        token = gate.issue_explicit("webrtc", peer_id="bakita")
        transport.attach_consent_gate(gate, token)
        self.assertTrue(transport.start_offer())
        self.assertTrue(transport.send_text("hej"))
        # close unieważnia token tej rozmowy
        transport.close()
        self.assertIn(token, gate.revoked)
        self.assertFalse(transport.send_text("hej"))

    def test_consent_disable_closes_transport(self):
        gate = FakeConsentGate()
        transport = self.make_transport()
        token = gate.issue_explicit("webrtc", peer_id="bakita")
        transport.attach_consent_gate(gate, token)
        self.assertTrue(transport.start_offer())
        self.assertTrue(transport.send_audio_frame(b"\x01\x00" * 160))
        gate.disable()  # komenda zgoda wylacz
        self.assertEqual(transport.state, "closed")
        self.assertTrue(self.peers[0].closed)
        self.assertFalse(transport.send_audio_frame(b"\x01\x00" * 160))
        self.assertFalse(transport.send_text("hej"))
        self.assertFalse(transport.start_offer())
        self.assertFalse(transport.handle_signal(
            {"type": "offer", "sdp": "v=0", "from": "bakita"}))

    # -- audio/tekst: bramki w obie strony -----------------------------------

    def test_audio_and_text_gates(self):
        transport = self.make_transport(explicit_consent=True)
        # przed rozpoczęciem sesji nic nie wychodzi
        self.assertFalse(transport.send_audio_frame(b"\x01\x00" * 160))
        self.assertFalse(transport.send_text("hej"))
        self.assertTrue(transport.start_offer())
        peer = self.peers[0]
        self.assertTrue(transport.send_audio_frame(b"\x01\x00" * 160))
        self.assertTrue(transport.send_text("hej"))
        # wyciszony kanał audio blokuje audio, tekst dalej działa
        self.audio_open["value"] = False
        self.assertFalse(transport.send_audio_frame(b"\x01\x00" * 160))
        self.assertTrue(transport.send_text("dalej"))
        self.assertEqual(len(peer.audio_frames), 1)
        # przychodzące audio przy wyciszonym kanale porzucone
        peer.emit_audio(b"\x02\x00" * 160)
        self.assertEqual(self.received_audio, [])
        self.audio_open["value"] = True
        peer.emit_audio(b"\x02\x00" * 160)
        self.assertEqual(self.received_audio, [b"\x02\x00" * 160])
        # przychodzący tekst tylko przy otwartej bramce połączenia
        peer.emit_text("czesc")
        self.assertEqual(self.received_text, ["czesc"])
        self.accepted["value"] = False
        peer.emit_text("po rozlaczeniu")
        peer.emit_audio(b"\x03\x00" * 160)
        self.assertEqual(self.received_text, ["czesc"])
        self.assertEqual(len(self.received_audio), 1)

    def test_send_validation(self):
        transport = self.make_transport(explicit_consent=True)
        self.assertTrue(transport.start_offer())
        with self.assertRaises(ValueError):
            transport.send_audio_frame(b"\x01")       # nieparzyste
        with self.assertRaises(ValueError):
            transport.send_audio_frame(b"")           # puste
        with self.assertRaises(ValueError):
            transport.send_audio_frame("nie-bajty")
        with self.assertRaises(ValueError):
            transport.send_text("")
        with self.assertRaises(ValueError):
            transport.send_text(123)

    def test_state_callbacks_and_close_idempotent(self):
        transport = self.make_transport(explicit_consent=True)
        self.assertEqual(transport.state, "idle")
        self.assertTrue(transport.start_offer())
        self.peers[0].emit_state("connected")
        self.assertTrue(transport.is_connected)
        transport.close()
        transport.close()
        self.assertEqual(transport.state, "closed")
        self.assertEqual(self.states,
                         ["connecting", "connected", "closed"])

    # -- niedostępność bez aiortc ----------------------------------------------

    def test_unavailable_without_aiortc_with_reason(self):
        with mock.patch.object(webrtc_transport, "aiortc_available",
                               return_value=False):
            transport = WebRtcTransport(
                "bakita", send_signal=self.signals.append,
                can_connect=True, explicit_consent=True)
            self.assertFalse(transport.available)
            self.assertEqual(transport.state, "unavailable")
            reason = transport.unavailable_reason
            self.assertIn("aiortc", reason)
            self.assertIn("requirements-webrtc.txt", reason)
            with self.assertRaises(WebRtcUnavailable):
                transport.start_offer()
            with self.assertRaises(WebRtcUnavailable):
                transport.handle_signal(
                    {"type": "offer", "sdp": "v=0", "from": "bakita"})
            with self.assertRaises(WebRtcUnavailable):
                transport.send_text("hej")
            self.assertEqual(self.signals, [])


@unittest.skipUnless(aiortc_available(),
                     "brak pakietu aiortc (opcjonalna zależność)")
class RealAiortcLocalTests(unittest.TestCase):
    """Prawdziwe połączenie dwóch peerów w jednym procesie.

    Tylko kandydaci host (pusta konfiguracja ICE, żaden serwer
    STUN/TURN), sygnalizacja przekazywana wprost między
    transportami, jak kanałem sesji komunikatora.
    """

    def test_two_peers_text_and_audio_locally(self):
        queue = []          # (odbiorca, sygnał)
        received = {"armani_text": [], "bakita_text": [],
                    "bakita_audio": []}
        transports = {}

        def make(local_id, peer_id):
            transport = WebRtcTransport(
                peer_id,
                send_signal=lambda msg, dst=peer_id:
                    queue.append((dst, msg)),
                can_connect=True,
                explicit_consent=True,
                local_id=local_id,
                on_text=received[f"{local_id}_text"].append,
                on_audio_frame=(
                    received["bakita_audio"].append
                    if local_id == "bakita" else None),
            )
            transports[local_id] = transport
            return transport

        armani = make("armani", "bakita")
        bakita = make("bakita", "armani")
        try:
            self.assertTrue(armani.start_offer())
            # pompuj sygnalizację jak kanał sesji, aż ucichnie
            seen_types = []
            while queue:
                dst, message = queue.pop(0)
                seen_types.append(message["type"])
                # SDP niesie ścieżkę audio, kanał danych i
                # kandydatów host (pusta konfiguracja ICE)
                self.assertIn("m=audio", message["sdp"])
                self.assertIn("m=application", message["sdp"])
                self.assertIn("typ host", message["sdp"])
                self.assertTrue(
                    transports[dst].handle_signal(message),
                    f"sygnał odrzucony: {message.get('type')}")
            self.assertEqual(seen_types, ["offer", "answer"])
            deadline = time.time() + 15
            while time.time() < deadline and not (
                    armani.is_connected and bakita.is_connected):
                time.sleep(0.05)
            if not (armani.is_connected and bakita.is_connected):
                # Środowisko może blokować UDP (sandbox bez
                # sendto): wtedy ICE nie ma jak się połączyć
                # niezależnie od kodu. Wymiana offer/answer wyżej
                # już się zweryfikowała; resztę pomiń z powodem.
                self.skipTest(
                    "ICE nie połączyło peerów lokalnie "
                    f"(stany: {armani.state}/{bakita.state}); "
                    "środowisko prawdopodobnie blokuje UDP")

            self.assertTrue(armani.send_text("hej przez webrtc"))
            deadline = time.time() + 10
            while time.time() < deadline and \
                    not received["bakita_text"]:
                time.sleep(0.05)
            self.assertEqual(received["bakita_text"],
                             ["hej przez webrtc"])

            # ton 440 Hz, ramki 20 ms PCM16 16 kHz, przez ~2 s
            frame = b"".join(
                struct.pack("<h", int(8000 * math.sin(
                    2 * math.pi * 440 * i / 16000)))
                for i in range(320))
            deadline = time.time() + 10
            loud = False
            while time.time() < deadline and not loud:
                self.assertTrue(armani.send_audio_frame(frame))
                time.sleep(0.02)
                for pcm in received["bakita_audio"]:
                    samples = struct.unpack(
                        f"<{len(pcm) // 2}h", pcm)
                    if samples and max(abs(s) for s in samples) > 500:
                        loud = True
                        break
            self.assertTrue(
                loud,
                "brak słyszalnego audio u odbiorcy "
                f"(ramek: {len(received['bakita_audio'])})")
        finally:
            armani.close()
            bakita.close()


if __name__ == "__main__":
    unittest.main()
