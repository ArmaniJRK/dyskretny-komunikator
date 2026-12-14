import unittest

from communicator import network_id_type, normalize_network_id
from mindshare_dispatch import (DispatchConsole, decode_ani,
                                normalize_dispatch_id, voter_choose)


class DispatchIdTests(unittest.TestCase):
    def test_sip_canonical(self):
        self.assertEqual(normalize_network_id("sip:Armani@PBX.local"),
                         "sip:Armani@pbx.local")
        self.assertEqual(normalize_network_id("bakita@pbx.local:5060"),
                         "sip:bakita@pbx.local:5060")
        self.assertEqual(network_id_type("sip:a@b.local"), "sip")

    def test_radio_ids(self):
        self.assertEqual(normalize_network_id("p25:1234567"),
                         "p25:1234567")
        self.assertEqual(normalize_network_id("mdc1200:1a2b"),
                         "mdc1200:1A2B")
        self.assertEqual(normalize_network_id("fleetsync:100-1234"),
                         "fleetsync:100-1234")
        self.assertEqual(normalize_network_id("dmr:2601234"),
                         "dmr:2601234")
        self.assertEqual(network_id_type("nxdn:42"), "nxdn")

    def test_bad_ids_rejected(self):
        for bad in ("p25:0", "p25:16777216", "mdc1200:XYZW",
                    "fleetsync:100", "sip:bez-malpy", "dmr:0"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_network_id(bad)

    def test_long_sip_rejected(self):
        with self.assertRaises(ValueError):
            normalize_dispatch_id(
                "sip", "bardzo.dlugi.uzytkownik@bardzo.dluga.domena.local")


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        friends = {"bakita", "major"}
        self.console = DispatchConsole(is_friend=friends.__contains__)
        self.console.add_channel("glowny", ["bakita"])
        self.console.add_channel("grupa", ["bakita", "major"])

    def test_stranger_cannot_join_channel(self):
        with self.assertRaises(PermissionError):
            self.console.add_channel("obcy", ["michal"])

    def test_select_mute_ptt_simulcast(self):
        self.console.select("glowny")
        self.console.select("grupa")
        self.assertEqual(self.console.ptt_targets(),
                         ["bakita", "major"])  # simulcast, bez dubli
        self.assertEqual(self.console.ptt_targets("glowny"), ["bakita"])
        self.console.mute("grupa")
        self.assertEqual(self.console.audible_channels(), ["glowny"])
        self.console.unselect("grupa")
        self.assertEqual(self.console.ptt_targets(), ["bakita"])

    def test_cross_patch(self):
        self.console.cross_patch("glowny", "grupa")
        self.assertEqual(self.console.route_audio("glowny"),
                         ["glowny", "grupa"])
        self.console.unpatch("glowny", "grupa")
        self.assertEqual(self.console.route_audio("glowny"), ["glowny"])

    def test_ani_friend_only_and_emergency(self):
        known = {"mdc1200:1A2B": "bakita", "mdc1200:9999": "michal"}
        ok = decode_ani("mdc1200", "1a2b", emergency=True)
        self.assertTrue(self.console.receive_ani(ok, known))
        self.assertEqual(len(self.console.emergencies), 1)
        stranger = decode_ani("mdc1200", "9999", emergency=True)
        self.assertFalse(self.console.receive_ani(stranger, known))
        self.assertEqual(len(self.console.emergencies), 1)

    def test_instant_recall_trims(self):
        self.console.record_recall("glowny", b"stare", at=1000.0)
        self.console.record_recall("glowny", b"nowe", at=1050.0)
        self.assertEqual(
            self.console.instant_recall("glowny", at=1070.0), [b"nowe"])

    def test_alert_tone_validation(self):
        self.console.set_alert_tone("glowny", "alert1")
        with self.assertRaises(ValueError):
            self.console.set_alert_tone("glowny", "syrena")


class VoterTests(unittest.TestCase):
    def test_strongest_healthy_site_wins(self):
        reports = [("site-a", -90, False), ("site-b", -70, False),
                   ("site-c", -50, True)]
        self.assertEqual(voter_choose(reports), "site-b")
        self.assertIsNone(voter_choose([("site-c", -50, True)]))


if __name__ == "__main__":
    unittest.main()
