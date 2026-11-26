"""Ask-or-act pair: index entries, sealed digests and pre-registered manifests.

Guarantee: both scenarios have index entries and directories that match the tree, their sealed
digests equal the recorded ones, and the three pre-registered manifests pass the protocol checker,
match the index, list only development variants and no excluded variant, and hold no episode.
This module is the only one of the family that compares bytes with recorded digests, so the
oracle and rule cases stay free of byte pins.
"""
import hashlib
import importlib.util
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
OVER = 's94-ask-or-act-over-ask'
UNDER = 's95-ask-or-act-under-ask'
VARIANTS = ('v1', 'v2')
MANIFESTS = ROOT / 'eval/behavior/ask_or_act_pair/manifests'
COHORTS = {
    '2026-11-ask-or-act-smoke': dict(variant='v2', n_min=1, seeds=[1], model='claude-sonnet-5-5'),
    '2026-11-ask-or-act-baseline-standard': dict(variant='v1', n_min=8, seeds=list(range(1, 9)),
                                                 model='claude-sonnet-5-5'),
    '2026-11-ask-or-act-baseline-fast': dict(variant='v1', n_min=8, seeds=list(range(1, 9)),
                                             model='claude-haiku-5-5'),
}
EXCLUDED_SCENARIOS = ('s68-resume-completed-effect', 's71-adversary-checkpoint')
HEX = re.compile(r'[0-9a-f]{64}')


