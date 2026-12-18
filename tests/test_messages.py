import json
import sys
import threading
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    AddressBook, Communicator, PacketCipher, ParsedCommand,
    parse_thought_command,
)
from gui import GuiBackend, serve  # noqa: E402

PASS = "test-haslo-dlugie"


def book(self_id, self_name, self_mac, peer_id, peer_name, peer_mac,
         relation="friend", enabled=True):
    return AddressBook.from_dict({
        "admin_id": self_id,
        "self": {"id": self_id, "display_name": self_name,
                 "network_id": self_mac},
        "users": [
            {"id": peer_id, "display_name": peer_name,
             "relation": relation, "enabled": enabled,
             "address": "127.0.0.1", "port": 59991,
             "network_id": peer_mac},
            {"id": "ewa", "display_name": "Ewa",
             "relation": "acquaintance", "address": "127.0.0.1",
             "network_id": "02:00:00:00:00:04"},
        ],
    })


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


class TextMessageTests(unittest.TestCase):
    def setUp(self):
        self.a = Communicator(
            address_book=book("armani", "Armani", "02:00:00:00:00:01",
                              "bakita", "Bakita", "02:00:00:00:00:02"),
            peer_user_id="bakita", listen_port=0, passphrase=PASS,
            voice_announcement=False)
        self.b = Communicator(
            address_book=book("bakita", "Bakita", "02:00:00:00:00:02",
                              "armani", "Armani", "02:00:00:00:00:01"),
            peer_user_id="armani", listen_port=0, passphrase=PASS,
            voice_announcement=False)
        # Prawdziwe zaszyfrowane pakiety przekazywane wprost do
        # drugiej sesji (UDP loopback bywa blokowane w CI/sandboxie;
        # szyfr, nagłówek i _handle_datagram są prawdziwe).
        self.a._send_packet = lambda packet: self.b._handle_datagram(
            packet, ("127.0.0.1", 5005))
        self.b._send_packet = lambda packet: self.a._handle_datagram(
            packet, ("127.0.0.1", 5006))

    def tearDown(self):
        for session in (self.a, self.b):
            session.stop_event.set()
            session.sock.close()

    def test_send_receive_history_and_ack_without_call(self):
        entry = self.a.send_chat_message("Cześć, tu Armani")
        self.assertIn(entry["status"], ("wyslana", "dostarczona"))
        # Wiadomość nie otwiera audio ani połączenia głosowego.
        self.assertFalse(self.a.call.audio_allowed)
        self.assertFalse(self.b.call.audio_allowed)
        self.assertTrue(wait_for(lambda: self.b.chat_history()))
        incoming = self.b.chat_history()[0]
        self.assertEqual(incoming["text"], "Cześć, tu Armani")
        self.assertEqual(incoming["from"], "armani")
        self.assertEqual(incoming["from_name"], "Armani")
        self.assertEqual(incoming["direction"], "in")
        self.assertTrue(wait_for(
            lambda: self.a.chat_history()[0]["status"] == "dostarczona"))
        # Odpowiedź w drugą stronę też działa.
        self.b.send_chat_message("Siema")
        self.assertTrue(wait_for(
            lambda: len(self.a.chat_history()) == 2))
        self.assertEqual(self.a.chat_history()[1]["text"], "Siema")

    def test_stranger_packet_dropped(self):
        cipher = PacketCipher(PASS, sender_id="ewa",
                              sender_network_id="02:00:00:00:00:04")
        packet = cipher.encrypt_control(0, {
            "type": "text", "call_id": "", "from": "ewa",
            "to": "bakita", "ts": 1, "text": "obca wiadomość",
            "msg_id": "deadbeef"})
        self.b._handle_datagram(packet, ("127.0.0.1", 12345))
        self.assertEqual(self.b.chat_history(), [])

    def test_disabled_friend_cannot_send_or_be_selected(self):
        import dataclasses
        self.a.address_book.users["bakita"] = dataclasses.replace(
            self.a.address_book.users["bakita"], enabled=False)
        with self.assertRaises(PermissionError):
            self.a.send_chat_message("halo")
        disabled_book = book("armani", "Armani", "02:00:00:00:00:01",
                             "bakita", "Bakita", "02:00:00:00:00:02",
                             enabled=False)
        with self.assertRaises(PermissionError):
            Communicator(address_book=disabled_book,
                         peer_user_id="bakita", listen_port=0,
                         passphrase=PASS)

    def test_acquaintance_cannot_be_selected(self):
        with self.assertRaises(PermissionError):
            Communicator(address_book=self.a.address_book,
                         peer_user_id="ewa", listen_port=0,
                         passphrase=PASS)

    def test_empty_and_too_long_rejected(self):
        with self.assertRaises(ValueError):
            self.a.send_chat_message("   ")
        with self.assertRaises(ValueError):
            self.a.send_chat_message("x" * 1001)

    def test_parser_wiadomosc_napisz_and_target(self):
        users = self.a.address_book.users.values()
        self.assertEqual(
            parse_thought_command("wiadomosc cześć", users),
            ParsedCommand("text", text="cześć"))
        self.assertEqual(
            parse_thought_command("napisz cześć", users),
            ParsedCommand("text", text="cześć"))
        self.assertEqual(
            parse_thought_command("wiadomość do bakita cześć", users),
            ParsedCommand("text", target_id="bakita", text="cześć"))
        # powiedz dalej znaczy mówione, nie tekstowe.
        self.assertEqual(
            parse_thought_command("powiedz cześć", users).command, "say")


class GuiMessageTests(unittest.TestCase):
    def setUp(self):
        self.backend = GuiBackend(
            book("armani", "Armani", "02:00:00:00:00:01",
                 "bakita", "Bakita", "02:00:00:00:00:02"),
            passphrase=PASS, listen_port=0)

    def tearDown(self):
        if self.backend.session is not None:
            self.backend.session.stop_event.set()
            self.backend.session.sock.close()

    def test_gui_send_and_state_history(self):
        message = self.backend.send_message("Cześć z GUI", "bakita")
        self.assertIn("Wysłano", message)
        state = self.backend.state()
        self.assertEqual(state["peer"]["id"], "bakita")
        self.assertEqual(state["messages"][0]["text"], "Cześć z GUI")
        self.assertEqual(state["messages"][0]["direction"], "out")
        self.assertFalse(state["audio_allowed"])

    def test_gui_rejects_acquaintance_and_disabled(self):
        self.assertIn("Brak połączenia",
                      self.backend.send_message("halo", "ewa"))
        self.assertIsNone(self.backend.session)
        self.assertIn("Napisz", self.backend.send_message("halo"))

    def test_gui_command_wiadomosc(self):
        self.assertIn("Wysłano", self.backend.command(
            "wiadomosc do bakita cześć komendą"))
        self.assertEqual(self.backend.state()["messages"][0]["text"],
                         "cześć komendą")

    def test_http_message_endpoint(self):
        server = serve(self.backend, port=0)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever,
                         daemon=True).start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/message",
                data=json.dumps({"text": "przez HTTP",
                                 "user_id": "bakita"}).encode(),
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request) as response:
                state = json.loads(response.read().decode("utf-8"))
            self.assertEqual(state["messages"][0]["text"], "przez HTTP")
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/") as response:
                page = response.read().decode("utf-8")
            self.assertIn("Wiadomości", page)
            self.assertIn("Wyślij wiadomość", page)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
