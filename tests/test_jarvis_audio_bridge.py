"""Tests for the explicit, bounded Jarvis audio bridge."""

import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jarvis_audio_bridge import FRAME_BYTES, JarvisAudioBridge


class JarvisAudioBridgeTests(unittest.TestCase):
    def test_disabled_by_default_and_session_scoped(self):
        received = []
        bridge = JarvisAudioBridge(received.append)
        pcm = bytes(FRAME_BYTES)
        self.assertFalse(bridge.enabled)
        self.assertEqual(bridge.feed_remote_audio(pcm, session_id="call-1"), 0)
        self.assertEqual(received, [])
        self.assertTrue(bridge.enable("call-1"))
        self.assertEqual(bridge.feed_remote_audio(pcm, session_id="call-2"), 0)
        self.assertEqual(bridge.feed_remote_audio(pcm, session_id="call-1"), 1)
        bridge.disable()
        self.assertFalse(bridge.enabled)

    def test_audio_is_chunked_into_twenty_ms_frames(self):
        received = []
        ready = threading.Event()
        def callback(frame):
            received.append(frame)
            if len(received) >= 2:
                ready.set()
        bridge = JarvisAudioBridge(callback)
        bridge.enable("call-1")
        self.assertEqual(bridge.feed_remote_audio(
            bytes(FRAME_BYTES * 2), session_id="call-1"), 2)
        self.assertTrue(ready.wait(1.0))
        self.assertEqual([len(frame) for frame in received],
                         [FRAME_BYTES, FRAME_BYTES])
        bridge.disable()

    def test_tts_requires_enabled_matching_session_and_bound_transport(self):
        sent = []
        bridge = JarvisAudioBridge(lambda frame: None)
        pcm = bytes(FRAME_BYTES * 2)
        self.assertEqual(bridge.send_tts_audio(pcm, session_id="call-1"), 0)
        bridge.enable("call-1")
        self.assertEqual(bridge.send_tts_audio(pcm, session_id="call-1"), 0)
        self.assertTrue(bridge.bind_transport("call-1",
                                               lambda frame: sent.append(frame) or True))
        self.assertEqual(bridge.send_tts_audio(pcm, session_id="call-2"), 0)
        self.assertEqual(bridge.send_tts_audio(pcm, session_id="call-1"), 2)
        self.assertEqual(len(sent), 2)
        bridge.disable()

    def test_disable_revokes_both_directions_and_clears_session(self):
        sent = []
        bridge = JarvisAudioBridge(lambda frame: None)
        bridge.enable("call-1")
        bridge.bind_transport("call-1", lambda frame: sent.append(frame) or True)
        self.assertTrue(bridge.disable(session_id="call-1"))
        self.assertFalse(bridge.enabled)
        self.assertIsNone(bridge.session_id)
        self.assertEqual(bridge.feed_remote_audio(
            bytes(FRAME_BYTES), session_id="call-1"), 0)
        self.assertEqual(bridge.send_tts_audio(
            bytes(FRAME_BYTES), session_id="call-1"), 0)

    def test_rejects_malformed_pcm(self):
        bridge = JarvisAudioBridge(lambda frame: None)
        bridge.enable("call-1")
        with self.assertRaises(ValueError):
            bridge.feed_remote_audio(b"odd", session_id="call-1")
        with self.assertRaises(ValueError):
            bridge.send_tts_audio(b"odd", session_id="call-1")
        bridge.disable()


if __name__ == "__main__":
    unittest.main()
