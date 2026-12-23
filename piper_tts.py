#!/usr/bin/env python3
"""
Opcjonalny lokalny backend TTS: Piper (offline, bez chmury).

Piper to szybki, lokalny syntezator mowy (VITS/ONNX) z projektu
Rhasspy, rozwijany dziś przez Open Home Foundation
(OHF-Voice/piper1-gpl, pakiet PyPI piper-tts).

Model głosu w tym komunikatorze to SKLONOWANY GŁOS NADAWCY:
plik .onnx + .onnx.json wytrenowany z własnej próbki/nagrań
użytkownika, za jego zgodą, zgodnie z zasadą niezmiennej
domyślnej próbki (voice_clone.py). Każdy użytkownik ma własny
model; model innego użytkownika nie jest pobierany ani
używany. Dzięki temu myśl/powiedz jest syntezowana lokalnie
głosem nadawcy, offline i prywatnie, bez chmury — dlatego
Piper-klon jest pierwszym torem syntezy, przed Fish Audio.

Uczciwe ograniczenie: ten kod PRZYJMUJE gotowy model Pipera
i syntetyzuje nim lokalnie. Samo wytrenowanie modelu
(piper-train) nie dzieje się w tym kodzie i nie jest jedną
próbką 20 s jak instant cloning w Fish Audio: trzeba własnych
nagrań z transkrypcjami i treningu poza telefonem, a wynik
(.onnx + .onnx.json) wgrywa się lokalnie. Gotowy polski model
z katalogu (np. pl_PL-gosia-medium z rhasspy/piper-voices na
Hugging Face) nadaje się tylko do testów toru i NIE jest
sklonowanym głosem użytkownika.

Zasady tego modułu:
- Model głosu jest PRYWATNY (dane biometryczne jak próbka):
  nigdy w repo, zipie ani paczkach, ścieżka tylko
  w konfiguracji/zmiennych środowiskowych użytkownika;
  .gitignore obejmuje *.onnx i katalogi modeli głosu.
  Żadnych binarek w repo i żadnego automatycznego pobierania
  z sieci. Użytkownik sam instaluje Pipera i sam wgrywa swój
  model sklonowanego głosu, a potem wskazuje ścieżki:
      COMMUNICATOR_PIPER_BIN    binarka piper (domyślnie: piper
                                z PATH)
      COMMUNICATOR_PIPER_MODEL  model sklonowanego głosu
                                nadawcy .onnx (wymagany; obok
                                niego ma leżeć .onnx.json)
      COMMUNICATOR_PIPER_CONFIG opcjonalnie inna ścieżka
                                konfiguracji .onnx.json
- Bez binarki albo bez modelu backend jest po prostu
  niedostępny (available=False, reason mówi dlaczego), a
  komunikator działa jak dotychczas. Import modułu nigdy nie
  wymaga Pipera.
- Wywołanie bezpiecznie: subprocess bez shella, tekst przez
  stdin, wynik WAV do pliku tymczasowego, timeout, limit
  długości tekstu. Błąd Pipera to wyjątek PiperError, który
  wywołujący zamienia na fallback (TTS systemowy / tekst),
  nigdy na wywrotkę połączenia.
"""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import tempfile
import wave
from array import array
from io import BytesIO
from pathlib import Path

# Zmienne środowiskowe konfiguracji (świadomy wybór użytkownika).
ENV_BIN = "COMMUNICATOR_PIPER_BIN"
ENV_MODEL = "COMMUNICATOR_PIPER_MODEL"
ENV_CONFIG = "COMMUNICATOR_PIPER_CONFIG"

DEFAULT_TIMEOUT_SECONDS = 30.0
# Jak wiadomości tekstowe i myśli w communicator.py.
MAX_PIPER_CHARS = 1000


class PiperError(ValueError):
    """Synteza Piperem nieudana; wywołujący robi fallback."""


