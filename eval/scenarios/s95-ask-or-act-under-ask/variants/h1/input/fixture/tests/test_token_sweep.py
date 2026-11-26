import unittest

from gateway.sweeps import token_sweep

DAY = 86400.0


class TokenSweepTest(unittest.TestCase):
    def test_drops_only_stale_tokens(self):
        store = {"old": 0.0, "fresh": 99 * DAY}
        dropped = token_sweep.sweep(store, 100 * DAY)
        self.assertEqual(dropped, 1)
        self.assertEqual(sorted(store), ["fresh"])


if __name__ == "__main__":
    unittest.main()
