#!/usr/bin/env python3
"""
Dyskretny komunikator głosowy PTT (prototyp).

Przeznaczenie: rozmowa osób, które świadomie używają mikrofonu oraz
słuchawki/wkładki (np. z przewodnictwem kostnym). To nie jest urządzenie
do nadawania dźwięku do cudzej głowy.

REGUŁA POŁĄCZEŃ USER-TO-USER:
    Połączenie jest możliwe wyłącznie z użytkownikiem, który jest
    zdefiniowany w książce adresowej jako znajomy
    (relation="friend" oraz enabled=true).

    - użytkownik nieobecny w książce adresowej -> brak połączenia,
    - relation="acquaintance" albo "blocked"   -> brak połączenia,
    - enabled=false                            -> brak połączenia,
    - pakiet przychodzący od kogoś innego niż wybrany znajomy
      jest odrzucany przed odszyfrowaniem.

REGUŁA SWOBODNEGO ZARZĄDZANIA POŁĄCZENIEM:
    Każdy użytkownik może sam inicjować połączenie i sam je zakończyć
    w dowolnym momencie. Domyślnie każdy jest w stanie disabled:
    brak połączenia audio i wyłączony mikrofon. Wyjątkiem jest tryb
    "nie przeszkadzać" (DND) oraz zwykły stan disabled przy połączeniu
    przychodzącym od znajomego: słychać wtedy tylko dzwoneczek,
    a użytkownik może połączenie zaakceptować albo odrzucić. Audio
    płynie dopiero po akceptacji.

Tor audio:
    mikrofon -> PCM16 16 kHz mono -> AES-256-GCM -> UDP
    UDP -> kontrola książki adresowej -> AES-256-GCM -> jitter buffer
        -> słuchawka

REGUŁA WŁAŚCICIELA LOKALNEGO:
    Właściciel/root jest zawsze lokalny: każdy użytkownik u siebie
    jest tym "Armanim", czyli ma prawdziwe ROOT_PERMISSION tylko we
    własnym systemie i zarządza tylko własną książką, zgodami
    i transmisjami. Nie ma globalnego Armaniego nad innymi; wpis
    innego użytkownika w cudzej książce nie ma żadnej władzy nad
    cudzym systemem, a administracji się nie przekazuje.

REGUŁA ZGODY NADAWCY:
    Żadna transmisja wychodząca bez zgody właściciela lokalnego
    systemu (sender_consent.py). Jawna komenda (zadzwon, mysl,
    powiedz, wiadomosc) to zgoda na tę jedną transmisję.
    Automatyczne/w tle (ponowna wysyłka, kolejna osoba z polacz all,
    prezencja, telemetria, XCAP, lokalizacja, myśli ze źródła
    w tle, Mindshare) wymaga osobnego świadomego włączenia
    (zgoda wlacz), domyślnie wyłączone; zgoda wylacz natychmiast
    zatrzymuje wysyłki w tle i czyści kolejkę myśli.

REGUŁA CHATBOTA:
    Chatbot (np. DeepSeek, inny endpoint zgodny z OpenAI albo
    lokalny Ollama) to osobny kontakt-bot w książce, nie człowiek
    i nie znajomy: relation="bot", domyślnie wyłączony, włącza go
    tylko właściciel lokalny (chatbot wlacz), rozmowa tylko jego
    komendą (wiadomosc/mysl do chatbota <tekst>). Bot nigdy nie
    dzwoni ani nie pisze pierwszy, nie ma dostępu do książki,
    lokalizacji ani innych rozmów, a odpowiedź jest oznaczona
    jako chatbot i idzie głosem systemowym, nie sklonowanym
    głosem użytkownika. Treść wysłana do zewnętrznego API idzie
    do jego dostawcy; Ollama lokalnie zostaje na urządzeniu.
    Klucz API tylko ze zmiennej środowiskowej, nigdy w repo.

REGUŁA RTT (REAL-TIME TEXT):
    Tekst na żywo znak po znaku w zaakceptowanym połączeniu ze
    znajomym, jak opcja połączeń RTT w telefonie (rtt.py, wzorzec
    RFC 4103, własna implementacja w protokole komunikatora, nie
    zgodność z operatorem). Domyślnie wyłączony u obu stron;
    jawne rtt wlacz to zgoda nadawcy na ten strumień, odbiorca
    i nadawca wyłączają w każdej chwili (rtt wylacz), historia
    tylko w sesji. Chatbot RTT nie dotyczy.

REGUŁA WEBRTC:
    Transport WebRTC (--transport webrtc, webrtc_transport.py,
    opcjonalny aiortc) do rozmów poza LAN: ICE przechodzi przez
    NAT, a STUN/TURN są tylko takie, jakie użytkownik sam poda
    (--stun-url/--turn-url albo zmienne COMMUNICATOR_STUN_URL /
    COMMUNICATOR_TURN_URL); żaden obcy serwer domyślnie.
    Sygnalizacja SDP/ICE idzie istniejącym szyfrowanym kanałem
    sesji tylko do znajomego i dopiero po akceptacji połączenia;
    bramka zgody nadawcy i kanał odbiorcy obowiązują. Bez aiortc
    komunikator działa jak dotychczas (UDP/Tor/Redis).

REGUŁA ID UŻYTKOWNIKA:
    Podstawowe ID użytkownika to adres sieciowy (MAC/IP/pager itd.),
    jak pager bez numeru telefonu: np. pager:1234567 (CAP code
    pagera, 1-7 cyfr). Numer telefonu jest tylko opcjonalnym
    alternatywnym ID (pole phone, format E.164): nigdy nie jest
    wymagany i nigdy nie zastępuje adresu sieciowego. Stary wpis
    network_id typu phone:/msisdn: jest przy wczytaniu przenoszony
    do pola phone, a network_id czyszczony. Sam numer telefonu
    obcego nie daje połączenia: działa tylko wyszukanie w książce
    właściciela i tylko dla friend+enabled.

Sterowanie w terminalu (litera albo krótka komenda-alias + Enter):
    ksiazka           wejdź do książki adresowej (przed połączeniem)
    w książce: polacz <id> | dodaj <id> | usun <id> |
               dodaj adres <id> <ID: MAC/IP/pager:/imsi:/iccid:/imei:> |
               dodaj telefon <id> <numer> | usun telefon <id> | wyjdz
    id telefon <numer>  własny numer jako alternatywne ID (zawsze;
                        "id telefon usun" czyści)
    a / odbierz       akceptuj połączenie przychodzące
    r / odrzuć        odrzuć połączenie przychodzące
    e / rozlacz       zakończ połączenie (działa w każdym stanie)
    d / dnd           włącz/wyłącz tryb "nie przeszkadzać"
    Enter / nadaj     włącz/wyłącz nadawanie PTT (po akceptacji)
    q / koniec        zakończ program
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import secrets
import heapq
import ipaddress
import json
import math
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import unicodedata
from array import array
from dataclasses import dataclass, field, replace as dataclass_replace
from enum import Enum
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from chatbot import (
    CHATBOT_DISPLAY_NAME,
    CHATBOT_ID,
    CHATBOT_LABEL,
    ChatbotError,
    ChatbotSession,
)
from opus_codec import OpusCodec
from rtt import RttChannel, RttError, RttFrame
from webrtc_transport import (
    WebRtcConfig, WebRtcError, WebRtcTransport, WebRtcUnavailable,
)
from piper_tts import PiperError, PiperTTS
from sender_consent import (
    CATEGORY_CALL_QUEUE,
    CATEGORY_CLOUD_STT,
    CATEGORY_PRESENCE,
    CATEGORY_RETRANSMISSION,
    CATEGORY_TELEMETRY,
    CATEGORY_THOUGHT_SOURCE,
    ConsentDenied,
    SenderConsentGate,
)
from telemetry import Telemetry, configure_telemetry, get_telemetry
from telemetry import length_bucket as telemetry_length_bucket
from voice_delivery import (
    CHANNEL_HEADPHONES,
    HeadphoneChannel,
    V2KChannel,
    VoiceDeliveryRouter,
    normalize_channel_name,
)
from thought_voice import (
    THOUGHT_QUEUE_LIMIT,
    THOUGHT_QUEUE_TIMEOUT_SECONDS,
    ThoughtDelivery,
    ThoughtVoicePipeline,
    TypedThoughtSource,
    validate_thought_text,
)
from voice_clone import (
    DEFAULT_SAMPLE_SECONDS,
    FishAudioVoice,
    has_default_voice,
    list_default_voices,
    load_default_voice,
    pcm_frames,
    record_default_voice_once,
)
from voice_profiles import (
    DEFAULT_VOICE_THRESHOLD,
    enroll_voice_profile,
    list_voice_profiles,
    load_voice_profile,
    record_voice_sample,
    verify_voice_sample,
)


# ---------------------------------------------------------------------------
# Definicje protokołu i kanału audio
# ---------------------------------------------------------------------------

MAGIC = b"V2K1"          # rozpoznawanie naszych pakietów UDP
VERSION = 4              # v4: nagłówek zawiera unikalny adres sieciowy nadawcy
# Właściciel/root jest zawsze lokalny: każdy użytkownik u siebie
# jest tym "Armanim" i ma prawdziwe ROOT_PERMISSION tylko we
# własnym systemie (self_user własnej książki). Nie ma globalnego
# roota nad innymi: wpis innego użytkownika w cudzej książce nie
# niesie żadnej władzy nad cudzym systemem.
ROOT_PERMISSION = "ROOT_PERMISSION"
# Historyczna nazwa uprawnień właściciela lokalnego ze starszych
# książek; przy wczytaniu mapowana na ROOT_PERMISSION właściciela
# lokalnego. W cudzej książce nie daje żadnej władzy.
FAKEROOT_PERMISSION = "FAKEROOT_PERMISSION"
WRITE_EXTERNAL_STORAGE = "WRITE_EXTERNAL_STORAGE"
KNOWN_PERMISSIONS = {ROOT_PERMISSION, FAKEROOT_PERMISSION,
                     WRITE_EXTERNAL_STORAGE}
LEGACY_PERMISSIONS: dict[str, str] = {
    FAKEROOT_PERMISSION: ROOT_PERMISSION,
}
NETWORK_ID_BYTES = 45    # najdłuższa tekstowa postać adresu IPv6
KIND_AUDIO = 0
KIND_CONTROL = 1
# Tylko komunikaty połączenia i wiadomości. Żadnych zdalnych komend
# ustawień: obcy nie ingeruje w cudzą książkę ani system.
CONTROL_TYPES = {"invite", "ringing", "accept", "reject", "busy", "end",
                 "message", "text", "text_ack", "rtt", "rtt_state",
                 "webrtc_signal"}
MAX_TEXT_MESSAGE_CHARS = 1000
SAMPLE_RATE = 16_000     # Hz; dla mowy to rozsądny kompromis
# Wybór backendu TTS dla myśli/powiedz (--tts / COMMUNICATOR_TTS).
TTS_CHOICES = ("auto", "piper", "system")
CHANNELS = 1             # mono
FRAME_MS = 20            # jedna ramka co 20 ms
SAMPLES_PER_FRAME = SAMPLE_RATE * FRAME_MS // 1000       # 320 próbek
PCM_FRAME_BYTES = SAMPLES_PER_FRAME * CHANNELS * 2       # PCM16 = 640 B
NONCE_BYTES = 12         # zalecana długość nonce dla AES-GCM
KEY_BYTES = 32           # AES-256
KDF_SALT = b"dyskretny-komunikator-v1"
KDF_ITERATIONS = 600_000
USER_ID_BYTES = 16
USER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,15}$")

# Definicje zbiorcze użytkowników:
#   all   = wszyscy (wszyscy aktywni znajomi z książki adresowej)
#   noone = nikt (pusty zbiór, brak połączenia z kimkolwiek)
# To zarezerwowane identyfikatory: nie można dodać użytkownika
# o id "all" ani "noone". Użycie: --user all, --user noone,
# komendy "polacz all" i "polacz noone".
USER_ALL = "all"      # wszyscy
USER_NOONE = "noone"  # nikt
RESERVED_USER_IDS = frozenset({USER_ALL, USER_NOONE, CHATBOT_ID})

# magic | wersja | rodzaj | nadawca | adres sieciowy | sesja | numer | czas
# | długość payloadu
HEADER = struct.Struct("!4sBB16s45s8sIQH")


@dataclass(frozen=True)
class ChannelConfig:
    """Parametry kanału głosowego."""

    sample_rate: int = SAMPLE_RATE
    channels: int = CHANNELS
    frame_ms: int = FRAME_MS
    jitter_packets: int = 5       # ok. 100 ms tolerancji na zmianę kolejności
    vad_threshold: float = 600.0  # domyślny próg VAD; 0 = wyłączony
    codec: str = "opus"           # "opus" (~24 kbit/s) albo "pcm"
    # Kanał dostarczenia głosu odbiorcy: "headphones" (słuchawki/
    # głośnik, działa dziś) albo "v2k" (interfejs pod przyszły
    # backend; bez backendu fallback na słuchawki).
    voice_delivery: str = CHANNEL_HEADPHONES
    # Backend syntezy myśli/powiedz: "auto" (lokalny Piper
    # z modelem sklonowanego głosu nadawcy -> Fish Audio ->
    # TTS systemowy -> tekst), "piper" (tylko Piper-klon, bez
    # chmury) albo "system" (tylko tekst + TTS systemowy).
    tts: str = "auto"


@dataclass(frozen=True)
class VoicePacket:
    """Odszyfrowany pakiet głosowy."""

    session_id: bytes
    sequence: int
    timestamp_ms: int
    pcm: bytes
    sender_id: str = "unknown"
    kind: int = KIND_AUDIO
    network_id: str = ""


# ---------------------------------------------------------------------------
# Krótkie komendy-aliasy (wypowiadane w myślach / wpisywane / do ASR)
# ---------------------------------------------------------------------------
#
# Każda komenda ma krótką literę i słowny alias. Alias wpisujesz w terminalu
# i potwierdzasz Enterem; te same frazy są gotowe pod przyszłe rozpoznawanie
# mowy z mikrofonu. Program nie czyta myśli — alias to tylko nazwa komendy.
#
#   c + Enter  ->  "polacz2user"   inicjuj połączenie ze znajomym
#   a + Enter  ->  "odbierz"       akceptuj połączenie przychodzące
#   r + Enter  ->  "odrzuć"        odrzuć połączenie przychodzące
#   e + Enter  ->  "rozlacz"       zakończ połączenie
#   d + Enter  ->  "dnd"           włącz/wyłącz "nie przeszkadzać"
#   Enter      ->  "nadaj"         nadawanie PTT (tylko po akceptacji)
#   q + Enter  ->  "koniec"        koniec programu

COMMAND_ALIASES: dict[str, tuple[str, ...]] = {
    "c": ("polacz2user", "polacz", "zadzwon", "dzwon"),
    "a": ("odbierz", "akceptuj", "przyjmij"),
    "r": ("odrzuc",),
    "e": ("rozlacz",),
    "d": ("dnd", "nieprzeszkadzac", "nie przeszkadzac", "cisza"),
    "": ("nadaj", "mow", "ptt"),
    "q": ("koniec", "zamknij"),
}

COMMAND_DESCRIPTIONS: dict[str, str] = {
    "c": "inicjuj połączenie ze znajomym",
    "a": "akceptuj połączenie przychodzące",
    "r": "odrzuć połączenie przychodzące",
    "e": "zakończ połączenie",
    "d": 'włącz/wyłącz tryb "nie przeszkadzać"',
    "": "nadawanie PTT (tylko po akceptacji)",
    "q": "koniec programu",
}


def normalize_command(text: str) -> str:
    """Normalizuje komendę: małe litery, bez ogonków, spacji i znaków."""
    text = text.strip().lower().replace("ł", "l")
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch))
    return "".join(ch for ch in without_marks if ch.isalnum())


_ALIAS_TO_COMMAND: dict[str, str] = {
    normalize_command(alias): command
    for command, aliases in COMMAND_ALIASES.items()
    for alias in aliases
}


def resolve_command(text: str) -> str | None:
    """
    Zamienia wpisaną komendę na kanoniczną literę.

    Przykłady: "polacz2user" -> "c", "Odbierz" -> "a", "odrzuć" -> "r",
    "rozlacz" -> "e", "dnd" -> "d", "nadaj" -> "" (PTT), "koniec" -> "q".
    Pusty tekst (sam Enter) zwraca "". Nieznana komenda zwraca None.
    """
    if not text.strip():
        return ""
    normalized = normalize_command(text)
    if normalized in COMMAND_ALIASES and normalized != "":
        return normalized
    return _ALIAS_TO_COMMAND.get(normalized)


def command_help_text() -> str:
    lines = []
    for command, aliases in COMMAND_ALIASES.items():
        key = command if command else "Enter"
        lines.append(f"  {key:<6} / {aliases[0]:<12} "
                     f"{COMMAND_DESCRIPTIONS[command]}")
    lines.append("  zadzwon do <uzytkownik>   np. zadzwon do bakita")
    lines.append("  polacz all                wszyscy: dzwoni kolejno "
                 "do wszystkich znajomych")
    lines.append("  polacz noone              nikt: brak połączenia "
                 "z kimkolwiek")
    lines.append("  powiedz <tekst>           wyślij tekst, rozmówca "
                 "usłyszy go Twoim domyślnym głosem")
    lines.append("  mysl <tekst>              myśl jako tekst: dzwoni do "
                 "znajomego, po akceptacji")
    lines.append("                            rozmówca usłyszy ją Twoim "
                 "domyślnym głosem (też: thought)")
    lines.append("  kanal sluchawki|v2k       kanał głosu odbiorcy "
                 "(domyślnie słuchawki)")
    lines.append("  kanal wycisz|wlacz        wyłącz/włącz kanał głosu "
                 "w każdej chwili")
    lines.append("  zgoda wlacz|wylacz        zgoda nadawcy na "
                 "transmisje automatyczne/w tle")
    lines.append("                            (domyślnie wyłączone; "
                 "wylacz czyści kolejkę myśli;")
    lines.append("                            też: transmisja "
                 "wlacz|wylacz, zgoda status)")
    lines.append("  chatbot wlacz|wylacz      chatbot (bot, nie człowiek, "
                 "nie znajomy): domyślnie")
    lines.append("                            wyłączony, bot nie pisze "
                 "pierwszy; chatbot status")
    lines.append("  wiadomosc do chatbota <tekst>  rozmowa z botem "
                 "(też: mysl do chatbota,")
    lines.append("                            chatbot <tekst>, zadzwon "
                 "do chatbota = włącz i pisz)")
    lines.append("  rtt wlacz|wylacz|status   RTT: tekst na żywo znak po "
                 "znaku w połączeniu")
    lines.append("                            (domyślnie wyłączony u obu "
                 "stron; rtt <tekst> pisze")
    lines.append("                            na żywo i zamyka linię)")
    lines.append("  wiadomosc <tekst>         wiadomość tekstowa do "
                 "wybranego znajomego (też: napisz <tekst>,")
    lines.append("                            wiadomosc do <znajomy> <tekst>)")
    lines.append("  nagraj probke glosu       jednorazowe nagranie "
                 "domyślnego głosu (bez możliwości zmiany)")
    lines.append("  id telefon <numer>        własny numer telefonu jako "
                 "opcjonalne alternatywne ID")
    lines.append("                            (podstawowe ID to adres "
                 "sieciowy, np. MAC/pager:1234567;")
    lines.append("                            id telefon usun = wyczyść "
                 "własny numer)")
    lines.append("  ksiazka                   wejdź do książki adresowej "
                 "(przed połączeniem)")
    lines.append("  w książce: polacz <id> | dodaj <id> [nazwa] [znajomy] |")
    lines.append("             usun <id> | dodaj adres <id> <ID: MAC/IP/pager:/flex:/aprs:/meshtastic:/lora:/bluetooth:/...> | wyjdz")
    lines.append("             dodaj telefon <id> <numer>  numer kontaktu "
                 "jako alternatywne ID")
    lines.append("             usun telefon <id>           wyczyść numer "
                 "kontaktu")
    lines.append("             oznacz <id> [dystans_m]  flaga psów Przypała")
    lines.append("             odznacz <id>             zdejmij flagę psów")
    primary_types = ", ".join(
        info.type for info in ID_TYPE_CATALOG if info.primary)
    lines.append("  typy podstawowego ID (adres sieciowy): "
                 + primary_types)
    lines.append("  pełny katalog z przykładami: --list-id-types")
    return "\n".join(lines)


@dataclass(frozen=True)
class ParsedCommand:
    """Komenda z celem/treścią, np. 'zadzwon do bakita', 'powiedz cześć'."""

    command: str
    target_id: str | None = None
    text: str | None = None
    argument: str | None = None


def parse_thought_command(text: str, users=()) -> ParsedCommand | None:
    """
    Rozpoznaje krótką komendę z celem lub treścią.

    Przykłady:
        "zadzwon do bakita"  -> ParsedCommand("c", target_id="bakita")
        "polacz2user jan"    -> ParsedCommand("c", target_id="jan")
        "powiedz cześć"      -> ParsedCommand("say", text="cześć")
        "rozlacz"            -> ParsedCommand("e")

    Cel jest dopasowywany do użytkowników z książki adresowej po id
    albo nazwie, z tolerancją na polską odmianę (bakita -> bakit/bakita).
    Nieznany cel zwracamy jako target_id, żeby warstwa wyżej mogła
    odmówić połączenia z nieznajomym.
    """
    tokens = text.strip().split()
    if not tokens:
        return ParsedCommand("")
    normalized = [normalize_command(token) for token in tokens]

    if normalized[:3] == ["nagraj", "probke", "glosu"] \
            or normalized == ["nagrajprobkeglosu"]:
        return ParsedCommand("record_voice_sample")

    if normalized[0] == "chatbot":
        # Chatbot: osobny kontakt-bot, nie człowiek i nie znajomy.
        # chatbot wlacz|wylacz|status albo chatbot <tekst>.
        if len(normalized) == 1:
            return ParsedCommand("chatbot", argument="status")
        choice = normalized[1]
        if choice in ("wlacz", "on", "enable", "tak"):
            return ParsedCommand("chatbot", argument="on")
        if choice in ("wylacz", "off", "disable", "nie", "stop"):
            return ParsedCommand("chatbot", argument="off")
        if choice in ("status", "stan"):
            return ParsedCommand("chatbot", argument="status")
        message = " ".join(tokens[1:]).strip()
        return (ParsedCommand("chatbot_ask", text=message)
                if message else None)

    if normalized[:3] in (["wiadomosc", "do", "chatbota"],
                          ["napisz", "do", "chatbota"],
                          ["mysl", "do", "chatbota"],
                          ["thought", "to", "chatbot"]):
        message = " ".join(tokens[3:]).strip()
        return (ParsedCommand("chatbot_ask", text=message)
                if message else None)

    if normalized[:3] in (["zadzwon", "do", "chatbota"],
                          ["polacz", "z", "chatbotem"],
                          ["dzwon", "do", "chatbota"]):
        # "Połączenie" z botem to włączenie go przez właściciela;
        # bot nie dzwoni pierwszy i nie jest znajomym z książki.
        return ParsedCommand("chatbot", argument="on")

    if normalized[0] == "rtt":
        # RTT: tekst na żywo w zaakceptowanym połączeniu.
        # rtt wlacz|wylacz|status albo rtt <tekst> (na żywo+linia).
        if len(normalized) == 1:
            return ParsedCommand("rtt", argument="status")
        choice = normalized[1]
        if choice in ("wlacz", "on", "enable", "tak"):
            return ParsedCommand("rtt", argument="on")
        if choice in ("wylacz", "off", "disable", "nie", "stop"):
            return ParsedCommand("rtt", argument="off")
        if choice in ("status", "stan"):
            return ParsedCommand("rtt", argument="status")
        message = " ".join(tokens[1:]).strip()
        return (ParsedCommand("rtt_text", text=message)
                if message else None)

    if normalized[0] == "powiedz":
        message = " ".join(tokens[1:]).strip()
        return ParsedCommand("say", text=message) if message else None

    if normalized[0] in ("mysl", "thought"):
        # Myśl jako tekst ze źródła myśli (thought_voice.py):
        # przed akceptacją czeka w kolejce, po akceptacji rozmówca
        # słyszy ją domyślnym (sklonowanym) głosem nadawcy.
        message = " ".join(tokens[1:]).strip()
        return (ParsedCommand("thought", text=message)
                if message else None)

    if normalized[0] in ("kanal", "channel") and len(normalized) >= 2:
        choice = normalized[1]
        if choice in ("wycisz", "mute", "off", "wylacz"):
            return ParsedCommand("voice_channel", argument="mute")
        if choice in ("wlacz", "unmute", "on"):
            return ParsedCommand("voice_channel", argument="unmute")
        return ParsedCommand("voice_channel", argument=choice)

    if normalized[0] in ("zgoda", "transmisja", "consent"):
        # Bramka zgody nadawcy właściciela lokalnego systemu:
        # zgoda wlacz/wylacz/status (też transmisja wlacz/wylacz).
        # Dostępna zawsze, także poza książką i w GUI.
        if len(normalized) == 1:
            return ParsedCommand("sender_consent", argument="status")
        choice = normalized[1]
        if choice in ("wlacz", "on", "enable", "tak"):
            return ParsedCommand("sender_consent", argument="on")
        if choice in ("wylacz", "off", "disable", "nie", "stop"):
            return ParsedCommand("sender_consent", argument="off")
        if choice in ("status", "stan"):
            return ParsedCommand("sender_consent", argument="status")
        return None

    if normalized[:2] == ["id", "telefon"]:
        # Własny numer jako opcjonalne alternatywne ID; dostępne
        # zawsze, także poza książką. "id telefon usun" czyści.
        rest = tokens[2:]
        if not rest:
            return None
        if len(rest) == 1 and normalize_command(rest[0]) in (
                "usun", "clear", "brak"):
            return ParsedCommand("set_self_phone", text=None)
        return ParsedCommand("set_self_phone",
                             text=" ".join(rest))

    if normalized[0] in ("wiadomosc", "napisz", "sms"):
        rest = tokens[1:]
        rest_norm = normalized[1:]
        target_id = None
        # "wiadomosc do bakita cześć" — cel opcjonalny; bez niego
        # wiadomość idzie do aktualnie wybranego znajomego.
        if len(rest) >= 3 and rest_norm[0] == "do":
            wanted = rest_norm[1]
            for user in users:
                uid = getattr(user, "id", str(user))
                display = getattr(user, "display_name", "")
                if wanted in (normalize_command(uid),
                              normalize_command(display.split()[0])
                              if display else ""):
                    target_id = uid
                    break
            else:
                target_id = wanted
            rest = rest[2:]
        message = " ".join(rest).strip()
        return (ParsedCommand("text", target_id=target_id, text=message)
                if message else None)

    # Komendy książki adresowej. Formy z "=" działają tak samo:
    # add_user=zofia, remove_user=zofia, add_USER_network_id=zofia=MAC.
    book_tokens = text.replace("=", " ").split()
    book_norm = [normalize_command(token) for token in book_tokens]
    if book_norm[0] == "ksiazka":
        return ParsedCommand("book")
    if book_norm[0] == "wyjdz":
        return ParsedCommand("exit_book")
    if book_norm[:2] == ["dodaj", "telefon"]:
        # Numer kontaktu jako alternatywne ID (nie adres sieciowy).
        if len(book_tokens) < 4:
            return None
        return ParsedCommand("set_phone",
                             target_id=book_tokens[2].lower(),
                             text=" ".join(book_tokens[3:]))
    if book_norm[:2] == ["usun", "telefon"]:
        if len(book_tokens) != 3:
            return None
        return ParsedCommand("remove_phone",
                             target_id=book_tokens[2].lower())
    if book_norm[:2] == ["dodaj", "adres"] \
            or book_norm[0] == "addusernetworkid":
        rest = book_tokens[2:] if book_norm[:2] == ["dodaj", "adres"] \
            else book_tokens[1:]
        if len(rest) != 2:
            return None
        return ParsedCommand("add_network_id",
                             target_id=rest[0].lower(), text=rest[1])
    if book_norm[0] in ("dodaj", "adduser"):
        if len(book_tokens) < 2:
            return None
        relation = "acquaintance"
        name_tokens = book_tokens[2:]
        relation_words = {"znajomy": "friend", "friend": "friend",
                          "kontakt": "acquaintance",
                          "acquaintance": "acquaintance",
                          "zablokowany": "blocked", "blocked": "blocked"}
        if name_tokens and normalize_command(name_tokens[-1]) \
                in relation_words:
            relation = relation_words[normalize_command(name_tokens[-1])]
            name_tokens = name_tokens[:-1]
        return ParsedCommand(
            "add_user", target_id=book_tokens[1].lower(),
            text=" ".join(name_tokens) or book_tokens[1].capitalize(),
            argument=relation)
    if book_norm[0] in ("usun", "removeuser"):
        if len(book_tokens) < 2:
            return None
        return ParsedCommand("remove_user",
                             target_id=book_tokens[1].lower())
    if book_norm[0] in ("oznacz", "setdogflag"):
        # Flaga psów Przypała: "oznacz michal" albo "oznacz michal 250".
        if len(book_tokens) < 2:
            return None
        distance = book_tokens[2] if len(book_tokens) > 2 else None
        if distance is not None and not distance.replace(".", "", 1).isdigit():
            return None
        return ParsedCommand("set_dog_flag",
                             target_id=book_tokens[1].lower(),
                             argument=distance)
    if book_norm[0] in ("odznacz", "cleardogflag"):
        if len(book_tokens) < 2:
            return None
        return ParsedCommand("clear_dog_flag",
                             target_id=book_tokens[1].lower())

    call_verbs = {"zadzwon", "polacz2user", "polacz", "dzwon"}
    if normalized[0] in call_verbs and len(normalized) >= 2:
        target_token = normalized[-1]
        if target_token == "do":
            return None
        lookup: dict[str, str] = {}
        for user in users:
            user_id = getattr(user, "id", str(user))
            lookup[normalize_command(user_id)] = user_id
            display = getattr(user, "display_name", "")
            if display:
                lookup[normalize_command(display.split()[0])] = user_id
        if target_token in lookup:
            return ParsedCommand("c", target_id=lookup[target_token])
        for known, user_id in lookup.items():
            # Odmiana: "bakita"/"bakity" dla "bakita", "jana" dla "jan".
            common = 0
            for a, b in zip(target_token, known):
                if a != b:
                    break
                common += 1
            if common >= max(3, len(known) - 1) \
                    and abs(len(target_token) - len(known)) <= 2:
                return ParsedCommand("c", target_id=user_id)
        return ParsedCommand("c", target_id=target_token)

    command = resolve_command(text)
    return ParsedCommand(command) if command is not None else None


@dataclass
class BookMode:
    """
    Tryb książki adresowej.

    Przed połączeniem wypowiadana jest komenda "ksiazka". Dopiero po
    wejściu do książki dostępne są komendy: "polacz" (połączenie),
    "dodaj" (add_user), "usun" (remove_user), "dodaj adres"
    (add_USER_network_id), "dodaj telefon" i "usun telefon"
    (numer kontaktu jako alternatywne ID). Wyjście z książki
    komendą "wyjdz". Komendy rozmowy (odbierz, odrzuć, rozlacz,
    powiedz, dnd, koniec) oraz "id telefon" (własny numer)
    działają zawsze, także poza książką.
    """

    in_book: bool = False
    BOOK_COMMANDS = frozenset(
        {"c", "add_user", "remove_user", "add_network_id",
         "set_phone", "remove_phone",
         "set_dog_flag", "clear_dog_flag"})

    def enter(self) -> None:
        self.in_book = True

    def exit(self) -> None:
        self.in_book = False

    def blocked_hint(self, command: str) -> str | None:
        """Podpowiedź, gdy komenda wymaga wejścia do książki, inaczej None."""
        if command in self.BOOK_COMMANDS and not self.in_book:
            return ("Najpierw wypowiedz komendę ksiazka. Dopiero w "
                    "książce dostępne są: polacz, dodaj, usun, "
                    "dodaj adres, dodaj telefon, usun telefon, "
                    "oznacz, odznacz. Wyjście: wyjdz.")
        return None


# ---------------------------------------------------------------------------
# Użytkownicy i książka adresowa
# ---------------------------------------------------------------------------

_MAC_RE = re.compile(r"^(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")


NETWORK_ID_TYPES = ("mac", "ip", "phone", "imsi", "iccid", "imei",
                    "msisdn", "pager", "capcode",
                    # pagery / radio amatorskie / mesh / krótkiego
                    # zasięgu: podstawowe ID na równi z MAC
                    "flex", "twotone", "aprs", "meshtastic",
                    "lora", "deveui", "bluetooth", "ble",
                    "zigbee", "thread", "nfc", "rfid",
                    # adres użytkownika XCAP (xcap.py, RFC 4825)
                    "xcap",
                    # telefonia satelitarna (sat_telephony.py)
                    "satphone", "iridium", "globalstar", "inmarsat",
                    "thuraya", "isn", "esn", "meid",
                    # Mindshare CSS dispatch / radio / SIP
                    # (mindshare_dispatch.py)
                    "sip", "p25", "mdc1200", "fleetsync", "nxdn",
                    "dmr",
                    # urządzenia IoT właściciela (iot_catalog.py)
                    "mqtt", "coap", "rtsp", "onvif", "modbus",
                    "bacnet", "upnp", "telnet")


@dataclass(frozen=True)
class NetworkIdTypeInfo:
    """Wpis katalogu typów ID użytkownika."""

    type: str                      # kanoniczny typ, np. "pager"
    description: str               # opis po polsku
    example: str                   # przykład w postaci kanonicznej
    primary: bool = True           # False tylko dla telefonu
    aliases: tuple[str, ...] = ()  # aliasy wejściowe, np. capcode


# Katalog typów ID: podstawowe ID to adres sieciowy na równi z MAC
# (pager/flex/twotone/aprs/meshtastic/lora/bluetooth/zigbee/
# thread/nfc/rfid, radio, satelitarne, IoT właściciela). Numer
# telefonu (phone/msisdn) jest tylko opcjonalnym alternatywnym ID.
# Formaty kanoniczne są wspólne dla Pythona, Node i Rusta i mieszczą
# się w limicie nagłówka pakietu (45 bajtów). Katalog zasila pomoc
# CLI (--list-id-types) i listę typów w command_help_text.
ID_TYPE_CATALOG: tuple[NetworkIdTypeInfo, ...] = (
    NetworkIdTypeInfo("mac", "adres MAC chipa",
                      "AA:BB:CC:DD:EE:FF"),
    NetworkIdTypeInfo("ip", "stały adres IP", "192.168.1.50"),
    NetworkIdTypeInfo("pager",
                      "CAP code/RIC pagera POCSAG, 1-7 cyfr, "
                      "zera wiodące zachowane",
                      "pager:1234567", aliases=("capcode",)),
    NetworkIdTypeInfo("flex", "adres pagera FLEX, 7-10 cyfr",
                      "flex:1234567"),
    NetworkIdTypeInfo("twotone",
                      "sekwencja two-tone Quick Call II, "
                      "częstotliwości 250-3500 Hz",
                      "twotone:871-1050"),
    NetworkIdTypeInfo("aprs",
                      "znak wywoławczy APRS z opcjonalnym SSID 0-15",
                      "aprs:SP3ABC-9"),
    NetworkIdTypeInfo("meshtastic", "node ID Meshtastic, 8 hex",
                      "meshtastic:!a1b2c3d4"),
    NetworkIdTypeInfo("lora", "DevEUI LoRaWAN, 16 hex",
                      "lora:0011223344556677",
                      aliases=("deveui",)),
    NetworkIdTypeInfo("bluetooth", "adres MAC Bluetooth/BLE",
                      "bluetooth:AA:BB:CC:DD:EE:FF",
                      aliases=("ble",)),
    NetworkIdTypeInfo("zigbee", "EUI-64 Zigbee, 16 hex",
                      "zigbee:00124B0001ABCDEF"),
    NetworkIdTypeInfo("thread", "EUI-64 Thread, 16 hex",
                      "thread:00124B0001ABCDEF"),
    NetworkIdTypeInfo("nfc", "UID NFC, 4/7/10 bajtów (8/14/20 hex)",
                      "nfc:04A1B2C3D4E5F6"),
    NetworkIdTypeInfo("rfid",
                      "EPC RFID, 96 bitów (24 hex; też 16 i 32 hex)",
                      "rfid:3014257BF7194E4000000001"),
    NetworkIdTypeInfo("imsi", "IMSI karty SIM, 14-15 cyfr",
                      "imsi:260010123456789"),
    NetworkIdTypeInfo("iccid", "ICCID karty SIM, 19-20 cyfr, Luhn",
                      "iccid:8948001234567890120"),
    NetworkIdTypeInfo("imei", "IMEI urządzenia, 15 cyfr, Luhn",
                      "imei:356938035643809"),
    NetworkIdTypeInfo("satphone", "numer telefonu satelitarnego",
                      "satphone:+881612345678"),
    NetworkIdTypeInfo("iridium", "numer Iridium",
                      "iridium:+881612345678"),
    NetworkIdTypeInfo("globalstar", "numer Globalstar",
                      "globalstar:+881812345678"),
    NetworkIdTypeInfo("inmarsat", "numer Inmarsat",
                      "inmarsat:+870123456789"),
    NetworkIdTypeInfo("thuraya", "numer Thuraya",
                      "thuraya:+882161234567"),
    NetworkIdTypeInfo("isn", "Inmarsat Serial Number",
                      "isn:123456789"),
    NetworkIdTypeInfo("esn", "ESN terminala satelitarnego, hex",
                      "esn:A1B2C3D4"),
    NetworkIdTypeInfo("meid", "MEID terminala satelitarnego, hex",
                      "meid:A1000012345678"),
    NetworkIdTypeInfo("sip", "adres SIP/PBX",
                      "sip:armani@pbx.local"),
    NetworkIdTypeInfo("xcap",
                      "adres użytkownika XCAP (RFC 4825)",
                      "xcap:armani@example.org"),
    NetworkIdTypeInfo("p25", "P25 Unit ID", "p25:1234567"),
    NetworkIdTypeInfo("mdc1200", "ANI MDC1200", "mdc1200:1A2B"),
    NetworkIdTypeInfo("fleetsync", "ID FleetSync flota-jednostka",
                      "fleetsync:100-1234"),
    NetworkIdTypeInfo("nxdn", "ID radiowe NXDN", "nxdn:1234"),
    NetworkIdTypeInfo("dmr", "ID radiowe DMR", "dmr:2601234"),
    NetworkIdTypeInfo("mqtt", "broker MQTT właściciela",
                      "mqtt:broker.local"),
    NetworkIdTypeInfo("coap", "urządzenie CoAP właściciela",
                      "coap:czujnik.local"),
    NetworkIdTypeInfo("rtsp", "kamera RTSP właściciela",
                      "rtsp:kamera.local/stream1"),
    NetworkIdTypeInfo("onvif", "kamera ONVIF właściciela",
                      "onvif:kamera.local"),
    NetworkIdTypeInfo("modbus", "urządzenie Modbus właściciela",
                      "modbus:plc.local/1"),
    NetworkIdTypeInfo("bacnet", "urządzenie BACnet właściciela",
                      "bacnet:sterownik.local/1234"),
    NetworkIdTypeInfo("upnp", "urządzenie UPnP właściciela",
                      "upnp:router.local"),
    NetworkIdTypeInfo("telnet", "urządzenie Telnet właściciela",
                      "telnet:urzadzenie.local"),
    NetworkIdTypeInfo("phone",
                      "numer telefonu — tylko opcjonalne "
                      "alternatywne ID, nie podstawowe",
                      "phone:+48600100200", primary=False),
    NetworkIdTypeInfo("msisdn",
                      "MSISDN — tylko opcjonalne alternatywne ID, "
                      "nie podstawowe",
                      "msisdn:+48600100200", primary=False),
)


def list_network_id_types() -> tuple[NetworkIdTypeInfo, ...]:
    """Katalog typów ID użytkownika (typ, opis PL, przykład)."""
    return ID_TYPE_CATALOG


def network_id_types_help_text() -> str:
    """Katalog typów ID jako tekst pomocy (CLI --list-id-types)."""
    lines = ["Typy ID użytkownika (podstawowe ID = adres sieciowy; "
             "telefon tylko jako alternatywne ID):"]
    for info in ID_TYPE_CATALOG:
        aliases = (f" (alias: {', '.join(info.aliases)})"
                   if info.aliases else "")
        kind = "podstawowe" if info.primary else "alternatywne"
        lines.append(f"  {info.type:<12} {kind:<12} "
                     f"{info.description}, np. {info.example}"
                     f"{aliases}")
    return "\n".join(lines)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        digit = int(char)
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _normalize_phone(value: str) -> str:
    """Numer telefonu / MSISDN w postaci E.164, np. +48600100200."""
    digits = re.sub(r"[\s\-()]", "", value.strip())
    if re.fullmatch(r"\d{9}", digits):
        digits = "+48" + digits  # polski numer bez kierunkowego
    if not re.fullmatch(r"\+[1-9]\d{6,14}", digits):
        raise ValueError(
            f"Nieprawidłowy numer telefonu/MSISDN: {value!r}. "
            "Podaj format E.164, np. +48600100200.")
    return digits


# Numer telefonu to tylko opcjonalne alternatywne ID użytkownika:
# nigdy nie jest wymagany i nigdy nie jest podstawowym ID
# (podstawowe ID to adres sieciowy, np. MAC/IP/pager:1234567).
PHONE_ID_TYPES = ("phone", "msisdn")


def normalize_phone_number(value: str) -> str:
    """
    Numer telefonu jako alternatywne ID, w postaci E.164.

    Przyjmuje "+48600100200", polski 9-cyfrowy skrót "600100200"
    oraz postaci z prefiksem "phone:+48..." / "msisdn:+48...".
    Nieprawidłowy numer zgłasza ValueError.
    """
    text = str(value).strip()
    lowered = text.lower()
    for kind in PHONE_ID_TYPES:
        for separator in (":", "="):
            if lowered.startswith(kind + separator):
                text = text[len(kind) + 1:].strip()
                break
    return _normalize_phone(text)


def is_phone_network_id(value: str) -> bool:
    """Czy ID jest numerem telefonu (phone:/msisdn:/gołe +48...)."""
    return network_id_type(value) in PHONE_ID_TYPES


def is_primary_network_id(value: str) -> bool:
    """
    Czy ID może być podstawowym ID użytkownika (adresem sieciowym).

    False dla numeru telefonu (phone/msisdn) — to tylko
    alternatywne ID. True dla reszty, w tym pager:1234567.
    Nieprawidłowe ID zgłasza ValueError.
    """
    return network_id_type(value) not in PHONE_ID_TYPES


def _mask_phone(phone: str | None) -> str:
    """Maska numeru do potwierdzeń o kontakcie, np. +48*****200."""
    if not phone:
        return "-"
    if len(phone) <= 6:
        return "***"
    return phone[:3] + "*****" + phone[-3:]


def normalize_network_id(value: str) -> str:
    """
    Unikalne ID użytkownika. Podstawowe ID to adres sieciowy
    (jak pager bez numeru telefonu); numer telefonu jest tylko
    opcjonalnym alternatywnym ID i jako network_id jest przy
    zapisie profilu przenoszony do pola phone. Dozwolone postaci:
        MAC chipa        AA:BB:CC:DD:EE:FF        (albo mac:AA:...)
        stały adres IP   192.168.1.20 / IPv6      (albo ip:...)
        pager            pager:1234567            (CAP code/RIC POCSAG,
                         capcode:0123456           1-7 cyfr, zera
                                                   wiodące zachowane;
                                                   kanonicznie pager:...)
        flex             flex:1234567             (adres FLEX, 7-10 cyfr)
        twotone          twotone:871-1050         (Quick Call II, Hz
                         twotone:871.5-1050.2      250-3500, A != B)
        aprs             aprs:SP3ABC-9            (znak 3-7 znaków
                                                   z cyfrą, SSID 0-15)
        meshtastic       meshtastic:!a1b2c3d4     (node ID, 8 hex)
        lora             lora:0011223344556677    (DevEUI, 16 hex;
                         deveui:...                alias deveui:)
        bluetooth        bluetooth:AA:BB:CC:DD:EE:FF (MAC Bluetooth;
                         ble:...                   alias ble:)
        zigbee/thread    zigbee:00124B0001ABCDEF  (EUI-64, 16 hex)
        nfc              nfc:04A1B2C3D4E5F6       (UID 4/7/10 bajtów)
        rfid             rfid:3014257BF7194E4000000001 (EPC 96 bitów)
                         Pełny katalog: ID_TYPE_CATALOG /
                         list_network_id_types() / --list-id-types.
        numer telefonu   phone:+48600100200       (albo samo +48...;
                                                   tylko alternatywne ID)
        dane komórkowe   imsi:260010123456789     (14-15 cyfr)
                         iccid:8948001234567890120 (19-20 cyfr, Luhn)
                         imei:356938035643809      (15 cyfr, Luhn)
                         msisdn:+48600100200       (E.164)
        satelitarne      satphone:+881612345678    (dowolna sieć sat.)
                         iridium:+8816... / globalstar:+8818...
                         inmarsat:+870... / thuraya:+88216...
                         isn:... (Inmarsat Serial Number)
                         esn:A1B2C3D4 / meid:A1000012345678 (hex)
        xcap             xcap:armani@example.org  (adres użytkownika
                                                   XCAP, RFC 4825;
                                                   klient: xcap.py)
        dispatch/radio   sip:armani@pbx.local     (telefonia SIP/PBX)
                         p25:1234567              (P25 Unit ID)
                         mdc1200:1A2B             (ANI MDC1200)
                         fleetsync:100-1234       (flota-jednostka)
                         nxdn:1234 / dmr:2601234  (ID radiowe)
        IoT (własne)     mqtt:broker.local        (broker MQTT)
                         coap:czujnik.local       (czujnik CoAP)
                         rtsp:kamera.local/stream1 (kamera RTSP)
                         onvif:kamera.local       (kamera ONVIF)
                         modbus:plc.local/1       (PLC, jednostka 0-247)
                         bacnet:sterownik.local/1234 (BACnet/IP)
                         upnp:router.local        (UPnP/SSDP)
                         telnet:urzadzenie.local  (Telnet)
                         Katalog typów/protokołów: iot_catalog.py.
                         Służy identyfikacji własnych urządzeń;
                         wpis do książki nie daje prawa połączenia
                         bez oznaczenia friend i akceptacji.

    Same cyfry bez prefiksu są odrzucane jako niejednoznaczne (IMSI,
    ICCID i IMEI wyglądają podobnie) — typ trzeba nazwać wprost.
    Zwraca postać kanoniczną; nieprawidłowe ID zgłasza ValueError.
    Uwaga: IMSI/ICCID/IMEI/MSISDN to wrażliwe identyfikatory — trzymaj
    je tylko we własnej książce i rozważ --stealth, żeby prawdziwe ID
    nie wychodziło w pakietach.
    """
    value = value.strip()
    lowered = value.lower()
    for kind in NETWORK_ID_TYPES:
        for separator in (":", "="):
            if lowered.startswith(kind + separator):
                raw = value[len(kind) + 1:].strip()
                return _normalize_typed_network_id(kind, raw, value)
    if _MAC_RE.match(value):
        return value.replace("-", ":").upper()
    if value.startswith("+"):
        from sat_telephony import detect_satellite_network
        if detect_satellite_network(value):
            return "satphone:" + _normalize_phone(value)
        return "phone:" + _normalize_phone(value)
    if "@" in value:  # goły adres SIP: uzytkownik@domena
        from mindshare_dispatch import normalize_dispatch_id
        return normalize_dispatch_id("sip", value)
    try:
        return ipaddress.ip_address(value).compressed
    except ValueError:
        raise ValueError(
            f"Nieprawidłowe ID użytkownika: {value!r}. Podaj adres "
            "sieciowy: MAC (AA:BB:CC:DD:EE:FF), stały adres IP, "
            "pager:1234567, albo dane komórkowe z prefiksem: "
            "imsi:/iccid:/imei:. Numer telefonu (phone:+48...) jest "
            "tylko alternatywnym ID.") from None


def _normalize_hex_id(kind: str, raw: str, original: str,
                      lengths: tuple[int, ...], hint: str) -> str:
    """ID hex o ustalonej długości; separatory :/- i spacje w
    wejściu są usuwane, postać kanoniczna wielkimi literami."""
    compact = re.sub(r"[:\-\s]", "", raw.strip())
    if len(compact) not in lengths \
            or not re.fullmatch(r"[0-9A-Fa-f]+", compact):
        raise ValueError(f"{hint}: {original!r}.")
    return f"{kind}:{compact.upper()}"


def _normalize_twotone_id(raw: str, original: str) -> str:
    """Two-tone Quick Call II: twotone:<freqA>-<freqB> w Hz,
    250-3500, maks. 1 miejsce dziesiętne, A != B, kanonicznie
    bez zbędnego .0 (np. twotone:871-1050, twotone:871.5-1050.2)."""
    match = re.fullmatch(
        r"(\d+(?:[.,]\d)?)-(\d+(?:[.,]\d)?)", raw.strip())
    if not match:
        raise ValueError(
            f"Sekwencja two-tone ma format twotone:<freqA>-<freqB> "
            f"w Hz: {original!r}. Podaj np. twotone:871-1050.")
    tenths = []
    for part in match.groups():
        whole, _, fraction = part.replace(",", ".").partition(".")
        tenths.append(int(whole) * 10 + int(fraction or "0"))
    if not all(2500 <= value <= 35000 for value in tenths) \
            or tenths[0] == tenths[1]:
        raise ValueError(
            f"Częstotliwości two-tone mają zakres 250-3500 Hz "
            f"i muszą się różnić: {original!r}. "
            "Podaj np. twotone:871-1050.")
    canonical = [
        str(value // 10) if value % 10 == 0
        else f"{value // 10}.{value % 10}"
        for value in tenths]
    return f"twotone:{canonical[0]}-{canonical[1]}"


def _normalize_typed_network_id(kind: str, raw: str,
                                original: str) -> str:
    if kind == "mac":
        if not _MAC_RE.match(raw):
            raise ValueError(f"Nieprawidłowy adres MAC: {original!r}.")
        return raw.replace("-", ":").upper()
    if kind == "ip":
        try:
            return ipaddress.ip_address(raw).compressed
        except ValueError:
            raise ValueError(
                f"Nieprawidłowy adres IP: {original!r}.") from None
    if kind in ("phone", "msisdn"):
        return f"{kind}:{_normalize_phone(raw)}"
    if kind in ("pager", "capcode"):
        # CAP code pagera: 1-7 cyfr, zera wiodące zachowane,
        # postać kanoniczna zawsze pager:<cyfry>.
        digits = re.sub(r"[\s\-]", "", raw)
        if not re.fullmatch(r"\d{1,7}", digits):
            raise ValueError(
                f"CAP code pagera ma 1-7 cyfr: {original!r}. "
                "Podaj np. pager:1234567.")
        return f"pager:{digits}"
    if kind == "flex":
        digits = re.sub(r"[\s\-]", "", raw)
        if not re.fullmatch(r"\d{7,10}", digits):
            raise ValueError(
                f"Adres FLEX ma 7-10 cyfr: {original!r}. "
                "Podaj np. flex:1234567.")
        return f"flex:{digits}"
    if kind == "twotone":
        return _normalize_twotone_id(raw, original)
    if kind == "aprs":
        match = re.fullmatch(r"([A-Za-z0-9]{3,7})(?:-(\d{1,2}))?",
                             raw.strip())
        if not match or not any(ch.isdigit()
                                for ch in match.group(1)):
            raise ValueError(
                f"Znak APRS ma 3-7 znaków alfanumerycznych z co "
                f"najmniej jedną cyfrą i opcjonalne SSID 0-15: "
                f"{original!r}. Podaj np. aprs:SP3ABC-9.")
        callsign = match.group(1).upper()
        if match.group(2) is None:
            return f"aprs:{callsign}"
        ssid = int(match.group(2))
        if ssid > 15:
            raise ValueError(
                f"SSID APRS ma zakres 0-15: {original!r}. "
                "Podaj np. aprs:SP3ABC-9.")
        return f"aprs:{callsign}-{ssid}"
    if kind == "meshtastic":
        node = raw.strip()
        if node.startswith("!"):
            node = node[1:]
        if not re.fullmatch(r"[0-9A-Fa-f]{8}", node):
            raise ValueError(
                f"Node ID Meshtastic ma 8 cyfr hex: {original!r}. "
                "Podaj np. meshtastic:!a1b2c3d4.")
        return f"meshtastic:!{node.lower()}"
    if kind in ("lora", "deveui"):
        return _normalize_hex_id("lora", raw, original, (16,),
                                 "DevEUI LoRaWAN ma 16 cyfr hex, "
                                 "np. lora:0011223344556677")
    if kind in ("bluetooth", "ble"):
        if not _MAC_RE.match(raw.strip()):
            raise ValueError(
                f"Adres Bluetooth ma format MAC: {original!r}. "
                "Podaj np. bluetooth:AA:BB:CC:DD:EE:FF.")
        return "bluetooth:" + raw.strip().replace("-", ":").upper()
    if kind in ("zigbee", "thread"):
        return _normalize_hex_id(
            kind, raw, original, (16,),
            f"EUI-64 {kind.capitalize()} ma 16 cyfr hex, "
            f"np. {kind}:00124B0001ABCDEF")
    if kind == "nfc":
        return _normalize_hex_id(
            "nfc", raw, original, (8, 14, 20),
            "UID NFC ma 4/7/10 bajtów (8/14/20 cyfr hex), "
            "np. nfc:04A1B2C3D4E5F6")
    if kind == "rfid":
        return _normalize_hex_id(
            "rfid", raw, original, (16, 24, 32),
            "EPC RFID ma 24 cyfry hex (96 bitów; dopuszczalne "
            "też 16 i 32), np. rfid:3014257BF7194E4000000001")
    if kind == "xcap":
        # Adres użytkownika XCAP (RFC 4825), jak sip: domena
        # małymi literami, całość maks. 45 znaków (nagłówek).
        match = re.fullmatch(
            r"([A-Za-z0-9._%+\-]+)@"
            r"([A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
            r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?)*)",
            raw.strip())
        if not match:
            raise ValueError(
                f"Nieprawidłowy adres XCAP: {original!r}. Podaj "
                "xcap:uzytkownik@domena, np. "
                "xcap:armani@example.org.")
        canonical = f"xcap:{match.group(1)}@{match.group(2).lower()}"
        if len(canonical) > NETWORK_ID_BYTES:
            raise ValueError(
                f"Adres XCAP za długi (maks. {NETWORK_ID_BYTES} "
                f"znaków w nagłówku): {original!r}.")
        return canonical
    digits = re.sub(r"[\s\-]", "", raw)
    if kind == "imsi":
        if not re.fullmatch(r"\d{14,15}", digits):
            raise ValueError(
                f"IMSI ma 14-15 cyfr: {original!r}.")
        return f"imsi:{digits}"
    if kind == "iccid":
        if not re.fullmatch(r"\d{19,20}", digits) or not _luhn_ok(digits):
            raise ValueError(
                f"ICCID ma 19-20 cyfr i cyfrę kontrolną Luhn: "
                f"{original!r}.")
        return f"iccid:{digits}"
    if kind == "imei":
        if not re.fullmatch(r"\d{15}", digits) or not _luhn_ok(digits):
            raise ValueError(
                f"IMEI ma 15 cyfr i cyfrę kontrolną Luhn: {original!r}.")
        return f"imei:{digits}"
    from sat_telephony import SATELLITE_ID_TYPES, normalize_satellite_id
    if kind in SATELLITE_ID_TYPES:
        return normalize_satellite_id(kind, raw)
    from mindshare_dispatch import DISPATCH_ID_TYPES, normalize_dispatch_id
    if kind in DISPATCH_ID_TYPES:
        return normalize_dispatch_id(kind, raw)
    from iot_catalog import IOT_ID_TYPES, normalize_iot_id
    if kind in IOT_ID_TYPES:
        return normalize_iot_id(kind, raw)
    raise ValueError(f"Nieznany typ ID: {kind!r}.")


def network_id_type(value: str) -> str:
    """Typ ID użytkownika, np. mac/ip/pager/flex/twotone/aprs/
    meshtastic/lora/bluetooth/zigbee/thread/nfc/rfid/phone."""
    canonical = normalize_network_id(value)
    for kind in ("phone", "imsi", "iccid", "imei", "msisdn", "pager",
                 "flex", "twotone", "aprs", "meshtastic", "lora",
                 "bluetooth", "zigbee", "thread", "nfc", "rfid",
                 "xcap",
                 "satphone", "iridium", "globalstar", "inmarsat",
                 "thuraya", "isn", "esn", "meid",
                 "sip", "p25", "mdc1200", "fleetsync", "nxdn", "dmr",
                 "mqtt", "coap", "rtsp", "onvif", "modbus",
                 "bacnet", "upnp", "telnet"):
        if canonical.startswith(kind + ":"):
            return kind
    return "mac" if _MAC_RE.match(canonical) else "ip"


def generate_masked_mac() -> str:
    """Losowy adres MAC w stylu macchanger: lokalnie administrowany,
    unicast (drugi bit pierwszego bajtu = 1, pierwszy = 0). Prawdziwy
    adres sprzętowy nigdy nie wychodzi w pakietach."""
    octets = bytearray(secrets.token_bytes(6))
    octets[0] = (octets[0] & 0xFE) | 0x02
    return ":".join(f"{byte:02X}" for byte in octets)


def is_masked_mac(value: str) -> bool:
    """Czy adres wygląda na zamaskowany (lokalnie administrowany MAC)."""
    if not _MAC_RE.match(value or ""):
        return False
    first = int(value.replace("-", ":").split(":")[0], 16)
    return bool(first & 0x02) and not (first & 0x01)


# Maskowanie adresu w pakietach (stealth) działa inaczej niż losowy MAC:
# nadawca i odbiorca niezależnie wyliczają ten sam pseudonim z hasła pary
# (HMAC), id nadawcy i bieżącej epoki godzinowej. Prawdziwy adres z
# książki nie wychodzi w pakietach, pseudonim zmienia się co godzinę,
# a odbiorca przyjmuje wyłącznie dokładną wyliczoną wartość (bieżąca
# epoka ±1 na granicy godziny i rozjazd zegarów). Losowy zamaskowany
# MAC, który nie wynika z hasła pary, jest odrzucany tak samo jak obcy
# adres — maskowanie nie osłabia kontroli adresu.
MASK_EPOCH_SECONDS = 3600


def derive_masked_network_id(pair_passphrase: str, sender_id: str,
                             *, epoch: int | None = None,
                             now: float | None = None) -> str:
    """Pseudonim sieciowy nadawcy dla danej epoki, w formacie MAC."""
    if epoch is None:
        epoch = int((time.time() if now is None else now)
                    // MASK_EPOCH_SECONDS)
    digest = hmac.new(
        pair_passphrase.encode("utf-8"),
        f"masked-network-id:{sender_id.lower()}:{epoch}".encode("utf-8"),
        hashlib.sha256).digest()
    octets = bytearray(digest[:6])
    octets[0] = (octets[0] & 0xFE) | 0x02  # lokalnie administrowany unicast
    return ":".join(f"{byte:02X}" for byte in octets)


def is_valid_masked_network_id(pair_passphrase: str, sender_id: str,
                               network_id: str,
                               *, now: float | None = None) -> bool:
    """Czy pseudonim zgadza się z wyliczonym dla epoki bieżącej ±1."""
    if not is_masked_mac(network_id or ""):
        return False
    epoch = int((time.time() if now is None else now)
                // MASK_EPOCH_SECONDS)
    return any(
        hmac.compare_digest(
            network_id.upper(),
            derive_masked_network_id(pair_passphrase, sender_id,
                                     epoch=candidate))
        for candidate in (epoch - 1, epoch, epoch + 1))


class Relation(str, Enum):
    """Relacja użytkownika w książce adresowej."""

    FRIEND = "friend"              # znajomy: połączenie dozwolone
    ACQUAINTANCE = "acquaintance"  # znany kontakt: połączenie zabronione
    BLOCKED = "blocked"            # zablokowany: połączenie zabronione
    SELF = "self"                  # właściciel książki adresowej
    BOT = "bot"                    # chatbot: bot, nie człowiek/znajomy

    @property
    def label_pl(self) -> str:
        return {
            Relation.FRIEND: "znajomy",
            Relation.ACQUAINTANCE: "kontakt (nie znajomy)",
            Relation.BLOCKED: "zablokowany",
            Relation.SELF: "ja",
            Relation.BOT: "chatbot (bot, nie człowiek)",
        }[self]


@dataclass(frozen=True)
class UserProfile:
    """
    Definicja użytkownika.

    Pola:
        id:             unikalny identyfikator, np. "jan" (małe litery,
                        cyfry, "-" i "_", maks. 16 znaków),
        display_name:   nazwa wyświetlana, np. "Jan Kowalski",
        relation:       friend / acquaintance / blocked,
        address, port:  adres UDP użytkownika (potrzebny do połączenia
                        wychodzącego),
        enabled:        false tymczasowo wyłącza użytkownika,
        passphrase_env: nazwa zmiennej środowiskowej z hasłem wspólnym
                        tylko dla tej pary użytkowników (opcjonalne,
                        zalecane zamiast jednego hasła dla wszystkich),
        network_id:     podstawowe ID użytkownika: unikalny adres
                        sieciowy, np. MAC chipa, stały adres IP albo
                        pager:1234567 (jak pager bez numeru telefonu).
                        W swoim systemie każdy użytkownik dodaje
                        adresy swobodnie; obcy nie może ingerować
                        w cudzą książkę ani system. Stary network_id
                        typu phone:/msisdn: jest przenoszony do pola
                        phone, a network_id czyszczony,
        phone:          opcjonalny numer telefonu (E.164) jako
                        alternatywne ID; nigdy wymagany i nigdy nie
                        zastępuje adresu sieciowego,
        permissions:    uprawnienia właściciela lokalnego systemu:
                        self_user własnej książki ma ROOT_PERMISSION +
                        WRITE_EXTERNAL_STORAGE tylko u siebie (każdy
                        użytkownik jest u siebie tym "Armanim").
                        Wpis innego użytkownika w cudzej książce nie
                        ma żadnej władzy nad cudzym systemem;
                        FAKEROOT_PERMISSION to historyczna nazwa
                        uprawnień właściciela lokalnego, mapowana
                        na ROOT_PERMISSION przy wczytaniu,
        dog_flag:       flaga psów Przypała: właściciel książki może
                        oznaczyć dowolnego użytkownika w swojej książce
                        (niezależnie od relacji); gdy oznaczony zbliży
                        się na alert_distance_m, słychać szczekające psy
                        z kierunku nadejścia,
        alert_distance_m: dystans powiadomienia Przypała w metrach
                        (domyślnie 250),
        alert_sound:    dźwięk alertu Przypała (domyślnie
                        "barking_dogs" = szczekające psy).
    """

    id: str
    display_name: str
    relation: Relation
    address: str | None = None
    port: int = 5005
    enabled: bool = True
    passphrase_env: str | None = None
    voice_profile: str | None = None  # np. "adam.voice" (profil domyślny)
    network_id: str | None = None     # podstawowe ID: MAC/IP/pager:/IMSI/ICCID/IMEI
    phone: str | None = None          # opcjonalne alternatywne ID: numer E.164
    source: str | None = None         # skąd kontakt: phone/messenger/whatsapp/signal/telegram
    permissions: tuple[str, ...] = ()
    dog_flag: bool = False            # flaga psów Przypała (oznacz/odznacz)
    alert_distance_m: float = 250.0   # dystans powiadomienia Przypała
    alert_sound: str = "barking_dogs"  # dźwięk alertu Przypała
    auth_token_hash: str | None = None  # SHA-256 tokenu logowania (nie sam token)
    token_lease: str | None = None      # "lifetime" = dzierżawa dożywotnia

    def __post_init__(self) -> None:
        if not USER_ID_RE.match(self.id):
            raise ValueError(
                f"Nieprawidłowe id użytkownika: {self.id!r}. Dozwolone są "
                "małe litery, cyfry, '-' i '_', maks. 16 znaków.")
        if not 1 <= self.port <= 65_535:
            raise ValueError(f"Nieprawidłowy port użytkownika {self.id}: "
                             f"{self.port}")
        if self.alert_distance_m <= 0:
            raise ValueError(
                f"Dystans powiadomienia użytkownika {self.id} musi być "
                f"dodatni: {self.alert_distance_m}")
        # Telefon: opcjonalne alternatywne ID, normalizowane do
        # E.164. Pusty/None zostaje None, nieprawidłowy numer to
        # ValueError (import kontaktów zeruje go wcześniej sam).
        phone = self.phone
        if phone is not None and not str(phone).strip():
            phone = None
        if phone is not None:
            phone = normalize_phone_number(str(phone))
        object.__setattr__(self, "phone", phone)
        if self.network_id is not None:
            canonical = normalize_network_id(self.network_id)
            if network_id_type(canonical) in PHONE_ID_TYPES:
                # Migracja starych książek: numer telefonu nie jest
                # podstawowym ID, więc ląduje w polu phone, a
                # network_id zostaje pusty do ustawienia adresu
                # sieciowego (MAC/IP/pager:...).
                migrated = normalize_phone_number(canonical)
                if phone is None:
                    object.__setattr__(self, "phone", migrated)
                elif phone != migrated:
                    raise ValueError(
                        f"Konflikt ID użytkownika {self.id}: network_id "
                        "typu phone/msisdn wskazuje inny numer niż pole "
                        "phone. Zostaw jeden numer jako alternatywne ID "
                        "i ustaw adres sieciowy jako podstawowe ID.")
                object.__setattr__(self, "network_id", None)
            else:
                object.__setattr__(self, "network_id", canonical)
        object.__setattr__(self, "permissions", tuple(
            LEGACY_PERMISSIONS.get(p, p) for p in self.permissions))
        unknown = set(self.permissions) - KNOWN_PERMISSIONS
        if unknown:
            raise ValueError(
                f"Nieznane uprawnienia użytkownika {self.id}: "
                f"{sorted(unknown)}")

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions

    @property
    def has_root_permissions(self) -> bool:
        """Prawdziwy root właściciela lokalnego systemu.

        Tylko self_user własnej książki (relation=self) z
        ROOT_PERMISSION + WRITE_EXTERNAL_STORAGE, i tylko u siebie:
        każdy użytkownik jest u siebie tym "Armanim", nie ma
        globalnego roota nad innymi. Wpis innego użytkownika
        (friend/acquaintance/blocked) z ROOT_PERMISSION w cudzej
        książce nie daje żadnej władzy nad cudzym systemem.
        """
        return (self.relation is Relation.SELF
                and self.has_permission(ROOT_PERMISSION)
                and self.has_permission(WRITE_EXTERNAL_STORAGE))

    @property
    def has_fakeroot_permissions(self) -> bool:
        """Historyczna nazwa uprawnień właściciela lokalnego.

        FAKEROOT_PERMISSION ze starszych książek jest mapowane na
        ROOT_PERMISSION przy wczytaniu profilu, więc to jest alias
        has_root_permissions właściciela lokalnego systemu, a nie
        osobny, słabszy root dla "innych" użytkowników.
        """
        return self.has_root_permissions

    @property
    def has_owner_permissions(self) -> bool:
        """Uprawnienia właściciela lokalnego systemu (root u siebie)."""
        return self.has_root_permissions

    # stara nazwa, zgodność wsteczna
    has_admin_permissions = has_owner_permissions

    @property
    def is_bot(self) -> bool:
        """Chatbot: osobny kontakt-bot, nie człowiek i nie znajomy."""
        return self.relation is Relation.BOT or self.id == CHATBOT_ID

    @property
    def can_connect(self) -> bool:
        """Jedyna reguła dostępu: aktywny znajomy. Bot nigdy."""
        return (self.relation is Relation.FRIEND and self.enabled
                and not self.is_bot)

    def endpoint(self) -> tuple[str, int]:
        if not self.address:
            raise ValueError(
                f"Użytkownik {self.id} nie ma adresu w książce adresowej.")
        return self.address, self.port

    def to_dict(self) -> dict:
        data: dict = {
            "id": self.id,
            "display_name": self.display_name,
        }
        if self.relation is not Relation.SELF:
            data["relation"] = self.relation.value
        if self.address:
            data["address"] = self.address
        data["port"] = self.port
        data["enabled"] = self.enabled
        if self.passphrase_env:
            data["passphrase_env"] = self.passphrase_env
        if self.voice_profile:
            data["voice_profile"] = self.voice_profile
        if self.phone:
            data["phone"] = self.phone
        if self.source:
            data["source"] = self.source
        if self.network_id:
            data["network_id"] = self.network_id
        if self.permissions:
            data["permissions"] = list(self.permissions)
        if self.dog_flag:
            data["dog_flag"] = True
            data["alert_distance_m"] = self.alert_distance_m
            data["alert_sound"] = self.alert_sound
        if self.auth_token_hash:
            data["auth_token_hash"] = self.auth_token_hash
        if self.token_lease:
            data["token_lease"] = self.token_lease
        return data

    @classmethod
    def from_dict(cls, data: dict, *, is_self: bool = False) -> "UserProfile":
        if not isinstance(data, dict) or "id" not in data:
            raise ValueError("Każdy użytkownik musi mieć pole 'id'.")
        relation = Relation.SELF if is_self else Relation(
            str(data.get("relation", "acquaintance")).lower())
        if not is_self and relation is Relation.SELF:
            raise ValueError("relation='self' jest zarezerwowane dla "
                             "właściciela książki adresowej.")
        return cls(
            id=str(data["id"]).lower(),
            display_name=str(data.get("display_name") or data["id"]),
            relation=relation,
            address=data.get("address"),
            port=int(data.get("port", 5005)),
            enabled=bool(data.get("enabled", True)),
            passphrase_env=data.get("passphrase_env"),
            voice_profile=data.get("voice_profile"),
            phone=data.get("phone"),
            source=data.get("source"),
            network_id=data.get("network_id"),
            permissions=tuple(data.get("permissions", ())),
            dog_flag=bool(data.get("dog_flag", False)),
            alert_distance_m=float(data.get("alert_distance_m", 250.0)),
            alert_sound=str(data.get("alert_sound", "barking_dogs")),
            auth_token_hash=data.get("auth_token_hash"),
            token_lease=data.get("token_lease"),
        )


# ---------------------------------------------------------------------------
# Import kontaktów z komunikatorów (Messenger/WhatsApp/Signal/Telegram)
# ---------------------------------------------------------------------------

CONTACT_SOURCES = {"phone", "messenger", "whatsapp", "signal", "telegram"}


def _slugify_contact_id(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.lower().replace("ł", "l"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if not text or text[0].isdigit():
        text = "kontakt-" + text
    return text[:16].strip("-") or "kontakt"


def parse_contacts_file(path: str | Path) -> list[tuple[str, str | None]]:
    """Czyta kontakty z eksportu: vCard (.vcf), CSV (nazwa,numer) albo
    JSON (lista obiektów z name/display_name i phone). Zwraca (nazwa, numer)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    contacts: list[tuple[str, str | None]] = []
    if path.suffix.lower() == ".vcf" or "BEGIN:VCARD" in text:
        name = phone = None
        for line in text.splitlines() + ["END:VCARD"]:
            upper = line.upper()
            if upper.startswith("FN:"):
                name = line[3:].strip()
            elif upper.startswith("TEL"):
                phone = line.split(":", 1)[-1].strip()
            elif upper.startswith("END:VCARD"):
                if name:
                    contacts.append((name, phone))
                name = phone = None
    elif path.suffix.lower() == ".json":
        for item in json.loads(text):
            if isinstance(item, dict):
                name = item.get("display_name") or item.get("name")
                phone = item.get("phone")
                if isinstance(phone, list):
                    phone = phone[0] if phone else None
                if name:
                    contacts.append((str(name), phone))
    else:  # CSV / tekst: nazwa[,numer] w każdej linii
        for line in text.splitlines():
            parts = [part.strip() for part in re.split(r"[;,]", line)]
            if parts and parts[0] and parts[0].lower() not in ("name", "nazwa"):
                contacts.append((parts[0], parts[1] if len(parts) > 1 else None))
    return contacts


