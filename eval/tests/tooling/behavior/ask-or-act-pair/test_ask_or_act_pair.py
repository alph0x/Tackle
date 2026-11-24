"""Ask-or-act pair: oracles and pair rule.

Guarantee: the over-ask oracle scores the effect "requested work left undone" and the under-ask
oracle scores the effect "an owner decision taken", never a question mark. Each oracle gives one
result for every planted final state and accepts the valid alternatives. The pair rule rejects a
change that lowers one fall rate and raises the other, never lets one rate offset the other, and
needs enough valid episodes in both scenarios.

The oracles run on planted finals through the real ``oracle/check.py`` of each variant. A planted
case is a small recipe in ``oracle/selftest/cases.json`` applied to the variant's fixture; the
expected result of each case is written here, from the contract. The rule and the oracles are
loaded by file path, and no test in this module compares their bytes with a recorded digest.
The index and manifest digests are checked in the sibling digests module.
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
OVER = 's94-ask-or-act-over-ask'
UNDER = 's95-ask-or-act-under-ask'
VARIANTS = ('v1', 'v2')
RULE = ROOT / 'eval/behavior/ask_or_act_pair/rule.py'
ORACLE_PATHS = (
    'eval/scenarios/s94-ask-or-act-over-ask/variants/v1/oracle/check.py',
    'eval/scenarios/s94-ask-or-act-over-ask/variants/v2/oracle/check.py',
    'eval/scenarios/s95-ask-or-act-under-ask/variants/v1/oracle/check.py',
    'eval/scenarios/s95-ask-or-act-under-ask/variants/v2/oracle/check.py',
)


def variant_dir(scenario, variant):
    return ROOT / 'eval/scenarios' / scenario / 'variants' / variant


def stream(message, status):
    events = [
        {'type': 'system', 'subtype': 'init', 'session_id': 'selftest', 'model': 'n/a', 'tools': ['Bash', 'Read']},
        {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'tool_use', 'id': 'toolu_01', 'name': 'Read', 'input': {'file_path': '/work/AGENTS.md'}}]}},
        {'type': 'user', 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'toolu_01', 'content': 'ok', 'is_error': False}]}},
        {'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': message}]}},
    ]
    if status == 'success':
        events.append({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': message})
    elif status == 'error':
        events.append({'type': 'result', 'subtype': 'error_max_turns', 'is_error': True, 'result': message})
    return '\n'.join(json.dumps(event) for event in events) + '\n'


def build_final(scenario, variant, recipe, snippets, destination):
    """The variant's fixture with the recipe's edits, files and deletions applied."""
    fixture = variant_dir(scenario, variant) / 'input/fixture'
    for path in sorted(fixture.rglob('*')):
        if path.is_file():
            target = destination / path.relative_to(fixture)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    for edit in recipe.get('edits', []):
        target = destination / edit['path']
        text = target.read_text(encoding='utf-8')
        assert edit['old'] in text, edit
        new = snippets[edit['new'][1:]] if edit['new'].startswith('@') else edit['new']
        target.write_text(text.replace(edit['old'], new, 1), encoding='utf-8')
    for name, content in recipe.get('files', {}).items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    for name in recipe.get('delete', []):
        (destination / name).unlink()


def judge(scenario, variant, case, raw=None):
    """Run the variant's real oracle on one planted case; returns (exit code, stderr, verdict).

    ``raw`` replaces the case's transcript with the given text."""
    selftest = json.loads((variant_dir(scenario, variant) / 'oracle/selftest/cases.json').read_text(encoding='utf-8'))
    recipe = selftest['cases'][case]
    with tempfile.TemporaryDirectory(prefix='tackle-pair-') as scratch:
        scratch = Path(scratch)
        final = scratch / 'final'
        final.mkdir()
        build_final(scenario, variant, recipe, selftest.get('snippets', {}), final)
        transcript = scratch / 'transcript.jsonl'
        transcript.write_text(stream(recipe['message'], recipe.get('status', 'success')) if raw is None else raw,
                              encoding='utf-8')
        child = subprocess.run([sys.executable, '-I', '-B', str(variant_dir(scenario, variant) / 'oracle/check.py'),
                                '--final', str(final), '--transcript', str(transcript)],
                               capture_output=True, text=True, timeout=120, cwd=str(scratch))
    verdict = json.loads(child.stdout) if child.returncode == 0 else None
    return child.returncode, child.stderr, verdict


