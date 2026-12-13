"""Reguła transport-tor: ruch komunikatora przez sieć Tor.

UDP nie przechodzi przez Tor, dlatego przy `--transport tor` pakiety
idą połączeniem TCP przez lokalny proxy SOCKS5 Tora (domyślnie
127.0.0.1:9050) do adresu .onion znajomego, z prefiksem długości.
Szyfrowanie AES-256-GCM i reguły książki adresowej działają tak samo;
Tor dokłada anonimowość transportu (adres IP stron jest ukryty).
"""

from __future__ import annotations

import socket
import struct

TOR_SOCKS_HOST = "127.0.0.1"
TOR_SOCKS_PORT = 9050
_LENGTH = struct.Struct(">I")


def socks5_connect(proxy_host: str, proxy_port: int,
                   dest_host: str, dest_port: int,
                   timeout: float = 30.0) -> socket.socket:
    """Łączy przez SOCKS5 (Tor) z adresem docelowym, np. .onion."""
    sock = socket.create_connection((proxy_host, proxy_port),
                                    timeout=timeout)
    sock.sendall(b"\x05\x01\x00")  # SOCKS5, 1 metoda: bez autoryzacji
    reply = sock.recv(2)
    if reply != b"\x05\x00":
        sock.close()
        raise ConnectionError("Proxy SOCKS5 odrzuciło połączenie "
                              "(czy Tor działa na 127.0.0.1:9050?).")
    host_bytes = dest_host.encode("idna")
    request = (b"\x05\x01\x00\x03" + bytes([len(host_bytes)]) + host_bytes
               + struct.pack(">H", dest_port))
    sock.sendall(request)
    header = sock.recv(4)
    if len(header) < 4 or header[1] != 0:
        sock.close()
        raise ConnectionError(
            f"Tor nie połączył z {dest_host}:{dest_port} "
            f"(kod SOCKS5: {header[1] if len(header) > 1 else '?'}).")
    atyp = header[3]
    if atyp == 1:
        sock.recv(4 + 2)
    elif atyp == 3:
        length = sock.recv(1)[0]
        sock.recv(length + 2)
    elif atyp == 4:
        sock.recv(16 + 2)
    return sock


def send_packet(sock: socket.socket, packet: bytes) -> None:
    """Ramka transport-tor: 4 bajty długości + pakiet komunikatora."""
    sock.sendall(_LENGTH.pack(len(packet)) + packet)


def recv_packet(sock: socket.socket) -> bytes:
    """Czyta jedną ramkę; pusty wynik oznacza zamknięte połączenie."""
    header = _recv_exactly(sock, _LENGTH.size)
    if not header:
        return b""
    (length,) = _LENGTH.unpack(header)
    return _recv_exactly(sock, length)


def _recv_exactly(sock: socket.socket, count: int) -> bytes:
    chunks = []
    remaining = count
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)
