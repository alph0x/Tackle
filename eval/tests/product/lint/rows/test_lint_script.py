"""The lint script runs each row exactly as its compiled program, and its exit status is the row's verdict.

`scripts/lint.py --row N <slug>` must give the stdout and stderr of `sh -c` on row N's program, on clean, failing
and refused workspaces, and exit with the verdict the shipped `lint_verdict` gives that run: 0 PASS, 1 FAIL,
3 WARN, 2 ERROR. So a row that prints a finding never exits 0, and a silent passing row exits 0, row 5 included,
whose program exits 1. Without `--row` it prints each row's output under a `row N` header, names every row that did
not pass on a `lint: row N <verdict>` line, ends with `lint: K/21 rows silent`, and exits 0 only when every row
passed, 3 when the others only warned, and 1 otherwise. A bad slug or usage exits 2 and runs nothing. The path of the
initiative's folder under `docs/plans/` of the current directory reads like its name. Reuses
test_lint_rows.py's fixtures and compiled rows (``materialize``/``rows()``). Its grid tests exercise
`status_verdict` from scripts/lint_runner.py, the reader of this status.
"""
import importlib.util
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_lint_rows as base

SCRIPT = base.INSTALL / 'scripts/lint.py'
STATUS = {'PASS': 0, 'FAIL': 1, 'ERROR': 2, 'WARN': 3}
USAGE = b'usage: python3 -I <skill>/scripts/lint.py [--row N] <slug or docs/plans/slug>\n'


def outcome(child):
    return child.returncode, child.stdout, child.stderr


def script(root, *args):
    return subprocess.run([sys.executable, '-I', str(SCRIPT), *args], cwd=root, capture_output=True, timeout=120)


