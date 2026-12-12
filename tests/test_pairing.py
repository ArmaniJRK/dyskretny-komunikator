import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pairing import (derive_pair_secret, generate_keypair,
                     make_pairing_code, parse_pairing_code)


class PairingTests(unittest.TestCase):
    def test_pairing_code_roundtrip_and_shared_secret(self):
        alice_priv, alice_pub = generate_keypair()
        bob_priv, bob_pub = generate_keypair()
        code = make_pairing_code("bakita", "Bakita", "02:00:00:00:00:02",
                                 bob_pub, "192.168.1.24", 5005)
        payload = parse_pairing_code(code)
        self.assertEqual(payload["id"], "bakita")
        self.assertEqual(payload["network_id"], "02:00:00:00:00:02")
        secret_a = derive_pair_secret(alice_priv, payload["pubkey"])
        secret_b = derive_pair_secret(bob_priv, alice_pub)
        self.assertEqual(secret_a, secret_b)
        self.assertEqual(len(secret_a), 64)

    def test_invalid_code_rejected(self):
        with self.assertRaises(ValueError):
            parse_pairing_code("nie-kod")


if __name__ == "__main__":
    unittest.main()
