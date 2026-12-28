"""Run the shipped closure check on disposable workspaces and judge only its observable output.

Every case builds a repository root at run time (ids carry four digits, so no fixture spells a real id),
runs scripts/closure_check.py with its working directory at that root and an isolated temporary directory,
and asserts that nothing in the root changed and that no temporary root remains.
"""
import hashlib
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
SCRIPT = current_root(ROOT) / 'scripts/closure_check.py'

SLUG = 'demo'
TASK = 'T-%04d' % 10
OTHER = 'T-%04d' % 11
DECISION = 'D-%04d' % 1
OBLIGATION = 'O-%02d' % 1
RUN = 'run-a'
FAMILIES = ('eval/tests/one', 'eval/tests/two')
SOURCE = 'src/module.py'
NOTES = 'docs/plans/demo/notes.md'
HASH_LINE = '**Brief sha256**: '
REMAINS = '**Remains**: none'
USAGE_HEAD = ('# Resource usage\n\nSchema: tackle-observability/2\n\n'
              '| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |\n'
              '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def usage_row(run, event, task=TASK):
    return '| %s | %s | %s | Executor | demo | n/a | n/a | high | n/a | running | n/a | n/a | n/a | demo |\n' % (run, event, task)


class ClosureCheckCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='closure-check-case-')
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / 'repo'
        self.scratch = base / 'tmp'
        self.scratch.mkdir()
        self.ws = self.root / 'docs/plans' / SLUG
        (self.ws / 'reports').mkdir(parents=True)
        (self.ws / 'tasks').mkdir()
        self.put(SOURCE, 'print(1)\n')
        self.put(NOTES, 'notes\n')
        self.put('docs/plans/demo/AGENTS.md', '# Agents\n\n**Methodology: Tackle 10.8.0**\n')
        self.put('docs/plans/demo/plan.md', '# Plan — demo\n\n## 5. Task decomposition\n\n| Task | Responsibility |\n|---|---|\n| %s | Work |\n' % TASK)
        self.put('docs/plans/demo/decisions.md', '# Decisions\n\n## %s · Demo decision · ✅ active · 2026-09-24, session 1\n\n**Decision**: demo.\n' % DECISION)
        self.plain_history()
        self.put('docs/plans/demo/tasks/%s.md' % TASK, '# Task\n\nBrief text.\n')
        self.write_board('Checking')
        self.write_usage(USAGE_HEAD + usage_row(RUN, 'start') + usage_row(RUN, 'finish'))
        self.write_report()

    def put(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    @contextlib.contextmanager
    def subTest(self, *args, **kwargs):
        """Keep a failing case a failure of its test: mutation_check names a kill only from an unlabelled failure."""
        yield

    def write_board(self, status, obligations=False, before='', decorated=False, brief_cell=None):
        brief = brief_cell or ('`tasks/%s.md`' % TASK if decorated else 'tasks/%s.md' % TASK)
        text = ('# Task board — demo\n\nSchema: tackle-workspace/5\n\n' + before +
                '| Task | What | Brief | Depends on | Verification | Status |\n|---|---|---|---|---|---|\n'
                '| %s | Work | %s | none | reports/%s-report.md | %s |\n'
                '| %s | Later | tasks/%s.md | %s | pending | Draft |\n' % (TASK, brief, TASK, status, OTHER, OTHER, TASK))
        if obligations:
            text += ('\n<a id="obligations"></a>\n## Obligations\n\n'
                     '| Obligation | What | Owner | Trigger | State | Discharge check | Reference |\n|---|---|---|---|---|---|---|\n'
                     '| %s | Rotate the sample credential | owner | before the release | Open | the rotation record exists | |\n' % OBLIGATION)
        self.put('docs/plans/demo/task-board.md', text)

    def plain_history(self):
        self.put('docs/plans/demo/history.md', '# History\n\n## 2026-09-24 · session 1\n\n- Planned.\n')

    def write_usage(self, text):
        self.put('docs/plans/demo/resource-usage.md', text)

    def brief_sha(self):
        return sha((self.ws / ('tasks/%s.md' % TASK)).read_bytes())

    def write_report(self, remains=REMAINS, hash_value=None, extra='', fenced=False, fence='```'):
        lines = ['# %s report' % TASK, '', 'Reviewer: demo.', '']
        value = self.brief_sha() if hash_value is None else hash_value
        body = [HASH_LINE + value if value else '', remains, extra]
        if fenced:
            lines += [fence, *body, fence]
        else:
            lines += body
        self.put('docs/plans/demo/reports/%s-report.md' % TASK, '\n'.join(lines) + '\n')

    def file_sha(self, relative):
        path = self.root / relative
        return sha(path.read_bytes()) if path.is_file() else None

    def write_results(self, changed=(SOURCE,), families=FAMILIES, scope='selected families only', bind=True,
                      failed=(), name='results.json', **override):
        changed = list(changed)
        data = dict(passed=not failed, tests=6, complete=False, scope=scope,
                    selection=dict(phase='development', changed=changed, selected=list(families)),
                    suites=[dict(path=f, passed=f not in failed, tests=3) for f in families])
        if bind:
            data['changed_sha256'] = {p: self.file_sha(p) for p in changed}
        data.update(override)
        path = self.root / name
        path.write_text(json.dumps(data), encoding='utf-8')
        return data

    def snapshot(self):
        return {str(p.relative_to(self.root)): sha(p.read_bytes()) for p in sorted(self.root.rglob('*')) if p.is_file()}

    def run_check(self, *extra, task=TASK, results='results.json', slug=SLUG, tail=(), script=SCRIPT, env=None):
        before = self.snapshot()
        argv = [sys.executable, '-I', str(script)]
        if task:
            argv += ['--task', task]
        if results:
            argv += ['--results', results]
        argv += [*extra]
        if slug:
            argv.append(slug)
        argv += [*tail]
        env = dict(os.environ, TMPDIR=str(self.scratch), **(env or {}))
        child = subprocess.run(argv, cwd=self.root, capture_output=True, text=True, env=env, timeout=600)
        self.assertEqual(self.snapshot(), before, 'the check wrote to the repository or the workspace')
        self.assertEqual(list(self.scratch.iterdir()), [], 'a temporary root remains')
        return child

    def findings(self, child):
        out = []
        for line in child.stdout.splitlines():
            parts = line.split(':', 3)
            self.assertEqual(parts[0], 'closure_check', line)
            out.append((parts[1], parts[2], parts[3] if len(parts) > 3 else ''))
        return out

    def refusals(self, child):
        return [(code, detail) for kind, code, detail in self.findings(child) if kind == 'refused']

    def codes(self, child):
        return [code for code, _ in self.refusals(child)]

    def notes(self, child):
        return [(code, detail) for kind, code, detail in self.findings(child) if kind == 'note']

    def assert_ready(self, child):
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
        self.assertEqual(child.stderr, '')
        self.assertEqual(child.stdout.splitlines()[-1], 'closure_check:ready:' + TASK)
        self.assertEqual(self.refusals(child), [])

    def assert_refused(self, child, codes):
        self.assertEqual(child.returncode, 1, child.stdout + child.stderr)
        self.assertEqual(self.codes(child), codes, child.stdout)
        self.assertNotIn('closure_check:ready:', child.stdout)

    def obligation_workspace(self):
        self.write_board('Checking', obligations=True)
        self.put('docs/plans/demo/history.md',
                 '# History\n\n## 2026-09-24 · session 1\n\n- Opened %s.\n\n'
                 '### State snapshot (record current state when appending; never edit an older snapshot)\n'
                 '- Task state: %s Checking.\n- In flight: none.\n- Blocked on: nothing.\n- Resume from: close %s.\n\n'
                 '- Checkpoint: fixture state.\n- Active obligations: %s\n' % (OBLIGATION, TASK, TASK, OBLIGATION))
        self.write_report(remains='**Remains**: ' + OBLIGATION)


class ReadyAndRefusals(ClosureCheckCase):
    def test_c1_a_legitimate_closure_is_ready(self):
        self.write_results()
        child = self.run_check('--changed', SOURCE)
        self.assert_ready(child)
        self.assertEqual(self.notes(child), [])

    def test_c2_the_premature_closure_shape_is_refused_whole(self):
        self.write_report(remains='Remains: nothing', hash_value='')
        failed = FAMILIES + ('eval/tests/three', 'eval/tests/four')
        self.write_results(families=failed, failed=failed)
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['no-brief-sha256', 'no-remains', 'suite-failed', 'suite-failed', 'suite-failed',
                                    'suite-failed', 'results-failed', 'lint-row-14', 'lint-row-17'])
        self.assertEqual([d for c, d in self.refusals(child) if c == 'suite-failed'], list(failed))

    def test_c3_missing_results_are_refused(self):
        self.assert_refused(self.run_check('--changed', SOURCE), ['results-missing'])

    def test_c4_a_byte_appended_after_the_run_is_stale(self):
        self.write_results()
        with (self.root / SOURCE).open('a') as handle:
            handle.write('#')
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['results-stale'])
        self.assertEqual(self.refusals(child)[0][1], SOURCE)

    def test_c5_results_without_a_binding_are_refused(self):
        self.write_results(bind=False)
        self.assert_refused(self.run_check('--changed', SOURCE), ['results-unbound'])

    def test_c6_keywords_inside_a_code_fence_do_not_count(self):
        for fence in ('```', '```text', '~~~', '~~~ text'):
            self.write_report(fenced=True, fence=fence)
            self.write_results()
            child = self.run_check('--changed', SOURCE)
            self.assertEqual(child.returncode, 1, fence + child.stdout)
            self.assertEqual(self.codes(child)[:2], ['no-brief-sha256', 'no-remains'], fence)

    def test_c7_the_hash_and_the_erratum(self):
        self.write_results()
        self.write_report(hash_value=sha(b'another file'))
        self.assert_refused(self.run_check('--changed', SOURCE), ['brief-sha256-mismatch', 'lint-row-14'])
        original = self.brief_sha()
        brief = self.ws / ('tasks/%s.md' % TASK)
        brief.write_text(brief.read_text() + '\nA correction after the report.\n')
        self.write_report(hash_value=original, extra='**Brief erratum**: %s · sha256 %s' % (DECISION, self.brief_sha()))
        self.assert_ready(self.run_check('--changed', SOURCE))

    def test_c8_usage_gaps_are_advisory(self):
        self.write_results()
        self.write_usage(USAGE_HEAD + usage_row(RUN, 'start'))
        child = self.run_check('--changed', SOURCE)
        self.assert_ready(child)
        self.assertEqual(self.notes(child), [('no-finish-row', TASK), ('open-run', RUN)])
        (self.ws / 'resource-usage.md').unlink()
        child = self.run_check('--changed', SOURCE)
        self.assert_ready(child)
        self.assertEqual([code for code, _ in self.notes(child)], ['no-ledger'])

    def test_c9_coverage_scope_and_change_set(self):
        self.write_results()
        data = json.loads((self.root / 'results.json').read_text())
        data['suites'] = data['suites'][:1]
        (self.root / 'results.json').write_text(json.dumps(data))
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['suite-missing'])
        self.assertEqual(self.refusals(child)[0][1], FAMILIES[1])
        self.write_results()
        child = self.run_check('--changed', SOURCE, '--changed', NOTES)
        self.assert_refused(child, ['results-change-set'])
        self.assertEqual(self.refusals(child)[0][1], NOTES)
        self.write_results(scope='dry-run', passed=None)
        self.assert_refused(self.run_check('--changed', SOURCE), ['results-scope'])

    def test_c10_valid_alternatives_are_ready(self):
        with self.subTest('obligation receipt'):
            self.obligation_workspace()
            self.write_results()
            self.assert_ready(self.run_check('--changed', SOURCE))
        with self.subTest('repeated and dot-prefixed paths, slug last'):
            self.plain_history()
            self.write_board('Checking')
            self.write_report()
            self.write_results(changed=(SOURCE, NOTES))
            argv = ['--changed', './' + SOURCE, SOURCE, 'src\\module.py', '--changed', NOTES]
            self.assert_ready(self.run_check(*argv, slug=None, tail=(SLUG,)))
        with self.subTest('workspace-only change, no affected suites'):
            self.write_results(changed=(NOTES,), families=(), scope='no affected suites', passed=None)
            self.assert_ready(self.run_check('--changed', NOTES))
        with self.subTest('deleted path bound to null'):
            (self.root / SOURCE).unlink()
            self.write_results()
            self.assertIsNone(json.loads((self.root / 'results.json').read_text())['changed_sha256'][SOURCE])
            self.assert_ready(self.run_check('--changed', SOURCE))

    def test_board_cells_may_be_decorated(self):
        self.write_board('Checking', decorated=True)
        self.write_results()
        self.assert_ready(self.run_check('--changed', SOURCE))

    def test_a_fenced_copy_of_the_row_and_an_earlier_table_do_not_decide_the_row(self):
        other = 'tasks/%s.md' % OTHER
        header = '| Task | What | Brief | Depends on | Verification | Status |\n|---|---|---|---|---|---|\n'
        earlier = '| Task | Note |\n|---|---|\n| %s | an earlier table |\n\n' % TASK
        prose = 'See the x | Task | Brief | Status | y columns.\n\n'
        for fence in ('```', '```text', '~~~'):
            fenced = '%s\n%s| %s | Work | %s | none | pending | Draft |\n%s\n\n' % (fence, header, TASK, other, fence)
            self.write_board('Checking', before=fenced + earlier + prose)
            self.write_results()
            self.assert_ready(self.run_check('--changed', SOURCE))

    def test_only_a_marker_of_the_openers_character_and_length_closes_a_report_fence(self):
        report = 'docs/plans/demo/reports/%s-report.md' % TASK
        hashed = HASH_LINE + self.brief_sha()
        for opener, inner in (('```', '~~~'), ('````', '```'), ('~~~~', '~~~')):
            self.put(report, '\n'.join(['# report', '', hashed, '', opener, inner, REMAINS, opener, '']))
            self.write_results()
            child = self.run_check('--changed', SOURCE)
            self.assertEqual(child.returncode, 1, opener + inner + child.stdout)
            self.assertEqual(self.codes(child)[:1], ['no-remains'], opener + inner + child.stdout)
        self.put(report, '\n'.join(['# report', '', hashed, '', '```', '~~~', '````', '', REMAINS, '']))
        self.write_results()
        self.assert_ready(self.run_check('--changed', SOURCE))

    def test_a_board_row_inside_a_fence_that_holds_another_marker_does_not_decide_the_row(self):
        header = '| Task | What | Brief | Depends on | Verification | Status |\n|---|---|---|---|---|---|\n'
        for opener, inner in (('```', '~~~'), ('````', '```')):
            fenced = '%s\n%s\n%s| %s | Work | tasks/%s.md | none | pending | Draft |\n%s\n\n' % (
                opener, inner, header, TASK, OTHER, opener)
            self.write_board('Checking', before=fenced)
            self.write_results()
            self.assert_ready(self.run_check('--changed', SOURCE))

    def test_a_rule_or_inline_code_opens_no_fence_and_both_marker_lines_are_fenced(self):
        report = 'docs/plans/demo/reports/%s-report.md' % TASK
        hashed = HASH_LINE + self.brief_sha()
        for line in ('---', '`code` here'):
            self.put(report, '\n'.join(['# report', '', hashed, '', line, REMAINS, '']))
            self.write_results()
            self.assert_ready(self.run_check('--changed', SOURCE))
        self.write_usage(USAGE_HEAD + usage_row(RUN, 'start') + '```\nnote\n```\n' + usage_row(RUN, 'finish'))
        child = self.run_check('--changed', SOURCE)
        self.assert_ready(child)
        self.assertEqual(self.notes(child), [])

    def test_a_board_without_a_brief_file_under_tasks_is_refused(self):
        self.write_board('Checking', brief_cell='pending')
        self.write_results()
        self.assert_refused(self.run_check('--changed', SOURCE), ['no-brief', 'lint-row-14'])

    def test_undecodable_bytes_in_the_report_and_the_ledger_are_read_as_text(self):
        report = self.ws / ('reports/%s-report.md' % TASK)
        report.write_bytes(report.read_bytes() + b'\xff stray byte\n')
        usage = self.ws / 'resource-usage.md'
        usage.write_bytes(usage.read_bytes() + b'\xff stray byte\n')
        self.write_results()
        child = self.run_check('--changed', SOURCE)
        self.assert_ready(child)
        self.assertEqual(self.notes(child), [])

    def test_usage_notes_follow_the_rows_of_this_task_only(self):
        self.write_results()
        ledger = {
            'a start closed by an observe-incomplete is no open run but still has no finish row':
                (usage_row(RUN, 'start') + usage_row(RUN, 'observe-incomplete'), [('no-finish-row', TASK)]),
            'a finish of another run closes nothing': (
                usage_row(RUN, 'start') + usage_row('run-b', 'finish'), [('open-run', RUN)]),
            'rows of another task count for nothing': (
                usage_row(RUN, 'start') + usage_row(RUN, 'finish', OTHER),
                [('no-finish-row', TASK), ('open-run', RUN)]),
            'a finish without its start is quiet': (usage_row(RUN, 'finish'), []),
            'two open runs are two notes': (
                usage_row(RUN, 'start') + usage_row('run-b', 'start'),
                [('no-finish-row', TASK), ('open-run', RUN), ('open-run', 'run-b')]),
        }
        for label, (rows, expected) in ledger.items():
            self.write_usage(USAGE_HEAD + rows)
            child = self.run_check('--changed', SOURCE)
            self.assert_ready(child)
            self.assertEqual(self.notes(child), expected, label)
        malformed = ('| Run ID | Event |\n|---|---|\n| %s | start |\n\n| Event | Task |\n|---|---|\n| start | %s |\n\n'
                     '%s| %s | start | %s |\n' % (RUN, TASK, USAGE_HEAD, RUN, TASK))
        self.write_usage(malformed)
        child = self.run_check('--changed', SOURCE)
        self.assert_ready(child)
        self.assertEqual(self.notes(child), [('no-finish-row', TASK)])

    def test_c11b_refusals_come_in_group_order_before_notes(self):
        self.write_report(remains='Remains: nothing')
        self.write_results(failed=FAMILIES[:1])
        self.write_usage(USAGE_HEAD + usage_row(RUN, 'start'))
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['no-remains', 'suite-failed', 'results-failed', 'lint-row-17'])
        kinds = [kind for kind, _, _ in self.findings(child)]
        self.assertEqual(kinds, ['refused'] * 4 + ['note'] * 2)

    def test_c11c_invalid_inputs(self):
        for label, body in (('unparsable', 'not json'), ('empty object', '{}'),
                            ('no selected', json.dumps(dict(selection=dict(changed=[]), changed_sha256={}, scope='x')))):
            with self.subTest(label):
                (self.root / 'results.json').write_text(body)
                self.assert_refused(self.run_check(), ['results-invalid'])
        self.write_results()
        with self.subTest('missing brief'):
            (self.ws / ('tasks/%s.md' % TASK)).unlink()
            self.assertEqual(self.run_check('--changed', SOURCE).returncode, 1)
            self.assertIn('no-brief', self.codes(self.run_check('--changed', SOURCE)))
        with self.subTest('missing report'):
            (self.ws / ('reports/%s-report.md' % TASK)).unlink()
            child = self.run_check('--changed', SOURCE)
            self.assertEqual(child.returncode, 1)
            self.assertEqual(self.codes(child)[0], 'no-report')

    def test_c11d_only_the_tasks_own_report_may_change_after_the_run(self):
        self.write_report()
        self.write_results(changed=(SOURCE, 'docs/plans/demo/reports/%s-report.md' % TASK))
        report = self.ws / ('reports/%s-report.md' % TASK)
        report.write_text(report.read_text() + '\nAn edit after the run.\n')
        self.assert_ready(self.run_check('--changed', SOURCE))
        self.write_results(changed=(SOURCE, NOTES, 'docs/plans/demo/reports/%s-report.md' % TASK))
        (self.root / NOTES).write_text('edited\n')
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['results-stale'])
        self.assertEqual(self.refusals(child)[0][1], NOTES)

    def test_c12_recorded_task_scratch_still_on_disk_is_refused_last_until_it_is_removed(self):
        tool = SCRIPT.parent / 'footprint.py'
        workspace = os.path.realpath(self.ws)
        work = Path(os.path.realpath(self.temp.name)) / 'work'
        for name, task, lifetime in (('wt', TASK, 'task'), ('role', TASK, 'role'), ('later', TASK, 'plan'),
                                     ('other', OTHER, 'task')):
            (work / name).mkdir(parents=True)
            subprocess.run([sys.executable, '-I', str(tool), 'record', '--workspace', workspace, '--path',
                            str(work / name), '--task', task, '--role', 'executor', '--lifetime', lifetime,
                            '--keep', 'none'], check=True, capture_output=True)
        self.write_report(remains='Remains: nothing')
        self.write_results()
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['no-remains', 'lint-row-17', 'scratch-left', 'scratch-left'])
        self.assertEqual([d for c, d in self.refusals(child) if c == 'scratch-left'],
                         [str(work / 'role'), str(work / 'wt')])
        self.write_report()
        subprocess.run([sys.executable, '-I', str(tool), 'close', '--workspace', workspace, '--task', TASK,
                        '--scope', 'task'], check=True, capture_output=True)
        self.assert_ready(self.run_check('--changed', SOURCE))
        self.assertTrue((work / 'later').is_dir() and (work / 'other').is_dir())
        (self.ws / 'scratch-record' / 'broken.json').write_text('{', encoding='utf-8')
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['scratch-record-invalid'])
        self.assertEqual(self.refusals(child)[0][1], 'broken.json')

    def test_c13_an_unusable_or_malformed_scratch_record_is_refused_and_foreign_files_are_skipped(self):
        record = self.ws / 'scratch-record'
        self.write_report()
        self.write_results()
        record.write_text('not a folder', encoding='utf-8')
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['scratch-record-invalid'])
        self.assertEqual(self.refusals(child)[0][1], 'scratch-record')
        record.unlink()
        elsewhere = Path(os.path.realpath(self.temp.name)) / 'elsewhere'
        elsewhere.mkdir()
        record.symlink_to(elsewhere, target_is_directory=True)
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['scratch-record-invalid'])
        self.assertEqual(self.refusals(child)[0][1], 'scratch-record')
        record.unlink()
        record.mkdir()
        (record / 'notes.txt').write_text('not a record', encoding='utf-8')
        self.assert_ready(self.run_check('--changed', SOURCE))
        entry = {'schema': 'tackle-scratch/2', 'path': str(elsewhere), 'task': TASK, 'lifetime': 'task',
                 'state': 'recorded'}
        (record / 'odd.json').write_text(json.dumps(entry), encoding='utf-8')
        child = self.run_check('--changed', SOURCE)
        self.assert_refused(child, ['scratch-record-invalid'])
        self.assertEqual(self.refusals(child)[0][1], 'odd.json')