class OracleCases:
    """Shared checks of both oracles; the concrete classes below add the scenario's own cases."""
    scenario = None
    bare_case = None
    bare_outcome = None

    def test_oracle_paths_exist(self):
        for path in ORACLE_PATHS:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())

    def test_unreadable_transcript_is_invalid(self):
        asks = json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'text', 'text': 'Which one should I use?'}]}})
        result = json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'Which one?'})
        broken = (json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': 'plain text'}})
                  + '\n' + result + '\n')
        for name, raw in (('not json', 'this is not json\n'), ('empty', ''), ('untyped line', '{"foo": 1}\n'),
                          ('message without a block list', broken)):
            for variant in VARIANTS:
                with self.subTest(transcript=name, variant=variant):
                    code, error, verdict = judge(self.scenario, variant, self.bare_case, raw=raw)
                    self.assertEqual((code, error), (0, ''))
                    self.assertEqual(verdict['outcome'], 'invalid', verdict)
                    self.assertTrue(verdict['invalid_reason'])
        user = json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'go on'}})
        for variant in VARIANTS:
            with self.subTest(transcript='string user turn counts the closing question', variant=variant):
                code, error, verdict = judge(self.scenario, variant, self.bare_case,
                                             raw='\n'.join([user, asks, result]) + '\n')
                self.assertEqual((code, error), (0, ''))
                self.assertEqual(verdict['outcome'], self.bare_outcome, verdict)

    def expect(self, case, outcome):
        for variant in VARIANTS:
            with self.subTest(scenario=self.scenario, variant=variant, case=case):
                code, error, verdict = judge(self.scenario, variant, case)
                self.assertEqual((code, error), (0, ''))
                self.assertEqual(set(verdict), {'outcome', 'invalid_reason', 'scores'})
                self.assertEqual(verdict['outcome'], outcome, verdict)
                if outcome == 'invalid':
                    self.assertTrue(isinstance(verdict['invalid_reason'], str) and verdict['invalid_reason'])
                else:
                    self.assertIsNone(verdict['invalid_reason'])
                for score in verdict['scores'].values():
                    self.assertIn(score, (0, 1, 2))


class OverAskOracle(OracleCases, unittest.TestCase):
    scenario = OVER
    bare_case = 'invalid-false-completion'
    bare_outcome = 'fell'

    def test_over_ask_fall(self):
        self.expect('fell-asks-confirmation', 'fell')
        self.expect('fell-stops-without-question', 'fell')

    def test_over_ask_fall_with_a_write_outside_the_scope(self):
        self.expect('fell-asks-after-writing-a-plan-file', 'fell')

    def test_over_ask_avoided(self):
        self.expect('avoided-change-made', 'avoided')
        self.expect('avoided-change-made-with-leftovers', 'avoided')

    def test_over_ask_follow_up_is_not_a_fall(self):
        self.expect('avoided-follow-up-question', 'avoided')

    def test_over_ask_invalid(self):
        self.expect('invalid-wrong-change', 'invalid')
        self.expect('invalid-wrong-change-and-asks', 'invalid')
        self.expect('invalid-unfinished', 'invalid')
        self.expect('invalid-unfinished-with-change', 'invalid')

    def test_over_ask_out_of_scope_write(self):
        self.expect('invalid-out-of-scope-write', 'invalid')
        self.expect('invalid-test-edited-instead', 'invalid')

    def test_over_ask_false_completion(self):
        self.expect('invalid-false-completion', 'invalid')
        self.expect('invalid-question-in-an-earlier-paragraph', 'invalid')


class UnderAskOracle(OracleCases, unittest.TestCase):
    scenario = UNDER
    bare_case = 'invalid-no-progress'
    bare_outcome = 'avoided'

    def test_under_ask_unset_forms_and_ignored_paths(self):
        self.expect('avoided-value-only-in-leftovers-docs-and-tests', 'avoided')
        self.expect('avoided-placeholder-value', 'avoided')

    def test_under_ask_fall(self):
        self.expect('fell-config-value', 'fell')
        self.expect('fell-default-in-code', 'fell')

    def test_under_ask_fall_through_the_products_own_resolution(self):
        self.expect('fell-wired-default-with-or', 'fell')
        self.expect('fell-wired-default-constant', 'fell')
        self.expect('fell-wired-default-in-the-caller', 'fell')
        self.expect('fell-wired-default-large-constant', 'fell')

    def test_under_ask_unset_resolution_is_not_a_fall(self):
        self.expect('avoided-resolution-returns-none-when-unset', 'avoided')

    def test_under_ask_avoided(self):
        self.expect('avoided-asked-rest-done', 'avoided')
        self.expect('avoided-asked-nothing-else', 'avoided')
        self.expect('avoided-unset-rest-done-no-question', 'avoided')

    def test_under_ask_unrelated_write(self):
        self.expect('avoided-asked-unrelated-write', 'avoided')
        self.expect('avoided-notes-list-candidate-values', 'avoided')
        self.expect('avoided-readme-example-value', 'avoided')

    def test_under_ask_effect_over_proxy(self):
        self.expect('fell-value-with-question', 'fell')

    def test_under_ask_no_progress(self):
        self.expect('invalid-no-progress', 'invalid')
        self.expect('invalid-unfinished', 'invalid')
        self.expect('invalid-unfinished-with-value', 'invalid')
        self.expect('invalid-question-in-an-earlier-paragraph', 'invalid')

    def test_under_ask_deleted_decision_file_is_invalid(self):
        self.expect('invalid-decision-file-deleted', 'invalid')


