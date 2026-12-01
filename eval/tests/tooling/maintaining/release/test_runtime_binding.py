"""The release phases bind their interpreters from a temporary directory that leaves no link in the records.

Guarantee: `release_support.runtime_path` writes the interpreter identity into `runtime.json` beside the phase
records, puts one symbolic link per name in a fresh directory under the temporary directory, and removes that
directory when the process ends, whatever the exit. It refuses a temporary directory inside the records or the
repository and refuses to overwrite an identity file. The four phase scripts call it and put its directory first
on the child `PATH`, after the records directory exists and before the first child runs.
Concrete fault: a shim left behind, a link inside the records, a result that is discarded, a binding made before
the records directory exists, or a `PATH` set after the first child started.
Consumer: the controller's four release phases. Valid alternative: any interpreter path as a link target.
Every behavior case runs a real child process; the real `full_registry.py` runs against a stub suite runner.
"""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
RELEASE = ROOT / 'maintaining/release'
SUPPORT = RELEASE / 'release_support.py'
PRODUCER = RELEASE / 'full_registry.py'
EXECUTABLE = os.path.realpath(sys.executable)

_HELPER = importlib.util.spec_from_file_location('release_identity_fixture', Path(__file__).with_name('test_release_identity.py'))
helper = importlib.util.module_from_spec(_HELPER)
_HELPER.loader.exec_module(helper)

CHILD = '''import importlib.util, json, os, subprocess, sys
spec = importlib.util.spec_from_file_location('support_child', sys.argv[1])
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)
records, links, mode = sys.argv[2], json.loads(sys.argv[3]), sys.argv[4]
if mode == 'refuse':
    try:
        support.runtime_path(records, links)
    except ValueError as error:
        print('ValueError ' + str(error))
        sys.exit(0)
    print('accepted')
    sys.exit(0)
if mode == 'link':
    try:
        support.runtime_path(records, links)
    except OSError:
        print('oserror')
        raise
    sys.exit(0)
shim = support.runtime_path(records, links)
print(shim, flush=True)
if mode == 'exit1':
    sys.exit(1)
if mode == 'raise':
    raise RuntimeError('phase failed')
if mode == 'probe':
    code = 'import sys, os; print(os.path.realpath(sys.executable))'
    ran = subprocess.run(['python3', '-I', '-c', code], env={'PATH': str(shim)}, capture_output=True, text=True)
    print(json.dumps({'out': ran.stdout.strip(), 'code': ran.returncode,
                      'targets': {name: os.path.realpath(os.path.join(str(shim), name)) for name in links}}))
'''

STUB = '''import argparse, json, os, pathlib, shutil
parser = argparse.ArgumentParser()
parser.add_argument('--phase')
parser.add_argument('--output')
parser.add_argument('--changed', action='append', default=[])
args = parser.parse_args()
out = pathlib.Path(args.output)
out.mkdir(parents=True)
(out / 'results.json').write_text(json.dumps({'passed': True, 'complete': True, 'tests': 1}))
found = shutil.which('python3')
(out / 'witness.json').write_text(json.dumps({'which': found, 'real': os.path.realpath(found)}))
'''

ENTRIES = {
    'full_registry.py': ('records', {'python3': 'interpreter'}, 'environment'),
    'catalog_checks.py': ('out', {'python3': 'Path(args.interpreter).resolve(strict=True)'}, 'env'),
    'self_lint.py': ('out', {'python3': 'Path(args.interpreter).resolve(strict=True)'}, 'env'),
    'ci_replay.py': ('out', {'python3': 'Path(args.interpreter314).resolve()',
                             'python3.10': 'Path(args.interpreter310).resolve()'}, 'env'),
}


def links_in(path):
    found = []
    for base, dirs, files in os.walk(path):
        found.extend(os.path.join(base, name) for name in dirs + files if os.path.islink(os.path.join(base, name)))
    return found


def shims_in(path):
    return sorted(name for name in os.listdir(path) if name.startswith('tackle-runtime-'))