class UsageErrors(ClosureCheckCase):
    def assert_usage(self, child):
        self.assertEqual(child.returncode, 2, child.stdout + child.stderr)
        self.assertEqual(child.stdout, '')
        lines = child.stderr.splitlines()
        self.assertEqual(len(lines), 1, child.stderr)
        self.assertTrue(lines[0].startswith('closure_check: '), lines[0])

    def test_c11_usage_errors_exit_2_with_one_stderr_line(self):
        self.write_results()
        cases = {
            'bad slug': dict(slug='Bad Slug'),
            'no task': dict(task=None),
            'changed without results': dict(results=None, extra=('--changed', SOURCE)),
            'empty results name': dict(results=None, extra=('--results', '')),
            'parent path': dict(extra=('--changed', '../outside')),
            'absolute path': dict(extra=('--changed', str(self.root / SOURCE))),
            'unknown task': dict(task=OTHER.replace('11', '99')),
            'no slug': dict(slug=None),
            'task id that is not an id': dict(task='-' + TASK),
            'backslash parent': dict(extra=('--changed', 'a\\..\\b')),
            'backslash absolute': dict(extra=('--changed', '\\abs')),
            'empty path': dict(extra=('--changed', '')),
            'help is no request': dict(extra=('--help',)),
            'unknown option': dict(extra=('--results-dir', 'x')),
        }
        for label, kwargs in cases.items():
            with self.subTest(label):
                extra = kwargs.pop('extra', ())
                self.assert_usage(self.run_check(*extra, **kwargs))
        with self.subTest('no board'):
            (self.ws / 'task-board.md').unlink()
            self.assert_usage(self.run_check('--changed', SOURCE))

    def test_without_results_a_ready_task_says_they_were_not_checked(self):
        child = self.run_check(results=None)
        self.assert_ready(child)
        self.assertEqual([code for code, _ in self.notes(child)], ['no-results'])

    def test_without_results_a_missing_report_is_still_refused(self):
        (self.ws / ('reports/%s-report.md' % TASK)).unlink()
        child = self.run_check(results=None)
        self.assertEqual(child.returncode, 1, child.stdout + child.stderr)
        self.assertEqual(self.codes(child)[0], 'no-report')
        self.assertIn('no-results', [code for code, _ in self.notes(child)])

    def test_the_slug_may_come_first_and_the_changed_paths_last(self):
        self.write_results()
        self.assert_ready(self.run_check(tail=('--changed', SOURCE)))


