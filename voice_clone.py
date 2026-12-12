#!/usr/bin/env python3
"""
Biblioteka domyślnego głosu użytkownika (Fish Audio).

Zasady:
- Każdy użytkownik nagrywa próbkę swojego głosu JEDNORAZOWO, komendą
  "nagraj probke glosu", na własnym urządzeniu i za własną zgodą.
- Próbka staje się jego domyślnym głosem (immutable default):
  program nie daje możliwości jej zmiany ani zastąpienia inną.
  Drugie nagranie dla tego samego użytkownika jest odrzucane.
- Próbka nie jest pobierana od innych użytkowników ani wysyłana do
  rozmówcy. Nadawca syntezuje mowę własnym głosem u siebie
  (Fish Audio, model s3-pro-free), a do rozmówcy trafia gotowe audio
  zaszyfrowanym kanałem komunikatora.
- Klucz API Fish Audio pochodzi ze zmiennej środowiskowej FISH_API_KEY
  i nigdy nie jest zapisywany w plikach projektu.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

FISH_API_HOST = "api.fish.audio"
DEFAULT_MODEL = "s3-pro-free"   # darmowy wariant S3 Pro (fair use)
DEFAULT_SAMPLE_SECONDS = 20.0   # Fish Audio: najlepiej 10-30 s czystej mowy

# Tekst czytany podczas jednorazowego nagrania próbki (ok. 20 sekund).
SAMPLE_TEXT_PL = (
    "Cześć, tu {name}. Nagrywam tę próbkę, żeby program nauczył się "
    "brzmienia mojego głosu i mógł mówić nowe zdania tak, jak ja. "
    "Mówię spokojnie i wyraźnie, tak jak rozmawiam na co dzień. "
    "Książka, połącz, odbierz, rozłącz. Dziękuję, to koniec próbki."
)


def sample_text_for(display_name: str) -> str:
    return SAMPLE_TEXT_PL.format(name=display_name)


# ---------------------------------------------------------------------------
# Niezmienny domyślny głos użytkownika
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DefaultVoice:
    """Domyślny głos użytkownika: próbka nagrana raz, bez możliwości zmiany."""

    user_id: str
    display_name: str
    sample_path: Path
    transcript: str
    sample_sha256: str
    duration_seconds: float
    created_at: str
    immutable: bool = True

    @property
    def label(self) -> str:
        return f"{self.user_id}.voice"

    def definition(self) -> str:
        return (f"set {self.display_name}.voice == "
                f"{{domyślny głos: {self.display_name}}}")

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "display_name": self.display_name,
            "sample_file": self.sample_path.name,
            "transcript": self.transcript,
            "sample_sha256": self.sample_sha256,
            "duration_seconds": self.duration_seconds,
            "created_at": self.created_at,
            "immutable": True,
        }


def _sample_path(store_dir: str | Path, user_id: str) -> Path:
    return Path(store_dir) / f"{user_id.lower()}.default.wav"


def _metadata_path(store_dir: str | Path, user_id: str) -> Path:
    return Path(store_dir) / f"{user_id.lower()}.default.json"


def has_default_voice(store_dir: str | Path, user_id: str) -> bool:
    return _metadata_path(store_dir, user_id).exists()


def _wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    return frames / rate if rate else 0.0


def enroll_default_voice_once(store_dir: str | Path, *, user_id: str,
                              display_name: str,
                              sample_path: str | Path,
                              transcript: str) -> DefaultVoice:
    """
    Zapisuje próbkę jako domyślny głos użytkownika. Tylko raz.

    Jeśli domyślny głos już istnieje, enrollment jest odrzucany:
    domyślnego głosu nie można zmienić ani zastąpić innym nagraniem.
    """
    user_id = user_id.lower()
    store = Path(store_dir)
    metadata_path = _metadata_path(store, user_id)
    if metadata_path.exists():
        raise ValueError(
            f"Użytkownik {user_id} ma już domyślny głos "
            f"({user_id}.voice). Nagranie próbki jest jednorazowe, "
            "a domyślnego głosu nie można zmienić.")
    source = Path(sample_path)
    if not source.exists():
        raise FileNotFoundError(f"Brak pliku próbki: {source}")
    store.mkdir(parents=True, exist_ok=True)
    target = _sample_path(store, user_id)
    shutil.copyfile(source, target)
    voice = DefaultVoice(
        user_id=user_id,
        display_name=display_name,
        sample_path=target,
        transcript=transcript,
        sample_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        duration_seconds=_wav_duration_seconds(target),
        created_at=datetime.now(timezone.utc).isoformat(),
        immutable=True,
    )
    metadata_path.write_text(
        json.dumps(voice.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8")
    return voice


def load_default_voice(store_dir: str | Path,
                       user_id: str) -> DefaultVoice | None:
    metadata_path = _metadata_path(store_dir, user_id)
    if not metadata_path.exists():
        return None
    data = json.loads(metadata_path.read_text(encoding="utf-8"))
    return DefaultVoice(
        user_id=data["user_id"],
        display_name=data["display_name"],
        sample_path=Path(store_dir) / data["sample_file"],
        transcript=data["transcript"],
        sample_sha256=data["sample_sha256"],
        duration_seconds=float(data["duration_seconds"]),
        created_at=data["created_at"],
        immutable=True,
    )


def list_default_voices(store_dir: str | Path) -> list[DefaultVoice]:
    store = Path(store_dir)
    if not store.exists():
        return []
    voices = []
    for path in sorted(store.glob("*.default.json")):
        voice = load_default_voice(store, path.name.split(".")[0])
        if voice is not None:
            voices.append(voice)
    return voices


def record_default_voice_once(store_dir: str | Path, *, user_id: str,
                              display_name: str,
                              seconds: float = DEFAULT_SAMPLE_SECONDS,
                              device=None, recorder=None) -> DefaultVoice:
    """
    Jednorazowe nagranie próbki komendą "nagraj probke glosu".

    Odmowa następuje PRZED nagraniem, jeśli domyślny głos już istnieje.
    Użytkownik czyta SAMPLE_TEXT_PL; transkrypcja próbki jest znana
    z góry, bo tekst jest stały.
    """
    if has_default_voice(store_dir, user_id):
        raise ValueError(
            f"Użytkownik {user_id} ma już domyślny głos "
            f"({user_id}.voice). Nagranie próbki jest jednorazowe, "
            "a domyślnego głosu nie można zmienić.")
    if recorder is None:
        from voice_profiles import record_voice_sample
        recorder = record_voice_sample
    transcript = sample_text_for(display_name)
    print(f"Przeczytaj na głos (ok. {seconds:.0f} s):\n{transcript}")
    store = Path(store_dir)
    store.mkdir(parents=True, exist_ok=True)
    temp_path = store / f".{user_id.lower()}.recording.wav"
    recorder(temp_path, seconds=seconds, device=device)
    try:
        return enroll_default_voice_once(
            store, user_id=user_id, display_name=display_name,
            sample_path=temp_path, transcript=transcript)
    finally:
        temp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Fish Audio: synteza mowy domyślnym głosem użytkownika
# ---------------------------------------------------------------------------

def _pack_msgpack(obj) -> bytes:
    """Minimalny koder MessagePack (dict/list/str/bytes/int/bool/None)."""
    if obj is None:
        return b"\xc0"
    if obj is True:
        return b"\xc3"
    if obj is False:
        return b"\xc2"
    if isinstance(obj, int):
        if 0 <= obj < 128:
            return bytes([obj])
        if obj < 256:
            return b"\xcc" + struct.pack(">B", obj)
        if obj < 65536:
            return b"\xcd" + struct.pack(">H", obj)
        return b"\xce" + struct.pack(">I", obj)
    if isinstance(obj, str):
        data = obj.encode("utf-8")
        if len(data) < 32:
            return bytes([0xA0 | len(data)]) + data
        if len(data) < 256:
            return b"\xd9" + struct.pack(">B", len(data)) + data
        return b"\xda" + struct.pack(">H", len(data)) + data
    if isinstance(obj, (bytes, bytearray)):
        data = bytes(obj)
        if len(data) < 256:
            return b"\xc4" + struct.pack(">B", len(data)) + data
        if len(data) < 65536:
            return b"\xc5" + struct.pack(">H", len(data)) + data
        return b"\xc6" + struct.pack(">I", len(data)) + data
    if isinstance(obj, (list, tuple)):
        head = (bytes([0x90 | len(obj)]) if len(obj) < 16
                else b"\xdc" + struct.pack(">H", len(obj)))
        return head + b"".join(_pack_msgpack(item) for item in obj)
    if isinstance(obj, dict):
        head = (bytes([0x80 | len(obj)]) if len(obj) < 16
                else b"\xde" + struct.pack(">H", len(obj)))
        return head + b"".join(
            _pack_msgpack(key) + _pack_msgpack(value)
            for key, value in obj.items())
    raise TypeError(f"nie umiem zakodować {type(obj)}")


class FishAudioVoice:
    """Klient Fish Audio: tekst -> mowa domyślnym głosem użytkownika."""

    def __init__(self, api_key: str | None = None,
                 model: str = DEFAULT_MODEL, transport=None) -> None:
        self.api_key = api_key or os.environ.get("FISH_API_KEY")
        self.model = model
        self._transport = transport  # do testów: callable(request)->bytes

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def synthesize_mp3(self, text: str, voice: DefaultVoice) -> bytes:
        """Syntezuje zdanie głosem z jednorazowej próbki użytkownika."""
        if not self.api_key:
            raise ValueError(
                "Brak klucza Fish Audio: ustaw zmienną środowiskową "
                "FISH_API_KEY (klucz z fish.audio, sekcja API Keys).")
        payload = {
            "text": text,
            "format": "mp3",
            "mp3_bitrate": 128,
            "references": [{
                "audio": voice.sample_path.read_bytes(),
                "text": voice.transcript,
            }],
        }
        request = urllib.request.Request(
            f"https://{FISH_API_HOST}/v1/tts",
            data=_pack_msgpack(payload),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/msgpack",
                "model": self.model,
            })
        if self._transport is not None:
            return self._transport(request)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = error.read()[:300].decode("utf-8", "replace")
            raise ValueError(
                f"Fish Audio odrzuciło syntezę (HTTP {error.code}): "
                f"{detail}") from error

    def synthesize_pcm16(self, text: str, voice: DefaultVoice,
                         sample_rate: int = 16_000) -> bytes:
        """Jak synthesize_mp3, ale zwraca PCM16 mono dla kanału UDP."""
        mp3 = self.synthesize_mp3(text, voice)
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise ValueError(
                "Brak ffmpeg do dekodowania audio Fish Audio na PCM. "
                "Zainstaluj ffmpeg albo użyj wiadomości tekstowej.")
        result = subprocess.run(
            [ffmpeg, "-v", "error", "-i", "pipe:0",
             "-ar", str(sample_rate), "-ac", "1", "-f", "s16le", "pipe:1"],
            input=mp3, capture_output=True, timeout=60)
        if result.returncode != 0 or not result.stdout:
            raise ValueError("Nie udało się zdekodować audio Fish Audio.")
        return result.stdout


def pcm_frames(pcm: bytes, frame_bytes: int = 640) -> list[bytes]:
    """Dzieli PCM na ramki kanału; ostatnią dopełnia ciszą."""
    frames = []
    for start in range(0, len(pcm), frame_bytes):
        frame = pcm[start:start + frame_bytes]
        if len(frame) < frame_bytes:
            frame = frame + b"\x00" * (frame_bytes - len(frame))
        frames.append(frame)
    return frames
