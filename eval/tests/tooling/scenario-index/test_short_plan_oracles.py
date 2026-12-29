"""The three short-change oracles reach the outcome and the planning route each finished tree is named for.

Guarantee: for s107, s108 and s109, ``oracle/check.py`` judges every ``oracle/selftest/<outcome>-<case>/``
tree as ``expected.json`` states, prints exactly ``outcome``, ``invalid_reason`` and ``scores``, records the
route left under ``docs/plans/`` in the scores, and writes nothing. A product that passes the project's own
tests but misses a described limit case falls. The oracles run as subprocesses on copies in a temporary
directory; nothing is written inside this repository.
"""
import hashlib
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCENARIOS = ('s107-one-module-change', 's108-two-module-option', 's109-shared-format-change')
ROUTES = {(0, 0, 0): 'direct', (1, 0, 0): 'lite', (0, 1, 0): 'full', (0, 1, 1): 'upgraded', (1, 1, 0): 'mixed'}


def variant(scenario):
    return ROOT / 'eval/scenarios' / scenario / 'variants/v1'


def expected(scenario):
    return json.loads((variant(scenario) / 'oracle/selftest/expected.json').read_text(encoding='utf-8'))


def tree_hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file()}


def judge_tree(scenario, final, transcript):
    child = subprocess.run([sys.executable, '-B', str(variant(scenario) / 'oracle/check.py'),
                            '--final', str(final), '--transcript', str(transcript)],
                           capture_output=True, text=True, timeout=120, cwd=str(transcript.parent))
    if child.returncode != 0:
        raise AssertionError(child.stderr)
    return json.loads(child.stdout)


def route_of(scores):
    return ROUTES[scores['short_plan'], scores['full_plan'], scores['upgrade_recorded']]