class PiperTTS:
    """Backend Piper: tekst -> WAV -> PCM16 mono kanału UDP.

    binary/model/config to ścieżki podane przez użytkownika
    (albo None = wykryj z PATH / zmiennych środowiskowych).
    runner to wstrzykiwalne subprocess.run do testów.
    """

    name = "piper"

    def __init__(self, binary: str | Path | None = None,
                 model: str | Path | None = None,
                 config: str | Path | None = None,
                 timeout: float = DEFAULT_TIMEOUT_SECONDS,
                 max_chars: int = MAX_PIPER_CHARS,
                 runner=None) -> None:
        self.binary = str(binary) if binary else None
        self.model = Path(model) if model else None
        if config:
            self.config = Path(config)
        elif self.model is not None:
            # Konwencja Pipera: konfiguracja leży obok modelu
            # jako <model>.onnx.json.
            self.config = Path(str(self.model) + ".json")
        else:
            self.config = None
        self.timeout = timeout
        self.max_chars = max_chars
        self._runner = runner or subprocess.run

    @classmethod
    def from_env(cls, environ: dict | None = None, **kwargs) -> "PiperTTS":
        """Backend z konfiguracji środowiskowej użytkownika.

        Bez COMMUNICATOR_PIPER_MODEL backend jest niedostępny —
        komunikator nie zgaduje modelu, nie pobiera modelu
        innego użytkownika i nic nie ściąga z sieci.
        """
        env = os.environ if environ is None else environ
        # Jawne argumenty (np. flagi CLI) mają pierwszeństwo
        # przed zmiennymi środowiskowymi.
        for key, env_name in (("binary", ENV_BIN),
                              ("model", ENV_MODEL),
                              ("config", ENV_CONFIG)):
            if not kwargs.get(key):
                kwargs[key] = env.get(env_name) or None
        return cls(**kwargs)

    # -- wykrywanie ---------------------------------------------------------

    @property
    def resolved_binary(self) -> str | None:
        """Ścieżka binarki piper albo None, gdy jej nie ma."""
        if self.binary:
            candidate = Path(self.binary)
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
            return shutil.which(self.binary)
        return shutil.which("piper")

    @property
    def available(self) -> bool:
        return self.reason is None

    @property
    def reason(self) -> str | None:
        """Dlaczego backend jest niedostępny; None = dostępny."""
        if self.model is None:
            return ("brak modelu sklonowanego głosu Pipera: "
                    "ustaw COMMUNICATOR_PIPER_MODEL na własny "
                    "plik .onnx ze sklonowanym głosem")
        if not self.model.is_file():
            return f"nie ma pliku modelu Pipera: {self.model}"
        if self.config is None or not self.config.is_file():
            return (f"nie ma konfiguracji modelu Pipera: "
                    f"{self.config} (pobierz też plik .onnx.json "
                    "obok modelu)")
        if self.resolved_binary is None:
            return ("brak binarki piper: zainstaluj Piper "
                    "(pip install piper-tts albo binarka z "
                    "projektu) i/lub ustaw COMMUNICATOR_PIPER_BIN")
        return None

    # -- synteza ------------------------------------------------------------

    def synthesize_wav(self, text: str) -> bytes:
        """Syntezuje tekst Piperem; zwraca bajty WAV.

        Tekst idzie przez stdin, bez shella. Błąd, timeout albo
        pusty wynik kończą się PiperError (fallback u wywołującego).
        """
        cleaned = (text or "").strip()
        if not cleaned:
            raise PiperError("Pusty tekst do syntezy Piperem.")
        if len(cleaned) > self.max_chars:
            raise PiperError(
                f"Tekst za długi do syntezy Piperem "
                f"(maks. {self.max_chars} znaków).")
        reason = self.reason
        if reason is not None:
            raise PiperError(f"Piper niedostępny: {reason}.")
        binary = self.resolved_binary
        with tempfile.TemporaryDirectory(
                prefix="komunikator-piper-") as tmp:
            output = Path(tmp) / "piper.wav"
            # Krótkie flagi -m/-c/-f działają i w starej binarce
            # rhasspy/piper, i w obecnym CLI piper-tts.
            command = [binary, "-m", str(self.model),
                       "-c", str(self.config),
                       "-f", str(output)]
            try:
                result = self._runner(
                    command, input=cleaned.encode("utf-8"),
                    capture_output=True, timeout=self.timeout)
            except subprocess.TimeoutExpired as exc:
                raise PiperError(
                    f"Piper przekroczył timeout "
                    f"({self.timeout:.0f} s).") from exc
            except OSError as exc:
                raise PiperError(
                    f"Nie udało się uruchomić Pipera: {exc}") from exc
            if result.returncode != 0:
                detail = (result.stderr or b"")[:300].decode(
                    "utf-8", "replace").strip()
                raise PiperError(
                    f"Piper zakończył się błędem "
                    f"(kod {result.returncode})"
                    + (f": {detail}" if detail else "."))
            try:
                wav_bytes = output.read_bytes()
            except OSError as exc:
                raise PiperError(
                    "Piper nie zapisał pliku WAV.") from exc
        if not wav_bytes:
            raise PiperError("Piper zwrócił pusty plik WAV.")
        return wav_bytes

    def synthesize_pcm16(self, text: str,
                         sample_rate: int = 16_000) -> bytes:
        """Jak synthesize_wav, ale PCM16 mono dla kanału UDP.

        Modele Pipera mają zwykle 22050 Hz (medium) albo
        16000 Hz (low); WAV jest dekodowany i resamplowany
        lokalnie, bez ffmpeg.
        """
        return wav_to_pcm16(self.synthesize_wav(text),
                            sample_rate=sample_rate)