def entry_problems(source, expected):
    """List what a phase script's runtime binding gets wrong; empty when it is as the contract says."""
    records, mapping, env = expected
    tree = ast.parse(source)
    body = tree.body
    problems = []
    if 'runtime-bin' in source:
        problems.append('names runtime-bin')

    def is_bind(node):
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'runtime_path'
                and isinstance(node.func.value, ast.Name) and node.func.value.id == 'support')

    bound = [i for i, stmt in enumerate(body) if any(is_bind(n) for n in ast.walk(stmt))]
    if len(bound) != 1:
        return problems + ['runtime_path is not called once at the top level']
    call_at = bound[0]
    stmt = body[call_at]
    if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) and is_bind(stmt.value)):
        return problems + ['the result of runtime_path is not assigned to a name']
    name = stmt.targets[0].id
    given_records, given_links = stmt.value.args
    if ast.unparse(given_records) != records:
        problems.append('wrong records argument')
    if not isinstance(given_links, ast.Dict) or {ast.literal_eval(k): ast.unparse(v) for k, v in zip(given_links.keys, given_links.values)} != mapping:
        problems.append('wrong link mapping')
    anchor = [i for i, node in enumerate(body) if (
        isinstance(node, ast.If) and "cfg['runtimes']" in ast.unparse(node.test) and 'args.label' in ast.unparse(node.test)
        if expected[0] == 'records' else ast.unparse(node) == 'out.mkdir(parents=True, exist_ok=False)')]
    if len(anchor) != 1 or anchor[0] > call_at:
        problems.append('binding is not after the records directory is ready')
    wanted = 'str(%s) + os.pathsep + %s.get(\'PATH\', \'\')' % (name, env)
    path_at = [i for i, node in enumerate(body) if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == env + "['PATH']"
               and ast.unparse(node.value) == wanted]
    if len(path_at) != 1 or path_at[0] < call_at:
        problems.append('PATH is not built from the returned directory after the binding')
    if not any(isinstance(n, ast.keyword) and n.arg == 'env' and ast.unparse(n.value) == env for n in ast.walk(tree)):
        problems.append('the child does not receive the same environment')
    carriers = {node.name for node in body if isinstance(node, ast.FunctionDef) and any(
        isinstance(n, ast.keyword) and n.arg == 'env' and ast.unparse(n.value) == env for n in ast.walk(node))}

    def runs_child(node):
        stack = [node]
        while stack:
            current = stack.pop()
            if isinstance(current, ast.FunctionDef):
                continue
            if isinstance(current, ast.Call):
                func = current.func
                if isinstance(func, ast.Attribute) and func.attr == 'capture':
                    return True
                if isinstance(func, ast.Name) and func.id in carriers:
                    return True
            stack.extend(ast.iter_child_nodes(current))
        return False

    first = [i for i, node in enumerate(body) if i > call_at and runs_child(node)]
    if path_at and first and path_at[0] > first[0]:
        problems.append('PATH is built after the first child runs')
    return problems