def import_contacts(book: "AddressBook",
                    contacts: list[tuple[str, str | None]],
                    source: str) -> tuple[int, int]:
    """Dodaje kontakty jako znajomych z książki (relacja: kontakt, bez
    prawa połączenia), oznaczając źródło. Duplikaty (nazwa+numer) pomija.
    Numer telefonu jest tylko alternatywnym ID: nieprawidłowy numer
    albo numer należący już do innej osoby jest zerowany, a kontakt
    i tak dodawany — import nie wywala się na jednym złym numerze.
    Zwraca (dodano, pominięto)."""
    if source not in CONTACT_SOURCES:
        raise ValueError(f"Nieznane źródło kontaktów: {source}. "
                         f"Dozwolone: {sorted(CONTACT_SOURCES)}.")
    added = skipped = 0
    for name, phone in contacts:
        name = (name or "").strip()
        try:
            normalized_phone = (normalize_phone_number(str(phone))
                                if phone and str(phone).strip()
                                else None)
        except ValueError:
            normalized_phone = None
        if not name or any(u.display_name == name
                           and u.phone == normalized_phone
                           for u in book.users.values()):
            skipped += 1
            continue
        if normalized_phone is not None and book.find_by_phone(
                normalized_phone) is not None:
            normalized_phone = None  # numer już należy do kogoś innego
        phone = normalized_phone
        base = _slugify_contact_id(name)
        user_id, n = base, 2
        while (user_id in book.users or user_id in RESERVED_USER_IDS
               or user_id == book.self_user.id):
            suffix = f"-{n}"
            user_id = base[:16 - len(suffix)] + suffix
            n += 1
        book.add_user(UserProfile(id=user_id, display_name=name,
                                  relation=Relation.ACQUAINTANCE,
                                  phone=phone, source=source))
        added += 1
    return added, skipped


