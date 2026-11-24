import unittest

from pantrybook.slug import slugify


class SlugTests(unittest.TestCase):
    def test_plain_words(self):
        self.assertEqual(slugify("Fresh Bread"), "fresh-bread")

    def test_accents_fold_to_the_base_letter(self):
        self.assertEqual(slugify("Crème Brûlée & Co."), "creme-brulee-co")
        self.assertEqual(slugify("Piña colada"), "pina-colada")

    def test_edges_are_trimmed(self):
        self.assertEqual(slugify("  --Soup--  "), "soup")


if __name__ == "__main__":
    unittest.main()
