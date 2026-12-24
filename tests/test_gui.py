import json
import sys
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import AddressBook, CallState  # noqa: E402
from gui import GuiBackend, serve  # noqa: E402


def make_book() -> AddressBook:
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "02:00:00:00:00:01"},
        "users": [
            {"id": "bakita", "display_name": "Bakita",
             "relation": "friend", "address": "127.0.0.1", "port": 59991,
             "network_id": "02:00:00:00:00:02"},
            {"id": "ewa", "display_name": "Ewa",
             "relation": "acquaintance", "address": "127.0.0.1",
             "network_id": "02:00:00:00:00:04"},
            {"id": "spam", "display_name": "Spam", "relation": "blocked",
             "address": "127.0.0.1", "dog_flag": True,
             "network_id": "02:00:00:00:00:05"},
            {"id": "wylaczony", "display_name": "Wyłączony",
             "relation": "friend", "enabled": False,
             "address": "127.0.0.1",
             "network_id": "02:00:00:00:00:06"},
        ],
    })


class GuiBackendTests(unittest.TestCase):
    def setUp(self):
        self.backend = GuiBackend(make_book(), passphrase="test-haslo-dlugie",
                                  listen_port=0)

    def tearDown(self):
        if self.backend.session is not None:
            self.backend.session.stop_event.set()
            self.backend.session.sock.close()

    def test_audio_sliders_validate_and_update_local_settings(self):
        message = self.backend.set_audio_settings({
            "mic_gain": 1.25, "output_volume": 0.6, "vad_threshold": 750,
        })
        self.assertIn("zastosowane", message)
        state = self.backend.state()["audio_settings"]
        self.assertEqual(state["mic_gain"], 1.25)
        self.assertEqual(state["output_volume"], 0.6)
        self.assertEqual(state["vad_threshold"], 750)
        self.assertIn("Nieprawidłowe ustawienia audio", self.backend.set_audio_settings({"mic_gain": 9}))
        self.assertEqual(self.backend.mic_gain, 1.25)

    def test_state_exposes_diagnostic_payload_even_without_call(self):
        state = self.backend.state()
        self.assertEqual(state["webrtc"]["transport"], "off")
        self.assertEqual(state["audio_io"], {
            "microphone": False, "sending": False,
            "receiving": False, "playback": False, "ptt": False,
        })

    def test_state_lists_book_with_dog_flag_and_can_connect(self):
        state = self.backend.state()
        users = {u["id"]: u for u in state["users"]}
        self.assertTrue(users["bakita"]["can_connect"])
        self.assertFalse(users["ewa"]["can_connect"])
        self.assertFalse(users["wylaczony"]["can_connect"])
        self.assertTrue(users["spam"]["dog_flag"])
        self.assertEqual(state["call_state"], "idle")
        self.assertFalse(state["audio_allowed"])

    def test_call_only_friend_enabled(self):
        for user_id in ("ewa", "spam", "wylaczony", "nie-ma"):
            message = self.backend.action("call", user_id)
            self.assertIn("Brak połączenia", message)
            self.assertIsNone(self.backend.session)

    def test_call_friend_creates_real_session_and_rings_out(self):
        message = self.backend.action("call", "bakita")
        self.assertIn("Dzwonię", message)
        self.assertIsNotNone(self.backend.session)
        self.assertIs(self.backend.session.call.state, CallState.CALLING)
        # Audio dopiero po akceptacji drugiej strony.
        self.assertFalse(self.backend.state()["audio_allowed"])
        self.assertIn("zablokowane", self.backend.action("ptt"))

    def test_accept_reject_end_and_dnd(self):
        self.backend.action("call", "bakita")
        self.backend.action("end")
        self.assertIs(self.backend.session.call.state, CallState.IDLE)
        # Przychodzące: symulujemy invite na prawdziwym CallManagerze.
        self.backend.session.call.on_invite("call-1")
        self.assertEqual(self.backend.state()["call_state"], "ringing")
        self.backend.action("accept")
        self.assertTrue(self.backend.state()["audio_allowed"])
        self.assertIn("WŁĄCZONE", self.backend.action("ptt"))
        self.backend.action("end")
        self.backend.session.call.on_invite("call-2")
        self.backend.action("reject")
        self.assertIs(self.backend.session.call.state, CallState.IDLE)
        self.backend.action("dnd")
        self.assertTrue(self.backend.state()["dnd"])

    def test_command_parser_and_book_mode(self):
        # polacz poza książką jest zablokowane jak w terminalu.
        self.assertIn("ksiazka", self.backend.command("polacz bakita"))
        self.assertIn("Książka", self.backend.command("ksiazka"))
        self.assertTrue(self.backend.state()["book_mode"])
        self.assertIn("🐕", self.backend.command("oznacz ewa"))
        users = {u["id"]: u for u in self.backend.state()["users"]}
        self.assertTrue(users["ewa"]["dog_flag"])
        self.assertIn("Dzwonię", self.backend.command("polacz bakita"))
        self.assertIn("Rozłączono", self.backend.command("rozlacz"))

    def test_unknown_command(self):
        self.assertIn("Nieznana komenda",
                      self.backend.command("blablabla"))


class GuiHttpTests(unittest.TestCase):
    def test_http_page_state_and_action(self):
        backend = GuiBackend(make_book(), passphrase="test-haslo-dlugie",
                             listen_port=0)
        server = serve(backend, port=0)
        port = server.server_address[1]
        import threading
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/") as response:
                page = response.read().decode("utf-8")
            self.assertIn("Komunikator", page)
            self.assertIn("Odbierz", page)
            self.assertIn("Jakość połączenia", page)
            self.assertIn("diag-rtt", page)
            self.assertIn('type="range"', page)
            self.assertIn("showContactMenu", page)
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/state") as response:
                state = json.loads(response.read())
            self.assertEqual(state["call_state"], "idle")
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/action",
                data=json.dumps({"action": "call",
                                 "user_id": "ewa"}).encode(),
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request) as response:
                state = json.loads(response.read())
            self.assertIn("Brak połączenia", state["message"])
        finally:
            server.shutdown()
            server.server_close()
            if backend.session is not None:
                backend.session.stop_event.set()
                backend.session.sock.close()


if __name__ == "__main__":
    unittest.main()
