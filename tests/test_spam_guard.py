"""Testy antyspamu: to samo słowo 3 razy w 3 minuty = kick."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from communicator import SpamGuard


class SpamGuardTests(unittest.TestCase):
    def test_third_repeat_within_3_minutes_is_spam(self):
        guard = SpamGuard()
        self.assertFalse(guard.feed("jan", "cześć", now=0).is_spam)
        self.assertFalse(guard.feed("jan", "cześć", now=60).is_spam)
        verdict = guard.feed("jan", "CZEŚĆ!", now=179)
        self.assertTrue(verdict.is_spam)
        self.assertEqual(verdict.word, "czesc")
        self.assertEqual(verdict.count, 3)

    def test_repeats_outside_window_do_not_add_up(self):
        guard = SpamGuard()
        guard.feed("jan", "hej", now=0)
        guard.feed("jan", "hej", now=100)
        self.assertFalse(guard.feed("jan", "hej", now=400).is_spam)

    def test_word_repeated_in_one_message_counts(self):
        guard = SpamGuard()
        verdict = guard.feed("jan", "spam spam spam", now=0)
        self.assertTrue(verdict.is_spam)

    def test_users_counted_separately(self):
        guard = SpamGuard()
        guard.feed("jan", "hej", now=0)
        guard.feed("jan", "hej", now=10)
        self.assertFalse(guard.feed("ewa", "hej", now=20).is_spam)

    def test_kick_blocks_and_expires(self):
        guard = SpamGuard()
        guard.kick("jan", now=100)
        self.assertTrue(guard.is_kicked("jan", now=200))
        self.assertAlmostEqual(
            guard.kick_remaining_seconds("jan", now=200), 80.0)
        self.assertFalse(guard.is_kicked("jan", now=281))

    def test_kick_clears_counter(self):
        guard = SpamGuard()
        guard.feed("jan", "hej", now=0)
        guard.feed("jan", "hej", now=10)
        guard.kick("jan", now=20)
        self.assertFalse(guard.feed("jan", "hej", now=300).is_spam)

    def test_limit_zero_disables(self):
        guard = SpamGuard(limit=0)
        self.assertFalse(
            guard.feed("jan", "spam spam spam spam", now=0).is_spam)


if __name__ == "__main__":
    unittest.main()


class WatchedPhraseTests(unittest.TestCase):
    def setUp(self):
        self.guard = SpamGuard()

    def test_watched_phrases_detected(self):
        cases = {
            "dokładnie tak": ["dokładnie"],
            "skurwysyn": ["skurwysyn"],
            "Paweł dzwoni": ["*paweł*"],
            "nie ma pieniędzy": ["*nie ma pieniędzy*"],
            "nie wierzę w to": ["*nie wierzę*"],
            "przypału nie było": ["przypał*"],
            "dziwki": ["*dziwk*"],
        }
        for text, expected in cases.items():
            self.assertEqual(self.guard.watched_phrase_hits(text), expected)

    def test_watched_phrase_repeated_3_times_is_spam(self):
        guard = SpamGuard()
        guard.feed("jan", "nie ma pieniędzy", now=0)
        guard.feed("jan", "nie ma pieniędzy", now=60)
        verdict = guard.feed("jan", "nie ma pieniędzy", now=120)
        self.assertTrue(verdict.is_spam)
