"""Rozpoznawanie mowy komend (ASR) dla komunikatora.

Silnik: Vosk (offline, model polski) jeśli zainstalowany; bez niego moduł
zgłasza brak ASR i program działa dalej na komendach wpisywanych.
Rozpoznany tekst trafia do tego samego parsera komend co wpisywany,
a przed wykonaniem komendy głos mówcy jest weryfikowany względem
niezmiennego profilu domyślnego głosu właściciela (jeśli istnieje) —
obcy głos nie wykona komendy.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_MODEL_DIR = os.environ.get(
    "VOSK_MODEL_DIR", "vosk-model-small-pl-0.22")


def asr_available(model_dir: str | Path = DEFAULT_MODEL_DIR) -> bool:
    try:
        import vosk  # noqa: F401
    except Exception:
        return False
    return Path(model_dir).is_dir()


class SpeechCommandRecognizer:
    """Strumieniowe rozpoznawanie komend z ramek PCM16 16 kHz mono."""

    def __init__(self, model_dir: str | Path = DEFAULT_MODEL_DIR) -> None:
        self._recognizer = None
        if asr_available(model_dir):
            import vosk
            vosk.SetLogLevel(-1)
            self._recognizer = vosk.KaldiRecognizer(
                vosk.Model(str(model_dir)), 16_000)

    @property
    def available(self) -> bool:
        return self._recognizer is not None

    def feed(self, pcm: bytes) -> str | None:
        """Podaj ramkę PCM; zwraca rozpoznany tekst po końcu wypowiedzi."""
        if self._recognizer is None:
            return None
        if self._recognizer.AcceptWaveform(pcm):
            text = json.loads(self._recognizer.Result()).get("text", "")
            return text.strip() or None
        return None


def dispatch_spoken_command(text: str, users, execute,
                            verify_speaker=None) -> str:
    """Parsuje rozpoznany tekst i wykonuje komendę przez callback execute.

    verify_speaker: opcjonalny callable() -> bool; gdy zwróci False,
    komenda jest odrzucana (obcy głos). Zwraca status tekstowy.
    """
    from communicator import parse_thought_command

    parsed = parse_thought_command(text, users)
    if parsed is None:
        return f"nie rozpoznano komendy: {text!r}"
    if verify_speaker is not None and not verify_speaker():
        return "odrzucono: głos niezgodny z profilem właściciela"
    execute(parsed)
    return f"wykonano komendę: {parsed.command}"
