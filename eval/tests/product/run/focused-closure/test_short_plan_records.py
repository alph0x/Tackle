"""A short plan written as the template says passes its checker the first time.

The workspace is built from the three bodies of `references/lite-plan.tmpl.md` and judged by the shipped
`scripts/lint.py`; the attempt records use the field names the template gives.
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
INSTALL = current_root(ROOT)

TEMPLATE = (INSTALL / 'references/lite-plan.tmpl.md').read_text(encoding='utf-8')

CORRECTION = """
### Event cycle-one
Task ID: greeting
Fault: missing-marker
Observed: the output lacked its marker
Repair: added the marker
Check: python3 check.py
Result: exit 1
"""
ESCALATION = """
### Event raise-one
Task ID: greeting
Kind: declared-capability-escalation
Authorization: tasks/greeting.md
Observed: the bound model lacked the capability
Result: exit 0
"""
ABSENCE = """
### Event none-one
Task ID: greeting
Run ID: run-one
Kind: observed-absence
Observed: every check passed on its first validation
"""


def section(name, following):
    body, found, _ = TEMPLATE.split('## %s body\n' % name, 1)[1].partition(following)
    if not found:
        raise ValueError('template delimiter missing: %r' % following)
    return body


def plan():
    body = section('plan.md', '\nDiscovery includes').strip()
    return re.sub(r'\{\{.*?\}\}', 'observed value', body, flags=re.S) + '\n'


def history(records=''):
    head = section('history.md', '\nAppend one short').strip()
    return head + '\n\n## 2026-01-01 kickoff\n\n- Planned.\n\n## 2026-01-01 closure\n\n- Complete.\n' + records


def ledger(attempts='n/a', link='n/a'):
    """A start and a finish; the finish carries the link and, in Source, the unobserved end the template asks for."""
    head = section('resource-usage.md', '\n\nAppend start').strip()
    start = '| run-one | start | greeting | Executor | demo | n/a | n/a | n/a | n/a | running | n/a | n/a | n/a | n/a |'
    finish = ('| run-one | finish | greeting | Executor | demo | n/a | n/a | n/a | n/a | success | %s | n/a | %s '
              '| At=n/a: own termination unobserved |' % (attempts, link))
    return '\n'.join([head, start, finish]) + '\n'


class ShortPlanRecordTests(unittest.TestCase):
    def lint(self, files, *args):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / 'docs/plans/demo'
            for name, text in files.items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(text, encoding='utf-8')
            child = subprocess.run([sys.executable, '-I', str(INSTALL / 'scripts/lint.py'), *args, 'docs/plans/demo'],
                                   cwd=directory, capture_output=True, text=True, timeout=120)
        return child.returncode, child.stdout, child.stderr

    def short_plan(self, record='', attempts='n/a', link='n/a'):
        return {'plan.md': plan(), 'history.md': history(record), 'resource-usage.md': ledger(attempts, link)}

    def test_a_closed_short_plan_passes_every_row(self):
        for record, attempts, link in [('', 'n/a', 'n/a'),
                                       (CORRECTION, '1', 'history.md#cycle-one'),
                                       (ABSENCE, '0', 'history.md#none-one')]:
            with self.subTest(attempts=attempts):
                code, out, err = self.lint(self.short_plan(record, attempts, link))
                self.assertEqual((code, err), (0, ''), out)
                self.assertIn('lint: 21/21 rows silent', out)

    def test_row_16_accepts_an_escalation_of_a_coordinated_plan(self):
        files = self.short_plan(ESCALATION, '1', 'history.md#raise-one')
        files['tasks/greeting.md'] = '# Task greeting\n\n- **Escalation**: declared\n'
        self.assertEqual(self.lint(files, '--row', '16'), (0, '', ''))

    def test_row_16_refuses_a_count_without_its_record(self):
        for attempts, finding in [('0', 'zero Attempts lacks observed absence'),
                                  ('1', 'Attempts lacks task-linked failed correction')]:
            with self.subTest(attempts=attempts):
                code, out, _ = self.lint(self.short_plan('', attempts, 'history.md#log'), '--row', '16')
                self.assertEqual(code, 1)
                self.assertIn(finding, out)

    def test_the_template_says_when_to_write_each_attempts_value(self):
        template = ' '.join(TEMPLATE.split())
        for phrase in ['Attempts is `n/a` unless you link a failed correction, an authorized escalation or an observed absence',
                       'Zero only when you observed that none happened, never for missing history',
                       '`### Event <id>`', '`Task ID:`', '`Fault:`', '`Observed:`', '`Repair:`', '`Check:`',
                       '`Result: exit <n>`', '`Kind: declared-capability-escalation`',
                       '`Authorization: tasks/<brief>.md`', '`Kind: observed-absence`', '`Run ID:`',
                       'put `history.md#<id>` in Verification, so Source stays free for the At limitation',
                       'a short plan records none; upgrade to a Coordinated plan first']:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, template)


if __name__ == '__main__':
    unittest.main()
