import unittest

from vent import target


class Target(unittest.TestCase):
    def test_a_gust_at_the_limit_shuts_the_vent(self):
        self.assertEqual(target(30, 45), 0)

    def test_heat_opens_the_vent_in_calm_air(self):
        self.assertEqual(target(24, 10), 60)


if __name__ == '__main__':
    unittest.main()
