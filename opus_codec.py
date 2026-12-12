"""Kodek Opus dla komunikatora: ramka PCM16 16 kHz mono 20 ms (640 B)
kompresowana do ok. 60 B przy 24 kbit/s. Bez opuslib/libopus program
działa dalej na nieskompresowanym PCM."""

from __future__ import annotations

SAMPLE_RATE = 16_000
FRAME_SAMPLES = 320          # 20 ms przy 16 kHz
PCM_FRAME_BYTES = FRAME_SAMPLES * 2
OPUS_BITRATE = 24_000

CODEC_PCM = 0
CODEC_OPUS = 1


def opus_available() -> bool:
    try:
        import opuslib  # noqa: F401
        return True
    except Exception:
        return False


class OpusCodec:
    """Enkoder/dekoder Opus dla ramek 20 ms; fallback: czysty PCM."""

    def __init__(self, bitrate: int = OPUS_BITRATE) -> None:
        self._encoder = None
        self._decoder = None
        try:
            import opuslib
            self._encoder = opuslib.Encoder(
                SAMPLE_RATE, 1, opuslib.APPLICATION_VOIP)
            self._encoder.bitrate = bitrate
            self._decoder = opuslib.Decoder(SAMPLE_RATE, 1)
        except Exception:
            self._encoder = self._decoder = None

    @property
    def available(self) -> bool:
        return self._encoder is not None

    def encode(self, pcm: bytes) -> bytes:
        """Zwraca payload z prefiksem kodeka: 1 bajt + dane."""
        if self._encoder is not None and len(pcm) == PCM_FRAME_BYTES:
            try:
                return bytes([CODEC_OPUS]) + self._encoder.encode(
                    pcm, FRAME_SAMPLES)
            except Exception:
                pass
        return bytes([CODEC_PCM]) + pcm

    def decode(self, payload: bytes) -> bytes:
        """Odwrotność encode; payload bez prefiksu traktuje jak PCM."""
        if not payload:
            return payload
        codec, data = payload[0], payload[1:]
        if codec == CODEC_OPUS and self._decoder is not None:
            try:
                return self._decoder.decode(data, FRAME_SAMPLES)
            except Exception:
                return b"\x00" * PCM_FRAME_BYTES
        if codec in (CODEC_PCM, CODEC_OPUS):
            return data
        return payload
