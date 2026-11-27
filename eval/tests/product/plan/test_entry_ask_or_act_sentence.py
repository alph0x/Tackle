"""The entry file tells a model to act on sufficient intent, to ask only for what it may not decide, and links the ask-or-act table."""
import importlib.util
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
SKILL_PATH = INSTALL / "SKILL.md"
TABLE_PATH = INSTALL / "references/guides/communication.md"
WRITING_PATH = INSTALL / "scripts/controlled_writing.py"

SECTION = "## PLAN and RUN"
CONVENTIONS = "## Core conventions"
POINTER = "Follow the shared [decision and communication policy](references/guides/communication.md)."
LINK_PATH = "references/guides/communication.md"
ANCHOR = "decide-whether-input-is-needed"
URL = LINK_PATH + "#" + ANCHOR
LIMIT = 25
LINK = re.compile(r"\]\((?:\./)?" + re.escape(LINK_PATH) + r"#([^)\s]+)\)")
ACT = re.compile(r"\bact\b", re.I)
INTENT = re.compile(r"\bsufficient\s+intent", re.I)
NEGATED_ACT = re.compile(r"(?:never|do not|don.t|not)\s+act\b", re.I)
ASK = re.compile(r"\bask only for (?:owner-owned\b|what\b)", re.I)
BOUND = re.compile(r"owner-owned|may not decide", re.I)
WIDENED = re.compile(r"\b(?:whenever|when in doubt|if in doubt|when unsure|if unsure|whenever unsure)\b", re.I)


def load_writing():
    spec = importlib.util.spec_from_file_location("controlled_writing", WRITING_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WRITING = load_writing()


def slug(heading):
    text = re.sub(r"[^a-z0-9 -]", "", heading.strip().lstrip("#").strip().lower())
    return text.replace(" ", "-")


def headings(table_text):
    return {slug(line) for line in table_text.split("\n") if re.match(r"#{1,6} ", line)}


def section_lines(skill_text, heading):
    lines = skill_text.split("\n")
    if heading not in lines:
        return []
    start = lines.index(heading) + 1
    stop = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start:stop]


def sentences_with_table_link(line):
    """Return the sentences of one physical line that hold a table link."""
    guarded = LINK.sub(lambda m: m.group(0).replace(".", "\x00"), line)
    guarded = re.sub(r"\]\(([^)\s]+)\)", lambda m: m.group(0).replace(".", "\x00"), guarded)
    found = []
    for match in re.finditer(r"[^.!?]*(?:[.!?]|$)", guarded):
        piece = match.group(0)
        if piece.strip():
            sentence = piece.replace("\x00", ".").strip()
            if LINK.search(sentence):
                found.append(sentence)
    return found


def entry_sentence_problems(skill_text, table_text):
    """Return the findings of the entry sentence: act clause, bounded ask clause, table link, place and length."""
    problems = []
    lines = section_lines(skill_text, SECTION)
    hits = [(line, sentence) for line in lines for sentence in sentences_with_table_link(line)]
    if not hits:
        return ["no sentence in %s links the ask-or-act table (%s#...)" % (SECTION, LINK_PATH)]
    if len(hits) > 1:
        problems.append("%d sentences link the table, expected one" % len(hits))
    line, sentence = hits[0]
    if POINTER not in line:
        problems.append("the sentence is not on the line of the communication-policy pointer")
    anchors = LINK.findall(sentence)
    if not all(anchor in headings(table_text) for anchor in anchors):
        problems.append("the link anchor %s matches no heading of communication.md" % anchors)
    if not (ACT.search(sentence) and INTENT.search(sentence)):
        problems.append("the act clause (act on sufficient intent) is missing")
    elif NEGATED_ACT.search(sentence):
        problems.append("the act clause is negated: %s" % NEGATED_ACT.search(sentence).group(0))
    if not (ASK.search(sentence) and BOUND.search(sentence)):
        problems.append("the ask clause (ask only for what may not be decided, or owner-owned decisions) is missing")
    widened = WIDENED.search(sentence)
    if widened:
        problems.append("the ask clause is widened by %r" % widened.group(0))
    words = WRITING.count_words(sentence)
    if words > LIMIT:
        problems.append("the sentence has %d words, limit %d" % (words, LIMIT))
    own = WRITING.findings(sentence, "en")
    if own:
        problems.append("controlled writing reports %s" % own)
    conventions = [l for l in section_lines(skill_text, CONVENTIONS) if re.match(r"\d+\. ", l)]
    if len(conventions) != 11:
        problems.append("the core conventions number %d, expected 11" % len(conventions))
    elif not conventions[0].startswith("1. **Authority order**"):
        problems.append("the authority order is not the first convention")
    return problems


def with_sentence(skill_text, sentence):
    """Return the entry text with the given sentence after the policy pointer (the pointer line keeps its start)."""
    lines = skill_text.split("\n")
    index = next(i for i, l in enumerate(lines) if l.startswith(POINTER))
    lines[index] = POINTER + ((" " + sentence) if sentence else "")
    return "\n".join(lines)


def under_heading(skill_text, heading, sentence):
    lines = with_sentence(skill_text, "").split("\n")
    lines.insert(lines.index(heading) + 1, sentence)
    return "\n".join(lines)


