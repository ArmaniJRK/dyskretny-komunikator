"""Izolacja głosu na żywo: HarmoChrono przed VAD/STT/PTT.

Biblioteki ``harmochrono`` oraz ``livekit-plugins-harmochrono``:
strumieniowy izolator głosu 16/48 kHz działający lokalnie na CPU
(czysty ONNX, bez PyTorcha i bez chmury), tłumiący głosy osób
postronnych, pogłos i hałas ulicy. W komunikatorze czyści dźwięk
z mikrofonu przed rozpoznawaniem komend i przed nadawaniem PTT.

Uwaga: model wybiera mowę na pierwszym planie na podstawie wskazówek
akustycznych — nie uwierzytelnia mówcy i nie gwarantuje, że zachowa
konkretny głos, więc weryfikacja profilu głosu właściciela nadal jest
potrzebna. Kod/wtyczka Apache-2.0, wagi modelu CC-BY-NC-SA-4.0
(badania/użytek niekomercyjny).

Bez zainstalowanego pakietu izolator przepuszcza dźwięk bez zmian
i zgłasza ``available == False`` — program działa dalej.
"""

from __future__ import annotations

SUPPORTED_SAMPLE_RATES = (16_000, 48_000)


def harmochrono_available() -> bool:
    try:
        import harmochrono  # noqa: F401
    except Exception:
        return False
    return True


class VoiceIsolator:
    """Czyści ramki PCM16 mono; backend można wstrzyknąć (testy).

    Backend: obiekt z metodą ``process(pcm: bytes) -> bytes`` albo
    callable o tej samej sygnaturze.
    """

    def __init__(self, *, sample_rate: int = 16_000, backend=None) -> None:
        if sample_rate not in SUPPORTED_SAMPLE_RATES:
            raise ValueError(
                f"HarmoChrono obsługuje 16/48 kHz, nie {sample_rate} Hz.")
        self.sample_rate = sample_rate
        self._backend = backend
        if self._backend is None and harmochrono_available():
            import harmochrono
            factory = getattr(harmochrono, "VoiceIsolator", None) \
                or getattr(harmochrono, "Isolator", None)
            if factory is not None:
                self._backend = factory(sample_rate=sample_rate)

    @property
    def available(self) -> bool:
        return self._backend is not None

    def process(self, pcm: bytes) -> bytes:
        """Zwraca oczyszczoną ramkę; bez backendu — oryginał bez zmian."""
        if self._backend is None or not pcm:
            return pcm
        process = getattr(self._backend, "process", None) or self._backend
        cleaned = process(pcm)
        return bytes(cleaned) if cleaned else pcm