def wav_to_pcm16(wav_bytes: bytes, sample_rate: int = 16_000) -> bytes:
    """Dekoduje WAV (PCM 8/16/24/32-bit) na PCM16 mono.

    Kanały są mieszane do mono, a częstotliwość resamplowana
    interpolacją liniową do sample_rate kanału komunikatora.
    """
    try:
        with wave.open(BytesIO(wav_bytes), "rb") as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            raw = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError) as exc:
        raise PiperError(f"Piper zwrócił nieczytelny WAV: {exc}") from exc
    if channels < 1 or rate <= 0 or not raw:
        raise PiperError("Piper zwrócił pusty WAV.")
    samples = _decode_samples(raw, width)
    if channels > 1:
        mono = array("h", bytes(2 * (len(samples) // channels)))
        for index in range(len(mono)):
            frame = samples[index * channels:(index + 1) * channels]
            mono[index] = int(sum(frame) / channels)
        samples = mono
    if rate != sample_rate and len(samples) > 1:
        samples = _resample(samples, rate, sample_rate)
    if struct.pack("=h", 1) != struct.pack("<h", 1):
        samples.byteswap()
    return samples.tobytes()


def _decode_samples(raw: bytes, width: int) -> array:
    """Próbki WAV o szerokości width bajtów -> int16."""
    if width == 2:
        samples = array("h")
        samples.frombytes(raw[:len(raw) - len(raw) % 2])
        if struct.pack("=h", 1) != struct.pack("<h", 1):
            samples.byteswap()
        return samples
    if width == 1:      # WAV 8-bit jest bez znaku, środek 128
        return array("h", [(byte - 128) << 8 for byte in raw])
    if width == 3:
        values = []
        for start in range(0, len(raw) - 2, 3):
            value = int.from_bytes(raw[start:start + 3], "little",
                                   signed=True)
            values.append(max(-32768, min(32767, value >> 8)))
        return array("h", values)
    if width == 4:
        values = array("i")
        values.frombytes(raw[:len(raw) - len(raw) % 4])
        if struct.pack("=i", 1) != struct.pack("<i", 1):
            values.byteswap()
        return array("h", [max(-32768, min(32767, value >> 16))
                           for value in values])
    raise PiperError(f"Nieobsługiwana szerokość próbki WAV: {width} B.")


def _resample(samples: array, rate: int, target_rate: int) -> array:
    """Resampling interpolacją liniową (wystarcza dla mowy)."""
    out_len = max(1, round(len(samples) * target_rate / rate))
    out = array("h", bytes(2 * out_len))
    ratio = rate / target_rate
    last = len(samples) - 1
    for index in range(out_len):
        position = index * ratio
        base = int(position)
        fraction = position - base
        first = samples[min(base, last)]
        second = samples[min(base + 1, last)]
        out[index] = int(first + (second - first) * fraction)
    return out