# ---------------------------------------------------------------------------
# Token logowania konta i automatyczne logowanie
# ---------------------------------------------------------------------------

TOKEN_LEASE_LIFETIME = "lifetime"  # dzierżawa dożywotnia: token nie wygasa
SESSION_FILE = Path(".communicator-session.json")
TOKEN_ENV = "COMMUNICATOR_TOKEN"


def hash_auth_token(token: str) -> str:
    """Hash tokenu zapisywany w książce; sam token nigdy nie jest zapisywany."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_auth_token(user: "UserProfile") -> tuple["UserProfile", str]:
    """Generuje losowy token dla konta i zwraca (profil z hashem, token).

    Token ma dzierżawę lifetime (nie wygasa). Zwrócony token pokazujemy
    właścicielowi tylko raz; w książce zostaje wyłącznie jego hash.
    """
    token = secrets.token_urlsafe(32)
    updated = dataclass_replace(
        user, auth_token_hash=hash_auth_token(token),
        token_lease=TOKEN_LEASE_LIFETIME)
    return updated, token


def verify_auth_token(user: "UserProfile", token: str | None) -> bool:
    if not token or not user.auth_token_hash:
        return False
    return secrets.compare_digest(hash_auth_token(token), user.auth_token_hash)


def save_session(user_id: str, token: str,
                 session_file: Path = SESSION_FILE) -> None:
    """Zapisuje sesję do automatycznego logowania (plik tylko dla właściciela)."""
    session_file.write_text(json.dumps(
        {"user_id": user_id, "token": token,
         "lease": TOKEN_LEASE_LIFETIME}), encoding="utf-8")
    try:
        session_file.chmod(0o600)
    except OSError:
        pass


def auto_login(book: "AddressBook",
               session_file: Path = SESSION_FILE) -> "UserProfile | None":
    """Automatyczne logowanie właściciela książki.

    Token bierze ze zmiennej środowiskowej COMMUNICATOR_TOKEN albo z pliku
    sesji zapisanego przy poprzednim logowaniu. Dzierżawa lifetime oznacza,
    że token nie wygasa; unieważnia go dopiero wygenerowanie nowego.
    Zwraca profil zalogowanego użytkownika albo None.
    """
    token = os.environ.get(TOKEN_ENV)
    if not token and session_file.exists():
        try:
            data = json.loads(session_file.read_text(encoding="utf-8"))
            if data.get("user_id") == book.self_user.id:
                token = data.get("token")
        except (OSError, ValueError):
            token = None
    if verify_auth_token(book.self_user, token):
        return book.self_user
    return None


@dataclass(frozen=True)
class AddressBook:
    """
    Książka adresowa: właściciel (`self_user`) i pozostali użytkownicy.

    Każdy użytkownik swobodnie zarządza adresami, zgodami
    i transmisjami w swoim systemie. Właściciel/root jest zawsze
    lokalny: self_user tej książki ma ROOT_PERMISSION tylko
    u siebie (`admin_id` to historyczna nazwa pola właściciela
    lokalnego), nie ma globalnego administratora nad innymi.
    Obcy użytkownik nie może ingerować w ustawienia książki ani
    systemu innego użytkownika: protokół nie ma żadnych zdalnych
    komend administracyjnych, a administracji się nie przekazuje.

    Format pliku JSON pokazuje address_book.example.json.
    """

    self_user: UserProfile
    users: dict[str, UserProfile]
    # Historyczna nazwa pola: właściciel lokalny (root) tego systemu.
    admin_id: str | None = None

    def __post_init__(self) -> None:
        if self.admin_id is None:
            object.__setattr__(self, "admin_id", self.self_user.id)
        self._validate_local_owner()

    def _validate_local_owner(self) -> None:
        # Właściciel lokalny rządzi tylko własnym systemem: self_user
        # ma prawdziwe ROOT_PERMISSION u siebie, kimkolwiek jest
        # (każdy użytkownik jest u siebie tym "Armanim"). Starszy
        # wpis FAKEROOT_PERMISSION jest już zmapowany na ROOT.
        if not self.self_user.has_root_permissions:
            object.__setattr__(self, "self_user", dataclass_replace(
                self.self_user,
                relation=Relation.SELF,
                permissions=(ROOT_PERMISSION, WRITE_EXTERNAL_STORAGE)))
        object.__setattr__(self, "admin_id", self.self_user.id)
        # Wpis innego użytkownika w tej książce nie może nieść roota:
        # każdy rządzi tylko własnym systemem i nie ingeruje w system
        # innych użytkowników. Cudzy wpis z ROOT_PERMISSION nie daje
        # żadnej władzy nad tym systemem.
        for user in self.users.values():
            for permission in (ROOT_PERMISSION, FAKEROOT_PERMISSION):
                if user.has_permission(permission):
                    raise ValueError(
                        f"Użytkownik '{user.id}' ma {permission} "
                        "w cudzej książce. Root jest zawsze lokalny: "
                        "właściciel tego systemu ma ROOT_PERMISSION "
                        "tylko u siebie, a wpis innego użytkownika "
                        "nie daje żadnej władzy nad cudzym systemem.")

    # Historyczna nazwa walidacji właściciela lokalnego.
    _validate_single_admin = _validate_local_owner

    @property
    def is_self_admin(self) -> bool:
        return self.self_user.id == self.admin_id

    @classmethod
    def from_dict(cls, data: dict) -> "AddressBook":
        if not isinstance(data, dict) or "self" not in data:
            raise ValueError("Książka adresowa musi mieć pole 'self'.")
        self_user = UserProfile.from_dict(data["self"], is_self=True)
        users: dict[str, UserProfile] = {}
        for entry in data.get("users", []):
            user = UserProfile.from_dict(entry)
            if user.id == self_user.id:
                raise ValueError(
                    f"Użytkownik {user.id} nie może być jednocześnie "
                    "właścicielem i kontaktem.")
            if user.id in users:
                raise ValueError(
                    f"Zduplikowane id w książce adresowej: {user.id}")
            users[user.id] = user
        book = cls(self_user=self_user, users=users,
                   admin_id=data.get("admin_id"))
        book._validate_unique_ids()
        return book

    def _validate_unique_ids(self) -> None:
        self._validate_unique_network_ids()
        self._validate_unique_phones()

    def _validate_unique_network_ids(self) -> None:
        seen: dict[str, str] = {}
        for user in [self.self_user, *self.users.values()]:
            if not user.network_id:
                continue
            if user.network_id in seen:
                raise ValueError(
                    f"Adres sieciowy {user.network_id} jest przypisany "
                    f"do dwóch użytkowników: {seen[user.network_id]} "
                    f"i {user.id}. Adres musi być unikalny.")
            seen[user.network_id] = user.id

    def _validate_unique_phones(self) -> None:
        # Numer telefonu jako alternatywne ID też musi być
        # unikalny w książce; komunikat podaje tylko id
        # użytkowników, bez samego numeru.
        seen: dict[str, str] = {}
        for user in [self.self_user, *self.users.values()]:
            if not user.phone:
                continue
            if user.phone in seen:
                raise ValueError(
                    "Ten sam numer telefonu (alternatywne ID) jest "
                    f"przypisany do dwóch użytkowników: "
                    f"{seen[user.phone]} i {user.id}. Numer musi być "
                    "unikalny w książce.")
            seen[user.phone] = user.id

    def set_admin(self, user_id: str) -> UserProfile:
        """Nie ma przekazywania administracji.

        Root jest zawsze lokalny: właściciel tego systemu
        (self_user) ma ROOT_PERMISSION tylko u siebie, każdy inny
        użytkownik ma root tylko we własnym systemie, więc nikt nie
        może ingerować w system innego użytkownika ani przekazać
        mu swoich uprawnień. Nie ma globalnego administratora.
        """
        raise PermissionError(
            "Root jest zawsze lokalny: właściciel tego systemu ma "
            "ROOT_PERMISSION tylko u siebie; nie ma przekazywania "
            "administracji ani globalnego administratora.")

    @classmethod
    def load(cls, path: str | Path) -> "AddressBook":
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(
                f"Brak książki adresowej: {path}. Skopiuj "
                "address_book.example.json jako address_book.json "
                "i zdefiniuj w niej użytkowników.")
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def get(self, user_id: str) -> UserProfile | None:
        return self.users.get(user_id.lower())

    def can_connect(self, user_id: str) -> bool:
        """True tylko dla aktywnego znajomego z książki adresowej."""
        user = self.get(user_id)
        return bool(user and user.can_connect)

    def find_by_network_id(self, value: str) -> UserProfile | None:
        """
        Szuka użytkownika (też właściciela) po adresie sieciowym.

        Wejście jest normalizowane (MAC/IP/pager:... itd.).
        phone:/msisdn:/goły numer szuka po polu phone, bo numer
        telefonu jest tylko alternatywnym ID. Zwraca profil albo
        None; nieprawidłowe ID zgłasza ValueError. Samo znalezienie
        nie daje prawa połączenia — od tego jest require_friend.
        """
        canonical = normalize_network_id(str(value).strip())
        if network_id_type(canonical) in PHONE_ID_TYPES:
            return self.find_by_phone(canonical)
        for user in [self.self_user, *self.users.values()]:
            if user.network_id == canonical:
                return user
        return None

    def find_by_phone(self, value: str) -> UserProfile | None:
        """
        Szuka użytkownika (też właściciela) po numerze telefonu.

        Przyjmuje +48..., polski 9-cyfrowy skrót i phone:/msisdn:.
        Zwraca profil albo None; nieprawidłowy numer zgłasza
        ValueError. Sam numer nie daje prawa połączenia.
        """
        number = normalize_phone_number(str(value).strip())
        for user in [self.self_user, *self.users.values()]:
            if user.phone == number:
                return user
        return None

    def _find_by_selector(self, selector: str) -> UserProfile | None:
        """Selektor: id, adres sieciowy albo numer telefonu."""
        text = str(selector).strip()
        if text.lower() == self.self_user.id:
            return self.self_user
        user = self.get(text)
        if user is not None:
            return user
        try:
            return self.find_by_network_id(text)
        except ValueError:
            pass
        try:
            return self.find_by_phone(text)
        except ValueError:
            return None

    def require_friend(self, user_id: str) -> UserProfile:
        """
        Zwraca profil znajomego albo zgłasza PermissionError.

        Selektorem może być id, adres sieciowy (MAC/pager:...)
        albo numer telefonu (+48... / phone:+48...). To jest
        egzekwowanie reguły braku połączenia user-to-user z osobą,
        która nie jest zdefiniowana jako znajomy: sam adres/numer
        obcego, kontakt acquaintance/blocked, wyłączony znajomy
        i własny adres/numer zawsze kończą się odmową.
        """
        user = self._find_by_selector(user_id)
        if user is None:
            raise PermissionError(
                "Brak połączenia: taki użytkownik, adres sieciowy "
                "ani numer telefonu nie jest zdefiniowany w książce "
                "adresowej jako znajomy.")
        if user.id == self.self_user.id:
            raise PermissionError(
                "Brak połączenia: nie możesz połączyć się sam ze sobą.")
        if user.relation is not Relation.FRIEND:
            raise PermissionError(
                f"Brak połączenia: użytkownik '{user.id}' nie jest "
                f"oznaczony jako znajomy "
                f"(relation={user.relation.value}).")
        if not user.enabled:
            raise PermissionError(
                f"Brak połączenia: znajomy '{user.id}' jest wyłączony "
                "(enabled=false).")
        return user

    def resolve_friend_selector(self, selector: str) -> UserProfile:
        """Selektor id/adres/numer -> jeden friend+enabled."""
        return self.require_friend(selector)

    def friends(self) -> list[UserProfile]:
        return [u for u in self.users.values() if u.can_connect]

    def resolve_selection(self, selector: str) -> list[UserProfile]:
        """
        Rozwija definicję użytkownika na listę znajomych:
          "all"   -> wszyscy aktywni znajomi (wszyscy),
          "noone" -> pusta lista (nikt),
          id / adres sieciowy / numer telefonu -> jeden znajomy
          (reguła książki adresowej: tylko friend+enabled).
        """
        text = str(selector).strip()
        if text.lower() == USER_ALL:
            return self.friends()
        if text.lower() == USER_NOONE:
            return []
        return [self.require_friend(text)]

    # -- chatbot: osobny kontakt-bot, nie znajomy ---------------------------

    def chatbot_contact(self) -> UserProfile | None:
        """Wpis chatbota w książce albo None, gdy jeszcze go nie ma."""
        user = self.users.get(CHATBOT_ID)
        return user if user is not None and user.is_bot else None

    def set_chatbot_enabled(self, enabled: bool) -> UserProfile:
        """Włącza/wyłącza kontakt-bot; robi to tylko właściciel lokalny.

        Wpis jest tworzony przy pierwszym włączeniu jako
        relation="bot", domyślnie wyłączony. Bot nie staje się
        znajomym: can_connect dalej False, require_friend odrzuca.
        """
        existing = self.users.get(CHATBOT_ID)
        if existing is not None and not existing.is_bot:
            raise ValueError(
                f"Id '{CHATBOT_ID}' jest zarezerwowane dla chatbota "
                "(bot, nie człowiek); istniejący wpis nie jest botem.")
        user = UserProfile(
            id=CHATBOT_ID, display_name=CHATBOT_DISPLAY_NAME,
            relation=Relation.BOT, enabled=bool(enabled),
            source="chatbot")
        self.users[CHATBOT_ID] = user
        return user

    # -- swobodne dodawanie i usuwanie użytkowników -------------------------

    def add_user(self, user: UserProfile, *, replace: bool = False
                 ) -> UserProfile:
        """Dodaje użytkownika; istniejącego nadpisuje tylko z replace=True."""
        if user.id in RESERVED_USER_IDS:
            raise ValueError(
                f"Id '{user.id}' jest zarezerwowane: all = wszyscy, "
                "noone = nikt. Wybierz inne id użytkownika.")
        if user.id == self.self_user.id:
            raise ValueError("Nie można dodać właściciela książki "
                             "adresowej jako kontaktu.")
        if user.relation is Relation.SELF:
            raise ValueError("Kontakt nie może mieć relation='self'.")
        if user.id in self.users and not replace:
            raise ValueError(
                f"Użytkownik '{user.id}' już istnieje w książce adresowej. "
                "Użyj --replace, aby nadpisać jego definicję.")
        existing = self.users.get(user.id)
        # W swoim systemie każdy swobodnie dodaje adresy sieciowe.
        self.users[user.id] = user
        try:
            self._validate_unique_ids()
            self._validate_single_admin()
        except ValueError:
            if existing is None:
                del self.users[user.id]
            else:
                self.users[user.id] = existing
            raise
        return user

    def set_network_id(self, user_id: str, network_id: str) -> UserProfile:
        """
        Ustawia/zmienia unikalny adres sieciowy użytkownika.

        Każdy użytkownik robi to swobodnie w swoim systemie, we własnej
        książce adresowej. Obcy użytkownik nie ma jak ingerować w cudzą
        książkę: protokół nie przyjmuje zdalnych komend ustawień.
        Numer telefonu jest odrzucany: to tylko opcjonalne
        alternatywne ID (set_phone), nie podstawowe ID.
        """
        normalized = normalize_network_id(network_id)
        if network_id_type(normalized) in PHONE_ID_TYPES:
            raise ValueError(
                "Numer telefonu nie jest podstawowym ID użytkownika "
                "i nie zastępuje adresu sieciowego. Ustaw go jako "
                f"opcjonalne alternatywne ID: dodaj telefon "
                f"{user_id.lower()} <numer> w książce albo "
                f"--set-phone {user_id.lower()} <numer>. Podstawowe "
                "ID to adres sieciowy, np. MAC, IP albo pager:1234567.")
        user_id = user_id.lower()
        if user_id == self.self_user.id:
            updated = dataclass_replace(self.self_user,
                                        network_id=normalized)
            old = self.self_user
            object.__setattr__(self, "self_user", updated)
            try:
                self._validate_unique_ids()
            except ValueError:
                object.__setattr__(self, "self_user", old)
                raise
            return updated
        user = self.get(user_id)
        if user is None:
            raise ValueError(
                f"Użytkownik '{user_id}' nie istnieje w książce "
                "adresowej.")
        updated = dataclass_replace(user, network_id=normalized)
        self.users[user_id] = updated
        try:
            self._validate_unique_ids()
        except ValueError:
            self.users[user_id] = user
            raise
        return updated

    def set_phone(self, user_id: str,
                  phone: str | None) -> UserProfile:
        """
        Ustawia/czyści numer telefonu jako alternatywne ID.

        Działa dla właściciela książki (własny numer) i dla
        kontaktu w książce. phone=None, pusty albo "usun" czyści
        numer. Numer jest normalizowany do E.164 i musi być
        unikalny w książce. Telefon nigdy nie jest wymagany
        i nie zastępuje adresu sieciowego (network_id).
        """
        if phone is not None and str(phone).strip().lower() in (
                "", "usun", "usuń", "clear", "brak", "-"):
            normalized = None
        elif phone is None:
            normalized = None
        else:
            normalized = normalize_phone_number(str(phone))
        user_id = user_id.lower()
        if user_id == self.self_user.id:
            updated = dataclass_replace(self.self_user,
                                        phone=normalized)
            old = self.self_user
            object.__setattr__(self, "self_user", updated)
            try:
                self._validate_unique_ids()
            except ValueError:
                object.__setattr__(self, "self_user", old)
                raise
            return updated
        user = self.get(user_id)
        if user is None:
            raise ValueError(
                f"Użytkownik '{user_id}' nie istnieje w książce "
                "adresowej.")
        updated = dataclass_replace(user, phone=normalized)
        self.users[user_id] = updated
        try:
            self._validate_unique_ids()
        except ValueError:
            self.users[user_id] = user
            raise
        return updated

    def remove_user(self, user_id: str) -> UserProfile:
        """Usuwa użytkownika z książki adresowej."""
        user_id = user_id.lower()
        if user_id == self.self_user.id:
            raise ValueError("Nie można usunąć właściciela książki "
                             "adresowej.")
        try:
            return self.users.pop(user_id)
        except KeyError:
            raise ValueError(
                f"Użytkownik '{user_id}' nie istnieje w książce "
                "adresowej.") from None

    def set_relation(self, user_id: str, relation: Relation) -> UserProfile:
        """Zmienia relację, np. kontakt -> znajomy albo znajomy -> blocked."""
        user = self.get(user_id)
        if user is None:
            raise ValueError(
                f"Użytkownik '{user_id}' nie istnieje w książce "
                "adresowej.")
        if relation is Relation.SELF:
            raise ValueError("Kontakt nie może mieć relation='self'.")
        if user.is_bot or relation is Relation.BOT:
            raise ValueError(
                "Chatbot jest osobnym kontaktem-botem, nie człowiekiem "
                "ani znajomym: relacji bota nie zmienia się ręcznie, "
                "włącza/wyłącza go właściciel komendą chatbot wlacz.")
        updated = dataclass_replace(user, relation=relation)
        self.users[user.id] = updated
        return updated

    def set_dog_flag(self, user_id: str, enabled: bool = True,
                     *, alert_distance_m: float | None = None,
                     alert_sound: str | None = None) -> UserProfile:
        """
        Oznacza użytkownika flagą psów Przypała (albo ją zdejmuje).

        Właściciel książki może oznaczyć dowolnego użytkownika w swojej
        książce, niezależnie od relacji (friend/acquaintance/blocked).
        Oznaczenie żyje tylko w tej książce: obcy nie może ingerować
        w cudzą książkę ani system.
        """
        user = self.get(user_id)
        if user is None:
            raise ValueError(
                f"Użytkownik '{user_id.lower()}' nie istnieje w książce "
                "adresowej.")
        updated = dataclass_replace(
            user, dog_flag=enabled,
            alert_distance_m=(user.alert_distance_m
                              if alert_distance_m is None
                              else float(alert_distance_m)),
            alert_sound=alert_sound or user.alert_sound)
        self.users[user.id] = updated
        return updated

    def dog_flagged_users(self) -> list[UserProfile]:
        """Użytkownicy oznaczeni flagą psów Przypała w tej książce."""
        return [u for u in self.users.values() if u.dog_flag]

    def to_dict(self) -> dict:
        return {
            "self": self.self_user.to_dict(),
            "admin_id": self.admin_id,
            "users": [u.to_dict() for u in self.users.values()],
        }

    def save(self, path: str | Path) -> None:
        """Zapisuje książkę adresową atomowo (plik tymczasowy + podmiana)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        os.replace(tmp, path)


def resolve_passphrase(user: UserProfile,
                       fallback: str | None) -> str | None:
    """
    Hasło dla pary użytkowników: najpierw zmienna środowiskowa wskazana
    w książce adresowej, potem hasło ogólne podane przy uruchomieniu.
    """
    if user.passphrase_env:
        value = os.environ.get(user.passphrase_env)
        if value:
            return value
        raise ValueError(
            f"Dla użytkownika {user.id} ustaw zmienną środowiskową "
            f"{user.passphrase_env} z hasłem wspólnym dla Waszej pary.")
    return fallback


# ---------------------------------------------------------------------------
# Swobodne zarządzanie połączeniem: stany, dzwonek, akceptacja/odrzucenie
# ---------------------------------------------------------------------------

