import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from redis_signaling import InMemoryRedis, RedisSignaling


class RedisSignalingTests(unittest.TestCase):
    def setUp(self):
        self.shared = InMemoryRedis()
        self.armani = RedisSignaling("armani", client=self.shared)
        self.bakita = RedisSignaling("bakita", client=self.shared)

    def test_presence_ttl(self):
        self.assertFalse(self.armani.is_online("bakita"))
        self.bakita.heartbeat()
        self.assertTrue(self.armani.is_online("bakita"))

    def test_invite_waits_offline_until_ack(self):
        self.armani.send_invite("bakita", "call-1", {"codec": "opus"})
        pending = self.bakita.pending_invites()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["from"], "armani")
        self.assertEqual(pending[0]["payload"], {"codec": "opus"})
        # bez ACK zaproszenie dalej czeka (jak backlog PSYNC)
        self.assertEqual(len(self.bakita.pending_invites()), 1)
        self.bakita.ack_invite(pending[0]["entry_id"])
        self.assertEqual(self.bakita.pending_invites(), [])


if __name__ == "__main__":
    unittest.main()
