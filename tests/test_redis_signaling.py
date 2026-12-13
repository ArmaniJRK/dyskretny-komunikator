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


class RedisSessionWiringTests(unittest.TestCase):
    """--redis-url podpięty pod sesję: heartbeat, skrzynka, reguła
    tylko-znajomy (obcy ze skrzynki nie dzwoni)."""

    def setUp(self):
        from communicator import Communicator, example_address_book
        self.shared = InMemoryRedis()
        self.signaling = RedisSignaling("armani", client=self.shared)
        self.session = Communicator(
            address_book=example_address_book(), peer_user_id="bakita",
            listen_port=0, passphrase="haslo-testowe",
            redis_signaling=self.signaling)

    def tearDown(self):
        self.session.sock.close()

    def test_heartbeat_marks_presence(self):
        self.session._redis_heartbeat()
        other = RedisSignaling("bakita", client=self.shared)
        self.assertTrue(other.is_online("armani"))

    def test_friend_invite_from_mailbox_rings_and_acks(self):
        from communicator import CallState
        bakita = RedisSignaling("bakita", client=self.shared)
        bakita.send_invite("armani", "call-redis-1")
        self.session._poll_redis_invites()
        self.assertIs(self.session.call.state, CallState.RINGING)
        self.assertEqual(self.signaling.pending_invites(), [])

    def test_stranger_invite_from_mailbox_is_dropped(self):
        from communicator import CallState
        stranger = RedisSignaling("obcy", client=self.shared)
        stranger.send_invite("armani", "call-obcy")
        self.session._poll_redis_invites()
        self.assertIs(self.session.call.state, CallState.IDLE)
        self.assertEqual(self.signaling.pending_invites(), [])

    def test_initiate_call_leaves_invite_in_friend_mailbox(self):
        self.session.initiate_call()
        bakita = RedisSignaling("bakita", client=self.shared)
        pending = bakita.pending_invites()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["from"], "armani")
        self.assertEqual(pending[0]["call_id"],
                         self.session.call.call_id)


if __name__ == "__main__":
    unittest.main()
