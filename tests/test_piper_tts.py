"""Testy backendu Piper (piper_tts.py): model SKLONOWANEGO
głosu nadawcy, synteza lokalna offline.

Bez sieci, bez prawdziwej binarki i bez prawdziwego modelu:
fałszywa binarka (skrypt) udaje piper i zapisuje WAV, a plik
modelu .onnx jest atrapą. Sprawdzane: brak binarki/modelu =
brak backendu, kolejność auto stawia Piper-klon przed Fish
Audio, błąd/timeout = fallback, treść nie trafia do
telemetrii, model nie trafia do zipa ani gita (.gitignore).
"""

import os
import sys
import tempfile
import time
import unittest
import wave
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import AddressBook, Communicator  # noqa: E402
from piper_tts import PiperError, PiperTTS, wav_to_pcm16  # noqa: E402
from telemetry import Telemetry  # noqa: E402
from voice_clone import enroll_default_voice_once  # noqa: E402

PASS = "test-haslo-dlugie"
ROOT = Path(__file__).resolve().parents[1]

FAKE_PIPER = '''#!/usr/bin/env python3
import os, sys, wave
args = sys.argv[1:]
output = args[args.index("-f") + 1]
text = sys.stdin.read()
log = os.environ.get("FAKE_PIPER_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(text + "\\n")
if os.environ.get("FAKE_PIPER_FAIL"):
    sys.stderr.write("fałszywy błąd pipera")
    sys.exit(3)
if os.environ.get("FAKE_PIPER_SLEEP"):
    import time; time.sleep(5)
with wave.open(output, "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(22050)
    handle.writeframes(b"\\x00\\x10" * 22050)  # 1 s, 22050 Hz
'''


def book(self_id, self_name, self_mac, peer_id, peer_name, peer_mac):
    return AddressBook.from_dict({
        "admin_id": self_id,
        "self": {"id": self_id, "display_name": self_name,
                 "network_id": self_mac},
        "users": [{"id": peer_id, "display_name": peer_name,
                   "relation": "friend", "enabled": True,
                   "address": "127.0.0.1", "port": 59991,
                   "network_id": peer_mac}],
    })


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class FakeFish:
    def __init__(self, available=True):
        self.available = available
        self.calls = []

    def synthesize_pcm16(self, text, voice, sample_rate=16_000):
        self.calls.append((text, voice.user_id))
        return b"\x00\x00" * 320


class PiperBackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.binary = self.dir / "piper"
        self.binary.write_text(FAKE_PIPER, encoding="utf-8")
        self.binary.chmod(0o755)
        # Atrapa prywatnego modelu sklonowanego głosu.
        self.model = self.dir / "armani-klon.onnx"
        self.model.write_bytes(b"fake-onnx-model")
        Path(str(self.model) + ".json").write_text(
            "{}", encoding="utf-8")
        self.log = self.dir / "piper.log"
        os.environ["FAKE_PIPER_LOG"] = str(self.log)

    def tearDown(self):
        for name in ("FAKE_PIPER_LOG", "FAKE_PIPER_FAIL",
                     "FAKE_PIPER_SLEEP"):
            os.environ.pop(name, None)
        self.tmp.cleanup()

    def backend(self, **kwargs):
        return PiperTTS(binary=self.binary, model=self.model,
                        **kwargs)

    def test_available_and_synthesizes_wav_and_pcm(self):
        backend = self.backend()
        self.assertTrue(backend.available)
        self.assertIsNone(backend.reason)
        wav = backend.synthesize_wav("cześć, tu Armani")
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn("cześć, tu Armani",
                      self.log.read_text(encoding="utf-8"))
        pcm = backend.synthesize_pcm16("cześć", sample_rate=16_000)
        # 1 s przy 22050 Hz -> ok. 16000 próbek PCM16 po resamplu.
        self.assertAlmostEqual(len(pcm) // 2, 16_000, delta=2)

    def test_missing_binary_model_or_config_is_unavailable(self):
        no_binary = PiperTTS(binary=self.dir / "nie-ma-pipera",
                             model=self.model, backend="piper")
        self.assertFalse(no_binary.available)
        self.assertIn("binarki", no_binary.reason)
        with self.assertRaises(PiperError):
            no_binary.synthesize_wav("cześć")

        no_model = PiperTTS.from_env({})
        self.assertFalse(no_model.available)
        self.assertIn("COMMUNICATOR_PIPER_MODEL", no_model.reason)

        missing_file = PiperTTS(binary=self.binary,
                                model=self.dir / "brak.onnx")
        self.assertFalse(missing_file.available)

        bare_model = self.dir / "bez-konfigu.onnx"
        bare_model.write_bytes(b"x")
        no_config = PiperTTS(binary=self.binary, model=bare_model)
        self.assertFalse(no_config.available)
        self.assertIn(".onnx.json", no_config.reason)

    def test_env_configuration_and_cli_override(self):
        backend = PiperTTS.from_env({
            "COMMUNICATOR_PIPER_BIN": str(self.binary),
            "COMMUNICATOR_PIPER_MODEL": str(self.model)})
        self.assertTrue(backend.available)
        overridden = PiperTTS.from_env(
            {"COMMUNICATOR_PIPER_MODEL": "/nie/ma.onnx"},
            binary=str(self.binary), model=str(self.model))
        self.assertTrue(overridden.available)

    def test_failure_timeout_and_validation(self):
        backend = self.backend(timeout=0.3)
        with self.assertRaises(PiperError):
            backend.synthesize_wav("   ")
        with self.assertRaises(PiperError):
            backend.synthesize_wav("x" * 1001)
        os.environ["FAKE_PIPER_FAIL"] = "1"
        with self.assertRaises(PiperError):
            backend.synthesize_wav("cześć")
        del os.environ["FAKE_PIPER_FAIL"]
        os.environ["FAKE_PIPER_SLEEP"] = "1"
        with self.assertRaises(PiperError) as ctx:
            backend.synthesize_wav("cześć")
        self.assertIn("timeout", str(ctx.exception))

    def test_wav_to_pcm16_stereo_and_bad_wav(self):
        import io
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(2)
            handle.setsampwidth(2)
            handle.setframerate(16_000)
            handle.writeframes(b"\x00\x10\x00\x10" * 1600)
        pcm = wav_to_pcm16(buffer.getvalue(), sample_rate=16_000)
        self.assertEqual(len(pcm), 1600 * 2)
        with self.assertRaises(PiperError):
            wav_to_pcm16(b"to nie jest wav")

    def test_model_is_gitignored_and_not_in_zip(self):
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("*.onnx", gitignore)
        self.assertIn("voice_models/", gitignore)
        zip_path = ROOT.parent / "your_files" / "komunikator-repo.zip"
        if zip_path.exists():
            with zipfile.ZipFile(zip_path) as archive:
                names = archive.namelist()
            self.assertFalse(
                [n for n in names if n.endswith(".onnx")
                 or n.endswith(".onnx.json")],
                "model głosu nie może trafić do zipa")


class PiperSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.binary = self.dir / "piper"
        self.binary.write_text(FAKE_PIPER, encoding="utf-8")
        self.binary.chmod(0o755)
        self.model = self.dir / "armani-klon.onnx"
        self.model.write_bytes(b"fake-onnx-model")
        Path(str(self.model) + ".json").write_text(
            "{}", encoding="utf-8")
        self.log = self.dir / "piper.log"
        os.environ["FAKE_PIPER_LOG"] = str(self.log)
        self.records = []
        self.a = Communicator(
            address_book=book("armani", "Armani", "02:00:00:00:00:01",
                              "bakita", "Bakita",
                              "02:00:00:00:00:02"),
            peer_user_id="bakita", listen_port=0, passphrase=PASS,
            voice_announcement=False,
            voice_samples_dir=self.tmp.name,
            piper_tts=PiperTTS(binary=self.binary,
                               model=self.model),
            telemetry=Telemetry(enabled=True,
                                sink=self.records.append))
        self.b = Communicator(
            address_book=book("bakita", "Bakita", "02:00:00:00:00:02",
                              "armani", "Armani",
                              "02:00:00:00:00:01"),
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
        self.a.fish_voice = FakeFish()

    def tearDown(self):
        for session in (self.a, self.b):
            session.stop_event.set()
            session.sock.close()
        os.environ.pop("FAKE_PIPER_LOG", None)
        os.environ.pop("FAKE_PIPER_FAIL", None)
        self.tmp.cleanup()

    def enroll(self):
        sample = self.dir / "probka.wav"
        with wave.open(str(sample), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16_000)
            handle.writeframes(b"\x00\x00" * 16_000)
        enroll_default_voice_once(
            self.tmp.name, user_id="armani", display_name="Armani",
            sample_path=sample, transcript="próbka testowa")

    def connect(self):
        self.a.initiate_call()
        self.b.accept_call()
        self.assertTrue(self.a.call.audio_allowed)

    def message_controls(self):
        return [kwargs for args, kwargs in self.controls_to_b
                if args and args[0] == "message"]

    def test_auto_puts_piper_clone_before_fish(self):
        self.enroll()          # Fish też mógłby mówić...
        self.connect()
        delivery = self.a.send_thought("sekretna myśl testowa")
        # ...ale auto wybiera lokalny Piper-klon jako pierwszy.
        self.assertEqual((delivery.status, delivery.mode),
                         ("sent", "piper_cloned_voice"))
        self.assertEqual(self.a.fish_voice.calls, [])
        self.assertTrue(wait_for(
            lambda: self.log.exists()
            and "sekretna myśl testowa"
            in self.log.read_text(encoding="utf-8")))
        self.assertTrue(wait_for(
            lambda: not self.a._send_queue.empty()))
        self.assertEqual(self.message_controls()[0].get("voice"),
                         "piper")
        # Telemetria widzi tryb, ale nigdy treści myśli.
        modes = [r["attributes"].get("mode") for r in self.records]
        self.assertIn("piper_cloned_voice", modes)
        self.assertNotIn("sekretna", str(self.records))

    def test_thought_queues_until_acceptance_with_piper(self):
        delivery = self.a.send_thought("myśl w kolejce")
        self.assertEqual(delivery.status, "queued")
        self.assertFalse(self.log.exists())
        self.b.accept_call()
        self.assertTrue(wait_for(
            lambda: self.log.exists()
            and "myśl w kolejce"
            in self.log.read_text(encoding="utf-8")))

    def test_missing_model_falls_back_to_fish_then_system(self):
        self.enroll()
        self.a.piper_tts = PiperTTS.from_env({})
        self.connect()
        delivery = self.a.send_thought("myśl przez Fish")
        self.assertEqual(delivery.mode, "cloned_voice")
        self.assertTrue(wait_for(
            lambda: len(self.a.fish_voice.calls) == 1))
        # Bez modelu i bez klucza Fish: tekst + TTS systemowy.
        self.a.fish_voice = FakeFish(available=False)
        delivery = self.a.send_thought("myśl tekstowa")
        self.assertEqual(delivery.mode, "system_tts")
        self.assertIsNone(self.message_controls()[-1].get("voice"))

    def test_tts_choice_piper_and_system(self):
        self.enroll()
        self.connect()
        self.a.tts_choice = "system"
        self.assertEqual(self.a.send_thought("tylko system").mode,
                         "system_tts")
        self.assertFalse(self.log.exists())
        # --tts piper: bez chmury, nawet gdy Fish jest gotowy.
        self.a.tts_choice = "piper"
        self.assertEqual(self.a.send_thought("tylko piper").mode,
                         "piper_cloned_voice")
        self.assertEqual(self.a.fish_voice.calls, [])
        # --tts piper bez modelu: system, Fish dalej pominięty.
        self.a.piper_tts = PiperTTS.from_env({})
        self.assertEqual(self.a.send_thought("piper brak").mode,
                         "system_tts")
        self.assertEqual(self.a.fish_voice.calls, [])

    def test_piper_failure_falls_back_to_text(self):
        os.environ["FAKE_PIPER_FAIL"] = "1"
        self.connect()
        delivery = self.a.send_thought("myśl awaryjna pipera")
        self.assertEqual(delivery.mode, "piper_cloned_voice")
        # Po błędzie Pipera leci drugi pakiet: sam tekst.
        self.assertTrue(wait_for(
            lambda: len(self.message_controls()) == 2))
        self.assertIsNone(self.message_controls()[1].get("voice"))


if __name__ == "__main__":
    unittest.main()
