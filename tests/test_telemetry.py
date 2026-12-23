"""Testy telemetrii OpenTelemetry (telemetry.py): domyślnie
wyłączona, opcjonalna, bez treści myśli/wiadomości i bez nazw
kontaktów w spanach. Bez sieci i bez prawdziwego kolektora."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import AddressBook, Communicator  # noqa: E402
from telemetry import (  # noqa: E402
    ALLOWED_ATTRIBUTE_KEYS, Telemetry, configure_telemetry,
    get_telemetry, length_bucket, sanitize_attributes,
    set_telemetry,
)

SECRET_THOUGHT = "tajna mysl o bakicie 12345"
SECRET_MESSAGE = "tajna wiadomosc do bakity 67890"


def make_book():
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "02:00:00:00:00:01"},
        "users": [
            {"id": "bakita", "display_name": "Bakita",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59993,
             "network_id": "02:00:00:00:00:02"},
        ],
    })


class TelemetryConfigTests(unittest.TestCase):
    def tearDown(self):
        set_telemetry(Telemetry())

    def test_disabled_by_default(self):
        telemetry = configure_telemetry(environ={})
        self.assertFalse(telemetry.enabled)
        self.assertFalse(telemetry.active)
        records = []
        telemetry._sink = records.append
        telemetry.record("call.initiate", "ringing")
        self.assertEqual(records, [])

    def test_env_flag_enables_and_endpoint_alone_does_not(self):
        records = []
        telemetry = configure_telemetry(
            environ={"COMMUNICATOR_TELEMETRY": "1"},
            sink=records.append)
        self.assertTrue(telemetry.enabled)
        telemetry.record("call.initiate", "ringing")
        self.assertEqual(len(records), 1)

        off = configure_telemetry(
            environ={"COMMUNICATOR_TELEMETRY_ENDPOINT":
                     "http://127.0.0.1:4318"})
        self.assertFalse(off.enabled)

    def test_otlp_without_user_endpoint_sends_nothing(self):
        telemetry = Telemetry(enabled=True, exporter="otlp",
                              endpoint=None)
        self.assertFalse(telemetry.available)
        self.assertIn("bez endpointu", telemetry.reason)

    def test_missing_library_does_not_break_import(self):
        # Sam import komunikatora i telemetry nie wymaga pakietów
        # OpenTelemetry; włączenie bez nich to tylko komunikat.
        telemetry = Telemetry(enabled=True)
        if not telemetry.available:
            self.assertIn("OpenTelemetry", telemetry.reason)
        telemetry.record("call.end", "ended")  # nie może rzucać


class PrivacyWhitelistTests(unittest.TestCase):
    def test_sanitize_drops_content_names_and_ids(self):
        clean = sanitize_attributes({
            "outcome": "sent",
            "channel": "v2k",
            "text": SECRET_THOUGHT,
            "message": SECRET_MESSAGE,
            "contact": "Bakita",
            "peer_id": "bakita",
            "ip": "127.0.0.1",
            "network_id": "02:00:00:00:00:02",
            "voice_sample": "probka.wav",
            "outcome_evil": "sent",
            "mode": SECRET_THOUGHT,       # wartość spoza zbioru
            "queue_size": 3,
            "duration_ms": 12.5,
            "count": True,               # bool to nie licznik
        })
        self.assertEqual(clean, {"outcome": "sent", "channel": "v2k",
                                 "queue_size": 3,
                                 "duration_ms": 12.5})
        for key in clean:
            self.assertIn(key, ALLOWED_ATTRIBUTE_KEYS)

    def test_length_bucket_hides_exact_length(self):
        self.assertEqual(length_bucket(0), "0")
        self.assertEqual(length_bucket(5), "1-10")
        self.assertEqual(length_bucket(123), "51-200")
        self.assertEqual(length_bucket(5000), "1000+")

    def test_unknown_event_is_dropped(self):
        records = []
        telemetry = Telemetry(enabled=True, sink=records.append)
        telemetry.record("mysl." + SECRET_THOUGHT, "sent")
        telemetry.record("call.initiate", "ringing",
                         text=SECRET_THOUGHT, contact="Bakita")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["attributes"],
                         {"outcome": "ringing"})


class CommunicatorInstrumentationTests(unittest.TestCase):
    def setUp(self):
        self.records = []
        self.telemetry = Telemetry(enabled=True,
                                   sink=self.records.append)
        self.session = Communicator(
            address_book=make_book(), peer_user_id="bakita",
            listen_port=0, passphrase="test-haslo-dlugie",
            telemetry=self.telemetry)

    def tearDown(self):
        self.session.sock.close()
        set_telemetry(Telemetry())

    def assert_no_secrets(self):
        blob = repr(self.records)
        self.assertNotIn(SECRET_THOUGHT, blob)
        self.assertNotIn(SECRET_MESSAGE, blob)
        self.assertNotIn("Bakita", blob)
        self.assertNotIn("bakita", blob)
        self.assertNotIn("127.0.0.1", blob)
        for record in self.records:
            for key in record["attributes"]:
                self.assertIn(key, ALLOWED_ATTRIBUTE_KEYS)

    def test_call_thought_message_channel_events_without_content(self):
        self.session.initiate_call()
        delivery = self.session.send_thought(SECRET_THOUGHT)
        self.assertEqual(delivery.status, "queued")
        self.session.send_chat_message(SECRET_MESSAGE)
        self.session.set_voice_channel("v2k")
        self.session.set_voice_channel_enabled(False)
        self.session.reject_call()  # brak dzwonienia: rejected
        self.session.end_call()

        names = [r["name"] for r in self.records]
        self.assertIn("call.initiate", names)
        self.assertIn("thought.submit", names)
        self.assertIn("message.text", names)
        self.assertIn("voice.channel", names)
        thought = next(r for r in self.records
                       if r["name"] == "thought.submit")
        self.assertEqual(thought["attributes"]["outcome"], "queued")
        self.assertEqual(thought["attributes"]["source"], "typed")
        self.assertIn("length_bucket", thought["attributes"])
        self.assert_no_secrets()

    def test_span_records_duration_and_error_outcome(self):
        with self.telemetry.span("voice.synthesis",
                                 mode="cloned_voice"):
            pass
        with self.assertRaises(RuntimeError):
            with self.telemetry.span("voice.synthesis"):
                raise RuntimeError("blad")
        self.assertEqual(self.records[0]["attributes"]["outcome"],
                         "ok")
        self.assertIsNotNone(self.records[0]["duration_ms"])
        self.assertEqual(self.records[1]["attributes"]["outcome"],
                         "error")
        self.assert_no_secrets()


@unittest.skipUnless(
    __import__("importlib").util.find_spec("opentelemetry"),
    "brak pakietów OpenTelemetry (requirements-telemetry.txt)")
class RealSdkTests(unittest.TestCase):
    def test_real_spans_via_in_memory_exporter(self):
        from opentelemetry.sdk.trace.export.in_memory_span_exporter \
            import InMemorySpanExporter
        exporter = InMemorySpanExporter()
        telemetry = Telemetry(enabled=True, span_exporter=exporter)
        self.assertTrue(telemetry.available)
        telemetry.record("thought.submit", "queued", source="typed",
                         text=SECRET_THOUGHT, contact="Bakita")
        spans = exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].name, "thought.submit")
        self.assertEqual(dict(spans[0].attributes),
                         {"outcome": "queued", "source": "typed"})
        telemetry.shutdown()


if __name__ == "__main__":
    unittest.main()
