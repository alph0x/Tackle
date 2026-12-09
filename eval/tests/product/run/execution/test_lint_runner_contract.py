"""Pin lint_runner.py's refusals, accepted inputs, destination layout, receipts and exit status."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_isolated_veracity as shared

CAPTURE, LINT, SOURCE, SHA, NS = shared.CAPTURE, shared.LINT, shared.SOURCE, shared.SHA, shared.NS
BOARD = ('Schema: tackle-workspace/5\n\n'
         '| Task | What | Brief | Depends on | Status | Verification |\n'
         '|---|---|---|---|---|---|\n'
         '| T-A | Work | tasks/T-A.md | none | Draft | pending |\n')


class LintRunnerContract(unittest.TestCase):
    setUp, config, run_runner = (shared.LintSourcePin.setUp, shared.LintSourcePin.config,
                                 shared.LintSourcePin.run_runner)
    snapshot, assert_nothing_written = shared.LintSourcePin.snapshot, shared.LintSourcePin.assert_nothing_written

    def inproc(self, config, **patched):
        (self.root/'docs/plans/demo/plan.md').write_text('T-A\n')
        (self.root/'docs/plans/demo/task-board.md').write_text(BOARD)
        (self.root/'lint.json').write_text(json.dumps(config))
        out, here = io.StringIO(), os.getcwd()
        os.chdir(self.root)
        try:
            with contextlib.redirect_stdout(out), mock.patch.multiple(shared._module, **patched):
                code = shared._module.main(['lint_runner.py', 'lint.json'])
        finally:
            os.chdir(here)
        return code, json.loads((self.root/out.getvalue().strip()).read_text())

    def summary(self, run):
        path = Path(run.stdout.decode().strip())
        return path, json.loads((self.root/path).read_text())

    def test_refusals_name_reasons(self):
        rows = b'invalid selected rows'
        for change, text in [(dict(timeout_seconds=0), b'timeout_seconds must be a finite positive number'),
                             (dict(rows=[]), rows), (dict(rows=[12, 12]), rows), (dict(rows=[99]), rows),
                             (dict(workspace='docs/plans/missing'), b'authorized workspace must already exist'),
                             (dict(slug='Demo!'), b'invalid slug')]:
            with self.subTest(change=change):
                run = self.run_runner(self.config(**change))
                self.assertEqual((run.returncode, run.stdout, run.stderr), (1, b'', b'ValueError: ' + text + b'\n'))
                self.assert_nothing_written()

    def test_positive_timeouts_accepted(self):
        for timeout in (1, 2.5):
            with self.subTest(timeout=timeout):
                run = self.run_runner(self.config(timeout_seconds=timeout))
                self.assertEqual((b'timeout_seconds' in run.stderr, self.summary(run)[1]['total']), (False, 1))

    def test_direct_callers_get_named_errors(self):
        bad, dup, sha = b'ROW_1 = (\n', b'ROW_1 = 1\nROW_1 = 2\n', lambda b: hashlib.sha256(b).hexdigest()
        for call, text in [(('canonical_rows', SOURCE, '0'*64, 'demo'), 'canonical source revision changed'),
                           (('canonical_rows', SOURCE, SHA, 'Demo!'), 'invalid slug'),
                           (('canonical_rows', bad, sha(bad), 'demo'), 'malformed row source'),
                           (('canonical_rows', dup, sha(dup), 'demo'), 'duplicate or malformed row'),
                           (('lint_verdict', 22, {}, b'', b''), 'unknown row')]:
            with self.subTest(text=text), self.assertRaises(ValueError) as caught:
                NS[call[0]](*call[1:])
            self.assertEqual(str(caught.exception), text)

    def test_destination_layout(self):
        config = self.config(destination='out/nested/root')
        config.pop('workspace')
        path = self.summary(self.run_runner(config))[0]
        self.assertEqual(path.parent.parent, self.root/'out/nested/root/evidence')
        self.assertTrue(path.parent.name.startswith('lint-'))
        (self.root/'docs/plans/demo/evidence').mkdir()
        run = self.run_runner(self.config())
        self.assertEqual(self.summary(run)[1]['total'], 1)

    def test_records_declare_required_inputs(self):
        row = self.summary(self.run_runner(self.config()))[1]['rows']['12']['observation']
        record = json.loads((self.root/row/'result.json').read_text())
        for glob in ('lint.json', str(Path(row).parent.parent/'lint.py'), 'lint_runner.py', 'capture.py'):
            self.assertIn(dict(glob=glob, required=True), record['selectors'])

    def test_failed_capture_is_error(self):
        run = self.run_runner(self.config(selectors=[dict(glob='docs/plans/demo/absent/*.md', required=True)]))
        row = self.summary(run)[1]['rows']['12']
        self.assertEqual((run.returncode, row['verdict'], row['capture_exit'], row['observation']), (1, 'ERROR', 1, None))

    def test_completeness_and_exit(self):
        config = self.config()
        config.pop('rows')
        warn = lambda src, sha, slug, row, *rest: 'WARN' if row in (8, 13, 15, 20, 21) else 'PASS'
        code, summary = self.inproc(config, captured_lint_verdict=warn)
        self.assertEqual((code, summary['total'], summary['passed'], summary['complete']), (0, 21, 16, True))
        for rows in ([12], [8]):
            code, summary = self.inproc(self.config(rows=rows), captured_lint_verdict=warn)
            self.assertEqual((code, summary['complete']), (0, False))

    def test_capture_stderr_or_foreign_program(self):
        real = subprocess.run

        def noisy(*args, **kwargs):
            done = real(*args, **kwargs)
            return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr + b'w\n')

        def foreign(*args, **kwargs):
            done = real(*args, **kwargs)
            path = Path(done.stdout.decode().strip()).parent/'result.json'
            record = json.loads(path.read_text())
            record['program']['path'] = str(self.outside/'capture.py')
            path.write_text(json.dumps(record))
            return done
        for run, want in ((noisy, (1, 'ERROR')), (real, (0, 'PASS')), (foreign, (1, 'ERROR'))):
            code, summary = self.inproc(self.config(), subprocess=types.SimpleNamespace(run=run))
            self.assertEqual((code, summary['rows']['12']['verdict']), want)


if __name__ == '__main__':
    unittest.main()
