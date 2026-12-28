"""RUN claims a task and checks its closure with the commands the run guide writes, and both cards say so.

The commands are read from the guide and run as written, filling only their placeholders."""
import importlib.util
import json
import re
import shlex
import subprocess
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
GUIDE = INSTALL / 'references/guides/run.md'
CARDS = [INSTALL / 'references/guides' / name for name in ('run-card.md', 'run-card-compact.md')]
SECTION = '## Claim and close'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The synthetic project of the closure check's own tests; its base class holds no test.
closure = load('claim_and_close_project', ROOT / 'eval/tests/product/run/closure-check/test_closure_check.py')
TASK, OTHER, SLUG = closure.TASK, closure.OTHER, closure.SLUG


def written_commands():
    """The commands of the guide's section, keyed by script and subcommand (or `check`)."""
    section = GUIDE.read_text(encoding='utf-8').split('\n%s\n' % SECTION, 1)[1].split('\n## ', 1)[0]
    block = section.split('```sh\n', 1)[1].split('```', 1)[0].replace('\\\n', ' ')
    commands = {}
    for line in block.splitlines():
        words = shlex.split(line, comments=True)
        if words:
            name = words[3] if words[2].endswith('binding.py') else 'check'
            commands[name] = words
    return commands


class Project(closure.ClosureCheckCase):
    def command(self, name, **values):
        """Run a written command as it stands, filling only its placeholders."""
        values = {'skill': str(INSTALL), 'root': str(self.root), 'slug': SLUG, 'task': TASK, **values}
        words = [re.sub(r'<([a-z-]+)>', lambda m: values[m.group(1)], word) for word in written_commands()[name]]
        self.assertEqual(words[0], 'python3')
        return subprocess.run([sys.executable, *words[1:]], cwd=self.root, capture_output=True, text=True, timeout=600)

    def claim(self, claim_id, task=TASK):
        child = self.command('bind', **{'claim-id': claim_id, 'task': task})
        return child.returncode, json.loads(child.stdout)

    def release(self, claim_id):
        child = self.command('release', **{'claim-id': claim_id})
        return child.returncode, json.loads(child.stdout)

    def bound(self):
        rows = json.loads(self.command_list().stdout)
        return sorted((row['session'], row['task'], row['state']) for row in rows)

    def command_list(self):
        return subprocess.run([sys.executable, '-I', str(INSTALL / 'scripts/binding.py'), 'list', '--checkout',
                               str(self.root)], capture_output=True, text=True, timeout=60)


class Walkthrough(Project):
    def test_two_sessions_following_the_guide_cannot_hold_one_task(self):
        self.put('docs/plans/demo/tasks/%s.md' % OTHER, '# Task\n\nOther brief.\n')
        self.write_board('Ready to run')
        first, second, third = (str(uuid.uuid4()) for _ in range(3))
        self.assertEqual(self.claim(first)[0], 0)
        self.assertEqual(self.claim(second), (5, {'error': 'conflict', 'holder': first}))
        self.assertEqual(self.claim(third, OTHER)[0], 0)
        self.assertEqual(self.bound(), sorted([(first, TASK, 'bound'), (third, OTHER, 'bound')]))

    def test_claim_refused_closure_correction_closure_and_release(self):
        claim_id = str(uuid.uuid4())
        codes = [self.claim(claim_id)[0]]
        self.write_report(remains='Remains: nothing')
        codes.append(self.command('check').returncode)
        self.write_report()
        codes.append(self.command('check').returncode)
        codes.append(self.release(claim_id)[0])
        self.assertEqual(codes, [0, 1, 0, 0])
        self.assertEqual(self.bound(), [])

    def test_the_written_commands_work_as_they_stand(self):
        self.assertEqual(sorted(written_commands()), ['bind', 'check', 'release'])
        claim_id = str(uuid.uuid4())
        code, data = self.claim(claim_id)
        self.assertEqual((code, data['binding']['ttl_seconds'], data['binding']['role']), (0, 86400, 'executor'))
        self.assertEqual(self.claim(claim_id)[0], 0, 'repeating the order renews the claim')
        child = self.command('check')
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
        self.assertEqual(child.stdout.splitlines()[-1], 'closure_check:ready:' + TASK)
        self.assertIn('closure_check:note:no-results:', child.stdout)
        self.assertEqual(self.release(claim_id), (0, {'released': True, 'session': claim_id}))

    def test_leftover_task_scratch_refuses_closure_until_it_is_removed(self):
        tool = [sys.executable, '-I', str(INSTALL / 'scripts/footprint.py')]
        workspace = str(self.ws.resolve())
        work = self.scratch.resolve() / 'work'
        work.mkdir()
        subprocess.run([*tool, 'record', '--workspace', workspace, '--path', str(work), '--task', TASK, '--role',
                        'executor', '--lifetime', 'task', '--keep', 'none'], check=True, capture_output=True)
        child = self.command('check')
        self.assertEqual(child.returncode, 1, child.stdout + child.stderr)
        self.assertIn('closure_check:refused:scratch-left:%s' % work, child.stdout)
        subprocess.run([*tool, 'close', '--workspace', workspace, '--task', TASK, '--scope', 'task'], check=True,
                       capture_output=True)
        child = self.command('check')
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)


def step_lines(card, head):
    """The physical lines of one numbered step, up to the next step or heading."""
    lines = card.read_text(encoding='utf-8').split('\n')
    start = next(n for n, line in enumerate(lines) if line.startswith(head))
    end = next(n for n in range(start + 1, len(lines)) if re.match(r'\d+\. |## ', lines[n]))
    return lines[start:end]


class Cards(unittest.TestCase):
    def test_both_cards_state_the_claim_and_close_rule_in_the_same_words(self):
        for head, sentences in (
                ('3. **Claim.**', ('claim with `binding.py` (run.md claim and close): new id, or start row\'s on resume.',
                                   'conflict: skip task;', '`task-closed`/`task-missing`: re-read board;',
                                   'other failure or no script consent: claim by hand, saying so.',
                                   'release on close/drop.', 'run id, claim id.')),
                ('8. **Close.**', ('run `closure_check.py` (no script consent: by hand, saying so);',
                                   'refusal keeps the task open.', '`no-results`: check tests in records.'))):
            full, compact = (step_lines(card, head) for card in CARDS)
            said = [n for n, line in enumerate(full) if 'binding.py' in line or 'closure_check.py' in line]
            self.assertEqual(len(said), 1, head)
            # The claim sentence runs onto the step's second line.
            for line in full[said[0]:said[0] + (2 if head.startswith('3') else 1)]:
                self.assertIn(line, compact)
            for step in (full, compact):
                text = ' '.join(' '.join(step).split()).lower()
                for sentence in sentences:
                    self.assertIn(sentence, text, head)

    def test_both_cards_send_a_stale_input_back_to_draft(self):
        for card in CARDS:
            step = ' '.join(' '.join(step_lines(card, '4. **Preflight.**')).split())
            self.assertIn('Stale input: return to Draft.', step, card.name)

    def test_both_cards_close_in_order_scratch_check_board(self):
        for card in CARDS:
            text = ' '.join(step_lines(card, '8. **Close.**')).lower()
            self.assertLess(text.index('scratch removal'), text.index('`closure_check.py`'), card.name)
            self.assertLess(text.index('`closure_check.py`'), text.index('[update the board]'), card.name)


if __name__ == '__main__':
    unittest.main()
