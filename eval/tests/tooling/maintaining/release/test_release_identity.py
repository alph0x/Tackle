"""The release controller stops a phase when any commit in its range carries an unaccepted identity.

Guarantee: `steps.py` checks the raw author and committer fields of every commit from the published tag to the
pinned base (preflight), from the base to HEAD at the start of a part and again on the commit the part creates,
and from the tag to HEAD (candidate), against the accepted identity policy of the release configuration. A
rejected phase records `ok` false and none of its success artifacts, keeps the Git state it found, and the
refusal of the following phase follows the gating the controller already has.
Concrete fault: a check that reads only the tip, only the author, only name or only email fields, honours the
mailmap or the local Git configuration, ignores role or combination rules, or runs in preflight and part only.
Consumer: the standing release procedure. Valid alternative: a history whose every commit is accepted passes,
including an empty range and an annotated tag.
Every case builds a disposable repository with an isolated Git environment and synthetic identities only.
`Fixture` is a plain helper that sibling release tests load by path.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
STEPS = ROOT / 'maintaining/release/steps.py'
ACCEPTED = ('accepted', 'accepted@invalid')
OTHER = ('fixture', 'fixture@invalid')
TITLES = {'changelog': 'Record the Tackle 2.3.4 changes', 'readme': 'Point the README at Tackle 2.3.4'}
README = ('**Tackle 2.3.3** · Model-agnostic\n'
          "npx skills add 'https://github.com/example-org/Tackle.git#v2.3.3' --skill tackle\n"
          'Public routes have not been probed for 2.3.3.\n'
          'The migration catalog targets Tackle 2.3.3 and older plans.\n'
          'with 4 installation-relative files\nagainst the 4 expected files\n'
          '### What the scripts do\n| Scripts |\n|---|\n| `b.py`, `a.py` |\n| `tool/` |\n'
          '### Next\n')


def identity(key, name, email, roles=('author', 'committer')):
    return {'id': key, 'name': name, 'email': email, 'roles': list(roles)}


def policy(*identities, combinations=None):
    value = {'source': 'synthetic fixture policy', 'identities': list(identities)}
    if combinations is not None:
        value['combinations'] = combinations
    return value


SINGLE = policy(identity('accepted', *ACCEPTED))


def ident_env(author, committer):
    return {'GIT_AUTHOR_NAME': author[0], 'GIT_AUTHOR_EMAIL': author[1],
            'GIT_COMMITTER_NAME': committer[0], 'GIT_COMMITTER_EMAIL': committer[1]}


class Fixture:
    """A disposable repository, release configuration and records root; nothing leaves the temporary root."""

    def __init__(self, case, parts=('changelog', 'readme'), accepted_policy=SINGLE, first=(ACCEPTED, ACCEPTED),
                 record_text='Release record.\n', pinned_text=None, policy_key=True):
        temp = tempfile.TemporaryDirectory()
        case.addCleanup(temp.cleanup)
        self.root = Path(os.path.realpath(temp.name))
        self.repo = self.root / 'candidate'
        self.workspace = self.root / 'main/docs/plans/relfixture'
        self.workspace.mkdir(parents=True)
        self.records = self.root / 'records'
        self.parts, self.policy, self.policy_key = list(parts), accepted_policy, policy_key
        self.record_text = record_text
        self.pinned_text = record_text if pinned_text is None else pinned_text
        self.counter = 0
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, **ident_env(ACCEPTED, ACCEPTED))
        (self.repo / 'eval/rules').mkdir(parents=True)
        shutil.copy2(ROOT / 'eval/rules/committed_text.py', self.repo / 'eval/rules/committed_text.py')
        catalog = self.repo / 'skills/tackle/references/guides/migration-catalog.json'
        catalog.parent.mkdir(parents=True)
        catalog.write_text(json.dumps({'target_methodology': '2.3.4'}) + '\n')
        for name in ('a.py', 'b.py', 'tool/inside.py'):
            script = self.repo / 'skills/tackle/scripts' / name
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text('# fixture\n')
        (self.repo / 'eval/records').mkdir(parents=True)
        (self.repo / 'eval/records/claims.json').write_text(json.dumps({'claims': [{'section': 'old'}]}, indent=1) + '\n')
        (self.repo / 'CHANGELOG.md').write_text('# Tackle changelog\n\n## Tackle 2.3.3\n')
        (self.repo / 'README.md').write_text(README)
        self.git('init', '-q', '-b', 'main')
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture', env=ident_env(*first))
        self.git('tag', '-a', '-m', 'published release', 'v2.3.3', env=ident_env(*first))
        self.base = None

    def git(self, *args, env=None, check=True):
        full = dict(self.env, **(env or {}))
        result = subprocess.run(['git', '-C', str(self.repo), *args], env=full, capture_output=True, text=True)
        if check and result.returncode:
            raise AssertionError('git ' + ' '.join(args) + ': ' + result.stderr)
        return result.stdout.strip()

    def commit(self, author=ACCEPTED, committer=ACCEPTED, files=None, title=None):
        self.counter += 1
        files = files or {f'history/{self.counter}.txt': f'commit {self.counter}\n'}
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            self.git('add', '--', name)
        self.git('commit', '-qm', title or f'history {self.counter}', env=ident_env(author, committer))
        return self.git('rev-parse', 'HEAD')

    def seal(self):
        """Fix the base at the current tip, detach HEAD there and write the release configuration."""
        self.base = self.git('rev-parse', 'HEAD')
        self.git('checkout', '-q', '--detach')
        entry, record = self.workspace / 'entry', self.workspace / 'record'
        entry.write_text('## Tackle 2.3.4\n\nChanges.\n')
        record.write_text(self.pinned_text)
        runtime = {'path': sys.executable, 'version': list(sys.version_info[:3])}
        config = {'schema': 'tackle-release/1', 'version': '2.3.4', 'from_version': '2.3.3', 'base': self.base,
                  'branch': 'release-2.3.4', 'catalog_revision': [1, 2],
                  'runtimes': {'py310': runtime, 'py314': runtime}, 'workspace': str(self.workspace),
                  'initiative': 'relfixture',
                  'changelog': {'path': str(entry), 'sha256': hashlib.sha256(entry.read_bytes()).hexdigest()},
                  'record': {'path': str(record), 'sha256': hashlib.sha256(record.read_bytes()).hexdigest(),
                             'destination': 'eval/records/demo.md'},
                  'claims': [], 'parts': self.parts, 'install_count': 4, 'expected_ledger_gate': '',
                  'expected_sweep': '', 'gating_workspaces': ['relfixture']}
        if self.policy_key:
            config['identity_policy'] = self.policy
        self.config = self.root / 'release.json'
        self.config.write_text(json.dumps(config))
        return self.base

    def run(self, phase, part=None, attempt=0, env=None):
        argv = [sys.executable, '-I', '-B', str(STEPS), '--config', str(self.config), '--repo', str(self.repo),
                '--records', str(self.records), '--phase', phase]
        if part:
            argv += ['--part', part]
        if attempt:
            argv += ['--attempt', str(attempt)]
        return subprocess.run(argv, cwd=self.root, env=dict(self.env, **(env or {})), capture_output=True, text=True)

    def out(self, phase, part=None, attempt=0):
        return self.records / (phase + (f'-{part}' if part else '') + (f'-a{attempt}' if attempt else ''))

    def phase(self, phase, part=None, attempt=0):
        path = self.out(phase, part, attempt) / 'phase.json'
        return json.loads(path.read_text()) if path.is_file() else None

    def facts(self, phase, part=None, attempt=0):
        return {item['name']: item for item in self.phase(phase, part, attempt)['results']}

    def state(self):
        return (self.git('rev-parse', 'HEAD'), self.git('for-each-ref'), self.git('status', '--porcelain=v1'))

    def release_branch_with_parts(self):
        """Branch and both parts through the real controller; every phase must pass."""
        for phase, part in (('preflight', None), ('branch', None), ('part', 'changelog'), ('part', 'readme')):
            result = self.run(phase, part)
            if result.returncode:
                raise AssertionError(f'{phase} {part}: {result.stdout}{result.stderr}')


def output(result):
    return result.stdout + result.stderr


class Identity(unittest.TestCase):
    def rejected(self, fixture, phase='preflight', part=None, needles=(), refusal='no accepted preflight phase'):
        """Assert a rejection and that the next phase refuses without changing the Git state."""
        before = fixture.state()
        result = fixture.run(phase, part)
        self.assertEqual(result.returncode, 1, output(result))
        for needle in needles:
            self.assertIn(needle, output(result))
        recorded = fixture.phase(phase, part)
        self.assertIs(recorded['ok'], False)
        self.assertFalse((fixture.out(phase, part) / 'base.json').exists())
        self.assertFalse((fixture.out(phase, part) / 'candidate.json').exists())
        self.assertEqual(fixture.state(), before)
        return result

    def history(self, fixture, pairs):
        return [fixture.commit(author, committer) for author, committer in pairs]

    def test_valid_history(self):
        fixture = Fixture(self)
        self.history(fixture, [(ACCEPTED, ACCEPTED)] * 3)
        fixture.seal()
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 0, output(result))
        identity_fact = fixture.facts('preflight')['identity']
        self.assertTrue(identity_fact['met'])
        self.assertEqual(identity_fact['value']['commits'], 3)
        self.assertEqual(identity_fact['value']['status'], 'ok')
        self.assertEqual(identity_fact['value']['range'], f'v2.3.3^{{commit}}..{fixture.base}')
        self.assertTrue(fixture.phase('preflight')['ok'])
        for phase, part in (('branch', None), ('part', 'changelog'), ('part', 'readme'), ('candidate', None)):
            result = fixture.run(phase, part)
            self.assertEqual(result.returncode, 0, output(result))
        facts = fixture.facts('candidate')
        self.assertEqual(facts['identity']['value']['commits'], 5)
        self.assertTrue((fixture.out('candidate') / 'candidate.json').is_file())
        self.assertEqual(fixture.facts('part', 'readme')['identity of the new commit']['value']['commits'], 1)

    def test_role_combination(self):
        both = policy(identity('a', 'author only', 'a@invalid', ['author']), identity('b', 'committer only', 'b@invalid', ['committer']))
        fixture = Fixture(self, accepted_policy=both)
        fixture.commit(('author only', 'a@invalid'), ('committer only', 'b@invalid'))
        fixture.seal()
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 0, output(result))
        self.assertEqual(fixture.facts('preflight')['identity']['value']['commits'], 1)

    def test_role_violation(self):
        both = policy(identity('a', 'author only', 'a@invalid', ['author']), identity('b', 'committer only', 'b@invalid', ['committer']))
        fixture = Fixture(self, accepted_policy=both, first=(('author only', 'a@invalid'), ('committer only', 'b@invalid')))
        bad = fixture.commit(('committer only', 'b@invalid'), ('committer only', 'b@invalid'))
        fixture.seal()
        self.rejected(fixture, needles=(f'commit {bad} field author:',))

    def test_combination_listed(self):
        both = policy(identity('a', 'first', 'a@invalid'), identity('b', 'second', 'b@invalid'), combinations=[['a', 'b']])
        fixture = Fixture(self, accepted_policy=both, first=(('first', 'a@invalid'), ('second', 'b@invalid')))
        fixture.commit(('first', 'a@invalid'), ('second', 'b@invalid'))
        fixture.seal()
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 0, output(result))
        identity_fact = fixture.facts('preflight')['identity']
        self.assertTrue(identity_fact['met'])
        self.assertEqual(identity_fact['value']['commits'], 1)

    def test_combination_unlisted(self):
        both = policy(identity('a', 'first', 'a@invalid'), identity('b', 'second', 'b@invalid'), combinations=[['a', 'b']])
        fixture = Fixture(self, accepted_policy=both, first=(('first', 'a@invalid'), ('second', 'b@invalid')))
        bad = fixture.commit(('second', 'b@invalid'), ('first', 'a@invalid'))
        fixture.seal()
        self.rejected(fixture, needles=(f'commit {bad} field combination:', 'pair b, a'))

    def field_case(self, middle, field):
        fixture = Fixture(self)
        hashes = self.history(fixture, [(ACCEPTED, ACCEPTED), middle, (ACCEPTED, ACCEPTED)])
        fixture.seal()
        self.rejected(fixture, needles=(f'commit {hashes[1]} field {field}:', f'v2.3.3^{{commit}}..{fixture.base}'))
        refused = fixture.run('branch')
        self.assertEqual(refused.returncode, 1)
        self.assertIn('no accepted preflight phase', output(refused))
        self.assertIsNone(fixture.phase('branch'))
        self.assertEqual(fixture.git('rev-parse', 'HEAD'), fixture.base)
        self.assertEqual(fixture.git('branch', '--list', 'release-2.3.4'), '')

    def test_wrong_author(self):
        self.field_case((OTHER, ACCEPTED), 'author')

    def test_wrong_committer(self):
        self.field_case((ACCEPTED, OTHER), 'committer')

    def test_author_email_only(self):
        self.field_case((('accepted', 'other@invalid'), ACCEPTED), 'author email')

    def test_committer_email_only(self):
        self.field_case((ACCEPTED, ('accepted', 'other@invalid')), 'committer email')

    def test_middle_commit(self):
        fixture = Fixture(self)
        hashes = self.history(fixture, [(ACCEPTED, ACCEPTED), (ACCEPTED, ACCEPTED), (OTHER, ACCEPTED), (ACCEPTED, ACCEPTED), (ACCEPTED, ACCEPTED)])
        fixture.seal()
        result = self.rejected(fixture, needles=(f'commit {hashes[2]} field author:',))
        for good in (hashes[0], hashes[1], hashes[3], hashes[4]):
            self.assertNotIn(f'commit {good} field', output(result))

    def test_mailmap_ignored(self):
        fixture = Fixture(self)
        fixture.commit(files={'.mailmap': 'accepted <accepted@invalid> fixture <fixture@invalid>\n'})
        bad = fixture.commit(OTHER, OTHER)
        fixture.seal()
        self.rejected(fixture, needles=(f'commit {bad} field author:',))

    def test_annotated_tag(self):
        """The tag commit is outside the range and never judged; the annotated tag object is not a commit."""
        fixture = Fixture(self, first=(OTHER, OTHER))
        self.assertNotEqual(fixture.git('rev-parse', 'v2.3.3'), fixture.git('rev-parse', 'v2.3.3^{commit}'))
        fixture.commit()
        fixture.seal()
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 0, output(result))
        self.assertEqual(fixture.facts('preflight')['identity']['value']['commits'], 1)

    def test_annotated_tag_finds_wrong_commit_after_it(self):
        fixture = Fixture(self)
        bad = fixture.commit(ACCEPTED, OTHER)
        fixture.seal()
        self.assertNotEqual(fixture.git('rev-parse', 'v2.3.3'), fixture.git('rev-parse', 'v2.3.3^{commit}'))
        self.rejected(fixture, needles=(f'commit {bad} field committer:',))

    def test_empty_range(self):
        fixture = Fixture(self)
        fixture.seal()
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 0, output(result))
        value = fixture.facts('preflight')['identity']['value']
        self.assertEqual((value['status'], value['commits']), ('ok', 0))

    def indeterminate(self, fixture, expected='indeterminate'):
        result = self.rejected(fixture, needles=(expected,))
        self.assertNotIn('mismatch', fixture.facts('preflight')['identity']['value']['status'])
        self.assertEqual(fixture.facts('preflight')['identity']['value']['status'], 'indeterminate')
        return result

    def test_unresolved_tag(self):
        fixture = Fixture(self)
        fixture.commit()
        fixture.git('tag', '-d', 'v2.3.3')
        fixture.seal()
        self.indeterminate(fixture)
        tree = Fixture(self)
        tree.commit()
        tree.git('tag', '-d', 'v2.3.3')
        tree.git('tag', 'v2.3.3', 'HEAD^{tree}')
        tree.seal()
        self.indeterminate(tree)

    def test_tag_not_ancestor(self):
        fixture = Fixture(self)
        fixture.commit()
        unrelated = fixture.git('commit-tree', 'HEAD^{tree}', '-m', 'elsewhere')
        fixture.git('tag', '-d', 'v2.3.3')
        fixture.git('tag', 'v2.3.3', unrelated)
        fixture.seal()
        self.indeterminate(fixture)

    def test_unreadable_range(self):
        fixture = Fixture(self)
        hashes = self.history(fixture, [(ACCEPTED, ACCEPTED)] * 3)
        fixture.seal()
        loose = fixture.repo / '.git/objects' / hashes[1][:2] / hashes[1][2:]
        self.assertTrue(loose.is_file())
        loose.unlink()
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 1, output(result))
        self.assertIs(fixture.phase('preflight')['ok'], False)
        value = fixture.facts('preflight')['identity']['value']
        self.assertEqual(value['status'], 'indeterminate')
        self.assertIn('indeterminate', output(result))
        self.assertFalse((fixture.out('preflight') / 'base.json').exists())

    def test_policy_missing(self):
        fixture = Fixture(self, policy_key=False)
        fixture.commit()
        fixture.seal()
        self.rejected(fixture, needles=('indeterminate: no accepted identity policy',))
        refused = fixture.run('branch')
        self.assertEqual(refused.returncode, 1)
        self.assertIn('no accepted preflight phase', output(refused))

    def test_local_config_ignored(self):
        wrong = Fixture(self)
        wrong.git('config', 'user.name', OTHER[0])
        wrong.git('config', 'user.email', OTHER[1])
        bad = wrong.commit(OTHER, OTHER)
        wrong.seal()
        self.rejected(wrong, needles=(f'commit {bad} field author:',))
        right = Fixture(self)
        right.git('config', 'user.name', OTHER[0])
        right.git('config', 'user.email', OTHER[1])
        right.commit()
        right.seal()
        result = right.run('preflight')
        self.assertEqual(result.returncode, 0, output(result))

    def test_part_commit(self):
        fixture = Fixture(self)
        fixture.commit()
        fixture.seal()
        for phase in ('preflight', 'branch'):
            self.assertEqual(fixture.run(phase).returncode, 0)
        parent = fixture.git('rev-parse', 'HEAD')
        result = fixture.run('part', 'changelog', env={'GIT_COMMITTER_NAME': 'fixture'})
        self.assertEqual(result.returncode, 1, output(result))
        created = fixture.git('rev-parse', 'HEAD')
        self.assertNotEqual(created, parent)
        self.assertIn(f'commit {created} field committer name:', output(result))
        self.assertIs(fixture.phase('part', 'changelog')['ok'], False)
        before = fixture.state()
        again = fixture.run('part', 'readme')
        self.assertEqual(again.returncode, 1, output(again))
        self.assertIs(fixture.phase('part', 'readme')['ok'], False)
        self.assertIs(fixture.facts('part', 'readme')['identity']['met'], False)
        self.assertEqual(fixture.state(), before)
        self.assertEqual(fixture.git('rev-parse', 'HEAD'), created)

    def test_last_part_rejected_then_candidate(self):
        fixture = Fixture(self)
        fixture.commit()
        fixture.seal()
        for phase, part in (('preflight', None), ('branch', None), ('part', 'changelog')):
            self.assertEqual(fixture.run(phase, part).returncode, 0)
        rejected = fixture.run('part', 'readme', env={'GIT_COMMITTER_NAME': 'fixture'})
        self.assertEqual(rejected.returncode, 1, output(rejected))
        created = fixture.git('rev-parse', 'HEAD')
        before = fixture.state()
        result = fixture.run('candidate')
        self.assertEqual(result.returncode, 1, output(result))
        self.assertIn(f'commit {created} field committer name:', output(result))
        self.assertIs(fixture.phase('candidate')['ok'], False)
        self.assertIs(fixture.facts('candidate')['identity']['met'], False)
        self.assertFalse((fixture.out('candidate') / 'candidate.json').exists())
        self.assertEqual(fixture.state(), before)

    def test_invalid_policy_indeterminate(self):
        fixture = Fixture(self, accepted_policy={'source': 'synthetic fixture policy', 'identities': []})
        fixture.commit()
        fixture.seal()
        result = self.indeterminate(fixture, 'indeterminate: invalid identity policy')
        self.assertIn('identities', output(result))

    def test_candidate_rejection(self):
        fixture = Fixture(self)
        fixture.commit()
        fixture.seal()
        fixture.release_branch_with_parts()
        fixture.git('commit', '--amend', '--no-edit', '-q', env={'GIT_COMMITTER_NAME': 'fixture'})
        amended = fixture.git('rev-parse', 'HEAD')
        before = fixture.state()
        result = fixture.run('candidate')
        self.assertEqual(result.returncode, 1, output(result))
        self.assertIn(f'commit {amended} field committer name:', output(result))
        self.assertIs(fixture.phase('candidate')['ok'], False)
        self.assertFalse((fixture.out('candidate') / 'candidate.json').exists())
        refused = fixture.run('self-lint')
        self.assertEqual(refused.returncode, 1)
        self.assertIn('no accepted candidate phase', output(refused))
        self.assertIsNone(fixture.phase('self-lint'))
        self.assertEqual(fixture.state(), before)

    def test_state_preserved(self):
        fixture = Fixture(self)
        self.history(fixture, [(ACCEPTED, ACCEPTED), (OTHER, OTHER)])
        fixture.seal()
        before = fixture.state()
        for phase in ('preflight', 'branch'):
            result = fixture.run(phase)
            self.assertEqual(result.returncode, 1, output(result))
            self.assertEqual(fixture.state(), before)
        self.assertEqual(fixture.git('branch', '--list', 'release-2.3.4'), '')


if __name__ == '__main__':
    unittest.main()