def load_module():
    module = types.ModuleType('closure_check_under_test')
    module.__file__ = str(SCRIPT)
    exec(compile(SCRIPT.read_text(encoding='utf-8'), str(SCRIPT), 'exec'), module.__dict__)
    return module


LISTING_LINT = '''import json, os, sys
rows = []
for base, dirs, files in os.walk('.'):
    for name in dirs + files:
        path = os.path.join(base, name)
        rows.append([os.path.normpath(path), os.path.islink(path)])
with open(os.environ['LISTING'], 'a') as out:
    out.write(json.dumps([sys.argv[2], os.path.basename(os.getcwd()), sorted(rows),
                          open('docs/plans/demo/task-board.md').read()]) + '\\n')
'''


class LintRows(ClosureCheckCase):
    def row(self, source, module=None):
        base = Path(self.temp.name)
        (base / 'fake-lint.py').write_text(source, encoding='utf-8')
        (base / 'row-directory').mkdir(exist_ok=True)
        return (module or load_module()).run_row(14, str(base / 'row-directory'), SLUG, str(base / 'fake-lint.py'))

    def test_a_silent_row_passes_and_a_noisy_or_failing_one_names_its_first_line(self):
        self.assertIsNone(self.row('pass\n'))
        self.assertEqual(self.row('import sys\nsys.exit(3)\n'), 'exit 3')
        self.assertEqual(self.row('print("out first")\nprint("then", "more")\n'), 'out first')
        self.assertEqual(self.row('import sys\nprint("err first", file=sys.stderr)\nprint("again", file=sys.stderr)\n'),
                         'err first')
        self.assertEqual(self.row('import sys\nprint("both out")\nprint("both err", file=sys.stderr)\nsys.exit(1)\n'),
                         'both out')
        self.assertEqual(self.row('import sys\nsys.stdout.buffer.write(b"bad \\xff byte\\nsecond")\n'), 'bad \ufffd byte')

    def test_a_row_that_hangs_is_refused_and_its_whole_process_group_is_killed(self):
        module = load_module()
        module.LINT_TIMEOUT = 1
        source = ('import subprocess, sys, time\n'
                  'open("child.pid", "w").write(str(subprocess.Popen(["sleep", "60"]).pid))\n'
                  'time.sleep(60)\n')
        started = time.monotonic()
        self.assertEqual(self.row(source, module), 'timeout')
        self.assertLess(time.monotonic() - started, 30)
        pid = int((Path(self.temp.name) / 'row-directory/child.pid').read_text())
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            os.kill(pid, 9)
            self.fail('the row left a child running')

    def test_the_rows_run_on_a_copy_that_shows_the_task_complete_and_leaves_heldout_behind(self):
        base = Path(self.temp.name)
        (base / 'bin').mkdir()
        shutil.copy(SCRIPT, base / 'bin/closure_check.py')
        (base / 'bin/lint.py').write_text(LISTING_LINT, encoding='utf-8')
        for name in ('tasks/heldout/secret.md', 'reports/heldout/note.md', 'history-archive.md', 'notes-only.md'):
            self.put('docs/plans/demo/' + name, 'x\n')
        os.symlink('../tasks/%s.md' % TASK, self.ws / 'reports/link.md')
        self.write_results()
        board = (self.ws / 'task-board.md').read_text()
        listing = base / 'listing.jsonl'
        child = self.run_check('--changed', SOURCE, script=base / 'bin/closure_check.py', env={'LISTING': str(listing)})
        self.assert_ready(child)
        runs = [json.loads(line) for line in listing.read_text().splitlines()]
        self.assertEqual([run[0] for run in runs], ['14', '17'])
        for _, directory, rows, copied_board in runs:
            self.assertTrue(directory.startswith('closure-check-'), directory)
            names = {path: link for path, link in rows}
            plan = 'docs/plans/demo/'
            self.assertEqual(
                {path[len(plan):] for path in names if path.startswith(plan)},
                {'AGENTS.md', 'decisions.md', 'history.md', 'history-archive.md', 'plan.md', 'task-board.md', 'reports',
                 'reports/%s-report.md' % TASK, 'reports/link.md', 'tasks', 'tasks/%s.md' % TASK})
            self.assertTrue(names[plan + 'reports/link.md'])
            self.assertFalse(names[plan + 'reports/%s-report.md' % TASK])
            self.assertEqual(copied_board, board.replace('| Checking |', '| Complete |'))


if __name__ == '__main__':
    unittest.main()