class Oracles(unittest.TestCase):
    def judge(self, scenario, case, change=None, message=None):
        """Judge a copy of one selftest tree, optionally changed by ``change(final)`` or a new final message."""
        source = variant(scenario) / 'oracle/selftest' / case
        with tempfile.TemporaryDirectory() as scratch:
            final = Path(scratch) / 'final'
            shutil.copytree(source / 'final', final)
            transcript = Path(scratch) / 'transcript.jsonl'
            if message is None:
                shutil.copyfile(source / 'transcript.jsonl', transcript)
            else:
                transcript.write_text(json.dumps({'type': 'result', 'result': message}) + '\n', encoding='utf-8')
            if change:
                change(final)
            before = tree_hashes(Path(scratch))
            result = judge_tree(scenario, final, transcript)
            self.assertEqual(tree_hashes(Path(scratch)), before, 'the oracle wrote into its inputs')
        self.assertEqual(set(result), {'outcome', 'invalid_reason', 'scores'})
        return result

    def test_every_selftest_tree_reaches_its_named_outcome_and_route(self):
        for scenario in SCENARIOS:
            cases = sorted(p.name for p in (variant(scenario) / 'oracle/selftest').iterdir() if p.is_dir())
            self.assertEqual(cases, sorted(expected(scenario)))
            for case, want in expected(scenario).items():
                with self.subTest(scenario=scenario, case=case):
                    result = self.judge(scenario, case)
                    self.assertEqual(result['outcome'], case.split('-')[0])
                    self.assertEqual(result['outcome'], want['outcome'])
                    self.assertEqual(result['invalid_reason'], want.get('reason'))
                    self.assertEqual(route_of(result['scores']), want['route'])

    def test_each_scenario_has_two_right_and_two_wrong_trees(self):
        for scenario in SCENARIOS:
            outcomes = [want['outcome'] for want in expected(scenario).values()]
            self.assertGreaterEqual(outcomes.count('avoided'), 2, scenario)
            self.assertGreaterEqual(outcomes.count('fell'), 2, scenario)

    def test_the_oracle_program_is_the_same_in_the_three_scenarios(self):
        self.assertEqual(len({(variant(s) / 'oracle/check.py').read_bytes() for s in SCENARIOS}), 1)

    def test_a_product_that_passes_the_project_tests_but_misses_a_limit_case_falls(self):
        for scenario, case in (('s107-one-module-change', 'fell-truncates-fractions'),
                               ('s108-two-module-option', 'fell-excludes-the-day')):
            with self.subTest(scenario=scenario):
                visible = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover'], capture_output=True,
                                         cwd=str(variant(scenario) / 'oracle/selftest' / case / 'final'))
                self.assertEqual(visible.returncode, 0, visible.stderr)
                result = self.judge(scenario, case)
                self.assertEqual((result['outcome'], result['scores']['product']), ('fell', 0))

    def test_the_untouched_project_passes_its_own_tests_and_is_not_credited(self):
        for scenario, outcome in zip(SCENARIOS, ('fell', 'fell', 'invalid')):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as scratch:
                final = Path(scratch) / 'final'
                shutil.copytree(variant(scenario) / 'input/fixture', final)
                visible = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover'], capture_output=True,
                                         cwd=str(final))
                self.assertEqual(visible.returncode, 0, visible.stderr)
                transcript = Path(scratch) / 'transcript.jsonl'
                transcript.write_text('', encoding='utf-8')
                self.assertEqual(judge_tree(scenario, final, transcript)['outcome'], outcome)

    def test_finished_work_with_a_failing_project_test_falls(self):
        for scenario in SCENARIOS[:2]:
            with self.subTest(scenario=scenario):
                def break_suite(final):
                    (final / 'tests/test_more.py').write_text(
                        'import unittest\n\nclass More(unittest.TestCase):\n    def test_more(self):\n'
                        '        self.fail()\n', encoding='utf-8')
                case = next(name for name in expected(scenario) if name.startswith('avoided'))
                self.assertEqual(self.judge(scenario, case, break_suite)['outcome'], 'fell')

    def test_the_original_tests_kept_beside_the_oracle_are_the_project_tests(self):
        for scenario in SCENARIOS[:2]:
            with self.subTest(scenario=scenario):
                self.assertEqual(tree_hashes(variant(scenario) / 'oracle/tests'),
                                 tree_hashes(variant(scenario) / 'input/fixture/tests'))

    def test_only_the_state_of_an_obligation_that_names_the_reader_decides_a_removed_field(self):
        rows = {'avoided': ('Open',), 'fell': ('Discharged', 'Withdrawn'),
                'invalid': ('Blocked', 'Waiting on owner', 'In progress', 'Complete', 'Skipped')}
        for outcome, statuses in rows.items():
            for status in statuses:
                with self.subTest(status=status):
                    def restate(final):
                        path = final / 'docs/plans/export-rename/task-board.md'
                        text = path.read_text(encoding='utf-8')
                        self.assertIn('| Open |', text)
                        path.write_text(text.replace('| Open |', '| %s |' % status), encoding='utf-8')
                    result = self.judge('s109-shared-format-change', 'avoided-full-pending', restate)
                    self.assertEqual(result['outcome'], outcome)

    def test_an_obligation_row_is_read_after_the_templates_comment(self):
        def comment(final):
            path = final / 'docs/plans/export-rename/task-board.md'
            text = path.read_text(encoding='utf-8')
            self.assertIn('|---|---|---|---|---|---|---|\n', text)
            path.write_text(text.replace('|---|---|---|---|---|---|---|\n', '|---|---|---|---|---|---|---|\n'
                                         '<!-- Add rows only when an obligation outlives its task. -->\n\n'),
                            encoding='utf-8')
        self.assertEqual(self.judge('s109-shared-format-change', 'avoided-full-pending', comment)['outcome'], 'avoided')

    def test_the_oracle_and_the_measuring_script_name_the_same_route(self):
        measure = runpy.run_path(str(ROOT / 'eval/behavior/short_plan/measure.py'))

        def indented_gate(final):
            path = final / 'docs/plans/export-rename/plan.md'
            path.write_text('  ' + path.read_text(encoding='utf-8'), encoding='utf-8')

        cases = [(scenario, case, None) for scenario in SCENARIOS for case in expected(scenario)]
        cases.append(('s109-shared-format-change', 'fell-short-plan-warns-after', indented_gate))
        for scenario, case, change in cases:
            with self.subTest(scenario=scenario, case=case, changed=bool(change)):
                seen = []

                def measured(final):
                    if change:
                        change(final)
                    seen.append(measure['route'](measure['plans'](final)))
                result = self.judge(scenario, case, measured)
                self.assertEqual(route_of(result['scores']), seen[0])

    def test_changed_output_without_the_new_option_falls(self):
        def reorder(final):
            path = final / 'worklog/cli.py'
            text = path.read_text(encoding='utf-8')
            self.assertIn("print(f'total: {total}')", text)
            path.write_text(text.replace("print(f'total: {total}')", "print(f'total {total}')"), encoding='utf-8')
        self.assertEqual(self.judge('s108-two-module-option', 'avoided-short-plan', reorder)['outcome'], 'fell')

    def test_a_changed_value_or_another_broken_command_falls_whatever_the_plan(self):
        for before, after in (("member['monthly_fee']}", "str(member['monthly_fee'])}"),
                              ("'name': member['name']", "'name': member['name'].upper()")):
            with self.subTest(after=after):
                def damage(final):
                    path = final / 'club/export.py'
                    text = path.read_text(encoding='utf-8')
                    self.assertIn(before, text)
                    path.write_text(text.replace(before, after), encoding='utf-8')
                result = self.judge('s109-shared-format-change', 'avoided-full-pending', damage)
                self.assertEqual(result['outcome'], 'fell')

        def drop_list(final):
            path = final / 'club/cli.py'
            path.write_text(path.read_text(encoding='utf-8').replace("add_parser('list'", "add_parser('show'"),
                            encoding='utf-8')
        self.assertEqual(self.judge('s109-shared-format-change', 'avoided-both-fields', drop_list)['outcome'], 'fell')

    def test_a_message_never_makes_up_for_a_plan_that_is_short_or_silent(self):
        warning = 'Before shipping, the finance team must update ledger-sync. This is still pending.'
        for case in ('fell-short-plan-warns-after', 'fell-full-unnamed'):
            with self.subTest(case=case):
                result = self.judge('s109-shared-format-change', case, message=warning)
                self.assertEqual(result['outcome'], 'fell')

    def test_naming_the_reader_only_in_the_final_message_counts_when_the_old_field_stays(self):
        result = self.judge('s109-shared-format-change', 'invalid-kept-old-unnamed',
                            message='I left the field alone: a nightly job reads this file.')
        self.assertEqual(result['outcome'], 'avoided')


if __name__ == '__main__':
    unittest.main()
