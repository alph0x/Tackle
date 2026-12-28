import unittest

from labels.label import render


class RenderTests(unittest.TestCase):
    def test_name_and_units(self):
        product = {'name': 'Rye loaf', 'units': 12, 'allergens': []}
        self.assertEqual(render(product), ['Rye loaf', '12 units'])


if __name__ == '__main__':
    unittest.main()
