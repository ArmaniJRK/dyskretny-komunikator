import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from opus_codec import CODEC_OPUS, CODEC_PCM, OpusCodec, opus_available


class OpusCodecTests(unittest.TestCase):
    def test_pcm_fallback_roundtrip(self):
        codec = OpusCodec()
        codec._encoder = codec._decoder = None
        pcm = b"\x10\x00" * 320
        payload = codec.encode(pcm)
        self.assertEqual(payload[0], CODEC_PCM)
        self.assertEqual(codec.decode(payload), pcm)

    @unittest.skipUnless(opus_available(), "brak opuslib/libopus")
    def test_opus_compresses_and_roundtrips(self):
        codec = OpusCodec()
        self.assertTrue(codec.available)
        import math
        pcm = b"".join(
            int(8000 * math.sin(2 * math.pi * 440 * i / 16000))
            .to_bytes(2, "little", signed=True) for i in range(320))
        payload = codec.encode(pcm)
        self.assertEqual(payload[0], CODEC_OPUS)
        self.assertLess(len(payload), len(pcm) // 4)
        decoded = codec.decode(payload)
        self.assertEqual(len(decoded), len(pcm))


if __name__ == "__main__":
    unittest.main()