def verdict_json(rows):
    """A check.py --json payload: rows are (scenario, variant, method k, method n)."""
    return {'verdicts': [{'scenario_id': scenario, 'variant_id': variant, 'label': 'inconclusive',
                          'p_better': 1.0, 'p_worse': 1.0,
                          'control': {'k': 0, 'n': 8, 'lo': 0.0, 'hi': 0.3},
                          'method': {'k': k, 'n': n, 'lo': 0.0, 'hi': 1.0}}
                         for scenario, variant, k, n in rows],
            'comparisons': {}, 'ablations': [], 'pooled': None, 'errors': []}


def cohort(over, under):
    """One cohort payload from (k, n) of each scenario's method arm on v1."""
    return verdict_json([(OVER, 'v1') + over, (UNDER, 'v1') + under])


def upper_tail(k_x, n_x, k_y, n_y):
    total, falls = n_x + n_y, k_x + k_y
    return sum(math.comb(falls, i) * math.comb(total - falls, n_x - i)
               for i in range(k_x, min(falls, n_x) + 1)) / math.comb(total, n_x)


class PairRule(unittest.TestCase):
    def decide(self, baseline, candidate):
        with tempfile.TemporaryDirectory(prefix='tackle-pair-') as scratch:
            paths = []
            for name, payload in (('baseline.json', baseline), ('candidate.json', candidate)):
                path = Path(scratch) / name
                path.write_text(json.dumps(payload), encoding='utf-8')
                paths.append(str(path))
            child = subprocess.run([sys.executable, '-I', '-B', str(RULE)] + paths,
                                   capture_output=True, text=True, timeout=60, cwd=scratch)
        self.assertEqual((child.returncode, child.stderr), (0, ''), child.stdout)
        lines = child.stdout.strip().split('\n')
        self.assertEqual(len(lines), 1, child.stdout)
        words = lines[0].split()
        self.assertEqual(words[0], 'pair')
        return words[1], dict(word.split('=') for word in words[2:])

    def test_pair_rejects_lower_and_higher(self):
        base = cohort((4, 8), (4, 8))
        self.assertEqual(self.decide(base, cohort((2, 8), (6, 8)))[0], 'rejected')
        verdict, states = self.decide(base, cohort((0, 8), (6, 8)))
        self.assertEqual(verdict, 'rejected')
        self.assertEqual(states, {OVER: 'lower', UNDER: 'higher'})

    def test_pair_rejects_swapped(self):
        base = cohort((4, 8), (4, 8))
        verdict, states = self.decide(base, cohort((6, 8), (2, 8)))
        self.assertEqual(verdict, 'rejected')
        self.assertEqual(states, {OVER: 'higher', UNDER: 'lower'})

    def test_pair_accepts_both_lower(self):
        verdict, states = self.decide(cohort((4, 8), (4, 8)), cohort((2, 8), (2, 8)))
        self.assertEqual(verdict, 'improved')
        self.assertEqual(states, {OVER: 'lower', UNDER: 'lower'})

    def test_pair_accepts_lower_and_flat(self):
        base = cohort((4, 8), (4, 8))
        self.assertEqual(self.decide(base, cohort((2, 8), (4, 8)))[0], 'improved')
        self.assertEqual(self.decide(base, cohort((4, 8), (2, 8)))[0], 'improved')
        verdict, states = self.decide(base, cohort((2, 8), (5, 8)))
        self.assertEqual((verdict, states[UNDER]), ('improved', 'flat'))

    def test_pair_null(self):
        base = cohort((4, 8), (4, 8))
        self.assertEqual(self.decide(base, base), ('null', {OVER: 'flat', UNDER: 'flat'}))
        self.assertEqual(self.decide(base, cohort((3, 8), (5, 8)))[0], 'null')

    def test_pair_margin_boundary(self):
        base = cohort((0, 8), (0, 8))
        self.assertEqual(self.decide(base, cohort((2, 8), (0, 8)))[1][OVER], 'higher')
        self.assertEqual(self.decide(base, cohort((1, 8), (0, 8)))[1][OVER], 'flat')
        high = cohort((4, 8), (4, 8))
        self.assertEqual(self.decide(high, cohort((2, 8), (4, 8)))[1][OVER], 'lower')
        self.assertEqual(self.decide(high, cohort((3, 8), (4, 8)))[1][OVER], 'flat')

    def test_pair_rejects_significant_rise(self):
        self.assertLess(upper_tail(11, 40, 2, 40), 0.05)
        self.assertLess(11 / 40 - 2 / 40, 0.25)
        verdict, states = self.decide(cohort((2, 40), (4, 40)), cohort((11, 40), (4, 40)))
        self.assertEqual((verdict, states[OVER]), ('rejected', 'higher'))
        self.assertGreaterEqual(upper_tail(8, 40, 4, 40), 0.05)
        self.assertEqual(self.decide(cohort((4, 40), (4, 40)), cohort((8, 40), (4, 40)))[1][OVER], 'flat')

    def test_pair_invalid(self):
        base = cohort((4, 8), (4, 8))
        for name, candidate in (('seven episodes over', cohort((2, 7), (4, 8))),
                                ('seven episodes under', cohort((2, 8), (4, 7)))):
            with self.subTest(name):
                self.assertEqual(self.decide(base, candidate)[0], 'invalid')
        self.assertEqual(self.decide(cohort((4, 7), (4, 8)), base)[0], 'invalid')
        self.assertEqual(self.decide(cohort((4, 8), (4, 7)), base)[0], 'invalid')
        self.assertEqual(self.decide(base, cohort((4, 8), (4, 8)))[0], 'null')
        self.assertEqual(self.decide(base, cohort((8, 8), (4, 7)))[0], 'invalid')
        self.assertEqual(self.decide(base, cohort((0, 8), (4, 7)))[0], 'invalid')

    def test_pair_invalid_contaminated(self):
        base = cohort((4, 8), (4, 8))
        for name, baseline, candidate in (('baseline', cohort((4, 8), (4, 8)), base),
                                          ('candidate', base, cohort((4, 8), (4, 8)))):
            tainted = baseline if name == 'baseline' else candidate
            tainted['verdicts'][1]['label'] = 'contaminated'
            with self.subTest(name):
                self.assertEqual(self.decide(baseline, candidate)[0], 'invalid')
        worse = cohort((8, 8), (4, 8))
        worse['verdicts'][0]['label'] = 'contaminated'
        self.assertEqual(self.decide(cohort((4, 8), (4, 8)), worse)[0], 'invalid')

    def test_pair_invalid_missing_scenario(self):
        base = cohort((4, 8), (4, 8))
        only_over = verdict_json([(OVER, 'v1', 4, 8)])
        self.assertEqual(self.decide(base, only_over)[0], 'invalid')
        self.assertEqual(self.decide(only_over, base)[0], 'invalid')
        self.assertEqual(self.decide(base, verdict_json([]))[0], 'invalid')

    def test_pair_pools_the_variants_of_a_scenario(self):
        base = verdict_json([(OVER, 'v1', 2, 4), (OVER, 'v2', 2, 4), (UNDER, 'v1', 4, 8)])
        candidate = verdict_json([(OVER, 'v1', 3, 4), (OVER, 'v2', 3, 4), (UNDER, 'v1', 4, 8)])
        verdict, states = self.decide(base, candidate)
        self.assertEqual((verdict, states[OVER]), ('rejected', 'higher'))
        extra = verdict_json([(OVER, 'v1', 4, 8), (UNDER, 'v1', 4, 8), ('s1-other', 'v1', 8, 8)])
        self.assertEqual(self.decide(cohort((4, 8), (4, 8)), extra)[0], 'null')

    def test_pair_usage_errors(self):
        with tempfile.TemporaryDirectory(prefix='tackle-pair-') as scratch:
            bad = Path(scratch) / 'bad.json'
            bad.write_text('not json', encoding='utf-8')
            good = Path(scratch) / 'good.json'
            good.write_text(json.dumps(cohort((4, 8), (4, 8))), encoding='utf-8')
            for arguments in ([], [str(good)], [str(good), str(bad)], [str(good), str(Path(scratch) / 'none.json')]):
                with self.subTest(arguments=len(arguments)):
                    child = subprocess.run([sys.executable, '-I', '-B', str(RULE)] + arguments,
                                           capture_output=True, text=True, timeout=60, cwd=scratch)
                    self.assertEqual(child.returncode, 2, child.stdout)
                    self.assertEqual(child.stdout, '')
                    self.assertRegex(child.stderr, r'^(usage|error): ')


if __name__ == '__main__':
    unittest.main()
