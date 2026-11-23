import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
SCRIPT_NAME = os.environ.get('HELDOUT_BLIND_CHECK_SCRIPT') or 'maintaining/heldout_blind_check.py'
SCRIPT = Path(SCRIPT_NAME) if os.path.isabs(SCRIPT_NAME) else ROOT / SCRIPT_NAME
SCHEMA = 'tackle.heldout-reserved.v1'
GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')


def git(repo, *args):
    subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, env=GIT_ENV)


def write(path, text='x\n'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def counts(stdout, entry):
    """Return the per-surface counts printed for one manifest entry, or None."""
    for line in stdout.splitlines():
        words = line.split()
        if len(words) > 1 and words[1] == entry:
            return {key: int(value) for key, value in re.findall(r'(\w+)=(\d+)', line)}
    return None


class HeldoutBlindChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.made = 0

    def make_repo(self, entries=('reserved/s1',), nodes=(), cards=(), tracked=(), untracked=(),
                  gitignore=(), readme=True, wiring='default'):
        """Build a disposable repository; every manifest entry exists on disk as a directory."""
        self.made += 1
        repo = self.base / ('repo%d' % self.made)
        repo.mkdir()
        git(repo, 'init', '-q')
        exclude = repo / '.git' / 'info' / 'exclude'
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text('/graft/\n', encoding='utf-8')
        if gitignore:
            write(repo / '.gitignore', '\n'.join(gitignore) + '\n')
            git(repo, 'add', '--', '.gitignore')
        if readme:
            write(repo / 'README.md')
            git(repo, 'add', '--', 'README.md')
        for entry in entries:
            (repo / entry.rstrip('/')).mkdir(parents=True, exist_ok=True)
        for rel in tracked:
            write(repo / rel)
            git(repo, 'add', '-f', '--', rel)
        for rel in untracked:
            write(repo / rel)
        for rel in cards:
            write(repo / 'graft' / rel)
        wiring_path = repo / 'graft' / '.graph' / 'wiring.json'
        if wiring == 'default':
            write(wiring_path, json.dumps({'nodes': [{'path': p} for p in nodes]}))
        elif wiring is not None:
            write(wiring_path, wiring)
        return repo

    def manifest(self, entries=('reserved/s1',), schema=SCHEMA, raw=None, name='manifest.json'):
        path = self.base / name
        path.write_text(raw if raw is not None else json.dumps({'schema': schema, 'reserved': list(entries)}),
                        encoding='utf-8')
        return path

    def run_check(self, repo, manifest):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--repo', str(repo),
                               '--manifest', str(manifest)],
                              cwd=ROOT, capture_output=True, text=True)

    def assert_exposed(self, result, entry, **expected):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        found = counts(result.stdout, entry)
        self.assertIsNotNone(found, result.stdout)
        for surface, number in expected.items():
            self.assertEqual(found.get(surface), number, (surface, result.stdout))

    def test_planted_index_node_fails(self):
        repo = self.make_repo(nodes=['docs/a.py', 'reserved/s1/a.py'])
        result = self.run_check(repo, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=1, cards=0, tree=0)

    def test_planted_card_fails(self):
        repo = self.make_repo(nodes=['docs/a.py'], cards=['reserved/s1/a.md'])
        result = self.run_check(repo, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=0, cards=1, tree=0)

    def test_planted_tracked_file_fails(self):
        repo = self.make_repo(nodes=['docs/a.py'], tracked=['reserved/s1/a.py'])
        result = self.run_check(repo, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=0, cards=0, tree=1)

    def test_planted_untracked_visible_file_fails(self):
        repo = self.make_repo(nodes=['docs/a.py'], untracked=['reserved/s1/b.txt'])
        result = self.run_check(repo, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=0, cards=0, tree=1)

    def test_set_outside_all_three_passes(self):
        repo = self.make_repo(nodes=['docs/a.py'], gitignore=['reserved/s1/'], untracked=['reserved/s1/held.txt'])
        result = self.run_check(repo, self.manifest())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNone(counts(result.stdout, 'reserved/s1'))

    def test_indexed_development_variant_passes(self):
        repo = self.make_repo(entries=['variants/h1'], nodes=['variants/dev/x.py'],
                              cards=['variants/dev/x.md'], tracked=['variants/dev/x.py'])
        result = self.run_check(repo, self.manifest(['variants/h1']))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_sibling_prefix_passes(self):
        repo = self.make_repo(entries=['variants/h1'], nodes=['variants/h10/x.py'],
                              cards=['variants/h10/x.md'], tracked=['variants/h10/x.py'])
        result = self.run_check(repo, self.manifest(['variants/h1']))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_keyword_free_reserved_name_fails(self):
        entry = 'scenarios/s9/variants/blue'
        path = entry + '/q.py'
        repo = self.make_repo(entries=[entry], nodes=[path], tracked=[path])
        result = self.run_check(repo, self.manifest([entry]))
        self.assert_exposed(result, entry, index=1, tree=1)

    def test_count_only_implementation_fails(self):
        few = self.make_repo(nodes=['a/1.py', 'a/2.py', 'a/3.py', 'reserved/s1/r.py'])
        result = self.run_check(few, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=1)
        many = self.make_repo(nodes=['reserved/s1/1.py', 'reserved/s1/2.py', 'reserved/s1/3.py', 'a/o.py'])
        result = self.run_check(many, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=3)

    def test_trailing_slash_equals_bare_entry(self):
        repo = self.make_repo(nodes=['reserved/s1/a.py'])
        bare = self.run_check(repo, self.manifest(['reserved/s1']))
        slash = self.run_check(repo, self.manifest(['reserved/s1/']))
        self.assert_exposed(bare, 'reserved/s1', index=1)
        self.assert_exposed(slash, 'reserved/s1', index=1)
        self.assertEqual(bare.stdout, slash.stdout)

    def test_invalid_manifest_exits_2(self):
        repo = self.make_repo(nodes=['docs/a.py'])
        (repo / 'real').mkdir()
        (repo / 'link').symlink_to(repo / 'real', target_is_directory=True)
        cases = {
            'missing file': self.base / 'absent.json',
            'invalid json': self.manifest(raw='{not json', name='bad-json.json'),
            'empty reserved': self.manifest([], name='bad-empty.json'),
            'absolute entry': self.manifest([str(repo / 'real')], name='bad-absolute.json'),
            'dotdot entry': self.manifest(['reserved/../x'], name='bad-dotdot.json'),
            'dot entry': self.manifest(['./reserved/s1'], name='bad-dot.json'),
            'symlink entry': self.manifest(['link'], name='bad-link.json'),
            'entry absent on disk': self.manifest(['reserved/none'], name='bad-absent.json'),
            'wrong schema': self.manifest(schema='other.v1', name='bad-schema.json'),
        }
        for label, manifest in cases.items():
            with self.subTest(label):
                result = self.run_check(repo, manifest)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertNotIn('PASS', result.stdout + result.stderr)

    def test_unreadable_or_empty_index_exits_2(self):
        cases = {
            'wiring missing': dict(wiring=None),
            'invalid json': dict(wiring='{not json'),
            'zero nodes': dict(wiring=json.dumps({'nodes': []})),
            'nodes not a list': dict(wiring=json.dumps({'nodes': {'path': 'a'}})),
            'empty git listing': dict(wiring=json.dumps({'nodes': [{'path': 'a.py'}]}), readme=False),
        }
        for label, options in cases.items():
            with self.subTest(label):
                repo = self.make_repo(**options)
                result = self.run_check(repo, self.manifest())
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertNotIn('PASS', result.stdout + result.stderr)

    def test_no_content_or_name_leak(self):
        names = {kind: secrets.token_hex(8) for kind in ('node', 'card', 'file')}
        bodies = {kind: secrets.token_hex(8) for kind in ('card', 'file')}
        repo = self.make_repo(
            nodes=['reserved/s1/%s.py' % names['node']],
            cards=['reserved/s1/%s.md' % names['card']],
            tracked=['reserved/s1/%s.py' % names['file']])
        write(repo / 'graft' / 'reserved' / 's1' / (names['card'] + '.md'), bodies['card'])
        write(repo / 'reserved' / 's1' / (names['file'] + '.py'), bodies['file'])
        result = self.run_check(repo, self.manifest())
        self.assert_exposed(result, 'reserved/s1', index=1, cards=1, tree=1)
        output = result.stdout + result.stderr
        for secret in list(names.values()) + list(bodies.values()):
            self.assertNotIn(secret, output)


if __name__ == '__main__':
    unittest.main()
