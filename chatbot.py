#!/usr/bin/env python3
"""
Chatbot jako osobny, wyraźnie oznaczony kontakt-bot (np. DeepSeek).

Zasady, egzekwowane w kodzie, nie tylko opisane:

- Chatbot to bot, nie człowiek i nie znajomy z książki adresowej.
  Ma stałe id "chatbot" i etykietę "Chatbot (bot, nie człowiek)";
  relation="bot" w książce nie daje prawa połączenia user-to-user
  (require_friend dalej odrzuca bota jak każdego nie-znajomego).
- Domyślnie wyłączony. Włącza go tylko właściciel lokalny systemu
  komendą `chatbot wlacz`; rozmowa tylko z inicjatywy użytkownika
  (`wiadomosc do chatbota <tekst>`, `mysl do chatbota <tekst>`,
  `chatbot <tekst>`). Bot nigdy nie dzwoni ani nie pisze pierwszy:
  w tym module nie ma żadnego API inicjowania rozmowy przez bota.
- Bot nie ma dostępu do książki adresowej, lokalizacji ani innych
  rozmów: backend dostaje wyłącznie tekst użytkownika i historię
  tej jednej rozmowy z botem, trzymaną tylko w pamięci sesji
  i czyszczoną przy wyłączeniu/rozłączeniu.
- Odpowiedź jest zawsze oznaczona jako chatbot i wypowiadana
  głosem systemowym (system_tts), nigdy sklonowanym głosem
  użytkownika — bot nie udaje człowieka.
- Wysyłka do chatbota to transmisja wychodząca: obowiązuje bramka
  zgody nadawcy (sender_consent.py). Jawna komenda do bota jest
  zgodą na dokładnie tę jedną wiadomość (token jednorazowy
  związany z treścią i odbiorcą "chatbot"); bez tokenu nic nie
  wychodzi, także po `zgoda wylacz`.
- Prywatność: treść wysłana do DeepSeek albo innego API zgodnego
  z OpenAI idzie do zewnętrznego dostawcy i podlega jego zasadom.
  Lokalny Ollama zostaje na urządzeniu użytkownika. Klucz API
  pochodzi wyłącznie ze zmiennej środowiskowej użytkownika,
  nigdy nie jest zapisywany w repo, paczkach, logach ani
  telemetrii. Telemetria widzi co najwyżej typ zdarzenia
  i przedział długości, bez treści i bez klucza.

Backendy (bez nowych zależności, HTTP przez urllib):
- DeepSeek: API zgodne z OpenAI, DEEPSEEK_API_KEY, model
  domyślnie deepseek-chat (DEEPSEEK_MODEL), endpoint
  https://api.deepseek.com (DEEPSEEK_BASE_URL).
- Generyczny endpoint zgodny z OpenAI: OPENAI_API_KEY,
  OPENAI_BASE_URL, OPENAI_MODEL albo COMMUNICATOR_CHATBOT_MODEL.
- Ollama lokalnie (offline): COMMUNICATOR_CHATBOT_PROVIDER=ollama,
  OLLAMA_HOST (domyślnie http://127.0.0.1:11434), OLLAMA_MODEL
  (domyślnie llama3.2:3b).
Wybór dostawcy: COMMUNICATOR_CHATBOT_PROVIDER=deepseek|openai|ollama;
bez niego wygrywa ten, którego klucz/konfiguracja jest ustawiona
(DeepSeek, potem OpenAI, potem Ollama, gdy ustawiono OLLAMA_MODEL
albo OLLAMA_HOST). Bez klucza/endpointu chatbot jest niedostępny
z jasnym powodem, a komunikator działa jak dotychczas.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol

from sender_consent import ConsentDenied, SenderConsentGate

CHATBOT_ID = "chatbot"
CHATBOT_LABEL = "Chatbot (bot, nie człowiek)"
CHATBOT_DISPLAY_NAME = "Chatbot (bot)"
CHATBOT_VOICE = "system_tts"  # nigdy sklonowany głos użytkownika
MAX_CHATBOT_MESSAGE_CHARS = 1000
MAX_CHATBOT_HISTORY_MESSAGES = 20

PROVIDER_DEEPSEEK = "deepseek"
PROVIDER_OPENAI = "openai"
PROVIDER_OLLAMA = "ollama"
PROVIDER_FAKE = "fake"
KNOWN_PROVIDERS = (PROVIDER_DEEPSEEK, PROVIDER_OPENAI, PROVIDER_OLLAMA)

ENV_PROVIDER = "COMMUNICATOR_CHATBOT_PROVIDER"
ENV_MODEL = "COMMUNICATOR_CHATBOT_MODEL"
DEEPSEEK_DEFAULT_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_DEFAULT_MODEL = "deepseek-chat"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
OLLAMA_DEFAULT_HOST = "http://127.0.0.1:11434"
OLLAMA_DEFAULT_MODEL = "llama3.2:3b"

SYSTEM_PROMPT = (
    "Jesteś chatbotem w dyskretnym komunikatorze głosowym. "
    "Nie jesteś człowiekiem i nie udawaj człowieka. Odpowiadaj "
    "krótko i rzeczowo, w języku użytkownika. Nie masz dostępu "
    "do książki adresowej, lokalizacji ani innych rozmów "
    "użytkownika i nie twierdź, że masz.")

EXTERNAL_PROVIDER_WARNING = (
    "Uwaga: treść wysłana do chatbota idzie do zewnętrznego "
    "dostawcy API i podlega jego zasadom prywatności. "
    "Lokalny Ollama zostaje na Twoim urządzeniu.")
LOCAL_PROVIDER_NOTE = (
    "Chatbot działa lokalnie (np. Ollama): treść rozmowy "
    "zostaje na Twoim urządzeniu.")


class ChatbotError(RuntimeError):
    """Błąd backendu chatbota (bez klucza i bez treści w komunikacie)."""


@dataclass(frozen=True)
class ChatbotReply:
    """Odpowiedź bota: zawsze oznaczona, głos systemowy."""

    text: str
    provider: str
    model: str
    label: str = CHATBOT_LABEL
    voice: str = CHATBOT_VOICE
    is_bot: bool = True

    def formatted(self) -> str:
        return f"{self.label}: {self.text}"


class ChatbotBackend(Protocol):
    """Backend chatbota: dostaje tylko historię rozmowy z botem."""

    provider: str
    model: str
    external: bool  # True: treść idzie do zewnętrznego dostawcy

    def reply(self, messages: list[dict]) -> str:
        ...


def _post_json(url: str, payload: dict, *, api_key: str | None = None,
               timeout: float = 30.0) -> dict:
    """POST JSON przez urllib. Klucz tylko w nagłówku, nigdy w błędzie."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json"})
    if api_key:
        request.add_header("Authorization", f"Bearer {api_key}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise ChatbotError(
            f"Chatbot: dostawca API odrzucił zapytanie "
            f"(HTTP {exc.code}). Sprawdź klucz i model.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ChatbotError(
            "Chatbot: brak połączenia z dostawcą API "
            f"({type(exc).__name__}).") from None
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ChatbotError(
            "Chatbot: dostawca API zwrócił nieprawidłową odpowiedź."
        ) from None
    if not isinstance(parsed, dict):
        raise ChatbotError(
            "Chatbot: dostawca API zwrócił nieprawidłową odpowiedź.")
    return parsed


