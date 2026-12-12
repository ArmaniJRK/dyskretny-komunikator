import math
import sys
import tempfile
import unittest
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from voice_profiles import (  # noqa: E402
    SAMPLE_RATE,
    enroll_voice_profile,
    extract_voice_embedding,
    list_voice_profiles,
    load_voice_profile,
    verify_voice_sample,
    write_wav_pcm16,
)


def synthetic_voice(path: Path, fundamental: float,
                    seconds: float = 1.5) -> Path:
    """Syntetyczny 'głos': harmoniczne o zadanej częstotliwości podstawowej."""
    samples = array("h")
    count = int(SAMPLE_RATE * seconds)
    for i in range(count):
        t = i / SAMPLE_RATE
        envelope = 0.7 + 0.3 * math.sin(2 * math.pi * 3 * t)
        value = envelope * (
            0.55 * math.sin(2 * math.pi * fundamental * t)
            + 0.30 * math.sin(2 * math.pi * fundamental * 2 * t)
            + 0.15 * math.sin(2 * math.pi * fundamental * 3 * t))
        samples.append(max(-32767, min(32767, int(value * 20000))))
    write_wav_pcm16(path, samples.tobytes())
    return path


class VoiceProfileTests(unittest.TestCase):
    def test_enroll_creates_immutable_default_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = synthetic_voice(Path(tmp) / "adam.wav", 120.0)
            profile = enroll_voice_profile(
                tmp, user_id="adam", display_name="Adam",
                sample_path=sample)
            self.assertEqual(profile.label, "adam.voice")
            self.assertTrue(profile.immutable)
            self.assertIn("Adam.voice", profile.definition())
            self.assertIn("domyślny głos", profile.definition())
            loaded = load_voice_profile(tmp, "adam")
            self.assertEqual(len(loaded.embedding), len(profile.embedding))
            for loaded_value, value in zip(loaded.embedding,
                                           profile.embedding):
                self.assertAlmostEqual(loaded_value, value, places=5)
            self.assertEqual(len(list_voice_profiles(tmp)), 1)

    def test_immutable_profile_cannot_be_overwritten_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = synthetic_voice(Path(tmp) / "adam.wav", 120.0)
            enroll_voice_profile(tmp, user_id="adam", display_name="Adam",
                                 sample_path=sample)
            with self.assertRaises(ValueError):
                enroll_voice_profile(tmp, user_id="adam",
                                     display_name="Adam",
                                     sample_path=sample)
            replaced = enroll_voice_profile(
                tmp, user_id="adam", display_name="Adam",
                sample_path=sample, replace=True)
            self.assertTrue(replaced.immutable)

    def test_same_voice_verifies_and_different_voice_scores_lower(self):
        with tempfile.TemporaryDirectory() as tmp:
            adam = synthetic_voice(Path(tmp) / "adam.wav", 120.0)
            adam_again = synthetic_voice(Path(tmp) / "adam2.wav", 122.0)
            other = synthetic_voice(Path(tmp) / "inny.wav", 240.0)
            profile = enroll_voice_profile(
                tmp, user_id="adam", display_name="Adam", sample_path=adam)
            score_same, accepted = verify_voice_sample(profile, adam_again)
            score_other, _ = verify_voice_sample(profile, other)
            self.assertTrue(accepted)
            self.assertGreater(score_same, score_other)

    def test_silence_is_rejected(self):
        with self.assertRaises(ValueError):
            extract_voice_embedding(b"\x00\x00" * SAMPLE_RATE)


if __name__ == "__main__":
    unittest.main()