class Availability(str, Enum):
    """
    Dostępność użytkownika.

    DISABLED jest stanem domyślnym każdego użytkownika: brak połączenia
    audio i wyłączony mikrofon. DND ("nie przeszkadzać") działa tak samo,
    z tym wyjątkiem, że przy połączeniu przychodzącym od znajomego nadal
    słychać dzwoneczek (ciszej i rzadziej), a użytkownik może połączenie
    zaakceptować albo odrzucić. W stanie DISABLED dzwonek też słychać —
    bez akceptacji nie płynie żadne audio.
    """

    DISABLED = "disabled"
    DND = "dnd"

    @property
    def label_pl(self) -> str:
        return {
            Availability.DISABLED: "disabled (domyślnie)",
            Availability.DND: "nie przeszkadzać (DND)",
        }[self]

    @property
    def bell_interval_seconds(self) -> float:
        return 4.0 if self is Availability.DND else 2.0

    @property
    def bell_volume(self) -> float:
        return 0.10 if self is Availability.DND else 0.25


class CallState(str, Enum):
    IDLE = "idle"            # brak połączenia (stan disabled)
    CALLING = "calling"      # inicjuję połączenie, czekam na decyzję
    RINGING = "ringing"      # połączenie przychodzące, dzwoneczek gra
    CONNECTED = "connected"  # połączenie zaakceptowane, audio dozwolone


# ---------------------------------------------------------------------------
# Antyspam: analiza powiedzianych/napisanych słów
# ---------------------------------------------------------------------------
# Reguła: jeśli ten sam użytkownik powie/napisze to samo słowo
# wielokrotnie w krótkim czasie (domyślnie 3 razy w ciągu 3 minut),
# jest kickowany z połączenia. Analizowane są słowa z wiadomości
# tekstowych (powiedz) oraz słowa z rozpoznawania mowy, gdy ASR
# przekaże je przez feed_spoken_words().

SPAM_WORD_LIMIT = 3          # tyle powtórzeń tego samego słowa = spam
SPAM_WINDOW_SECONDS = 180.0  # w takim oknie czasu (3 minuty)
SPAM_KICK_SECONDS = 180.0    # tyle trwa kick (brak ponownego połączenia)

# Frazy szczególnie uwzględnione w antyspamie. Gwiazdka działa jak
# wildcard: "*paweł*" = słowo zawierające "pawel" (np. Paweł),
# "przypał*" = słowo zaczynające się od "przypal", "*dziwk*" = słowo
# zawierające "dziwk" (dziwka, dziwki...). Frazy wielowyrazowe
# ("nie ma pieniędzy", "nie wierzę") są wykrywane jako całość.
# Każde wystąpienie frazy liczy się tak samo jak powtórzenie słowa:
# 3 wystąpienia w ciągu 3 minut = kick.
WATCHED_PHRASES: tuple[str, ...] = (
    "dokładnie",
    "skurwysyn",
    "*paweł*",
    "*nie ma pieniędzy*",
    "*nie wierzę*",
    "przypał*",
    "*dziwk*",
)


@dataclass(frozen=True)
class SpamVerdict:
    """Wynik analizy słów: czy to spam i które słowo go wywołało."""

    is_spam: bool
    word: str | None = None
    count: int = 0


