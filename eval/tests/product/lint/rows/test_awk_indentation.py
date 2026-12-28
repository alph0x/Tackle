"""Up to three leading spaces still open a fence or a field, with the same bytes under every installed AWK."""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from eval.support.lint import ROW_SOURCE, run_lint_row, write_files  # noqa: E402

SOURCE = ROW_SOURCE.read_bytes()
BOARD = ('Schema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
         '|---|---|---|---|---|---|\n| T-0001 | Work | tasks/T-0001.md | none | Complete | reports/T-0001-report.md |\n')
BRIEF = '# Task T-0001 — Work\n'
BRIEF_PATH = 'docs/plans/demo/tasks/T-0001.md'
DIGEST = hashlib.sha256(BRIEF.encode()).hexdigest()
AWKS = {}
MARKS = {}


def setUpModule():
    temporary = tempfile.TemporaryDirectory(prefix='tackle-awk-variants-')
    unittest.addModuleCleanup(temporary.cleanup)
    for name, command in (('system', ['awk']), ('gawk', ['gawk']), ('mawk', ['mawk']),
                          ('original-awk', ['original-awk']), ('busybox', ['busybox', 'awk'])):
        path = shutil.which(command[0])
        if not path or subprocess.run([path, *command[1:], 'BEGIN{}'], capture_output=True).returncode:
            continue
        wrapper = Path(temporary.name) / name / 'awk'
        wrapper.parent.mkdir()
        MARKS[name] = wrapper.parent / 'ran'
        wrapper.write_text('#!/bin/sh\n: > %s\nexec %s "$@"\n' % (
            shlex.quote(str(MARKS[name])), ' '.join(map(shlex.quote, [path, *command[1:]]))))
        wrapper.chmod(0o755)
        AWKS[name] = str(wrapper.parent) + os.pathsep + os.environ['PATH']


def fenced(pad, line):
    return '%s```\n%s\n%s```\n' % (pad, line, pad)


class IndentationTests(unittest.TestCase):
    def check(self, row, files, expected, code=0):
        with tempfile.TemporaryDirectory(prefix='tackle-awk-indent-') as temporary:
            write_files(Path(temporary) / 'docs/plans/demo', files)
            for name, path in AWKS.items():
                with self.subTest(awk=name):
                    result = run_lint_row(temporary, row, slug='demo', source=SOURCE,
                                          env=dict(os.environ, PATH=path))
                    self.assertEqual((result.returncode, result.stdout.decode(), result.stderr),
                                     (code, expected, b''))

    def fence_cases(self, row, files, inside, outside, code=0):
        """files(pad) holds a fence indented by pad; `inside` is the output when the fence is one."""
        for spaces in range(5):
            with self.subTest(spaces=spaces):
                output, status = (inside, 0) if spaces < 4 else (outside, code)
                self.check(row, files(' ' * spaces), output, status)

    def test_every_installed_awk_runs_a_row(self):
        for mark in MARKS.values():
            mark.unlink(missing_ok=True)
        self.check(13, {'history.md': '# History\n'}, '')
        for name, mark in MARKS.items():
            with self.subTest(awk=name):
                self.assertTrue(mark.exists())
        print('\nAWK used: ' + ' '.join(name for name, mark in MARKS.items() if mark.exists()),
              file=sys.stderr, flush=True)

    def test_row_9_skips_a_corridor_in_an_indented_fence(self):
        self.fence_cases(9, lambda pad: {'tasks/T-0001.md': BRIEF + fenced(pad, '**Corridor**: files=a')},
                         '', 'corridor missing invariants budget review verification: %s\n' % BRIEF_PATH)

    def test_row_9_reads_an_indented_corridor_as_an_unindented_one(self):
        complete = 'files=a; invariants=b; budget=1; review=c; verification=d'
        missing = 'corridor missing invariants budget review verification: %s\n' % BRIEF_PATH
        for spaces in range(5):
            for bullet in ('', '- '):
                for value, output in ((complete, ''), ('files=a', missing)):
                    with self.subTest(spaces=spaces, bullet=bullet, value=value):
                        line = '%s%s**Corridor**: %s\n' % (' ' * spaces, bullet, value)
                        self.check(9, {'tasks/T-0001.md': BRIEF + line}, output if spaces < 4 else '')

    def test_row_13_skips_a_heading_in_an_indented_fence(self):
        self.fence_cases(13, lambda pad: {'history.md': '# History\n\n' + fenced(pad, '## Notes')},
                         '', 'undated heading: ## Notes\n')

    def closed(self, report='', **extra):
        files = {'task-board.md': BOARD, 'tasks/T-0001.md': BRIEF, 'reports/T-0001-report.md': report}
        files.update({name + '.md': text for name, text in extra.items()})
        return files

    def test_row_14_skips_a_decision_in_an_indented_fence(self):
        report = '**Brief sha256**: %s\n**Brief erratum**: D-0001 · sha256 %s\n' % (DIGEST, DIGEST)
        for spaces in range(5):
            with self.subTest(spaces=spaces):
                decisions = fenced(' ' * spaces, '## D-0001 · active')
                self.check(14, self.closed(report, decisions=decisions),
                           'erratum without decision: T-0001 D-0001\n' if spaces < 4 else '')

    def test_row_14_skips_a_report_record_in_an_indented_fence(self):
        self.fence_cases(14, lambda pad: self.closed(fenced(pad, '**Brief sha256**: bad')),
                         '', 'malformed brief hash: T-0001\n')

    def test_row_14_skips_a_history_record_in_an_indented_fence(self):
        self.fence_cases(14, lambda pad: self.closed(history=fenced(pad, 'Brief sha256 T-0001: bad')),
                         '', 'malformed brief hash: T-0001\n')

    def test_row_16_ignores_an_approval_in_an_indented_fence(self):
        ledger = b'# Usage\n'
        digest = hashlib.sha256(ledger).hexdigest()
        blob = hashlib.sha1(b'blob %d\0' % len(ledger) + ledger).hexdigest()
        commit = 'a' * 40
        record = ('Schema: tackle-usage-prefix/1\nLedger: resource-usage.md\nBytes: %d\nSHA-256: %s\n'
                  'Evidence: %s evidence\nGit blob: %s\nDecision: D-0001\n' % (len(ledger), digest, commit, blob))
        approval = ('Approved usage prefix: resource-usage.md %d bytes sha256 %s (adoption commit %s, evidence).'
                    % (len(ledger), digest, commit))
        void = ('row16: usage prefix: decision D-0001 is not an active decision holding the approval line; '
                'exemption void\n')
        for spaces in range(5):
            with self.subTest(spaces=spaces):
                files = {'resource-usage.md': ledger.decode(), 'resource-usage.prefix': record,
                         'decisions.md': '## D-0001 · active\n\n' + fenced(' ' * spaces, approval)}
                self.check(16, files, void if spaces < 4 else '', 1 if spaces < 4 else 0)

    def test_row_17_skips_a_remains_line_in_an_indented_fence(self):
        def files(pad):
            report = fenced(pad, '**Remains**: bogus') + '**Remains**: none\n'
            return self.closed(report, history='# History\n')
        self.fence_cases(17, files, '', 'row17: T-0001 has a malformed Remains line: **Remains**: bogus\n')


if __name__ == '__main__':
    unittest.main()
