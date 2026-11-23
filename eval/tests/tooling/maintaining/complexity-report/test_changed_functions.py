import ast
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
HELPER = ROOT / 'maintaining/changed_functions.py'
ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
UNKNOWN_BASE = '0123456789abcdef0123456789abcdef01234567'

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location('changed_functions_under_test', HELPER)
helper = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helper)

NESTED_SOURCE = '''class A:
    def m(self):
        pass

    class B:
        def n(self):
            pass


def outer():
    def inner():
        def deep():
            pass

    class Local:
        def lm(self):
            pass


if True:
    def dup():
        pass
else:
    def dup():
        pass


async def dup():
    pass
'''


def git(cwd, *arguments):
    command = ['git', '-c', 'user.name=fixture', '-c', 'user.email=fixture@invalid',
               '-c', 'commit.gpgsign=false', *arguments]
    return subprocess.run(command, cwd=str(cwd), env=ENV, check=True, capture_output=True, text=True).stdout


def write(root, files):
    for relative, content in files.items():
        path = Path(root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())


class HelperContract(unittest.TestCase):
    def fixture(self, files):
        root = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, str(root), True)
        write(root, files)
        git(root, 'init', '-q')
        git(root, 'add', '-A')
        git(root, 'commit', '-q', '-m', 'base')
        return root

    def digest(self, source):
        return helper.function_digest(next(iter(helper.iter_functions(ast.parse(source))))[1])

    def test_qualnames_follow_python_convention_in_source_order(self):
        names = [name for name, _ in helper.iter_functions(ast.parse(NESTED_SOURCE))]
        self.assertEqual(names, ['A.m', 'A.B.n', 'outer', 'outer.<locals>.inner',
                                 'outer.<locals>.inner.<locals>.deep', 'outer.<locals>.Local.lm',
                                 'dup', 'dup#2', 'dup#3'])
        kinds = [type(node).__name__ for _, node in helper.iter_functions(ast.parse(NESTED_SOURCE))]
        self.assertEqual(kinds[-1], 'AsyncFunctionDef')

    def test_digest_ignores_layout_and_sees_every_part_of_the_function(self):
        base = 'def f(a: int) -> int:\n    """doc"""\n    return a + 1\n'
        digest = self.digest(base)
        self.assertRegex(digest, r'\A[0-9a-f]{64}\Z')
        reformatted = '\n\n# lead\ndef f(a: int) -> int:\n    """doc"""\n    # note\n    return (a +\n            1)\n'
        self.assertEqual(self.digest(reformatted), digest)
        for variant in ('def f(a: int) -> int:\n    """doc"""\n    return a + 2\n',
                        'def f(a: int) -> int:\n    """other"""\n    return a + 1\n',
                        'def f(a: str) -> int:\n    """doc"""\n    return a + 1\n',
                        'def f(a: int) -> str:\n    """doc"""\n    return a + 1\n',
                        '@staticmethod\ndef f(a: int) -> int:\n    """doc"""\n    return a + 1\n',
                        'def g(a: int) -> int:\n    """doc"""\n    return a + 1\n'):
            with self.subTest(variant=variant):
                self.assertNotEqual(self.digest(variant), digest)

    def test_reserved_predicate_matches_both_patterns_at_any_depth(self):
        for path in ('eval/scenarios/s/variants/h1/x.py', 'eval/scenarios/s/variants/hold/a/b.py',
                     'docs/plans/p/heldout/a.py', 'vendor/eval/scenarios/s/variants/h2/x.py',
                     'vendor/docs/plans/p/heldout/deep/y.py'):
            with self.subTest(path=path):
                self.assertTrue(helper.is_reserved(path))
        for path in ('eval/scenarios/s/variants/dx/x.py', 'eval/scenarios/s/variants/x.py',
                     'eval/scenarios/s/h1/x.py', 'docs/plans/p/heldout.py', 'docs/plans/p/notes/heldout/x.py',
                     'maintaining/changed_functions.py'):
            with self.subTest(path=path):
                self.assertFalse(helper.is_reserved(path))

    def test_tracked_files_leave_out_reserved_paths_and_other_types(self):
        files = {'a.py': 'x = 1\n', 'pkg/b.py': 'x = 2\n', 'notes.txt': 'text\n',
                 'eval/scenarios/s/variants/h1/oracle.py': 'x = 3\n',
                 'docs/plans/p/heldout/y.py': 'x = 4\n',
                 'vendor/eval/scenarios/s/variants/h2/z.py': 'x = 5\n',
                 'eval/scenarios/s/variants/dx/ok.py': 'x = 6\n'}
        root = self.fixture(files)
        self.assertEqual(helper.tracked_python_files(root),
                         ['a.py', 'eval/scenarios/s/variants/dx/ok.py', 'pkg/b.py'])

    def test_changes_have_kind_position_and_sorted_order(self):
        base = ('def keep(a):\n    return a\n\n\ndef edit(a):\n    return a\n\n\ndef gone(a):\n    return a\n')
        work = ('def keep(a):\n    return a\n\n\ndef edit(a):\n    return a + 1\n\n\ndef fresh():\n    x = 1\n    return x\n')
        root = self.fixture({'z.py': base, 'a.py': base, 'bad.py': 'x = 1\n', 'binary.py': 'x = 1\n'})
        write(root, {'z.py': work, 'a.py': work, 'bad.py': 'def broken(:\n', 'binary.py': b'x = "\xff"\n'})
        result = helper.changed_functions(root, 'HEAD')
        self.assertEqual(result.changes, [
            helper.Change('a.py', 'edit', 5, 6, 'changed'), helper.Change('a.py', 'fresh', 9, 11, 'new'),
            helper.Change('z.py', 'edit', 5, 6, 'changed'), helper.Change('z.py', 'fresh', 9, 11, 'new')])
        self.assertEqual(result.unparsed, [('bad.py', 'syntax error at line 1'), ('binary.py', 'not valid source')])

    def test_subdirectory_of_a_work_tree_raises_base_error(self):
        root = self.fixture({'sub/a.py': 'def f():\n    return 1\n',
                             'sub/eval/scenarios/s/variants/h1/x.py': 'def g():\n    return 1\n'})
        write(root, {'sub/a.py': 'def f():\n    return 2\n'})
        self.assertEqual(helper.tracked_python_files(root),
                         ['sub/a.py'])
        with self.assertRaises(helper.BaseError):
            helper.tracked_python_files(root / 'sub')
        with self.assertRaises(helper.BaseError):
            helper.changed_functions(root / 'sub', 'HEAD')
        self.assertEqual([change.path for change in helper.changed_functions(root, 'HEAD').changes], ['sub/a.py'])

    def test_deeply_nested_syntax_does_not_raise(self):
        deep = 'def deep():\n    return ' + '-' * 3000 + '1\n\n\ndef after():\n    return 1\n'
        names = [name for name, _ in helper.iter_functions(ast.parse(deep))]
        self.assertEqual(names, ['deep', 'after'])
        root = self.fixture({'deep.py': deep})
        write(root, {'deep.py': deep.replace('return 1\n', 'return 2\n')})
        result = helper.changed_functions(root, 'HEAD')
        self.assertEqual((result.changes, result.unparsed), ([], [('deep.py', 'not valid source')]))

    def test_bad_base_or_repository_raises_base_error(self):
        root = self.fixture({'a.py': 'x = 1\n'})
        plain = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, str(plain), True)
        write(plain, {'a.py': 'x = 1\n'})
        self.assertTrue(issubclass(helper.BaseError, ValueError))
        for base in (UNKNOWN_BASE, '', '-x', 'no-such-branch'):
            with self.subTest(base=base):
                with self.assertRaises(helper.BaseError):
                    helper.changed_functions(root, base)
        os.environ['GIT_CEILING_DIRECTORIES'] = str(plain.parent)
        self.addCleanup(os.environ.pop, 'GIT_CEILING_DIRECTORIES', None)
        with self.assertRaises(helper.BaseError):
            helper.tracked_python_files(plain)
        with self.assertRaises(helper.BaseError):
            helper.changed_functions(plain, 'HEAD')


if __name__ == '__main__':
    unittest.main()
