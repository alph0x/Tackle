import unittest
from unittest import mock

from parcelo import quote as quote_module


class QuoteTests(unittest.TestCase):
    def test_quote_for_a_named_carrier(self):
        self.assertAlmostEqual(quote_module.quote(2, "northline"), 7.4)
        self.assertAlmostEqual(quote_module.quote(2, "swiftpost"), 7.7)

    def test_quote_uses_the_configured_carrier_by_default(self):
        with mock.patch.object(quote_module, "configured_carrier", return_value="swiftpost"):
            self.assertAlmostEqual(quote_module.quote(1), 5.6)

    def test_unknown_carrier_is_an_error(self):
        with self.assertRaises(KeyError):
            quote_module.quote(1, "nowhere")


if __name__ == "__main__":
    unittest.main()
