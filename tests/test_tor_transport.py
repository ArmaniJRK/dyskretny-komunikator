import socket
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tor_transport import recv_packet, send_packet, socks5_connect


class TorTransportTests(unittest.TestCase):
    def test_framing_roundtrip(self):
        left, right = socket.socketpair()
        send_packet(left, b"pakiet-1")
        send_packet(left, b"x" * 1000)
        self.assertEqual(recv_packet(right), b"pakiet-1")
        self.assertEqual(recv_packet(right), b"x" * 1000)
        left.close(); right.close()

    def test_socks5_handshake_to_onion(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        proxy_port = server.getsockname()[1]
        seen = {}

        def fake_tor():
            conn, _ = server.accept()
            seen["greeting"] = conn.recv(3)
            conn.sendall(b"\x05\x00")
            request = conn.recv(64)
            seen["request"] = request
            conn.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x13\x88")
            send_packet(conn, b"hej-przez-tora")
            conn.close()

        thread = threading.Thread(target=fake_tor)
        thread.start()
        sock = socks5_connect("127.0.0.1", proxy_port,
                              "przyklad.onion", 5005)
        self.assertEqual(recv_packet(sock), b"hej-przez-tora")
        sock.close()
        thread.join(timeout=5)
        server.close()
        self.assertEqual(seen["greeting"], b"\x05\x01\x00")
        self.assertIn(b"przyklad.onion", seen["request"])


if __name__ == "__main__":
    unittest.main()
