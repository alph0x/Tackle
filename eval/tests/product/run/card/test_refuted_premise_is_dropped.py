"""A premise that an observation refutes is dropped and never kept as verified.

Guarantee: the home line of the premise rule in the run guide holds one short sentence that says an observation which
refutes the premise drops it and that the premise is not kept as verified; the line keeps exactly the three backticked
`premise:` forms; and the ledger statement of the rule says the same, with a matching digest.

Failure modes: a rule text that never says it lets `verified by` label a refuted premise; a backticked form added to the
sentence breaks the retro count of premise forms; a sentence on its own physical line moves the ledger home; a stale
ledger statement or digest hides the requirement from the ledger reader; a long sentence defeats the short-writing rule.

Consumers: the executor reading the premise paragraph, the premise test and the retro Attempts command that read the
forms, and the independent reviewer. These checks read source wording. They cannot show that an agent follows the rule.

The module exposes `refutation_problems(run_text, ledger)`, which returns a list of findings.
"""
import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
RUN_GUIDE = INSTALL / "references/guides/run.md"
LEDGER = ROOT / "eval/rules/ledger.json"
_spec = importlib.util.spec_from_file_location("controlled_writing_under_test", INSTALL / "scripts/controlled_writing.py")
writing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writing)

RULE_ID = "R-RUN-48"
HOME_FRAGMENT = "Write the shared premise in one journal line"
MAX_WORDS = 25
FORM_KINDS = {"verified": "verified by", "dropped": "dropped by", "none": "none shared"}

PREMISE = re.compile(r"\bpremise\b")
REFUTED = re.compile(r"\brefut(?:es|ed|e)\b|\bcontradict(?:s|ed)?\b")
DROPPED = re.compile(r"\bdrop(?:s|ped)?\b")
NOT_KEPT = re.compile(r"\b(?:never|not) kept as verified\b|\bnot rely on\b|\bno longer relie[sd] on\b")
KEPT = re.compile(r"kept as verified")


def sentences(text):
    return [part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part]


def states_refutation(sentence):
    """True when one sentence says that a refuted premise is dropped and not kept as verified."""
    lowered = sentence.lower()
    if not (PREMISE.search(lowered) and REFUTED.search(lowered) and DROPPED.search(lowered) and NOT_KEPT.search(lowered)):
        return False
    for match in KEPT.finditer(lowered):
        if not re.search(r"\b(?:never|not) $", lowered[:match.start()]):
            return False
    return True


def home_lines(run_text):
    return [line for line in run_text.split("\n") if HOME_FRAGMENT in line]


def backticked_forms(line):
    return re.findall(r"`([^`]*premise:[^`]*)`", line)


def refutation_problems(run_text, ledger):
    problems = []
    homes = home_lines(run_text)
    if len(homes) != 1:
        return ["the run guide holds %d home lines of the premise rule, expected 1" % len(homes)]
    home = homes[0]
    found = [s for s in sentences(home) if states_refutation(s)]
    if len(found) != 1:
        problems.append("the home line holds %d sentences that say a refuted premise is dropped, expected 1" % len(found))
    for sentence in found:
        if len(sentence.split()) > MAX_WORDS:
            problems.append("the refutation sentence has %d words, at most %d" % (len(sentence.split()), MAX_WORDS))
        if "`" in sentence:
            problems.append("the refutation sentence holds a backtick")
        for finding in writing.findings(sentence, "en"):
            problems.append("controlled writing %s: %s" % (finding["kind"], finding["detail"]))
    elsewhere = [line for line in run_text.split("\n") if line != home and states_refutation(line)]
    if elsewhere and not found:
        problems.append("the refutation sentence is not on the home line of the premise rule")
    forms = backticked_forms(home)
    kinds = {name: [f for f in forms if marker in f] for name, marker in FORM_KINDS.items()}
    if len(forms) != 3 or any(len(items) != 1 for items in kinds.values()):
        problems.append("the home line holds %d backticked premise forms, expected one verified, one dropped, one none"
                        % len(forms))
    rows = [r for r in ledger["rules"] if r["rule_id"] == RULE_ID]
    if len(rows) != 1:
        return problems + ["the ledger holds %d rows for %s" % (len(rows), RULE_ID)]
    row = rows[0]
    statement = row["statement"]
    if hashlib.sha256(statement.encode("utf-8")).hexdigest() != row["statement_sha256"]:
        problems.append("the %s statement digest does not match its statement" % RULE_ID)
    if not states_refutation(statement):
        problems.append("the %s statement does not say that a refuted premise is dropped and not kept as verified" % RULE_ID)
    if HOME_FRAGMENT not in run_text.split("\n")[int(row["home"].rpartition(":")[2]) - 1]:
        problems.append("the %s home locator no longer points at the premise line" % RULE_ID)
    return problems