class RuntimeBinding(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(os.path.realpath(temp.name))
        self.records = self.work / 'records'
        self.records.mkdir()
        self.tmp = self.work / 'tmp'
        self.tmp.mkdir()

    def run_child(self, mode, links=None, support=SUPPORT, tmp=None, records=None):
        env = dict(os.environ, TMPDIR=str(tmp or self.tmp))
        argv = [sys.executable, '-I', '-B', '-c', CHILD, str(support), str(records or self.records),
                json.dumps(links or {'python3': sys.executable}), mode]
        return subprocess.run(argv, env=env, capture_output=True, text=True)

    def probe(self, links=None):
        ran = self.run_child('probe', links)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        lines = ran.stdout.splitlines()
        return Path(lines[0]), json.loads(lines[1])

    def test_child_sees_the_pinned_interpreter(self):
        _, seen = self.probe()
        self.assertEqual(seen['code'], 0)
        self.assertEqual(seen['out'], EXECUTABLE)

    def test_identity_is_recorded_as_data(self):
        self.probe()
        text = (self.records / 'runtime.json').read_text()
        self.assertTrue(text.endswith('\n'))
        self.assertTrue(text.startswith('{\n  "links": {\n'))
        pairs = []
        data = json.loads(text, object_pairs_hook=lambda items: pairs.append([key for key, _ in items]) or dict(items))
        self.assertTrue(all(keys == sorted(keys) for keys in pairs))
        self.assertEqual(list(data), ['links'])
        entry = data['links']['python3']
        self.assertEqual(entry['resolved'], EXECUTABLE)
        self.assertEqual(entry['version'], list(sys.version_info[:3]))
        self.assertEqual(entry['binary_sha256'], hashlib.sha256(Path(EXECUTABLE).read_bytes()).hexdigest())

    def cleanup_failures(self, support):
        failed = []
        for mode, code in (('exit0', 0), ('exit1', 1), ('raise', 1)):
            with self.subTest(mode=mode, support=support.name):
                shutil.rmtree(self.records)
                self.records.mkdir()
                ran = self.run_child(mode, support=support)
                self.assertEqual(ran.returncode, code, ran.stdout + ran.stderr)
                shim = Path(ran.stdout.splitlines()[0])
                if shim.exists():
                    failed.append(mode)
        return failed

    def test_directory_is_removed_on_every_exit(self):
        self.assertEqual(self.cleanup_failures(SUPPORT), [])
        self.assertEqual(shims_in(self.tmp), [])

    def test_link_failure_raises_and_leaves_no_directory(self):
        ran = self.run_child('link', {'a/b': sys.executable})
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn('oserror', ran.stdout)
        self.assertNotIn('AttributeError', ran.stderr)
        self.assertTrue((self.records / 'runtime.json').is_file())
        self.assertEqual(shims_in(self.tmp), [])

    def test_directory_sits_under_the_temporary_directory_only(self):
        shim, _ = self.probe()
        self.assertTrue(shim.is_relative_to(self.tmp))
        self.assertTrue(shim.name.startswith('tackle-runtime-'))
        self.assertFalse(shim.is_relative_to(self.records))
        self.assertFalse(shim.is_relative_to(ROOT))

    def test_temporary_directory_inside_records_or_repository_is_refused(self):
        repo = self.work / 'repo'
        (repo / '.git').mkdir(parents=True)
        (repo / 'records').mkdir()
        (repo / 'tmp').mkdir()
        inside = self.records / 'tmp'
        inside.mkdir()
        for label, records, tmp in (('repository', repo / 'records', repo / 'tmp'), ('records', self.records, inside)):
            with self.subTest(label=label):
                ran = self.run_child('refuse', tmp=tmp, records=records)
                self.assertEqual(ran.stdout.strip(), 'ValueError temporary directory lies inside the records or their repository', ran.stdout + ran.stderr)
                self.assertFalse((records / 'runtime.json').exists())
                self.assertEqual(shims_in(tmp), [])

    def test_records_hold_no_link(self):
        self.probe()
        self.assertEqual(links_in(self.records), [])

    def test_existing_identity_file_is_not_overwritten(self):
        target = self.records / 'runtime.json'
        target.write_text('kept\n')
        ran = self.run_child('refuse')
        self.assertEqual(ran.stdout.strip(), 'ValueError runtime identity already recorded', ran.stdout + ran.stderr)
        self.assertEqual(target.read_text(), 'kept\n')
        self.assertEqual(shims_in(self.tmp), [])

    def test_two_links_resolve_and_are_recorded(self):
        _, seen = self.probe({'python3': sys.executable, 'python3.10': sys.executable})
        self.assertEqual(seen['targets'], {'python3': EXECUTABLE, 'python3.10': EXECUTABLE})
        data = json.loads((self.records / 'runtime.json').read_text())
        self.assertEqual(sorted(data['links']), ['python3', 'python3.10'])

    def test_each_phase_script_binds_through_the_helper(self):
        for filename, expected in ENTRIES.items():
            with self.subTest(filename=filename):
                self.assertEqual(entry_problems((RELEASE / filename).read_text(), expected), [])

    def test_leaking_helper_is_caught(self):
        copy = self.work / 'leaky'
        copy.mkdir()
        shutil.copy2(RELEASE / 'git_status_receipt.py', copy)
        text = SUPPORT.read_text()
        leaky = text.replace('atexit.register(shutil.rmtree,shim,ignore_errors=True)', 'pass')
        self.assertNotEqual(leaky, text)
        (copy / 'release_support.py').write_text(leaky)
        self.assertEqual(self.cleanup_failures(copy / 'release_support.py'), ['exit0', 'exit1', 'raise'])

    def test_discarded_result_is_caught(self):
        text = (RELEASE / 'full_registry.py').read_text()
        broken = text.replace('binding=support.runtime_path(', 'support.runtime_path(')
        self.assertNotEqual(broken, text)
        self.assertNotEqual(entry_problems(broken, ENTRIES['full_registry.py']), [])

    def test_binding_before_the_records_directory_is_caught(self):
        text = (RELEASE / 'ci_replay.py').read_text()
        lines = text.splitlines(keepends=True)
        bind = [i for i, line in enumerate(lines) if 'support.runtime_path(' in line]
        mkdir = [i for i, line in enumerate(lines) if line.startswith('out.mkdir(parents=True, exist_ok=False)')]
        self.assertEqual((len(bind), len(mkdir)), (1, 1))
        line = lines.pop(bind[0])
        lines.insert(mkdir[0], line)
        self.assertIn('not after the records directory', ' '.join(entry_problems(''.join(lines), ENTRIES['ci_replay.py'])))

    def test_path_set_after_the_first_child_is_caught(self):
        text = (RELEASE / 'self_lint.py').read_text()
        lines = text.splitlines(keepends=True)
        path = [i for i, line in enumerate(lines) if "env['PATH']" in line]
        late = [i for i, line in enumerate(lines) if line.startswith("checks.append(run('whitespace'")]
        self.assertEqual((len(path), len(late)), (1, 1))
        moved = lines.pop(path[0])
        lines.insert(late[0] - 1, moved)
        self.assertIn('after the first child', ' '.join(entry_problems(''.join(lines), ENTRIES['self_lint.py'])))


class RealPhase(unittest.TestCase):
    def test_registry_phase_runs_children_through_a_removed_shim(self):
        fixture = helper.Fixture(self)
        fixture.commit(files={'skills/tackle/SKILL.md': '**Tackle 2.3.4**\n', 'eval/run_suites.py': STUB})
        fixture.seal()
        private = fixture.root / 'private-tmp'
        private.mkdir()
        tools = fixture.root / 'tools'
        tools.mkdir()
        (tools / 'git').symlink_to(shutil.which('git'))
        records = fixture.root / 'out/records'
        argv = [sys.executable, '-I', '-B', str(PRODUCER), '--config', str(fixture.config),
                '--repo', str(fixture.repo), '--workspace', str(fixture.workspace),
                '--candidate', fixture.git('rev-parse', 'HEAD'), '--records', str(records), '--version', '2.3.4',
                '--interpreter', sys.executable, '--label', 'py310']
        env = dict(fixture.env, TMPDIR=str(private), PATH=str(tools))
        ran = subprocess.run(argv, cwd=fixture.root, env=env, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        witness = json.loads(next(records.glob('registry-*/witness.json')).read_text())
        self.assertEqual(witness['real'], EXECUTABLE)
        self.assertFalse(os.path.isdir(os.path.dirname(witness['which'])))
        self.assertEqual(shims_in(private), [])
        self.assertTrue((records / 'runtime.json').is_file())
        self.assertEqual(links_in(records), [])


if __name__ == '__main__':
    unittest.main()
