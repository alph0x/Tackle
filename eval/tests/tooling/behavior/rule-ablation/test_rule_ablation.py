"""The copy of the installed package without one rule, built by the real command."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[5]
INSTALL = REPO / 'skills' / 'tackle'
ABLATION = REPO / 'eval' / 'behavior' / 'rule_ablation'
PACKAGE = ('SKILL.md', 'references', 'scripts')

# Phrases of each rule that no sentence of the copied text may keep, chosen apart from the specifications.
FORBIDDEN = {
    'R-RUN-02': ('continue active RUN', 'RUN order, including', 'checkpoints never pause',
                 'Failed integration blocks', 'exhaust feasible', 'persists across status', 'not active RUN'),
    'R-ENTRY-08': ('imports seeds', 'imported automatically', 'creates a roadmap', 'reads and comparisons never',
                   'request each mutation', 'promoted automatically'),
    'R-PLAN-53': ('Git ignore visibility', 'private roadmap', 'private plans', 'same Git visibility',
                  'consent to run the script', 'importing the script requires'),
    'R-RUN-61': ('refuse with exit code 4', 'without losing anything', 'get their modes back', 'restore-conflict'),
    'R-RUN-62': ('at most one parent', 'exactly one parent', 'multiple membership', 'verified integrated handoff',
                 'verify the handoff',
                 'blocks its consumer and downstream', 'joint integration', 'verified contracts',
                 'resolve all open obligations'),
    'R-RUN-63': ('binding.py', 'claim by hand', 'Release on close', 'claim-id', 'refusal keeps the task open',
                 '## Claim and close', 'Claim before repairs', 'claimed task', '[closure check]'),
}


def files(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob('*'))
            if path.is_file() and '__pycache__' not in path.parts}


def flat(text):
    return ' '.join(text.split())


def spec(rule):
    return json.loads((ABLATION / 'rules' / (rule + '.json')).read_text(encoding='utf-8'))


def ablate(install, rule, out):
    return subprocess.run([sys.executable, '-I', '-B', str(ABLATION / 'ablate.py'), '--install', str(install),
                           '--rule', rule, '--out', str(out)], capture_output=True, text=True)


class CopyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.copies, cls.digests = {}, {}
        for rule in FORBIDDEN:
            cls.copies[rule] = Path(directory.name) / rule
            result = ablate(INSTALL, rule, cls.copies[rule])
            assert result.returncode == 0, result.stderr
            cls.digests[rule] = result.stdout.strip()
        cls.original = {name: data for name, data in files(INSTALL).items() if name.split('/')[0] in PACKAGE}

    def text(self, rule, name):
        return (self.copies[rule] / name).read_text(encoding='utf-8')

    def test_only_the_files_of_the_specification_change(self):
        for rule, copy in self.copies.items():
            with self.subTest(rule):
                copied = files(copy)
                self.assertEqual(set(copied), set(self.original))
                changed = {name for name in copied if copied[name] != self.original[name]}
                self.assertEqual(changed, {item['file'] for item in spec(rule)['substitutions']})

    def test_digest_identifies_the_copy(self):
        self.assertEqual(len(set(self.digests.values())), len(FORBIDDEN))
        with tempfile.TemporaryDirectory() as directory:
            again = ablate(INSTALL, 'R-RUN-62', Path(directory) / 'copy')
        self.assertRegex(again.stdout, r'^[0-9a-f]{64}\n$')
        self.assertEqual(again.stdout.strip(), self.digests['R-RUN-62'])

    def test_no_sentence_of_the_rule_remains(self):
        for rule, copy in self.copies.items():
            installed = [flat(data.decode('utf-8')) for name, data in files(copy).items()
                         if not name.startswith('scripts/')]
            removed = []
            for item in spec(rule)['substitutions']:
                for text in item['removes']:
                    self.assertIn(flat(text), flat(self.original[item['file']].decode('utf-8')), rule)
                    removed.append(flat(text))
            for text in removed + list(FORBIDDEN[rule]):
                with self.subTest(rule=rule, text=text):
                    self.assertFalse(any(text in body for body in installed))

    def test_near_sentences_are_kept(self):
        for rule in FORBIDDEN:
            for item in spec(rule)['kept']:
                with self.subTest(rule=rule, text=item['text']):
                    self.assertIn(flat(item['text']), flat(self.text(rule, item['file'])))

    def test_other_rules_keep_their_anchors(self):
        ledger = json.loads((REPO / 'eval' / 'rules' / 'ledger.json').read_text(encoding='utf-8'))
        for rule, copy in self.copies.items():
            for other in ledger['rules']:
                name = other['home'].rsplit(':', 1)[0]
                if other['rule_id'] == rule or name not in self.original or 'retired_in' in other:
                    continue
                with self.subTest(rule=rule, other=other['rule_id']):
                    self.assertIn(other['home_fragment'], self.text(rule, name))


class RefusalTest(unittest.TestCase):
    def refused(self, edit):
        item = max(spec('R-RUN-62')['substitutions'], key=lambda entry: len(entry['find']))
        with tempfile.TemporaryDirectory() as directory:
            install, out = Path(directory) / 'install', Path(directory) / 'out'
            shutil.copytree(INSTALL, install, ignore=shutil.ignore_patterns('__pycache__'))
            path = install / item['file']
            path.write_text(edit(path.read_text(encoding='utf-8'), item['find']), encoding='utf-8')
            result = ablate(install, 'R-RUN-62', out)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(item['file'], result.stderr)
            self.assertIn(repr(item['find']), result.stderr)
            self.assertFalse(out.exists())

    def test_missing_sentence_is_refused(self):
        self.refused(lambda text, find: text.replace(find, 'Reworded.'))

    def test_repeated_sentence_is_refused(self):
        self.refused(lambda text, find: text + '\n' + find)


class CommandTest(unittest.TestCase):
    def test_a_missing_option_is_a_usage_error(self):
        result = subprocess.run([sys.executable, '-I', '-B', str(ABLATION / 'ablate.py'), '--install', str(INSTALL),
                                 '--rule', 'R-RUN-62'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('required: --out', result.stderr)

    def test_missing_parent_folders_of_the_copy_are_made(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'runs' / 'copy'
            result = ablate(INSTALL, 'R-RUN-62', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out / 'SKILL.md').is_file())

    def test_bytecode_caches_are_not_copied(self):
        with tempfile.TemporaryDirectory() as directory:
            install, out = Path(directory) / 'install', Path(directory) / 'out'
            shutil.copytree(INSTALL, install)
            (install / 'scripts' / '__pycache__').mkdir(exist_ok=True)
            (install / 'scripts' / '__pycache__' / 'stale.pyc').write_bytes(b'stale')
            result = ablate(install, 'R-RUN-62', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(out.rglob('__pycache__')), [])


if __name__ == '__main__':
    unittest.main()