class OpenAICompatibleBackend:
    """DeepSeek i generyczne API zgodne z OpenAI (/chat/completions)."""

    external = True

    def __init__(self, *, provider: str, api_key: str, model: str,
                 base_url: str, timeout: float = 30.0,
                 opener=None) -> None:
        self.provider = provider
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._api_key = api_key
        self._opener = opener  # do testów: callable(url, payload, key)

    def __repr__(self) -> str:  # klucz nigdy w logach/statusie
        return (f"OpenAICompatibleBackend(provider={self.provider!r}, "
                f"model={self.model!r})")

    def reply(self, messages: list[dict]) -> str:
        url = f"{self.base_url}/chat/completions"
        payload = {"model": self.model, "messages": messages,
                   "stream": False}
        if self._opener is not None:
            data = self._opener(url, payload, self._api_key)
        else:
            data = _post_json(url, payload, api_key=self._api_key,
                              timeout=self.timeout)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ChatbotError(
                "Chatbot: odpowiedź API bez treści wiadomości.") from None
        return _clean_reply(content)


class OllamaBackend:
    """Lokalny Ollama (/api/chat): treść zostaje na urządzeniu."""

    provider = PROVIDER_OLLAMA
    external = False

    def __init__(self, *, model: str, host: str = OLLAMA_DEFAULT_HOST,
                 timeout: float = 60.0, opener=None) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout = timeout
        self._opener = opener

    def __repr__(self) -> str:
        return f"OllamaBackend(model={self.model!r})"

    def reply(self, messages: list[dict]) -> str:
        url = f"{self.host}/api/chat"
        payload = {"model": self.model, "messages": messages,
                   "stream": False}
        if self._opener is not None:
            data = self._opener(url, payload, None)
        else:
            data = _post_json(url, payload, timeout=self.timeout)
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError):
            raise ChatbotError(
                "Chatbot: odpowiedź Ollama bez treści wiadomości."
            ) from None
        return _clean_reply(content)


