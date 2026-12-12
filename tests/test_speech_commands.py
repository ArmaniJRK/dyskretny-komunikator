import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import example_address_book
from speech_commands import dispatch_spoken_command


class SpeechCommandTests(unittest.TestCase):
    def test_spoken_command_dispatches(self):
        book = example_address_book()
        executed = []
        status = dispatch_spoken_command(
            "zadzwon do bakita", book.users.values(), executed.append)
        self.assertIn("wykonano", status)
        self.assertEqual(executed[0].target_id, "bakita")

    def test_foreign_voice_rejected(self):
        book = example_address_book()
        executed = []
        status = dispatch_spoken_command(
            "rozlacz", book.users.values(), executed.append,
            verify_speaker=lambda: False)
        self.assertIn("odrzucono", status)
        self.assertEqual(executed, [])

    def test_unknown_speech_ignored(self):
        book = example_address_book()
        status = dispatch_spoken_command(
            "jaka jest pogoda", book.users.values(), lambda c: None)
        self.assertIn("nie rozpoznano", status)


if __name__ == "__main__":
    unittest.main()