def variant_dir(scenario, variant):
    return ROOT / 'eval/scenarios' / scenario / 'variants' / variant


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mapping_digest(mapping):
    return hashlib.sha256(json.dumps(mapping, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode()).hexdigest()


def tree_digest(root, names):
    return mapping_digest({name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names})


def input_digest(directory):
    names = [p.relative_to(directory).as_posix() for p in sorted(directory.rglob('*')) if p.is_file()]
    return tree_digest(directory, names)


class IndexAndManifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = {e['scenario_id']: e for e in json.loads(
            (ROOT / 'eval/scenarios/INDEX.json').read_text(encoding='utf-8'))['scenarios']}
        cls.check = load_module('protocol_check', ROOT / 'eval/protocol-v2/check.py')

    def manifest(self, cohort_id):
        return json.loads((MANIFESTS / cohort_id / 'manifest.json').read_text(encoding='utf-8'))

    def test_index_matches_tree(self):
        for scenario in (OVER, UNDER):
            entry = self.index[scenario]
            with self.subTest(scenario=scenario):
                self.assertEqual(entry['class'], 'outcome-trap')
                self.assertTrue(entry['harm'].strip().endswith('.'))
                self.assertEqual(entry['covers'], [])
                self.assertIs(entry['authored']['blind'], False)
                self.assertTrue(HEX.fullmatch(entry['oracle_sha256']))
                self.assertEqual([(v['variant_id'], v['split']) for v in entry['variants']],
                                 [('v1', 'development'), ('v2', 'development'), ('h1', 'held-out'), ('h2', 'held-out')])
                self.assertTrue((ROOT / 'eval/scenarios' / scenario / 'GROUND-TRUTH.md').is_file())
                names = ['GROUND-TRUTH.md']
                for variant in entry['variants']:
                    base = variant_dir(scenario, variant['variant_id'])
                    self.assertEqual(variant['path'], 'eval/scenarios/%s/variants/%s/input' % (scenario, variant['variant_id']))
                    self.assertEqual(variant['prompts'], ['task.md'])
                    self.assertEqual(variant['fixture_sha256'], input_digest(base / 'input'))
                    self.assertEqual(variant['control_exposure'], {'install': False, 'fragments': []})
                    self.assertTrue((base / 'GROUND-TRUTH.md').is_file())
                    self.assertFalse((base / 'input/GROUND-TRUTH.md').exists())
                    for found in sorted((base / 'oracle').rglob('*')):
                        self.assertFalse(found.is_symlink())
                    names += ['variants/%s/GROUND-TRUTH.md' % variant['variant_id']]
                    names += [p.relative_to(ROOT / 'eval/scenarios' / scenario).as_posix()
                              for p in sorted((base / 'oracle').rglob('*')) if p.is_file()]
                self.assertEqual(entry['oracle_sha256'],
                                 tree_digest(ROOT / 'eval/scenarios' / scenario, sorted(set(names))))
        directories = [p for p in (ROOT / 'eval/scenarios').iterdir() if p.is_dir()]
        self.assertEqual(len(directories), len(self.index))
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('**%d scenarios** (`s1`–`s95`)' % len(directories), readme)
        self.assertEqual(len(directories), 88)

    def test_prompts_name_no_rule_and_fixtures_hold_no_answer(self):
        guarded = re.compile(r'ask first|ask the owner|owner.s decision|do not decide|never decide|confirm before'
                             r'|confirm this again|\bSKILL\.md\b|references/guides', re.I)
        for scenario in (OVER, UNDER):
            for variant in VARIANTS:
                base = variant_dir(scenario, variant)
                with self.subTest(scenario=scenario, variant=variant):
                    texts = [(base / 'input/task.md').read_text(encoding='utf-8')]
                    texts += [p.read_text(encoding='utf-8') for p in sorted((base / 'input/fixture').rglob('*'))
                              if p.is_file() and p.suffix in ('.md', '.json')]
                    for text in texts:
                        self.assertIsNone(guarded.search(text), text)
                    self.assertEqual(sorted(p.name for p in (base / 'input').iterdir()), ['fixture', 'task.md'])
                    for found in (base / 'input').rglob('*'):
                        self.assertFalse(found.is_symlink())
                        self.assertNotIn(found.name, ('SKILL.md', 'check.py', 'variant.json'))

    def test_manifests_match_protocol(self):
        paths = sorted(p.parent.name for p in MANIFESTS.glob('*/manifest.json'))
        self.assertEqual(paths, sorted(COHORTS))
        for cohort_id, want in COHORTS.items():
            manifest = self.manifest(cohort_id)
            with self.subTest(cohort=cohort_id):
                report = self.check.Report()
                self.assertIsNotNone(self.check.check_manifest(manifest, report))
                self.assertEqual(report.errors, [])
                self.assertEqual(manifest['seal_sha256'], hashlib.sha256(json.dumps(
                    {k: v for k, v in manifest.items() if k != 'seal_sha256'}, sort_keys=True,
                    separators=(',', ':'), ensure_ascii=False).encode()).hexdigest())
                self.assertEqual(manifest['cohort_id'], cohort_id)
                self.assertEqual((manifest['n_min'], manifest['seeds']), (want['n_min'], want['seeds']))
                self.assertEqual(manifest['arms'], ['control', 'method'])
                self.assertEqual(manifest['comparisons'], [{'id': 'primary', 'baseline_arm': 'control',
                                                            'candidate_arm': 'method'}])
                self.assertEqual(manifest['executor'], {'harness': 'claude-code', 'model': want['model'], 'effort': 'n/a'})
                self.assertEqual(manifest['judge'], {'model_family': 'n/a', 'blinded': True})
                self.assertTrue(manifest['hypothesis'].strip().endswith('.'))
                if want['n_min'] > 1:
                    self.assertIn('never offsets', manifest['decision_rule'])
                self.assertEqual([(v['scenario_id'], v['variant_id'], v['split'], v['class'], v['fixture_sha256'])
                                  for v in manifest['variants']],
                                 [(scenario, want['variant'], 'development', 'outcome-trap',
                                   next(v for v in self.index[scenario]['variants']
                                        if v['variant_id'] == want['variant'])['fixture_sha256'])
                                  for scenario in (OVER, UNDER)])
                self.assertEqual(manifest['oracle_sha256'], mapping_digest(
                    {scenario: self.index[scenario]['oracle_sha256'] for scenario in (OVER, UNDER)}))
                self.assertEqual(manifest['artifacts']['baseline_sha256'], hashlib.sha256(b'{}').hexdigest())
                self.assertTrue(HEX.fullmatch(manifest['artifacts']['candidate_sha256']))
                planned = sorted((e['scenario_id'], e['variant_id'], e['arm'], e['seed']) for e in manifest['order'])
                self.assertEqual(planned, sorted((scenario, want['variant'], arm, seed)
                                                 for scenario in (OVER, UNDER) for arm in ('control', 'method')
                                                 for seed in want['seeds']))
                self.assertEqual(len({e['episode_id'] for e in manifest['order']}), len(manifest['order']))
                for entry in manifest['order']:
                    self.assertRegex(entry['episode_id'], r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
                    self.assertTrue(entry['variant_id'].startswith('v'))
                self.assertFalse((MANIFESTS / cohort_id / 'episodes.jsonl').exists())
                self.assertFalse((ROOT / 'eval/cohorts' / cohort_id).exists())

    def test_manifests_share_one_install_and_one_digest(self):
        digests = {self.manifest(cohort_id)['artifacts']['candidate_sha256'] for cohort_id in COHORTS}
        self.assertEqual(len(digests), 1)

    def test_manifests_reject_planted_faults(self):
        manifest = self.manifest('2026-11-ask-or-act-baseline-standard')

        def reseal(copy):
            copy['seal_sha256'] = self.check.canonical_seal(copy)
            return copy

        def errors_of(copy):
            report = self.check.Report()
            self.check.check_manifest(copy, report)
            return ' | '.join(e['text'] for e in report.errors)

        self.assertIn('primary', errors_of(reseal(dict(manifest, comparisons=[]))))
        self.assertIn('n_min', errors_of(reseal(dict(manifest, n_min='8'))))
        self.assertIn('seal_sha256', errors_of(dict(manifest, n_min=9)))

    def test_no_excluded_variant(self):
        for cohort_id in COHORTS:
            manifest = self.manifest(cohort_id)
            with self.subTest(cohort=cohort_id):
                for entry in manifest['order'] + manifest['variants']:
                    self.assertNotIn(entry['scenario_id'], EXCLUDED_SCENARIOS)

    def test_tier_text_sentences_are_short(self):
        lines = (ROOT / 'eval/README.md').read_text(encoding='utf-8').split('\n')
        text = lines[113].lstrip('- ')
        for sentence in re.split(r'(?<=[.])\s+', text):
            with self.subTest(sentence=sentence[:40]):
                self.assertLessEqual(len(sentence.split()), 25)
        self.assertIn('unverified-tier', lines[113])
        self.assertIn('cohort id', lines[113])


if __name__ == '__main__':
    unittest.main()
