"""The brief template and the planning guide carry two drafting rules.

Guarantee: the citation comment of `references/task.tmpl.md` tells the drafter to cite a line inside the brief's own
write scope as `path@<base>:NN`, pinned from the first draft. The Step 6.75 readiness bullet on brief commands in
`references/guides/decompose-and-lint.md` ends with the standing gates the write scope triggers, run on a scratch
application of the edit. Both sentences stay short. The reading-budget README logs the chain limit that the edit raised.

Consumers: the planner who drafts a brief and the coordinator who rehearses it. The checks read source wording by
element and by section; they do not show that a planner pins a citation or runs a gate.
"""
import importlib.util
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
TEMPLATE = INSTALL / 'references/task.tmpl.md'
GUIDE = INSTALL / 'references/guides/decompose-and-lint.md'
README = ROOT / 'eval/install/reading-budget/README.md'
CHAIN = ROOT / 'eval/install/reading-budget/load_chain.py'
MAX_WORDS = 25


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


writing = _load('controlled_writing_under_test', INSTALL / 'scripts/controlled_writing.py')
chain = _load('load_chain_under_test', CHAIN)

PLACEHOLDER = 'path/File.ext:NN'
BULLET_START = '- every brief command, extracted by its label'
CLAUSE_START = 'the standing gates'
NEGATION = re.compile(r"\b(do not|don't|never)\b", re.I)
GATE_NEGATION = re.compile(r'\b(never|not|no)\b', re.I)


def citation_comment(text):
    """The comment block that follows the line holding the citation placeholder, through its `-->`."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if PLACEHOLDER in line:
            block = []
            for follow in lines[i + 1:]:
                block.append(follow.strip())
                if '-->' in follow:
                    return ' '.join(block)
            return None
    return None


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=\.)\s+', text.replace('`', '')) if s.strip()]


def pin_sentence_ok(sentence):
    """A sentence that requires a pinned citation of a line inside the brief's own write scope."""
    if "inside the brief's own write scope" not in sentence or 'outside' in sentence:
        return False
    if 'path@<base>:NN' not in sentence or NEGATION.search(sentence):
        return False
    head, found, _ = sentence.partition('from the first draft')
    return bool(found) and not re.search(r'\b(not|until|after)\b|at closure', head)


def pin_rule_ok(text):
    block = citation_comment(text)
    return block is not None and any(pin_sentence_ok(s) for s in sentences(block))


def pin_sentence(text):
    block = citation_comment(text) or ''
    return next((s for s in sentences(block) if 'own write scope' in s), None)


def step_section(text):
    lines = text.splitlines()
    out, inside = [], False
    for line in lines:
        if line.startswith('## Step 6.75'):
            inside = True
            continue
        if inside and line.startswith('## '):
            break
        if inside:
            out.append(line)
    return out


def gate_clause(text):
    """The clause from 'the standing gates' to the closing `;` of the brief-commands bullet, or None."""
    for line in step_section(text):
        if line.startswith(BULLET_START):
            start = line.find(CLAUSE_START)
            end = line.find(';', start)
            return line[start:end] if start >= 0 and end >= 0 else None
    return None


def gate_clause_ok(clause):
    return bool(clause) and all(p in clause for p in (
        'standing gates', 'write scope', 'unit-disposition gate', 'scratch application')) \
        and not GATE_NEGATION.search(clause)


class PinnedCitationRule(unittest.TestCase):
    def test_G1_pin_rule(self):
        self.assertTrue(pin_rule_ok(TEMPLATE.read_text(encoding='utf-8')))

    def test_G1n_negatives(self):
        negatives = {
            'negated verb': "Do not cite a line inside the brief's own write scope as `path@<base>:NN`, "
                            "pinned from the first draft.",
            'outside scope': "Cite a line outside the brief's own write scope as `path@<base>:NN`, "
                             "pinned from the first draft.",
            'late pin': "Cite a line inside the brief's own write scope as `path@<base>:NN`, "
                        "pinned at closure, not from the first draft.",
            'unpinned form': "Cite a line inside the brief's own write scope as `path:NN`, "
                             "pinned from the first draft.",
        }
        for name, sentence in negatives.items():
            with self.subTest(name):
                self.assertFalse(pin_sentence_ok(sentence.replace('`', '')))
                self.assertFalse(pin_rule_ok('x `path/File.ext:NN`\n  <!-- ' + sentence + ' -->\n'))


class StandingGatesClause(unittest.TestCase):
    def setUp(self):
        self.guide = GUIDE.read_text(encoding='utf-8')

    def test_G2_standing_gates(self):
        self.assertTrue(gate_clause_ok(gate_clause(self.guide)))

    def test_G2n_negatives(self):
        good = ('the standing gates its write scope triggers, such as the unit-disposition gate for a '
                'manifest-tracked file, have run on a scratch application of the edit')
        moved = '## Step 6.75 - x\n\n- every brief command, extracted by its label, has run;\n- other; ' + good + ';\n'
        missing = good.replace(' on a scratch application', '')
        never = good.replace('have run', 'never run')
        self.assertIsNone(gate_clause(moved))
        for name, clause in (('missing phrase', missing), ('negated', never)):
            with self.subTest(name):
                self.assertFalse(gate_clause_ok(clause))
        self.assertTrue(gate_clause_ok(good))


class SentenceLength(unittest.TestCase):
    def test_G3_sentence_length(self):
        sentence = pin_sentence(TEMPLATE.read_text(encoding='utf-8'))
        clause = gate_clause(GUIDE.read_text(encoding='utf-8'))
        for name, text in (('pin sentence', sentence), ('gate clause', clause)):
            with self.subTest(name):
                self.assertTrue(text, name + ' is absent')
                self.assertLessEqual(writing.count_words(text), MAX_WORDS)


class LimitsLog(unittest.TestCase):
    def pattern(self, limit):
        return re.compile(r"10\.8 then raises the chain limit to the measured %d\b.*R-PLAN-49.*by the owner's decision"
                          % limit)

    def test_G5_log(self):
        text = README.read_text(encoding='utf-8')
        self.assertTrue(any(self.pattern(chain.CHAIN_LIMIT).search(line) for line in text.splitlines()))

    def test_G5n_negatives(self):
        line = ("  10.8 then raises the chain limit to the measured 5500 and keeps the card limit at 1301 for the "
                "pinned write-scope citation rule (R-PLAN-49), by the owner's decision.")
        self.assertTrue(self.pattern(5500).search(line))
        self.assertFalse(self.pattern(5501).search(line))
        self.assertFalse(self.pattern(5500).search(line.replace('R-PLAN-49', 'R-PLAN-48')))
        self.assertFalse(self.pattern(5500).search(line.replace("by the owner's decision", 'by default')))


if __name__ == '__main__':
    unittest.main()
