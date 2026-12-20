import contextlib
import hashlib
import importlib.util
import io
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[5] / 'maintaining/brief_preflight.py'
spec = importlib.util.spec_from_file_location('brief_preflight', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CommandForms(unittest.TestCase):
    def test_unittest_path_refused(self):
        findings = []
        module.commands('`python3 -m unittest path/to/test.py`', findings)
        self.assertEqual(findings[0]['kind'], 'unittest-path-form')

    def test_discovery_accepted(self):
        findings = []
        module.commands('`python3 -m unittest -v discover -s tests`', findings)
        self.assertEqual(findings, [])
        header = '- **Detail**: full\n\n## Required checks\n\n'
        bindings = {
            'cwd': '- **Working directory (cwd)**: `/checkout`',
            'native pass': '- **Native pass condition**: exit 0.',
            'evidence': '- **Evidence destination**: `/records/check`',
        }

        def check(name, omitted=None):
            return ('### Check: ' + name + '\n\nCommand:\n\n```sh\n'
                    + 'python3 -B ' + name + '.py\n```\n'
                    + '\n'.join(value for key, value in bindings.items()
                                if key != omitted) + '\n')

        findings = []
        module.commands(header + check('first') + '\n' + check('second'), findings)
        self.assertEqual(findings, [])
        for missing in bindings:
            with self.subTest(missing=missing):
                findings = []
                module.commands(header + check('first') + '\n'
                                + check('second', missing), findings)
                self.assertEqual(len(findings), 1)
                self.assertIn('second.py', findings[0]['detail'])
                self.assertIn(missing, findings[0]['detail'])
        findings = []
        module.commands(
            header + 'All required mechanical checks use the common working directory '
            '(cwd) `/checkout`.\n'
            'The common native pass condition is exit 0.\n'
            'The declared evidence records root is `/records`.\n\n'
            + check('first', 'cwd').replace(bindings['native pass'] + '\n', '')
            + '\n' + check('second', 'cwd').replace(bindings['native pass'] + '\n', ''),
            findings,
        )
        self.assertEqual(findings, [])

        findings = []
        module.commands(
            header + 'For `python3 check_a.py` only: cwd `/checkout`; '
            'require exit 0; evidence destination `/records/a`.\n\n'
            '```sh\npython3 check_a.py\npython3 check_b.py\n```\n',
            findings,
        )
        self.assertEqual(len(findings), 1)
        self.assertIn('python3 check_b.py', findings[0]['detail'])
        for binding in bindings:
            self.assertIn(binding, findings[0]['detail'])

        for directory in ('Working directory for every command',
                          'Default cwd for every command'):
            for condition in ('Require exit 0.',
                              'Native pass condition: return code 0.',
                              'Native pass condition: command exits successfully.',
                              'Native pass condition: expected exit 2 and the '
                              'diagnostic names the invalid input.'):
                with self.subTest(directory=directory, condition=condition):
                    findings = []
                    module.commands(
                        '- **Detail**: full\n\n## Context\n\n'
                        + directory + ': `/checkout`.\n\n## Check\n\n'
                        + condition + '\nEvidence destination: `/records/a`.\n\n'
                        '```sh\npython3 check_a.py\n```\n',
                        findings,
                    )
                    self.assertEqual(findings, [])

        findings = []
        module.commands(header + '`python3 -I -B check_a.py`\n', findings)
        self.assertEqual(len(findings), 1)
        self.assertIn('python3 -I -B check_a.py', findings[0]['detail'])
        for binding in bindings:
            self.assertIn(binding, findings[0]['detail'])

        for command, label in (
            ('sh smoke.sh', ''),
            ('make check', 'Command: '),
            ("python3.10 -c 'raise SystemExit(0)'", ''),
            ("python -c 'raise SystemExit(0)'", ''),
            ('make verify', 'Check: '),
            ('python3 -I -B check_a.py', 'Required command: '),
            ('python3 -I -B check_b.py', 'Run: '),
        ):
            for omitted in (None, *bindings):
                with self.subTest(command=command, omitted=omitted):
                    findings = []
                    module.commands(
                        '- **Detail**: full\n\n## Required mechanical check\n\n'
                        + '\n'.join(value for key, value in bindings.items()
                                    if key != omitted)
                        + '\n\n' + label + '`' + command + '`\n',
                        findings,
                    )
                    if omitted is None:
                        self.assertEqual(findings, [])
                    else:
                        self.assertEqual(len(findings), 1)
                        self.assertIn(command, findings[0]['detail'])
                        self.assertIn(omitted, findings[0]['detail'])

        findings = []
        module.commands(
            '- **Detail**: full\n\n## Notes\n\n'
            '`source data`\n\n'
            'Use `python3 -I -B for isolated scripts` and `/checkout`.\n',
            findings,
        )
        self.assertEqual(findings, [])

        for directory, valid in (
            ('Working directory (cwd): not supplied.', False),
            ('Working directory (cwd): `/checkout`.', True),
        ):
            with self.subTest(directory=directory):
                findings = []
                module.commands(
                    header + directory + '\nNative pass condition: return code 0.\n'
                    'Evidence destination: `/records/check`.\n\n'
                    '```sh\npython3 check_a.py\n```\n',
                    findings,
                )
                if valid:
                    self.assertEqual(findings, [])
                else:
                    self.assertEqual(len(findings), 1)
                    self.assertIn('python3 check_a.py', findings[0]['detail'])
                    self.assertIn('cwd', findings[0]['detail'])

        for records, valid in (
            ('The common evidence records root is `/records`.', False),
            ('The common evidence records root is `/records` '
             'with alpha and beta records.', True),
            ('The common evidence records root is `/records`; '
             'alpha.py uses a, beta.py uses b.', True),
            ('The common evidence records root is `/records`; '
             '`alpha.py` uses `a`; `beta.py` uses `b`.', True),
            ('The common evidence records root is `/records`; '
             'alpha.py uses a, beta.py uses a.', False),
            ('The common evidence records root is `/records` '
             'with alpha and beta records; '
             'alpha.py uses a, beta.py uses a.', False),
        ):
            with self.subTest(records=records):
                findings = []
                module.commands(
                    '- **Detail**: full\n\n'
                    'Common cwd for every command: `/checkout`.\n'
                    'All required mechanical checks require exit 0.\n'
                    + records + '\n\n## Checks\n\n'
                    '```sh\npython3 alpha.py\npython3 beta.py\n```\n',
                    findings,
                )
                if valid:
                    self.assertEqual(findings, [])
                else:
                    self.assertEqual(len(findings), 2)
                    for command in ('python3 alpha.py', 'python3 beta.py'):
                        self.assertTrue(any(command in finding['detail']
                                            and 'evidence' in finding['detail']
                                            for finding in findings))

        findings = []
        module.commands(
            '- **Detail**: full\n\n## Notes\n\n'
            'Command: `make check`\n',
            findings,
        )
        self.assertEqual(len(findings), 1)
        self.assertIn('make check', findings[0]['detail'])
        for binding in bindings:
            self.assertIn(binding, findings[0]['detail'])

        findings = []
        module.commands(
            '- **Detail**: full\n\n## Required mechanical checks\n\n'
            'For `sh first.sh` only: cwd `/checkout`; require exit 0; '
            'evidence destination `/records/first`.\n\n'
            '`sh first.sh`\n\n`make second`\n',
            findings,
        )
        self.assertEqual(len(findings), 1)
        self.assertIn('make second', findings[0]['detail'])
        for binding in bindings:
            self.assertIn(binding, findings[0]['detail'])

        findings = []
        module.commands(
            header + 'Working directory (cwd): `/checkout`.\n'
            'Require exit 0.\nEvidence destination: `/records/a`.\n\n'
            '`python3 check_a.py`\n',
            findings,
        )
        self.assertEqual(findings, [])

        findings = []
        module.commands(
            header + 'Use `python3 -I -B for isolated scripts` and `/checkout`.\n',
            findings,
        )
        self.assertEqual(findings, [])

        findings = []
        module.commands(
            '- **Detail**: full\n\n'
            'Common cwd for every command: `/checkout`.\n\n## Check\n\n'
            'For `python3 alpha.py` only: require exit 0;\n'
            'evidence destination: `/records/a`.\n\n'
            '```sh\npython3 alpha.py\npython3 beta.py\n```\n',
            findings,
        )
        self.assertEqual(len(findings), 1)
        self.assertIn('python3 beta.py', findings[0]['detail'])
        self.assertIn('native pass', findings[0]['detail'])
        self.assertIn('evidence', findings[0]['detail'])
        self.assertNotIn('cwd', findings[0]['detail'])

        findings = []
        module.commands(
            '- **Detail**: full\n\n'
            'Common cwd for every command: `/checkout`.\n\n## Check\n\n'
            'All required mechanical checks require exit 0;\n'
            'the common evidence records root is `/records` '
            'with alpha and beta records.\n\n'
            '```sh\npython3 alpha.py\npython3 beta.py\n```\n',
            findings,
        )
        self.assertEqual(findings, [])

    def test_multiple_changed_paths_refused(self):
        findings = []
        module.commands('`python3 run.py --changed one two`', findings)
        self.assertEqual(findings[0]['kind'], 'changed-several-paths')

    def test_import_exit_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'module.py'
            for status in (0, 7):
                path.write_text('raise SystemExit(%d)\n' % status)
                with self.assertRaises(ValueError):
                    module.load(path, 'fixture_guard')

    def test_keyboard_interrupt_propagates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'module.py'
            path.write_text('raise KeyboardInterrupt\n')
            with self.assertRaises(KeyboardInterrupt):
                module.load(path, 'fixture_guard')


class PreflightCli(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(os.path.realpath(self.temp.name))
        self.main = self.root / 'main'
        self.tree = self.root / 'tree'
        self.main.mkdir()
        self.tree.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME='fixture', GIT_AUTHOR_EMAIL='fixture@invalid',
                        GIT_COMMITTER_NAME='fixture', GIT_COMMITTER_EMAIL='fixture@invalid')
        self.git(self.tree, 'init', '-q')
        self.workspace = self.main / 'docs/plans/example'
        (self.workspace / 'tasks').mkdir(parents=True)
        self.brief = self.workspace / 'tasks/example.md'
        self.brief.write_text('- **Write scope**: `source.py`\n')
        repo = SCRIPT.parents[1]
        for name in ('eval/check_selection.py', 'eval/rules/committed_text.py'):
            target = self.tree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(repo / name, target)
        guide = self.tree / 'skills/tackle/references/guides/verify.md'
        guide.parent.mkdir(parents=True)
        guide.write_text('<a id="seal-integrity-command"></a>\n\n   ```sh\n   exit 0\n   ```\n')
        manifest = {'version': 1, 'suites': [{'path': 'eval/tests/sample', 'files': ['test_sample.py'],
                    'tests': 1, 'source': 'source.py', 'category': 'tooling', 'purpose': 'fixture'}]}
        mapping = {'version': 1, 'families': ['eval/tests/sample'], 'rules': [
                   {'patterns': ['source.py'], 'families': ['eval/tests/sample'], 'exclude': [], 'reason': 'fixture'}],
                   'test_source_regressions': [], 'global_patterns': [], 'ignored_patterns': []}
        (self.tree / 'eval/suite-manifest.json').write_text(json.dumps(manifest))
        (self.tree / 'eval/check-selection.json').write_text(json.dumps(mapping))
        (self.tree / 'source.py').write_text('value = 1\n')
        self.commit()

    def git(self, repo, *args):
        return subprocess.check_output(['/usr/bin/git', '-C', str(repo), *args], env=self.env, text=True).strip()

    def commit(self):
        self.git(self.tree, 'add', '-A')
        self.git(self.tree, 'commit', '-qm', 'fixture')

    def invoke(self, command, output, **values):
        args = [sys.executable, '-I', '-B', str(SCRIPT), command]
        for key, value in values.items():
            args += ['--' + key.replace('_', '-'), str(value)]
        args += ['--out', str(output)]
        return subprocess.run(args, env=self.env, capture_output=True, text=True)

    def scope(self, name):
        out = self.root / name
        result = self.invoke('scope', out, tree=self.tree, workspace=self.workspace, brief=self.brief)
        return result, out

    def run_script(self, *args, cwd=None):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *args], env=self.env, cwd=cwd,
                              capture_output=True, text=True)

    def assert_refused(self, result, reason, out=None):
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', 'refused: ' + reason + '\n'))
        if out is not None:
            self.assertFalse(out.exists())

    def set_guard(self, body):
        (self.tree / 'eval/rules/committed_text.py').write_text(body)

    def test_scope_and_consumer_detection(self):
        result, out = self.scope('scope')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads((out / 'preflight.json').read_text())
        self.assertEqual(report['consumers'][0]['files'], ['source.py'])
        self.assertEqual(report['consumers'][0]['selection']['families'], ['eval/tests/sample'])
        self.assertEqual(report['consumers'][0]['manifest'], ['eval/tests/sample'])
        self.assertEqual((out / 'seal.stdout').read_text(), '')

    def test_a_family_without_source_is_matched_by_its_path_and_the_scope_run_completes(self):
        manifest_path = self.tree / 'eval/suite-manifest.json'
        manifest = json.loads(manifest_path.read_text())
        manifest['suites'].append({'path': 'eval/tests/legacy', 'files': ['test_legacy.py'], 'tests': 1,
                                   'category': 'tooling', 'purpose': 'fixture without source'})
        manifest_path.write_text(json.dumps(manifest))
        mapping_path = self.tree / 'eval/check-selection.json'
        mapping = json.loads(mapping_path.read_text())
        mapping['families'].append('eval/tests/legacy')
        mapping_path.write_text(json.dumps(mapping))
        (self.tree / 'eval/tests/legacy').mkdir(parents=True)
        (self.tree / 'eval/tests/legacy/test_legacy.py').write_text('import unittest\n')
        self.commit()
        self.brief.write_text('- **Write scope**: `source.py`, `eval/tests/legacy/test_legacy.py`\n')
        result, out = self.scope('no-source')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads((out / 'preflight.json').read_text())
        self.assertEqual([(c['path'], c['manifest']) for c in report['consumers']],
                         [('source.py', ['eval/tests/sample']),
                          ('eval/tests/legacy/test_legacy.py', ['eval/tests/legacy'])])

    def test_a_variant_named_h_without_a_digit_is_never_read(self):
        variants = 'eval/scenarios/demo/variants/'
        hidden = [variants + 'h' + 'idden', variants + 'h%d' % 2]
        visible = variants + 'visible'
        for folder in hidden + [visible]:
            (self.tree / folder).mkdir(parents=True)
            (self.tree / folder / 'reader.py').write_text('source.py\n')
        self.commit()
        result, out = self.scope('reserved-variants')
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        text = (out / 'preflight.json').read_text()
        report = json.loads(text)
        self.assertEqual(report['consumers'][0]['pinned'], [{'path': visible + '/reader.py', 'named': False}])
        self.assertNotIn(variants + 'h', text)

    def test_family_covers_matches_whole_path_segments(self):
        suite = {'path': 'eval/tests/sample', 'source': 'tools/lib/'}
        cases = (('eval/tests/sample/test_a.py', True), ('eval/tests/samples/test_a.py', False),
                 ('eval/tests/', True), ('eval/tests/sam', False), ('tools/lib/', True), ('tools/lib/x.py', True),
                 ('tools/library.py', False), ('tools', True), ('too', False))
        for path, expected in cases:
            self.assertIs(module.family_covers(suite, path), expected, path)
        for sourceless in ({'path': 'eval/tests/legacy'}, {'path': 'eval/tests/legacy', 'source': ''}):
            self.assertIs(module.family_covers(sourceless, 'eval/tests/legacy/test_x.py'), True)
            self.assertIs(module.family_covers(sourceless, 'tools/lib/x.py'), False)

    def test_every_refusal_names_its_reason_and_leaves_no_output(self):
        tree, workspace, brief = str(self.tree), str(self.workspace), str(self.brief)
        for args, missing in ((['scope', '--tree', tree, '--workspace', workspace, '--out', 'unused'], '--brief'),
                              (['worktree', '--repo', tree, '--tree', tree, '--out', 'unused'], '--base'),
                              (['committed', '--tree', tree, '--workspace', workspace, '--out', 'unused'], '--base'),
                              ([], 'subcommand')):
            result = self.run_script(*args, cwd=self.root)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('the following arguments are required: ' + missing, result.stderr)
        out = self.root / 'refused'
        values = {'tree': tree, 'workspace': workspace, 'brief': brief, 'out': str(out)}
        for name in values:
            args = [item for key, value in values.items() for item in ('--' + key, '' if key == name else value)]
            self.assert_refused(self.run_script('scope', *args), 'empty path argument: --' + name, out)
        base = self.git(self.tree, 'rev-parse', 'HEAD')
        result = self.run_script('worktree', '--repo', '', '--tree', tree, '--base', base, '--out', str(out))
        self.assert_refused(result, 'empty path argument: --repo', out)
        existing = self.root / 'existing'
        existing.mkdir()
        self.assert_refused(self.scope('existing')[0], 'output already exists')
        self.assertEqual(list(existing.iterdir()), [])
        result = self.invoke('scope', out, tree=self.tree / '.git', workspace=self.workspace, brief=self.brief)
        self.assert_refused(result, 'tree is not a git work tree', out)
        (self.tree / 'loose.txt').write_text('loose\n')
        self.assert_refused(self.scope('refused')[0], 'scope tree is not clean', out)
        (self.tree / 'loose.txt').unlink()
        other = self.root / 'other'
        other.mkdir()
        result = self.invoke('scope', out, tree=self.tree, workspace=other, brief=self.brief)
        self.assert_refused(result, 'workspace is not a directory under docs/plans', out)
        outside = self.workspace / 'outside.md'
        outside.write_text(self.brief.read_text())
        result = self.invoke('scope', out, tree=self.tree, workspace=self.workspace, brief=outside)
        self.assert_refused(result, 'brief is not under workspace tasks', out)
        original = (self.tree / 'eval/rules/committed_text.py').read_text()
        for body, reason in (('ID_PATTERN = None\n', 'committed text guard has no scanner'),
                             ('def scan_committed_text(tree, base, name):\n    return []\n',
                              'committed text guard has no path pattern')):
            self.set_guard(body)
            self.commit()
            self.assert_refused(self.scope('refused')[0], reason, out)
        self.set_guard(original)
        guide = self.tree / 'skills/tackle/references/guides/verify.md'
        seal = guide.read_text()
        guide.write_text('no seal here\n')
        self.commit()
        self.assert_refused(self.scope('refused')[0], 'seal block not found', out)
        guide.write_text(seal)
        self.commit()
        self.brief.write_text('- **Write scope**: `/`\n')
        self.assert_refused(self.scope('refused')[0], 'invalid repository-relative changed path', out)
        self.brief.write_text('- **Write scope**: `source.py`\n')
        nested = self.root / 'nested/deeper/report'
        result = self.invoke('scope', nested, tree=self.tree, workspace=self.workspace, brief=self.brief)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((nested / 'preflight.json').is_file())
        blob = self.git(self.tree, 'rev-parse', 'HEAD:source.py')
        result = self.invoke('committed', out, tree=self.tree, base=blob, workspace=self.workspace)
        self.assert_refused(result, "Command '%r' returned non-zero exit status 128." % (
            ['git', '-C', tree, 'rev-parse', '--verify', blob + '^{commit}'],), out)
        self.set_guard('import re, shutil, sys\nID_PATTERN = re.compile("$^")\n'
                       'def scan_committed_text(tree, base, name):\n'
                       '    shutil.rmtree(sys.argv[sys.argv.index("--out") + 1])\n'
                       '    raise ValueError("scan failed")\n')
        result = self.invoke('committed', out, tree=self.tree, base=base, workspace=self.workspace)
        self.assert_refused(result, 'scan failed', out)
        self.set_guard('import re\nID_PATTERN = re.compile("$^")\n'
                       'def scan_committed_text(tree, base, name):\n    raise ValueError("scan failed")\n')
        result = self.invoke('committed', out, tree=self.tree, base=base, workspace=self.workspace)
        self.assert_refused(result, 'scan failed', out)

    def test_worktree_findings_name_their_kind_and_tree(self):
        base = self.git(self.tree, 'rev-parse', 'HEAD')
        self.git(self.tree, 'tag', '-a', 'fixture-tag', '-m', 'fixture')
        linked = self.root / 'linked'
        self.git(self.tree, 'worktree', 'add', '--quiet', '--detach', str(linked), base)
        result = self.invoke('worktree', self.root / 'tagged', repo=self.tree, tree=linked, base='fixture-tag')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        other = self.root / 'other'
        other.mkdir()
        self.git(other, 'init', '-q')
        self.git(other, 'commit', '-q', '--allow-empty', '-m', 'other')
        out = self.root / 'unlinked'
        result = self.invoke('worktree', out, repo=self.tree, tree=other, base=base)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'],
                         [{'kind': 'not-linked-worktree', 'detail': str(other)},
                          {'kind': 'head-not-base', 'detail': str(other)}])
        inner = self.tree / 'inner'
        self.git(self.tree, 'worktree', 'add', '--quiet', '--detach', str(inner), base)
        out = self.root / 'inner-report'
        result = self.invoke('worktree', out, repo=self.tree, tree=inner, base=base)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'],
                         [{'kind': 'inside-repository', 'detail': str(inner)}])

    def test_committed_restores_the_index_variable_and_refuses_a_changed_index(self):
        base = self.git(self.tree, 'rev-parse', 'HEAD')
        index = self.tree / self.git(self.tree, 'rev-parse', '--git-path', 'index')
        self.addCleanup(sys.modules.pop, 'preflight_committed_text', None)
        stream = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(stream), \
                contextlib.redirect_stderr(stream):
            for name, preset in (('unset', None), ('preset', str(index))):
                if preset is None:
                    os.environ.pop('GIT_INDEX_FILE', None)
                else:
                    os.environ['GIT_INDEX_FILE'] = preset
                argv = ['brief_preflight.py', 'committed', '--tree', str(self.tree), '--base', base,
                        '--workspace', str(self.workspace), '--out', str(self.root / name)]
                with mock.patch.object(sys, 'argv', argv):
                    self.assertEqual(module.main(), 0, stream.getvalue())
                self.assertEqual(os.environ.get('GIT_INDEX_FILE'), preset)
        (self.tree / 'staged.txt').write_text('staged\n')
        self.set_guard('import os, re, subprocess\nID_PATTERN = re.compile("$^")\n'
                       'def scan_committed_text(tree, base, name):\n'
                       '    env = dict(os.environ)\n'
                       '    env.pop("GIT_INDEX_FILE")\n'
                       '    subprocess.run(["git", "-C", str(tree), "add", "staged.txt"], env=env, check=True)\n'
                       '    return []\n')
        out = self.root / 'changed-index'
        result = self.run_script('committed', '--tree', str(self.tree), '--base', base,
                                 '--workspace', str(self.workspace), '--out', str(out), cwd=self.root)
        self.assert_refused(result, 'real index changed', out)

    def test_scope_report_holds_every_consumer_field_input_and_finding(self):
        (self.tree / 'reader.py').write_text('source.py\nzeta\n')
        (self.tree / 'source.py2.py').write_text('value = 2\n')
        (self.tree / 'zeta').mkdir()
        (self.tree / 'zeta/a.py').write_text('value = 3\n')
        held = 'held' + 'out'
        (self.tree / 'docs' / held).mkdir(parents=True)
        (self.tree / 'docs' / held / 'reader.py').write_text('source.py\n')
        self.commit()
        other = self.workspace / 'tasks/other.md'
        other.write_text('other\n')
        contract = self.workspace / 'design-contract.md'
        contract.write_text('contract\n')
        self.brief.write_text('- **Write scope**: `source.py`, `zeta/`, `fresh/`, `myexample.py`, `examples.py`, '
                              '`test_data.json`\n')
        out = self.root / 'report'
        result = self.run_script('scope', '--tree', 'tree', '--workspace', 'main/docs/plans/example',
                                 '--brief', 'main/docs/plans/example/tasks/example.md', '--out', 'report',
                                 cwd=self.root)
        self.assertEqual(result.returncode, 1, result.stderr)
        text = (out / 'preflight.json').read_text()
        report = json.loads(text)
        self.assertEqual(text, json.dumps(report, indent=2) + '\n')
        self.assertEqual(sorted(report), ['consumers', 'exit', 'findings', 'inputs', 'subcommand'])
        self.assertEqual((report['subcommand'], report['exit']), ('scope', 1))
        self.assertEqual(report['inputs'], {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                                            for path in (self.brief, other, contract)})
        self.assertEqual(report['findings'], [
            {'kind': 'unnamed-consumer', 'detail': 'source.py: reader.py'},
            {'kind': 'unnamed-consumer', 'detail': 'zeta/: reader.py'},
            {'kind': 'unmapped-path', 'detail': 'fresh/'},
            {'kind': 'unmapped-path', 'detail': 'myexample.py'},
            {'kind': 'unmapped-path', 'detail': 'examples.py'},
            {'kind': 'unmapped-path', 'detail': 'test_data.json'}])
        self.assertEqual(report['consumers'][0], {
            'path': 'source.py', 'new': False, 'files': ['source.py'],
            'selection': {'families': ['eval/tests/sample'],
                          'reasons': {'eval/tests/sample': [{'changed': 'source.py', 'reason': 'fixture'}]},
                          'unknown': []},
            'manifest': ['eval/tests/sample'], 'pinned': [{'path': 'reader.py', 'named': False}], 'hash': []})
        self.assertEqual([(c['path'], c['new'], c['files']) for c in report['consumers'][1:3]],
                         [('zeta/', False, ['zeta/a.py']), ('fresh/', True, [])])
        self.assertNotIn(held, text)
        for scope, absent in (('`test_new.py`, `eval/suite-manifest.json`', 'unregistered-test'),
                              ('`new.py`, `eval/check-selection.json`', 'unmapped-path')):
            self.brief.write_text('- **Write scope**: ' + scope + '\n')
            result, out = self.scope('registered-' + absent)
            self.assertNotIn(absent, {f['kind'] for f in json.loads((out / 'preflight.json').read_text())['findings']})
        self.brief.write_text('# A brief without a write scope\n')
        result, out = self.scope('no-write-scope')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'],
                         [{'kind': 'write-scope-missing', 'detail': 'no Write scope line'}])

    def test_a_failed_seal_is_a_finding_of_its_output_or_of_its_failure(self):
        guide = self.tree / 'skills/tackle/references/guides/verify.md'
        for index, (script, details) in enumerate((('exit 3', ['seal command failed']),
                                                   ('echo drift\n   exit 1', ['drift']),
                                                   ("printf '\\377\\n'\n   exit 1", ['\ufffd']))):
            guide.write_text('<a id="seal-integrity-command"></a>\n\n   ```sh\n   ' + script + '\n   ```\n')
            self.commit()
            result, out = self.scope('seal-%d' % index)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'],
                             [{'kind': 'seal', 'detail': detail} for detail in details])

    def test_markdown_required_command_requires_bindings(self):
        header = ('- **Detail**: full\n'
                  '- **Write scope**: `source.py`\n\n'
                  '## Required checks\n\n')
        bindings = ('- **Working directory (cwd)**: `/checkout`\n'
                    '- **Native pass condition**: exit 0.\n'
                    '- **Evidence destination**: `/records/check`\n')
        self.brief.write_text(header + 'Command: `python3 verify.py`\n')
        result, out = self.scope('plain-missing-bindings')
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)

        self.brief.write_text(
            header + '- **Required command**: `python3 verify.py`\n' + bindings)
        result, out = self.scope('markdown-bound')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'], [])

        self.brief.write_text(
            header + '- **Required command**: `python3 verify.py`\n')
        result, out = self.scope('markdown-missing-bindings')
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        findings = json.loads((out / 'preflight.json').read_text())['findings']
        diagnostic = json.dumps(findings).lower()
        self.assertIn('verify.py', diagnostic)
        self.assertTrue('cwd' in diagnostic or 'working directory' in diagnostic, diagnostic)

    def test_native_exit_status_condition_is_accepted(self):
        header = ('- **Detail**: full\n'
                  '- **Write scope**: `source.py`\n\n'
                  '## Required checks\n\n'
                  'Command: `python3 verify.py`\n'
                  '- **Working directory (cwd)**: `/checkout`\n')
        evidence = '- **Evidence destination**: `/records/check`\n'
        self.brief.write_text(
            header + '- **Native pass condition**: exit 0.\n' + evidence)
        result, out = self.scope('numeric-exit-bound')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'], [])

        self.brief.write_text(
            header + '- **Native pass condition**: exit status 0.\n' + evidence)
        result, out = self.scope('native-exit-status-bound')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(json.loads((out / 'preflight.json').read_text())['findings'], [])

    def test_scope_syntax_and_registration_findings(self):
        for index, scope in enumerate(('`new.py` `other.py`', '`new.py`,', '`new.py`,, `other.py`',
                                       '`test_new.py`', '`new.py`')):
            self.brief.write_text('- **Write scope**: ' + scope + '\n')
            result, out = self.scope('syntax-' + str(index))
            self.assertEqual(result.returncode, 1, result.stderr)
            kinds = {f['kind'] for f in json.loads((out / 'preflight.json').read_text())['findings']}
            self.assertIn('write-scope-text' if index < 3 else ('unregistered-test' if index == 3 else 'unmapped-path'), kinds)

    def test_unnamed_pinned_and_hash_consumers(self):
        import hashlib
        (self.tree / 'reader.py').write_text('source.py\n')
        (self.tree / 'hash.txt').write_text(hashlib.sha256((self.tree / 'source.py').read_bytes()).hexdigest())
        self.commit()
        result, out = self.scope('consumers')
        self.assertEqual(result.returncode, 1, result.stderr)
        findings = json.loads((out / 'preflight.json').read_text())['findings']
        self.assertEqual(sum(f['kind'] == 'unnamed-consumer' for f in findings), 2)

    def test_import_failures_refuse_before_output(self):
        selection = self.tree / 'eval/check_selection.py'
        guard = self.tree / 'eval/rules/committed_text.py'
        originals = {p: p.read_bytes() for p in (selection, guard)}
        index = 0
        for path in (selection, guard):
            for code in ('raise SystemExit(0)', 'raise SystemExit(7)', 'import missing_preflight_fixture'):
                path.write_text(code + '\n')
                self.commit()
                result, out = self.scope('refusal-' + str(index))
                index += 1
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('refused:', result.stderr)
                self.assertFalse(out.exists())
                path.write_bytes(originals[path])
                self.commit()

    def test_committed_refusals_and_untracked_scan(self):
        base = self.git(self.tree, 'rev-parse', 'HEAD')
        invalid = self.root / 'other'
        invalid.mkdir()
        out = self.root / 'invalid'
        result = self.invoke('committed', out, tree=self.tree, base=base, workspace=invalid)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(out.exists())
        marker = '-'.join(('T', '45'))
        (self.tree / 'untracked.txt').write_text(marker + '\n')
        index = Path(self.git(self.tree, 'rev-parse', '--git-path', 'index'))
        if not index.is_absolute():
            index = self.tree / index
        before = index.read_bytes()
        out = self.root / 'scan'
        result = self.invoke('committed', out, tree=self.tree, base=base, workspace=self.workspace)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('finding: committed-text:', result.stdout)
        self.assertEqual(index.read_bytes(), before)

    def test_worktree_link_and_ignored_content(self):
        base = self.git(self.tree, 'rev-parse', 'HEAD')
        linked = self.root / 'linked'
        self.git(self.tree, 'worktree', 'add', '--detach', str(linked), base)
        out = self.root / 'linked-report'
        result = self.invoke('worktree', out, repo=self.tree, tree=linked, base=base)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        (linked / '.gitignore').write_text('ignored\n')
        (linked / 'ignored').write_text('data\n')
        out = self.root / 'dirty-report'
        result = self.invoke('worktree', out, repo=self.tree, tree=linked, base=base)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('finding: dirty-or-ignored:', result.stdout)

    def test_scope_refusals_and_planned_paths(self):
        manifest = self.tree / 'eval/suite-manifest.json'
        manifest.unlink()
        self.commit()
        result, out = self.scope('missing-manifest')
        self.assertEqual(result.returncode, 2)
        self.assertFalse(out.exists())
        self.git(self.tree, 'checkout', 'HEAD^', '--', 'eval/suite-manifest.json')
        self.commit()
        marker = '-'.join(('T', '45'))
        self.brief.write_text('- **Write scope**: `new-' + marker + '.py`, `eval/check-selection.json`\n')
        result, out = self.scope('planned')
        self.assertEqual(result.returncode, 1, result.stderr)
        kinds = {f['kind'] for f in json.loads((out / 'preflight.json').read_text())['findings']}
        self.assertIn('planned-path-id', kinds)

    def test_committed_import_exit_refused(self):
        guard = self.tree / 'eval/rules/committed_text.py'
        base = self.git(self.tree, 'rev-parse', 'HEAD')
        for status in (0, 7):
            guard.write_text('raise SystemExit(%d)\n' % status)
            out = self.root / ('committed-exit-' + str(status))
            result = self.invoke('committed', out, tree=self.tree, base=base, workspace=self.workspace)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('refused:', result.stderr)
            self.assertFalse(out.exists())

    def test_seal_output_is_finding(self):
        guide = self.tree / 'skills/tackle/references/guides/verify.md'
        guide.write_text('<a id="seal-integrity-command"></a>\n\n   ```sh\n   echo drift\n   exit 1\n   ```\n')
        self.commit()
        result, out = self.scope('seal')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('finding: seal: drift', result.stdout)
        self.assertEqual((out / 'seal.stdout').read_text(), 'drift\n')

    def test_existing_output_refused_untouched(self):
        out = self.root / 'existing'
        out.mkdir()
        marker = out / 'marker'
        marker.write_text('unchanged')
        result = self.invoke('scope', out, tree=self.tree, workspace=self.workspace, brief=self.brief)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(marker.read_text(), 'unchanged')

    def test_required_command_admission_and_data_boundaries(self):
        import re

        header = '- **Detail**: full\n- **Write scope**: `source.py`\n\n'
        common = ('- **Working directory (cwd)**: `/checkout`\n'
                  '- **Native pass condition**: exit status 0.\n')
        evidence = '- **Evidence destination**: `/records/check`\n'

        def check(name, body, expected):
            self.brief.write_text(header + body)
            result, out = self.scope(name)
            self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
            findings = json.loads((out / 'preflight.json').read_text())['findings']
            if expected == 0:
                self.assertEqual(findings, [])
            return findings

        def discovered(name, body, command):
            check(name + '-bound', body + common + evidence, 0)
            findings = check(name + '-missing-evidence', body + common, 1)
            self.assertEqual(len(findings), 1, findings)
            matching = [f for f in findings
                        if command.lower() in json.dumps(f).lower()]
            self.assertEqual(len(matching), 1, findings)
            self.assertIn('evidence', json.dumps(matching[0]).lower())

        def assert_line(finding, line):
            if str(finding.get('line', '')) != str(line):
                self.assertRegex(
                    str(finding.get('detail', '')),
                    r'(?i)\bline\s*[:#]?\s*%d\b' % line,
                )

        for name, declaration in (
            ('sh', '```sh\nprintf ok\n```\n'),
            ('shell', '```shell\nprintf ok\n```\n'),
            ('bash', '```bash\nprintf \\\n  ok\n```\n'),
            ('zsh', '```zsh\nprintf ok\n```\n'),
            ('opaque-inner', '````sh\nprintf ok\n'
                             'Command: `make inner`\n'
                             '```text\nexample\n```\n````\n'),
        ):
            with self.subTest(fence=name):
                discovered('fence-' + name, declaration, 'printf')

        for label in ('Check', 'Command', 'Run', 'Required command'):
            for shape, declaration in (
                ('plain', label + ': `make check`\n'),
                ('bullet', '- ' + label + ': `make check`\n'),
                ('bold', '**' + label + '**: `make check`\n'),
                ('bullet-bold', '- **' + label + '**: `make check`\n'),
            ):
                with self.subTest(label=label, shape=shape):
                    discovered('labeled-' + label.replace(' ', '-') + '-' + shape,
                               declaration, 'make check')

        for index, heading in enumerate((
            'Acceptance and recovery',
            'Acceptance and recovery: verification',
            'Required check',
            'Required checks',
            'Required mechanical check',
            'Required mechanical checks',
            '2. REQUIRED MECHANICAL CHECKS: verification <!-- SEALED -->',
        )):
            with self.subTest(heading=heading):
                discovered('heading-' + str(index),
                           '## ' + heading + '\n\n- `make check`\n',
                           'make check')

        for name, body in (
            ('required-bare', '## Required checks\n\n`make check`\n'),
            ('required-bullet', '## Required checks\n\n- `make check`\n'),
            ('legacy-script', '`python3 verify.py`\n'),
            ('legacy-module', '`python3 -m verify`\n'),
            ('ordered-command', '## Required checks\n\n1. `make check`\n'),
            ('ordered-label', '## Required checks\n\n2. Acceptance: `make check`\n'),
            ('acceptance-command', '## Acceptance and recovery\n\n'
                                   '1. `make check`\n'),
            ('acceptance-label', '## Acceptance and recovery\n\n'
                                 '2. Recovery: `make check`\n'),
        ):
            with self.subTest(form=name):
                command = 'python3' if name.startswith('legacy-') else 'make check'
                discovered(name, body, command)

        check('trailing-bound', '## Required checks\n\n'
              'Command: `make check`; cwd `/checkout`; require exit 0; '
              'evidence destination `/records/check`\n', 0)
        findings = check('trailing-missing-evidence', '## Required checks\n\n'
                         'Command: `make check`; cwd `/checkout`; require exit 0\n', 1)
        matching = [f for f in findings if 'make check' in json.dumps(f).lower()]
        self.assertEqual(len(matching), 1, findings)
        self.assertIn('evidence', json.dumps(matching[0]).lower())

        for form, alpha, beta in (
            ('labeled', 'Command: `make alpha`', 'Command: `make beta`'),
            ('required-inline', '`make alpha`', '`make beta`'),
            ('ordered', '1. `make alpha`', '2. `make beta`'),
        ):
            with self.subTest(form=form, suffix='common'):
                check('shared-suffix-' + form, '## Required checks\n\n'
                      + alpha + '; Common cwd for every command: `/checkout`; '
                      'All required mechanical checks require exit 0.\n'
                      '- **Evidence destination**: `/records/alpha`\n\n'
                      + beta + '; evidence destination `/records/beta`\n', 0)
            with self.subTest(form=form, suffix='ordinary'):
                findings = check(
                    'ordinary-suffix-' + form, '## Required checks\n\n'
                    + alpha + '; cwd `/checkout`; require exit 0.\n'
                    '- **Evidence destination**: `/records/alpha`\n\n'
                    + beta + '; evidence destination `/records/beta`\n', 1)
                self.assertEqual(len(findings), 1, findings)
                diagnostic = json.dumps(findings[0]).lower()
                self.assertIn('make beta', diagnostic)
                self.assertNotIn('make alpha', diagnostic)
                self.assertIn('cwd', diagnostic)
                self.assertIn('native', diagnostic)
                self.assertNotIn('evidence', diagnostic)
                assert_line(findings[0], 9)

        check('required-own-suffix-bound', '## Required checks\n\n'
              '`make check`; cwd `/checkout`; require exit 0; '
              'evidence destination `/records/check`\n', 0)
        findings = check('required-explanation-only', '## Required checks\n\n'
                         '`make check`; explanation only.\n', 1)
        self.assertEqual(len(findings), 1, findings)
        self.assertIn('make check', json.dumps(findings[0]).lower())
        assert_line(findings[0], 6)
        check('required-suffix-outside-context', '## Optional checks\n\n'
              '`make check`; explanation only.\n', 0)

        check('ordered-own-suffix-bound', '## Required checks\n\n'
              '1. `make check`; cwd `/checkout`; require exit 0; '
              'evidence destination `/records/check`\n', 0)
        findings = check('ordered-own-suffix-missing-evidence', '## Required checks\n\n'
                         '1. `make check`; cwd `/checkout`; require exit 0\n', 1)
        self.assertEqual(len(findings), 1, findings)
        diagnostic = json.dumps(findings[0]).lower()
        self.assertIn('make check', diagnostic)
        self.assertIn('evidence', diagnostic)
        assert_line(findings[0], 6)

        for label in ('Check', 'Command', 'Run', 'Required command'):
            for shape, introducer in (
                ('plain', label + ':'),
                ('bullet-bold', '- **' + label + '**:'),
            ):
                with self.subTest(introducer=label, shape=shape):
                    discovered('intro-' + label.replace(' ', '-') + '-' + shape,
                               introducer + '\n\n```sh\nprintf ok\n```\n',
                               'printf')

            for name, follower in (
                ('prose', 'This is prose.\n'),
                ('list', '- This is prose.\n'),
                ('heading', '## Another heading\n'),
                ('comment', '<!-- example -->\n'),
                ('text-fence', '```text\nexample\n```\n'),
                ('no-info-fence', '```\nexample\n```\n'),
                ('tilde-fence', '~~~sh\nprintf ok\n~~~\n'),
                ('incomplete-shell', '```sh\nprintf ok\n'),
                ('eof', ''),
            ):
                with self.subTest(introducer=label, follower=name):
                    findings = check(
                        'invalid-' + label.replace(' ', '-') + '-' + name,
                        '## Required checks\n\n' + label + ':\n' + follower, 1)
                    matching = [f for f in findings
                                if f.get('kind') == 'command-binding'
                                and (str(f.get('line', '')) == '6'
                                     or re.search(r'(?i)\bline\s*[:#]?\s*6\b',
                                                  str(f.get('detail', ''))))]
                    self.assertEqual(len(matching), 1, findings)
                    assert_line(matching[0], 6)
                    if name == 'tilde-fence':
                        tilde = [f for f in findings
                                 if f.get('kind') == 'command-binding'
                                 and (str(f.get('line', '')) == '7'
                                      or re.search(r'(?i)\bline\s*[:#]?\s*7\b',
                                                   str(f.get('detail', ''))))]
                        self.assertEqual(len(tilde), 1, findings)
                        assert_line(tilde[0], 7)

        for name, content in (
            ('text-fence', '```text\nCommand: `make check`\n```\n'),
            ('markdown-fence', '```markdown\n`python3 verify.py`\n```\n'),
            ('no-info-fence', '```\nRun: `make check`\n```\n'),
            ('outer-fence', '````text\n```sh\n'
                            'Command: `make check`\n```\n````\n'),
            ('indented-code', '    Check: `make check`\n'),
            ('other-bold-field', '- **Detail**: `python3 verify.py`\n'),
            ('numbered-prose', '1. Explain the result using `make check`\n'),
            ('raw-script', 'python3 verify.py\n'),
            ('raw-module', 'python3 -m verify\n'),
        ):
            with self.subTest(data=name):
                check('data-' + name, '## Required checks\n\n' + content, 0)
        check('unadmitted-heading', '## Optional checks\n\n- `make check`\n', 0)
        check('acceptance-bare-data', '## Acceptance and recovery\n\n'
              '`make check`\n', 0)
        check('judgment', '### Required judgment check: review\n\n'
              '- **Reviewer**: Independent reviewer.\n'
              '- **Rubric**: Inspect the proposed result for completeness and consistency.\n'
              'This is a judgment check and has no mechanical command.\n', 0)
        check('scenario-review', '## Scenario\n\n'
              '- Check: review: completeness by independent reviewer\n', 0)

        check('tilde-shell', '## Required checks\n\n'
              '~~~sh\nprintf ok\n~~~\n', 1)
        findings = check('malformed-bold-label', '## Required checks\n\n'
                         '- **Required command**: prose\n', 1)
        self.assertIn('command', json.dumps(findings).lower())

        findings = check('inline-then-fence', '## Required checks\n\n'
                         'Command: `make check`\n' + common + evidence + '\n'
                         '```sh\npython3 other.py\n```\n', 1)
        diagnostic = json.dumps(findings).lower()
        self.assertIn('other.py', diagnostic)
        self.assertNotIn('make check', diagnostic)

    def test_legacy_block_record_bindings(self):
        header = ('- **Detail**: full\n'
                  '- **Write scope**: `source.py`\n\n'
                  'Common cwd for every command: `/checkout`.\n'
                  'All required mechanical checks require exit 0.\n')

        def check(name, records, script, expected):
            self.brief.write_text(header + records + '\n\n'
                                  '## Required checks\n\n```sh\n' + script + '```\n')
            result, out = self.scope(name)
            self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
            return json.loads((out / 'preflight.json').read_text())['findings']

        root = 'The common evidence records root is `/records`.'
        both = 'python3 alpha.py\npython3 beta.py\n'
        for name, script, commands in (
            ('root-one', 'python3 alpha.py\n', ('alpha.py',)),
            ('root-two', both, ('alpha.py', 'beta.py')),
        ):
            with self.subTest(case=name):
                findings = check(name, root, script, 1)
                self.assertEqual(len(findings), len(commands))
                for command in commands:
                    matching = [f for f in findings if command in json.dumps(f).lower()]
                    self.assertEqual(len(matching), 1)
                    diagnostic = json.dumps(matching[0]).lower()
                    self.assertIn('evidence', diagnostic)
                    if str(matching[0].get('line', '')) != '10':
                        self.assertRegex(
                            str(matching[0].get('detail', '')),
                            r'(?i)\bline\s*[:#]?\s*10\b')
                    self.assertNotIn('cwd', diagnostic)
                    self.assertNotIn('native', diagnostic)

        for index, records in enumerate((
            root + ' with alpha and beta records.',
            root + ' alpha.py uses a, beta.py uses b.',
            root + ' `alpha.py` uses `a`; `beta.py` uses `b`.',
        )):
            with self.subTest(records=records):
                self.assertEqual(check('distinct-records-' + str(index), records, both, 0), [])

        findings = check('partial-record-map', root + ' alpha.py uses a.', both, 1)
        self.assertEqual(len(findings), 1)
        diagnostic = json.dumps(findings).lower()
        self.assertIn('beta.py', diagnostic)
        self.assertIn('evidence', diagnostic)
        self.assertNotIn('alpha.py', diagnostic)

        findings = check('duplicate-record-map',
                         root + ' alpha.py uses a, beta.py uses a.', both, 1)
        self.assertEqual(len(findings), 2)
        for command in ('alpha.py', 'beta.py'):
            self.assertTrue(any(command in json.dumps(f).lower()
                                and 'evidence' in json.dumps(f).lower()
                                for f in findings))
