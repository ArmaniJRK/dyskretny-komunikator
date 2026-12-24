"""Jawis audio bridge: opt-in, per-session PCM adapter for WebRTC.

The bridge is deliberately transport- and agent-agnostic. Jarvis supplies
an on_audio_frame callback (local STT/agent input); the communicator binds
a send_audio_frame callback (TTS output into the active WebRTC call).
Nothing starts until enable(session_id) is called by an explicit user action.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable

SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2
FRAME_MS = 20
FRAME_BYTES = SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH * FRAME_MS // 1000
_STOP = object()


class JarvisAudioBridge:
    """Bounded, opt-in bridge between a call's PCM and Jarvis voice runtime.

    on_audio_frame receives 20 ms PCM16LE mono 16 kHz frames on a worker
    thread. send_audio_frame is bound by the active WebRTC transport and is
    used only for explicitly submitted TTS frames. The bridge never opens a
    microphone, records audio, or performs network access.
    """

    def __init__(self, on_audio_frame: Callable[[bytes], None], *,
                 queue_frames: int = 25) -> None:
        if not callable(on_audio_frame):
            raise TypeError("on_audio_frame musi być callbackiem.")
        if not isinstance(queue_frames, int) or queue_frames < 1:
            raise ValueError("queue_frames musi być dodatnią liczbą całkowitą.")
        self._on_audio_frame = on_audio_frame
        self._queue_frames = queue_frames
        self._queue: queue.Queue = queue.Queue(maxsize=queue_frames)
        self._lock = threading.RLock()
        self._enabled = False
        self._session_id: str | None = None
        self._send_audio_frame: Callable[[bytes], bool] | None = None
        self._pending = bytearray()
        self._worker: threading.Thread | None = None
        self.last_error: str | None = None
        self.dropped_frames = 0

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def session_id(self) -> str | None:
        with self._lock:
            return self._session_id

    def enable(self, session_id: str) -> bool:
        """Enable AI audio for exactly one accepted call; explicit user action."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id musi być niepustym tekstem.")
        with self._lock:
            if self._enabled:
                return self._session_id == session_id
            self._session_id = session_id
            self._enabled = True
            self._pending.clear()
            self.last_error = None
            self._worker = threading.Thread(
                target=self._run, name="jarvis-audio-bridge", daemon=True)
            self._worker.start()
        return True

    def bind_transport(self, session_id: str,
                       send_audio_frame: Callable[[bytes], bool]) -> bool:
        """Bind TTS output to the active call; does not enable the bridge."""
        if not callable(send_audio_frame):
            raise TypeError("send_audio_frame musi być callbackiem.")
        with self._lock:
            if not self._enabled or self._session_id != session_id:
                return False
            self._send_audio_frame = send_audio_frame
            return True

    def feed_remote_audio(self, pcm: bytes, *, session_id: str) -> int:
        """Queue remote call audio for local STT; returns accepted frame count."""
        if not isinstance(pcm, (bytes, bytearray, memoryview)):
            raise TypeError("PCM musi być bytes-like.")
        data = bytes(pcm)
        if len(data) % SAMPLE_WIDTH:
            raise ValueError("PCM16 wymaga parzystej liczby bajtów.")
        with self._lock:
            if not self._enabled or self._session_id != session_id:
                return 0
            self._pending.extend(data)
            accepted = 0
            while len(self._pending) >= FRAME_BYTES:
                frame = bytes(self._pending[:FRAME_BYTES])
                del self._pending[:FRAME_BYTES]
                try:
                    self._queue.put_nowait(frame)
                except queue.Full:
                    # Prefer fresh speech over stale audio and bound latency.
                    try:
                        self._queue.get_nowait()
                        self.dropped_frames += 1
                    except queue.Empty:
                        pass
                    try:
                        self._queue.put_nowait(frame)
                    except queue.Full:
                        self.dropped_frames += 1
                        continue
                accepted += 1
            return accepted

    def send_tts_audio(self, pcm: bytes, *, session_id: str) -> int:
        """Send Jarvis-generated PCM into this call; never sends if disabled."""
        if not isinstance(pcm, (bytes, bytearray, memoryview)):
            raise TypeError("PCM musi być bytes-like.")
        data = bytes(pcm)
        if len(data) % SAMPLE_WIDTH:
            raise ValueError("PCM16 wymaga parzystej liczby bajtów.")
        sent = 0
        for offset in range(0, len(data), FRAME_BYTES):
            frame = data[offset:offset + FRAME_BYTES]
            if not frame:
                continue
            with self._lock:
                if (not self._enabled or self._session_id != session_id
                        or self._send_audio_frame is None):
                    break
                sender = self._send_audio_frame
            try:
                if sender(frame):
                    sent += 1
                else:
                    break
            except Exception as exc:
                self.last_error = str(exc)
                break
        return sent

    def disable(self, *, session_id: str | None = None) -> bool:
        """Immediately close the session gate and discard queued audio."""
        with self._lock:
            if not self._enabled:
                return False
            if session_id is not None and session_id != self._session_id:
                return False
            self._enabled = False
            self._send_audio_frame = None
            self._pending.clear()
            worker = self._worker
            self._worker = None
            while True:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
            try:
                self._queue.put_nowait(_STOP)
            except queue.Full:
                pass
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=1.0)
        with self._lock:
            self._session_id = None
        return True

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is _STOP:
                return
            with self._lock:
                if not self._enabled:
                    continue
            try:
                self._on_audio_frame(item)
            except Exception as exc:
                self.last_error = str(exc)

    def close(self) -> None:
        self.disable()