class FakeChatbotBackend:
    """Fałszywy backend do testów: bez sieci, deterministyczny."""

    provider = PROVIDER_FAKE
    external = False

    def __init__(self, reply_text: str = "Cześć, tu chatbot.",
                 model: str = "fake-1") -> None:
        self.model = model
        self.reply_text = reply_text
        self.calls: list[list[dict]] = []

    def reply(self, messages: list[dict]) -> str:
        self.calls.append([dict(m) for m in messages])
        return self.reply_text


def _clean_reply(content) -> str:
    text = str(content or "").strip()
    if not text:
        raise ChatbotError("Chatbot: pusta odpowiedź dostawcy API.")
    return text[:MAX_CHATBOT_MESSAGE_CHARS]


def backend_from_env(env=None) -> tuple[object | None, str]:
    """Backend z konfiguracji użytkownika albo (None, powód).

    Klucze tylko ze zmiennych środowiskowych; powód niedostępności
    nigdy nie zawiera klucza ani treści.
    """
    env = os.environ if env is None else env
    provider = (env.get(ENV_PROVIDER) or "").strip().lower()
    if provider and provider not in KNOWN_PROVIDERS:
        return None, (f"nieznany dostawca chatbota {provider!r} "
                      f"({ENV_PROVIDER}=deepseek|openai|ollama)")

    if provider in ("", PROVIDER_DEEPSEEK) \
            and env.get("DEEPSEEK_API_KEY"):
        return OpenAICompatibleBackend(
            provider=PROVIDER_DEEPSEEK,
            api_key=env["DEEPSEEK_API_KEY"],
            model=(env.get(ENV_MODEL) or env.get("DEEPSEEK_MODEL")
                   or DEEPSEEK_DEFAULT_MODEL),
            base_url=(env.get("DEEPSEEK_BASE_URL")
                      or DEEPSEEK_DEFAULT_BASE_URL)), ""
    if provider == PROVIDER_DEEPSEEK:
        return None, ("brak klucza DeepSeek: ustaw DEEPSEEK_API_KEY "
                      "w środowisku (klucz nigdy w repo)")

    if provider in ("", PROVIDER_OPENAI) and env.get("OPENAI_API_KEY"):
        model = env.get(ENV_MODEL) or env.get("OPENAI_MODEL")
        if not model:
            return None, ("brak modelu dla endpointu zgodnego "
                          "z OpenAI: ustaw OPENAI_MODEL albo "
                          f"{ENV_MODEL}")
        return OpenAICompatibleBackend(
            provider=PROVIDER_OPENAI,
            api_key=env["OPENAI_API_KEY"],
            model=model,
            base_url=(env.get("OPENAI_BASE_URL")
                      or OPENAI_DEFAULT_BASE_URL)), ""
    if provider == PROVIDER_OPENAI:
        return None, ("brak klucza API: ustaw OPENAI_API_KEY "
                      "w środowisku (klucz nigdy w repo)")

    if provider == PROVIDER_OLLAMA or env.get("OLLAMA_MODEL") \
            or env.get("OLLAMA_HOST"):
        return OllamaBackend(
            model=(env.get(ENV_MODEL) or env.get("OLLAMA_MODEL")
                   or OLLAMA_DEFAULT_MODEL),
            host=env.get("OLLAMA_HOST") or OLLAMA_DEFAULT_HOST), ""

    return None, ("brak konfiguracji chatbota: ustaw "
                  "DEEPSEEK_API_KEY (DeepSeek), OPENAI_API_KEY + "
                  "OPENAI_MODEL (inny endpoint zgodny z OpenAI) "
                  "albo COMMUNICATOR_CHATBOT_PROVIDER=ollama "
                  "(lokalnie, offline)")