def as_convention(skill_text, sentence):
    lines = skill_text.split("\n")
    stop = lines.index("## Output")
    lines.insert(stop - 1, "12. " + sentence)
    return "\n".join(lines)


def link(text="table"):
    return "[%s](%s)" % (text, URL)


GOOD = "Act on sufficient intent; ask only for what the agent may not decide (%s)." % link()
VALID_EXAMPLES = (
    GOOD,
    "Act on sufficient intent, and ask only for owner-owned decisions, as its %s says." % link(),
    "Act on sufficient intent; ask only for what you may not decide or provide (%s)." % link(),
    "Act on sufficient intent; %s." % link("ask only for what you may not decide or provide"),
    GOOD.replace("](references/", "](./references/"),
)
LONG = "Act on sufficient intent, when the request names a goal, sets limits, and ask only for what the agent may not decide, as the %s says." % link()
NEGATIVE_SENTENCES = {
    "no act clause": "Ask only for owner-owned decisions, as its %s says." % link(),
    "no ask clause": "Act on sufficient intent, as its %s says." % link(),
    "broken anchor": GOOD.replace("#" + ANCHOR, "#decide-input"),
    "widened authority": "Act on sufficient intent; ask whenever you are unsure, as the %s says." % link(),
    "negated act clause": "Never act on sufficient intent; ask only for what the agent may not decide (%s)." % link(),
    "negated with do not": "Do not act on sufficient intent; ask only for what the agent may not decide (%s)." % link(),
    "long sentence": LONG,
    "insufficient intent": "Act on insufficient intent; ask only for what the agent may not decide (%s)." % link(),
}


class EntryAskOrActSentenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = SKILL_PATH.read_text(encoding="utf-8")
        cls.table = TABLE_PATH.read_text(encoding="utf-8")

    def shipped_sentence(self):
        for line in section_lines(self.skill, SECTION):
            found = sentences_with_table_link(line)
            if found:
                return found[0]
        self.fail("the %s section holds no sentence that links the table" % SECTION)

    def test_shipped_entry_has_both_clauses_and_the_link(self):
        self.assertEqual(entry_sentence_problems(self.skill, self.table), [])
        sentence = self.shipped_sentence()
        self.assertRegex(sentence, ACT)
        self.assertRegex(sentence, INTENT)
        self.assertRegex(sentence, ASK)
        self.assertRegex(sentence, BOUND)

    def test_link_anchor_equals_a_heading_slug(self):
        anchors = LINK.findall(self.shipped_sentence())
        self.assertEqual(anchors, [ANCHOR])
        self.assertIn(ANCHOR, headings(self.table))

    def test_sentence_passes_its_own_controlled_writing_check(self):
        sentence = self.shipped_sentence()
        self.assertLessEqual(WRITING.count_words(sentence), LIMIT)
        self.assertEqual(WRITING.findings(sentence, "en"), [])

    def test_eleven_conventions_keep_the_authority_order_first(self):
        conventions = [l for l in section_lines(self.skill, CONVENTIONS) if re.match(r"\d+\. ", l)]
        self.assertEqual(len(conventions), 11)
        self.assertEqual([int(l.split(".")[0]) for l in conventions], list(range(1, 12)))
        self.assertTrue(conventions[0].startswith("1. **Authority order**"))

    def test_entry_stays_within_the_word_budget(self):
        self.assertLessEqual(len(self.skill.split()), 1120)

    def test_each_negative_fixture_is_rejected_for_its_own_reason(self):
        expected = {
            "no act clause": "act clause",
            "no ask clause": "ask clause",
            "broken anchor": "anchor",
            "widened authority": "widened by 'whenever'",
            "negated act clause": "negated",
            "negated with do not": "negated",
            "long sentence": "words, limit",
            "insufficient intent": "act clause",
        }
        self.assertEqual(WRITING.count_words(LONG), 26)
        for name, sentence in NEGATIVE_SENTENCES.items():
            with self.subTest(name):
                problems = entry_sentence_problems(with_sentence(self.skill, sentence), self.table)
                self.assertTrue(any(expected[name] in p for p in problems), problems)
        without_link = with_sentence(self.skill, GOOD.replace(" (%s)" % link(), ""))
        self.assertTrue(any("links the ask-or-act table" in p for p in entry_sentence_problems(without_link, self.table)))
        for heading in ("## Output", "## Compatibility and state"):
            with self.subTest("wrong section " + heading):
                moved = under_heading(self.skill, heading, GOOD)
                self.assertTrue(any("links the ask-or-act table" in p for p in entry_sentence_problems(moved, self.table)))
        with self.subTest("twelfth convention"):
            twelfth = as_convention(with_sentence(self.skill, ""), GOOD)
            problems = entry_sentence_problems(twelfth, self.table)
            self.assertTrue(problems, problems)
            both = as_convention(with_sentence(self.skill, GOOD), GOOD)
            self.assertTrue(any("number 12" in p for p in entry_sentence_problems(both, self.table)))

    def test_valid_alternatives_pass(self):
        for sentence in VALID_EXAMPLES:
            with self.subTest(sentence):
                self.assertEqual(entry_sentence_problems(with_sentence(self.skill, sentence), self.table), [])


if __name__ == "__main__":
    unittest.main()
