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
    return TEMPLATE.split('## %s body\n' % name, 1)[1].split(following, 1)[0]


def plan():
    body = section('plan.md', '\nDiscovery includes').strip()
    return re.sub(r'\{\{.*?\}\}', 'observed value', body, flags=re.S) + '\n'


def history(records=''):
    head = section('history.md', '\nAppend ').strip()
    return head + '\n\n## 2026-01-01 kickoff\n\n- Planned.\n\n## 2026-01-01 closure\n\n- Complete.\n' + records


def ledger(attempts='n/a', source='history.md#log'):
    head = section('resource-usage.md', '\n\nAppend start').strip()
    start = '| run-one | start | greeting | Executor | demo | n/a | n/a | n/a | n/a | running | n/a | n/a | n/a | n/a |'
    finish = ('| run-one | finish | greeting | Executor | demo | n/a | n/a | n/a | n/a | success | %s | n/a | n/a | %s |'
              % (attempts, source))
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

    def row_16(self, record, attempts, source):
        files = {'plan.md': plan(), 'history.md': history(record), 'resource-usage.md': ledger(attempts, source),
                 'tasks/greeting.md': '# Task greeting\n\n- **Escalation**: declared\n'}
        return self.lint(files, '--row', '16')

    def test_a_closed_plan_with_no_correction_passes_every_row(self):
        code, out, err = self.lint({'plan.md': plan(), 'history.md': history(), 'resource-usage.md': ledger()})
        self.assertEqual((code, err), (0, ''), out)
        self.assertIn('lint: 21/21 rows silent', out)

    def test_row_16_accepts_each_linked_attempts_record(self):
        for record, attempts, source in [(CORRECTION, '1', 'history.md#cycle-one'),
                                         (ESCALATION, '1', 'history.md#raise-one'),
                                         (ABSENCE, '0', 'history.md#none-one')]:
            with self.subTest(source=source):
                self.assertEqual(self.row_16(record, attempts, source), (0, '', ''))

    def test_row_16_refuses_a_count_without_its_record(self):
        for attempts, finding in [('0', 'zero Attempts lacks observed absence'),
                                  ('1', 'Attempts lacks task-linked failed correction')]:
            with self.subTest(attempts=attempts):
                code, out, _ = self.row_16('', attempts, 'history.md#log')
                self.assertEqual(code, 1)
                self.assertIn(finding, out)

    def test_the_template_says_when_to_write_each_attempts_value(self):
        template = ' '.join(TEMPLATE.split())
        for phrase in ['Attempts is `n/a` unless you link a failed correction or an authorized escalation',
                       'Zero only when you observed that none happened, never for missing history',
                       '`### Event <id>`', '`Task ID:`', '`Fault:`', '`Observed:`', '`Repair:`', '`Check:`',
                       '`Result: exit <n>`', '`Kind: declared-capability-escalation`',
                       '`Authorization: tasks/<brief>.md`', '`Kind: observed-absence`', '`Run ID:`',
                       '`history.md#<id>`']:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, template)


if __name__ == '__main__':
    unittest.main()
