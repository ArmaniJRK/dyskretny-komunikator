#!/usr/bin/env python3
"""
Profile głosu użytkowników (enrollment próbki głosu).

Definicja profilu, np. dla Adama:

    set Adam.voice == {domyślny głos Adama}

W praktyce oznacza to plik voice_profiles/adam.voice.json zawierający
niezmienny (immutable) profil domyślny: wektor cech głosu (embedding)
wyliczony z próbki nagranej za zgodą użytkownika, hash próbki i metadane.

Do czego służy profil:
    - rozpoznanie, kto wypowiedział krótką komendę głosową
      (polacz2user / odbierz / odrzuć / rozlacz / dnd / nadaj / koniec),
    - weryfikacja próbki głosu względem profilu domyślnego.

Czym profil NIE jest:
    - TTS (text-to-speech) to synteza mowy przez program — zapowiedź
      dzwonka mówi głosem systemowym, nie sklonowanym głosem użytkownika,
    - rozpoznawanie komend to ASR (speech-to-text) + identyfikacja mówcy,
    - profil nie służy do klonowania ani podszywania się pod cudzy głos,
    - to prototyp: embedding z cech widmowych nie jest uwierzytelnianiem
      biometrycznym o sile hasła ani klucza kryptograficznego.

Próbkę głosu pobieramy wyłącznie od samego użytkownika, za jego zgodą:
albo nagrywamy ją mikrofonem (--record-voice-sample), albo użytkownik
przekazuje własny plik WAV (--voice-sample). Nie pobieramy próbek głosu
innych osób z sieci.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
import wave
from array import array
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SAMPLE_RATE = 16_000
FRAME_SAMPLES = 400          # 25 ms przy 16 kHz
HOP_SAMPLES = 160            # 10 ms
FFT_SIZE = 512
MEL_FILTERS = 26
DEFAULT_VOICE_THRESHOLD = 0.75


# ---------------------------------------------------------------------------
# Definicja profilu głosu
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VoiceProfile:
    """
    Niezmienny profil domyślny głosu użytkownika.

    Przykład: set Adam.voice == {domyślny głos Adama}
    """

    user_id: str
    display_name: str
    embedding: tuple[float, ...]
    sample_sha256: str
    duration_seconds: float
    created_at: str
    immutable: bool = True
    version: int = 1

    @property
    def label(self) -> str:
        return f"{self.user_id}.voice"

    def definition(self) -> str:
        first_name = self.display_name.split()[0] if self.display_name \
            else self.user_id
        return (f"set {first_name}.voice == "
                f"{{domyślny głos: {self.display_name}}}")

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "definition": self.definition(),
            "user_id": self.user_id,
            "display_name": self.display_name,
            "immutable": self.immutable,
            "version": self.version,
            "created_at": self.created_at,
            "duration_seconds": round(self.duration_seconds, 3),
            "sample_sha256": self.sample_sha256,
            "embedding": [round(v, 6) for v in self.embedding],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VoiceProfile":
        return cls(
            user_id=str(data["user_id"]),
            display_name=str(data.get("display_name") or data["user_id"]),
            embedding=tuple(float(v) for v in data["embedding"]),
            sample_sha256=str(data["sample_sha256"]),
            duration_seconds=float(data.get("duration_seconds", 0.0)),
            created_at=str(data.get("created_at", "")),
            immutable=bool(data.get("immutable", True)),
            version=int(data.get("version", 1)),
        )

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False,
                                  indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str | Path) -> "VoiceProfile":
        return cls.from_dict(
            json.loads(Path(path).read_text(encoding="utf-8")))


def profile_path(store_dir: str | Path, user_id: str) -> Path:
    return Path(store_dir) / f"{user_id.lower()}.voice.json"


# ---------------------------------------------------------------------------
# Wczytanie / zapis próbki WAV (PCM16)
# ---------------------------------------------------------------------------

def read_wav_pcm16(path: str | Path) -> tuple[bytes, int]:
    """Wczytuje WAV PCM16, miksuje do mono i resampluje do 16 kHz."""
    with wave.open(str(path), "rb") as wav:
        channels = wav.getnchannels()
        sample_width = wav.getsampwidth()
        sample_rate = wav.getframerate()
        frames = wav.readframes(wav.getnframes())
    if sample_width != 2:
        raise ValueError("Próbka głosu musi być plikiem WAV PCM16.")
    samples = array("h")
    samples.frombytes(frames[:len(frames) - (len(frames) % 2)])
    if channels > 1:
        mono = array("h", (
            int(sum(samples[i:i + channels]) / channels)
            for i in range(0, len(samples) - channels + 1, channels)))
        samples = mono
    if sample_rate != SAMPLE_RATE:
        ratio = SAMPLE_RATE / sample_rate
        count = int(len(samples) * ratio)
        resampled = array("h")
        for i in range(count):
            pos = i / ratio
            index = int(pos)
            frac = pos - index
            current = samples[index]
            following = samples[min(index + 1, len(samples) - 1)]
            resampled.append(int(current + (following - current) * frac))
        samples = resampled
    return samples.tobytes(), SAMPLE_RATE


def write_wav_pcm16(path: str | Path, pcm: bytes,
                    sample_rate: int = SAMPLE_RATE) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)


def record_voice_sample(path: str | Path, seconds: float = 5.0,
                        device: int | str | None = None) -> Path:
    """
    Nagrywa próbkę głosu mikrofonem użytkownika (za jego zgodą).
    Sugerowana treść próbki: krótkie komendy, np.
    "polacz2user, odbierz, odrzuć, rozlacz, nadaj, koniec".
    """
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise SystemExit(
            "Brakuje pakietu sounddevice: pip install -r requirements.txt"
        ) from exc
    chunks: list[bytes] = []

    def on_input(indata, frames, time_info, status) -> None:
        chunks.append(bytes(indata))

    print(f"Nagrywam próbkę głosu przez {seconds:.0f} s. Powiedz np.: "
          "polacz2user, odbierz, odrzuć, rozlacz, nadaj, koniec.")
    with sd.RawInputStream(samplerate=SAMPLE_RATE, dtype="int16",
                           channels=1, device=device, callback=on_input):
        time.sleep(seconds)
    pcm = b"".join(chunks)
    if not pcm:
        raise ValueError("Nie nagrano żadnego dźwięku.")
    write_wav_pcm16(path, pcm)
    print(f"Zapisano próbkę głosu: {path}")
    return Path(path)


# ---------------------------------------------------------------------------
# Cechy głosu (embedding widmowy, czysty Python)
# ---------------------------------------------------------------------------

def _fft(values: list[complex]) -> list[complex]:
    """Iteracyjne FFT radix-2 (rozmiar musi być potęgą dwójki)."""
    n = len(values)
    j = 0
    result = values[:]
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            result[i], result[j] = result[j], result[i]
    length = 2
    while length <= n:
        angle = -2.0 * math.pi / length
        wlen = complex(math.cos(angle), math.sin(angle))
        for i in range(0, n, length):
            w = 1.0 + 0.0j
            for k in range(length // 2):
                u = result[i + k]
                v = result[i + k + length // 2] * w
                result[i + k] = u + v
                result[i + k + length // 2] = u - v
                w *= wlen
        length <<= 1
    return result


def _hz_to_mel(hz: float) -> float:
    return 2595.0 * math.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: float) -> float:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _mel_filterbank() -> list[list[float]]:
    low, high = 80.0, 7600.0
    points = [_mel_to_hz(_hz_to_mel(low) + i *
                         (_hz_to_mel(high) - _hz_to_mel(low)) /
                         (MEL_FILTERS + 1))
              for i in range(MEL_FILTERS + 2)]
    bins = [int(p * FFT_SIZE / SAMPLE_RATE) for p in points]
    filters: list[list[float]] = []
    for m in range(1, MEL_FILTERS + 1):
        left, center, right = bins[m - 1], bins[m], bins[m + 1]
        weights = [0.0] * (FFT_SIZE // 2)
        for k in range(left, center):
            if center > left:
                weights[k] = (k - left) / (center - left)
        for k in range(center, right):
            if right > center:
                weights[k] = (right - k) / (right - center)
        filters.append(weights)
    return filters


_MEL_FILTERS_CACHE = _mel_filterbank()


def extract_voice_embedding(pcm: bytes,
                            sample_rate: int = SAMPLE_RATE) -> tuple[float, ...]:
    """
    Wektor cech głosu: średnie i odchylenia log-energii mel (26+26),
    środek widma i częstość przejść przez zero. Znormalizowany do długości 1.
    """
    if sample_rate != SAMPLE_RATE:
        raise ValueError("Embedding wymaga próbkowania 16 kHz.")
    samples = array("h")
    samples.frombytes(pcm[:len(pcm) - (len(pcm) % 2)])
    if len(samples) < FRAME_SAMPLES:
        raise ValueError("Próbka głosu jest za krótka (min. ok. 1 s mowy).")

    window = [0.54 - 0.46 * math.cos(2.0 * math.pi * i / (FRAME_SAMPLES - 1))
              for i in range(FRAME_SAMPLES)]
    mel_frames: list[list[float]] = []
    centroids: list[float] = []
    zero_crossings: list[float] = []

    for start in range(0, len(samples) - FRAME_SAMPLES + 1, HOP_SAMPLES):
        frame = samples[start:start + FRAME_SAMPLES]
        rms = math.sqrt(sum(s * s for s in frame) / len(frame))
        if rms < 100.0:
            continue  # cisza nie niesie cech głosu
        spectrum = _fft([complex(frame[i] * window[i], 0.0)
                         for i in range(FRAME_SAMPLES)] +
                        [0.0j] * (FFT_SIZE - FRAME_SAMPLES))
        power = [(c.real ** 2 + c.imag ** 2) for c in spectrum[:FFT_SIZE // 2]]
        mel_frames.append([
            math.log(sum(w * p for w, p in zip(weights, power)) + 1e-9)
            for weights in _MEL_FILTERS_CACHE
        ])
        total = sum(power) or 1.0
        centroids.append(
            sum(i * p for i, p in enumerate(power)) / total / (FFT_SIZE // 2))
        crossings = sum(1 for a, b in zip(frame, frame[1:])
                        if (a < 0) != (b < 0))
        zero_crossings.append(crossings / FRAME_SAMPLES)

    if not mel_frames:
        raise ValueError("W próbce nie wykryto mowy (sama cisza?).")

    features: list[float] = []
    for m in range(MEL_FILTERS):
        values = [frame[m] for frame in mel_frames]
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        features.append(mean)
        features.append(math.sqrt(variance))
    features.append(sum(centroids) / len(centroids) * 10.0)
    features.append(sum(zero_crossings) / len(zero_crossings) * 10.0)

    norm = math.sqrt(sum(v * v for v in features)) or 1.0
    return tuple(v / norm for v in features)


def cosine_similarity(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    if len(a) != len(b):
        raise ValueError("Profile głosu mają różne wymiary embeddingów.")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a)) or 1.0
    norm_b = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (norm_a * norm_b)


# ---------------------------------------------------------------------------
# Enrollment i weryfikacja profilu domyślnego
# ---------------------------------------------------------------------------

def enroll_voice_profile(store_dir: str | Path, *, user_id: str,
                         display_name: str, sample_path: str | Path,
                         replace: bool = False) -> VoiceProfile:
    """
    Tworzy niezmienny profil domyślny głosu z próbki użytkownika.

    Istniejący profil jest immutable: bez replace=True enrollment
    zostanie odrzucony, żeby domyślny głos nie zmienił się przypadkiem.
    """
    path = profile_path(store_dir, user_id)
    if path.exists() and not replace:
        raise ValueError(
            f"Profil {user_id}.voice już istnieje i jest niezmienny "
            "(immutable default). Użyj --replace-voice-profile tylko, "
            "jeśli świadomie chcesz go zastąpić nową próbką.")
    sample_bytes = Path(sample_path).read_bytes()
    pcm, sample_rate = read_wav_pcm16(sample_path)
    embedding = extract_voice_embedding(pcm, sample_rate)
    profile = VoiceProfile(
        user_id=user_id.lower(),
        display_name=display_name,
        embedding=embedding,
        sample_sha256=hashlib.sha256(sample_bytes).hexdigest(),
        duration_seconds=len(pcm) / 2 / SAMPLE_RATE,
        created_at=datetime.now(timezone.utc).isoformat(),
        immutable=True,
        version=1,
    )
    profile.save(path)
    return profile


def load_voice_profile(store_dir: str | Path, user_id: str) -> VoiceProfile:
    path = profile_path(store_dir, user_id)
    if not path.exists():
        raise FileNotFoundError(
            f"Brak profilu głosu {user_id}.voice. Najpierw wykonaj "
            f"enrollment: --enroll-voice {user_id} --voice-sample PROBKA.wav")
    return VoiceProfile.load(path)


def list_voice_profiles(store_dir: str | Path) -> list[VoiceProfile]:
    directory = Path(store_dir)
    if not directory.exists():
        return []
    return [VoiceProfile.load(p)
            for p in sorted(directory.glob("*.voice.json"))]


def verify_voice_sample(profile: VoiceProfile, sample_path: str | Path,
                        threshold: float = DEFAULT_VOICE_THRESHOLD
                        ) -> tuple[float, bool]:
    """Porównuje próbkę z profilem domyślnym; zwraca (wynik, zgodność)."""
    pcm, sample_rate = read_wav_pcm16(sample_path)
    embedding = extract_voice_embedding(pcm, sample_rate)
    score = cosine_similarity(profile.embedding, embedding)
    return score, score >= threshold