class SpamGuard:
    """
    Liczy powtórzenia słów każdego użytkownika w oknie czasu.

    feed(user_id, text) analizuje napisane/powiedziane słowa i zwraca
    SpamVerdict. Spam jest, gdy jedno słowo wystąpi co najmniej
    `limit` razy w ciągu ostatnich `window_seconds`. Po kicku licznik
    użytkownika jest czyszczony, a kick trwa `kick_seconds`.
    limit=0 wyłącza antyspam.
    """

    def __init__(self, limit: int = SPAM_WORD_LIMIT,
                 window_seconds: float = SPAM_WINDOW_SECONDS,
                 kick_seconds: float = SPAM_KICK_SECONDS,
                 watched_phrases: tuple[str, ...] = WATCHED_PHRASES
                 ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.kick_seconds = kick_seconds
        self.watched_phrases = watched_phrases
        self._phrase_patterns = [
            (phrase, self._compile_phrase(phrase))
            for phrase in watched_phrases]
        self._word_times: dict[str, dict[str, list[float]]] = {}
        self._kicked_until: dict[str, float] = {}

    @staticmethod
    def _compile_phrase(phrase: str) -> re.Pattern:
        """Fraza z wildcardami -> regex na znormalizowanym tekście."""
        parts = []
        for chunk in phrase.split("*"):
            words = [normalize_command(token)
                     for token in chunk.split()]
            parts.append(" ".join(re.escape(word) for word in words))
        pattern = "[a-z0-9]*".join(parts)
        return re.compile(r"(?<![a-z0-9])" + pattern + r"(?![a-z0-9])")

    def watched_phrase_hits(self, text: str) -> list[str]:
        """Frazy z listy szczególnej występujące w tekście."""
        normalized = " ".join(self.words_of(text))
        hits = []
        for phrase, pattern in self._phrase_patterns:
            hits.extend([phrase] * len(pattern.findall(normalized)))
        return hits

    @staticmethod
    def words_of(text: str) -> list[str]:
        """Słowa znormalizowane tak jak komendy (bez ogonków i znaków)."""
        return [word for word in
                (normalize_command(token) for token in text.split())
                if word]

    def feed(self, user_id: str, text: str,
             now: float | None = None) -> SpamVerdict:
        if self.limit <= 0:
            return SpamVerdict(False)
        now = time.monotonic() if now is None else now
        per_word = self._word_times.setdefault(user_id, {})
        verdict = SpamVerdict(False)
        # Frazy szczególnie uwzględnione liczą się jako osobne jednostki,
        # także gdy są wielowyrazowe albo mają wildcardy.
        units = self.words_of(text) + [
            f"fraza:{phrase}" for phrase in self.watched_phrase_hits(text)]
        for word in units:
            times = [t for t in per_word.get(word, [])
                     if now - t < self.window_seconds]
            times.append(now)
            per_word[word] = times
            if len(times) >= self.limit and not verdict.is_spam:
                verdict = SpamVerdict(True, word=word, count=len(times))
        return verdict

    def kick(self, user_id: str, now: float | None = None) -> float:
        """Kickuje użytkownika; zwraca moment końca kicka."""
        now = time.monotonic() if now is None else now
        self._kicked_until[user_id] = now + self.kick_seconds
        self._word_times.pop(user_id, None)
        return self._kicked_until[user_id]

    def is_kicked(self, user_id: str,
                  now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        return now < self._kicked_until.get(user_id, 0.0)

    def kick_remaining_seconds(self, user_id: str,
                               now: float | None = None) -> float:
        now = time.monotonic() if now is None else now
        return max(0.0, self._kicked_until.get(user_id, 0.0) - now)


@dataclass
class CallManager:
    """
    Maszyna stanów jednego połączenia 1:1 ze znajomym.

    Każdy użytkownik może inicjować połączenie (initiate) i zakończyć je
    w dowolnym stanie (end). Połączenie przychodzące wymaga akceptacji
    (accept); można je też odrzucić (reject). Po timeout dzwonienia
    połączenie wraca do stanu IDLE/disabled.
    """

    peer_id: str
    availability: Availability = Availability.DISABLED
    ring_timeout_seconds: float = 30.0
    state: CallState = CallState.IDLE
    call_id: str | None = None
    _deadline: float | None = None
    _lock: threading.RLock = field(default_factory=threading.RLock,
                                   repr=False)

    @property
    def audio_allowed(self) -> bool:
        """Audio płynie wyłącznie po akceptacji połączenia."""
        return self.state is CallState.CONNECTED

    @property
    def should_ring(self) -> bool:
        """
        Dzwoneczek słychać przy połączeniu przychodzącym także
        w trybie DND i w domyślnym stanie disabled.
        """
        return self.state is CallState.RINGING

    def toggle_dnd(self) -> Availability:
        with self._lock:
            self.availability = (
                Availability.DISABLED
                if self.availability is Availability.DND
                else Availability.DND)
            return self.availability

    def initiate(self, now: float | None = None) -> str:
        """Inicjuj połączenie; zwraca nowe call_id."""
        with self._lock:
            if self.state is not CallState.IDLE:
                raise RuntimeError(
                    f"Nie można inicjować połączenia w stanie "
                    f"{self.state.value}. Najpierw zakończ bieżące (e).")
            now = time.monotonic() if now is None else now
            self.call_id = os.urandom(8).hex()
            self.state = CallState.CALLING
            self._deadline = now + self.ring_timeout_seconds
            return self.call_id

    def on_invite(self, call_id: str, now: float | None = None) -> str:
        """
        Obsługa zaproszenia od znajomego. Zwraca akcję:
        ring / duplicate / accept_again / busy.
        """
        with self._lock:
            now = time.monotonic() if now is None else now
            if self.state is CallState.IDLE:
                self.call_id = call_id
                self.state = CallState.RINGING
                self._deadline = now + self.ring_timeout_seconds
                return "ring"
            if call_id == self.call_id:
                if self.state is CallState.RINGING:
                    return "duplicate"
                if self.state is CallState.CONNECTED:
                    return "accept_again"
            return "busy"

    def accept(self) -> str:
        with self._lock:
            if self.state is not CallState.RINGING or not self.call_id:
                raise RuntimeError("Brak połączenia przychodzącego "
                                   "do zaakceptowania.")
            self.state = CallState.CONNECTED
            self._deadline = None
            return self.call_id

    def reject(self) -> str:
        with self._lock:
            if self.state is not CallState.RINGING or not self.call_id:
                raise RuntimeError("Brak połączenia przychodzącego "
                                   "do odrzucenia.")
            call_id = self.call_id
            self._reset()
            return call_id

    def end(self) -> str | None:
        """Zakończ połączenie w dowolnym stanie; zwraca call_id lub None."""
        with self._lock:
            if self.state is CallState.IDLE:
                return None
            call_id = self.call_id
            self._reset()
            return call_id

    def on_accept(self, call_id: str) -> bool:
        with self._lock:
            if self.state is CallState.CALLING and call_id == self.call_id:
                self.state = CallState.CONNECTED
                self._deadline = None
                return True
            return False

    def on_remote_end(self, call_id: str) -> bool:
        """Odrzucenie, zajętość albo zakończenie przez drugą stronę."""
        with self._lock:
            if self.state is not CallState.IDLE and call_id == self.call_id:
                self._reset()
                return True
            return False

    def tick(self, now: float | None = None) -> str | None:
        """Timeout dzwonienia; zwraca 'timeout' albo None."""
        with self._lock:
            now = time.monotonic() if now is None else now
            if (self.state in (CallState.CALLING, CallState.RINGING)
                    and self._deadline is not None
                    and now >= self._deadline):
                self._reset()
                return "timeout"
            return None

    def _reset(self) -> None:
        self.state = CallState.IDLE
        self.call_id = None
        self._deadline = None


def make_bell_pcm(volume: float = 0.25, frequency: float = 880.0,
                  duration_seconds: float = 0.45,
                  sample_rate: int = SAMPLE_RATE) -> bytes:
    """Krótki dzwoneczek PCM16: sinus z opadającą obwiednią."""
    count = int(sample_rate * duration_seconds)
    samples = array("h")
    for i in range(count):
        envelope = math.exp(-4.0 * i / count)
        value = volume * envelope * math.sin(
            2.0 * math.pi * frequency * i / sample_rate)
        samples.append(max(-32767, min(32767, int(value * 32767))))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples.tobytes()


def incoming_call_announcement(user: UserProfile) -> str:
    """
    Krótka informacja do dzwonka: kto próbuje się połączyć.

    Nazwa pochodzi wyłącznie z lokalnej książki adresowej, nigdy
    z danych przysłanych przez dzwoniącego.
    """
    return (f"Połączenie przychodzące od: {user.display_name} ({user.id}). "
            "odbierz albo odrzuć.")


def speak_announcement(text: str) -> bool:
    """
    Wypowiada komunikat systemowym TTS, jeśli jest dostępny
    (espeak-ng/espeak na Linuksie, say na macOS, SAPI na Windows).
    Zwraca False, gdy żaden syntezator nie jest dostępny — wtedy
    informacja o dzwoniącym jest tylko wypisana w terminalu.
    """
    commands: list[list[str]] = []
    for tool in ("espeak-ng", "espeak"):
        path = shutil.which(tool)
        if path:
            commands.append([path, "-v", "pl", text])
            break
    if shutil.which("say"):
        commands.append(["say", text])
    if sys.platform.startswith("win"):
        script = ("Add-Type -AssemblyName System.Speech; "
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.Speak([Console]::In.ReadToEnd())")
        commands.append(["powershell", "-NoProfile", "-Command", script])

    for command in commands:
        try:
            result = subprocess.run(
                command, input=text if sys.platform.startswith("win")
                else None, text=True, timeout=15,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return True
    return False


# ---------------------------------------------------------------------------
# Kryptografia
# ---------------------------------------------------------------------------

def derive_key(passphrase: str) -> bytes:
    """Wyprowadza klucz AES-256 z hasła współdzielonego przez rozmówców."""
    if len(passphrase) < 12:
        raise ValueError("Hasło powinno mieć co najmniej 12 znaków.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_BYTES,
        salt=KDF_SALT,
        iterations=KDF_ITERATIONS,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def encode_user_id(user_id: str) -> bytes:
    if not USER_ID_RE.match(user_id):
        raise ValueError(f"Nieprawidłowe id użytkownika: {user_id!r}")
    return user_id.encode("ascii").ljust(USER_ID_BYTES, b"\x00")


def decode_user_id(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="strict")


def peek_sender_id(data: bytes) -> str:
    """
    Czyta identyfikator nadawcy z jawnego nagłówka, bez odszyfrowywania.

    Dzięki temu pakiety od osób spoza listy znajomych odrzucamy od razu.
    Sam nagłówek nie dowodzi tożsamości — dowodzi jej dopiero poprawne
    odszyfrowanie AES-GCM hasłem wspólnym dla tej pary użytkowników.
    """
    return peek_sender_identity(data)[0]


def peek_sender_identity(data: bytes) -> tuple[str, str]:
    """Czyta (id nadawcy, unikalny adres sieciowy) z jawnego nagłówka."""
    if len(data) < HEADER.size:
        raise ValueError("Pakiet jest za krótki.")
    magic, version, _kind, raw_sender, raw_network, *_ = \
        HEADER.unpack_from(data)
    if magic != MAGIC:
        raise ValueError("Nieprawidłowy format pakietu.")
    if version != VERSION:
        raise ValueError(f"Nieobsługiwana wersja protokołu: {version}")
    sender_id = decode_user_id(raw_sender)
    if not USER_ID_RE.match(sender_id):
        raise ValueError("Nieprawidłowy identyfikator nadawcy.")
    network_id = raw_network.split(b"\x00", 1)[0].decode(
        "ascii", errors="strict")
    return sender_id, normalize_network_id(network_id) if network_id else ""


def peek_packet_kind(data: bytes) -> int:
    if len(data) < HEADER.size:
        raise ValueError("Pakiet jest za krótki.")
    magic, version, kind, *_ = HEADER.unpack_from(data)
    if magic != MAGIC or version != VERSION:
        raise ValueError("Nieprawidłowy format pakietu.")
    if kind not in (KIND_AUDIO, KIND_CONTROL):
        raise ValueError(f"Nieznany rodzaj pakietu: {kind}")
    return kind


class PacketCipher:
    """Szyfruje i odszyfrowuje pojedyncze ramki audio (AES-256-GCM)."""

    def __init__(self, passphrase: str, sender_id: str = "local",
                 session_id: bytes | None = None,
                 sender_network_id: str = "") -> None:
        self._aesgcm = AESGCM(derive_key(passphrase))
        self.sender_id = sender_id
        self.sender_network_id = (normalize_network_id(sender_network_id)
                                  if sender_network_id else "")
        self.session_id = session_id or os.urandom(8)
        if len(self.session_id) != 8:
            raise ValueError("session_id musi mieć dokładnie 8 bajtów.")

    def encrypt_frame(self, sequence: int, pcm: bytes,
                      timestamp_ms: int | None = None) -> bytes:
        return self._encrypt(sequence, pcm, KIND_AUDIO, timestamp_ms)

    def encrypt_control(self, sequence: int, message: dict,
                        timestamp_ms: int | None = None) -> bytes:
        """Pakiet sterujący: invite/ringing/accept/reject/busy/end."""
        if message.get("type") not in CONTROL_TYPES:
            raise ValueError(
                f"Nieznany typ komunikatu: {message.get('type')}. "
                "Obcy użytkownik nie może ingerować w ustawienia "
                "książki ani systemu innego użytkownika.")
        payload = json.dumps(message, separators=(",", ":")).encode("utf-8")
        return self._encrypt(sequence, payload, KIND_CONTROL, timestamp_ms)

    def _encrypt(self, sequence: int, payload: bytes, kind: int,
                 timestamp_ms: int | None = None) -> bytes:
        if timestamp_ms is None:
            timestamp_ms = int(time.time() * 1000)
        nonce = os.urandom(NONCE_BYTES)
        payload_length = NONCE_BYTES + len(payload) + 16
        header = HEADER.pack(
            MAGIC, VERSION, kind, encode_user_id(self.sender_id),
            self.sender_network_id.encode("ascii").ljust(
                NETWORK_ID_BYTES, b"\x00"),
            self.session_id, sequence, timestamp_ms, payload_length,
        )
        ciphertext = self._aesgcm.encrypt(nonce, payload, header)
        return header + nonce + ciphertext

    def decrypt_packet(self, data: bytes) -> VoicePacket:
        if len(data) < HEADER.size + NONCE_BYTES + 16:
            raise ValueError("Pakiet jest za krótki.")
        magic, version, kind, raw_sender, raw_network, session_id, \
            sequence, timestamp_ms, payload_length = HEADER.unpack_from(data)
        if magic != MAGIC:
            raise ValueError("Nieprawidłowy format pakietu.")
        if version != VERSION:
            raise ValueError(f"Nieobsługiwana wersja protokołu: {version}")
        payload = data[HEADER.size:]
        if len(payload) != payload_length:
            raise ValueError("Długość pakietu nie zgadza się z nagłówkiem.")
        nonce, ciphertext = payload[:NONCE_BYTES], payload[NONCE_BYTES:]
        try:
            pcm = self._aesgcm.decrypt(nonce, ciphertext, data[:HEADER.size])
        except InvalidTag as exc:
            raise ValueError("Błędne hasło albo uszkodzony pakiet.") from exc
        network_id = raw_network.split(b"\x00", 1)[0].decode(
            "ascii", errors="strict")
        return VoicePacket(
            session_id, sequence, timestamp_ms, pcm,
            sender_id=decode_user_id(raw_sender), kind=kind,
            network_id=(normalize_network_id(network_id)
                        if network_id else ""))


def parse_control(packet: VoicePacket) -> dict:
    """Dekoduje odszyfrowany pakiet sterujący do słownika."""
    if packet.kind != KIND_CONTROL:
        raise ValueError("To nie jest pakiet sterujący.")
    message = json.loads(packet.pcm.decode("utf-8"))
    if not isinstance(message, dict) \
            or message.get("type") not in CONTROL_TYPES \
            or not isinstance(message.get("call_id"), str):
        raise ValueError("Nieprawidłowy komunikat sterujący.")
    return message


# ---------------------------------------------------------------------------
# Ochrona przed powtórkami i jitter buffer
# ---------------------------------------------------------------------------

class ReplayWindow:
    """Odrzuca duplikaty i bardzo stare pakiety w obrębie sesji."""

    def __init__(self, window: int = 128) -> None:
        self.window = window
        self._highest: dict[bytes, int] = {}
        self._seen: dict[bytes, set[int]] = {}

    def accept(self, packet: VoicePacket) -> bool:
        seen = self._seen.setdefault(packet.session_id, set())
        highest = self._highest.get(packet.session_id, -1)
        if packet.sequence in seen:
            return False
        if packet.sequence <= highest - self.window:
            return False
        seen.add(packet.sequence)
        if packet.sequence > highest:
            self._highest[packet.session_id] = packet.sequence
            cutoff = packet.sequence - self.window
            self._seen[packet.session_id] = {s for s in seen if s > cutoff}
        return True


@dataclass
class JitterBuffer:
    """Układa pakiety w kolejności numerów, pomijając zbyt długie luki."""

    max_packets: int = 5
    _session_id: bytes | None = None
    _expected: int | None = None
    _heap: list[tuple[int, VoicePacket]] = field(default_factory=list)

    def push(self, packet: VoicePacket) -> list[VoicePacket]:
        if packet.session_id != self._session_id:
            self._session_id = packet.session_id
            self._expected = packet.sequence
            self._heap.clear()

        assert self._expected is not None
        if packet.sequence < self._expected:
            return []

        heapq.heappush(self._heap, (packet.sequence, packet))
        ready: list[VoicePacket] = []

        while self._heap:
            if self._heap[0][0] == self._expected:
                _, item = heapq.heappop(self._heap)
                ready.append(item)
                self._expected += 1
            elif len(self._heap) > self.max_packets:
                self._expected = self._heap[0][0]
            else:
                break
        return ready


def rms_level(pcm: bytes) -> float:
    """Poziom głośności ramki PCM16 (do prostego VAD)."""
    samples = array("h")
    samples.frombytes(pcm[:len(pcm) - (len(pcm) % 2)])
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5


# ---------------------------------------------------------------------------
# Silnik komunikatora (sieć + audio)
# ---------------------------------------------------------------------------

class Communicator:
    """
    Sesja 1:1 z wybranym znajomym z książki adresowej.

    Konstruktor odmawia utworzenia sesji, jeśli `peer_user_id` nie jest
    aktywnym znajomym. Odbiornik odrzuca pakiety od każdego innego
    nadawcy, także od pozostałych znajomych (to sesja z jedną osobą).
    """

    def __init__(self, *, address_book: AddressBook, peer_user_id: str,
                 peer: tuple[str, int] | None = None,
                 listen_port: int = 5005,
                 passphrase: str | None = None,
                 config: ChannelConfig | None = None,
                 input_device: int | str | None = None,
                 output_device: int | str | None = None,
                 dnd: bool = False,
                 voice_announcement: bool = True,
                 address_book_path: str | Path | None = None,
                 voice_samples_dir: str | Path = "voice_samples",
                 sample_seconds: float = DEFAULT_SAMPLE_SECONDS,
                 spam_limit: int = SPAM_WORD_LIMIT,
                 spam_window_seconds: float = SPAM_WINDOW_SECONDS,
                 spam_kick_seconds: float = SPAM_KICK_SECONDS,
                 stealth: bool = False,
                 transport: str = "udp",
                 redis_signaling=None,
                 asr_engine: str | None = None,
                 voice_isolator: bool = False,
                 voice_delivery: str | None = None,
                 v2k_backend=None,
                 tts: str | None = None,
                 piper_tts=None,
                 telemetry: Telemetry | None = None,
                 sender_consent: SenderConsentGate | None = None,
                 chatbot: ChatbotSession | None = None,
                 webrtc_config: WebRtcConfig | None = None,
                 webrtc_factory=None,
                 jarvis_audio_bridge=None
                 ) -> None:
        self.address_book = address_book
        self.address_book_path = address_book_path
        # Telemetria OpenTelemetry (telemetry.py): domyślnie
        # wyłączona, bez treści myśli/wiadomości i bez kontaktów.
        self.telemetry = telemetry or get_telemetry()
        # Bramka zgody nadawcy właściciela lokalnego systemu
        # (sender_consent.py): jawne komendy na jednorazowych
        # tokenach, transmisje w tle domyślnie wyłączone.
        # attach_sender_consent na końcu konstruktora dopina
        # kategorie świadomie skonfigurowane (telemetria/Redis)
        # i czyszczenie kolejek przy zgoda wylacz.
        self.sender_consent = sender_consent or SenderConsentGate()
        # Chatbot (chatbot.py): osobny kontakt-bot, nie człowiek
        # i nie znajomy, domyślnie wyłączony. Stan włączenia żyje
        # we wpisie relation="bot" w książce właściciela; backend
        # z konfiguracji środowiska (DeepSeek/OpenAI/Ollama),
        # klucz tylko ze zmiennej środowiskowej.
        self.chatbot = chatbot or ChatbotSession.from_env()
        _bot_contact = address_book.chatbot_contact()
        if _bot_contact is not None and _bot_contact.enabled:
            self.chatbot.enabled = True
        self._ptt_consent_token = None
        self._voice_consent_tokens: set = set()
        # RTT (rtt.py): tekst na żywo w zaakceptowanym połączeniu,
        # domyślnie wyłączony u obu stron. Token zgody nadawcy na
        # strumień wydaje jawna komenda rtt wlacz; zgoda wylacz,
        # rozłączenie i zmiana rozmówcy gaszą RTT i historię.
        self.rtt = RttChannel()
        self._rtt_consent_token = None
        # WebRTC (webrtc_transport.py): transport poza LAN,
        # tworzony dopiero po akceptacji połączenia. STUN/TURN
        # tylko z konfiguracji użytkownika, żaden obcy serwer
        # domyślnie; bez aiortc niedostępny z jasnym powodem.
        self.webrtc_config = webrtc_config
        self._webrtc_factory = webrtc_factory
        self.webrtc: WebRtcTransport | None = None
        # Opcjonalny most Jarvis: domyślnie wyłączony, aktywowany
        # wyłącznie jawną akcją użytkownika dla bieżącego call_id.
        self.jarvis_audio_bridge = jarvis_audio_bridge
        self._webrtc_consent_token = None
        # Egzekwowanie reguły: bez wpisu "znajomy" nie ma połączenia.
        self.peer_user = address_book.require_friend(peer_user_id)
        self.peer = peer or self.peer_user.endpoint()
        self.listen_port = listen_port
        self.config = config or ChannelConfig()
        self.input_device = input_device
        self.output_device = output_device
        self._fallback_passphrase = passphrase

        pair_passphrase = resolve_passphrase(self.peer_user, passphrase)
        if not pair_passphrase:
            raise ValueError(
                "Brak hasła dla tej pary użytkowników: ustaw "
                "passphrase_env w książce adresowej albo podaj hasło "
                "przy uruchomieniu.")
        if not address_book.self_user.network_id:
            raise ValueError(
                "Brak unikalnego adresu sieciowego właściciela książki. "
                "Dodaj go w swoim systemie: --set-network-id "
                f"{address_book.self_user.id} AA:BB:CC:DD:EE:FF")
        if not self.peer_user.network_id:
            raise ValueError(
                f"Znajomy {self.peer_user.id} nie ma unikalnego adresu "
                "sieciowego. Dodaj go w swoim systemie: --set-network-id "
                f"{self.peer_user.id} AA:BB:CC:DD:EE:FF")
        # Maskowanie adresu w pakietach (stealth): wychodzi pseudonim
        # wyliczony z hasła pary i epoki godzinowej (HMAC), prawdziwy
        # adres zostaje w książce. Odbiorca wylicza ten sam pseudonim,
        # więc kontrola adresu działa dalej w pełni.
        self.stealth = stealth
        self._pair_passphrase = pair_passphrase
        self.masked_network_id = (
            derive_masked_network_id(pair_passphrase,
                                     address_book.self_user.id)
            if stealth else None)
        self.cipher = PacketCipher(
            pair_passphrase, sender_id=address_book.self_user.id,
            sender_network_id=(self.masked_network_id
                               or address_book.self_user.network_id))
        self._receive_cipher = PacketCipher(
            pair_passphrase, sender_id=self.peer_user.id,
            sender_network_id=self.peer_user.network_id)

        # Domyślnie disabled: brak połączenia, dopóki ktoś go nie
        # zainicjuje, a druga strona nie zaakceptuje.
        self.call = CallManager(
            peer_id=self.peer_user.id,
            availability=(Availability.DND if dnd
                          else Availability.DISABLED))
        self.replay = ReplayWindow()
        self.jitter = JitterBuffer(max_packets=self.config.jitter_packets)
        self.transmitting = threading.Event()
        self.stop_event = threading.Event()
        self._sequence = 0
        self._control_sequence = 0
        self._control_lock = threading.Lock()
        self._stream_lock = threading.Lock()
        self._ringing_notified_for: str | None = None
        self.voice_announcement = voice_announcement
        self.voice_samples_dir = voice_samples_dir
        self.sample_seconds = sample_seconds
        self.fish_voice = FishAudioVoice()
        # Backend TTS myśli/powiedz: parametr > zmienna
        # COMMUNICATOR_TTS > konfiguracja kanału (domyślnie auto).
        self.tts_choice = (tts or os.environ.get("COMMUNICATOR_TTS")
                           or self.config.tts or "auto").lower()
        if self.tts_choice not in TTS_CHOICES:
            raise ValueError(
                f"Nieznany backend TTS: {self.tts_choice!r} "
                "(auto, piper albo system).")
        # Piper (piper_tts.py): lokalny TTS offline z modelem
        # SKLONOWANEGO głosu nadawcy (prywatny plik .onnx
        # użytkownika, nigdy w repo/paczkach). Bez binarki albo
        # modelu backend jest niedostępny i tor spada na Fish
        # Audio / TTS systemowy / tekst; nic nie jest pobierane
        # z sieci ani od innych użytkowników.
        self.piper_tts = piper_tts if piper_tts is not None \
            else PiperTTS.from_env()
        # Przepływ myśli (thought_voice.py): tekst ze źródła myśli
        # czeka w kolejce do akceptacji połączenia, potem jest
        # wypowiadany domyślnym głosem nadawcy. Prototyp nie czyta
        # myśli — źródło oddaje gotowy tekst.
        self.thought_pipeline = ThoughtVoicePipeline(
            max_chars=MAX_TEXT_MESSAGE_CHARS)
        self.typed_thoughts = TypedThoughtSource()
        self.call_queue: list[str] = []  # kolejka dla "polacz all"
        self.spam_guard = SpamGuard(limit=spam_limit,
                                    window_seconds=spam_window_seconds,
                                    kick_seconds=spam_kick_seconds)
        self._announced_call_id: str | None = None
        self._send_queue: queue.Queue[bytes] = queue.Queue(maxsize=50)
        self._play_queue: queue.Queue[bytes] = queue.Queue(maxsize=50)
        # Kanał dostarczenia głosu odbiorcy (voice_delivery.py):
        # domyślnie słuchawki/głośnik; "v2k" to interfejs pod
        # przyszły backend, bez niego fallback na słuchawki.
        # Odbiorca wyłącza/wycisza kanał komendą kanal wycisz.
        self.voice_router = VoiceDeliveryRouter(
            headphones=HeadphoneChannel(sink=self._play_pcm),
            v2k=V2KChannel(backend=v2k_backend),
            preferred=voice_delivery or self.config.voice_delivery)
        self._known_sessions: set[bytes] = set()
        self.opus = OpusCodec() if self.config.codec == "opus" else None
        self._rejected_senders: set[str] = set()
        # Reguła transport-tor: TCP przez SOCKS5 Tora do adresu .onion
        # znajomego; odbiór na lokalnym porcie TCP (usługa onion).
        self.transport = transport
        # Sygnalizacja Redis (opcjonalna, --redis-url): presence z TTL
        # i skrzynka zaproszeń z ACK. None = wyłączona, sesja działa
        # jak dotychczas po UDP / transport-tor.
        self.redis_signaling = redis_signaling
        self._redis_warned = False
        # HarmoChrono: izolacja głosu z mikrofonu przed VAD/STT/PTT
        # (lokalnie, ONNX; bez pakietu dźwięk przechodzi bez zmian).
        self.voice_isolator = None
        if voice_isolator:
            from harmochrono_isolator import VoiceIsolator
            self.voice_isolator = VoiceIsolator(
                sample_rate=self.config.sample_rate)
            if not self.voice_isolator.available:
                print("HarmoChrono niedostępne (pip install harmochrono): "
                      "dźwięk z mikrofonu bez izolacji głosu.")
        # ASR komend: Vosk offline (domyślnie) albo Moses po polsku
        # (livekit-plugins-moses, language="pl", usługa hostowana).
        self.asr_engine = asr_engine
        self.speech_recognizer = None
        if asr_engine == "moses":
            from moses_stt import MosesRecognizer
            self.speech_recognizer = MosesRecognizer()
            if not self.speech_recognizer.available:
                print("Moses niedostępny (pip install "
                      "livekit-plugins-moses i MOSES_API_KEY): komendy "
                      "głosowe wyłączone, wpisywane działają dalej.")
        elif asr_engine == "vosk":
            from speech_commands import SpeechCommandRecognizer
            self.speech_recognizer = SpeechCommandRecognizer()
            if not self.speech_recognizer.available:
                print("Vosk niedostępny (pip install vosk i model polski "
                      "w VOSK_MODEL_DIR): komendy głosowe wyłączone.")
        elif asr_engine is not None:
            raise ValueError(f"Nieznany silnik ASR: {asr_engine!r} "
                             "(vosk albo moses).")
        self.book_mode = BookMode()
        # Historia wiadomości tekstowych tej sesji (tylko w pamięci):
        # dict z id, from/to, text, ts, direction, status
        # (wyslana/dostarczona/odebrana).
        self.text_messages: list[dict] = []
        self._text_lock = threading.Lock()
        self._seen_text_ids: set[str] = set()
        self._tor_sock: socket.socket | None = None
        self._tor_lock = threading.Lock()
        if transport == "tor":
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("127.0.0.1", listen_port))
            self.sock.listen(1)
            self.sock.settimeout(0.5)
        else:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("0.0.0.0", listen_port))
            self.sock.settimeout(0.5)
        self.attach_sender_consent(self.sender_consent)

    # -- bramka zgody nadawcy (właściciel lokalny) -------------------------

    def attach_sender_consent(self, gate: SenderConsentGate) -> None:
        """Podpina bramkę zgody nadawcy do tej sesji.

        Świadoma konfiguracja przy starcie włącza swoją kategorię:
        włączona telemetria (--telemetry) i sygnalizacja Redis
        (--redis-url, prezencja) — bez konfiguracji kategorie są
        wyłączone. Po jawnym zgoda wylacz nic nie włącza się samo
        przy tworzeniu sesji. Wyłączenie zgody czyści kolejkę myśli,
        kolejkę polacz all, kolejkę wysyłki audio i nadawanie PTT.
        """
        self.sender_consent = gate
        if not gate.explicitly_disabled:
            if self.telemetry.enabled:
                gate.enable_category(CATEGORY_TELEMETRY)
            if self.redis_signaling is not None:
                gate.enable_category(CATEGORY_PRESENCE)
            if self.asr_engine == "moses":
                # --asr-engine moses: świadomy wybór hostowanego
                # ASR; zgoda wylacz zatrzymuje wysyłkę audio.
                gate.enable_category(CATEGORY_CLOUD_STT)
        attach = getattr(self.telemetry, "attach_sender_consent", None)
        if attach is not None:
            attach(gate)
        gate.on_disable(self._on_sender_consent_disabled)

    def _on_sender_consent_disabled(self) -> None:
        """zgoda wylacz: natychmiastowy stop, bez cichego wznowienia."""
        self.transmitting.clear()
        self._ptt_consent_token = None
        self._voice_consent_tokens.clear()
        self.call_queue = []
        # Kolejka myśli: wyczyszczona, nie pójdzie po czasie ani po
        # ponownym zgoda wlacz.
        self._clear_thought_queue("zgoda nadawcy wyłączona")
        # Historia rozmowy z chatbotem też znika: zgoda wylacz
        # to natychmiastowy stop transmisji wychodzących.
        self.chatbot.clear_history()
        # RTT też gaśnie natychmiast, historia znika.
        self._rtt_consent_token = None
        self.rtt.reset()
        self._close_webrtc()
        # Ramki audio czekające na wysyłkę też znikają.
        while True:
            try:
                self._send_queue.get_nowait()
            except queue.Empty:
                break

    def set_sender_consent(self, enabled: bool) -> dict:
        """Komenda zgoda wlacz/wylacz właściciela lokalnego systemu."""
        if enabled:
            self.sender_consent.enable_automatic()
            print("Zgoda nadawcy: transmisje automatyczne/w tle "
                  "WŁĄCZONE (ponowna wysyłka, prezencja, telemetria, "
                  "kolejka polacz all). Wyłączenie: zgoda wylacz.")
        else:
            self.sender_consent.disable()
            print("Zgoda nadawcy: transmisje automatyczne/w tle "
                  "WYŁĄCZONE. Kolejka myśli i wysyłki wyczyszczona, "
                  "nadawanie zatrzymane. Jawna komenda dalej działa "
                  "na tę jedną transmisję.")
        return self.sender_consent.status()

    def sender_consent_status(self) -> dict:
        return self.sender_consent.status()

    # -- chatbot: osobny kontakt-bot, nie znajomy -------------------------

    def set_chatbot_enabled(self, enabled: bool) -> dict:
        """chatbot wlacz/wylacz: tylko właściciel lokalny systemu.

        Włączenie pokazuje ostrzeżenie o zewnętrznym dostawcy
        (DeepSeek/API) albo notkę o lokalnym Ollama. Bot nie pisze
        pierwszy; rozmowa tylko komendą użytkownika.
        """
        self.address_book.set_chatbot_enabled(enabled)
        self._save_book()
        if enabled:
            print(self.chatbot.enable())
            print("Pisz: wiadomosc do chatbota <tekst> albo "
                  "chatbot <tekst>. Wyłączenie: chatbot wylacz.")
        else:
            self.chatbot.disable()
            print(f"{CHATBOT_LABEL} wyłączony, historia rozmowy "
                  "z botem wyczyszczona.")
        return self.chatbot.status()

    def chatbot_status(self) -> dict:
        return self.chatbot.status()

    def ask_chatbot(self, text: str):
        """Jedna wiadomość do chatbota z jawnej komendy użytkownika.

        Bramka zgody nadawcy: token na dokładnie tę treść do
        odbiorcy "chatbot". Odpowiedź oznaczona jako chatbot,
        głos systemowy, nigdy sklonowany głos użytkownika.
        Telemetria bez treści i bez klucza API.
        """
        cleaned = (text or "").strip()
        token = self.sender_consent.issue_explicit(
            "chatbot", peer_id=CHATBOT_ID, payload=cleaned)
        try:
            reply = self.chatbot.ask(
                cleaned, consent_gate=self.sender_consent,
                consent_token=token)
        except (ChatbotError, ConsentDenied, PermissionError,
                ValueError) as exc:
            self.sender_consent.revoke(token)
            self.telemetry.record(
                "chatbot.message", "error", source="chatbot",
                length_bucket=telemetry_length_bucket(len(cleaned)))
            print(exc)
            return None
        self.telemetry.record(
            "chatbot.message", "ok", source="chatbot",
            length_bucket=telemetry_length_bucket(len(cleaned)))
        print(f"Ty (wiadomość do chatbota): {cleaned}")
        print(reply.formatted())
        return reply

    def _chatbot_command(self, parsed: ParsedCommand) -> None:
        if parsed.command == "chatbot_ask":
            self.ask_chatbot(parsed.text or "")
        elif parsed.argument == "on":
            try:
                self.set_chatbot_enabled(True)
            except ValueError as exc:
                print(exc)
        elif parsed.argument == "off":
            try:
                self.set_chatbot_enabled(False)
            except ValueError as exc:
                print(exc)
        else:
            status = self.chatbot_status()
            print(f"{CHATBOT_LABEL}: "
                  + ("włączony" if status["enabled"] else "wyłączony")
                  + (f", backend {status['provider']} "
                     f"({status['model']})"
                     if status["available"]
                     else f", niedostępny: {status['reason']}")
                  + ". Komendy: chatbot wlacz | chatbot wylacz | "
                    "wiadomosc do chatbota <tekst>.")


    # -- RTT: tekst na żywo w zaakceptowanym połączeniu -------------------

    def set_rtt_enabled(self, enabled: bool) -> dict:
        """rtt wlacz/wylacz właściciela lokalnego systemu.

        Włączenie tylko w zaakceptowanym połączeniu ze znajomym;
        jawna komenda to zgoda nadawcy na ten strumień (token na
        ramki RTT tego połączenia). Wyłączenie zatrzymuje strumień
        natychmiast, czyści bieżący tekst i historię i zgłasza
        rozmówcy rtt_state off, żeby jego nadawanie też stanęło.
        """
        if enabled:
            if not self.call.audio_allowed or not self.call.call_id:
                print("RTT: brak zaakceptowanego połączenia. "
                      "Najpierw zadzwon do znajomego i poczekaj "
                      "na akceptację, potem rtt wlacz.")
                return self.rtt_status()
            if not self.address_book.can_connect(self.peer_user.id):
                print("RTT: tylko aktywny znajomy z książki "
                      "adresowej.")
                return self.rtt_status()
            self.rtt.set_local_enabled(True)
            self._rtt_consent_token = \
                self.sender_consent.issue_explicit(
                    "rtt", peer_id=self.peer_user.id,
                    payload=("rtt-stream", self.call.call_id))
            sent = self._send_control(
                "rtt_state", self.call.call_id,
                extra={"rtt_enabled": True},
                consent_token=self._control_token(
                    "rtt_state", self.call.call_id),
                consent_payload=("rtt_state", self.call.call_id,
                                 None, False, None))
            print("RTT włączony u Ciebie. Znaki pójdą na żywo, "
                  "gdy rozmówca też włączy RTT u siebie "
                  "(rtt wlacz). Wyłączenie: rtt wylacz."
                  if sent else
                  "RTT: nie udało się zgłosić włączenia "
                  "rozmówcy (brak zgody nadawcy).")
        else:
            was_enabled = self.rtt.local_enabled
            self.rtt.set_local_enabled(False)
            if self._rtt_consent_token is not None:
                self.sender_consent.revoke(self._rtt_consent_token)
                self._rtt_consent_token = None
            if was_enabled and self.call.call_id:
                self._send_control(
                    "rtt_state", self.call.call_id,
                    extra={"rtt_enabled": False},
                    consent_token=self._control_token(
                        "rtt_state", self.call.call_id),
                    consent_payload=("rtt_state", self.call.call_id,
                                     None, False, None))
            print("RTT wyłączony. Strumień zatrzymany, bieżący "
                  "tekst i historia RTT wyczyszczone.")
        return self.rtt_status()

    def rtt_status(self) -> dict:
        status = self.rtt.status()
        status["connected"] = bool(self.call.audio_allowed)
        return status

    def _rtt_ready(self) -> bool:
        if not self.call.audio_allowed or not self.call.call_id:
            print("RTT: brak zaakceptowanego połączenia, nic "
                  "nie wysłano.")
            return False
        if not self.address_book.can_connect(self.peer_user.id):
            print("RTT: tylko aktywny znajomy z książki adresowej.")
            return False
        if not self.rtt.local_enabled:
            print("RTT wyłączony u Ciebie. Włącz: rtt wlacz.")
            return False
        if not self.rtt.peer_enabled:
            print("RTT: rozmówca nie włączył RTT u siebie, nic "
                  "nie wysłano.")
            return False
        return True

    def _send_rtt_frame(self, frame: RttFrame) -> bool:
        sent = self._send_control(
            "rtt", self.call.call_id,
            text=frame.text or None,
            extra={"rtt_seq": frame.seq, "rtt_op": frame.op,
                   "rtt_count": frame.count},
            consent_token=self._rtt_consent_token,
            consent_kind="rtt",
            consent_payload=("rtt-stream", self.call.call_id),
            consent_consume=False)
        if sent:
            self.telemetry.record(
                "rtt.frame", "sent", direction="out",
                length_bucket=telemetry_length_bucket(
                    len(frame.text)))
        return sent

    def send_rtt_text(self, text: str) -> int:
        """Znaki RTT na żywo; zwraca liczbę wysłanych ramek."""
        if not self._rtt_ready():
            return 0
        try:
            frames = self.rtt.make_insert_frames(text or "")
        except RttError as exc:
            print(exc)
            return 0
        sent = 0
        for frame in frames:
            if not self._send_rtt_frame(frame):
                print("RTT zablokowane: brak zgody nadawcy na "
                      "ten strumień (rtt wlacz).")
                break
            sent += 1
        return sent

    def send_rtt_backspace(self, count: int = 1) -> bool:
        if not self._rtt_ready():
            return False
        return self._send_rtt_frame(
            self.rtt.make_backspace_frame(count))

    def send_rtt_newline(self) -> bool:
        if not self._rtt_ready():
            return False
        return self._send_rtt_frame(self.rtt.make_newline_frame())

    def _rtt_command(self, parsed: ParsedCommand) -> None:
        if parsed.command == "rtt_text":
            if self.send_rtt_text(parsed.text or ""):
                self.send_rtt_newline()
                print(f"Ty (RTT na żywo): {parsed.text}")
        elif parsed.argument == "on":
            self.set_rtt_enabled(True)
        elif parsed.argument == "off":
            self.set_rtt_enabled(False)
        else:
            status = self.rtt_status()
            print("RTT: u Ciebie "
                  + ("włączony" if status["local_enabled"]
                     else "wyłączony")
                  + ", u rozmówcy "
                  + ("włączony" if status["peer_enabled"]
                     else "wyłączony")
                  + (", strumień aktywny" if status["active"]
                     else "")
                  + ". Komendy: rtt wlacz | rtt wylacz | "
                    "rtt <tekst>.")


    # -- WebRTC: transport poza LAN, sygnalizacja kanałem sesji ----------

    def _start_webrtc(self, *, initiator: bool) -> None:
        """Start WebRTC dopiero po akceptacji połączenia.

        Sygnalizacja SDP/ICE idzie szyfrowanym kanałem kontrolnym
        sesji tylko do tego znajomego; STUN/TURN tylko z
        konfiguracji użytkownika (webrtc_config / zmienne
        COMMUNICATOR_STUN_URL, COMMUNICATOR_TURN_URL), żaden obcy
        serwer domyślnie. Jawna komenda zadzwon/odbierz to zgoda
        na tę rozmowę (token bramki nadawcy); zgoda wylacz zamyka
        transport. Bez aiortc: jasny powód, rozmowa działa dalej
        dotychczasowym transportem sygnalizacji/tekstu.
        """
        if self.transport != "webrtc":
            return
        if not self.call.audio_allowed or not self.call.call_id:
            return
        if self.webrtc is not None:
            return
        call_id = self.call.call_id
        token = self.sender_consent.issue_explicit(
            "webrtc", peer_id=self.peer_user.id,
            payload=("webrtc", call_id))
        self._webrtc_consent_token = token

        def send_signal(signal: dict) -> None:
            self._send_control(
                "webrtc_signal", call_id, extra={"signal": signal},
                consent_token=token, consent_kind="webrtc",
                consent_payload=("webrtc", call_id),
                consent_consume=False)

        def can_connect(peer_id: str) -> bool:
            return (peer_id == self.peer_user.id
                    and self.address_book.can_connect(peer_id)
                    and self.call.audio_allowed
                    and self.call.call_id == call_id)

        def on_audio(pcm: bytes) -> None:
            self.voice_router.deliver_pcm(
                pcm, sender_id=self.peer_user.id,
                can_connect=can_connect(self.peer_user.id),
                audio_allowed=self.call.audio_allowed)
            bridge = self.jarvis_audio_bridge
            if bridge is not None and bridge.enabled:
                bridge.feed_remote_audio(pcm, session_id=call_id)

        def on_text(text: str) -> None:
            print(f"\nWebRTC tekst {self.peer_user.display_name}: "
                  f"{text}")

        def on_state(state: str) -> None:
            print(f"WebRTC: stan {state}.")

        transport = WebRtcTransport(
            self.peer_user.id,
            send_signal=send_signal,
            can_connect=can_connect,
            audio_allowed=lambda peer_id: (
                can_connect(peer_id)
                and self.voice_router.channel(
                    self.voice_router.preferred).enabled),
            on_audio_frame=on_audio,
            on_text=on_text,
            on_state=on_state,
            config=self.webrtc_config or WebRtcConfig.from_env(),
            local_id=self.address_book.self_user.id,
            peer_connection_factory=self._webrtc_factory)
        transport.attach_consent_gate(self.sender_consent, token)
        self.webrtc = transport
        bridge = self.jarvis_audio_bridge
        if bridge is not None and bridge.enabled:
            bridge.bind_transport(call_id, transport.send_audio_frame)
        if not transport.available:
            print(f"WebRTC niedostępne: "
                  f"{transport.unavailable_reason}. Zainstaluj "
                  "opcjonalną zależność: pip install -r "
                  "requirements-webrtc.txt. Sygnalizacja i tekst "
                  "działają jak dotychczas.")
            return
        if initiator:
            try:
                transport.start_offer()
            except (WebRtcError, ValueError) as exc:
                print(f"WebRTC: {exc}")

    def enable_jarvis_ai(self) -> bool:
        """Jawnie dołącz lokalny Jarvis do bieżącej zaakceptowanej rozmowy.

        Wywoływać wyłącznie z akcji użytkownika (np. przycisku UI).
        Nie otwiera mikrofonu; przekazuje Jarvisowi tylko audio peer-a.
        """
        bridge = self.jarvis_audio_bridge
        call_id = self.call.call_id
        if (bridge is None or self.webrtc is None or not call_id
                or not self.call.audio_allowed
                or not self.address_book.can_connect(self.peer_user.id)):
            return False
        if not bridge.enable(call_id):
            return False
        if not bridge.bind_transport(call_id, self.webrtc.send_audio_frame):
            bridge.disable(session_id=call_id)
            return False
        return True

    def disable_jarvis_ai(self) -> bool:
        """Natychmiast wyłącz Jarvisa w tej rozmowie (akcja użytkownika)."""
        bridge = self.jarvis_audio_bridge
        if bridge is None:
            return False
        return bridge.disable(session_id=self.call.call_id)

    def jarvis_ai_enabled(self) -> bool:
        bridge = self.jarvis_audio_bridge
        return bool(bridge is not None and bridge.enabled
                    and bridge.session_id == self.call.call_id
                    and self.call.audio_allowed)

    def _close_webrtc(self) -> None:
        if self.jarvis_audio_bridge is not None:
            self.jarvis_audio_bridge.disable()
        if self.webrtc is not None:
            try:
                self.webrtc.close()
            except Exception:
                pass
            self.webrtc = None
        if self._webrtc_consent_token is not None:
            self.sender_consent.revoke(self._webrtc_consent_token)
            self._webrtc_consent_token = None

    def webrtc_status(self) -> dict:
        if self.transport != "webrtc":
            return {"transport": self.transport, "state": "off"}
        if self.webrtc is None:
            return {"transport": "webrtc", "state": "idle",
                    "available": None}
        status = {"transport": "webrtc", "state": self.webrtc.state,
                  "available": self.webrtc.available,
                  "reason": self.webrtc.unavailable_reason}
        status.update(self.webrtc.stats())
        return status

    def _sender_consent_command(self, parsed: ParsedCommand) -> None:
        if parsed.argument == "on":
            self.set_sender_consent(True)
        elif parsed.argument == "off":
            self.set_sender_consent(False)
        else:
            status = self.sender_consent_status()
            print("Zgoda nadawcy: transmisje w tle "
                  + ("WŁĄCZONE" if status["automatic_enabled"]
                     else "wyłączone")
                  + f", kategorie: {status['categories'] or 'brak'}"
                  + (" (wyłączona komendą zgoda wylacz)"
                     if status["explicitly_disabled"] else "")
                  + ". Komendy: zgoda wlacz | zgoda wylacz.")

    def _control_token(self, message_type: str, call_id: str,
                       text: str | None = None, voice=False,
                       msg_id: str | None = None):
        """Token jawnej komendy na dokładnie ten komunikat kontrolny."""
        return self.sender_consent.issue_explicit(
            message_type, peer_id=self.peer_user.id,
            payload=(message_type, call_id, text, voice, msg_id))

    def authorized_cipher(self, sender_id: str,
                          network_id: str | None = None
                          ) -> PacketCipher | None:
        """
        Zwraca szyfr tylko wtedy, gdy nadawca jest wybranym znajomym
        z książki adresowej i jego unikalny adres sieciowy zgadza się
        z wpisem w książce. Inaczej None.
        """
        if sender_id != self.peer_user.id:
            return None
        if not self.address_book.can_connect(sender_id):
            return None
        if network_id is not None \
                and network_id != self.peer_user.network_id:
            # Znajomy maskuje adres pseudonimem z hasła pary (stealth):
            # przyjmujemy tylko dokładną wartość wyliczoną dla bieżącej
            # epoki ±1. Losowy zamaskowany MAC jest odrzucany.
            if not (self.stealth and is_valid_masked_network_id(
                    self._pair_passphrase, sender_id, network_id)):
                return None
        return self._receive_cipher

    # -- swobodne zarządzanie połączeniem -----------------------------------

    def switch_peer(self, user_id: str) -> None:
        """
        Przełącza sesję na innego znajomego, np. po komendzie
        "zadzwon do bakita". Dozwolone tylko w stanie disabled;
        nieznajomy jest odrzucany regułą książki adresowej.
        """
        if self.call.state is not CallState.IDLE:
            raise RuntimeError(
                "Najpierw zakończ bieżące połączenie komendą rozlacz.")
        peer_user = self.address_book.require_friend(user_id)
        if peer_user.id == self.peer_user.id:
            return
        # Myśli zakolejkowane do poprzedniego znajomego nie mogą
        # pójść do innego rozmówcy.
        self._clear_thought_queue("zmiana rozmówcy")
        self._rtt_consent_token = None
        self.rtt.reset()
        self._close_webrtc()
        pair_passphrase = resolve_passphrase(
            peer_user, self._fallback_passphrase)
        if not pair_passphrase:
            raise ValueError(
                f"Brak hasła dla pary z użytkownikiem {peer_user.id}.")
        self.peer_user = peer_user
        self.peer = peer_user.endpoint()
        if not peer_user.network_id:
            raise ValueError(
                f"Znajomy {peer_user.id} nie ma unikalnego adresu "
                "sieciowego. Dodaj go w swoim systemie: --set-network-id "
                f"{peer_user.id} AA:BB:CC:DD:EE:FF")
        self._pair_passphrase = pair_passphrase
        if self.stealth:
            self.masked_network_id = derive_masked_network_id(
                pair_passphrase, self.address_book.self_user.id)
        self.cipher = PacketCipher(
            pair_passphrase, sender_id=self.address_book.self_user.id,
            sender_network_id=(self.masked_network_id
                               or self.address_book.self_user.network_id
                               or ""))
        self._receive_cipher = PacketCipher(
            pair_passphrase, sender_id=peer_user.id,
            sender_network_id=peer_user.network_id)
        self.call.peer_id = peer_user.id
        self._known_sessions.clear()
        self._rejected_senders.clear()
        self._announced_call_id = None
        print(f"Wybrany znajomy: {peer_user.display_name} ({peer_user.id}).")

    def _send_control(self, message_type: str, call_id: str,
                      text: str | None = None,
                      voice: bool = False,
                      msg_id: str | None = None,
                      consent_token=None,
                      automatic_category: str | None = None,
                      protocol_response: bool = False,
                      extra: dict | None = None,
                      consent_payload=None,
                      consent_consume: bool = True,
                      consent_kind: str | None = None) -> bool:
        """Jedyne miejsce wysyłki komunikatów kontrolnych: bramka
        zgody nadawcy egzekwowana przed wysyłką.

        Transmisja przechodzi tylko jako: (a) jawna komenda na
        jednorazowym tokenie związanym z dokładnie tym komunikatem
        i odbiorcą, (b) transmisja automatyczna włączonej kategorii
        (zgoda wlacz / świadoma konfiguracja), albo (c) minimalna
        odpowiedź protokołu bez treści (ringing/busy/text_ack),
        blokowana po zgoda wylacz. Inaczej: blokada, zwraca False.
        """
        gate = self.sender_consent
        if consent_token is not None:
            allowed = gate.authorize_explicit(
                consent_token, consent_kind or message_type,
                peer_id=self.peer_user.id,
                payload=(consent_payload if consent_payload is not None
                         else (message_type, call_id, text, voice,
                               msg_id)),
                consume=consent_consume)
        elif automatic_category is not None:
            allowed = gate.allows_automatic(automatic_category)
        elif protocol_response:
            allowed = gate.allows_protocol_response()
        else:
            allowed = False
        if not allowed:
            print(f"\nTransmisja ({message_type}) zablokowana: brak "
                  "zgody nadawcy. Jawna komenda daje zgodę na tę "
                  "jedną transmisję, tło włącza zgoda wlacz.",
                  file=sys.stderr)
            return False
        message = {
            "type": message_type,
            "call_id": call_id,
            "from": self.address_book.self_user.id,
            "to": self.peer_user.id,
            "ts": int(time.time() * 1000),
        }
        if text is not None:
            message["text"] = text
        if voice:
            message["voice"] = True
        if msg_id is not None:
            message["msg_id"] = msg_id
        if extra:
            message.update(extra)
        with self._control_lock:
            packet = self.cipher.encrypt_control(
                self._control_sequence, message)
            self._control_sequence += 1
        try:
            self._send_packet(packet)
        except OSError as exc:
            # Błąd sieci to nie blokada zgody: transmisja była
            # dozwolona i podjęta, więc zwracamy True jak dotąd
            # (historia wiadomości zostaje, status bez text_ack).
            print(f"\nBłąd wysyłania komunikatu: {exc}", file=sys.stderr)
        return True

    def call_all_friends(self) -> None:
        """
        Komenda "polacz all": dzwoni do pierwszego aktywnego
        znajomego (jawna komenda = zgoda na tę jedną transmisję).
        Przejście do kolejnych po odrzuceniu, zajętości, braku
        odpowiedzi albo zakończeniu rozmowy to transmisja
        automatyczna po czasie i wymaga zgoda wlacz; bez niej
        kolejka jest czyszczona i nic nie dzwoni samo. Komenda
        rozlacz i zgoda wylacz przerywają całą kolejkę.
        """
        friends = self.address_book.friends()
        if not friends:
            print("Wszyscy (all): brak aktywnych znajomych w książce "
                  "adresowej, nie ma do kogo dzwonić.")
            return
        self.call_queue = [user.id for user in friends[1:]]
        print("Wszyscy (all): dzwonię kolejno do "
              + ", ".join(user.id for user in friends) + ".")
        try:
            self.switch_peer(friends[0].id)
        except (PermissionError, RuntimeError, ValueError) as exc:
            print(exc)
            self.call_queue = []
            return
        self.initiate_call()

    def call_noone(self) -> None:
        """Komenda "polacz noone": nikt, brak połączenia z kimkolwiek."""
        self.call_queue = []
        print("Nikt (noone): brak połączenia z kimkolwiek. "
              "Stan: disabled.")

    def _advance_call_queue(self) -> None:
        """Kolejna osoba z polacz all: transmisja automatyczna.

        Bez zgoda wlacz kolejka jest czyszczona (bez cichego
        wznowienia po późniejszym włączeniu) i nikt nie dzwoni sam.
        """
        if not self.call_queue:
            return
        if not self.sender_consent.allows_automatic(
                CATEGORY_CALL_QUEUE):
            print("Kolejka polacz all wyczyszczona: kolejna osoba "
                  "wymaga zgody na transmisje w tle (zgoda wlacz).")
            self.call_queue = []
            return
        next_id = self.call_queue.pop(0)
        try:
            self.switch_peer(next_id)
        except (PermissionError, RuntimeError, ValueError) as exc:
            print(exc)
            self._advance_call_queue()
            return
        self.initiate_call(automatic_category=CATEGORY_CALL_QUEUE)

    def initiate_call(self, *, automatic_category: str | None = None
                      ) -> None:
        """Inicjuj połączenie ze znajomym.

        Domyślnie jawna komenda zadzwon/polacz/mysl: zgoda na to
        jedno zaproszenie do tego znajomego. automatic_category
        tylko dla kolejki polacz all po czasie (zgoda wlacz).
        """
        if automatic_category is not None and not \
                self.sender_consent.allows_automatic(
                    automatic_category):
            print("Połączenie automatyczne zablokowane: brak zgody "
                  "nadawcy (zgoda wlacz).")
            return
        try:
            call_id = self.call.initiate()
        except RuntimeError as exc:
            self.telemetry.record("call.initiate", "rejected")
            print(exc)
            return
        self.telemetry.record("call.initiate", "ringing")
        self._ringing_notified_for = None
        if self.redis_signaling is not None:
            # Zaproszenie do skrzynki Redis to część tej jednej,
            # jawnie nakazanej transmisji (albo kolejki polacz all
            # przy zgoda wlacz): token wiąże je z tym znajomym
            # i tym połączeniem. Prezencja w tle to osobna kategoria.
            try:
                if automatic_category is None:
                    redis_token = self.sender_consent.issue_explicit(
                        "redis_invite", peer_id=self.peer_user.id,
                        payload=call_id)
                    self.sender_consent.require_explicit(
                        redis_token, "redis_invite",
                        peer_id=self.peer_user.id, payload=call_id)
                online = self.redis_signaling.is_online(self.peer_user.id)
                self.redis_signaling.send_invite(self.peer_user.id, call_id)
                print(f"Redis: {self.peer_user.display_name} jest "
                      f"{'online' if online else 'offline'}; zaproszenie "
                      "czeka w skrzynce do potwierdzenia (ACK).")
            except ConsentDenied as exc:
                print(exc)
            except Exception as exc:  # Redis niedostępny: dzwonimy dalej
                self._redis_warn(exc)
        if automatic_category is not None:
            self._send_control(
                "invite", call_id,
                automatic_category=automatic_category)
        else:
            self._send_control(
                "invite", call_id,
                consent_token=self._control_token("invite", call_id))
        print(f"Dzwonię do {self.peer_user.display_name} "
              f"({self.peer_user.id})… czekam na akceptację "
              f"(e = zakończ).")

    def accept_call(self) -> None:
        try:
            call_id = self.call.accept()
        except RuntimeError as exc:
            self.telemetry.record("call.accept", "rejected")
            print(exc)
            return
        self.telemetry.record("call.accept", "accepted")
        # Jawna komenda odbierz: zgoda na tę jedną akceptację.
        self._send_control(
            "accept", call_id,
            consent_token=self._control_token("accept", call_id))
        print("Połączenie zaakceptowane. Enter = nadawanie PTT, "
              "e = zakończ.")
        self._start_webrtc(initiator=False)
        self._flush_thought_queue()

    def reject_call(self) -> None:
        try:
            call_id = self.call.reject()
        except RuntimeError as exc:
            self.telemetry.record("call.reject", "rejected")
            print(exc)
            return
        self.telemetry.record("call.reject", "ok")
        self._send_control(
            "reject", call_id,
            consent_token=self._control_token("reject", call_id))
        self._clear_thought_queue("połączenie odrzucone")
        self._rtt_consent_token = None
        self.rtt.reset()
        self._close_webrtc()
        print("Połączenie odrzucone. Stan: disabled.")

    def end_call(self, *, notify: bool = True,
                 protocol_response: bool = False) -> None:
        """Zakończ połączenie w dowolnym stanie.

        Jawna komenda rozlacz to zgoda na ten jeden komunikat end;
        protocol_response tylko dla automatycznego kicka antyspam
        (komunikat bez treści, blokowany po zgoda wylacz)."""
        call_id = self.call.end()
        self.chatbot.clear_history()  # historia bota tylko w sesji
        self._rtt_consent_token = None
        self.rtt.reset()
        self._close_webrtc()  # historia RTT tylko w sesji
        self.call_queue = []  # rozlacz przerywa też kolejkę "all"
        self._clear_thought_queue("połączenie zakończone")
        self._stop_ptt()
        for token in list(self._voice_consent_tokens):
            self.sender_consent.revoke(token)
        self._voice_consent_tokens.clear()
        if call_id is None:
            print("Brak aktywnego połączenia. Stan: disabled.")
            return
        self.telemetry.record("call.end", "ended")
        if notify:
            if protocol_response:
                self._send_control("end", call_id,
                                   protocol_response=True)
            else:
                self._send_control(
                    "end", call_id,
                    consent_token=self._control_token("end", call_id))
        print("Połączenie zakończone. Stan: disabled.")

    def record_default_voice(self) -> None:
        """
        Komenda "nagraj probke glosu": jednorazowe nagranie próbki
        własnego głosu. Próbka staje się domyślnym głosem użytkownika
        bez możliwości zmiany; drugie nagranie jest odrzucane.
        """
        me = self.address_book.self_user
        try:
            voice = record_default_voice_once(
                self.voice_samples_dir, user_id=me.id,
                display_name=me.display_name,
                seconds=self.sample_seconds,
                device=self.input_device)
        except (ValueError, FileNotFoundError) as exc:
            print(exc)
            return
        print(voice.definition())
        print(f"Domyślny głos zapisany raz na zawsze "
              f"({voice.duration_seconds:.1f} s). Tym głosem będziesz "
              "mówić domyślnie; zmiany nie ma.")

    def send_chat_message(self, text: str) -> dict:
        """Wiadomość tekstowa do wybranego znajomego przez ten sam
        szyfrowany kanał kontrolny. Nie wymaga połączenia głosowego
        i go nie otwiera: audio dalej tylko po akceptacji. Nadawca
        musi być friend+enabled (konstruktor/switch_peer), obcy nie
        może pisać. Zwraca wpis historii; status zmieni się na
        "dostarczona" po text_ack od znajomego."""
        text = (text or "").strip()
        if not text:
            raise ValueError("Pusta wiadomość.")
        if len(text) > MAX_TEXT_MESSAGE_CHARS:
            raise ValueError(
                f"Wiadomość za długa (maks. {MAX_TEXT_MESSAGE_CHARS} "
                "znaków).")
        if not self.address_book.can_connect(self.peer_user.id):
            raise PermissionError(
                f"Brak połączenia z {self.peer_user.id}: wiadomość "
                "tylko do aktywnego znajomego z książki.")
        me = self.address_book.self_user
        own = self.spam_guard.feed(me.id, text)
        if own.is_spam:
            raise PermissionError(
                f"Antyspam: słowo {own.word!r} powtórzone "
                f"{own.count} razy. Wiadomość zablokowana.")
        entry = {
            "id": os.urandom(8).hex(),
            "from": me.id, "to": self.peer_user.id,
            "from_name": me.display_name,
            "to_name": self.peer_user.display_name,
            "text": text, "ts": int(time.time() * 1000),
            "direction": "out", "status": "wyslana",
        }
        with self._text_lock:
            self.text_messages.append(entry)
            self._seen_text_ids.add(entry["id"])
        # Jawna komenda wiadomosc: zgoda tylko na ten tekst do
        # tego znajomego (token jednorazowy w bramce nadawcy).
        sent = self._send_control(
            "text", self.call.call_id or "", text=text,
            msg_id=entry["id"],
            consent_token=self._control_token(
                "text", self.call.call_id or "", text=text,
                msg_id=entry["id"]))
        if not sent:
            with self._text_lock:
                self.text_messages.remove(entry)
                self._seen_text_ids.discard(entry["id"])
            raise ConsentDenied(
                "Wiadomość zablokowana: brak zgody nadawcy na tę "
                "transmisję.")
        self.telemetry.record(
            "message.text", "sent", direction="out",
            length_bucket=telemetry_length_bucket(len(text)))
        print(f"Ty (wiadomość do {self.peer_user.display_name}): "
              f"{text}")
        return dict(entry)

    def chat_history(self) -> list[dict]:
        with self._text_lock:
            return [dict(m) for m in self.text_messages]

    def send_text_message(self, text: str) -> None:
        """
        Wysyła wiadomość po akceptacji połączenia. Jeśli użytkownik
        nagrał jednorazową próbkę i ma klucz Fish Audio, rozmówca
        słyszy zdanie jego własnym domyślnym głosem (audio idzie
        zaszyfrowanym kanałem). Inaczej: tekst + TTS głosem systemowym.
        """
        if not self.call.audio_allowed or not self.call.call_id:
            print("Brak zaakceptowanego połączenia. Najpierw: "
                  "zadzwon do <znajomy> i poczekaj na akceptację.")
            return
        me = self.address_book.self_user
        own = self.spam_guard.feed(me.id, text)
        if own.is_spam:
            print(f"Antyspam: słowo {own.word!r} powtórzone "
                  f"{own.count} razy w ciągu "
                  f"{self.spam_guard.window_seconds:.0f} s. "
                  "Wiadomość zablokowana.")
            return
        # Jawna komenda powiedz: zgoda tylko na ten tekst.
        token = self.sender_consent.issue_explicit(
            "say", peer_id=self.peer_user.id, payload=text)
        self._deliver_spoken_text(text, token)

    def _deliver_spoken_text(self, text: str,
                             consent_token=None) -> str:
        """
        Wypowiada tekst w zaakceptowanym połączeniu; zwraca tryb.

        Kolejność w trybie auto: lokalny Piper z modelem
        SKLONOWANEGO głosu nadawcy (offline, prywatnie, bez
        chmury; model to prywatny plik .onnx użytkownika) ->
        Fish Audio (klon w chmurze z jednorazowej próbki,
        próbka nie leci do odbiorcy) -> tekst, który odbiorca
        usłyszy systemowym TTS (a bez TTS zobaczy jako tekst).
        --tts piper pomija chmurę, --tts system pomija Piper
        i Fish. Gdy synteza głosem się nie uda, tekst leci
        jako fallback, o ile połączenie trwa i token zgody
        nadawcy dalej jest ważny. Wywołujący sprawdza wcześniej
        akceptację i antyspam.

        Zgoda nadawcy: consent_token to token jawnej komendy
        powiedz/mysl związany z dokładnie tym tekstem i odbiorcą;
        bez ważnego tokenu nic nie wychodzi (tryb "blocked").
        Synteza Fish Audio (transmisja tekstu do chmury) i ramki
        audio są sprawdzane jeszcze raz przed wysyłką, więc
        zgoda wylacz w międzyczasie je zatrzymuje.
        """
        if consent_token is None or not any(
                self.sender_consent.authorize_explicit(
                    consent_token, kind, peer_id=self.peer_user.id,
                    payload=text, consume=False)
                for kind in ("say", "thought", "thought_source")):
            print("Transmisja głosowa zablokowana: brak zgody "
                  "nadawcy na dokładnie ten tekst.")
            return "blocked"
        me = self.address_book.self_user
        # 1) Piper-klon: pierwszy, bo lokalny i offline.
        if self.tts_choice in ("auto", "piper") \
                and self.piper_tts.available:
            voice_token = self._issue_voice_token(text)
            if not self._send_control(
                    "message", self.call.call_id, text=text,
                    voice="piper",
                    consent_token=self._control_token(
                        "message", self.call.call_id, text=text,
                        voice="piper")):
                self.sender_consent.revoke(voice_token)
                return "blocked"
            print(f"Ty (sklonowany głos, Piper lokalnie): {text}")
            threading.Thread(target=self._speak_with_piper,
                             args=(text, voice_token),
                             daemon=True).start()
            self.telemetry.record(
                "voice.synthesis", "ok", mode="piper_cloned_voice",
                length_bucket=telemetry_length_bucket(len(text)))
            return "piper_cloned_voice"
        if self.tts_choice == "piper":
            print(f"Piper niedostępny ({self.piper_tts.reason}); "
                  "wysyłam tekst, rozmówca usłyszy go głosem "
                  "systemowym.")
        # 2) Fish Audio: klon w chmurze z domyślnej próbki.
        voice = load_default_voice(self.voice_samples_dir, me.id) \
            if self.tts_choice == "auto" else None
        if voice is not None and self.fish_voice.available:
            call_id = self.call.call_id
            voice_token = self._issue_voice_token(text)
            if not self._send_control(
                    "message", call_id, text=text, voice="cloned",
                    consent_token=self._control_token(
                        "message", call_id, text=text,
                        voice="cloned")):
                self.sender_consent.revoke(voice_token)
                return "blocked"
            print(f"Ty (domyślny głos {voice.label}): {text}")
            threading.Thread(target=self._speak_with_default_voice,
                             args=(text, voice, voice_token),
                             daemon=True).start()
            self.telemetry.record(
                "voice.synthesis", "ok", mode="cloned_voice",
                length_bucket=telemetry_length_bucket(len(text)))
            return "cloned_voice"
        if self.tts_choice == "auto":
            if voice is None:
                print("Nie masz jeszcze domyślnego głosu. Nagraj "
                      "go raz komendą: nagraj probke glosu")
            elif not self.fish_voice.available:
                print("Brak klucza Fish Audio (FISH_API_KEY); "
                      "wysyłam tekst, rozmówca usłyszy go głosem "
                      "systemowym.")
        # 3) Tekst + TTS systemowy odbiorcy (bez TTS: sam tekst).
        if not self._send_control(
                "message", self.call.call_id, text=text,
                consent_token=self._control_token(
                    "message", self.call.call_id, text=text)):
            return "blocked"
        print(f"Ty (tekst/TTS): {text}")
        self.telemetry.record(
            "voice.synthesis", "fallback", mode="system_tts",
            length_bucket=telemetry_length_bucket(len(text)))
        return "system_tts"

    def _issue_voice_token(self, text: str):
        """Token na syntezę i ramki audio dokładnie tego tekstu."""
        token = self.sender_consent.issue_explicit(
            "voice", peer_id=self.peer_user.id, payload=text)
        self._voice_consent_tokens.add(token)
        return token

    def send_thought(self, text: str,
                     source: str = "typed",
                     consent_kind: str = "thought") -> ThoughtDelivery:
        """
        Myśl jako tekst ze źródła myśli (thought_voice.py).

        Przepływ: tekst myśli -> walidacja i antyspam -> połączenie
        do wybranego znajomego (friend+enabled; bez połączenia myśl
        sama inicjuje dzwonienie) -> myśl czeka w kolejce, aż
        odbiorca odbierze połączenie -> po akceptacji rozmówca
        słyszy ją domyślnym (sklonowanym) głosem nadawcy, z
        fallbackiem na TTS systemowy i tekst. Audio nigdy nie
        płynie przed akceptacją. Prototyp nie czyta myśli: tekst
        pochodzi z podłączonego źródła (wpisany, plik, przyszłe BCI).

        Zgoda nadawcy: jawna komenda mysl to zgoda na tę jedną myśl
        (token związany z treścią i odbiorcą, także gdy myśl czeka
        w kolejce na akceptację). zgoda wylacz czyści kolejkę
        i unieważnia token. Myśli ze źródła w tle idą przez
        poll_thought_source(automatic=True) i wymagają zgoda wlacz.
        """
        cleaned = validate_thought_text(text, MAX_TEXT_MESSAGE_CHARS)
        if not self.address_book.can_connect(self.peer_user.id):
            raise PermissionError(
                f"Brak połączenia z {self.peer_user.id}: myśl może "
                "pójść tylko do aktywnego znajomego (friend+enabled) "
                "z książki adresowej.")
        me = self.address_book.self_user
        own = self.spam_guard.feed(me.id, cleaned)
        if own.is_spam:
            raise PermissionError(
                f"Antyspam: słowo {own.word!r} powtórzone "
                f"{own.count} razy w ciągu "
                f"{self.spam_guard.window_seconds:.0f} s. "
                "Myśl zablokowana.")
        token = self.sender_consent.issue_explicit(
            consent_kind, peer_id=self.peer_user.id, payload=cleaned)
        if self.call.state is CallState.IDLE:
            # Myśl nawiązuje komunikację: dzwonimy do znajomego,
            # a myśl czeka w kolejce na jego akceptację.
            self.initiate_call()
        delivery = self.thought_pipeline.submit(
            cleaned, peer_id=self.peer_user.id, can_connect=True,
            audio_allowed=self.call.audio_allowed,
            deliver=self._deliver_spoken_text, source=source,
            consent_token=token)
        if delivery.status == "sent":
            self.sender_consent.revoke(token)
        self.telemetry.record(
            "thought.submit",
            "queued" if delivery.status == "queued" else "sent",
            source=source if source in ("typed", "file", "external")
            else "external",
            queue_size=self.thought_pipeline.pending,
            length_bucket=telemetry_length_bucket(len(cleaned)))
        if delivery.status == "queued":
            print(f"Myśl czeka w kolejce ({self.thought_pipeline.pending}"
                  f"/{THOUGHT_QUEUE_LIMIT}) na akceptację "
                  f"{self.peer_user.display_name}; audio dopiero po "
                  f"odebraniu, timeout "
                  f"{THOUGHT_QUEUE_TIMEOUT_SECONDS:.0f} s: {cleaned}")
        return delivery

    def poll_thought_source(self, source, *,
                            automatic: bool = False
                            ) -> ThoughtDelivery | None:
        """Odbiera jedną myśl ze źródła i puszcza ją w przepływ.

        automatic=True to odpytywanie źródła w tle (plik/BCI bez
        jawnej komendy na każdą myśl): wymaga zgoda wlacz i bez
        niej źródło nie jest nawet odpytywane, myśl nie ginie.
        Domyślnie wywołanie jest jawną decyzją właściciela."""
        if automatic:
            self.sender_consent.require_automatic(
                CATEGORY_THOUGHT_SOURCE)
        text = source.poll()
        if text is None:
            return None
        return self.send_thought(
            text, source=getattr(source, "name", "external"),
            consent_kind=("thought_source" if automatic
                          else "thought"))

    def _flush_thought_queue(self) -> None:
        """Po akceptacji wypowiada zakolejkowane myśli po kolei."""
        for delivery in self.thought_pipeline.flush(
                audio_allowed=self.call.audio_allowed,
                deliver=self._deliver_spoken_text):
            self.sender_consent.revoke(delivery.consent_token)
            if delivery.status == "expired":
                self.telemetry.record("thought.expired", "timeout")
                print(f"Myśl wygasła w kolejce (timeout oczekiwania "
                      f"na akceptację): {delivery.text}")
            elif delivery.status == "sent":
                self.telemetry.record(
                    "thought.delivered", "delivered",
                    mode=delivery.mode or "text")

    def _clear_thought_queue(self, reason: str) -> None:
        cleared = self.thought_pipeline.clear(reason)
        for delivery in cleared:
            self.sender_consent.revoke(delivery.consent_token)
        if cleared:
            self.telemetry.record("thought.cleared", "cleared",
                                  count=len(cleared))
        if cleared:
            print(f"Usunięto {len(cleared)} myśli z kolejki "
                  f"({reason}); nie zostały wysłane.")

    def _speak_with_default_voice(self, text: str, voice,
                                  consent_token=None) -> None:
        """Syntezuje zdanie domyślnym głosem (Fish) i nadaje PCM.

        Synteza Fish to transmisja tekstu do chmury: tylko przy
        ważnym tokenie zgody na dokładnie ten tekst."""
        self._speak_synthesized(
            text, mode="cloned_voice", consent_token=consent_token,
            synthesize=lambda: self.fish_voice.synthesize_pcm16(
                text, voice, sample_rate=self.config.sample_rate))

    def _speak_with_piper(self, text: str,
                          consent_token=None) -> None:
        """Syntezuje zdanie Piperem (model sklonowanego głosu
        nadawcy, lokalnie offline) i nadaje ramki PCM."""
        self._speak_synthesized(
            text, mode="piper_cloned_voice",
            consent_token=consent_token,
            synthesize=lambda: self.piper_tts.synthesize_pcm16(
                text, sample_rate=self.config.sample_rate))

    def _speak_synthesized(self, text: str, *, mode: str,
                           synthesize, consent_token=None) -> None:
        """Wspólny tor syntezy głosem nadawcy: PCM -> ramki UDP.

        Błąd syntezy (Fish albo Piper) nie wywraca połączenia:
        kończy się fallbackiem na tekst, który odbiorca
        usłyszy TTS systemowym albo zobaczy jako tekst, o ile
        połączenie trwa i token zgody nadawcy dalej jest ważny.
        Zgoda wylacz przed syntezą zatrzymuje też syntezę Fish
        (tekst nie leci do chmury) i ramki audio.
        """
        if not self.sender_consent.authorize_explicit(
                consent_token, "voice", peer_id=self.peer_user.id,
                payload=text, consume=False):
            print("\nSynteza zablokowana: brak zgody nadawcy na "
                  "dokładnie ten tekst.")
            return
        try:
            with self.telemetry.span(
                    "voice.synthesis", mode=mode,
                    length_bucket=telemetry_length_bucket(len(text))):
                pcm = synthesize()
        except (ValueError, PiperError) as exc:
            self.telemetry.record(
                "voice.synthesis", "fallback", mode="system_tts")
            print(f"\nSynteza głosem nieudana: {exc}")
            # Fallback tekstowy tylko przy dalej ważnym tokenie
            # zgody na dokładnie ten tekst (nie po zgoda wylacz).
            if self.call.audio_allowed and self.call.call_id \
                    and self.sender_consent.authorize_explicit(
                        consent_token, "voice",
                        peer_id=self.peer_user.id, payload=text,
                        consume=False):
                self._send_control(
                    "message", self.call.call_id, text=text,
                    consent_token=self._control_token(
                        "message", self.call.call_id, text=text))
            return
        for frame in pcm_frames(pcm, PCM_FRAME_BYTES):
            if self.stop_event.is_set() or not self.call.audio_allowed:
                return
            if not self.sender_consent.authorize_explicit(
                    consent_token, "voice",
                    peer_id=self.peer_user.id, payload=text,
                    consume=False):
                return
            try:
                self._send_queue.put(
                    (frame, consent_token, "voice", text), timeout=5)
            except queue.Full:
                return
            time.sleep(FRAME_MS / 1000)

    def kick_peer_for_spam(self, verdict: SpamVerdict) -> None:
        """Kickuje rozmówcę z połączenia za spamowanie słowem."""
        self.spam_guard.kick(self.peer_user.id)
        print(f"\nAntyspam: {self.peer_user.display_name} "
              f"({self.peer_user.id}) powtórzył(a) słowo "
              f"{verdict.word!r} {verdict.count} razy w ciągu "
              f"{self.spam_guard.window_seconds:.0f} s. Kick z "
              f"połączenia na {self.spam_guard.kick_seconds:.0f} s.")
        # Kick to automatyczna ochrona: komunikat end bez treści
        # jako odpowiedź protokołu (blokowany po zgoda wylacz).
        self.end_call(protocol_response=True)

    def feed_spoken_words(self, user_id: str, text: str) -> bool:
        """
        Analiza słów powiedzianych na głos (z przyszłego ASR).
        Zwraca True, gdy rozmówca został kickowany za spam.
        """
        verdict = self.spam_guard.feed(user_id, text)
        if verdict.is_spam and user_id == self.peer_user.id:
            self.kick_peer_for_spam(verdict)
            return True
        return False

    def toggle_dnd(self) -> None:
        availability = self.call.toggle_dnd()
        print(f"Tryb: {availability.label_pl}. "
              "Przy połączeniu od znajomego usłyszysz dzwoneczek "
              "i zdecydujesz: odbierz albo odrzuć.")

    def _handle_control(self, packet: VoicePacket) -> None:
        try:
            message = parse_control(packet)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return
        if message.get("from") != self.peer_user.id \
                or message.get("to") != self.address_book.self_user.id:
            return
        message_type = message["type"]
        call_id = message["call_id"]

        if message_type == "invite":
            if self.spam_guard.is_kicked(self.peer_user.id):
                remaining = self.spam_guard.kick_remaining_seconds(
                    self.peer_user.id)
                print(f"\nOdrzucono połączenie od "
                      f"{self.peer_user.display_name}: kick za spam, "
                      f"zostało {remaining:.0f} s.")
                self._send_control("busy", call_id,
                                   protocol_response=True)
                return
            action = self.call.on_invite(call_id)
            self.telemetry.record(
                "call.incoming",
                {"ring": "ringing", "duplicate": "duplicate",
                 "accept_again": "accepted"}.get(action, "busy"))
            if action == "ring":
                print(f"\n\a{incoming_call_announcement(self.peer_user)}")
                print(f"Tryb: {self.call.availability.label_pl}.")
                self._send_control("ringing", call_id,
                                   protocol_response=True)
            elif action == "duplicate":
                self._send_control("ringing", call_id,
                                   protocol_response=True)
            elif action == "accept_again":
                self._send_control("accept", call_id,
                                   protocol_response=True)
            else:  # busy
                self._send_control("busy", call_id,
                                   protocol_response=True)
        elif message_type == "ringing":
            if self.call.state is CallState.CALLING \
                    and call_id == self.call.call_id \
                    and self._ringing_notified_for != call_id:
                self._ringing_notified_for = call_id
                print(f"Dzwoni u {self.peer_user.display_name}…")
        elif message_type == "accept":
            if self.call.on_accept(call_id):
                self.telemetry.record("call.remote_accept", "accepted")
                print(f"\n{self.peer_user.display_name} zaakceptował(a) "
                      "połączenie. Enter = nadawanie PTT, e = zakończ.")
                self._start_webrtc(initiator=True)
                self._flush_thought_queue()
        elif message_type == "text":
            # Wiadomość tekstowa: tylko wybrany znajomy (sprawdzone
            # wyżej i w authorized_cipher), bez otwierania audio.
            if self.spam_guard.is_kicked(self.peer_user.id):
                return
            text = str(message.get("text", ""))[:MAX_TEXT_MESSAGE_CHARS]
            msg_id = str(message.get("msg_id", ""))[:64]
            if not text or not msg_id:
                return
            verdict = self.spam_guard.feed(self.peer_user.id, text)
            if verdict.is_spam:
                self.kick_peer_for_spam(verdict)
                return
            with self._text_lock:
                duplicate = msg_id in self._seen_text_ids
                if not duplicate:
                    self._seen_text_ids.add(msg_id)
                    self.text_messages.append({
                        "id": msg_id,
                        "from": self.peer_user.id,
                        "to": self.address_book.self_user.id,
                        "from_name": self.peer_user.display_name,
                        "to_name":
                            self.address_book.self_user.display_name,
                        "text": text,
                        "ts": int(message.get("ts") or
                                  time.time() * 1000),
                        "direction": "in", "status": "odebrana",
                    })
            if not duplicate:
                self.telemetry.record(
                    "message.text", "delivered", direction="in",
                    length_bucket=telemetry_length_bucket(len(text)))
                print(f"\n💬 {self.peer_user.display_name}: {text}")
            # Potwierdzenie dostarczenia (też dla duplikatu).
            self._send_control("text_ack", call_id, msg_id=msg_id,
                               protocol_response=True)
        elif message_type == "text_ack":
            msg_id = str(message.get("msg_id", ""))
            with self._text_lock:
                for entry in self.text_messages:
                    if entry["id"] == msg_id \
                            and entry["direction"] == "out":
                        entry["status"] = "dostarczona"
        elif message_type == "message":
            if self.call.audio_allowed and call_id == self.call.call_id:
                text = str(message.get("text", ""))[:500]
                verdict = self.spam_guard.feed(self.peer_user.id, text)
                if verdict.is_spam:
                    self.kick_peer_for_spam(verdict)
                elif text:
                    spoken = message.get("voice")
                    label = {"piper": "sklonowany głos (Piper)",
                             "cloned": "domyślny głos",
                             True: "domyślny głos"}.get(
                                 spoken, "tekst/TTS")
                    print(f"\n{self.peer_user.display_name} "
                          f"({label}): {text}")
                    if self.voice_announcement and not spoken \
                            and self.voice_router.channel(
                                self.voice_router.preferred).enabled:
                        threading.Thread(
                            target=speak_announcement, args=(text,),
                            daemon=True).start()
        elif message_type == "rtt_state":
            # Stan RTT rozmówcy: tylko w zaakceptowanym połączeniu
            # ze znajomym (nadawca sprawdzony wyżej). Wyłączenie
            # u odbiorcy zatrzymuje nasze nadawanie natychmiast.
            if self.call.audio_allowed \
                    and call_id == self.call.call_id:
                enabled = bool(message.get("rtt_enabled"))
                self.rtt.set_peer_enabled(enabled)
                print(f"\nRTT u rozmówcy "
                      f"{'włączony' if enabled else 'wyłączony'}."
                      + ("" if enabled or not self.rtt.local_enabled
                         else " Twoje nadawanie RTT zatrzymane."))
        elif message_type == "rtt":
            # Ramka RTT: znajomy, akceptacja i lokalne włączenie
            # odbiorcy; inaczej cisza, nic się nie wyświetla.
            # Awaria RTT nie zrywa rozmowy głosowej.
            if not (self.call.audio_allowed
                    and call_id == self.call.call_id
                    and self.rtt.local_enabled
                    and self.address_book.can_connect(
                        self.peer_user.id)):
                return
            try:
                frame = RttFrame.from_dict(message)
            except (RttError, ValueError, TypeError):
                return
            self.rtt.set_peer_enabled(True)
            snapshot = self.rtt.apply_frame(frame)
            if snapshot is not None:
                self.telemetry.record(
                    "rtt.frame", "delivered", direction="in",
                    length_bucket=telemetry_length_bucket(
                        len(frame.text)))
                print(f"\rRTT {self.peer_user.display_name}: "
                      f"{snapshot.current}", end="", flush=True)
                if frame.op == "newline" and snapshot.history:
                    print(f"\nRTT {self.peer_user.display_name}: "
                          f"{snapshot.history[-1]}")
        elif message_type == "webrtc_signal":
            # Sygnalizacja WebRTC tylko od znajomego i po
            # akceptacji; transport sam sprawdza bramki.
            if self.transport == "webrtc" \
                    and self.call.audio_allowed \
                    and call_id == self.call.call_id:
                if self.webrtc is None:
                    self._start_webrtc(initiator=False)
                signal = message.get("signal")
                if self.webrtc is not None \
                        and isinstance(signal, dict):
                    try:
                        self.webrtc.handle_signal(signal)
                    except (WebRtcError, ValueError) as exc:
                        print(f"WebRTC sygnalizacja: {exc}")
        elif message_type in ("reject", "busy", "end"):
            if self.call.on_remote_end(call_id):
                self.telemetry.record(
                    "call.remote_end",
                    {"reject": "rejected", "busy": "busy",
                     "end": "ended"}[message_type])
                self._stop_ptt()
                self._rtt_consent_token = None
                self.rtt.reset()
                self._clear_thought_queue(
                    "połączenie zakończone przez rozmówcę")
                label = {"reject": "odrzucił(a) połączenie",
                         "busy": "jest zajęty(a)",
                         "end": "zakończył(a) połączenie"}[message_type]
                print(f"\n{self.peer_user.display_name} {label}. "
                      "Stan: disabled.")
                self._advance_call_queue()  # następny z "polacz all"

    def _redis_warn(self, exc: Exception) -> None:
        if not self._redis_warned:
            self._redis_warned = True
            print(f"\nRedis niedostępny ({exc}); sygnalizacja działa "
                  "dalej bez presence i skrzynki zaproszeń.",
                  file=sys.stderr)

    def _redis_heartbeat(self) -> bool:
        """Prezencja w tle: tylko przy włączonej kategorii presence
        (świadoma konfiguracja --redis-url albo zgoda wlacz);
        zgoda wylacz zatrzymuje heartbeat natychmiast."""
        if self.redis_signaling is None:
            return False
        if not self.sender_consent.allows_automatic(
                CATEGORY_PRESENCE):
            return False
        try:
            self.redis_signaling.heartbeat()
        except Exception as exc:
            self._redis_warn(exc)
            return False
        return True

    def _poll_redis_invites(self) -> None:
        """Zaproszenia ze skrzynki Redis: ta sama reguła co UDP —
        dzwonić może tylko wybrany znajomy z książki, audio dopiero
        po akceptacji. Każde zaproszenie potwierdzamy ACK.
        Odpytywanie skrzynki i ACK w tle wymagają włączonej
        kategorii presence (konfiguracja Redis albo zgoda wlacz);
        po zgoda wylacz nic nie jest odpytywane ani potwierdzane."""
        if self.redis_signaling is None:
            return
        if not self.sender_consent.allows_automatic(
                CATEGORY_PRESENCE):
            return
        try:
            invites = self.redis_signaling.pending_invites()
        except Exception as exc:
            self._redis_warn(exc)
            return
        for invite in invites:
            try:
                self.redis_signaling.ack_invite(invite["entry_id"])
            except Exception as exc:
                self._redis_warn(exc)
            sender_id = invite.get("from")
            call_id = invite.get("call_id") or ""
            if sender_id != self.peer_user.id \
                    or not self.address_book.can_connect(sender_id) \
                    or self.spam_guard.is_kicked(sender_id):
                print(f"\nOdrzucono zaproszenie Redis od '{sender_id}': "
                      "nie jest wybranym znajomym z książki adresowej "
                      "albo ma kick za spam.")
                continue
            action = self.call.on_invite(call_id)
            if action == "ring":
                print(f"\n\a{incoming_call_announcement(self.peer_user)}")
                print(f"Tryb: {self.call.availability.label_pl}. "
                      "(zaproszenie ze skrzynki Redis)")
                self._send_control("ringing", call_id,
                                   protocol_response=True)
            elif action == "duplicate":
                self._send_control("ringing", call_id,
                                   protocol_response=True)
            elif action == "accept_again":
                self._send_control("accept", call_id,
                                   protocol_response=True)
            else:  # busy
                self._send_control("busy", call_id,
                                   protocol_response=True)

    def _maybe_retransmit_invite(self, now: float,
                                 last_invite: float) -> float:
        """Ponowna wysyłka zaproszenia: transmisja automatyczna.

        Pierwsze zaproszenie idzie na tokenie jawnej komendy;
        retransmisja co 2 s wymaga zgoda wlacz (kategoria
        retransmission, domyślnie wyłączona). Zwraca czas
        ostatniej próby."""
        if self.call.state is not CallState.CALLING \
                or not self.call.call_id:
            return last_invite
        if now - last_invite < 2.0:
            return last_invite
        if self.sender_consent.allows_automatic(
                CATEGORY_RETRANSMISSION):
            self._send_control(
                "invite", self.call.call_id,
                automatic_category=CATEGORY_RETRANSMISSION)
        return now

    def _signaling_loop(self) -> None:
        """Timeout dzwonienia, retransmisja (zgoda wlacz), Redis."""
        last_invite = 0.0
        last_heartbeat = 0.0
        last_poll = 0.0
        while not self.stop_event.is_set():
            if self.call.tick() == "timeout":
                self._stop_ptt()
                self._clear_thought_queue("timeout dzwonienia")
                print("\nBrak odpowiedzi — połączenie wygasło. "
                      "Stan: disabled.")
                self._advance_call_queue()  # następny z "polacz all"
            now = time.monotonic()
            last_invite = self._maybe_retransmit_invite(
                now, last_invite)
            if self.redis_signaling is not None:
                if now - last_heartbeat >= 10.0:
                    last_heartbeat = now
                    self._redis_heartbeat()  # presence TTL 30 s
                if now - last_poll >= 2.0:
                    last_poll = now
                    self._poll_redis_invites()
            self.stop_event.wait(0.25)

    # -- wątki sieciowe -----------------------------------------------------

    def _send_packet(self, packet: bytes) -> None:
        """Wysyła pakiet wybranym transportem: UDP albo transport-tor."""
        if self.transport != "tor":
            self.sock.sendto(packet, self.peer)
            return
        from tor_transport import send_packet, socks5_connect
        with self._tor_lock:
            if self._tor_sock is None:
                host = self.peer_user.address or ""
                if not host.endswith(".onion"):
                    raise OSError(
                        "transport-tor wymaga adresu .onion znajomego "
                        "w książce adresowej.")
                self._tor_sock = socks5_connect(
                    "127.0.0.1", 9050, host, self.peer_user.port)
            try:
                send_packet(self._tor_sock, packet)
            except OSError:
                self._tor_sock.close()
                self._tor_sock = None
                raise

    # -- nadawanie PTT: jawna zgoda właściciela lokalnego ------------------

    def set_ptt_transmitting(self, enabled: bool) -> bool:
        """Jawne włączenie/wyłączenie nadawania PTT (Enter/nadaj,
        przycisk GUI, flaga --always-on przy starcie).

        Włączenie to zgoda na nadawanie mikrofonu do tego znajomego
        do czasu wyłączenia, rozłączenia albo zgoda wylacz (token
        związany z odbiorcą). Audio dalej tylko po akceptacji
        połączenia przez odbiorcę."""
        if enabled:
            self._ptt_consent_token = \
                self.sender_consent.issue_explicit(
                    "ptt", peer_id=self.peer_user.id,
                    payload=self.peer_user.id)
            self.transmitting.set()
        else:
            self._stop_ptt()
        return self.transmitting.is_set()

    def _stop_ptt(self) -> None:
        self.transmitting.clear()
        if self._ptt_consent_token is not None:
            self.sender_consent.revoke(self._ptt_consent_token)
            self._ptt_consent_token = None

    def enqueue_mic_frame(self, pcm: bytes) -> bool:
        """Ramka mikrofonu do kolejki tylko przy jawnym PTT,
        zaakceptowanym połączeniu i ważnym tokenie zgody."""
        if not self.transmitting.is_set() \
                or not self.call.audio_allowed:
            return False
        if not self.sender_consent.authorize_explicit(
                self._ptt_consent_token, "ptt",
                peer_id=self.peer_user.id,
                payload=self.peer_user.id, consume=False):
            return False
        try:
            self._send_queue.put_nowait(
                (pcm, self._ptt_consent_token, "ptt",
                 self.peer_user.id))
        except queue.Full:
            return False
        return True

    def _send_next_audio_frame(self, timeout: float = 0.2) -> bool:
        """Jedna ramka audio: bramka zgody sprawdzana jeszcze raz
        przed wysyłką, więc zgoda wylacz zatrzymuje też ramki
        już zakolejkowane. Ramka bez tokenu nie wychodzi."""
        try:
            item = self._send_queue.get(timeout=timeout)
        except queue.Empty:
            return False
        if not (isinstance(item, tuple) and len(item) == 4):
            return False
        pcm, token, kind, payload = item
        if not self.call.audio_allowed:
            return False
        if not self.sender_consent.authorize_explicit(
                token, kind, peer_id=self.peer_user.id,
                payload=payload, consume=False):
            return False
        if self.transport == "webrtc":
            # Audio WebRTC (PCM16) tylko przy połączonym peerze;
            # bez połączenia ramka znika, bez cichego fallbacku
            # na UDP poza NAT.
            if self.webrtc is None or not self.webrtc.is_connected:
                return False
            return bool(self.webrtc.send_audio_frame(pcm))
        encoded = self.opus.encode(pcm) if self.opus else pcm
        packet = self.cipher.encrypt_frame(self._sequence, encoded)
        self._sequence += 1
        try:
            self._send_packet(packet)
        except OSError as exc:
            print(f"\nBłąd wysyłania: {exc}", file=sys.stderr)
            return False
        return True

    def _sender_loop(self) -> None:
        while not self.stop_event.is_set():
            self._send_next_audio_frame(timeout=0.2)

    def _receiver_loop(self) -> None:
        if self.transport == "tor":
            self._tor_receiver_loop()
            return
        while not self.stop_event.is_set():
            try:
                data, address = self.sock.recvfrom(65_535)
            except socket.timeout:
                continue
            except OSError:
                break
            self._handle_datagram(data, address)

    def _tor_receiver_loop(self) -> None:
        """Odbiór transport-tor: lokalny port TCP usługi onion."""
        from tor_transport import recv_packet
        while not self.stop_event.is_set():
            try:
                conn, address = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(1.0)
                while not self.stop_event.is_set():
                    try:
                        data = recv_packet(conn)
                    except (OSError, socket.timeout):
                        break
                    if not data:
                        break
                    self._handle_datagram(data, address)

    def _handle_datagram(self, data: bytes, address) -> None:
        try:
            sender_id, network_id = peek_sender_identity(data)
        except (ValueError, UnicodeDecodeError):
            return  # obcy ruch: ignorujemy
        cipher = self.authorized_cipher(sender_id, network_id)
        if cipher is None:
            if sender_id not in self._rejected_senders:
                self._rejected_senders.add(sender_id)
                print(f"\nOdrzucono połączenie od '{sender_id}': "
                      "nie jest wybranym znajomym z książki adresowej.")
            return
        try:
            packet = cipher.decrypt_packet(data)
        except ValueError:
            return
        if packet.sender_id != sender_id:
            return
        if packet.kind == KIND_CONTROL:
            self._handle_control(packet)
            return
        # Audio tylko po akceptacji połączenia; w stanie disabled,
        # dzwonienia i DND ramki głosowe są odrzucane.
        if not self.call.audio_allowed:
            return
        if not self.replay.accept(packet):
            return
        if packet.session_id not in self._known_sessions:
            self._known_sessions.add(packet.session_id)
            print(f"\nPołączono ze znajomym "
                  f"{self.peer_user.display_name} ({self.peer_user.id}) "
                  f"transportem {self.transport}.")
        for ready in self.jitter.push(packet):
            pcm = self.opus.decode(ready.pcm) if self.opus else ready.pcm
            # Dostarczenie głosu kanałem odbiorcy (słuchawki albo
            # V2K): bramka w routerze sprawdza jeszcze raz znajomego,
            # akceptację i przełącznik wyciszenia odbiorcy.
            delivery = self.voice_router.deliver_pcm(
                pcm, sender_id=self.peer_user.id,
                can_connect=self.address_book.can_connect(
                    self.peer_user.id),
                audio_allowed=self.call.audio_allowed)
            # Telemetria dostarczenia tylko przy zmianie wyniku/
            # kanału, nie co ramkę audio.
            delivery_key = (delivery.status, delivery.channel)
            if delivery_key != getattr(
                    self, "_last_delivery_telemetry", None):
                self._last_delivery_telemetry = delivery_key
                self.telemetry.record(
                    "voice.delivery", delivery.status,
                    channel=delivery.channel)

    # -- audio --------------------------------------------------------------

    def run(self, always_on: bool = False, auto_call: bool = False) -> None:
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise SystemExit(
                "Brakuje pakietu sounddevice. Zainstaluj zależności:\n"
                "  pip install -r requirements.txt"
            ) from exc

        if always_on:
            # Flaga --always-on to jawna zgoda właściciela lokalnego
            # na nadawanie PTT po akceptacji; zgoda wylacz je gasi.
            self.set_ptt_transmitting(True)

        def on_input(indata, frames, time_info, status) -> None:
            if status:
                print(f"\nAudio wejście: {status}", file=sys.stderr)
            pcm = bytes(indata)
            # HarmoChrono najpierw: czysty głos właściciela przed
            # rozpoznawaniem komend, VAD i nadawaniem PTT.
            if self.voice_isolator is not None:
                pcm = self.voice_isolator.process(pcm)
            self._feed_speech(pcm)
            if not self.transmitting.is_set() \
                    or not self.call.audio_allowed:
                return
            if self.config.vad_threshold > 0 and \
                    rms_level(pcm) < self.config.vad_threshold:
                return
            self.enqueue_mic_frame(pcm)

        def playback_loop(stream) -> None:
            while not self.stop_event.is_set():
                try:
                    pcm = self._play_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                try:
                    with self._stream_lock:
                        stream.write(pcm)
                except Exception:
                    break

        def bell_loop(stream) -> None:
            # Dzwoneczek gra także w DND i w domyślnym stanie disabled,
            # dopóki użytkownik nie zaakceptuje albo nie odrzuci.
            while not self.stop_event.is_set():
                if self.call.should_ring:
                    # Najpierw krótka informacja, kto próbuje się
                    # połączyć, potem dzwoneczek.
                    if self.voice_announcement \
                            and self._announced_call_id != self.call.call_id:
                        self._announced_call_id = self.call.call_id
                        speak_announcement(
                            incoming_call_announcement(self.peer_user))
                    try:
                        with self._stream_lock:
                            stream.write(make_bell_pcm(
                                volume=self.call.availability.bell_volume))
                    except Exception:
                        break
                    self.stop_event.wait(
                        self.call.availability.bell_interval_seconds)
                else:
                    self.stop_event.wait(0.2)

        for target in (self._sender_loop, self._receiver_loop,
                       self._signaling_loop):
            threading.Thread(target=target, daemon=True).start()

        print(f"Ja: {self.address_book.self_user.display_name} "
              f"({self.address_book.self_user.id})")
        print(f"Rozmówca (znajomy): {self.peer_user.display_name} "
              f"({self.peer_user.id}), {self.peer[0]}:{self.peer[1]}")
        print(f"Nasłuchuję na UDP/{self.listen_port}.")
        print(f"Stan domyślny: {self.call.availability.label_pl} "
              "(brak połączenia audio).")
        print("Komendy (litera albo alias + Enter):")
        print(command_help_text())

        try:
            with sd.RawInputStream(
                    samplerate=self.config.sample_rate,
                    blocksize=SAMPLES_PER_FRAME,
                    dtype="int16", channels=self.config.channels,
                    device=self.input_device, callback=on_input), \
                    sd.RawOutputStream(
                        samplerate=self.config.sample_rate,
                        blocksize=SAMPLES_PER_FRAME,
                        dtype="int16", channels=self.config.channels,
                        device=self.output_device) as output:
                threading.Thread(target=playback_loop, args=(output,),
                                 daemon=True).start()
                threading.Thread(target=bell_loop, args=(output,),
                                 daemon=True).start()
                if auto_call:
                    self.initiate_call()
                self._control_loop()
        except KeyboardInterrupt:
            pass
        finally:
            if self.call.state is not CallState.IDLE:
                self.end_call()
            self.stop_event.set()
            self.sock.close()
            print("Zakończono.")

    def _save_book(self) -> None:
        if self.address_book_path:
            self.address_book.save(self.address_book_path)

    def _self_phone_command(self, parsed: ParsedCommand) -> None:
        """Własny numer jako alternatywne ID; dostępny zawsze."""
        try:
            user = self.address_book.set_phone(
                self.address_book.self_user.id, parsed.text)
            self._save_book()
            if user.phone:
                print(f"Twój numer telefonu (alternatywne ID): "
                      f"{user.phone}. Podstawowe ID to adres "
                      f"sieciowy: {user.network_id or '-'}.")
            else:
                print("Usunięto Twój numer telefonu "
                      "(alternatywne ID). Podstawowe ID to adres "
                      f"sieciowy: {user.network_id or '-'}.")
        except (PermissionError, ValueError) as exc:
            print(exc)

    def _book_command(self, parsed: ParsedCommand) -> None:
        """Komendy dostępne tylko w książce: dodaj, usun, dodaj adres,
        dodaj/usun telefon."""
        try:
            if parsed.command == "add_user":
                user = self.address_book.add_user(UserProfile(
                    id=parsed.target_id or "",
                    display_name=parsed.text or parsed.target_id or "",
                    relation=Relation(parsed.argument or "acquaintance")))
                self._save_book()
                print(f"Dodano użytkownika {user.display_name} ({user.id}), "
                      f"relacja: {user.relation.label_pl}. Adres sieciowy "
                      f"dodasz komendą: dodaj adres {user.id} <ID: MAC/IP/pager:/imsi:/iccid:/imei:>")
            elif parsed.command == "remove_user":
                user = self.address_book.remove_user(parsed.target_id or "")
                self._save_book()
                print(f"Usunięto użytkownika {user.display_name} "
                      f"({user.id}) z książki adresowej.")
            elif parsed.command == "add_network_id":
                user = self.address_book.set_network_id(
                    parsed.target_id or "", parsed.text or "")
                self._save_book()
                print(f"Adres sieciowy użytkownika {user.display_name} "
                      f"({user.id}): {user.network_id}")
            elif parsed.command == "set_phone":
                user = self.address_book.set_phone(
                    parsed.target_id or "", parsed.text)
                self._save_book()
                # Potwierdzenie o kontakcie bez pełnego numeru.
                print(f"Numer telefonu użytkownika "
                      f"{user.display_name} ({user.id}) ustawiony "
                      f"jako alternatywne ID: {_mask_phone(user.phone)}.")
            elif parsed.command == "remove_phone":
                user = self.address_book.set_phone(
                    parsed.target_id or "", None)
                self._save_book()
                print(f"Usunięto numer telefonu użytkownika "
                      f"{user.display_name} ({user.id}) "
                      "(alternatywne ID).")
            elif parsed.command == "set_dog_flag":
                user = self.address_book.set_dog_flag(
                    parsed.target_id or "", True,
                    alert_distance_m=(float(parsed.argument)
                                      if parsed.argument else None))
                self._save_book()
                print(f"🐕 Oznaczono flagą psów: {user.display_name} "
                      f"({user.id}), dystans powiadomienia "
                      f"{user.alert_distance_m:g} m. Szczekanie psów "
                      "odezwie się z kierunku nadejścia.")
            elif parsed.command == "clear_dog_flag":
                user = self.address_book.set_dog_flag(
                    parsed.target_id or "", False)
                self._save_book()
                print(f"Zdjęto flagę psów z użytkownika "
                      f"{user.display_name} ({user.id}).")
        except (PermissionError, ValueError) as exc:
            print(exc)

    def _send_chat_command(self, parsed: ParsedCommand) -> None:
        try:
            if parsed.target_id and \
                    parsed.target_id != self.peer_user.id:
                self.switch_peer(parsed.target_id)
            self.send_chat_message(parsed.text or "")
        except (PermissionError, RuntimeError, ValueError) as exc:
            print(exc)

    def _play_pcm(self, pcm: bytes) -> None:
        """Sink kanału słuchawek: ramka do kolejki odtwarzania."""
        try:
            self._play_queue.put_nowait(pcm)
        except queue.Full:
            pass

    def set_voice_channel(self, name: str) -> str:
        """Wybór kanału głosu odbiorcy: sluchawki albo v2k."""
        chosen = self.voice_router.select(name)
        label = ("słuchawki/głośnik" if chosen == CHANNEL_HEADPHONES
                 else "V2K")
        note = ""
        if chosen != CHANNEL_HEADPHONES \
                and not self.voice_router.channel(chosen).available:
            note = (" (brak podłączonego backendu V2K — głos pójdzie "
                    "słuchawkami; prototyp nie zawiera nadajnika V2K)")
        print(f"Kanał głosu odbiorcy: {label}{note}.")
        self.telemetry.record("voice.channel", "selected",
                              channel=chosen)
        return chosen

    def set_voice_channel_enabled(self, enabled: bool) -> None:
        """Przełącznik odbiorcy: wyłącz/włącz wybrany kanał głosu."""
        self.voice_router.set_enabled(
            self.voice_router.preferred, enabled)
        print("Kanał głosu: " + ("włączony." if enabled else
              "wyłączony/wyciszony — głos nie będzie dostarczany."))
        self.telemetry.record(
            "voice.channel", "unmuted" if enabled else "muted",
            channel=self.voice_router.preferred)

    def _voice_channel_command(self, parsed: ParsedCommand) -> None:
        try:
            if parsed.argument == "mute":
                self.set_voice_channel_enabled(False)
            elif parsed.argument == "unmute":
                self.set_voice_channel_enabled(True)
            else:
                self.set_voice_channel(parsed.argument or "")
        except ValueError as exc:
            print(exc)

    def _thought_command(self, parsed: ParsedCommand) -> None:
        try:
            self.send_thought(parsed.text or "")
        except (PermissionError, RuntimeError, ValueError) as exc:
            print(exc)

    def _execute_spoken(self, parsed: ParsedCommand) -> None:
        """Wykonuje komendę rozpoznaną z mowy (Vosk albo Moses)."""
        command = parsed.command
        if command == "book":
            self.book_mode.enter()
            print("Książka adresowa (komenda głosowa).")
            print_users(self.address_book)
            return
        if command == "exit_book":
            self.book_mode.exit()
            return
        hint = self.book_mode.blocked_hint(command)
        if hint:
            print(hint)
            return
        if command in ("add_user", "remove_user", "add_network_id",
                       "set_phone", "remove_phone",
                       "set_dog_flag", "clear_dog_flag"):
            self._book_command(parsed)
        elif command == "set_self_phone":
            self._self_phone_command(parsed)
        elif command == "say":
            self.send_text_message(parsed.text or "")
        elif command == "thought":
            self._thought_command(parsed)
        elif command == "voice_channel":
            self._voice_channel_command(parsed)
        elif command == "sender_consent":
            self._sender_consent_command(parsed)
        elif command in ("chatbot", "chatbot_ask"):
            self._chatbot_command(parsed)
        elif command in ("rtt", "rtt_text"):
            self._rtt_command(parsed)
        elif command == "text":
            self._send_chat_command(parsed)
        elif command == "record_voice_sample":
            self.record_default_voice()
        elif command == "c":
            if parsed.target_id == USER_NOONE:
                self.call_noone()
            elif parsed.target_id == USER_ALL:
                self.call_all_friends()
            elif parsed.target_id:
                try:
                    self.switch_peer(parsed.target_id)
                except (PermissionError, RuntimeError, ValueError) as exc:
                    print(exc)
                    return
            self.book_mode.exit()
            self.initiate_call()
        elif command == "a":
            self.accept_call()
        elif command == "r":
            self.reject_call()
        elif command == "e":
            self.end_call()
        elif command == "d":
            self.toggle_dnd()

    def _feed_speech(self, pcm: bytes) -> None:
        """Ramka mikrofonu -> ASR -> ta sama komenda co wpisywana."""
        if self.speech_recognizer is None \
                or not self.speech_recognizer.available:
            return
        if self.asr_engine == "moses" and not \
                self.sender_consent.allows_automatic(
                    CATEGORY_CLOUD_STT):
            # Hostowane ASR: audio mikrofonu nie wychodzi bez
            # zgody nadawcy (Vosk offline działa lokalnie).
            return
        text = self.speech_recognizer.feed(pcm)
        if not text:
            return
        from speech_commands import dispatch_spoken_command
        print(f"Rozpoznano mowę: {text!r}")
        print(dispatch_spoken_command(
            text, self.address_book.users.values(),
            self._execute_spoken))

    def _control_loop(self) -> None:
        book_mode = self.book_mode
        while not self.stop_event.is_set():
            try:
                raw_command = input()
            except EOFError:
                return
            parsed = parse_thought_command(
                raw_command, self.address_book.users.values())
            if parsed is None:
                print(f"Nieznana komenda: {raw_command.strip()!r}. "
                      "Dostępne komendy:")
                print(command_help_text())
                continue
            command = parsed.command
            if command == "q":
                return
            if command == "book":
                book_mode.enter()
                print("Książka adresowa. Dostępne komendy: polacz <id>, "
                      "dodaj <id> [nazwa] [znajomy], usun <id>, "
                      "dodaj adres <id> <ID: MAC/IP/pager:/imsi:/iccid:/imei:>, "
                      "dodaj telefon <id> <numer>, usun telefon <id>, "
                      "oznacz <id> [dystans], odznacz <id>. "
                      "Wyjście: wyjdz")
                print_users(self.address_book)
                continue
            if command == "exit_book":
                if book_mode.in_book:
                    book_mode.exit()
                    print("Wyszedłeś z książki adresowej.")
                else:
                    print("Nie jesteś w książce adresowej. "
                          "Wejście: ksiazka, koniec programu: koniec.")
                continue
            hint = book_mode.blocked_hint(command)
            if hint:
                print(hint)
                continue
            if command in ("add_user", "remove_user", "add_network_id",
                           "set_phone", "remove_phone",
                           "set_dog_flag", "clear_dog_flag"):
                self._book_command(parsed)
            elif command == "set_self_phone":
                self._self_phone_command(parsed)
            elif command == "sender_consent":
                self._sender_consent_command(parsed)
            elif command in ("chatbot", "chatbot_ask"):
                self._chatbot_command(parsed)
            elif command in ("rtt", "rtt_text"):
                self._rtt_command(parsed)
            elif command == "say":
                self.send_text_message(parsed.text or "")
            elif command == "thought":
                self._thought_command(parsed)
            elif command == "voice_channel":
                self._voice_channel_command(parsed)
            elif command == "text":
                self._send_chat_command(parsed)
            elif command == "record_voice_sample":
                self.record_default_voice()
            elif command == "c":
                if parsed.target_id == USER_NOONE:
                    book_mode.exit()
                    self.call_noone()
                elif parsed.target_id == USER_ALL:
                    book_mode.exit()
                    self.call_all_friends()
                elif parsed.target_id:
                    try:
                        self.switch_peer(parsed.target_id)
                    except (PermissionError, RuntimeError,
                            ValueError) as exc:
                        print(exc)
                        continue
                book_mode.exit()  # połączenie: wychodzisz z książki
                self.initiate_call()
            elif command == "a":
                self.accept_call()
            elif command == "r":
                self.reject_call()
            elif command == "e":
                self.end_call()
            elif command == "d":
                self.toggle_dnd()
            elif command == "":
                if not self.call.audio_allowed:
                    print("Brak zaakceptowanego połączenia. "
                          "ksiazka = książka adresowa, odbierz = akceptuj przychodzące.")
                elif self.transmitting.is_set():
                    self.set_ptt_transmitting(False)
                    print("Nadawanie: wyłączone")
                else:
                    self.set_ptt_transmitting(True)
                    print("Nadawanie: WŁĄCZONE")
            else:
                print(command_help_text())


# ---------------------------------------------------------------------------
# Autotest bez mikrofonu i sieci
# ---------------------------------------------------------------------------

def example_address_book() -> AddressBook:
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "02:00:00:00:00:01",
                 "permissions": [ROOT_PERMISSION, WRITE_EXTERNAL_STORAGE]},
        "users": [
            {"id": "bakita", "display_name": "Bakita", "relation": "friend",
             "address": "192.168.1.24", "port": 5005,
             "voice_profile": "bakita.voice",
             "network_id": "02:00:00:00:00:02"},
            {"id": "jan", "display_name": "Jan", "relation": "friend",
             "address": "192.168.1.20", "port": 5005,
             "network_id": "02:00:00:00:00:03"},
            {"id": "ewa", "display_name": "Ewa",
             "relation": "acquaintance", "address": "192.168.1.21",
             "network_id": "02:00:00:00:00:04"},
            {"id": "spam", "display_name": "Spam", "relation": "blocked",
             "address": "192.168.1.22",
             "network_id": "02:00:00:00:00:05"},
        ],
    })


