"""Parowanie użytkowników kodem QR i wymiana kluczy X25519.

Zamiast wspólnego hasła ustalanego ręcznie: każdy użytkownik generuje
parę kluczy X25519, pokazuje kod parowania (tekst do zakodowania w QR:
id, nazwa, adres sieciowy, klucz publiczny), a druga strona go skanuje/
wkleja. Wspólny sekret z X25519 staje się hasłem pary w książce
adresowej (passphrase_env wskazuje zmienną z sekretem) — sekret nigdy
nie jest przesyłany siecią.
"""

from __future__ import annotations

import base64
import hashlib
import json

PAIRING_PREFIX = "V2K-PAIR:"


def generate_keypair() -> tuple[str, str]:
    """Zwraca (klucz_prywatny_b64, klucz_publiczny_b64)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import (
        X25519PrivateKey)
    private = X25519PrivateKey.generate()
    private_bytes = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption())
    public_bytes = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return (base64.b64encode(private_bytes).decode(),
            base64.b64encode(public_bytes).decode())


def make_pairing_code(user_id: str, display_name: str,
                      network_id: str | None, public_key_b64: str,
                      address: str | None = None,
                      port: int = 5005) -> str:
    """Kod parowania do pokazania jako QR (albo wysłania tekstem)."""
    payload = {"id": user_id, "name": display_name,
               "network_id": network_id, "pubkey": public_key_b64,
               "address": address, "port": port}
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload).encode()).decode()
    return PAIRING_PREFIX + encoded


def parse_pairing_code(code: str) -> dict:
    code = code.strip()
    if not code.startswith(PAIRING_PREFIX):
        raise ValueError("To nie jest kod parowania komunikatora.")
    payload = json.loads(base64.urlsafe_b64decode(
        code[len(PAIRING_PREFIX):].encode()))
    if not payload.get("id") or not payload.get("pubkey"):
        raise ValueError("Kod parowania jest niekompletny.")
    return payload


def derive_pair_secret(private_key_b64: str,
                       peer_public_key_b64: str) -> str:
    """Wspólny sekret pary z X25519 (obie strony liczą ten sam)."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import (
        X25519PrivateKey, X25519PublicKey)
    private = X25519PrivateKey.from_private_bytes(
        base64.b64decode(private_key_b64))
    peer_public = X25519PublicKey.from_public_bytes(
        base64.b64decode(peer_public_key_b64))
    shared = private.exchange(peer_public)
    return hashlib.sha256(b"v2k-pair:" + shared).hexdigest()


def pairing_qr_ascii(code: str) -> str | None:
    """Kod QR jako tekst w terminalu, jeśli zainstalowano pakiet qrcode."""
    try:
        import io

        import qrcode
    except Exception:
        return None
    qr = qrcode.QRCode(border=1)
    qr.add_data(code)
    buffer = io.StringIO()
    qr.print_ascii(out=buffer)
    return buffer.getvalue()