@dataclass
class ChatbotSession:
    """
    Rozmowa właściciela lokalnego systemu z chatbotem.

    Domyślnie wyłączona. enable() włącza tylko właściciel;
    ask() działa wyłącznie z jawną komendą użytkownika i tokenem
    zgody nadawcy na dokładnie tę wiadomość. Historia żyje tylko
    w tej sesji i znika przy disable().
    """

    backend: object | None = None
    unavailable_reason: str = ""
    enabled: bool = False
    _history: list[dict] = field(default_factory=list)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    @classmethod
    def from_env(cls, env=None) -> "ChatbotSession":
        backend, reason = backend_from_env(env)
        return cls(backend=backend, unavailable_reason=reason)

    @property
    def available(self) -> bool:
        return self.backend is not None

    @property
    def external(self) -> bool:
        return bool(getattr(self.backend, "external", False))

    def status(self) -> dict:
        """Stan bez klucza, endpointu i treści: do GUI i komend."""
        with self._lock:
            return {
                "id": CHATBOT_ID,
                "label": CHATBOT_LABEL,
                "is_bot": True,
                "enabled": self.enabled,
                "available": self.available,
                "provider": getattr(self.backend, "provider", None),
                "model": getattr(self.backend, "model", None),
                "external": self.external,
                "voice": CHATBOT_VOICE,
                "history_messages": len(self._history),
                "reason": self.unavailable_reason or None,
            }

    def enable(self) -> str:
        """Włącza chatbota; zwraca ostrzeżenie do pokazania userowi."""
        with self._lock:
            self.enabled = True
            if not self.available:
                return (f"{CHATBOT_LABEL} włączony, ale niedostępny: "
                        f"{self.unavailable_reason}.")
            note = (EXTERNAL_PROVIDER_WARNING if self.external
                    else LOCAL_PROVIDER_NOTE)
            return (f"{CHATBOT_LABEL} włączony "
                    f"({self.backend.provider}, {self.backend.model}). "
                    f"Bot nie pisze pierwszy; rozmowa tylko Twoją "
                    f"komendą. {note}")

    def disable(self) -> None:
        """Wyłącza chatbota i czyści historię rozmowy z sesji."""
        with self._lock:
            self.enabled = False
            self._history.clear()

    def clear_history(self) -> None:
        """Czyści historię rozmowy z botem (rozłączenie/zgoda wylacz)."""
        with self._lock:
            self._history.clear()

    def history(self) -> list[dict]:
        with self._lock:
            return [dict(m) for m in self._history]

    def ask(self, text: str, *, consent_gate: SenderConsentGate,
            consent_token) -> ChatbotReply:
        """
        Jedna wiadomość użytkownika do bota i jego odpowiedź.

        Wymaga: chatbot włączony przez właściciela, backend
        dostępny i token zgody nadawcy na dokładnie tę treść do
        odbiorcy "chatbot". Bez tego nic nie wychodzi.
        """
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Pusta wiadomość do chatbota.")
        if len(cleaned) > MAX_CHATBOT_MESSAGE_CHARS:
            raise ValueError(
                f"Wiadomość do chatbota za długa (maks. "
                f"{MAX_CHATBOT_MESSAGE_CHARS} znaków).")
        with self._lock:
            if not self.enabled:
                raise PermissionError(
                    f"{CHATBOT_LABEL} jest wyłączony. Włącz go "
                    "komendą: chatbot wlacz")
            if not self.available:
                raise ChatbotError(
                    f"Chatbot niedostępny: {self.unavailable_reason}.")
            # Bramka zgody nadawcy: jawna komenda = zgoda na tę
            # jedną wiadomość do bota. Token jest jednorazowy.
            consent_gate.require_explicit(
                consent_token, "chatbot", peer_id=CHATBOT_ID,
                payload=cleaned)
            messages = [{"role": "system", "content": SYSTEM_PROMPT},
                        *self._history,
                        {"role": "user", "content": cleaned}]
            reply_text = self.backend.reply(messages)
            self._history.append({"role": "user", "content": cleaned})
            self._history.append(
                {"role": "assistant", "content": reply_text})
            # Historia tylko w sesji i z limitem: starsze wiadomości
            # wypadają, nic nie jest zapisywane na dysk.
            del self._history[:-MAX_CHATBOT_HISTORY_MESSAGES]
            return ChatbotReply(
                text=reply_text,
                provider=getattr(self.backend, "provider", "chatbot"),
                model=getattr(self.backend, "model", ""))
