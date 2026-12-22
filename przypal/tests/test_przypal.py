import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from przypal import (  # noqa: E402
    Location,
    ProximityMonitor,
    TrackedUser,
    bearing_deg,
    compass_pl,
    distance_m,
    parse_dog_command,
    stereo_pan,
    synthesize_barking_dogs_wav,
)

HOME = Location(52.2297, 21.0122)


def make_monitor(relation="blocked", consent=True, threshold=250,
                 dog_flag=True):
    monitor = ProximityMonitor(receiver_location=HOME, heading_deg=0.0)
    monitor.add_user(TrackedUser(
        id="michal", display_name="Michał", relation=relation,
        dog_flag=dog_flag,
        alert_distance_m=threshold, alert_sound="barking_dogs",
        location_sharing_consent=consent))
    return monitor


class GeometryTests(unittest.TestCase):
    def test_distance_300m_east(self):
        self.assertAlmostEqual(distance_m(HOME, HOME.offset(east_m=300)),
                               300, delta=1)

    def test_bearing_east_and_compass(self):
        bearing = bearing_deg(HOME, HOME.offset(east_m=300))
        self.assertAlmostEqual(bearing, 90, delta=1)
        self.assertEqual(compass_pl(bearing), "wschód")
        self.assertEqual(compass_pl(0), "północ")

    def test_stereo_pan_direction(self):
        # Zwrócony na północ: wschód = z prawej, zachód = z lewej.
        self.assertAlmostEqual(stereo_pan(90, heading_deg=0), 1.0)
        self.assertAlmostEqual(stereo_pan(270, heading_deg=0), -1.0)
        self.assertAlmostEqual(stereo_pan(0, heading_deg=0), 0.0)


class ProximityAlertTests(unittest.TestCase):
    def test_alert_at_250m_from_east(self):
        monitor = make_monitor()
        self.assertIsNone(monitor.update_location(
            "michal", HOME.offset(east_m=300)))
        alert = monitor.update_location("michal", HOME.offset(east_m=250))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.sound, "barking_dogs")
        self.assertEqual(alert.direction_pl, "wschód")
        self.assertGreater(alert.stereo_pan, 0.9)
        self.assertIn("Michał", alert.message)

    def test_dogs_bark_continuously_from_250m_to_0m(self):
        monitor = make_monitor()
        volumes = []
        for east_m in (250, 200, 150, 100, 50, 0):
            alert = monitor.update_location(
                "michal", HOME.offset(east_m=east_m))
            self.assertIsNotNone(alert)
            self.assertTrue(alert.audible)
            volumes.append(alert.volume)
        # Coraz głośniej im bliżej; przy 0 m pełna głośność.
        self.assertEqual(volumes, sorted(volumes))
        self.assertAlmostEqual(volumes[-1], 1.0)

    def test_any_user_can_be_flagged_regardless_of_relation(self):
        for relation in ("friend", "acquaintance", "blocked"):
            monitor = make_monitor(relation=relation)
            self.assertIsNotNone(monitor.update_location(
                "michal", HOME.offset(east_m=100)))
        # Bez flagi psów nie ma szczekania.
        monitor = make_monitor(dog_flag=False)
        self.assertIsNone(monitor.update_location(
            "michal", HOME.offset(east_m=100)))
        # Flagę można oznaczyć w każdej chwili w swojej książce.
        monitor.set_dog_flag("michal", True)
        self.assertIsNotNone(monitor.update_location(
            "michal", HOME.offset(east_m=100)))

    def test_mute_dogs_anytime(self):
        monitor = make_monitor()
        monitor.mute_dogs()
        alert = monitor.update_location("michal", HOME.offset(east_m=50))
        self.assertFalse(alert.audible)
        monitor.unmute_dogs()
        alert = monitor.update_location("michal", HOME.offset(east_m=50))
        self.assertTrue(alert.audible)
        # Wyciszenie tylko dla jednego użytkownika.
        monitor.mute_dogs("michal")
        self.assertFalse(monitor.update_location(
            "michal", HOME.offset(east_m=50)).audible)

    def test_dogs_ignore_do_not_disturb(self):
        monitor = make_monitor()
        normal = monitor.update_location("michal", HOME.offset(east_m=100))
        monitor.dnd = True
        dnd = monitor.update_location("michal", HOME.offset(east_m=100))
        self.assertTrue(dnd.audible)          # jak dzwoneczek: słyszalne
        self.assertLess(dnd.volume, normal.volume)  # ale ciszej

    def test_dog_commands(self):
        self.assertEqual(parse_dog_command("wycisz psy"),
                         ("mute_dogs", None))
        self.assertEqual(parse_dog_command("wycisz psy michal"),
                         ("mute_dogs", "michal"))
        self.assertEqual(parse_dog_command("włącz psy"),
                         ("unmute_dogs", None))
        self.assertEqual(parse_dog_command("oznacz michal"),
                         ("set_dog_flag", "michal"))

    def test_no_consent_no_location_no_alert(self):
        monitor = make_monitor(consent=False)
        self.assertIsNone(monitor.update_location(
            "michal", HOME.offset(east_m=100)))

    def test_barking_dogs_wav_is_stereo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = synthesize_barking_dogs_wav(
                Path(tmp) / "dogs.wav", pan=1.0)
            with wave.open(str(path)) as wav:
                self.assertEqual(wav.getnchannels(), 2)
                self.assertGreater(wav.getnframes(), 0)

    def test_real_barking_sample_is_used(self):
        # Prawdziwe nagranie trwa ponad 3 s (syntezator zapasowy ~1,2 s),
        # a panorama w prawo wycisza lewy kanał.
        import struct
        with tempfile.TemporaryDirectory() as tmp:
            path = synthesize_barking_dogs_wav(
                Path(tmp) / "dogs.wav", pan=1.0)
            with wave.open(str(path)) as wav:
                frames = wav.getnframes()
                self.assertGreater(frames / wav.getframerate(), 3.0)
                values = struct.unpack(f"<{frames * 2}h",
                                       wav.readframes(frames))
            left = values[0::2]
            right = values[1::2]
            self.assertEqual(max(abs(v) for v in left), 0)
            self.assertGreater(max(abs(v) for v in right), 1000)


if __name__ == "__main__":
    unittest.main()
