import unittest

from billing.invoice import total


class TotalTests(unittest.TestCase):
    def test_sums_the_lines(self):
        self.assertEqual(total([(2, 101), (1, 50)]), 252)

    def test_cash_total_rounds_when_switched_on(self):
        self.assertEqual(total([(1, 253)], 'cash', {'cash-rounding'}), 255)
        self.assertEqual(total([(1, 253)], 'cash', set()), 253)


if __name__ == '__main__':
    unittest.main()
