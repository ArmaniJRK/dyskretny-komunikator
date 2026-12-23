"""Rozpoznawanie mowy po polsku: livekit-plugins-moses 0.2.0.

Silnik ustawiany parametrem ``language="pl"``. Krótkie wypowiedzi
rozpoznane najpierw jako angielskie są dekodowane ponownie po polsku —
przydatne przy krótkich komendach typu „rozlacz”.

Uwaga: to usługa hostowana (w Niemczech, wymaga klucza API i sieci),
w przeciwieństwie do offline'owego Voska. Wybierana świadomie flagą
``--asr-engine moses`` (kategoria cloud_stt bramki zgody nadawcy;
zgoda wylacz zatrzymuje wysyłkę audio mikrofonu); domyślnym
silnikiem ASR zostaje Vosk.
Klucz API: zmienna środowiskowa MOSES_API_KEY. Bez zainstalowanego
pakietu albo bez klucza moduł zgłasza niedostępność, a program działa
dalej na komendach wpisywanych / Vosku.
"""

from __future__ import annotations

import os

MOSES_LANGUAGE = "pl"
SHORT_UTTERANCE_WORDS = 3
SHORT_UTTERANCE_SECONDS = 2.0
SAMPLE_RATE = 16_000

# Komendy, które krótkie dekodowanie angielskie najczęściej psuje.
POLISH_COMMAND_WORDS = {
    "rozlacz", "odbierz", "odrzuc", "polacz", "zadzwon", "ksiazka",
    "wyjdz", "dodaj", "usun", "oznacz", "odznacz", "powiedz", "nadaj",
    "koniec", "wycisz", "wlacz", "zgoda", "transmisja",
}


def moses_available(api_key: str | None = None) -> bool:
    if not (api_key or os.environ.get("MOSES_API_KEY")):
        return False
    try:
        import livekit.plugins.moses  # noqa: F401
    except Exception:
        return False
    return True


def _normalize(text: str) -> str:
    import unicodedata
    text = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    return "".join(c for c in text if not unicodedata.combining(c))


def looks_like_polish_command(text: str) -> bool:
    words = _normalize(text).replace(".", " ").split()
    return bool(words) and words[0] in POLISH_COMMAND_WORDS


class MosesRecognizer:
    """STT Moses z polskim dekodowaniem krótkich wypowiedzi.

    ``client`` można wstrzyknąć (testy / własny transport): obiekt
    z metodą ``transcribe(pcm, language) -> str``. Bez niego używany
    jest livekit-plugins-moses, jeśli zainstalowany i jest klucz API.
    """

    def __init__(self, *, language: str = MOSES_LANGUAGE,
                 api_key: str | None = None, client=None) -> None:
        self.language = language
        self._api_key = api_key or os.environ.get("MOSES_API_KEY")
        self._client = client
        if self._client is None and moses_available(self._api_key):
            from livekit.plugins import moses
            self._client = moses.STT(language=language,
                                     api_key=self._api_key)

    @property
    def available(self) -> bool:
        return self._client is not None

    def _transcribe_once(self, pcm: bytes, language: str) -> str:
        transcribe = getattr(self._client, "transcribe", None)
        if transcribe is None:
            raise RuntimeError(
                "Klient Moses nie ma metody transcribe(pcm, language).")
        return str(transcribe(pcm, language=language) or "").strip()

    def transcribe(self, pcm: bytes) -> str | None:
        """Rozpoznaje wypowiedź PCM16 16 kHz mono.

        Najpierw dekodowanie wstępne; krótka wypowiedź, która nie
        wygląda na polską komendę (typowy objaw rozpoznania jako
        angielski), jest dekodowana ponownie z language="pl".
        """
        if self._client is None:
            return None
        seconds = len(pcm) / 2 / SAMPLE_RATE
        text = self._transcribe_once(pcm, self.language)
        short = (seconds <= SHORT_UTTERANCE_SECONDS
                 or len(text.split()) <= SHORT_UTTERANCE_WORDS)
        if short and text and not looks_like_polish_command(text):
            polish = self._transcribe_once(pcm, MOSES_LANGUAGE)
            if polish:
                return polish
        return text or None

    def feed(self, pcm: bytes) -> str | None:
        """Zgodność z interfejsem SpeechCommandRecognizer (Vosk)."""
        return self.transcribe(pcm)
