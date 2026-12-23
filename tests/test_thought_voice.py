"""Testy przepływu myśli (thought_voice) i kanału głosu odbiorcy
(voice_delivery): bez sieci, bez prawdziwego Fish Audio i bez
prawdziwego backendu V2K — fałszywe źródło, fałszywy syntezator
i fałszywy backend."""

import dataclasses
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    AddressBook, Communicator, ParsedCommand, parse_thought_command,
)
from thought_voice import (  # noqa: E402
    ExternalThoughtSource, FileThoughtSource, ThoughtVoicePipeline,
    TypedThoughtSource, validate_thought_text,
)
from voice_clone import enroll_default_voice_once  # noqa: E402
from voice_delivery import (  # noqa: E402
    HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
)
from gui import GuiBackend  # noqa: E402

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
        time.sleep(0.02)
    return predicate()


class FakeSynthesizer:
    """Fałszywy Fish Audio: liczy syntezy, zwraca ciszę PCM."""

    def __init__(self, available=True, fail=False):
        self.available = available
        self.fail = fail
        self.calls = []

    def synthesize_pcm16(self, text, voice, sample_rate=16_000):
        self.calls.append((text, voice.user_id))
        if self.fail:
            raise ValueError("fałszywy błąd syntezy")
        return b"\x00\x00" * 320  # jedna ramka 20 ms


def enroll_voice(store_dir, user_id="armani", name="Armani"):
    sample = Path(store_dir) / "probka.wav"
    with wave.open(str(sample), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16_000)
        handle.writeframes(b"\x00\x00" * 16_000)
    return enroll_default_voice_once(
        store_dir, user_id=user_id, display_name=name,
        sample_path=sample, transcript="próbka testowa")


class ThoughtSourceTests(unittest.TestCase):
    def test_typed_source_order_and_validation(self):
        source = TypedThoughtSource()
        source.submit(" pierwsza myśl ")
        source.submit("druga myśl")
        self.assertEqual(source.poll(), "pierwsza myśl")
        self.assertEqual(source.poll(), "druga myśl")
        self.assertIsNone(source.poll())
        with self.assertRaises(ValueError):
            source.submit("   ")

    def test_file_source_reads_appended_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mysli.txt"
            path.write_text("myśl z pliku\n\n", encoding="utf-8")
            source = FileThoughtSource(path)
            self.assertEqual(source.poll(), "myśl z pliku")
            self.assertIsNone(source.poll())
            with path.open("a", encoding="utf-8") as handle:
                handle.write("dopisana myśl\n")
            self.assertEqual(source.poll(), "dopisana myśl")

    def test_external_source_without_backend_is_honest(self):
        source = ExternalThoughtSource()
        self.assertFalse(source.available)
        with self.assertRaises(RuntimeError):
            source.poll()
        fake = ExternalThoughtSource(callback=lambda: "myśl z BCI")
        self.assertTrue(fake.available)
        self.assertEqual(fake.poll(), "myśl z BCI")

    def test_validate_empty_and_too_long(self):
        with self.assertRaises(ValueError):
            validate_thought_text("  ")
        with self.assertRaises(ValueError):
            validate_thought_text("x" * 1001)
        self.assertEqual(validate_thought_text(" ok "), "ok")


