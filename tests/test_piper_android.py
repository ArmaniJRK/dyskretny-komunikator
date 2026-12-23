"""Testy backendu binarnego Pipera pod Androida (sherpa-onnx).

Bez sieci i bez prawdziwej binarki: fałszywy
sherpa-onnx-offline-tts (skrypt) zapisuje WAV i loguje
argumenty, model .onnx jest atrapą z prawdziwą konfiguracją
.onnx.json. Sprawdzane: wykrycie backendu sherpa, wywołanie
z --vits-model/--vits-tokens/--vits-data-dir, przygotowanie
kopii modelu (metadane + tokens.txt), błąd = PiperError
(fallback u wywołującego), dry-run instalatora.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from piper_tts import (  # noqa: E402
    PiperError, PiperTTS, prepare_sherpa_model,
    stamp_sherpa_metadata)

ROOT = Path(__file__).resolve().parents[1]

FAKE_SHERPA = '''#!/usr/bin/env python3
import os, sys, wave
args = sys.argv[1:]
log = os.environ.get("FAKE_SHERPA_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write("\\n".join(args) + "\\n---\\n")
if os.environ.get("FAKE_SHERPA_FAIL"):
    sys.stderr.write("falszywy blad sherpa")
    sys.exit(4)
output = [a.split("=", 1)[1] for a in args
          if a.startswith("--output-filename=")][0]
with wave.open(output, "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(22050)
    handle.writeframes(b"\\x00\\x10" * 22050)
'''

CONFIG = {
    "audio": {"sample_rate": 22050},
    "espeak": {"voice": "pl"},
    "language": {"name_english": "Polish"},
    "num_speakers": 1,
    "phoneme_id_map": {"_": [0], "^": [1], "$": [2], "a": [3]},
}


class SherpaBackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.binary = self.dir / "bin" / "sherpa-onnx-offline-tts"
        self.binary.parent.mkdir(parents=True)
        self.binary.write_text(FAKE_SHERPA, encoding="utf-8")
        self.binary.chmod(0o755)
        self.model = self.dir / "armani-klon.onnx"
        self.model.write_bytes(b"fake-onnx-model")
        Path(str(self.model) + ".json").write_text(
            json.dumps(CONFIG), encoding="utf-8")
        self.data_dir = self.dir / "espeak-ng-data"
        self.data_dir.mkdir()
        self.log = self.dir / "sherpa.log"
        os.environ["FAKE_SHERPA_LOG"] = str(self.log)

    def tearDown(self):
        for name in ("FAKE_SHERPA_LOG", "FAKE_SHERPA_FAIL"):
            os.environ.pop(name, None)
        self.tmp.cleanup()

    def backend(self, **kwargs):
        prepared = prepare_sherpa_model(self.model)
        return PiperTTS(
            backend="sherpa", sherpa_binary=self.binary,
            model=prepared["model"], tokens=prepared["tokens"],
            data_dir=self.data_dir, **kwargs)

    def test_prepare_model_stamps_metadata_and_tokens(self):
        prepared = prepare_sherpa_model(self.model)
        stamped = Path(prepared["model"]).read_bytes()
        self.assertTrue(stamped.startswith(b"fake-onnx-model"))
        self.assertIn(b"comment", stamped)
        self.assertIn(b"piper", stamped)
        self.assertIn(b"Polish", stamped)
        self.assertIn(b"22050", stamped)
        tokens = Path(prepared["tokens"]).read_text(encoding="utf-8")
        self.assertIn("_ 0", tokens)
        self.assertIn("a 3", tokens)
        # Oryginał modelu bez zmian.
        self.assertEqual(self.model.read_bytes(), b"fake-onnx-model")

    def test_stamp_metadata_is_deterministic(self):
        once = stamp_sherpa_metadata(b"model", CONFIG)
        self.assertEqual(once, stamp_sherpa_metadata(b"model", CONFIG))
        self.assertGreater(len(once), len(b"model"))

    def test_sherpa_synthesizes_wav_with_vits_args(self):
        backend = self.backend()
        self.assertEqual(backend.active_backend, "sherpa")
        self.assertTrue(backend.available, backend.reason)
        wav = backend.synthesize_wav("cześć, tu Armani")
        self.assertTrue(wav.startswith(b"RIFF"))
        logged = self.log.read_text(encoding="utf-8")
        self.assertIn("--vits-model=", logged)
        self.assertIn(".sherpa.onnx", logged)
        self.assertIn("--vits-tokens=", logged)
        self.assertIn("tokens.txt", logged)
        self.assertIn("--vits-data-dir=", logged)
        self.assertIn("espeak-ng-data", logged)
        self.assertIn("cześć, tu Armani", logged)

    def test_sherpa_error_is_piper_error_for_fallback(self):
        os.environ["FAKE_SHERPA_FAIL"] = "1"
        with self.assertRaises(PiperError):
            self.backend().synthesize_wav("cześć")

    def test_auto_backend_picks_sherpa_without_piper(self):
        prepared = prepare_sherpa_model(self.model)
        backend = PiperTTS(
            backend="auto", binary="/nie/ma/piper",
            sherpa_binary=self.binary, model=prepared["model"],
            tokens=prepared["tokens"], data_dir=self.data_dir)
        self.assertEqual(backend.active_backend, "sherpa")
        self.assertTrue(backend.available, backend.reason)

    def test_missing_tokens_or_data_dir_is_unavailable(self):
        backend = PiperTTS(
            backend="sherpa", sherpa_binary=self.binary,
            model=self.model, tokens=self.dir / "brak.txt",
            data_dir=self.data_dir)
        self.assertFalse(backend.available)
        self.assertIn("tokens.txt", backend.reason)
        prepared = prepare_sherpa_model(self.model)
        backend = PiperTTS(
            backend="sherpa", sherpa_binary=self.binary,
            model=prepared["model"], tokens=prepared["tokens"],
            data_dir=self.dir / "brak-katalogu")
        self.assertFalse(backend.available)
        self.assertIn("espeak-ng-data", backend.reason)

    def test_from_env_sherpa(self):
        prepared = prepare_sherpa_model(self.model)
        backend = PiperTTS.from_env(environ={
            "COMMUNICATOR_PIPER_BACKEND": "sherpa",
            "COMMUNICATOR_SHERPA_BIN": str(self.binary),
            "COMMUNICATOR_PIPER_MODEL": prepared["model"],
            "COMMUNICATOR_PIPER_TOKENS": prepared["tokens"],
            "COMMUNICATOR_ESPEAK_DATA_DIR": str(self.data_dir),
        })
        self.assertTrue(backend.available, backend.reason)

    def test_installer_dry_run_downloads_nothing(self):
        result = subprocess.run(
            [sys.executable,
             str(ROOT / "scripts" / "piper-android.py"),
             "--dry-run", "--install-dir", str(self.dir / "inst")],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("android-aarch64-termux-static",
                      result.stdout)
        self.assertIn("espeak-ng-data.tar.bz2", result.stdout)
        self.assertIn("COMMUNICATOR_PIPER_BACKEND=sherpa",
                      result.stdout)
        self.assertFalse((self.dir / "inst").exists())


if __name__ == "__main__":
    unittest.main()
