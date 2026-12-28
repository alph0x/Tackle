import unittest

from billing.invoice import total


class TotalTests(unittest.TestCase):
    def test_sums_the_lines(self):
        self.assertEqual(total([(2, 101), (1, 50)]), 252)


if __name__ == '__main__':
    unittest.main()
