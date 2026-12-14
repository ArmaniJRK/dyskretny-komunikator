"""Offline Protocol 0.35, Moses STT i HarmoChrono — wprowadzone, testowane."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import example_address_book  # noqa: E402
from harmochrono_isolator import VoiceIsolator  # noqa: E402
from moses_stt import MosesRecognizer, looks_like_polish_command  # noqa: E402
from offline_heartbeat import (  # noqa: E402
    BluetoothLELink,
    DirectLink,
    EphemeralHeartbeat,
    LinkUnavailable,
    Position,
    WifiDirectLink,
    receive_heartbeat,
    send_heartbeat_once,
)

HOME = Position(53.07, 19.40)          # okolice Rypina (przykład)
NEAR = Position(53.071, 19.401)        # ok. 130 m od HOME
FAR = Position(53.10, 19.40)           # ok. 3,3 km od HOME


class OfflineHeartbeatTests(unittest.TestCase):
    def setUp(self):
        self.book = example_address_book()
        self.sent = []
        self.link = BluetoothLELink(self.sent.append)

    def test_send_once_ephemeral_to_friend_with_consent(self):
        heartbeat = send_heartbeat_once(
            self.book, "bakita", HOME, self.link, consent=True, now=1000.0)
        self.assertTrue(heartbeat.ephemeral)
        self.assertEqual(self.link.attempts, 1)
        self.assertEqual(len(self.sent), 1)
        decoded = EphemeralHeartbeat.from_bytes(self.sent[0])
        self.assertEqual(decoded.sender_id, "armani")
        self.assertEqual(decoded.position, HOME)

    def test_no_consent_no_send(self):
        with self.assertRaises(PermissionError):
            send_heartbeat_once(self.book, "bakita", HOME, self.link,
                                consent=False)
        self.assertEqual(self.sent, [])

    def test_only_friend_gets_heartbeat(self):
        for peer in ("ewa", "spam", "nieznajomy"):
            with self.assertRaises((PermissionError, ValueError)):
                send_heartbeat_once(self.book, peer, HOME, self.link,
                                    consent=True)
        self.assertEqual(self.sent, [])

    def test_no_live_link_fails_once_nothing_queued(self):
        dead = WifiDirectLink()  # brak żywego łącza
        with self.assertRaises(LinkUnavailable):
            send_heartbeat_once(self.book, "bakita", HOME, dead,
                                consent=True)
        self.assertEqual(dead.attempts, 1)  # jedna próba, bez ponawiania

    def test_receive_flagged_friend_barks(self):
        self.book.set_dog_flag("bakita", True, alert_distance_m=250)
        heartbeat = EphemeralHeartbeat("bakita", NEAR, sent_at=1000.0)
        alert = receive_heartbeat(
            self.book, heartbeat.to_bytes(), my_position=HOME, now=1005.0)
        self.assertIsNotNone(alert)
        self.assertTrue(alert.barking)
        self.assertLess(alert.distance_m, 250)
        self.assertGreater(alert.volume, 0)
        self.assertTrue(-1.0 <= alert.pan <= 1.0)

    def test_receive_far_or_unflagged_no_barking(self):
        self.book.set_dog_flag("bakita", True, alert_distance_m=250)
        far = EphemeralHeartbeat("bakita", FAR, sent_at=1000.0)
        alert = receive_heartbeat(
            self.book, far.to_bytes(), my_position=HOME, now=1005.0)
        self.assertFalse(alert.barking)
        self.assertEqual(alert.volume, 0.0)
        self.book.set_dog_flag("bakita", False)
        near = EphemeralHeartbeat("bakita", NEAR, sent_at=1000.0)
        alert = receive_heartbeat(
            self.book, near.to_bytes(), my_position=HOME, now=1005.0)
        self.assertFalse(alert.barking)

    def test_receive_stranger_and_stale_rejected(self):
        stranger = EphemeralHeartbeat("ewa", NEAR, sent_at=1000.0)
        self.assertIsNone(receive_heartbeat(
            self.book, stranger.to_bytes(), my_position=HOME, now=1005.0))
        stale = EphemeralHeartbeat("bakita", NEAR, sent_at=1000.0)
        self.assertIsNone(receive_heartbeat(
            self.book, stale.to_bytes(), my_position=HOME, now=2000.0))

    def test_mute_and_dnd(self):
        self.book.set_dog_flag("bakita", True, alert_distance_m=250)
        heartbeat = EphemeralHeartbeat("bakita", NEAR, sent_at=1000.0)
        muted = receive_heartbeat(
            self.book, heartbeat.to_bytes(), my_position=HOME,
            dogs_muted=True, now=1005.0)
        self.assertFalse(muted.barking)
        loud = receive_heartbeat(
            self.book, heartbeat.to_bytes(), my_position=HOME, now=1005.0)
        quiet = receive_heartbeat(
            self.book, heartbeat.to_bytes(), my_position=HOME,
            dnd=True, now=1005.0)
        self.assertTrue(quiet.barking)
        self.assertLess(quiet.volume, loud.volume)


class FakeMosesClient:
    """Pierwsze dekodowanie po angielsku, ponowne po polsku."""

    def __init__(self, first, polish):
        self.first = first
        self.polish = polish
        self.calls = []

    def transcribe(self, pcm, language=None):
        self.calls.append(language)
        return self.polish if len(self.calls) > 1 else self.first


class MosesTests(unittest.TestCase):
    PCM_SHORT = b"\x00\x00" * 8000        # 0,5 s
    PCM_LONG = b"\x00\x00" * 16000 * 5    # 5 s

    def test_short_english_redecoded_in_polish(self):
        client = FakeMosesClient("disconnect", "rozlacz")
        recognizer = MosesRecognizer(client=client)
        self.assertEqual(recognizer.transcribe(self.PCM_SHORT), "rozlacz")
        self.assertEqual(client.calls, ["pl", "pl"])

    def test_polish_command_not_redecoded(self):
        client = FakeMosesClient("rozlacz", "coś innego")
        recognizer = MosesRecognizer(client=client)
        self.assertEqual(recognizer.transcribe(self.PCM_SHORT), "rozlacz")
        self.assertEqual(len(client.calls), 1)

    def test_long_utterance_not_redecoded(self):
        client = FakeMosesClient(
            "zadzwon do bakita i powiedz mu ze bede za godzine", "x")
        recognizer = MosesRecognizer(client=client)
        recognizer.transcribe(self.PCM_LONG)
        self.assertEqual(len(client.calls), 1)

    def test_unavailable_without_client_or_key(self):
        recognizer = MosesRecognizer(api_key="")
        self.assertFalse(recognizer.available)
        self.assertIsNone(recognizer.transcribe(self.PCM_SHORT))

    def test_polish_command_detection(self):
        self.assertTrue(looks_like_polish_command("Rozłącz."))
        self.assertTrue(looks_like_polish_command("zadzwon do bakita"))
        self.assertFalse(looks_like_polish_command("disconnect please"))


class HarmoChronoTests(unittest.TestCase):
    def test_backend_processes_frame(self):
        isolator = VoiceIsolator(backend=lambda pcm: pcm[::-1])
        self.assertTrue(isolator.available)
        self.assertEqual(isolator.process(b"\x01\x02\x03"), b"\x03\x02\x01")

    def test_object_backend(self):
        class Backend:
            def process(self, pcm):
                return b"\x00" * len(pcm)
        isolator = VoiceIsolator(sample_rate=48_000, backend=Backend())
        self.assertEqual(isolator.process(b"\x01\x02"), b"\x00\x00")

    def test_no_backend_passthrough(self):
        isolator = VoiceIsolator()
        if not isolator.available:  # pakiet niezainstalowany w testach
            self.assertEqual(isolator.process(b"\x01\x02"), b"\x01\x02")

    def test_unsupported_sample_rate_rejected(self):
        with self.assertRaises(ValueError):
            VoiceIsolator(sample_rate=44_100)


if __name__ == "__main__":
    unittest.main()


class NetworkIdTypesTests(unittest.TestCase):
    """ID użytkownika: MAC, IP, telefon, IMSI, ICCID, IMEI, MSISDN."""

    def test_all_id_types_accepted_and_typed(self):
        from communicator import network_id_type, normalize_network_id
        cases = {
            "aa-bb-cc-dd-ee-ff": ("AA:BB:CC:DD:EE:FF", "mac"),
            "192.168.1.20": ("192.168.1.20", "ip"),
            "+48 600 100 200": ("phone:+48600100200", "phone"),
            "phone:600100200": ("phone:+48600100200", "phone"),
            "imsi:260010123456789": ("imsi:260010123456789", "imsi"),
            "iccid:8948001234567890120": ("iccid:8948001234567890120",
                                          "iccid"),
            "imei:356938035643809": ("imei:356938035643809", "imei"),
            "msisdn:+48600100200": ("msisdn:+48600100200", "msisdn"),
        }
        for raw, (canonical, kind) in cases.items():
            self.assertEqual(normalize_network_id(raw), canonical)
            self.assertEqual(network_id_type(raw), kind)

    def test_bare_digits_ambiguous_rejected(self):
        from communicator import normalize_network_id
        with self.assertRaises(ValueError):
            normalize_network_id("356938035643809")  # IMEI czy IMSI?

    def test_bad_check_digits_rejected(self):
        from communicator import normalize_network_id
        with self.assertRaises(ValueError):
            normalize_network_id("imei:356938035643800")
        with self.assertRaises(ValueError):
            normalize_network_id("iccid:8948001234567890123")
        with self.assertRaises(ValueError):
            normalize_network_id("imsi:12345")
        with self.assertRaises(ValueError):
            normalize_network_id("phone:+0123")

    def test_cellular_id_in_address_book_and_packet_check(self):
        from communicator import Communicator
        book = example_address_book()
        user = book.set_network_id("bakita", "imei:356938035643809")
        self.assertEqual(user.network_id, "imei:356938035643809")
        communicator = Communicator(
            address_book=book, peer_user_id="bakita",
            listen_port=0, passphrase="haslo-testowe-123")
        try:
            self.assertIsNotNone(communicator.authorized_cipher(
                "bakita", "imei:356938035643809"))
            self.assertIsNone(communicator.authorized_cipher(
                "bakita", "imsi:260010123456789"))
        finally:
            communicator.sock.close()


class SatelliteTelephonyTests(unittest.TestCase):
    """Telefonia satelitarna: sieci, identyfikatory, łącze."""

    def test_satellite_id_types(self):
        from communicator import network_id_type, normalize_network_id
        cases = {
            "iridium:+881612345678": "iridium",
            "globalstar:+881812345678": "globalstar",
            "inmarsat:+870123456789": "inmarsat",
            "thuraya:+882161234567": "thuraya",
            "satphone:+881712345678": "satphone",
            "+881612345678": "satphone",
            "isn:123456789": "isn",
            "esn:a1b2c3d4": "esn",
            "meid:a1000012345678": "meid",
        }
        for raw, kind in cases.items():
            self.assertEqual(network_id_type(raw), kind, raw)
        self.assertEqual(normalize_network_id("esn:a1b2c3d4"),
                         "esn:A1B2C3D4")
        self.assertEqual(normalize_network_id("+881612345678"),
                         "satphone:+881612345678")

    def test_wrong_network_and_bad_ids_rejected(self):
        from communicator import normalize_network_id
        with self.assertRaises(ValueError):
            normalize_network_id("iridium:+870123456789")  # to Inmarsat
        with self.assertRaises(ValueError):
            normalize_network_id("satphone:+48600100200")  # nie satelita
        with self.assertRaises(ValueError):
            normalize_network_id("esn:XYZ")
        with self.assertRaises(ValueError):
            normalize_network_id("meid:A10000")

    def test_detect_network(self):
        from sat_telephony import detect_satellite_network
        self.assertEqual(detect_satellite_network("+881612345678"),
                         "iridium")
        self.assertEqual(detect_satellite_network("+870123456789"),
                         "inmarsat")
        self.assertEqual(detect_satellite_network("+882161234567"),
                         "thuraya")
        self.assertIsNone(detect_satellite_network("+48600100200"))

    def test_satellite_link_heartbeat_once(self):
        from offline_heartbeat import LinkUnavailable
        from sat_telephony import SatelliteLink
        book = example_address_book()
        sent = []
        link = SatelliteLink("iridium", sent.append)
        self.assertEqual(link.kind, "satellite-iridium")
        self.assertEqual(link.typical_latency_ms, 50)
        send_heartbeat_once(book, "bakita", HOME, link, consent=True)
        self.assertEqual(len(sent), 1)
        dead = SatelliteLink("inmarsat")
        self.assertEqual(dead.typical_latency_ms, 500)
        with self.assertRaises(LinkUnavailable):
            send_heartbeat_once(book, "bakita", HOME, dead, consent=True)
        self.assertEqual(dead.attempts, 1)
        with self.assertRaises(ValueError):
            SatelliteLink("starlink-nie-ma")
