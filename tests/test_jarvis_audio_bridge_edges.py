"""Edge-case tests for the Jarvis PCM bridge."""

import threading
import unittest

from jarvis_audio_bridge import FRAME_BYTES, JarvisAudioBridge


class JarvisAudioBridgeEdgeTests(unittest.TestCase):
    def test_partial_input_is_buffered_until_a_full_frame_exists(self):
        received = []
        bridge = JarvisAudioBridge(received.append)
        bridge.enable("call-a")
        try:
            frame = bytes([7]) * FRAME_BYTES
            self.assertEqual(bridge.feed_remote_audio(
                frame[:320], session_id="call-a"), 0)
            self.assertEqual(bridge.feed_remote_audio(
                frame[320:], session_id="call-a"), 1)
            event = threading.Event()
            # The callback is asynchronous; wait on a separate marker frame.
            self.assertEqual(bridge.feed_remote_audio(
                bytes(FRAME_BYTES), session_id="call-a"), 1)
            self.assertTrue(_wait_for_frames(received, 2))
            self.assertEqual(received[0], frame)
            self.assertEqual(len(received[1]), FRAME_BYTES)
        finally:
            bridge.close()

    def test_queue_is_bounded_and_drops_oldest_frame(self):
        entered = threading.Event()
        release = threading.Event()
        delivered = []

        def consume(frame):
            delivered.append(frame)
            if len(delivered) == 1:
                entered.set()
                release.wait(1.0)

        bridge = JarvisAudioBridge(consume, queue_frames=1)
        first = bytes([1]) * FRAME_BYTES
        second = bytes([2]) * FRAME_BYTES
        third = bytes([3]) * FRAME_BYTES
        bridge.enable("call-a")
        try:
            bridge.feed_remote_audio(first, session_id="call-a")
            self.assertTrue(entered.wait(1.0))
            bridge.feed_remote_audio(second, session_id="call-a")
            bridge.feed_remote_audio(third, session_id="call-a")
            self.assertEqual(bridge.dropped_frames, 1)
            release.set()
            self.assertTrue(_wait_for_frames(delivered, 2))
            self.assertEqual(delivered, [first, third])
        finally:
            release.set()
            bridge.close()

    def test_transport_failure_stops_tts_delivery(self):
        calls = []

        def fail(frame):
            calls.append(frame)
            return False

        bridge = JarvisAudioBridge(lambda frame: None)
        bridge.enable("call-a")
        try:
            self.assertTrue(bridge.bind_transport("call-a", fail))
            sent = bridge.send_tts_audio(
                bytes(FRAME_BYTES * 3), session_id="call-a")
            self.assertEqual(sent, 0)
            self.assertEqual(len(calls), 1)
        finally:
            bridge.close()

    def test_old_session_cannot_rebind_or_send_after_reenable(self):
        sent = []
        bridge = JarvisAudioBridge(lambda frame: None)
        bridge.enable("call-a")
        try:
            bridge.disable(session_id="call-a")
            bridge.enable("call-b")
            self.assertFalse(bridge.bind_transport(
                "call-a", lambda frame: sent.append(frame) or True))
            self.assertTrue(bridge.bind_transport(
                "call-b", lambda frame: sent.append(frame) or True))
            self.assertEqual(bridge.send_tts_audio(
                bytes(FRAME_BYTES), session_id="call-a"), 0)
            self.assertEqual(bridge.send_tts_audio(
                bytes(FRAME_BYTES), session_id="call-b"), 1)
            self.assertEqual(len(sent), 1)
        finally:
            bridge.close()


def _wait_for_frames(frames, count):
    event = threading.Event()
    # Polling is bounded and used only to await the worker callback.
    for _ in range(100):
        if len(frames) >= count:
            return True
        event.wait(0.01)
    return len(frames) >= count


if __name__ == "__main__":
    unittest.main()
