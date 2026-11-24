import unittest

from tallyroom.report import format_total, report_line


class ReportTests(unittest.TestCase):
    def test_whole_numbers_keep_two_decimals(self):
        self.assertEqual(format_total(10), "10.00")

    def test_half_up_rounding(self):
        self.assertEqual(format_total(2.675), "2.68")
        self.assertEqual(format_total(0.125), "0.13")
        self.assertEqual(format_total(1.005), "1.01")

    def test_report_line(self):
        self.assertEqual(report_line("Rent", 12.5), "Rent: 12.50")


if __name__ == "__main__":
    unittest.main()
