"""RTT: tekst na żywo znak po znaku w zaakceptowanym połączeniu."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    AddressBook, Communicator, PacketCipher, parse_thought_command,
)
from gui import GuiBackend  # noqa: E402
from rtt import RttChannel, RttError, RttFrame  # noqa: E402
from telemetry import sanitize_attributes  # noqa: E402

PASS = "test-haslo-dlugie"


def book(self_id, self_mac, peer_id, peer_mac):
    return AddressBook.from_dict({
        "admin_id": self_id,
        "self": {"id": self_id, "display_name": self_id.title(),
                 "network_id": self_mac},
        "users": [
            {"id": peer_id, "display_name": peer_id.title(),
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59991,
             "network_id": peer_mac},
            {"id": "ewa", "display_name": "Ewa",
             "relation": "acquaintance", "address": "127.0.0.1",
             "network_id": "02:00:00:00:00:04"},
        ],
    })


class RttPairTests(unittest.TestCase):
    def setUp(self):
        self.a = Communicator(
            address_book=book("armani", "02:00:00:00:00:01",
                              "bakita", "02:00:00:00:00:02"),
            peer_user_id="bakita", listen_port=0, passphrase=PASS,
            voice_announcement=False)
        self.b = Communicator(
            address_book=book("bakita", "02:00:00:00:00:02",
                              "armani", "02:00:00:00:00:01"),
            peer_user_id="armani", listen_port=0, passphrase=PASS,
            voice_announcement=False)
        self.a._send_packet = lambda packet: self.b._handle_datagram(
            packet, ("127.0.0.1", 5005))
        self.b._send_packet = lambda packet: self.a._handle_datagram(
            packet, ("127.0.0.1", 5006))

    def tearDown(self):
        for session in (self.a, self.b):
            session.stop_event.set()
            session.sock.close()

    def connect(self):
        self.a.initiate_call()
        self.b.accept_call()
        self.assertTrue(self.a.call.audio_allowed)
        self.assertTrue(self.b.call.audio_allowed)

    def connect_rtt(self):
        self.connect()
        self.a.set_rtt_enabled(True)
        self.b.set_rtt_enabled(True)
        self.assertTrue(self.a.rtt_status()["active"])
        self.assertTrue(self.b.rtt_status()["active"])

    def test_live_chars_before_message_end(self):
        self.connect_rtt()
        self.assertEqual(self.a.send_rtt_text("cze"), 1)
        # Znaki widać u odbiorcy przed końcem wiadomości/linii.
        self.assertEqual(self.b.rtt_status()["current"], "cze")
        self.assertEqual(self.b.rtt_status()["history"], [])
        self.a.send_rtt_text("ść")
        self.assertEqual(self.b.rtt_status()["current"], "cześć")
        self.a.send_rtt_backspace(1)
        self.assertEqual(self.b.rtt_status()["current"], "cześ")
        self.a.send_rtt_text("ć")
        self.a.send_rtt_newline()
        self.assertEqual(self.b.rtt_status()["current"], "")
        self.assertEqual(self.b.rtt_status()["history"], ["cześć"])

    def test_blocked_before_acceptance(self):
        status = self.a.set_rtt_enabled(True)
        self.assertFalse(status["local_enabled"])
        self.assertEqual(self.a.send_rtt_text("halo"), 0)
        self.assertEqual(self.b.rtt_status()["current"], "")
        # Także po samym zadzwonieniu, przed akceptacją odbiorcy.
        self.a.initiate_call()
        self.assertFalse(self.a.set_rtt_enabled(True)["local_enabled"])
        self.assertEqual(self.a.send_rtt_text("halo"), 0)

    def test_peer_must_enable_too(self):
        self.connect()
        self.a.set_rtt_enabled(True)
        self.assertEqual(self.a.send_rtt_text("halo"), 0)
        self.assertEqual(self.b.rtt_status()["current"], "")

    def test_receiver_disable_stops_sender(self):
        self.connect_rtt()
        self.a.send_rtt_text("cześć")
        self.b.set_rtt_enabled(False)
        self.assertFalse(self.a.rtt_status()["peer_enabled"])
        self.assertEqual(self.a.send_rtt_text("dalej"), 0)
        # Wyłączenie u odbiorcy czyści też jego bieżący tekst.
        self.assertEqual(self.b.rtt_status()["current"], "")

    def test_sender_disable_stops_stream(self):
        self.connect_rtt()
        self.a.set_rtt_enabled(False)
        self.assertEqual(self.a.send_rtt_text("halo"), 0)
        self.assertFalse(self.b.rtt_status()["peer_enabled"])

    def test_stranger_rtt_packet_dropped(self):
        self.connect_rtt()
        cipher = PacketCipher(PASS, sender_id="ewa",
                              sender_network_id="02:00:00:00:00:04")
        packet = cipher.encrypt_control(0, {
            "type": "rtt", "call_id": self.b.call.call_id,
            "from": "ewa", "to": "bakita", "ts": 1,
            "text": "obcy", "rtt_seq": 0, "rtt_op": "insert",
            "rtt_count": 0})
        self.b._handle_datagram(packet, ("127.0.0.1", 12345))
        self.assertEqual(self.b.rtt_status()["current"], "")

    def test_history_cleared_on_disconnect_and_consent_off(self):
        self.connect_rtt()
        self.a.send_rtt_text("cześć")
        self.a.send_rtt_newline()
        self.assertEqual(self.b.rtt_status()["history"], ["cześć"])
        self.a.end_call()
        self.assertEqual(self.a.rtt_status()["history"], [])
        self.assertFalse(self.a.rtt_status()["local_enabled"])
        self.assertEqual(self.b.rtt_status()["history"], [])
        self.assertFalse(self.b.rtt_status()["local_enabled"])

    def test_consent_off_stops_rtt(self):
        self.connect_rtt()
        self.a.send_rtt_text("cześć")
        self.a.set_sender_consent(False)
        self.assertFalse(self.a.rtt_status()["local_enabled"])
        self.assertEqual(self.a.send_rtt_text("dalej"), 0)

    def test_commands_parse(self):
        self.assertEqual(
            parse_thought_command("rtt wlacz").argument, "on")
        self.assertEqual(
            parse_thought_command("rtt wylacz").argument, "off")
        self.assertEqual(
            parse_thought_command("rtt").argument, "status")
        parsed = parse_thought_command("rtt cześć tu")
        self.assertEqual(parsed.command, "rtt_text")
        self.assertEqual(parsed.text, "cześć tu")


class RttChannelTests(unittest.TestCase):
    def test_reorder_and_duplicates(self):
        channel = RttChannel()
        channel.set_local_enabled(True)
        frames = [RttFrame(seq=0, op="insert", text="a"),
                  RttFrame(seq=1, op="insert", text="b"),
                  RttFrame(seq=2, op="insert", text="c")]
        self.assertIsNone(channel.apply_frame(frames[1]))
        snapshot = channel.apply_frame(frames[0])
        self.assertEqual(snapshot.current, "ab")
        self.assertIsNone(channel.apply_frame(frames[1]))  # duplikat
        snapshot = channel.apply_frame(frames[2])
        self.assertEqual(snapshot.current, "abc")

    def test_rate_and_length_limits(self):
        channel = RttChannel()
        channel.set_local_enabled(True)
        channel.make_insert_frames("x" * 100, now=10.0)
        with self.assertRaises(RttError):
            channel.make_insert_frames("y", now=10.5)
        channel2 = RttChannel()
        with self.assertRaises(RttError):
            channel2.make_insert_frames("x" * 1001, now=10.0)

    def test_telemetry_attributes_have_no_content(self):
        clean = sanitize_attributes({
            "direction": "out", "length_bucket": "1-10",
            "text": "cześć", "peer": "bakita"})
        self.assertEqual(clean, {"direction": "out",
                                 "length_bucket": "1-10"})


class RttGuiTests(unittest.TestCase):
    def test_gui_state_and_command_without_session(self):
        backend = GuiBackend(book("armani", "02:00:00:00:00:01",
                                  "bakita", "02:00:00:00:00:02"))
        state = backend.state()
        self.assertFalse(state["rtt"]["local_enabled"])
        self.assertIn("brak sesji", backend.command("rtt wlacz"))
        self.assertIn("brak sesji", backend.rtt_input("cześć"))


if __name__ == "__main__":
    unittest.main()
