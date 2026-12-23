"""Testy bramki zgody nadawcy (sender_consent.py) i lokalnego roota.

Zasada: żadna transmisja wychodząca bez zgody właściciela
lokalnego systemu. Jawna komenda = zgoda na tę jedną transmisję
(token związany z treścią i odbiorcą). Automatyczne/w tle wymaga
zgoda wlacz, domyślnie wyłączone; zgoda wylacz czyści kolejkę
myśli i zatrzymuje wysyłki, bez cichego wznowienia. Każdy
użytkownik jest u siebie tym "Armanim": root tylko lokalnie.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    AddressBook, CallState, Communicator, ParsedCommand, Relation,
    UserProfile, parse_thought_command,
)
from gui import GuiBackend  # noqa: E402
from mindshare_dispatch import DispatchConsole  # noqa: E402
from offline_heartbeat import (  # noqa: E402
    DirectLink, Position, send_heartbeat_once,
)
from sender_consent import (  # noqa: E402
    CATEGORY_CALL_QUEUE, CATEGORY_LOCATION, CATEGORY_MINDSHARE,
    CATEGORY_PRESENCE, CATEGORY_RETRANSMISSION, CATEGORY_TELEMETRY,
    CATEGORY_THOUGHT_SOURCE, CATEGORY_XCAP, ConsentDenied,
    SenderConsentGate,
)
from telemetry import Telemetry, configure_telemetry, set_telemetry  # noqa: E402
from thought_voice import TypedThoughtSource  # noqa: E402
from xcap import (  # noqa: E402
    InMemoryXcapTransport, ResourceList, ResourceListEntry,
    XcapClient, XcapDisabledError,
)

PASS = "test-haslo-dlugie"


def book(self_id, self_name, self_mac, peer_id, peer_name, peer_mac,
         extra_users=()):
    users = [{
        "id": peer_id, "display_name": peer_name, "relation": "friend",
        "enabled": True, "address": "127.0.0.1", "port": 59991,
        "network_id": peer_mac,
    }]
    users.extend(extra_users)
    return AddressBook.from_dict({
        "admin_id": self_id,
        "self": {"id": self_id, "display_name": self_name,
                 "network_id": self_mac},
        "users": users,
    })


class GateUnitTests(unittest.TestCase):
    def test_automatic_blocked_by_default_enabled_by_consent(self):
        gate = SenderConsentGate()
        for category in (CATEGORY_RETRANSMISSION, CATEGORY_PRESENCE,
                         CATEGORY_TELEMETRY, CATEGORY_XCAP,
                         CATEGORY_LOCATION, CATEGORY_CALL_QUEUE,
                         CATEGORY_THOUGHT_SOURCE, CATEGORY_MINDSHARE):
            self.assertFalse(gate.allows_automatic(category))
            with self.assertRaises(ConsentDenied):
                gate.require_automatic(category)
        gate.enable_automatic()  # zgoda wlacz
        self.assertTrue(gate.allows_automatic(CATEGORY_RETRANSMISSION))
        gate.disable()           # zgoda wylacz
        self.assertFalse(gate.allows_automatic(CATEGORY_RETRANSMISSION))
        self.assertTrue(gate.explicitly_disabled)
        self.assertFalse(gate.allows_protocol_response())

    def test_explicit_token_only_what_was_commanded(self):
        gate = SenderConsentGate()
        token = gate.issue_explicit(
            "text", peer_id="bakita", payload="cześć")
        # Inna treść, inny odbiorca, inny rodzaj: blokada.
        self.assertFalse(gate.authorize_explicit(
            token, "text", peer_id="bakita", payload="inna treść",
            consume=False))
        self.assertFalse(gate.authorize_explicit(
            token, "text", peer_id="jan", payload="cześć",
            consume=False))
        self.assertFalse(gate.authorize_explicit(
            token, "message", peer_id="bakita", payload="cześć",
            consume=False))
        # Dokładnie to, co kazano: przechodzi raz, potem wygasa.
        self.assertTrue(gate.authorize_explicit(
            token, "text", peer_id="bakita", payload="cześć"))
        self.assertFalse(gate.authorize_explicit(
            token, "text", peer_id="bakita", payload="cześć"))

    def test_explicit_command_passes_while_automatic_off(self):
        gate = SenderConsentGate()
        gate.disable()
        token = gate.issue_explicit(
            "thought", peer_id="bakita", payload="myśl")
        self.assertTrue(gate.authorize_explicit(
            token, "thought", peer_id="bakita", payload="myśl"))
        self.assertFalse(gate.allows_automatic(CATEGORY_PRESENCE))

    def test_disable_revokes_tokens_and_runs_cleanup_no_resume(self):
        gate = SenderConsentGate(automatic_enabled=True)
        cleaned = []
        gate.on_disable(lambda: cleaned.append(True))
        token = gate.issue_explicit(
            "thought", peer_id="bakita", payload="w kolejce")
        gate.disable()
        self.assertEqual(cleaned, [True])
        self.assertFalse(gate.authorize_explicit(
            token, "thought", peer_id="bakita", payload="w kolejce",
            consume=False))
        # Ponowne włączenie nie odtwarza tokenu ani kolejki.
        gate.enable_automatic()
        self.assertFalse(gate.authorize_explicit(
            token, "thought", peer_id="bakita", payload="w kolejce",
            consume=False))
        self.assertEqual(cleaned, [True])

    def test_parser_zgoda_i_transmisja(self):
        users = []
        self.assertEqual(parse_thought_command("zgoda wlacz", users),
                         ParsedCommand("sender_consent",
                                       argument="on"))
        self.assertEqual(parse_thought_command("zgoda wyłącz", users),
                         ParsedCommand("sender_consent",
                                       argument="off"))
        self.assertEqual(
            parse_thought_command("transmisja wylacz", users),
            ParsedCommand("sender_consent", argument="off"))
        self.assertEqual(parse_thought_command("zgoda status", users),
                         ParsedCommand("sender_consent",
                                       argument="status"))
        self.assertIsNone(parse_thought_command("zgoda moze", users))


class SessionConsentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.a = Communicator(
            address_book=book(
                "armani", "Armani", "02:00:00:00:00:01",
                "bakita", "Bakita", "02:00:00:00:00:02",
                extra_users=[{
                    "id": "jan", "display_name": "Jan",
                    "relation": "friend", "address": "127.0.0.1",
                    "port": 59992, "network_id": "02:00:00:00:00:03",
                }]),
            peer_user_id="bakita", listen_port=0, passphrase=PASS,
            voice_announcement=False, voice_samples_dir=self.tmp.name)
        self.b = Communicator(
            address_book=book("bakita", "Bakita", "02:00:00:00:00:02",
                              "armani", "Armani", "02:00:00:00:00:01"),
            peer_user_id="armani", listen_port=0, passphrase=PASS,
            voice_announcement=False, voice_samples_dir=self.tmp.name)
        self.packets_to_b = []
        self.a._send_packet = lambda packet: (
            self.packets_to_b.append(packet),
            self.b._handle_datagram(packet, ("127.0.0.1", 5005)))
        self.b._send_packet = lambda packet: self.a._handle_datagram(
            packet, ("127.0.0.1", 5006))

    def tearDown(self):
        for session in (self.a, self.b):
            session.stop_event.set()
            session.sock.close()
        self.tmp.cleanup()
        set_telemetry(Telemetry())

    def test_explicit_message_only_commanded_text(self):
        # Jawna wiadomosc przechodzi mimo wyłączonego tła i niesie
        # dokładnie nakazany tekst do wybranego znajomego.
        entry = self.a.send_chat_message("tylko to")
        self.assertEqual(entry["text"], "tylko to")
        self.assertEqual([m["text"] for m in self.b.chat_history()],
                         ["tylko to"])
        self.assertFalse(self.a.sender_consent.automatic_enabled)

    def test_retransmission_blocked_until_zgoda_wlacz(self):
        self.a.initiate_call()  # jawne zaproszenie: jedno wychodzi
        sent = len(self.packets_to_b)
        self.assertGreaterEqual(sent, 1)
        # Ponowna wysyłka w tle bez zgody: zablokowana.
        self.a._maybe_retransmit_invite(now=100.0, last_invite=0.0)
        self.assertEqual(len(self.packets_to_b), sent)
        self.a.set_sender_consent(True)
        self.a._maybe_retransmit_invite(now=103.0, last_invite=100.0)
        self.assertEqual(len(self.packets_to_b), sent + 1)
        self.a.set_sender_consent(False)
        self.a._maybe_retransmit_invite(now=106.0, last_invite=103.0)
        self.assertEqual(len(self.packets_to_b), sent + 1)

    def test_disable_clears_thought_queue_no_silent_resume(self):
        delivery = self.a.send_thought("myśl w kolejce")
        self.assertEqual(delivery.status, "queued")
        self.assertEqual(self.a.thought_pipeline.pending, 1)
        self.a.set_sender_consent(False)  # zgoda wylacz
        self.assertEqual(self.a.thought_pipeline.pending, 0)
        # Akceptacja odbiorcy po wyłączeniu nie wysyła myśli,
        # a ponowne zgoda wlacz jej nie odsyła.
        self.b.accept_call()
        self.a.set_sender_consent(True)
        self.assertEqual(self.b.chat_history(), [])
        self.assertEqual(self.a.thought_pipeline.pending, 0)

    def test_call_queue_advance_requires_consent(self):
        self.a.call_queue = ["jan"]
        self.a._advance_call_queue()
        self.assertEqual(self.a.call_queue, [])
        self.assertIs(self.a.call.state, CallState.IDLE)
        self.assertEqual(self.a.peer_user.id, "bakita")
        self.a.set_sender_consent(True)
        self.a.call_queue = ["jan"]
        self.a._advance_call_queue()
        self.assertEqual(self.a.peer_user.id, "jan")
        self.assertIs(self.a.call.state, CallState.CALLING)

    def test_ptt_explicit_token_and_disable_stops_frames(self):
        self.a.initiate_call()
        self.b.accept_call()
        self.assertTrue(self.a.call.audio_allowed)
        # Bez jawnego PTT ramka mikrofonu nie wychodzi.
        self.assertFalse(self.a.enqueue_mic_frame(b"\x01\x00" * 320))
        self.a.set_ptt_transmitting(True)
        self.assertTrue(self.a.enqueue_mic_frame(b"\x01\x00" * 320))
        sent = len(self.packets_to_b)
        self.assertTrue(self.a._send_next_audio_frame(timeout=0.01))
        self.assertEqual(len(self.packets_to_b), sent + 1)
        # zgoda wylacz: nadawanie gaśnie, kolejka wysyłki pusta.
        self.assertTrue(self.a.enqueue_mic_frame(b"\x02\x00" * 320))
        self.a.set_sender_consent(False)
        self.assertFalse(self.a.transmitting.is_set())
        self.assertTrue(self.a._send_queue.empty())
        self.assertFalse(self.a._send_next_audio_frame(timeout=0.01))
        self.assertEqual(len(self.packets_to_b), sent + 1)

    def test_protocol_ack_blocked_after_zgoda_wylacz(self):
        self.b.set_sender_consent(False)
        self.a.send_chat_message("bez potwierdzenia")
        # Wiadomość doszła, ale text_ack po zgoda wylacz nie wyszedł.
        self.assertEqual(len(self.b.chat_history()), 1)
        self.assertEqual(self.a.chat_history()[0]["status"], "wyslana")

    def test_thought_source_automatic_requires_consent(self):
        source = TypedThoughtSource()
        source.submit("myśl ze źródła")
        with self.assertRaises(ConsentDenied):
            self.a.poll_thought_source(source, automatic=True)
        # Źródło nie zostało odpytywane: myśl nie ginie.
        self.assertEqual(len(source), 1)
        self.a.set_sender_consent(True)
        delivery = self.a.poll_thought_source(source, automatic=True)
        self.assertEqual(delivery.status, "queued")

    def test_redis_presence_stops_after_disable(self):
        class FakeRedis:
            def __init__(self):
                self.heartbeats = 0
                self.invites = []

            def heartbeat(self):
                self.heartbeats += 1

            def is_online(self, user_id):
                return False

            def send_invite(self, to_user, call_id):
                self.invites.append((to_user, call_id))

            def pending_invites(self):
                return []

            def ack_invite(self, entry_id):
                pass

        fake = FakeRedis()
        session = Communicator(
            address_book=book("jan", "Jan", "02:00:00:00:00:03",
                              "bakita", "Bakita", "02:00:00:00:00:02"),
            peer_user_id="bakita", listen_port=0, passphrase=PASS,
            voice_announcement=False, redis_signaling=fake)
        try:
            # Konfiguracja Redis = świadome włączenie prezencji.
            self.assertTrue(session._redis_heartbeat())
            self.assertEqual(fake.heartbeats, 1)
            session.set_sender_consent(False)
            self.assertFalse(session._redis_heartbeat())
            self.assertEqual(fake.heartbeats, 1)
            session.set_sender_consent(True)
            self.assertTrue(session._redis_heartbeat())
            self.assertEqual(fake.heartbeats, 2)
        finally:
            session.stop_event.set()
            session.sock.close()


class GuiConsentTests(unittest.TestCase):
    def setUp(self):
        self.backend = GuiBackend(
            book("armani", "Armani", "02:00:00:00:00:01",
                 "bakita", "Bakita", "02:00:00:00:00:02"),
            passphrase=PASS, listen_port=0)

    def tearDown(self):
        if self.backend.session is not None:
            self.backend.session.stop_event.set()
            self.backend.session.sock.close()

    def test_gui_zgoda_command_and_button_state(self):
        # Komenda działa też przed utworzeniem sesji.
        self.assertIn("wyłączone", self.backend.command("zgoda status"))
        self.assertIn("WŁĄCZONE", self.backend.command("zgoda wlacz"))
        self.assertTrue(
            self.backend.state()["sender_consent"]["automatic_enabled"])
        self.assertIn("WYŁĄCZONE",
                      self.backend.action("consent_toggle"))
        self.assertTrue(
            self.backend.state()["sender_consent"]["explicitly_disabled"])
        self.assertIn("WŁĄCZONE",
                      self.backend.command("transmisja wlacz"))

    def test_gui_disable_clears_queued_thought(self):
        self.backend.send_message("cześć", "bakita")
        self.assertIn("kolejce",
                      self.backend.command("mysl myśl z GUI"))
        self.assertEqual(
            self.backend.state()["voice_delivery"]["thoughts_queued"], 1)
        self.backend.command("zgoda wylacz")
        self.assertEqual(
            self.backend.state()["voice_delivery"]["thoughts_queued"], 0)


class TelemetryXcapConsentTests(unittest.TestCase):
    def tearDown(self):
        set_telemetry(Telemetry())

    def test_telemetry_without_enable_sends_nothing(self):
        records = []
        telemetry = Telemetry(enabled=False, sink=records.append)
        telemetry.record("call.initiate", "ringing")
        self.assertEqual(records, [])
        # Sam endpoint bez włączenia też nic nie wysyła.
        telemetry = configure_telemetry(
            environ={"COMMUNICATOR_TELEMETRY_ENDPOINT":
                     "http://127.0.0.1:4318"},
            sink=records.append)
        self.assertFalse(telemetry.enabled)
        telemetry.record("call.initiate", "ringing")
        self.assertEqual(records, [])

    def test_telemetry_gate_disable_blocks_enable_resumes(self):
        records = []
        gate = SenderConsentGate()
        telemetry = Telemetry(enabled=True, sink=records.append,
                              sender_consent=gate)
        # Bramka bez włączonej kategorii: nic nie wychodzi.
        telemetry.record("call.initiate", "ringing")
        self.assertEqual(records, [])
        gate.enable_category(CATEGORY_TELEMETRY)
        telemetry.record("call.initiate", "ringing")
        self.assertEqual(len(records), 1)
        gate.disable()
        telemetry.record("call.end", "ended")
        self.assertEqual(len(records), 1)
        gate.enable_automatic()
        telemetry.record("call.end", "ended")
        self.assertEqual(len(records), 2)

    def test_xcap_without_enable_sends_nothing(self):
        transport = InMemoryXcapTransport()
        client = XcapClient(transport=transport, environ={})
        with self.assertRaises(XcapDisabledError):
            client.put_resource_lists([])
        self.assertEqual(transport.calls, [])

    def test_xcap_gate_blocks_until_category_enabled(self):
        transport = InMemoryXcapTransport()
        gate = SenderConsentGate()
        client = XcapClient(
            base_url="https://xcap.example.org/xcap-root",
            user="jan@example.org", transport=transport, environ={},
            sender_consent=gate)
        lists = [ResourceList("friends", (ResourceListEntry(
            "sip:bakita@example.org", "Bakita"),))]
        with self.assertRaises(XcapDisabledError):
            client.put_resource_lists(lists)
        self.assertEqual(transport.calls, [])
        gate.enable_category(CATEGORY_XCAP)
        client.put_resource_lists(lists)
        self.assertEqual(len(transport.calls), 1)
        gate.disable()
        with self.assertRaises(XcapDisabledError):
            client.get_resource_lists()
        self.assertEqual(len(transport.calls), 1)


class LocationMindshareConsentTests(unittest.TestCase):
    def setUp(self):
        self.book = book("armani", "Armani", "02:00:00:00:00:01",
                         "bakita", "Bakita", "02:00:00:00:00:02")
        self.sent = []
        self.link = DirectLink(send_bytes=self.sent.append)
        self.position = Position(53.0, 19.0)

    def test_location_heartbeat_gate_default_blocked(self):
        gate = SenderConsentGate()
        with self.assertRaises(ConsentDenied):
            send_heartbeat_once(self.book, "bakita", self.position,
                                self.link, consent=gate)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.link.attempts, 0)
        gate.enable_category(CATEGORY_LOCATION)
        send_heartbeat_once(self.book, "bakita", self.position,
                            self.link, consent=gate)
        self.assertEqual(len(self.sent), 1)
        gate.disable()
        with self.assertRaises(ConsentDenied):
            send_heartbeat_once(self.book, "bakita", self.position,
                                self.link, consent=gate)
        self.assertEqual(len(self.sent), 1)

    def test_location_heartbeat_explicit_token_exact_position(self):
        gate = SenderConsentGate()
        token = gate.issue_explicit(
            "location", peer_id="bakita",
            payload=(self.position.lat, self.position.lon))
        send_heartbeat_once(self.book, "bakita", self.position,
                            self.link, consent=gate,
                            consent_token=token)
        self.assertEqual(len(self.sent), 1)
        # Ten sam token drugi raz / inna pozycja: blokada.
        with self.assertRaises(ConsentDenied):
            send_heartbeat_once(self.book, "bakita", self.position,
                                self.link, consent=gate,
                                consent_token=token)
        other = gate.issue_explicit(
            "location", peer_id="bakita", payload=(0.0, 0.0))
        with self.assertRaises(ConsentDenied):
            send_heartbeat_once(self.book, "bakita", self.position,
                                self.link, consent=gate,
                                consent_token=other)
        self.assertEqual(len(self.sent), 1)

    def test_mindshare_dispatch_gate(self):
        gate = SenderConsentGate()
        console = DispatchConsole(
            is_friend=lambda uid: uid in ("bakita", "jan"),
            sender_consent=gate)
        console.add_channel("glowny", members=("bakita",))
        console.add_channel("zapas", members=("jan",))
        console.select("glowny")
        console.cross_patch("glowny", "zapas")
        self.assertEqual(console.ptt_targets(), [])
        self.assertEqual(console.route_audio("glowny"), [])
        gate.enable_category(CATEGORY_MINDSHARE)
        self.assertEqual(console.ptt_targets(), ["bakita"])
        self.assertEqual(console.route_audio("glowny"),
                         ["glowny", "zapas"])
        gate.disable()
        self.assertEqual(console.ptt_targets(), [])


class LocalOwnerRootTests(unittest.TestCase):
    def test_every_local_owner_is_root_only_at_home(self):
        for self_id, mac in (("armani", "02:00:00:00:00:01"),
                             ("jan", "02:00:00:00:00:03"),
                             ("zofia", "02:00:00:00:00:07")):
            owner_book = AddressBook.from_dict({
                "self": {"id": self_id, "display_name": self_id,
                         "network_id": mac},
                "users": []})
            self.assertTrue(owner_book.self_user.has_root_permissions)
            self.assertEqual(owner_book.admin_id, self_id)
            with self.assertRaises(PermissionError):
                owner_book.set_admin("ktos-inny")

    def test_foreign_root_entry_gives_no_power(self):
        foreign = UserProfile(
            id="armani", display_name="Armani",
            relation=Relation.FRIEND,
            permissions=("ROOT_PERMISSION", "WRITE_EXTERNAL_STORAGE"))
        # Nawet wpis o id armani w cudzej książce nie jest rootem.
        self.assertFalse(foreign.has_root_permissions)
        with self.assertRaises(ValueError):
            AddressBook.from_dict({
                "self": {"id": "jan", "display_name": "Jan",
                         "network_id": "02:00:00:00:00:03"},
                "users": [{
                    "id": "armani", "relation": "friend",
                    "network_id": "02:00:00:00:00:01",
                    "permissions": ["ROOT_PERMISSION",
                                    "WRITE_EXTERNAL_STORAGE"]}],
            })


if __name__ == "__main__":
    unittest.main()
