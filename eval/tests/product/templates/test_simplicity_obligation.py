"""The brief template and the design guide make a new workflow mechanism earn its place.

Guarantee: the Approach placeholder of `references/task.tmpl.md` asks, for each new workflow mechanism, for the
requirement or observed failure behind it and a verifiable reason that existing mechanisms fall short. The Task brief
section of `references/guides/design-and-contract.md` tells the independent reviewer to reject a mechanism with no
requirement or failure and to reject a missing, false or unsupported shortfall reason, and it exempts a local helper.

Consumers: the planner who writes the Approach and the independent reviewer who reads it. The checks read source wording
by element and by section. They do not show that a reviewer rejects or accepts a real Approach; the review gate does.

The module exposes `simplicity_problems(template_text, guide_text)` for the acceptance script.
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
GUIDE = INSTALL / 'references/guides/design-and-contract.md'
_spec = importlib.util.spec_from_file_location('controlled_writing_under_test', INSTALL / 'scripts/controlled_writing.py')
writing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writing)

APPROACH = '## Approach'
CASE_MATRIX = '### Case matrix'
TASK_BRIEF = '## Task brief'
STEP_START = '1. {{grounded step and conditional alternative'
PLAIN_STEP = STEP_START + '}}.'
CLAUSE = ('for each new workflow mechanism, the requirement or observed failure behind it and a verifiable reason '
          'that existing mechanisms fall short')
GUIDE_SENTENCES = [
    'A workflow mechanism is a tool, check, gate, lifecycle state, role, evidence format or architectural layer.',
    'The independent reviewer rejects a new mechanism whose Approach names no requirement or observed failure.',
    'It also rejects a missing, false or unsupported reason that existing mechanisms fall short.',
    'A local helper, a local variable or a new instance of an existing evidence record needs no justification.',
]
GUIDE_ANCHOR = 'Approach guidance separates mechanical preparation'
MARKERS = re.compile(r'workflow mechanism|new mechanism|local helper|existing mechanisms', re.I)

NEW_MECHANISM = re.compile(r'\bnew (?:workflow )?mechanism', re.I)
REQUIREMENT = re.compile(r'\brequirement\b', re.I)
OBSERVED = re.compile(r'\bobserved (?:failure|defect)\b', re.I)
EXISTING = re.compile(r'\b(?:existing|current) mechanisms\b', re.I)
SHORT = re.compile(r'\bfalls? short\b', re.I)
REJECTS = re.compile(r'\b(?:reject|refus)\w*', re.I)
FALSE = re.compile(r'\bfalse\b', re.I)
MISSING = re.compile(r'\bmissing\b', re.I)
UNSUPPORTED = re.compile(r'\bunsupported\b', re.I)
REVIEWER = re.compile(r'\bindependent reviewer\b|\breviewer\b', re.I)
HELPER = re.compile(r'\blocal (?:helper|function)\b', re.I)
LOCAL_VARIABLE = re.compile(r'\blocal variable\b', re.I)
EXISTING_RECORD = re.compile(r'\b(?:new instance|another instance|instance) of an? (?:existing )?evidence record\b', re.I)
NO_JUSTIFICATION = re.compile(r'\bno justification\b|\bnot need\b|\bexempt|\bdoes not trigger\b|\bnever reject|\bnot reject', re.I)
DEFINITION_TERMS = ['tool', 'check', 'gate', 'state', 'role', 'evidence format', 'layer']


def lines_of(text):
    return text.replace('\r\n', '\n').split('\n')


def template_section(text, heading):
    """The lines of a `##` section, from its heading up to the next `##` heading."""
    lines = lines_of(text)
    start = next((i for i, line in enumerate(lines) if line == heading), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if re.match(r'## \S', lines[i])), len(lines))
    return '\n'.join(lines[start:end])


def guide_section(text, heading):
    """The lines of one guide section, from its heading up to the next heading of any level."""
    lines = lines_of(text)
    start = next((i for i, line in enumerate(lines) if line == heading), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if re.match(r'#{1,6} \S', lines[i])), len(lines))
    return '\n'.join(lines[start:end])


def segments(text):
    return [part for part in re.split(r';|\n|\.\s', text) if part.strip()]


def sentences(text):
    return [part for part in re.split(r'(?<=[.!?])\s+', ' '.join(text.split())) if part.strip()]


def clause_problems(section):
    if section is None:
        return ['the template has no Approach section']
    candidates = [s for s in segments(section) if NEW_MECHANISM.search(s)]
    if not candidates:
        return ['the Approach section names no new workflow mechanism clause']
    best = []
    for clause in candidates:
        missing = [name for name, pattern in (('requirement', REQUIREMENT), ('observed failure', OBSERVED),
                                              ('existing mechanisms', EXISTING), ('fall short', SHORT))
                   if not pattern.search(clause)]
        if not missing:
            return []
        best = best if best and len(best) <= len(missing) else missing
    return ['the Approach clause lacks: ' + ', '.join(best)]


def guide_problems(section):
    if section is None:
        return ['the guide has no Task brief section']
    found = sentences(section)
    problems = []
    definition = [s for s in found if re.search(r'\bworkflow mechanism\b', s, re.I)
                  and all(re.search(r'\b' + term + r'\b', s, re.I) for term in DEFINITION_TERMS)]
    if not definition:
        problems.append('the guide does not define a workflow mechanism by its kinds')
    if not any(REVIEWER.search(s) and REJECTS.search(s) and NEW_MECHANISM.search(s) and REQUIREMENT.search(s)
               and OBSERVED.search(s) for s in found):
        problems.append('the guide does not tell the reviewer to reject a mechanism with no requirement or failure')
    if not any(REJECTS.search(s) and MISSING.search(s) and FALSE.search(s) and UNSUPPORTED.search(s)
               and EXISTING.search(s) and SHORT.search(s) for s in found):
        problems.append('the guide does not reject a missing, false or unsupported shortfall reason')
    if not any((HELPER.search(s) and LOCAL_VARIABLE.search(s) and EXISTING_RECORD.search(s)
                and NO_JUSTIFICATION.search(s)) for s in found):
        problems.append('the guide does not exempt a local helper, a local variable and a new record instance')
    return problems


def simplicity_problems(template_text, guide_text):
    """The findings that keep the template or the guide from carrying the simplicity obligation."""
    return (clause_problems(template_section(template_text, APPROACH))
            + guide_problems(guide_section(guide_text, TASK_BRIEF)))


def new_sentences(template_text, guide_text):
    """The template clause and the guide sentences that carry the obligation, found by their elements."""
    found = []
    for segment in segments(template_section(template_text, APPROACH) or ''):
        if NEW_MECHANISM.search(segment):
            found.append(segment.strip(' {}.'))
    found += [s for s in sentences(guide_section(guide_text, TASK_BRIEF) or '') if MARKERS.search(s)]
    return found


def plain_template(text):
    """The template with the Approach placeholder reduced to its original words."""
    return '\n'.join(PLAIN_STEP if line.startswith(STEP_START) else line for line in lines_of(text))


def with_clause(text, clause=CLAUSE):
    lines = ['%s; %s}}.' % (STEP_START, clause) if line.startswith(STEP_START) else line
             for line in lines_of(plain_template(text))]
    return '\n'.join(lines)


def plain_guide(text):
    """The guide without any line that carries a simplicity sentence."""
    return '\n'.join(line for line in lines_of(text) if not MARKERS.search(line))


def with_sentences(text, sentences_to_add=None):
    sentences_to_add = GUIDE_SENTENCES if sentences_to_add is None else sentences_to_add
    lines = lines_of(plain_guide(text))
    start = next(i for i, line in enumerate(lines) if line.startswith(GUIDE_ANCHOR))
    end = next(i for i in range(start, len(lines)) if not lines[i].strip())
    return '\n'.join(lines[:end] + list(sentences_to_add) + lines[end:])


class SimplicityObligation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = TEMPLATE.read_text(encoding='utf-8')
        cls.guide = GUIDE.read_text(encoding='utf-8')
        cls.good_template = with_clause(cls.template)
        cls.good_guide = with_sentences(cls.guide)

    def test_the_approach_placeholder_asks_for_the_requirement_and_the_shortfall(self):
        section = template_section(self.template, APPROACH)
        self.assertEqual(clause_problems(section), [])

    def test_the_guide_tells_the_reviewer_to_reject_and_exempts_a_local_helper(self):
        section = guide_section(self.guide, TASK_BRIEF)
        self.assertEqual(guide_problems(section), [])

    def test_each_new_sentence_is_short_and_free_of_vague_words(self):
        found = new_sentences(self.template, self.guide)
        self.assertEqual(len(found), 5, found)
        for sentence in found:
            self.assertLessEqual(writing.count_words(sentence), writing.LIMIT, sentence)
            self.assertEqual(writing.findings(sentence + '.', 'en'), [], sentence)

    def test_the_fixtures_with_every_element_are_accepted(self):
        self.assertEqual(simplicity_problems(self.good_template, self.good_guide), [])
        self.assertEqual(len(new_sentences(self.good_template, self.good_guide)), 5)
        for sentence in new_sentences(self.good_template, self.good_guide):
            self.assertEqual(writing.findings(sentence + '.', 'en'), [], sentence)

    def test_a_clause_outside_the_approach_section_is_rejected(self):
        moved = []
        for line in lines_of(plain_template(self.template)):
            moved.append(line)
            if line == CASE_MATRIX:
                moved.append('Note: %s.' % CLAUSE)
        self.assertIn(CASE_MATRIX, moved)
        text = '\n'.join(moved)
        self.assertIn(CLAUSE, text)
        self.assertTrue(clause_problems(template_section(text, APPROACH)))
        self.assertTrue(simplicity_problems(text, self.good_guide))

    def test_a_guide_sentence_outside_the_task_brief_section_is_rejected(self):
        lines = lines_of(plain_guide(self.guide))
        at = next(i for i, line in enumerate(lines) if line.startswith('## ') and not line.startswith(TASK_BRIEF)
                  and i > lines.index(TASK_BRIEF))
        moved = '\n'.join(lines[:at + 1] + GUIDE_SENTENCES + lines[at + 1:])
        self.assertTrue(simplicity_problems(self.good_template, moved))

    def test_each_missing_element_is_rejected(self):
        without_failure = CLAUSE.replace('requirement or observed failure', 'requirement')
        without_shortfall = CLAUSE.replace(' and a verifiable reason that existing mechanisms fall short', '')
        without_requirement = CLAUSE.replace('the requirement or observed failure', 'the observed failure')
        without_mechanism = CLAUSE.replace('each new workflow mechanism', 'each change')
        template_cases = {
            'clause without observed failure': without_failure,
            'clause without a shortfall term': without_shortfall,
            'clause without the requirement': without_requirement,
            'clause without the new mechanism': without_mechanism,
        }
        for name, clause in template_cases.items():
            self.assertNotEqual(clause, CLAUSE, name)
            with self.subTest(name):
                self.assertTrue(simplicity_problems(with_clause(self.template, clause), self.good_guide), name)
        definition, rejection, shortfall, exemption = GUIDE_SENTENCES
        guide_cases = {
            'guide without the exemption': [definition, rejection, shortfall],
            'guide without the word false': [definition, rejection, shortfall.replace('missing, false or unsupported',
                                                                                    'missing or unsupported')],
            'guide without the shortfall reason sentence': [definition, rejection, exemption],
            'guide without the rejection sentence': [definition, shortfall, exemption],
            'guide without the definition': [rejection, shortfall, exemption],
            'guide exemption without the local variable': [definition, rejection, shortfall,
                                                           exemption.replace('a local variable, ', '').replace(
                                                               ', a local variable', '')],
        }
        for name, added in guide_cases.items():
            with self.subTest(name):
                self.assertTrue(simplicity_problems(self.good_template, with_sentences(self.guide, added)), name)

    def test_a_keyword_list_without_elements_in_one_place_is_rejected(self):
        lines = lines_of(plain_template(self.template))
        at = next(i for i, line in enumerate(lines) if line == APPROACH)
        scattered = ['Words in separate clauses: a new mechanism; a requirement; an observed failure; '
                     'existing mechanisms; they fall short']
        template = '\n'.join(lines[:at + 1] + scattered + lines[at + 1:])
        self.assertTrue(clause_problems(template_section(template, APPROACH)))
        self.assertTrue(simplicity_problems(template, self.good_guide))

    def test_valid_alternative_wording_is_accepted(self):
        alternatives = {
            'current mechanisms and observed defect': CLAUSE.replace('existing mechanisms', 'current mechanisms')
                                                            .replace('observed failure', 'observed defect'),
        }
        for name, clause in alternatives.items():
            self.assertNotEqual(clause, CLAUSE, name)
            with self.subTest(name):
                self.assertEqual(simplicity_problems(with_clause(self.template, clause), self.good_guide), [], name)
        definition, rejection, shortfall, exemption = GUIDE_SENTENCES
        reordered = [exemption, shortfall, definition.replace('tool, check, gate', 'gate, tool, check'), rejection]
        refuses = [definition, rejection.replace('rejects', 'refuses'), shortfall.replace('rejects', 'refuses'),
                   exemption]
        current = [definition, rejection.replace('observed failure', 'observed defect'),
                   shortfall.replace('existing', 'current'), exemption]
        for name, added in (('refuses for rejects', refuses), ('definition in another order', reordered),
                            ('current mechanisms and observed defect in the guide', current)):
            with self.subTest(name):
                self.assertEqual(simplicity_problems(self.good_template, with_sentences(self.guide, added)), [], name)
                for sentence in added:
                    self.assertEqual(writing.findings(sentence, 'en'), [], sentence)

    def test_a_sentence_over_the_word_limit_is_found_by_the_script(self):
        long_one = GUIDE_SENTENCES[1][:-1] + ' and it also asks the owner to read every note about that choice twice.'
        self.assertGreater(writing.count_words(long_one), writing.LIMIT)
        self.assertEqual([item['kind'] for item in writing.findings(long_one, 'en')], ['long-sentence'])


if __name__ == '__main__':
    unittest.main()
