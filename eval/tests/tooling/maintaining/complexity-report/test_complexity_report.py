import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
TOOL = ROOT / 'maintaining/complexity_report.py'
ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
UNKNOWN_BASE = '0123456789abcdef0123456789abcdef01234567'

COUNTED_SOURCE ='''def straight(a):
    x = a + 1
    return x


def branches(a):
    if a == 1:
        return 1
    elif a == 2:
        return 2
    else:
        return 3


def loops(items):
    for item in items:
        while item:
            if item > 1:
                item -= 1


def handlers(a):
    try:
        return a()
    except ValueError:
        return 1
    except KeyError:
        return 2
    finally:
        pass


def boolean(a, b, c):
    return a and b or c


def conditional(a):
    return 1 if a else 2


def comprehension(items):
    return [i for i in items if i]


class K:
    def method(self, a):
        if a:
            return 1


def outer():
    def inner(a):
        if a:
            return 1
    return inner


async def runner(stream):
    async for item in stream:
        print(item)


def with_lambda(a):
    return lambda x: 1 if x else 2
'''
COUNTED_MATCH = '''

def matching(a):
    match a:
        case 1:
            return 1
        case 2:
            return 2
        case _:
            return 3
'''
EXPECTED_COUNTS = {
    'straight': 1, 'branches': 3, 'loops': 4, 'handlers': 3, 'boolean': 3, 'conditional': 2,
    'comprehension': 3, 'K.method': 2, 'outer': 1, 'outer.<locals>.inner': 2, 'runner': 2,
    'with_lambda': 2,
}
ALTERNATIVE_SOURCE = COUNTED_SOURCE.replace('''    elif a == 2:
        return 2
    else:
        return 3
''', '''    else:
        if a == 2:
            return 2
        else:
            return 3
''').replace('''    return a and b or c
''', '''    return (
        (a and
         b)
        or
        c
    )
''').replace('''    x = a + 1
    return x
''', '''    # a comment

    x = a + 1   # another

    return x
''')


def git(cwd, *arguments):
    command = ['git', '-c', 'user.name=fixture', '-c', 'user.email=fixture@invalid',
               '-c', 'commit.gpgsign=false', *arguments]
    return subprocess.run(command, cwd=str(cwd), env=ENV, check=True, capture_output=True, text=True).stdout


def write(root, files):
    for relative, content in files.items():
        path = Path(root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)


def snapshot(root):
    state = {}
    for directory, _, names in os.walk(str(root)):
        for name in names:
            path = Path(directory) / name
            state[str(path.relative_to(root))] = path.read_bytes()
    return state


def parse_table(stdout):
    rows, unparsed, order = {}, [], []
    lines = stdout.splitlines()
    for line in lines[2:-1]:
        parts = line.split('\t')
        if parts[0] == 'unparsed':
            unparsed.append(tuple(parts[1:]))
            continue
        count, mark, path, lineno, name = parts
        rows[(path, name)] = (int(count), mark)
        order.append((path, int(lineno)))
    return rows, unparsed, order


WRAPPER = '''import json, os, runpy, sys
log = []
def hook(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes)):
        log.append(['open', os.fsdecode(args[0])])
    elif event == 'subprocess.Popen':
        log.append(['popen', [os.fsdecode(item) for item in args[1]]])
sys.addaudithook(hook)
log_path, tool = sys.argv[1], sys.argv[2]
sys.argv = [tool] + sys.argv[3:]
code = 0
try:
    runpy.run_path(tool, run_name='__main__')
except SystemExit as stop:
    code = stop.code or 0
sys.stdout.flush()
payload = json.dumps(log)
with open(log_path, 'w') as handle:
    handle.write(payload)
sys.exit(code)
'''


