import unittest

from billing.plans import get_plan


class PlansTest(unittest.TestCase):
    def test_known_plan(self):
        self.assertEqual(get_plan("free")["included_units"], 1000)

    def test_unknown_plan(self):
        with self.assertRaises(KeyError):
            get_plan("gold")


if __name__ == "__main__":
    unittest.main()