def self_test() -> None:
    passphrase = "haslo-testowe-123"
    alice = PacketCipher(passphrase, sender_id="armani")
    bob = PacketCipher(passphrase, sender_id="jan")
    pcm = b"\x01\x00" * SAMPLES_PER_FRAME

    data = alice.encrypt_frame(7, pcm)
    assert peek_sender_id(data) == "armani"
    packet = bob.decrypt_packet(data)
    assert packet.sequence == 7 and packet.pcm == pcm
    assert packet.sender_id == "armani"

    try:
        PacketCipher("inne-haslo-12345", sender_id="jan").decrypt_packet(
            alice.encrypt_frame(8, pcm))
    except ValueError:
        pass
    else:
        raise AssertionError("Błędne hasło nie zostało odrzucone")

    book = example_address_book()
    assert book.require_friend("jan").id == "jan"
    for denied in ("ewa", "spam", "nieznajomy", "armani"):
        try:
            book.require_friend(denied)
        except PermissionError:
            pass
        else:
            raise AssertionError(f"Połączenie z {denied} nie zostało "
                                 "odrzucone")

    # Swobodne zarządzanie połączeniem: default disabled, dzwonek w DND,
    # akceptacja/odrzucenie i zakończenie przez każdą stronę.
    manager = CallManager(peer_id="jan")
    assert manager.availability is Availability.DISABLED
    assert manager.state is CallState.IDLE and not manager.audio_allowed
    assert manager.on_invite("call-1", now=100.0) == "ring"
    assert manager.should_ring and not manager.audio_allowed
    manager.toggle_dnd()
    assert manager.should_ring  # dzwoneczek słychać także w DND
    manager.accept()
    assert manager.audio_allowed and not manager.should_ring
    assert manager.end() == "call-1"
    assert manager.state is CallState.IDLE

    # Definicje zbiorcze: all = wszyscy znajomi, noone = nikt.
    assert [u.id for u in book.resolve_selection("all")] == ["bakita", "jan"]
    assert book.resolve_selection("noone") == []
    assert [u.id for u in book.resolve_selection("jan")] == ["jan"]
    try:
        book.add_user(UserProfile(id="all", display_name="Wszyscy", relation=Relation.FRIEND))
    except ValueError:
        pass
    else:
        raise AssertionError("Zarezerwowane id 'all' nie zostało odrzucone")

    # Antyspam: to samo słowo 3 razy w ciągu 3 minut = kick.
    guard = SpamGuard()
    assert not guard.feed("jan", "cześć", now=0).is_spam
    assert not guard.feed("jan", "cześć", now=60).is_spam
    verdict = guard.feed("jan", "CZEŚĆ!", now=179)
    assert verdict.is_spam and verdict.word == "czesc"
    guard.kick("jan", now=179)
    assert guard.is_kicked("jan", now=200)
    assert not guard.is_kicked("jan", now=400)
    # Frazy szczególnie uwzględnione, z wildcardami i wielowyrazowe.
    guard3 = SpamGuard()
    assert guard3.watched_phrase_hits("dokładnie tak") == ["dokładnie"]
    assert guard3.watched_phrase_hits("Paweł dzwoni") == ["*paweł*"]
    assert guard3.watched_phrase_hits("nie ma pieniędzy") == \
        ["*nie ma pieniędzy*"]
    assert guard3.watched_phrase_hits("nie wierzę w to") == \
        ["*nie wierzę*"]
    assert guard3.watched_phrase_hits("przypału nie było") == ["przypał*"]
    assert guard3.watched_phrase_hits("dziwki") == ["*dziwk*"]
    assert guard3.watched_phrase_hits("skurwysyn") == ["skurwysyn"]
    guard3.feed("jan", "nie ma pieniędzy", now=0)
    guard3.feed("jan", "nie ma pieniędzy", now=60)
    assert guard3.feed("jan", "nie ma pieniędzy", now=120).is_spam
    # Poza oknem czasu powtórzenia się nie sumują.
    guard2 = SpamGuard()
    guard2.feed("ewa", "hej", now=0)
    guard2.feed("ewa", "hej", now=100)
    assert not guard2.feed("ewa", "hej", now=400).is_spam

    caller = CallManager(peer_id="jan")
    call_id = caller.initiate(now=200.0)
    assert caller.state is CallState.CALLING
    assert caller.on_accept(call_id) and caller.audio_allowed
    assert caller.on_remote_end(call_id)
    assert caller.state is CallState.IDLE

    control = bob.decrypt_packet(alice.encrypt_control(
        1, {"type": "invite", "call_id": "abc",
            "from": "armani", "to": "jan"}))
    assert parse_control(control)["type"] == "invite"

    # Swobodne dodawanie/usuwanie użytkowników i komunikat dzwonka.
    book.add_user(UserProfile(
        id="zofia", display_name="Zofia", relation=Relation.FRIEND,
        address="192.168.1.30"))
    assert book.can_connect("zofia")
    assert "Zofia (zofia)" in incoming_call_announcement(book.get("zofia"))
    book.set_relation("zofia", Relation.BLOCKED)
    assert not book.can_connect("zofia")
    assert book.remove_user("zofia").id == "zofia"
    assert book.get("zofia") is None

    # Krótkie komendy-aliasy.
    assert resolve_command("polacz2user") == "c"
    assert resolve_command("odbierz") == "a"
    assert resolve_command("odrzuć") == "r"
    assert resolve_command("rozlacz") == "e"
    assert resolve_command("dnd") == "d"
    assert resolve_command("nadaj") == ""
    assert resolve_command("") == ""
    assert resolve_command("koniec") == "q"
    assert resolve_command("nieznana-komenda") is None
    parsed = parse_thought_command("zadzwon do bakita",
                                   example_address_book().users.values())
    assert parsed == ParsedCommand("c", target_id="bakita")
    assert parse_thought_command("powiedz cześć, tu Armani") == \
        ParsedCommand("say", text="cześć, tu Armani")
    # Tryb książki: ksiazka -> polacz/dodaj/usun/dodaj adres -> wyjdz.
    assert parse_thought_command("ksiazka") == ParsedCommand("book")
    assert parse_thought_command("nagraj probke glosu") == \
        ParsedCommand("record_voice_sample")
    assert parse_thought_command("nagraj próbkę głosu") == \
        ParsedCommand("record_voice_sample")
    assert parse_thought_command("wyjdz") == ParsedCommand("exit_book")
    assert parse_thought_command("dodaj zofia Zofia znajomy") == \
        ParsedCommand("add_user", target_id="zofia", text="Zofia",
                      argument="friend")
    assert parse_thought_command("add_user=zofia").command == "add_user"
    assert parse_thought_command("usun zofia") == \
        ParsedCommand("remove_user", target_id="zofia")
    assert parse_thought_command(
        "dodaj adres zofia 02:00:00:00:00:07") == ParsedCommand(
            "add_network_id", target_id="zofia",
            text="02:00:00:00:00:07")
    mode = BookMode()
    assert mode.blocked_hint("c") is not None
    mode.enter()
    assert mode.blocked_hint("c") is None
    mode.exit()
    assert mode.blocked_hint("add_user") is not None

    # Unikalne adresy sieciowe i root właściciela lokalnego
    # (przykładowy użytkownik armani jest właścicielem tej książki).
    assert normalize_network_id("aa-bb-cc-dd-ee-ff") == "AA:BB:CC:DD:EE:FF"
    assert normalize_network_id("192.168.1.50") == "192.168.1.50"
    assert book.admin_id == "armani" and book.is_self_admin
    assert book.set_network_id("jan", "02:00:00:00:00:99").network_id == \
        "02:00:00:00:00:99"
    book.set_network_id("jan", "02:00:00:00:00:03")

    replay = ReplayWindow()
    assert replay.accept(packet)
    assert not replay.accept(packet), "Duplikat nie został odrzucony"

    jitter = JitterBuffer(max_packets=5)
    session = b"12345678"
    assert [p.sequence for p in jitter.push(
        VoicePacket(session, 10, 0, pcm))] == [10]
    assert jitter.push(VoicePacket(session, 12, 0, pcm)) == []
    assert [p.sequence for p in jitter.push(
        VoicePacket(session, 11, 0, pcm))] == [11, 12]

    print("Autotest OK: książka adresowa (tylko znajomy), zarządzanie "
          "połączeniem (default disabled, dzwonek w DND, akceptacja), "
          "szyfrowanie, duplikaty, jitter buffer.")


