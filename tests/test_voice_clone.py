"""Testy biblioteki domyślnego głosu (voice_clone) i komendy nagrania."""

import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from communicator import parse_thought_command, ParsedCommand
from voice_clone import (
    FishAudioVoice,
    enroll_default_voice_once,
    has_default_voice,
    list_default_voices,
    load_default_voice,
    pcm_frames,
    record_default_voice_once,
    sample_text_for,
)


def write_wav(path: Path, seconds: float = 1.0, rate: int = 16000) -> Path:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x01\x00" * int(seconds * rate))
    return path


class DefaultVoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "voice_samples"
        self.sample = write_wav(Path(self.tmp.name) / "probka.wav", 2.0)

    def tearDown(self):
        self.tmp.cleanup()

    def enroll(self):
        return enroll_default_voice_once(
            self.store, user_id="armani", display_name="Armani",
            sample_path=self.sample,
            transcript=sample_text_for("Armani"))

    def test_enroll_once_immutable(self):
        voice = self.enroll()
        self.assertTrue(voice.immutable)
        self.assertEqual(voice.label, "armani.voice")
        self.assertAlmostEqual(voice.duration_seconds, 2.0, places=1)
        self.assertTrue(has_default_voice(self.store, "armani"))
        loaded = load_default_voice(self.store, "armani")
        self.assertEqual(loaded.sample_sha256, voice.sample_sha256)
        self.assertEqual([v.user_id for v in list_default_voices(self.store)],
                         ["armani"])

    def test_second_enrollment_refused_no_change_possible(self):
        self.enroll()
        other = write_wav(Path(self.tmp.name) / "inna.wav", 3.0)
        with self.assertRaises(ValueError):
            enroll_default_voice_once(
                self.store, user_id="armani", display_name="Armani",
                sample_path=other, transcript="inna próbka")

    def test_record_command_refuses_before_recording_when_exists(self):
        self.enroll()
        calls = []

        def fake_recorder(path, seconds=20.0, device=None):
            calls.append(path)
            return write_wav(Path(path), 1.0)

        with self.assertRaises(ValueError):
            record_default_voice_once(
                self.store, user_id="armani", display_name="Armani",
                recorder=fake_recorder)
        self.assertEqual(calls, [])  # odmowa przed nagraniem

    def test_record_once_with_fake_recorder(self):
        def fake_recorder(path, seconds=20.0, device=None):
            return write_wav(Path(path), 1.5)

        voice = record_default_voice_once(
            self.store, user_id="bakita", display_name="Bakita",
            recorder=fake_recorder)
        self.assertEqual(voice.user_id, "bakita")
        self.assertIn("Bakita", voice.transcript)


class FishAudioTests(unittest.TestCase):
    def test_synthesize_uses_default_voice_and_free_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "voice_samples"
            sample = write_wav(Path(tmp) / "probka.wav", 1.0)
            voice = enroll_default_voice_once(
                store, user_id="armani", display_name="Armani",
                sample_path=sample, transcript="Cześć, tu Armani.")
            seen = {}

            def fake_transport(request):
                seen["url"] = request.full_url
                seen["model"] = request.headers.get("Model")
                seen["auth"] = request.headers.get("Authorization")
                seen["body"] = request.data
                return b"FAKE-MP3"

            client = FishAudioVoice(api_key="test-key",
                                    transport=fake_transport)
            self.assertEqual(client.synthesize_mp3("Cześć!", voice),
                             b"FAKE-MP3")
            self.assertEqual(seen["url"], "https://api.fish.audio/v1/tts")
            self.assertEqual(seen["model"], "s3-pro-free")
            self.assertEqual(seen["auth"], "Bearer test-key")
            self.assertIn(b"Cze", seen["body"])

    def test_missing_key_is_clear_error(self):
        client = FishAudioVoice(api_key="")
        self.assertFalse(client.available)

    def test_pcm_frames_pad_last(self):
        frames = pcm_frames(b"\x01" * 1000, 640)
        self.assertEqual([len(f) for f in frames], [640, 640])
        self.assertEqual(frames[1][360:], b"\x00" * 280)


class RecordCommandParseTests(unittest.TestCase):
    def test_nagraj_probke_glosu(self):
        self.assertEqual(parse_thought_command("nagraj probke glosu"),
                         ParsedCommand("record_voice_sample"))
        self.assertEqual(parse_thought_command("nagraj próbkę głosu"),
                         ParsedCommand("record_voice_sample"))


if __name__ == "__main__":
    unittest.main()