def load_lint():
    spec = importlib.util.spec_from_file_location('tackle_lint_script', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(child):
    return dict(child_exit=child.returncode, timeout=False, launch_error=None,
                signal=(-child.returncode if child.returncode < 0 else None),
                inputs_stable=True, artifacts_present=True)


def shipped_verdict(number, child):
    return base.NAMESPACE['lint_verdict'](number, record(child), child.stdout, child.stderr)


class LintScriptTests(unittest.TestCase):
    def workspace(self, name, fixture_base=None):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-lint-script-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        root.mkdir()
        base.materialize(root, name, fixture_base)
        return root

    def row_status(self, root, number):
        """Script (streams, exit, status_verdict) against direct (streams, expected exit, lint_verdict); no assertion."""
        direct = subprocess.run(['sh', '-c', base.rows()[number]['command'].decode()], cwd=root,
                                capture_output=True, timeout=120)
        ran = script(root, '--row', str(number), base.SLUG)
        verdict = shipped_verdict(number, direct)
        read = base.NAMESPACE['status_verdict'](number, record(ran), ran.stdout, ran.stderr)
        return ((ran.stdout, ran.stderr, ran.returncode, read), (direct.stdout, direct.stderr, STATUS[verdict], verdict),
                verdict)

    def test_row_mode_exits_zero_for_every_silent_row_on_a_clean_workspace(self):
        # No subTest: a failure inside a subTest is not read as a kill by the mutation tool.
        problems = []
        for fixture, fixture_base in base.PASSES:
            root = self.workspace(fixture, fixture_base)
            for number in base.published_row_ids():
                observed, expected, verdict = self.row_status(root, number)
                if observed != expected or (verdict, observed[2]) != ('PASS', 0):
                    problems.append((fixture, number, verdict, observed))
        self.assertEqual(problems, [])

    def test_row_mode_never_exits_zero_on_a_finding_or_refusal(self):
        problems, seen = [], set()
        for fixture, fixture_base, number, fragment, expected_verdict in base.FAILS:
            observed, expected, verdict = self.row_status(self.workspace(fixture, fixture_base), number)
            if (observed != expected or fragment.encode() not in observed[0] + observed[1]
                    or verdict != expected_verdict or observed[2] in (0, None)):
                problems.append((fixture, number, verdict, observed))
            seen.add(number)
        self.assertEqual(problems, [])
        self.assertEqual(seen, set(base.published_row_ids()))

    def test_row_mode_gives_a_warn_row_its_own_status(self):
        observed, expected, verdict = self.row_status(self.workspace('fail-13', 'pass-full'), 13)
        self.assertEqual(observed, expected)
        self.assertEqual((verdict, observed[2]), ('WARN', 3))
        self.assertTrue(observed[0])

    def test_all_rows_mode_reports_each_row_and_exits_zero_on_a_clean_workspace(self):
        ran = script(self.workspace('pass-full'), base.SLUG)
        self.assertEqual((ran.returncode, ran.stderr), (0, b''))
        lines = ran.stdout.decode().splitlines()
        self.assertEqual(lines, ['row %d' % number for number in range(1, 22)] + ['lint: 21/21 rows silent'])

    def test_all_rows_mode_exits_one_and_names_a_failing_row(self):
        finding = next(expected for fixture, _, _, expected, _ in base.FAILS if fixture == 'fail-2')
        ran = script(self.workspace('fail-2', 'pass-full'), base.SLUG)
        self.assertEqual(ran.returncode, 1)
        text = ran.stdout.decode()
        self.assertIn('row 2\n' + finding + '\n', text)
        self.assertTrue(text.endswith('\nlint: row 2 FAIL\nlint: 20/21 rows silent\n'), text)

    def test_all_rows_mode_exits_three_on_a_warn_finding_alone(self):
        ran = script(self.workspace('fail-15', 'pass-full'), base.SLUG)
        self.assertEqual(ran.returncode, 3, ran.stdout + ran.stderr)
        self.assertTrue(ran.stdout.decode().endswith('\nlint: row 15 WARN\nlint: 20/21 rows silent\n'), ran.stdout)

    def test_a_bad_slug_or_usage_exits_two_and_runs_no_row(self):
        root = self.workspace('pass-full')
        observed = [(args, script(root, *args)) for args in (['../demo'], ['demo; touch hit'], [], ['--row', '22', 'demo'],
                                                               ['--row', 'x', 'demo'], ['--row', '1'])]
        self.assertEqual([(args, ran.returncode, ran.stdout) for args, ran in observed],
                         [(args, 2, b'') for args, _ in observed])
        self.assertEqual([(args, ran.stderr) for args, ran in observed[:2]],
                         [(['../demo'], b"lint: invalid slug '../demo'\n" + USAGE),
                          (['demo; touch hit'], b"lint: invalid slug 'demo; touch hit'\n" + USAGE)])
        self.assertFalse((root / 'hit').exists())

    def test_the_verdict_follows_the_documented_row_contract(self):
        # scripts/lint.py docstring: a row passes with no stderr, an allowed exit (0; 0 or 1 for rows 5, 6, 11,
        # 15 and 16), no output, and exit 1 for row 5 or 0 for any other row except 15; output under those
        # conditions is WARN for rows 8, 13, 15, 20 and 21 and FAIL otherwise; anything else is ERROR.
        lint = load_lint()
        cases = [
            (1, 0, b'', b'', 'PASS'), (1, 0, b'', b'noise\n', 'ERROR'), (1, 1, b'', b'', 'ERROR'),
            (1, 1, b'finding\n', b'', 'ERROR'), (2, 0, b'finding\n', b'', 'FAIL'), (5, 1, b'', b'', 'PASS'),
            (5, 0, b'', b'', 'ERROR'), (5, 0, b'finding\n', b'', 'FAIL'), (6, 1, b'', b'', 'ERROR'),
            (6, 1, b'finding\n', b'', 'FAIL'), (8, 0, b'warn\n', b'', 'WARN'), (13, 0, b'warn\n', b'', 'WARN'),
            (13, 2, b'', b'', 'ERROR'), (15, 0, b'warn\n', b'', 'WARN'), (15, 1, b'warn\n', b'', 'WARN'),
            (15, 1, b'', b'', 'PASS'), (15, 0, b'', b'', 'PASS'), (16, 0, b'', b'', 'PASS'),
            (20, 0, b'warn\n', b'', 'WARN'), (21, 0, b'warn\n', b'', 'WARN'), (15, 1, b'warn\n', b'x', 'ERROR'),
            (17, -9, b'', b'', 'ERROR'),
        ]
        problems = [(number, code, stdout, stderr) for number, code, stdout, stderr, expected in cases
                    if lint.verdict(number, code, stdout, stderr) != expected
                    or bool(lint.passes(number, code, stdout, stderr)) != (expected in ('PASS', 'WARN'))]
        # Every row on a grid of exits and streams: the script's verdict is the shipped lint_verdict.
        for number in range(1, 22):
            for code in (-9, 0, 1, 2, 3):
                for stdout in (b'', b'finding\n'):
                    for stderr in (b'', b'noise\n'):
                        canonical = base.NAMESPACE['lint_verdict'](number, record(subprocess.CompletedProcess(
                            [], code, stdout, stderr)), stdout, stderr)
                        if lint.verdict(number, code, stdout, stderr) != canonical:
                            problems.append((number, code, stdout, stderr, canonical))
        self.assertEqual(problems, [])

    def test_status_verdict_reads_only_a_consistent_status_and_stream_pair(self):
        read = base.NAMESPACE['status_verdict']
        clean = dict(child_exit=0, timeout=False, launch_error=None, signal=None, inputs_stable=True,
                     artifacts_present=True)
        cases = [
            (5, {}, b'', b'', 'PASS'), (5, dict(child_exit=1), b'', b'', 'ERROR'),
            (2, dict(child_exit=1), b'finding\n', b'', 'FAIL'), (2, {}, b'finding\n', b'', 'ERROR'),
            (2, dict(child_exit=3), b'finding\n', b'', 'ERROR'), (13, dict(child_exit=3), b'warn\n', b'', 'WARN'),
            (13, dict(child_exit=1), b'warn\n', b'', 'ERROR'), (8, dict(child_exit=3), b'', b'', 'ERROR'),
            (1, dict(child_exit=2), b'', b'refused\n', 'ERROR'), (1, dict(child_exit=2), b'', b'', 'ERROR'),
            (1, {}, b'', b'noise\n', 'ERROR'), (1, dict(timeout=True), b'', b'', 'ERROR'),
            (1, dict(signal=9, child_exit=-9), b'', b'', 'ERROR'), (1, dict(launch_error='boom'), b'', b'', 'ERROR'),
            (1, dict(inputs_stable=False), b'', b'', 'ERROR'), (1, dict(artifacts_present=False), b'', b'', 'ERROR'),
            (1, dict(child_exit=False), b'', b'', 'ERROR'), (1, dict(timeout=None), b'', b'', 'ERROR'),
        ]
        problems = [(row, changes) for row, changes, stdout, stderr, expected in cases
                    if read(row, dict(clean, **changes), stdout, stderr) != expected]
        # Every row and status with one line of stdout: WARN only for a warn row's 3, FAIL only for another row's 1.
        for row in range(1, 22):
            for code in (0, 1, 2, 3):
                wanted = ('WARN' if code == 3 else 'ERROR') if row in (8, 13, 15, 20, 21) else (
                    'FAIL' if code == 1 else 'ERROR')
                if read(row, dict(clean, child_exit=code), b'line\n', b'') != wanted:
                    problems.append((row, code))
                if read(row, dict(clean, child_exit=code), b'', b'') != ('PASS' if code == 0 else 'ERROR'):
                    problems.append((row, code, 'silent'))
        self.assertEqual(problems, [])
        with self.assertRaisesRegex(ValueError, 'unknown row'):
            read(22, clean, b'', b'')

    def test_a_row_ended_by_a_signal_ends_the_script_with_that_signal(self):
        root = self.workspace('pass-full')
        fake = root.parent / 'bin' / 'sh'
        fake.parent.mkdir()
        fake.write_text('#!/bin/sh\nkill -TERM $$\n')
        fake.chmod(0o755)
        env = dict(os.environ, PATH=str(fake.parent) + os.pathsep + os.environ.get('PATH', ''))
        ran = subprocess.run([sys.executable, '-I', str(SCRIPT), '--row', '1', base.SLUG], cwd=root,
                             capture_output=True, timeout=120, env=env)
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (-signal.SIGTERM, b'', b''))
        ran = subprocess.run([sys.executable, '-I', str(SCRIPT), base.SLUG], cwd=root, capture_output=True,
                             timeout=120, env=env)
        named = [line for line in ran.stdout.decode().splitlines() if line.startswith('lint: row ')]
        self.assertEqual((ran.returncode, named), (1, ['lint: row %d ERROR' % number for number in range(1, 22)]))

    def test_a_usage_error_prints_the_usage_line(self):
        root = self.workspace('pass-full')
        cases = ([], ['--row', '22', 'demo'], ['--row', 'x', 'demo'], ['--row', '1'])
        observed = [(args, script(root, *args)) for args in cases]
        self.assertEqual([(args, ran.returncode, ran.stdout, ran.stderr) for args, ran in observed],
                         [(args, 2, b'', USAGE) for args in cases])

    def test_help_prints_the_usage_line_and_exits_zero(self):
        self.assertEqual(outcome(script(self.workspace('pass-full'), '--help')), (0, USAGE, b''))

    def assert_read_like_the_name(self, root, arguments):
        named = outcome(script(root, base.SLUG))
        self.assertEqual(named[0], 1, named)
        observed = [(argument, outcome(script(root, argument))) for argument in arguments]
        self.assertEqual(observed, [(argument, named) for argument in arguments])

    def test_a_relative_path_to_the_folder_reads_like_the_name(self):
        folder = 'docs/plans/' + base.SLUG
        self.assert_read_like_the_name(self.workspace('fail-2', 'pass-full'),
                                       [folder, folder + '/', './' + folder])

    def test_an_absolute_path_reads_like_the_name_also_through_a_linked_ancestor(self):
        root = self.workspace('fail-2', 'pass-full')
        link = root.parent / 'link'
        link.symlink_to(root, target_is_directory=True)
        self.assert_read_like_the_name(root, [str(root.resolve() / 'docs/plans' / base.SLUG),
                                              str(link / 'docs/plans' / base.SLUG)])

    def test_a_linked_initiative_folder_reads_like_its_name(self):
        root = self.workspace('fail-2', 'pass-full')
        folder = root / 'docs/plans' / base.SLUG
        folder.rename(root.parent / 'elsewhere')
        folder.symlink_to(root.parent / 'elsewhere', target_is_directory=True)
        self.assert_read_like_the_name(root, ['docs/plans/' + base.SLUG, str(folder)])

    def test_one_row_takes_the_path_too(self):
        root = self.workspace('fail-16-unsupported-lite', 'pass-lite')
        named = outcome(script(root, '--row', '16', base.SLUG))
        self.assertEqual(named[0], 1, named)
        self.assertEqual(outcome(script(root, '--row', '16', 'docs/plans/' + base.SLUG)), named)

    def test_any_other_path_is_refused_before_a_row_runs(self):
        root = self.workspace('pass-full')
        folder = 'docs/plans/' + base.SLUG
        foreign = str(self.workspace('pass-full') / folder)
        paths = [foreign, 'docs/plans', folder + '/tasks', '.', '..', folder + '\n', folder + '/../other',
                 'docs/plans/x/../' + base.SLUG, '../' + root.name + '/' + folder]
        observed = [(path, outcome(script(root, path))) for path in paths]
        self.assertEqual(observed, [(path, (2, b'', b'lint: invalid slug %s\n' % repr(path).encode() + USAGE))
                                    for path in paths])


if __name__ == '__main__':
    unittest.main()