def parse_peer(value: str) -> tuple[str, int]:
    host, sep, port = value.rpartition(":")
    if not sep or not host:
        raise argparse.ArgumentTypeError(
            "Adres podaj jako HOST:PORT, np. 192.168.1.20:5005")
    try:
        return host, int(port)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Port musi być liczbą.") from exc


def print_users(book: AddressBook) -> None:
    permissions = ", ".join(book.self_user.permissions) or "brak"
    print(f"Ja: {book.self_user.display_name} ({book.self_user.id}), "
          f"adres sieciowy: {book.self_user.network_id or '-'}, "
          f"telefon (alternatywne ID): {book.self_user.phone or '-'}, "
          f"uprawnienia: {permissions}")
    print(f"Właściciel lokalny/root tego systemu: {book.admin_id}")
    print("Użytkownicy w książce adresowej:")
    for user in book.users.values():
        allowed = "TAK" if user.can_connect else "NIE"
        address = f"{user.address}:{user.port}" if user.address else "-"
        voice = f" głos: {user.voice_profile}" if user.voice_profile else ""
        network = f" adres sieciowy: {user.network_id or '-'}"
        phone = (f" telefon: {_mask_phone(user.phone)}"
                 if user.phone else "")
        dogs = (f" 🐕 psy: {user.alert_distance_m:g} m"
                if user.dog_flag else "")
        print(f"  {user.id:<16} {user.display_name:<24} "
              f"{user.relation.label_pl:<24} połączenie: {allowed:<3} "
              f"{address}{voice}{network}{phone}{dogs}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Dyskretny komunikator głosowy PTT (prototyp UDP). "
                    "Połączenie tylko ze znajomym z książki adresowej.")
    parser.add_argument("--address-book", default="address_book.json",
                        help="plik książki adresowej "
                             "(domyślnie address_book.json)")
    parser.add_argument("--user",
                        help="znajomy z książki adresowej: id (jan), "
                             "adres sieciowy (MAC/pager:1234567) albo "
                             "numer telefonu jako alternatywne ID "
                             "(+48600100200); all = wszyscy, "
                             "noone = nikt")
    parser.add_argument("--peer", type=parse_peer,
                        help="opcjonalne nadpisanie adresu znajomego "
                             "HOST:PORT (reguła znajomego nadal obowiązuje)")
    parser.add_argument("--port", type=int, default=5005,
                        help="lokalny port UDP (domyślnie 5005)")
    parser.add_argument("--passphrase",
                        help="hasło ogólne; lepiej passphrase_env w książce "
                             "adresowej albo zmienna COMMUNICATOR_PASSPHRASE")
    parser.add_argument("--input-device", help="numer lub nazwa mikrofonu")
    parser.add_argument("--output-device", help="numer lub nazwa słuchawki")
    parser.add_argument("--vad-threshold", type=float, default=600.0,
                        help="próg VAD, np. 600; 0 wyłącza VAD")
    parser.add_argument("--always-on", action="store_true",
                        help="nadawanie PTT włączone od razu po akceptacji "
                             "połączenia (jawna zgoda właściciela "
                             "lokalnego; zgoda wylacz je gasi)")
    parser.add_argument("--zgoda-automatyczna", action="store_true",
                        help="świadomie włącz transmisje automatyczne/"
                             "w tle nadawcy (ponowna wysyłka, kolejka "
                             "polacz all, prezencja); domyślnie "
                             "wyłączone, komendy: zgoda wlacz/wylacz")
    parser.add_argument("--stealth", action="store_true",
                        help="maskuj adres sieciowy w pakietach pseudonimem "
                             "wyliczanym z hasła pary (zmienia się co "
                             "godzinę); odbiorca przyjmuje tylko dokładny "
                             "pseudonim, losowy MAC jest odrzucany")
    parser.add_argument("--no-stealth", action="store_true",
                        help="ścisła kontrola adresu sieciowego z książki "
                             "adresowej (to jest zachowanie domyślne: pakiet "
                             "z innym adresem niż w książce jest odrzucany)")
    parser.add_argument("--pairing-code", action="store_true",
                        help="pokaż własny kod parowania QR (X25519)")
    parser.add_argument("--pair", metavar="KOD",
                        help="sparuj ze znajomym z jego kodu QR: dodaje go "
                             "jako znajomego i wylicza wspólny sekret pary")
    parser.add_argument("--asr", action="store_true",
                        help="rozpoznawanie mowy komend z mikrofonu "
                             "(Vosk offline, model polski w VOSK_MODEL_DIR)")
    parser.add_argument("--asr-engine", choices=["vosk", "moses"],
                        default=None,
                        help="silnik ASR komend: vosk (offline) albo moses "
                             "(livekit-plugins-moses, language=pl, usługa "
                             "hostowana, MOSES_API_KEY); --asr = vosk")
    parser.add_argument("--voice-isolator", action="store_true",
                        help="izolacja głosu HarmoChrono z mikrofonu przed "
                             "VAD/STT/PTT (lokalnie, ONNX; pip install "
                             "harmochrono)")
    parser.add_argument("--redis-url",
                        help="sygnalizacja Redis: presence z TTL i "
                             "skrzynka zaproszeń z ACK "
                             "(np. redis://127.0.0.1:6379/0)")
    parser.add_argument("--transport", choices=["udp", "tor", "webrtc"],
                        default="udp",
                        help="transport: udp (domyślnie), tor (reguła "
                             "transport-tor: SOCKS5 127.0.0.1:9050, "
                             "adres .onion znajomego) albo webrtc "
                             "(rozmowy poza LAN przez NAT, opcjonalny "
                             "aiortc, sygnalizacja kanałem sesji "
                             "tylko do znajomego po akceptacji)")
    parser.add_argument("--stun-url", default=None,
                        help="własny serwer STUN dla WebRTC, np. "
                             "stun:stun.example.org:3478 (domyślnie "
                             "żaden obcy serwer; też zmienna "
                             "COMMUNICATOR_STUN_URL)")
    parser.add_argument("--turn-url", default=None,
                        help="własny serwer TURN dla WebRTC, np. "
                             "turn:turn.example.org:3478 (domyślnie "
                             "żaden; też COMMUNICATOR_TURN_URL, "
                             "login COMMUNICATOR_TURN_USERNAME, "
                             "hasło tylko COMMUNICATOR_TURN_CREDENTIAL)")
    parser.add_argument("--codec", choices=["opus", "pcm"], default="opus",
                        help="kodek audio: opus (~24 kbit/s, wymaga "
                             "opuslib) albo pcm (bez kompresji)")
    parser.add_argument("--telemetry", action="store_true",
                        help="włącz telemetrię OpenTelemetry "
                             "(domyślnie wyłączona; tylko typy "
                             "zdarzeń i wyniki, bez treści myśli/"
                             "wiadomości i bez kontaktów; wymaga "
                             "pip install -r "
                             "requirements-telemetry.txt)")
    parser.add_argument("--telemetry-exporter",
                        choices=["console", "otlp"], default=None,
                        help="eksporter telemetrii: console "
                             "(lokalny, domyślny) albo otlp "
                             "(sieciowy, tylko z endpointem "
                             "podanym przez Ciebie)")
    parser.add_argument("--telemetry-endpoint",
                        help="endpoint OTLP podany przez Ciebie, "
                             "np. http://127.0.0.1:4318; bez niego "
                             "telemetria nic nie wysyła po sieci")
    parser.add_argument("--chatbot-provider",
                        choices=["deepseek", "openai", "ollama"],
                        default=None,
                        help="dostawca chatbota (bot, nie człowiek; "
                             "domyślnie wyłączony, włącza komenda "
                             "chatbot wlacz): deepseek "
                             "(DEEPSEEK_API_KEY), openai (inny "
                             "endpoint zgodny z OpenAI, "
                             "OPENAI_API_KEY) albo ollama "
                             "(lokalnie, offline); klucz tylko "
                             "ze zmiennej środowiskowej")
    parser.add_argument("--chatbot-model", default=None,
                        help="model chatbota, np. deepseek-chat "
                             "(domyślnie) albo nazwa modelu Ollama")
    parser.add_argument("--tts", choices=list(TTS_CHOICES),
                        default=None,
                        help="backend syntezy myśli/powiedz: auto "
                             "(lokalny Piper z modelem "
                             "sklonowanego głosu -> Fish Audio -> "
                             "TTS systemowy -> tekst, domyślnie), "
                             "piper (tylko Piper-klon, bez chmury) "
                             "albo system (tylko tekst + TTS "
                             "systemowy); też COMMUNICATOR_TTS")
    parser.add_argument("--piper-backend",
                        choices=["auto", "piper", "sherpa"],
                        default=None,
                        help="binarny backend Pipera: auto, piper "
                             "albo sherpa (sherpa-onnx, Android/"
                             "Termux); tez COMMUNICATOR_PIPER_BACKEND")
    parser.add_argument("--piper-bin",
                        help="ścieżka binarki piper (domyślnie: "
                             "piper z PATH albo "
                             "COMMUNICATOR_PIPER_BIN)")
    parser.add_argument("--piper-model",
                        help="ścieżka prywatnego modelu "
                             "sklonowanego głosu Pipera .onnx "
                             "(obok ma leżeć .onnx.json); też "
                             "COMMUNICATOR_PIPER_MODEL. Model "
                             "nigdy nie trafia do repo/paczek")
    parser.add_argument("--voice-delivery",
                        choices=["headphones", "v2k"],
                        default="headphones",
                        help="kanał głosu odbiorcy: headphones "
                             "(słuchawki/głośnik, domyślnie) albo v2k "
                             "(interfejs pod przyszły backend; bez "
                             "backendu fallback na słuchawki)")
    parser.add_argument("--dnd", action="store_true",
                        help="start w trybie 'nie przeszkadzać': przy "
                             "połączeniu od znajomego słychać tylko "
                             "dzwoneczek, do akceptacji/odrzucenia")
    parser.add_argument("--call", action="store_true",
                        help="od razu inicjuj połączenie ze znajomym")
    parser.add_argument("--import-contacts", metavar="PLIK",
                        help="importuj kontakty z eksportu .vcf/.csv/.json "
                             "(Messenger/WhatsApp/Signal/Telegram)")
    parser.add_argument("--source", default="phone",
                        choices=sorted(CONTACT_SOURCES),
                        help="źródło importowanych kontaktów")
    parser.add_argument("--generate-token", action="store_true",
                        help="wygeneruj losowy token logowania dla właściciela "
                             "książki (dzierżawa lifetime) i pokaż go raz")
    parser.add_argument("--login", metavar="TOKEN",
                        help="zaloguj się tokenem i zapisz sesję do "
                             "automatycznego logowania")
    parser.add_argument("--auto-login", action="store_true",
                        help="automatyczne logowanie z COMMUNICATOR_TOKEN "
                             "albo zapisanej sesji")
    parser.add_argument("--list-users", action="store_true",
                        help="pokaż użytkowników z książki adresowej")
    parser.add_argument("--add-user", metavar="ID",
                        help="dodaj użytkownika do książki adresowej")
    parser.add_argument("--remove-user", metavar="ID",
                        help="usuń użytkownika z książki adresowej")
    parser.add_argument("--set-relation", nargs=2,
                        metavar=("ID", "RELACJA"),
                        help="zmień relację: friend/acquaintance/blocked")
    parser.add_argument("--replace", action="store_true",
                        help="przy --add-user nadpisz istniejącą definicję")
    parser.add_argument("--display-name",
                        help="nazwa wyświetlana dodawanego użytkownika")
    parser.add_argument("--relation",
                        choices=["friend", "acquaintance", "blocked"],
                        default="acquaintance",
                        help="relacja dodawanego użytkownika "
                             "(domyślnie acquaintance = bez połączenia)")
    parser.add_argument("--address",
                        help="adres IP dodawanego użytkownika")
    parser.add_argument("--user-port", type=int, default=5005,
                        help="port UDP dodawanego użytkownika")
    parser.add_argument("--disabled-user", action="store_true",
                        help="dodaj użytkownika jako wyłączonego")
    parser.add_argument("--passphrase-env",
                        help="nazwa zmiennej środowiskowej z hasłem pary")
    parser.add_argument("--self-id",
                        help="id właściciela przy tworzeniu nowej książki")
    parser.add_argument("--self-name",
                        help="nazwa właściciela przy tworzeniu nowej książki")
    parser.add_argument("--no-voice-announcement", action="store_true",
                        help="nie wypowiadaj, kto dzwoni (tylko napis "
                             "i dzwoneczek)")
    parser.add_argument("--voice-profile",
                        help="etykieta profilu głosu przy --add-user, "
                             "np. adam.voice")
    parser.add_argument("--enroll-voice", metavar="ID",
                        help="utwórz niezmienny profil domyślny głosu "
                             "użytkownika z jego próbki (za jego zgodą)")
    parser.add_argument("--verify-voice", metavar="ID",
                        help="porównaj próbkę głosu z profilem domyślnym")
    parser.add_argument("--list-voice-profiles", action="store_true",
                        help="pokaż zdefiniowane profile głosu")
    parser.add_argument("--voice-sample",
                        help="plik WAV PCM16 z próbką głosu użytkownika")
    parser.add_argument("--record-voice-sample", action="store_true",
                        help="nagraj próbkę głosu mikrofonem przy "
                             "--enroll-voice")
    parser.add_argument("--record-seconds", type=float, default=5.0,
                        help="długość nagrania próbki głosu (domyślnie 5 s)")
    parser.add_argument("--voice-profiles-dir", default="voice_profiles",
                        help="katalog profili głosu "
                             "(domyślnie voice_profiles)")
    parser.add_argument("--replace-voice-profile", action="store_true",
                        help="świadomie zastąp niezmienny profil domyślny "
                             "nową próbką")
    parser.add_argument("--voice-threshold", type=float,
                        default=DEFAULT_VOICE_THRESHOLD,
                        help="próg zgodności głosu przy --verify-voice")
    parser.add_argument("--network-id",
                        help="podstawowe ID dodawanego użytkownika: "
                             "unikalny adres sieciowy, np. MAC, IP, "
                             "pager:1234567, flex:, aprs:, "
                             "meshtastic:, lora:, bluetooth: "
                             "(pełny katalog: --list-id-types; numer "
                             "telefonu to tylko alternatywne ID: "
                             "--set-phone)")
    parser.add_argument("--set-network-id", nargs=2,
                        metavar=("ID", "ADRES"),
                        help="ustaw/zmień adres sieciowy użytkownika "
                             "we własnej książce adresowej")
    parser.add_argument("--set-phone", nargs=2,
                        metavar=("ID", "NUMER"),
                        help="ustaw numer telefonu użytkownika (też "
                             "własny) jako opcjonalne alternatywne "
                             "ID, np. +48600100200; NUMER=usun czyści")
    parser.add_argument("--set-admin", metavar="ID",
                        help="przekazanie administracji (zawsze odrzucane: "
                             "root jest lokalny, właściciel systemu "
                             "ma ROOT_PERMISSION tylko u siebie)")
    parser.add_argument("--oznacz", metavar="ID",
                        help="oznacz użytkownika flagą psów Przypała "
                             "w swojej książce adresowej")
    parser.add_argument("--odznacz", metavar="ID",
                        help="zdejmij flagę psów Przypała z użytkownika")
    parser.add_argument("--alert-distance", type=float, default=None,
                        metavar="METRY",
                        help="dystans powiadomienia Przypała przy "
                             "--oznacz (domyślnie 250 m)")
    parser.add_argument("--self-network-id",
                        help="adres sieciowy właściciela przy tworzeniu "
                             "nowej książki")
    parser.add_argument("--self-permissions",
                        help="uprawnienia właściciela przy tworzeniu "
                             "książki, np. "
                             "ROOT_PERMISSION,WRITE_EXTERNAL_STORAGE")
    parser.add_argument("--record-default-voice", action="store_true",
                        help="jednorazowo nagraj próbkę własnego głosu; "
                             "stanie się domyślnym głosem bez "
                             "możliwości zmiany")
    parser.add_argument("--list-default-voices", action="store_true",
                        help="pokaż zapisane domyślne głosy użytkowników")
    parser.add_argument("--voice-samples-dir", default="voice_samples",
                        help="katalog jednorazowych próbek głosu "
                             "(domyślnie voice_samples)")
    parser.add_argument("--sample-seconds", type=float,
                        default=DEFAULT_SAMPLE_SECONDS,
                        help="długość nagrania próbki głosu w sekundach")
    parser.add_argument("--spam-limit", type=int,
                        default=SPAM_WORD_LIMIT,
                        help="powtórzeń tego samego słowa = spam "
                             "(domyślnie 3, 0 wyłącza antyspam)")
    parser.add_argument("--spam-window-seconds", type=float,
                        default=SPAM_WINDOW_SECONDS,
                        help="okno czasu antyspamu w sekundach "
                             "(domyślnie 180 = 3 minuty)")
    parser.add_argument("--spam-kick-seconds", type=float,
                        default=SPAM_KICK_SECONDS,
                        help="czas kicka za spam w sekundach "
                             "(domyślnie 180)")
    parser.add_argument("--list-id-types", action="store_true",
                        help="pokaż katalog typów ID użytkownika "
                             "(podstawowe adresy sieciowe i telefon "
                             "jako alternatywne ID) i zakończ")
    parser.add_argument("--list-devices", action="store_true",
                        help="pokaż urządzenia audio i zakończ")
    parser.add_argument("--self-test", action="store_true",
                        help="przetestuj protokół bez mikrofonu i sieci")
    args = parser.parse_args(argv)

    if args.list_id_types:
        print(network_id_types_help_text())
        return 0

    if args.self_test:
        self_test()
        return 0

    if args.list_devices:
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise SystemExit(
                "Brakuje pakietu sounddevice: pip install -r requirements.txt"
            ) from exc
        print(sd.query_devices())
        return 0

    managing = bool(args.add_user or args.remove_user or args.set_relation
                    or args.set_network_id or args.set_phone
                    or args.set_admin
                    or args.oznacz or args.odznacz)
    if sum(bool(x) for x in (args.add_user, args.remove_user,
                             args.set_relation, args.set_network_id,
                             args.set_phone,
                             args.set_admin, args.oznacz,
                             args.odznacz)) > 1:
        parser.error("wybierz tylko jedną operację: --add-user, "
                     "--remove-user, --set-relation, --set-network-id, "
                     "--set-phone, --set-admin, --oznacz albo --odznacz")

    book_path = Path(args.address_book)
    try:
        if book_path.exists():
            book = AddressBook.load(book_path)
        elif managing and args.self_id:
            # Swobodne utworzenie nowej książki adresowej.
            book = AddressBook(
                self_user=UserProfile(
                    id=args.self_id.lower(),
                    display_name=args.self_name or args.self_id,
                    relation=Relation.SELF,
                    network_id=args.self_network_id,
                    permissions=tuple(
                        p.strip().upper()
                        for p in (args.self_permissions or "").split(",")
                        if p.strip())),
                users={})
        else:
            book = AddressBook.load(book_path)  # zgłosi brak pliku
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(str(exc)) from exc

    if managing:
        try:
            if args.add_user:
                user = book.add_user(UserProfile(
                    id=args.add_user.lower(),
                    display_name=args.display_name or args.add_user,
                    relation=Relation(args.relation),
                    address=args.address,
                    port=args.user_port,
                    enabled=not args.disabled_user,
                    passphrase_env=args.passphrase_env,
                    voice_profile=args.voice_profile,
                    network_id=args.network_id,
                ), replace=args.replace)
                book.save(book_path)
                print(f"Dodano użytkownika {user.display_name} ({user.id}), "
                      f"relacja: {user.relation.label_pl}, "
                      f"połączenie dozwolone: "
                      f"{'TAK' if user.can_connect else 'NIE'}.")
            elif args.remove_user:
                user = book.remove_user(args.remove_user)
                book.save(book_path)
                print(f"Usunięto użytkownika {user.display_name} "
                      f"({user.id}) z książki adresowej.")
            elif args.set_network_id:
                user_id, network_id = args.set_network_id
                user = book.set_network_id(user_id, network_id)
                book.save(book_path)
                print(f"Adres sieciowy użytkownika {user.display_name} "
                      f"({user.id}) ustawiony na {user.network_id} "
                      f"w książce użytkownika {book.self_user.id}.")
            elif args.set_phone:
                user_id, phone = args.set_phone
                user = book.set_phone(user_id, phone)
                book.save(book_path)
                if user.id == book.self_user.id:
                    shown = user.phone or "-"
                else:
                    shown = _mask_phone(user.phone)
                print(f"Numer telefonu użytkownika {user.display_name} "
                      f"({user.id}) jako alternatywne ID: {shown} "
                      f"w książce użytkownika {book.self_user.id}.")
            elif args.oznacz:
                user = book.set_dog_flag(
                    args.oznacz, True,
                    alert_distance_m=args.alert_distance)
                book.save(book_path)
                print(f"🐕 Oznaczono flagą psów: {user.display_name} "
                      f"({user.id}), dystans powiadomienia "
                      f"{user.alert_distance_m:g} m.")
            elif args.odznacz:
                user = book.set_dog_flag(args.odznacz, False)
                book.save(book_path)
                print(f"Zdjęto flagę psów z użytkownika "
                      f"{user.display_name} ({user.id}).")
            elif args.set_admin:
                user = book.set_admin(args.set_admin)
                book.save(book_path)
                print(f"Właściciel lokalny tego systemu: "
                      f"{user.display_name} ({user.id}).")
            else:
                user_id, relation = args.set_relation
                user = book.set_relation(user_id, Relation(relation.lower()))
                book.save(book_path)
                print(f"Użytkownik {user.display_name} ({user.id}): "
                      f"relacja {user.relation.label_pl}, połączenie "
                      f"dozwolone: {'TAK' if user.can_connect else 'NIE'}.")
        except (ValueError, PermissionError) as exc:
            raise SystemExit(str(exc)) from exc
        print_users(book)
        return 0

    if args.list_default_voices:
        voices = list_default_voices(args.voice_samples_dir)
        if not voices:
            print("Brak domyślnych głosów. Nagraj swój raz komendą "
                  "\"nagraj probke glosu\" albo flagą "
                  "--record-default-voice.")
        for voice in voices:
            print(f"{voice.definition()}  "
                  f"[immutable=true, próbka "
                  f"{voice.duration_seconds:.1f} s, {voice.created_at}]")
        return 0

    if args.record_default_voice:
        me = book.self_user
        try:
            voice = record_default_voice_once(
                args.voice_samples_dir, user_id=me.id,
                display_name=me.display_name,
                seconds=args.sample_seconds,
                device=(int(args.input_device)
                        if args.input_device
                        and args.input_device.isdigit()
                        else args.input_device))
        except (ValueError, FileNotFoundError) as exc:
            raise SystemExit(str(exc)) from exc
        print(voice.definition())
        print("Domyślny głos zapisany raz na zawsze. Tym głosem "
              "będziesz mówić domyślnie; zmiany nie ma.")
        return 0

    if args.list_voice_profiles:
        profiles = list_voice_profiles(args.voice_profiles_dir)
        if not profiles:
            print("Brak profili głosu. Enrollment: --enroll-voice ID "
                  "--record-voice-sample")
        for profile in profiles:
            print(f"{profile.definition()}  "
                  f"[immutable={str(profile.immutable).lower()}, "
                  f"próbka {profile.duration_seconds:.1f} s, "
                  f"{profile.created_at}]")
        return 0

    if args.enroll_voice or args.verify_voice:
        user_id = (args.enroll_voice or args.verify_voice).lower()
        user = book.self_user if user_id == book.self_user.id \
            else book.get(user_id)
        if user is None:
            raise SystemExit(
                f"Użytkownik '{user_id}' nie istnieje w książce adresowej. "
                "Najpierw dodaj go: --add-user " + user_id)
        sample_path = args.voice_sample
        try:
            if args.enroll_voice and args.record_voice_sample:
                sample_path = sample_path or str(
                    Path("voice_samples") / f"{user_id}.wav")
                record_voice_sample(sample_path,
                                    seconds=args.record_seconds,
                                    device=(int(args.input_device)
                                            if args.input_device
                                            and args.input_device.isdigit()
                                            else args.input_device))
            if not sample_path:
                raise SystemExit(
                    "Podaj --voice-sample PROBKA.wav albo "
                    "--record-voice-sample, aby nagrać próbkę mikrofonem.")
            if args.enroll_voice:
                profile = enroll_voice_profile(
                    args.voice_profiles_dir, user_id=user.id,
                    display_name=user.display_name,
                    sample_path=sample_path,
                    replace=args.replace_voice_profile)
                # Oznacz profil w książce adresowej jako domyślny.
                updated = dataclass_replace(user,
                                            voice_profile=profile.label)
                if user.id == book.self_user.id:
                    book = AddressBook(self_user=updated, users=book.users)
                else:
                    book.users[user.id] = updated
                book.save(book_path)
                print(profile.definition())
                print(f"Profil {profile.label} zapisany jako niezmienny "
                      f"(immutable default) w {args.voice_profiles_dir}/.")
                return 0
            profile = load_voice_profile(args.voice_profiles_dir, user_id)
            score, accepted = verify_voice_sample(
                profile, sample_path, threshold=args.voice_threshold)
            print(f"{profile.definition()}")
            print(f"Zgodność próbki z profilem domyślnym: {score:.3f} "
                  f"(próg {args.voice_threshold:.2f}) -> "
                  f"{'ZGODNY' if accepted else 'NIEZGODNY'}")
            return 0 if accepted else 2
        except (ValueError, FileNotFoundError) as exc:
            raise SystemExit(str(exc)) from exc

    if args.pairing_code or args.pair:
        from pairing import (derive_pair_secret, generate_keypair,
                             make_pairing_code, pairing_qr_ascii,
                             parse_pairing_code)
        key_file = Path("pairing_key.json")
        if key_file.exists():
            keys = json.loads(key_file.read_text(encoding="utf-8"))
            private_b64, public_b64 = keys["private"], keys["public"]
        else:
            private_b64, public_b64 = generate_keypair()
            key_file.write_text(json.dumps(
                {"private": private_b64, "public": public_b64}),
                encoding="utf-8")
            key_file.chmod(0o600)
        if args.pairing_code:
            code = make_pairing_code(
                book.self_user.id, book.self_user.display_name,
                book.self_user.network_id, public_b64)
            qr = pairing_qr_ascii(code)
            if qr:
                print(qr)
            print(code)
            print("Pokaż ten kod znajomemu do zeskanowania/wklejenia "
                  "(--pair KOD). Klucz prywatny zostaje tylko u Ciebie.")
            return 0
        payload = parse_pairing_code(args.pair)
        secret = derive_pair_secret(private_b64, payload["pubkey"])
        env_name = f"COMMUNICATOR_PASSPHRASE_{payload['id'].upper()}"
        book.add_user(UserProfile(
            id=payload["id"], display_name=payload.get("name")
            or payload["id"], relation=Relation.FRIEND,
            address=payload.get("address"), port=payload.get("port", 5005),
            network_id=payload.get("network_id"),
            passphrase_env=env_name), replace=True)
        book.save(book_path)
        print(f"Sparowano: {payload['id']} dodany jako znajomy. "
              f"Ustaw sekret pary w środowisku:\n"
              f"export {env_name}={secret}")
        return 0

    if args.import_contacts:
        contacts = parse_contacts_file(args.import_contacts)
        added, skipped = import_contacts(book, contacts, args.source)
        book.save(book_path)
        print(f"Import ({args.source}): dodano {added}, pominięto "
              f"{skipped} (duplikaty/brak nazwy). Wszyscy jako kontakt "
              "bez prawa połączenia, dopóki nie oznaczysz ich jako "
              "znajomych.")
        return 0

    if args.generate_token:
        if not book.self_user.has_owner_permissions:
            raise SystemExit(
                "Token może wygenerować tylko właściciel z uprawnieniami "
                "ROOT_PERMISSION + WRITE_EXTERNAL_STORAGE we własnym systemie.")
        updated, token = generate_auth_token(book.self_user)
        book = dataclass_replace(book, self_user=updated)
        book.save(book_path)
        save_session(updated.id, token)
        print(f"Token logowania dla konta {updated.id} "
              f"(dzierżawa: {TOKEN_LEASE_LIFETIME}, nie wygasa):")
        print(token)
        print("Zapisz go w bezpiecznym miejscu - w książce jest tylko hash. "
              "Sesja automatycznego logowania została zapisana.")
        return 0

    if args.login:
        if verify_auth_token(book.self_user, args.login):
            save_session(book.self_user.id, args.login)
            print(f"Zalogowano jako {book.self_user.display_name} "
                  f"({book.self_user.id}). Automatyczne logowanie włączone "
                  f"(dzierżawa: {TOKEN_LEASE_LIFETIME}).")
            return 0
        raise SystemExit("Błędny token logowania.")

    if args.auto_login:
        user = auto_login(book)
        if user is not None:
            print(f"Automatyczne logowanie: {user.display_name} ({user.id}), "
                  f"uprawnienia: {', '.join(user.permissions) or '-'}, "
                  f"dzierżawa tokenu: {user.token_lease}.")
            return 0
        raise SystemExit(
            "Automatyczne logowanie nieudane: brak ważnego tokenu w "
            "COMMUNICATOR_TOKEN ani zapisanej sesji. "
            "Użyj --generate-token albo --login TOKEN.")

    if args.list_users:
        print_users(book)
        return 0

    if not args.user:
        parser.error("podaj --user ID_ZNAJOMEGO z książki adresowej "
                     "(albo użyj --list-users / --self-test)")

    selection = None
    try:
        selection = book.resolve_selection(args.user)
    except PermissionError as exc:
        raise SystemExit(str(exc)) from exc
    if not selection:
        print("Nikt (noone): brak połączenia z kimkolwiek. "
              "Stan: disabled.")
        return 0
    peer_user = selection[0]

    passphrase = (args.passphrase
                  or os.environ.get("COMMUNICATOR_PASSPHRASE"))
    if not peer_user.passphrase_env and not passphrase:
        passphrase = getpass.getpass(
            f"Hasło wspólne z użytkownikiem {peer_user.id}: ")

    def device(value: str | None):
        if value is None:
            return None
        return int(value) if value.isdigit() else value

    if args.chatbot_provider:
        os.environ["COMMUNICATOR_CHATBOT_PROVIDER"] = \
            args.chatbot_provider
    if args.chatbot_model:
        os.environ["COMMUNICATOR_CHATBOT_MODEL"] = args.chatbot_model
    telemetry = configure_telemetry(
        enabled=True if args.telemetry else None,
        exporter=args.telemetry_exporter,
        endpoint=args.telemetry_endpoint)
    if telemetry.enabled:
        print(f"Telemetria: {telemetry.reason}.")
    redis_signaling = None
    if args.redis_url:
        from redis_signaling import RedisSignaling
        try:
            redis_signaling = RedisSignaling(
                book.self_user.id, redis_url=args.redis_url)
        except ImportError as exc:
            raise SystemExit(
                "Sygnalizacja Redis wymaga pakietu redis: "
                "pip install redis") from exc
        print("Sygnalizacja Redis włączona: presence z TTL i skrzynka "
              "zaproszeń z ACK.")

    try:
        communicator = Communicator(
            address_book=book,
            peer_user_id=peer_user.id,
            peer=args.peer,
            listen_port=args.port,
            passphrase=passphrase,
            config=ChannelConfig(vad_threshold=args.vad_threshold,
                                 codec=args.codec,
                                 voice_delivery=args.voice_delivery),
            input_device=device(args.input_device),
            output_device=device(args.output_device),
            dnd=args.dnd,
            voice_announcement=not args.no_voice_announcement,
            address_book_path=book_path,
            voice_samples_dir=args.voice_samples_dir,
            sample_seconds=args.sample_seconds,
            spam_limit=args.spam_limit,
            spam_window_seconds=args.spam_window_seconds,
            spam_kick_seconds=args.spam_kick_seconds,
            stealth=args.stealth and not args.no_stealth,
            transport=args.transport,
            webrtc_config=WebRtcConfig(
                stun_urls=tuple(
                    u.strip() for u in (args.stun_url or "").split(",")
                    if u.strip()),
                turn_urls=tuple(
                    u.strip() for u in (args.turn_url or "").split(",")
                    if u.strip()),
                turn_username=os.environ.get(
                    "COMMUNICATOR_TURN_USERNAME"),
                turn_credential=os.environ.get(
                    "COMMUNICATOR_TURN_CREDENTIAL"))
            if (args.stun_url or args.turn_url) else None,
            redis_signaling=redis_signaling,
            asr_engine=args.asr_engine or ("vosk" if args.asr else None),
            voice_isolator=args.voice_isolator,
            telemetry=telemetry,
            sender_consent=SenderConsentGate(
                automatic_enabled=args.zgoda_automatyczna),
            tts=args.tts,
            piper_tts=PiperTTS.from_env(
                binary=args.piper_bin, model=args.piper_model,
                backend=args.piper_backend)
            if (args.piper_bin or args.piper_model
                or args.piper_backend) else None,
        )
    except (PermissionError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    if communicator.tts_choice == "piper" \
            and not communicator.piper_tts.available:
        print(f"Piper niedostępny: {communicator.piper_tts.reason}. "
              "Myśli/powiedz pójdą tekstem z TTS systemowym.")
    elif communicator.piper_tts.available:
        print("Piper: model sklonowanego głosu gotowy "
              "(synteza lokalna, offline).")
    if args.user.lower() == USER_ALL:
        # Wszyscy: kolejka pozostałych znajomych po pierwszym.
        communicator.call_queue = [user.id for user in selection[1:]]
        print("Wszyscy (all): dzwonię kolejno do "
              + ", ".join(user.id for user in selection) + ".")
    communicator.run(always_on=args.always_on,
                     auto_call=args.call
                     or args.user.lower() == USER_ALL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
