#!/usr/bin/env python3
"""
Backend binarny Pipera pod Androida/Termuxa: sherpa-onnx.

Na telefonie (Moto G54, Termux, aarch64) oryginalna binarka
piper nie istnieje: piper-tts nie ma kola na Androida, a
binarka Linux glibc arm64 nie ruszy na Androidzie. Gotowe
binaria pod Termuxa ma natomiast sherpa-onnx (k2-fsa,
Apache-2.0): pakiet
sherpa-onnx-v1.13.8-android-aarch64-termux-static.tar.bz2
z oficjalnych wydań GitHub zawiera bin/sherpa-onnx-offline-tts,
który syntetyzuje modele Piper VITS (.onnx) offline, z
tokens.txt i katalogiem espeak-ng-data.

Dlaczego v1.13.8, a nie v2.x: sherpa-onnx v2.x usunął
espeak-ng/piper-phonemize, a model Pipera potrzebuje
fonemizacji espeak; v1.x ma ją wbudowaną i przyjmuje
--vits-data-dir=espeak-ng-data.

Ten skrypt (uruchamiany świadomie przez użytkownika, nic
nie dzieje się samo):
1. wykrywa środowisko (Termux/Android, aarch64),
2. pobiera pakiet sherpa-onnx Termux static i
   espeak-ng-data.tar.bz2 z oficjalnych wydań k2-fsa
   do katalogu użytkownika poza repo
   (~/.local/share/komunikator/sherpa-onnx),
3. opcjonalnie przygotowuje kopię prywatnego modelu
   sklonowanego głosu dla sherpa-onnx (metadane w kopii
   .onnx + tokens.txt z .onnx.json; oryginał bez zmian,
   model nigdy nie trafia do repo ani paczek),
4. testuje syntezę przykładowym zdaniem do pliku WAV,
5. wypisuje zmienne środowiskowe dla komunikatora.

Tryb --dry-run tylko wypisuje kroki i adresy, nic nie
pobiera. Bez --model skrypt instaluje samą binarkę i
espeak-ng-data; model sklonowanego głosu użytkownik
wgrywa sam, skrypt nie pobiera żadnych modeli głosu.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SHERPA_VERSION = "1.13.8"
SHERPA_ASSET = (f"sherpa-onnx-v{SHERPA_VERSION}"
                "-android-aarch64-termux-static.tar.bz2")
SHERPA_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/"
              f"download/v{SHERPA_VERSION}/{SHERPA_ASSET}")
ESPEAK_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/"
              "download/tts-models/espeak-ng-data.tar.bz2")
DEFAULT_INSTALL_DIR = (Path.home() / ".local" / "share"
                       / "komunikator" / "sherpa-onnx")
BINARY_NAME = "sherpa-onnx-offline-tts"


def detect_environment(environ=None, machine=None):
    """Opis środowiska: Termux/Android i architektura."""
    env = os.environ if environ is None else environ
    machine = machine or platform.machine()
    prefix = env.get("PREFIX", "")
    is_termux = "com.termux" in prefix or bool(env.get("TERMUX_VERSION"))
    return {
        "machine": machine,
        "is_aarch64": machine in ("aarch64", "arm64"),
        "is_termux": is_termux,
        "prefix": prefix,
    }


def plan(install_dir=DEFAULT_INSTALL_DIR):
    """Kroki instalacji jako dane (do --dry-run i testów)."""
    install_dir = Path(install_dir).expanduser()
    return {
        "install_dir": str(install_dir),
        "sherpa_url": SHERPA_URL,
        "espeak_url": ESPEAK_URL,
        "binary": str(install_dir / "bin" / BINARY_NAME),
        "espeak_data_dir": str(install_dir / "espeak-ng-data"),
        "env": {
            "COMMUNICATOR_PIPER_BACKEND": "sherpa",
            "COMMUNICATOR_SHERPA_BIN":
                str(install_dir / "bin" / BINARY_NAME),
            "COMMUNICATOR_ESPEAK_DATA_DIR":
                str(install_dir / "espeak-ng-data"),
        },
    }


def _download(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Pobieram {url}")
    with urllib.request.urlopen(url) as response, \
            open(target, "wb") as handle:
        shutil.copyfileobj(response, handle)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(f"SHA256 {target.name}: {digest}")
    return digest


def _extract(archive, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:bz2") as tar:
        tar.extractall(dest, filter="data")


def _find_binary(install_dir):
    for candidate in sorted(install_dir.rglob(BINARY_NAME)):
        if candidate.is_file():
            return candidate
    return None


def install(install_dir=DEFAULT_INSTALL_DIR, sha256=None):
    """Pobiera i rozpakowuje sherpa-onnx + espeak-ng-data."""
    install_dir = Path(install_dir).expanduser()
    install_dir.mkdir(parents=True, exist_ok=True)
    archive = install_dir / SHERPA_ASSET
    digest = _download(SHERPA_URL, archive)
    if sha256 and digest.lower() != sha256.lower():
        raise SystemExit(
            "Suma SHA256 pakietu sherpa-onnx nie zgadza się "
            f"z podaną: {digest} != {sha256}. Przerywam.")
    _extract(archive, install_dir)
    binary = _find_binary(install_dir)
    if binary is None:
        raise SystemExit(
            f"W pakiecie {SHERPA_ASSET} nie ma bin/{BINARY_NAME}; "
            "sprawdź wydanie sherpa-onnx ręcznie.")
    # Ujednolić układ: bin/sherpa-onnx-offline-tts.
    target = install_dir / "bin" / BINARY_NAME
    if binary != target:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(binary, target)
    target.chmod(0o755)
    espeak_archive = install_dir / "espeak-ng-data.tar.bz2"
    _download(ESPEAK_URL, espeak_archive)
    _extract(espeak_archive, install_dir)
    if not (install_dir / "espeak-ng-data").is_dir():
        raise SystemExit(
            "Po rozpakowaniu nie ma katalogu espeak-ng-data.")
    return target


def prepare_and_test(binary, install_dir, model, test_text):
    """Przygotowuje kopię modelu i testuje syntezę do WAV."""
    from piper_tts import PiperTTS, prepare_sherpa_model

    prepared = prepare_sherpa_model(model)
    print(f"Model dla sherpa-onnx: {prepared['model']}")
    print(f"tokens.txt: {prepared['tokens']}")
    backend = PiperTTS(
        backend="sherpa", sherpa_binary=binary,
        model=prepared["model"], tokens=prepared["tokens"],
        data_dir=Path(install_dir) / "espeak-ng-data")
    reason = backend.reason
    if reason is not None:
        raise SystemExit(f"Backend sherpa niedostępny: {reason}")
    wav = backend.synthesize_wav(test_text)
    out = Path(install_dir) / "test-piper-android.wav"
    out.write_bytes(wav)
    print(f"Test syntezy OK, WAV: {out} ({len(wav)} B)")
    return prepared


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Instaluje backend sherpa-onnx (Piper "
                    "offline) pod Androida/Termuxa aarch64.")
    parser.add_argument("--dry-run", action="store_true",
                        help="tylko wypisz kroki i adresy, "
                             "nic nie pobieraj")
    parser.add_argument("--install-dir",
                        default=str(DEFAULT_INSTALL_DIR),
                        help="katalog instalacji poza repo")
    parser.add_argument("--model",
                        help="prywatny model sklonowanego głosu "
                             ".onnx (obok .onnx.json); przygotuje "
                             "kopię dla sherpa-onnx i przetestuje")
    parser.add_argument("--sha256",
                        help="oczekiwana suma SHA256 pakietu "
                             "sherpa-onnx; niezgodność przerywa")
    parser.add_argument("--test-text",
                        default="Cześć, tu mój sklonowany głos.",
                        help="zdanie do testu syntezy")
    parser.add_argument("--force", action="store_true",
                        help="instaluj mimo wykrytego środowiska "
                             "innego niż Termux aarch64")
    args = parser.parse_args(argv)

    env = detect_environment()
    steps = plan(args.install_dir)
    print(f"Środowisko: maszyna={env['machine']}, "
          f"Termux={env['is_termux']}")
    print(f"Pakiet: {steps['sherpa_url']}")
    print(f"espeak-ng-data: {steps['espeak_url']}")
    print(f"Katalog instalacji: {steps['install_dir']}")
    if args.dry_run:
        print("Dry-run: nic nie pobieram. Po instalacji ustaw:")
        for key, value in steps["env"].items():
            print(f"export {key}={value}")
        if args.model:
            print("Model przygotuję kopią .sherpa.onnx + "
                  "tokens.txt obok oryginału i przetestuję "
                  "syntezę do WAV.")
        return 0
    if not (env["is_aarch64"] and env["is_termux"]) \
            and not args.force:
        raise SystemExit(
            "To nie wygląda na Termux aarch64 (pakiet jest pod "
            "Androida/Termuxa). Użyj --force, jeśli wiesz, co "
            "robisz, albo --dry-run, żeby zobaczyć kroki.")
    binary = install(args.install_dir, sha256=args.sha256)
    print(f"Binarka: {binary}")
    prepared = None
    if args.model:
        prepared = prepare_and_test(
            binary, args.install_dir, args.model, args.test_text)
    print("Ustaw w Termuxie przed uruchomieniem komunikatora:")
    for key, value in steps["env"].items():
        print(f"export {key}={value}")
    if prepared:
        print(f"export COMMUNICATOR_PIPER_MODEL={prepared['model']}")
        print(f"export COMMUNICATOR_PIPER_TOKENS={prepared['tokens']}")
    else:
        print("export COMMUNICATOR_PIPER_MODEL="
              "$HOME/voice_models/armani-klon.sherpa.onnx")
        print("# model przygotujesz: python3 "
              "scripts/piper-android.py --model "
              "$HOME/voice_models/armani-klon.onnx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