class ComplexityReportCases(unittest.TestCase):
    def fixture(self, files):
        root = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, str(root), True)
        write(root, files)
        git(root, 'init', '-q')
        git(root, 'add', '-A')
        git(root, 'commit', '-q', '-m', 'base')
        return root

    def run_tool(self, *arguments, root=None, wrapper_log=None):
        env = dict(ENV)
        if root is not None:
            env['GIT_CEILING_DIRECTORIES'] = str(Path(root).parent)
        if wrapper_log is None:
            command = [sys.executable, '-I', '-B', str(TOOL), *arguments]
        else:
            command = [sys.executable, '-I', '-B', '-c', WRAPPER, str(wrapper_log), str(TOOL), *arguments]
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        return result.returncode, result.stdout, result.stderr

    def counts(self, source):
        root = self.fixture({'mod.py': source})
        code, stdout, _ = self.run_tool('--repo', str(root), root=root)
        self.assertEqual(code, 0)
        rows, _, _ = parse_table(stdout)
        return {name: value[0] for (path, name), value in rows.items()}

    def test_each_construct_adds_its_count(self):
        source = COUNTED_SOURCE
        expected = dict(EXPECTED_COUNTS)
        if sys.version_info >= (3, 10):
            source += COUNTED_MATCH
            expected['matching'] = 4
        self.assertEqual(self.counts(source), expected)

    def test_equivalent_rewrites_keep_the_count(self):
        self.assertEqual(self.counts(ALTERNATIVE_SOURCE), EXPECTED_COUNTS)

    def test_output_format_is_stable_and_sorted(self):
        root = self.fixture({'b.py': 'def second():\n    return 2\n\n\ndef first():\n    return 1\n',
                             'a.py': 'def only(x):\n    if x:\n        return 1\n'})
        first = subprocess.run([sys.executable, '-I', '-B', str(TOOL), '--repo', str(root)],
                               env=ENV, capture_output=True)
        second = subprocess.run([sys.executable, '-I', '-B', str(TOOL), '--repo', str(root)],
                                env=ENV, capture_output=True)
        self.assertEqual((first.returncode, first.stderr), (0, b''))
        self.assertEqual(first.stdout, second.stdout)
        lines = first.stdout.decode().splitlines()
        self.assertTrue(lines[0].startswith('# method:'))
        self.assertEqual(lines[1], 'complexity\tchanged\tfile\tline\tfunction')
        expected = [('2', '-', 'a.py', '1', 'only'), ('1', '-', 'b.py', '1', 'second'),
                    ('1', '-', 'b.py', '5', 'first')]
        self.assertEqual(lines[2:-1], ['\t'.join(row) for row in expected])
        self.assertEqual(lines[-1], '# files=2 functions=3 changed=0 unparsed=0')
        rows, _, order = parse_table(first.stdout.decode())
        self.assertEqual(order, sorted(order))

    BASE_SOURCE = '''def body_edit(a):
    return a + 1


def signature_edit(a):
    return a


def reformatted(a, b):
    return a+b


def moved(a):
    return a * 2


def anchor(a):
    return a - 1


def deleted(a):
    return 0


def decorated(a):
    return a
'''
    WORKING_SOURCE = '''import functools


def body_edit(a):
    return a + 2


def signature_edit(a, b=0):
    return a


def reformatted(a, b):
    # a comment
    return (a +
            b)


def anchor(a):
    return a - 1


def moved(a):
    return a * 2


def added():
    return 1


@functools.lru_cache
def decorated(a):
    return a
'''

    def test_changed_marks_follow_syntax_tree_not_text(self):
        root = self.fixture({'mod.py': self.BASE_SOURCE})
        write(root, {'mod.py': self.WORKING_SOURCE})
        code, stdout, _ = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root)
        self.assertEqual(code, 0)
        rows, _, _ = parse_table(stdout)
        marks = {name: value[1] for (_, name), value in rows.items()}
        self.assertEqual(marks, {'body_edit': 'changed', 'signature_edit': 'changed', 'reformatted': '-',
                                 'anchor': '-', 'moved': '-', 'added': 'new', 'decorated': 'changed'})
        self.assertEqual(stdout.splitlines()[-1], '# files=1 functions=7 changed=4 unparsed=0')

    def test_without_base_nothing_is_marked(self):
        root = self.fixture({'mod.py': self.BASE_SOURCE})
        write(root, {'mod.py': self.WORKING_SOURCE})
        code, stdout, _ = self.run_tool('--repo', str(root), root=root)
        self.assertEqual(code, 0)
        rows, _, _ = parse_table(stdout)
        self.assertEqual({value[1] for value in rows.values()}, {'-'})
        self.assertEqual({value[0] for value in rows.values()}, {1})
        self.assertTrue(stdout.splitlines()[-1].startswith('# files=1 functions=7 changed=0 '))

    def test_docstring_edit_changes_and_identical_rename_does_not(self):
        body = 'def moved_fn(a):\n    if a:\n        return 1\n    return 0\n'
        root = self.fixture({'doc.py': 'def documented():\n    """old"""\n    return 1\n',
                             'old_name.py': body})
        write(root, {'doc.py': 'def documented():\n    """new"""\n    return 1\n'})
        git(root, 'mv', 'old_name.py', 'new_name.py')
        code, stdout, _ = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root)
        self.assertEqual(code, 0)
        rows, _, _ = parse_table(stdout)
        self.assertEqual(rows, {('doc.py', 'documented'): (1, 'changed'), ('new_name.py', 'moved_fn'): (2, '-')})

    def test_unparsable_base_version_marks_every_function_new(self):
        root = self.fixture({'broken.py': 'def f(:\n    pass\n'})
        write(root, {'broken.py': 'def f(a):\n    if a:\n        return 1\n\n\ndef g():\n    return 0\n'})
        code, stdout, _ = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root)
        self.assertEqual(code, 0)
        rows, unparsed, _ = parse_table(stdout)
        self.assertEqual(rows, {('broken.py', 'f'): (2, 'new'), ('broken.py', 'g'): (1, 'new')})
        self.assertEqual(unparsed, [])

    def test_unparsable_files_are_listed_and_do_not_stop_the_report(self):
        root = self.fixture({'good.py': 'def fine():\n    return 1\n',
                             'syntax.py': 'x = 1\ndef broken(:\n',
                             'bytes.py': b'x = "\xff\xfe"\n'})
        code, stdout, stderr = self.run_tool('--repo', str(root), root=root)
        self.assertEqual((code, stderr), (0, ''))
        rows, unparsed, _ = parse_table(stdout)
        self.assertEqual(rows, {('good.py', 'fine'): (1, '-')})
        self.assertEqual(unparsed, [('bytes.py', 'not valid source'), ('syntax.py', 'syntax error at line 2')])
        self.assertEqual(stdout.splitlines()[-1], '# files=3 functions=1 changed=0 unparsed=2')

    def test_invalid_arguments_end_with_one_error_line(self):
        root = self.fixture({'mod.py': 'def f():\n    return 1\n'})
        before = snapshot(root)
        for arguments in ([], ['--repo', str(root), '--bogus'], ['--repo', str(root / 'mod.py')],
                          ['--repo', str(root), '--base', ''], ['--repo', '']):
            with self.subTest(arguments=arguments):
                code, stdout, stderr = self.run_tool(*arguments, root=root)
                self.assertEqual((code, stdout), (2, ''))
                self.assertRegex(stderr, r'\Aerror: [^\n]+\n\Z')
        self.assertEqual(snapshot(root), before)

    def test_unresolvable_base_or_repository_prints_no_table(self):
        root = self.fixture({'mod.py': 'def f():\n    return 1\n'})
        plain = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, str(plain), True)
        write(plain, {'mod.py': 'def f():\n    return 1\n'})
        for arguments, ceiling in ((('--repo', str(root), '--base', UNKNOWN_BASE), root),
                                   (('--repo', str(root), '--base', '-x'), root),
                                   (('--repo', str(plain)), plain),
                                   (('--repo', str(plain), '--base', 'HEAD'), plain)):
            with self.subTest(arguments=arguments):
                code, stdout, stderr = self.run_tool(*arguments, root=ceiling)
                self.assertEqual((code, stdout), (2, ''))
                self.assertRegex(stderr, r'\Aerror: [^\n]+\n\Z')

    def test_run_writes_nothing_and_works_read_only(self):
        files = {'mod.py': self.BASE_SOURCE, 'pkg/inner.py': 'def g(x):\n    return x if x else 0\n'}
        root = self.fixture(files)
        write(root, {'mod.py': self.WORKING_SOURCE})
        cache = TOOL.parent / '__pycache__'
        cache_before = sorted(os.listdir(str(cache))) if cache.exists() else None
        before = snapshot(root)
        code, stdout, _ = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root)
        self.assertEqual(code, 0)
        self.assertEqual(snapshot(root), before)
        self.assertEqual(sorted(os.listdir(str(cache))) if cache.exists() else None, cache_before)
        copy = Path(os.path.realpath(tempfile.mkdtemp())) / 'copy'
        self.addCleanup(shutil.rmtree, str(copy.parent), True)
        shutil.copytree(str(root), str(copy))

        def lock(mode_file, mode_dir):
            for directory, names, files in os.walk(str(copy), topdown=False):
                for name in files:
                    os.chmod(os.path.join(directory, name), mode_file)
                os.chmod(directory, mode_dir)

        lock(0o444, 0o555)
        try:
            readonly = self.run_tool('--repo', str(copy), '--base', 'HEAD', root=copy)
        finally:
            lock(0o644, 0o755)
        self.assertEqual(readonly[0], 0)
        self.assertEqual(readonly[1], stdout)

    def test_reserved_paths_are_never_opened_listed_or_named(self):
        h_oracle = 'eval/scenarios/s99/variants/h1/oracle/check.py'
        deep = 'vendor/eval/scenarios/s98/variants/h2/deep.py'
        heldout = 'docs/plans/x/heldout/y.py'
        lookalike = 'eval/scenarios/s99/variants/dx/oracle/check.py'
        files = {path: 'def base_fn(a):\n    return a\n' for path in (h_oracle, deep, heldout, lookalike)}
        files['pkg/mod.py'] = 'def plain(a):\n    return a\n'
        root = self.fixture(files)
        for path in (h_oracle, deep, heldout, lookalike):
            write(root, {path: files[path] + '\n\ndef added_fn(b):\n    if b:\n        return 1\n'})
        decoys = [root / h_oracle, root / deep, root / heldout]
        if os.getuid() != 0:
            for decoy in decoys:
                os.chmod(str(decoy), 0)
        log_path = Path(tempfile.mkdtemp()) / 'log.json'
        self.addCleanup(shutil.rmtree, str(log_path.parent), True)
        code, stdout, stderr = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root, wrapper_log=log_path)
        self.assertEqual((code, stderr), (0, ''))
        for word in ('variants/h', '/heldout/', 'heldout'):
            self.assertNotIn(word, stdout)
        rows, unparsed, _ = parse_table(stdout)
        self.assertEqual(unparsed, [])
        self.assertEqual(rows, {(lookalike, 'base_fn'): (1, '-'), (lookalike, 'added_fn'): (2, 'new'),
                                ('pkg/mod.py', 'plain'): (1, '-')})
        self.assertEqual(stdout.splitlines()[-1], '# files=2 functions=3 changed=1 unparsed=0')
        log = json.loads(log_path.read_text())
        opens = [item[1] for item in log if item[0] == 'open']
        self.assertTrue(any(path.endswith(lookalike) for path in opens), 'hook saw no open of the lookalike')
        for path in opens:
            self.assertNotIn('/variants/h', path)
            self.assertNotIn('/heldout/', path)
        calls = [item[1] for item in log if item[0] == 'popen' and item[1] and os.path.basename(item[1][0]) == 'git']
        self.assertTrue(calls, 'hook saw no git call')
        for argv in calls:
            self.assertTrue(self.restricted(argv), argv)

    @staticmethod
    def restricted(argv):
        """Return true when a Git call cannot read a reserved path."""
        index, subcommand = 1, None
        while index < len(argv):
            token = argv[index]
            if token in ('-C', '-c'):
                index += 2
            elif token.startswith('-'):
                index += 1
            else:
                subcommand = token
                break
        if subcommand == 'rev-parse':
            return True
        rest = argv[index + 1:]
        if '--' in rest:
            specs = rest[rest.index('--') + 1:]
            if (any(spec.startswith(':(exclude') and 'variants/h' in spec for spec in specs)
                    and any(spec.startswith(':(exclude') and 'heldout' in spec for spec in specs)):
                return True
        if subcommand == 'show':
            targets = [token for token in rest if ':' in token and not token.startswith('-')]
            return bool(targets) and all(
                not re.search(r'(^|/)variants/h|(^|/)heldout/', target.split(':', 1)[1]) for target in targets)
        return False

    def test_missing_and_renamed_working_tree_files_are_skipped(self):
        body = 'def moved_fn(a):\n    if a:\n        return 1\n    return 0\n'
        root = self.fixture({'a.py': body, 'b.py': 'def keep():\n    return 1\n', 'gone.py': 'def lost():\n    return 1\n'})
        os.remove(str(root / 'gone.py'))
        os.rename(str(root / 'a.py'), str(root / 'renamed.py'))
        git(root, 'add', 'renamed.py')
        code, stdout, stderr = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root)
        self.assertEqual((code, stderr), (0, ''))
        rows, unparsed, _ = parse_table(stdout)
        self.assertEqual(rows, {('b.py', 'keep'): (1, '-'), ('renamed.py', 'moved_fn'): (2, '-')})
        self.assertEqual(unparsed, [])
        self.assertEqual(stdout.splitlines()[-1], '# files=2 functions=2 changed=0 unparsed=0')

    def test_repository_subdirectory_is_refused_without_reading_reserved_files(self):
        reserved = 'eval/scenarios/s99/variants/h1/oracle/check.py'
        hidden = 'docs/plans/x/heldout/y.py'
        files = {'eval/plain.py': 'def ok():\n    return 1\n', reserved: 'def secret():\n    return 1\n',
                 hidden: 'def hidden():\n    return 1\n'}
        root = self.fixture(files)
        write(root, {reserved: 'def secret():\n    return 2\n'})
        log_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(log_dir), True)
        for sub in ('eval', 'docs'):
            for extra in ((), ('--base', 'HEAD')):
                with self.subTest(sub=sub, extra=extra):
                    log_path = log_dir / 'log.json'
                    code, stdout, stderr = self.run_tool('--repo', str(root / sub), *extra, root=root,
                                                         wrapper_log=log_path)
                    self.assertEqual((code, stdout), (2, ''))
                    self.assertRegex(stderr, r'\Aerror: [^\n]+\n\Z')
                    for item in json.loads(log_path.read_text()):
                        if item[0] == 'open':
                            self.assertNotIn('/variants/h', item[1])
                            self.assertNotIn('/heldout/', item[1])
        link = Path(os.path.realpath(tempfile.mkdtemp())) / 'link'
        self.addCleanup(shutil.rmtree, str(link.parent), True)
        os.symlink(str(root), str(link))
        code, stdout, _ = self.run_tool('--repo', str(link), '--base', 'HEAD', root=root)
        self.assertEqual(code, 0)
        self.assertEqual(parse_table(stdout)[0], {('eval/plain.py', 'ok'): (1, '-')})

    def test_deeply_nested_source_does_not_stop_the_report(self):
        deep = 'def deep():\n    return ' + '-' * 3000 + '1\n\n\ndef after():\n    return 1\n'
        root = self.fixture({'deep.py': deep, 'other.py': 'def other():\n    return 1\n'})
        write(root, {'deep.py': deep.replace('return 1\n', 'return 2\n'),
                     'other.py': 'def other():\n    return 2\n'})
        code, stdout, stderr = self.run_tool('--repo', str(root), root=root)
        self.assertEqual((code, stderr), (0, ''))
        rows, unparsed, _ = parse_table(stdout)
        self.assertEqual(rows, {('deep.py', 'deep'): (1, '-'), ('deep.py', 'after'): (1, '-'),
                                ('other.py', 'other'): (1, '-')})
        self.assertEqual(unparsed, [])
        code, stdout, stderr = self.run_tool('--repo', str(root), '--base', 'HEAD', root=root)
        self.assertEqual((code, stderr), (0, ''))
        rows, unparsed, _ = parse_table(stdout)
        self.assertEqual(rows, {('other.py', 'other'): (1, 'changed')})
        self.assertEqual(unparsed, [('deep.py', 'not valid source')])
        self.assertEqual(stdout.splitlines()[-1], '# files=2 functions=1 changed=1 unparsed=1')

    def test_exit_status_ignores_the_complexity_value(self):
        source = 'def big(a):\n' + ''.join('    if a == %d:\n        return %d\n' % (i, i) for i in range(300))
        root = self.fixture({'big.py': source})
        code, stdout, stderr = self.run_tool('--repo', str(root), root=root)
        self.assertEqual((code, stderr), (0, ''))
        rows, _, _ = parse_table(stdout)
        self.assertEqual(rows, {('big.py', 'big'): (301, '-')})


if __name__ == '__main__':
    unittest.main()
