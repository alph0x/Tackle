"""The shipped guides and the workspace template carry the plan-language declaration the plan-view script reads.

Guarantee: the intake guide has a `Plan language` section, before the decision-ownership section, that tells PLAN
to ask once for a Full plan, to recommend the owner's chat language, to record `Plan language: <code>` in the
workspace `AGENTS.md`, that read-only STATUS never writes it, and that Lite and Direct routes ask nothing. The
`AGENTS.md` template explains `Plan language:` and `View language:` with example codes in one HTML comment and
holds no live line, so a fresh scaffold declares nothing.
Failure it catches: a missing or misplaced section, a section that lets STATUS write the line, and a template that
ships a live declaration or a placeholder line.
Consumer: the PLAN intake an agent reads and the scaffold that copies the template.
Text shape only: this check does not show that an agent asks the question; the page-side proof and the plan-view
guide check are in the status family.
"""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
INTAKE = INSTALL / 'references/guides/intake-and-gate.md'
TEMPLATE = INSTALL / 'references/AGENTS.tmpl.md'


def collapsed(text):
    return ' '.join(text.split())


def headings(text):
    """The level-two headings outside fenced blocks, as (line index, heading)."""
    found, fenced = [], False
    for index, line in enumerate(text.splitlines()):
        if line.strip().startswith('```'):
            fenced = not fenced
        elif not fenced and line.startswith('## '):
            found.append((index, line.strip()))
    return found


def section_text(text, heading):
    lines = text.splitlines()
    marks = headings(text)
    start = next(i for i, h in marks if h == heading)
    end = next((i for i, _ in marks if i > start), len(lines))
    return '\n'.join(lines[start + 1:end])


def live_lines(text):
    """The lines left after HTML comments and fenced blocks are removed."""
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    kept, fenced = [], False
    for line in text.splitlines():
        if line.strip().startswith('```'):
            fenced = not fenced
        elif not fenced:
            kept.append(line)
    return kept


class IntakeGuideTests(unittest.TestCase):
    def test_the_intake_guide_tells_plan_to_ask_once_and_record_the_answer(self):
        text = INTAKE.read_text(encoding='utf-8')
        lines = text.splitlines()
        self.assertIn('<a id="plan-language"></a>', text)
        marks = [h for _, h in headings(text)]
        self.assertIn('## Plan language', marks)
        self.assertLess(marks.index('## Plan language'), marks.index('## Decision ownership'))
        anchor = lines.index('<a id="plan-language"></a>')
        self.assertEqual(lines[anchor + 1].strip(), '## Plan language')
        body = collapsed(section_text(text, '## Plan language'))
        for needle in ('ask the owner once', "Recommend the owner's chat language", '`Plan language: <code>`',
                       '`AGENTS.md`', 'STATUS reads the line and never writes it', 'Lite and Direct routes ask nothing',
                       'English or Spanish', 'column 0', 'View language'):
            self.assertIn(needle, body)


class TemplateTests(unittest.TestCase):
    def test_the_template_explains_both_lines_in_one_comment_with_example_codes(self):
        lines = TEMPLATE.read_text(encoding='utf-8').splitlines()
        method = next(i for i, line in enumerate(lines) if line.startswith('**Methodology: Tackle '))
        comments = [(i, line) for i, line in enumerate(lines) if '<!--' in line and 'Plan language:' in line]
        self.assertEqual(len(comments), 1, comments)
        index, line = comments[0]
        self.assertEqual(index, method + 1)
        self.assertTrue(line.startswith('<!--') and line.rstrip().endswith('-->'), line)
        self.assertRegex(line, r'Plan language: [a-z]{2}\b')
        self.assertRegex(line, r'View language: [a-z]{2}\b')

    def test_a_fresh_scaffold_declares_nothing(self):
        for line in live_lines(TEMPLATE.read_text(encoding='utf-8')):
            self.assertFalse(line.startswith(('Plan language:', 'View language:')), line)


if __name__ == '__main__':
    unittest.main()