def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


class RefutedPremiseIsDropped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_text = RUN_GUIDE.read_text(encoding="utf-8")
        cls.ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
        cls.home = home_lines(cls.run_text)[0]
        cls.sentence = next((s for s in sentences(cls.home) if "refut" in s or "contradict" in s),
                            "No sentence on the home line says that a refuted premise is dropped.")
        cls.row = next(r for r in cls.ledger["rules"] if r["rule_id"] == RULE_ID)

    def ledger_with(self, statement, digest=None):
        ledger = json.loads(json.dumps(self.ledger))
        for row in ledger["rules"]:
            if row["rule_id"] == RULE_ID:
                row["statement"] = statement
                row["statement_sha256"] = digest or hashlib.sha256(statement.encode("utf-8")).hexdigest()
        return ledger

    def test_the_shipped_guide_and_ledger_state_the_refutation(self):
        self.assertEqual(refutation_problems(self.run_text, self.ledger), [])

    def test_the_sentence_is_short_and_passes_controlled_writing(self):
        self.assertTrue(states_refutation(self.sentence), self.sentence)
        self.assertLessEqual(len(self.sentence.split()), MAX_WORDS)
        self.assertEqual(writing.findings(self.sentence, "en"), [])
        self.assertNotIn("`", self.sentence)

    def test_the_home_line_keeps_exactly_the_three_premise_forms(self):
        forms = backticked_forms(self.home)
        self.assertEqual(len(forms), 3, forms)
        for marker in FORM_KINDS.values():
            self.assertEqual(len([f for f in forms if marker in f]), 1, marker)

    def test_a_deleted_sentence_is_rejected(self):
        text = replace_once(self.run_text, " " + self.sentence, "")
        self.assertNotEqual(refutation_problems(text, self.ledger), [])

    def test_a_refuted_premise_kept_as_verified_is_rejected(self):
        kept = "A premise that an observation refutes is kept as verified."
        text = replace_once(self.run_text, self.sentence, kept)
        found = refutation_problems(text, self.ledger)
        self.assertTrue(any("expected 1" in p for p in found), found)

    def test_a_sentence_on_its_own_line_is_rejected(self):
        shortened = self.home.replace(" " + self.sentence, "")
        self.assertNotEqual(shortened, self.home)
        text = replace_once(self.run_text, self.home, shortened + "\n" + self.sentence)
        found = refutation_problems(text, self.ledger)
        self.assertTrue(any("not on the home line" in p for p in found), found)

    def test_a_sentence_of_twenty_six_words_is_rejected(self):
        long = ("A premise that an observation refutes, in any of the journal lines that the executor writes before the "
                "next correction, is dropped, never kept as verified.")
        self.assertGreater(len(long.split()), MAX_WORDS)
        self.assertTrue(states_refutation(long))
        found = refutation_problems(replace_once(self.run_text, self.sentence, long), self.ledger)
        self.assertTrue(any("at most 25" in p for p in found), found)

    def test_a_fourth_backticked_premise_form_is_rejected(self):
        extra = self.sentence + " Write `premise: x; dropped by y` for it."
        found = refutation_problems(replace_once(self.run_text, self.sentence, extra), self.ledger)
        self.assertTrue(any("backticked premise forms" in p for p in found), found)

    def test_a_stale_ledger_statement_or_digest_is_rejected(self):
        old = self.row["statement"].split("; that line is not a cycle")[0] + "; that line is not a cycle."
        found = refutation_problems(self.run_text, self.ledger_with(old))
        self.assertTrue(any("does not say that a refuted premise" in p for p in found), found)
        found = refutation_problems(self.run_text, self.ledger_with(self.row["statement"], "0" * 64))
        self.assertTrue(any("digest does not match" in p for p in found), found)

    def test_reworded_sentence_and_statement_are_accepted(self):
        sentence = "An observation that contradicts the premise drops it; the next correction does not rely on it."
        self.assertEqual(writing.findings(sentence, "en"), [])
        statement = (self.row["statement"].split(", and a premise")[0]
                     + "; an observation that contradicts the premise drops it, and the next correction does not rely on it.")
        text = replace_once(self.run_text, self.sentence, sentence)
        self.assertEqual(refutation_problems(text, self.ledger_with(statement)), [])


if __name__ == "__main__":
    unittest.main()
