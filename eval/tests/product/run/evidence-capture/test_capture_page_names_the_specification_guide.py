"""The capture page sends a compound check to the guide where a specification declares `required_steps`.

Guarantee: the sentence of the capture page about a compound check tells the reader to use a capture specification,
links the full-checks guide, and does not tell the reader to declare `required_steps` for the page's own script, whose
check is four constants and takes no specification. The guide that the link names does hold the declaration.

Failure modes: a sentence that says "declare `required_steps`" on a page about a script without a specification sends
the reader to a feature the script lacks; a sentence without the link leaves the declaration unfound; a sentence without
the word "specification" hides where the declaration lives; a link to a guide that holds no declaration is a dead target.

Consumers: a reader of the capture page and the independent reviewer. These checks read source wording. They cannot show
that a reader finds the guide.

The module exposes `capture_pointer_problems(page_text, guide_text)`, which returns a list of findings.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
PAGE = INSTALL / "references/guides/evidence-capture.md"
GUIDE = INSTALL / "references/guides/full-checks.md"
_spec = importlib.util.spec_from_file_location("controlled_writing_under_test", INSTALL / "scripts/controlled_writing.py")
writing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writing)

MAX_WORDS = 25
TOPIC = "compound check"
LINK = re.compile(r"\]\((?:\./)?full-checks\.md(?:#[^)\s]*)?\)")
SPECIFICATION = re.compile(r"\bspecification\b", re.I)
IMPERATIVE_DECLARATION = re.compile(r"\bdeclare\s+`?required_steps\b", re.I)


def sentences(text):
    return [part for part in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if part]


def pointer_sentences(page_text):
    return [s for s in sentences(page_text) if re.search(r"\b%s\b" % TOPIC, s.lower())]


def capture_pointer_problems(page_text, guide_text):
    problems = []
    found = pointer_sentences(page_text)
    if len(found) != 1:
        problems.append("the page holds %d sentences about a %s, expected 1" % (len(found), TOPIC))
    for sentence in found:
        if not LINK.search(sentence):
            problems.append("the sentence has no link to full-checks.md")
        if not SPECIFICATION.search(sentence):
            problems.append("the sentence does not name a specification")
        if IMPERATIVE_DECLARATION.search(sentence):
            problems.append("the sentence tells the reader to declare required_steps for a script that takes no specification")
        if len(sentence.split()) > MAX_WORDS:
            problems.append("the sentence has %d words, at most %d" % (len(sentence.split()), MAX_WORDS))
        for finding in writing.findings(sentence, "en"):
            problems.append("controlled writing %s: %s" % (finding["kind"], finding["detail"]))
    declares = [s for s in sentences(guide_text)
                if "required_steps" in s and SPECIFICATION.search(s) and re.search(r"\bdeclare", s)]
    if not declares:
        problems.append("full-checks.md holds no sentence where a specification declares required_steps")
    return problems


def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


class CapturePageNamesTheSpecificationGuide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = PAGE.read_text(encoding="utf-8")
        cls.guide = GUIDE.read_text(encoding="utf-8")
        found = pointer_sentences(cls.page)
        cls.sentence = found[0] if len(found) == 1 else ""

    def test_the_shipped_page_points_a_compound_check_at_the_guide(self):
        self.assertEqual(capture_pointer_problems(self.page, self.guide), [])

    def test_the_sentence_is_short_and_passes_controlled_writing(self):
        self.assertNotEqual(self.sentence, "")
        self.assertLessEqual(len(self.sentence.split()), MAX_WORDS)
        self.assertEqual(writing.findings(self.sentence, "en"), [])
        self.assertIsNone(IMPERATIVE_DECLARATION.search(self.sentence), self.sentence)
        self.assertTrue(LINK.search(self.sentence) and SPECIFICATION.search(self.sentence), self.sentence)

    def test_the_old_sentence_that_tells_the_reader_to_declare_steps_is_rejected(self):
        old = "For a compound check, declare `required_steps` as the [full-checks guide](full-checks.md) describes."
        found = capture_pointer_problems(replace_once(self.page, self.sentence, old), self.guide)
        self.assertTrue(any("declare required_steps" in p for p in found), found)
        self.assertTrue(any("does not name a specification" in p for p in found), found)

    def test_a_sentence_without_the_link_is_rejected(self):
        text = "For a compound check, use a capture specification; its `required_steps` live in the full-checks guide."
        found = capture_pointer_problems(replace_once(self.page, self.sentence, text), self.guide)
        self.assertTrue(any("no link to full-checks.md" in p for p in found), found)

    def test_a_sentence_without_the_word_specification_is_rejected(self):
        text = "For a compound check, see the [full-checks guide](full-checks.md) and its `required_steps`."
        found = capture_pointer_problems(replace_once(self.page, self.sentence, text), self.guide)
        self.assertTrue(any("does not name a specification" in p for p in found), found)

    def test_a_guide_without_the_declaration_is_a_dead_target(self):
        guide = self.guide.replace("required_steps", "steps")
        self.assertNotEqual(guide, self.guide)
        found = capture_pointer_problems(self.page, guide)
        self.assertTrue(any("holds no sentence where a specification declares" in p for p in found), found)

    def test_a_sentence_of_twenty_six_words_is_rejected(self):
        text = ("For a compound check, use a capture specification, and read the [full-checks guide](full-checks.md) "
                "to see how that specification declares its `required_steps` for the one checked script.")
        self.assertGreater(len(text.split()), MAX_WORDS)
        found = capture_pointer_problems(replace_once(self.page, self.sentence, text), self.guide)
        self.assertTrue(any("at most 25" in p for p in found), found)

    def test_a_reworded_pointer_is_accepted(self):
        text = ("A compound check uses a capture specification, and the [full-checks guide](full-checks.md) "
                "shows its `required_steps`.")
        self.assertEqual(capture_pointer_problems(replace_once(self.page, self.sentence, text), self.guide), [])


if __name__ == "__main__":
    unittest.main()
