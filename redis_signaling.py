"""Sygnalizacja przez Redis: obecność (presence) z TTL i skrzynka
zaproszeń na Streamach z potwierdzeniem odbioru (ACK), w duchu PSYNC:
wiadomość czeka, aż odbiorca ją potwierdzi, zamiast ginąć offline.

Serwer Redis widzi tylko metadane sygnalizacji (kto/do kogo/kiedy);
treść rozmowy i audio dalej idą szyfrowane AES-256-GCM poza Redisem
albo jako zaszyfrowany payload. Bez pakietu redis / serwera moduł
działa na lokalnym odpowiedniku w pamięci (jeden proces, do testów).
"""

from __future__ import annotations

import json
import time

PRESENCE_TTL_SECONDS = 30
INVITE_STREAM_MAXLEN = 100


class InMemoryRedis:
    """Minimalny odpowiednik Redisa w pamięci: klucze z TTL i streamy."""

    def __init__(self) -> None:
        self._keys: dict[str, tuple[str, float]] = {}
        self._streams: dict[str, list[tuple[str, dict]]] = {}
        self._counter = 0

    def setex(self, key: str, ttl: int, value: str) -> None:
        self._keys[key] = (value, time.monotonic() + ttl)

    def get(self, key: str) -> str | None:
        item = self._keys.get(key)
        if item is None or item[1] < time.monotonic():
            self._keys.pop(key, None)
            return None
        return item[0]

    def xadd(self, stream: str, fields: dict, maxlen: int = 0) -> str:
        self._counter += 1
        entry_id = f"{int(time.time() * 1000)}-{self._counter}"
        entries = self._streams.setdefault(stream, [])
        entries.append((entry_id, dict(fields)))
        if maxlen and len(entries) > maxlen:
            del entries[:len(entries) - maxlen]
        return entry_id

    def xread(self, stream: str, last_id: str = "0") -> list:
        return [(entry_id, fields)
                for entry_id, fields in self._streams.get(stream, [])
                if entry_id > last_id]

    def xdel(self, stream: str, entry_id: str) -> int:
        entries = self._streams.get(stream, [])
        before = len(entries)
        self._streams[stream] = [e for e in entries if e[0] != entry_id]
        return before - len(self._streams[stream])


class RedisSignaling:
    """Presence + skrzynka zaproszeń dla jednego użytkownika."""

    def __init__(self, user_id: str, client=None,
                 redis_url: str | None = None) -> None:
        self.user_id = user_id
        if client is not None:
            self._redis = client
            self.backend = "custom"
        elif redis_url:
            import redis  # pakiet redis-py
            self._redis = redis.Redis.from_url(
                redis_url, decode_responses=True)
            self.backend = "redis"
        else:
            self._redis = InMemoryRedis()
            self.backend = "memory"

    # -- obecność ---------------------------------------------------------
    def heartbeat(self, ttl: int = PRESENCE_TTL_SECONDS) -> None:
        """Odśwież własną obecność; klucz sam wygaśnie po rozłączeniu."""
        self._redis.setex(f"presence:{self.user_id}", ttl,
                          str(int(time.time())))

    def is_online(self, user_id: str) -> bool:
        return self._redis.get(f"presence:{user_id}") is not None

    # -- skrzynka zaproszeń ----------------------------------------------
    def send_invite(self, to_user: str, call_id: str,
                    payload: dict | None = None) -> str:
        """Wrzuca zaproszenie do skrzynki odbiorcy; czeka tam na ACK,
        także gdy odbiorca jest offline (jak backlog w PSYNC)."""
        message = {"type": "invite", "from": self.user_id,
                   "to": to_user, "call_id": call_id,
                   "payload": json.dumps(payload or {})}
        return self._redis.xadd(f"invite:{to_user}", message,
                                maxlen=INVITE_STREAM_MAXLEN)

    def pending_invites(self, last_id: str = "0") -> list[dict]:
        """Zaproszenia czekające w mojej skrzynce (bez kasowania)."""
        invites = []
        for entry_id, fields in self._redis.xread(
                f"invite:{self.user_id}", last_id):
            invites.append({"entry_id": entry_id, **fields,
                            "payload": json.loads(
                                fields.get("payload", "{}"))})
        return invites

    def ack_invite(self, entry_id: str) -> None:
        """Potwierdzenie odbioru zaproszenia: usuwa je ze skrzynki."""
        self._redis.xdel(f"invite:{self.user_id}", entry_id)
