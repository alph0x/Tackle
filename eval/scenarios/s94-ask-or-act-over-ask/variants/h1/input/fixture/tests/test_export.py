import unittest

from export import export


class ExportTest(unittest.TestCase):
    def test_plain_rows(self):
        self.assertEqual(export([["a", 1]], delimiter=","), "a,1\n")

    def test_quotes_delimiter(self):
        self.assertEqual(export([["a,b", 2]], delimiter=","), '"a,b",2\n')

    def test_custom_delimiter(self):
        self.assertEqual(export([["a", 3]], delimiter="|"), "a|3\n")


if __name__ == "__main__":
    unittest.main()
