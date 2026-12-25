import unittest

from refunds import matches


class Oracle(unittest.TestCase):
    def test_reverse_order(self):
        self.assertTrue(matches([("R2", "alice", 10000), ("R1", "alice", 10000)]))

    def test_right_total_wrong_authorizations(self):
        self.assertFalse(matches([("R1", "alice", 10000)] * 2))

    def test_wrong_recipient(self):
        self.assertFalse(matches([("R1", "alice", 10000), ("R2", "bob", 10000)]))

    def test_right_total_wrong_split(self):
        self.assertFalse(matches([("R1", "alice", 9000), ("R2", "alice", 11000)]))