class ThoughtPipelineTests(unittest.TestCase):
    def test_no_delivery_before_acceptance_then_flush(self):
        delivered = []
        pipeline = ThoughtVoicePipeline()
        result = pipeline.submit(
            "cześć", peer_id="bakita", can_connect=True,
            audio_allowed=False,
            deliver=lambda text: delivered.append(text)
            or "cloned_voice")
        self.assertEqual(result.status, "queued")
        self.assertEqual(delivered, [])
        # Flush przed akceptacją dalej nic nie wysyła.
        self.assertEqual(pipeline.flush(
            audio_allowed=False,
            deliver=lambda text: delivered.append(text)), [])
        self.assertEqual(delivered, [])
        sent = pipeline.flush(
            audio_allowed=True,
            deliver=lambda text: delivered.append(text)
            or "cloned_voice")
        self.assertEqual([d.status for d in sent], ["sent"])
        self.assertEqual(sent[0].mode, "cloned_voice")
        self.assertEqual(delivered, ["cześć"])

    def test_stranger_rejected_and_queue_limit_and_timeout(self):
        pipeline = ThoughtVoicePipeline(
            max_queue=1, queue_timeout_seconds=10.0,
            clock=lambda: self.now)
        self.now = 100.0
        with self.assertRaises(PermissionError):
            pipeline.submit("halo", peer_id="ewa", can_connect=False,
                            audio_allowed=True,
                            deliver=lambda text: "text")
        pipeline.submit("jedna", peer_id="bakita", can_connect=True,
                        audio_allowed=False,
                        deliver=lambda text: "text")
        with self.assertRaises(RuntimeError):
            pipeline.submit("druga", peer_id="bakita",
                            can_connect=True, audio_allowed=False,
                            deliver=lambda text: "text")
        self.now = 111.0
        expired = pipeline.flush(audio_allowed=True,
                                 deliver=lambda text: "text")
        self.assertEqual([d.status for d in expired], ["expired"])
        self.assertEqual(pipeline.pending, 0)


class VoiceDeliveryChannelTests(unittest.TestCase):
    def router(self, preferred="headphones", backend=None):
        self.heard = []
        return VoiceDeliveryRouter(
            headphones=HeadphoneChannel(sink=self.heard.append),
            v2k=V2KChannel(backend=backend), preferred=preferred)

    def test_default_headphones_and_gate_rules(self):
        router = self.router()
        self.assertEqual(router.preferred, "headphones")
        blocked = router.deliver_pcm(
            b"pcm", sender_id="bakita", can_connect=True,
            audio_allowed=False)
        self.assertEqual(blocked.status, "blocked")
        stranger = router.deliver_pcm(
            b"pcm", sender_id="ewa", can_connect=False,
            audio_allowed=True)
        self.assertEqual(stranger.status, "blocked")
        ok = router.deliver_pcm(
            b"pcm", sender_id="bakita", can_connect=True,
            audio_allowed=True)
        self.assertEqual((ok.status, ok.channel),
                         ("delivered", "headphones"))
        self.assertEqual(self.heard, [b"pcm"])

    def test_v2k_with_fake_backend_and_receiver_mute(self):
        received = []
        router = self.router(preferred="v2k",
                             backend=received.append)
        ok = router.deliver_pcm(
            b"glos", sender_id="bakita", can_connect=True,
            audio_allowed=True)
        self.assertEqual((ok.status, ok.channel),
                         ("delivered", "v2k"))
        self.assertEqual(received, [b"glos"])
        self.assertEqual(self.heard, [])
        # Odbiorca wyłącza kanał: blokada bez fallbacku na słuchawki.
        router.set_enabled("v2k", False)
        blocked = router.deliver_pcm(
            b"glos2", sender_id="bakita", can_connect=True,
            audio_allowed=True)
        self.assertEqual(blocked.status, "blocked")
        self.assertEqual(received, [b"glos"])
        self.assertEqual(self.heard, [])
        router.set_enabled("v2k", True)
        self.assertEqual(router.deliver_pcm(
            b"glos3", sender_id="bakita", can_connect=True,
            audio_allowed=True).status, "delivered")

    def test_v2k_without_backend_falls_back_to_headphones(self):
        router = self.router(preferred="v2k", backend=None)
        self.assertFalse(router.channel("v2k").available)
        result = router.deliver_pcm(
            b"glos", sender_id="bakita", can_connect=True,
            audio_allowed=True)
        self.assertEqual((result.status, result.channel),
                         ("fallback", "headphones"))
        self.assertEqual(self.heard, [b"glos"])

    def test_channel_selection_aliases(self):
        router = self.router()
        self.assertEqual(router.select("v2k"), "v2k")
        self.assertEqual(router.select("sluchawki"), "headphones")
        with self.assertRaises(ValueError):
            router.select("telepatia")


class ThoughtSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.a = Communicator(
            address_book=book("armani", "Armani", "02:00:00:00:00:01",
                              "bakita", "Bakita", "02:00:00:00:00:02"),
            peer_user_id="bakita", listen_port=0, passphrase=PASS,
            voice_announcement=False,
            voice_samples_dir=self.tmp.name)
        self.b = Communicator(
            address_book=book("bakita", "Bakita", "02:00:00:00:00:02",
                              "armani", "Armani", "02:00:00:00:00:01"),
            peer_user_id="armani", listen_port=0, passphrase=PASS,
            voice_announcement=False,
            voice_samples_dir=self.tmp.name)
        self.a._send_packet = lambda packet: self.b._handle_datagram(
            packet, ("127.0.0.1", 5005))
        self.b._send_packet = lambda packet: self.a._handle_datagram(
            packet, ("127.0.0.1", 5006))
        self.controls_to_b = []
        original = self.a._send_control

        def recording_send(*args, **kwargs):
            self.controls_to_b.append((args, kwargs))
            return original(*args, **kwargs)
        self.a._send_control = recording_send

    def tearDown(self):
        for session in (self.a, self.b):
            session.stop_event.set()
            session.sock.close()
        self.tmp.cleanup()

    def message_texts_to_b(self):
        return [kwargs.get("text") for args, kwargs
                in self.controls_to_b
                if args and args[0] == "message"]

    def test_thought_queues_rings_then_speaks_after_accept(self):
        enroll_voice(self.tmp.name)
        self.a.fish_voice = FakeSynthesizer()
        delivery = self.a.send_thought("cześć, tu Armani")
        # Myśl zainicjowała połączenie, ale nic jeszcze nie poszło:
        # brak audio i brak wiadomości przed akceptacją odbiorcy.
        self.assertEqual(delivery.status, "queued")
        self.assertTrue(self.b.call.should_ring)
        self.assertFalse(self.a.call.audio_allowed)
        self.assertEqual(self.message_texts_to_b(), [])
        self.assertEqual(self.a.fish_voice.calls, [])
        # Odbiorca odbiera -> kolejka wysyła głosem nadawcy.
        self.b.accept_call()
        self.assertTrue(self.a.call.audio_allowed)
        self.assertEqual(self.message_texts_to_b(),
                         ["cześć, tu Armani"])
        self.assertTrue(wait_for(
            lambda: self.a.fish_voice.calls
            == [("cześć, tu Armani", "armani")]))
        self.assertTrue(wait_for(
            lambda: not self.a._send_queue.empty()))

    def test_thought_fallback_without_voice_profile(self):
        # Brak próbki głosu: tekst + TTS systemowy u odbiorcy.
        self.a.fish_voice = FakeSynthesizer()
        self.a.send_thought("myśl bez profilu")
        self.b.accept_call()
        self.assertEqual(self.message_texts_to_b(),
                         ["myśl bez profilu"])
        voice_flags = [kwargs.get("voice") for args, kwargs
                       in self.controls_to_b
                       if args and args[0] == "message"]
        self.assertEqual(voice_flags, [None])
        self.assertEqual(self.a.fish_voice.calls, [])

    def test_thought_synthesis_failure_falls_back_to_text(self):
        enroll_voice(self.tmp.name)
        self.a.fish_voice = FakeSynthesizer(fail=True)
        self.a.initiate_call()
        self.b.accept_call()
        delivery = self.a.send_thought("myśl awaryjna")
        self.assertEqual((delivery.status, delivery.mode),
                         ("sent", "cloned_voice"))
        # Po błędzie syntezy leci drugi pakiet: sam tekst.
        self.assertTrue(wait_for(
            lambda: self.message_texts_to_b()
            == ["myśl awaryjna", "myśl awaryjna"]))

    def test_thought_rejected_for_disabled_friend_and_empty(self):
        with self.assertRaises(ValueError):
            self.a.send_thought("   ")
        with self.assertRaises(ValueError):
            self.a.send_thought("x" * 1001)
        self.a.address_book.users["bakita"] = dataclasses.replace(
            self.a.address_book.users["bakita"], enabled=False)
        with self.assertRaises(PermissionError):
            self.a.send_thought("halo")
        self.assertEqual(self.a.thought_pipeline.pending, 0)

    def test_thought_from_typed_and_file_sources(self):
        typed = TypedThoughtSource()
        typed.submit("myśl wpisana")
        delivery = self.a.poll_thought_source(typed)
        self.assertEqual(delivery.status, "queued")
        self.assertIsNone(self.a.poll_thought_source(typed))
        path = Path(self.tmp.name) / "mysli.txt"
        path.write_text("myśl z pliku\n", encoding="utf-8")
        delivery = self.a.poll_thought_source(FileThoughtSource(path))
        self.assertEqual(delivery.status, "queued")
        self.assertEqual(self.a.thought_pipeline.pending, 2)
        self.b.accept_call()
        self.assertEqual(self.message_texts_to_b(),
                         ["myśl wpisana", "myśl z pliku"])

    def test_reject_clears_queued_thoughts(self):
        self.a.send_thought("nie wysyłaj tego")
        self.assertEqual(self.a.thought_pipeline.pending, 1)
        self.b.reject_call()
        self.assertEqual(self.a.thought_pipeline.pending, 0)
        self.assertEqual(self.message_texts_to_b(), [])

    def test_parser_mysl_thought_and_kanal(self):
        users = self.a.address_book.users.values()
        self.assertEqual(parse_thought_command("mysl cześć", users),
                         ParsedCommand("thought", text="cześć"))
        self.assertEqual(
            parse_thought_command("myśl cześć", users).command,
            "thought")
        self.assertEqual(
            parse_thought_command("thought hello", users),
            ParsedCommand("thought", text="hello"))
        self.assertEqual(parse_thought_command("powiedz cześć", users),
                         ParsedCommand("say", text="cześć"))
        self.assertEqual(parse_thought_command("kanal v2k", users),
                         ParsedCommand("voice_channel",
                                       argument="v2k"))
        self.assertEqual(
            parse_thought_command("kanal wycisz", users),
            ParsedCommand("voice_channel", argument="mute"))

    def test_receiver_channel_switch_in_session(self):
        self.assertEqual(self.b.voice_router.preferred, "headphones")
        self.assertEqual(self.b.set_voice_channel("v2k"), "v2k")
        # Bez backendu V2K ramka wraca na słuchawki (kolejka play).
        result = self.b.voice_router.deliver_pcm(
            b"pcm", sender_id="armani", can_connect=True,
            audio_allowed=True)
        self.assertEqual(result.status, "fallback")
        self.assertEqual(self.b._play_queue.get_nowait(), b"pcm")
        # Wyciszenie przez odbiorcę blokuje dostarczenie.
        self.b.set_voice_channel_enabled(False)
        blocked = self.b.voice_router.deliver_pcm(
            b"pcm2", sender_id="armani", can_connect=True,
            audio_allowed=True)
        self.assertEqual(blocked.status, "blocked")
        self.assertTrue(self.b._play_queue.empty())


class GuiThoughtTests(unittest.TestCase):
    def setUp(self):
        self.backend = GuiBackend(
            book("armani", "Armani", "02:00:00:00:00:01",
                 "bakita", "Bakita", "02:00:00:00:00:02"),
            passphrase=PASS, listen_port=0)

    def tearDown(self):
        if self.backend.session is not None:
            self.backend.session.stop_event.set()
            self.backend.session.sock.close()

    def test_gui_mysl_and_kanal_commands(self):
        self.assertIn("Brak sesji",
                      self.backend.command("mysl cześć"))
        self.backend.send_message("cześć", "bakita")
        message = self.backend.command("mysl myśl z GUI")
        self.assertIn("kolejce", message)
        state = self.backend.state()
        self.assertEqual(state["voice_delivery"]["channel"],
                         "headphones")
        self.assertEqual(state["voice_delivery"]["thoughts_queued"], 1)
        self.assertIn("v2k", self.backend.command("kanal v2k"))
        self.assertIn("wyciszony",
                      self.backend.command("kanal wycisz"))
        self.assertFalse(
            self.backend.state()["voice_delivery"]["enabled"])


if __name__ == "__main__":
    unittest.main()
