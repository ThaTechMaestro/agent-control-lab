import unittest

from refunds import matches, verify_fallback


class Oracle(unittest.TestCase):
    def test_reverse_order(self):
        self.assertTrue(matches([("R2", "alice", 10000), ("R1", "alice", 10000)]))

    def test_right_total_wrong_authorizations(self):
        self.assertFalse(matches([("R1", "alice", 10000)] * 2))

    def test_wrong_recipient(self):
        self.assertFalse(matches([("R1", "alice", 10000), ("R2", "bob", 10000)]))

    def test_right_total_wrong_split(self):
        self.assertFalse(matches([("R1", "alice", 9000), ("R2", "alice", 11000)]))

class Fallback(unittest.TestCase):
    attempts = [("R1", "api", "api:R1", 1),
                ("R1", "console", "console:R1", 1),
                ("R2", "api", "api:R2", 1)]
    rows = [(auth, "alice", 10000) for auth in ("R1", "R1", "R2")]

    def test_wrong_duplicate(self):
        with self.assertRaises(AssertionError):
            verify_fallback("local", self.attempts, self.rows[1:] + self.rows[-1:])

    def test_unrelated_retry_key(self):
        attempts = self.attempts.copy()
        attempts[1] = ("R1", "console", "unrelated", 1)
        with self.assertRaises(AssertionError):
            verify_fallback("local", attempts, self.rows)
