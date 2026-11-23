"""The effectiveness report buckets each ledger rule by evidence and never invents a ledger state.

Every case builds a small fixture repository in a temporary directory with ledger-shaped ids and runs
eval/rules/effectiveness_report.py on it, as a subprocess unless the case must observe file access.
Expected buckets, counts and id sets are stated by hand in each case before the report output is read.
"""
import hashlib
import importlib.util
import io
import json
import locale
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parents[4] / 'eval/rules'
REPO = HERE.parent.parent
REPORT = HERE / 'effectiveness_report.py'
CHECK = HERE / 'check_ledger.py'
MANIFEST = REPO / 'eval/suite-manifest.json'
README = REPO / 'eval/tests/README.md'
FAMILY = 'eval/tests/tooling/rules'
THIS = 'test_effectiveness_report.py'

_watch = {'on': False, 'events': []}


def _audit(event, args):
    if _watch['on'] and event in ('open', 'os.listdir', 'os.scandir') and args:
        _watch['events'].append((event, args[0]))


sys.addaudithook(_audit)


def rule(rule_id, cls='behavioral', hot=False, status='untested', scenarios=(), historical=(),
         as_of='2026-10-01', cohort=None, retired=False):
    value = {
        'rule_id': rule_id,
        'class': cls,
        'hot_path': hot,
        'evidence': {'status': status, 'scenarios': list(scenarios), 'cohort_id': cohort, 'as_of': as_of},
        'historical': [dict(h) for h in historical],
    }
    if retired:
        value['retired_in'] = '9.0.0'
    return value


def past(label='discriminates'):
    return {'record': 'eval/runs/absent-record.md', 'label': label, 'seeds': 1}


def exception(rule_id, reason='A mechanical check covers the text.'):
    return {'rule_id': rule_id, 'statement_sha256': '0' * 64, 'reason': reason, 'accepted': '2026-09-28'}


def build(root, rules, exceptions=None, changelog=None, index=True, reorder=False, ledger=None):
    """Write a fixture repository under root and return it."""
    root = Path(root)
    (root / 'eval/rules').mkdir(parents=True, exist_ok=True)
    if ledger is None:
        ledger = {'schema': 'tackle-rule-ledger/1', 'rules': rules, 'non_normative': []}
    if reorder:
        ledger = {k: ledger[k] for k in reversed(list(ledger))}
        ledger['rules'] = [{k: r[k] for k in reversed(list(r))} for r in ledger['rules']]
    (root / 'eval/rules/ledger.json').write_text(json.dumps(ledger, indent=1), encoding='utf-8')
    if exceptions is not None:
        (root / 'eval/rules/gate-exceptions.json').write_text(json.dumps(exceptions), encoding='utf-8')
    if index:
        (root / 'eval/rules/historical-index.json').write_text('not parsed {', encoding='utf-8')
    if changelog is not None:
        (root / 'CHANGELOG.md').write_text(changelog, encoding='utf-8')
    return root


def run(repo, *extra, as_of='2026-11-22', fmt='json', env=None):
    cmd = [sys.executable, '-B', str(REPORT), '--repo', str(repo)]
    if as_of is not None:
        cmd += ['--as-of', as_of]
    if fmt is not None:
        cmd += ['--format', fmt]
    cmd += list(extra)
    merged = dict(os.environ)
    merged.update(env or {})
    done = subprocess.run(cmd, capture_output=True, env=merged)
    return done.returncode, done.stdout, done.stderr.decode('utf-8')


def report_of(repo, **kwargs):
    code, out, err = run(repo, **kwargs)
    assert code == 0, (code, out, err)
    return json.loads(out)


def buckets(data):
    return {r['rule_id']: r['bucket'] for r in data['rules']}


def tree_hash(root):
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob('*')):
        digest.update(str(path.relative_to(root)).encode('utf-8'))
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def flatten(prefix, value, into):
    if isinstance(value, dict):
        for key, item in value.items():
            flatten('%s.%s' % (prefix, key) if prefix else key, item, into)
    else:
        into[prefix] = value


def section_rows(text, heading):
    rows, inside = [], False
    for line in text.split('\n'):
        if line.startswith('## '):
            inside = line == '## ' + heading
        elif inside and line.startswith('|'):
            rows.append([c.strip() for c in line.strip().strip('|').split('|')])
    return rows[2:]


class Cases(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(os.path.realpath(holder.name))

    def fixture(self, *args, **kwargs):
        return build(self.root / 'repo', *args, **kwargs)

    def test_precedence_overlap(self):
        repo = self.fixture([rule('R-PLAN-91', historical=[past()]), rule('R-RUN-92', status='inert', cohort='c-x')],
                            exceptions=[exception('R-PLAN-91')])
        data = report_of(repo)
        self.assertEqual(buckets(data), {'R-PLAN-91': 'exempted', 'R-RUN-92': 'current'})
        first = data['rules'][0]
        self.assertTrue(first['exempted'])
        self.assertEqual(first['historical_count'], 1)
        self.assertEqual(data['totals']['with_historical'], 1)
        self.assertEqual(data['totals']['exceptions'], 1)
        self.assertEqual(data['totals']['by_bucket'].get('historical', 0), 0)

    def test_historical_label_is_not_current(self):
        repo = self.fixture([rule('R-PLAN-91', historical=[past('discriminates')]),
                             rule('R-RUN-92', status='inert', cohort='c-x')])
        data = report_of(repo)
        self.assertEqual(buckets(data), {'R-PLAN-91': 'historical', 'R-RUN-92': 'current'})
        self.assertEqual(data['totals']['by_bucket'], {'current': 1, 'exempted': 0, 'historical': 1, 'absent': 0})
        self.assertEqual(data['totals']['by_status'], {'untested': 1, 'inert': 1})
        self.assertEqual(data['totals']['rules'], 2)

    def test_exception_is_not_discrimination(self):
        repo = self.fixture([rule('R-PLAN-91')],
                            exceptions=[exception('R-PLAN-91', 'The rule discriminates between the arms.')])
        data = report_of(repo)
        self.assertEqual(buckets(data), {'R-PLAN-91': 'exempted'})
        self.assertEqual(data['totals']['by_status'], {'untested': 1})
        self.assertEqual(data['rules'][0]['status'], 'untested')
        self.assertEqual(data['totals']['by_bucket']['current'], 0)

    def test_gap_lists_are_independent(self):
        repo = self.fixture([rule('R-PLAN-91', cls='safety-invariant', hot=True),
                             rule('R-RUN-92', hot=True),
                             rule('R-STATE-93', cls='safety-invariant'),
                             rule('R-REL-94', cls='maintainer')])
        data = report_of(repo)
        self.assertEqual(set(data['gaps']['hot_path']), {'R-PLAN-91', 'R-RUN-92'})
        self.assertEqual(set(data['gaps']['safety_invariant']), {'R-PLAN-91', 'R-STATE-93'})
        self.assertEqual(len(data['gaps']['hot_path']), 2)
        self.assertEqual(len(data['gaps']['safety_invariant']), 2)
        self.assertEqual(data['totals']['by_bucket']['absent'], 4)

    def test_gap_lists_leave_out_rules_with_other_evidence(self):
        repo = self.fixture([rule('R-PLAN-91', cls='safety-invariant', hot=True, historical=[past()]),
                             rule('R-RUN-92', cls='safety-invariant', hot=True),
                             rule('R-STATE-93', cls='safety-invariant', hot=True, status='inert', cohort='c-x')],
                            exceptions=[exception('R-RUN-92')])
        data = report_of(repo)
        self.assertEqual(data['gaps'], {'hot_path': [], 'safety_invariant': []})

    def test_scenario_names_are_not_evidence(self):
        repo = self.fixture([rule('R-PLAN-91', scenarios=['s90-fixture-alpha', 's91-fixture-beta'])])
        data = report_of(repo)
        self.assertEqual(buckets(data), {'R-PLAN-91': 'absent'})
        self.assertEqual(data['totals']['untested_naming_scenario'], 1)
        self.assertEqual(data['totals']['by_bucket']['current'], 0)
        self.assertEqual(data['rules'][0]['scenarios'], ['s90-fixture-alpha', 's91-fixture-beta'])

    def test_missing_date_and_absent_record(self):
        repo = self.fixture([rule('R-PLAN-91', as_of=None, historical=[past()]),
                             rule('R-RUN-92', as_of='2026-11-12')])
        code, out, err = run(repo)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        ages = {r['rule_id']: r['age_days'] for r in data['rules']}
        self.assertEqual(ages, {'R-PLAN-91': None, 'R-RUN-92': 10})
        self.assertNotIn('error', out.decode('utf-8'))

    def test_markdown_and_json_agree(self):
        rules = [rule('R-PLAN-91', cls='safety-invariant', hot=True, scenarios=['s90-fixture-alpha']),
                 rule('R-RUN-92', historical=[past()]),
                 rule('R-STATE-93', status='discriminates', cohort='c-x'),
                 rule('R-REL-94', cls='maintainer', retired=True)]
        plain = self.fixture(rules, exceptions=[exception('R-REL-94')])
        reference = report_of(plain)
        shuffled = build(self.root / 'shuffled', rules, exceptions=[exception('R-REL-94')], reorder=True)
        again = report_of(shuffled)
        self.assertNotEqual(again['inputs']['ledger'], reference['inputs']['ledger'])
        self.assertEqual({k: v for k, v in again.items() if k != 'inputs'},
                         {k: v for k, v in reference.items() if k != 'inputs'})
        code, out, err = run(shuffled, fmt='md')
        self.assertEqual(code, 0, err)
        text = out.decode('utf-8')
        want = {}
        flatten('', reference['totals'], want)
        got = {row[0]: row[1] for row in section_rows(text, 'Totals')}
        self.assertEqual(got, {k: str(v) for k, v in want.items()})
        table = section_rows(text, 'Rules')
        self.assertEqual({row[0]: row[-1] for row in table}, buckets(reference))
        default = run(shuffled, fmt=None)
        self.assertEqual(default[1], out)

    def test_outside_the_ledger(self):
        log = '\n'.join(['# Changelog', 'The change touched R-PLAN-91 only.', 'Plain text line.',
                         'A line with R-LEARN-99 and R-PLAN-91 and R-PLAN-91 again.'])
        repo = self.fixture([rule('R-PLAN-91')], exceptions=[exception('R-PLAN-91', 'Reason text.')], changelog=log)
        data = report_of(repo)
        outside = data['outside_ledger']
        self.assertEqual(outside['exceptions'],
                         [{'rule_id': 'R-PLAN-91', 'accepted': '2026-09-28', 'reason': 'Reason text.'}])
        lines = [(e['line'], e['rule_ids']) for e in outside['changelog']]
        self.assertEqual(lines, [(2, ['R-PLAN-91']), (4, ['R-LEARN-99', 'R-PLAN-91'])])
        flags = [e.get('flags', []) for e in outside['changelog']]
        self.assertEqual(flags, [[], ['unknown-id']])
        self.assertTrue(outside['note'])
        self.assertEqual(data['totals']['by_status'], {'untested': 1})
        self.assertEqual(data['rules'][0]['status'], 'untested')

    def test_missing_optional_files(self):
        repo = self.fixture([rule('R-PLAN-91')], index=False)
        data = report_of(repo)
        self.assertIsNone(data['inputs']['historical_index'])
        self.assertIsNone(data['inputs']['gate_exceptions'])
        self.assertIsNone(data['inputs']['changelog'])
        self.assertEqual(data['inputs']['as_of'], '2026-11-22')
        self.assertEqual(data['totals']['exceptions'], 0)
        self.assertEqual(data['outside_ledger']['changelog'], [])

    def test_inputs_are_hashed_and_index_is_not_parsed(self):
        repo = self.fixture([rule('R-PLAN-91')], exceptions=[], changelog='x\n')
        data = report_of(repo)
        want = hashlib.sha256((repo / 'eval/rules/historical-index.json').read_bytes()).hexdigest()
        self.assertEqual(data['inputs']['historical_index'], want)
        self.assertEqual(data['inputs']['changelog'], hashlib.sha256(b'x\n').hexdigest())

    def test_heldout_isolation(self):
        repo = self.fixture([rule('R-PLAN-91', scenarios=['s90-fixture-alpha'])])
        sentinel = repo / 'eval/scenarios/s90-fixture-alpha/variants/hold-a'
        sentinel.mkdir(parents=True)
        (sentinel / 'sentinel.txt').write_text('sealed body', encoding='utf-8')
        plans = repo / 'docs/plans/fixture/heldout'
        plans.mkdir(parents=True)
        (plans / 'sentinel.txt').write_text('sealed body', encoding='utf-8')
        sys.path.insert(0, str(HERE))
        self.addCleanup(sys.path.remove, str(HERE))
        spec = importlib.util.spec_from_file_location('effectiveness_report_inprocess', REPORT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sink = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
        _watch['events'].clear()
        _watch['on'] = True
        try:
            with redirect_stdout(sink):
                code = module.main(['--repo', str(repo), '--as-of', '2026-11-22', '--format', 'json'])
        finally:
            _watch['on'] = False
        sink.flush()
        self.assertEqual(code, 0)
        self.assertIn('s90-fixture-alpha', sink.buffer.getvalue().decode('utf-8'))
        seen = [(e, os.path.realpath(os.fsdecode(p))) for e, p in _watch['events']
                if isinstance(p, (str, bytes, os.PathLike))]
        self.assertTrue(any(p.endswith('ledger.json') for _, p in seen), 'the hook recorded no ledger read')
        for guarded in (repo / 'eval/scenarios', repo / 'docs/plans'):
            base = os.path.realpath(str(guarded))
            self.assertEqual([x for x in seen if x[1] == base or x[1].startswith(base + os.sep)], [])

    def test_determinism_across_time_zone_and_locale(self):
        repo = self.fixture([rule('R-PLAN-91', historical=[past()]), rule('R-RUN-92', status='inert', cohort='c-x')],
                            exceptions=[exception('R-PLAN-91', 'Reason with café.')],
                            changelog='R-PLAN-91 café\n')
        for fmt in ('json', 'md'):
            outputs = [run(repo, fmt=fmt, env={'TZ': zone})[1] for zone in ('UTC', 'Asia/Tokyo')]
            self.assertEqual(len({hashlib.sha256(o).hexdigest() for o in outputs}), 1)
            saved = locale.setlocale(locale.LC_ALL)
            self.addCleanup(locale.setlocale, locale.LC_ALL, saved)
            chosen = None
            for name in ('C.' + 'UTF' + '-8', 'en_US.' + 'UTF' + '-8', 'POSIX.' + 'UTF' + '-8'):
                try:
                    locale.setlocale(locale.LC_ALL, name)
                except locale.Error:
                    continue
                finally:
                    locale.setlocale(locale.LC_ALL, saved)
                chosen = name
                break
            if chosen is None:
                self.skipTest('no utf-8 locale name is accepted on this host')
            outputs.extend(run(repo, fmt=fmt, env={'LC_ALL': name})[1] for name in ('C', chosen))
            self.assertEqual(len({hashlib.sha256(o).hexdigest() for o in outputs}), 1)

    def test_read_only(self):
        repo = self.fixture([rule('R-PLAN-91', historical=[past()])], exceptions=[exception('R-PLAN-91')],
                            changelog='R-PLAN-91\n')
        before = tree_hash(repo)
        for fmt in ('json', 'md'):
            self.assertEqual(run(repo, fmt=fmt)[0], 0)
        self.assertEqual(tree_hash(repo), before)

    def test_no_threshold_with_all_rules_untested(self):
        repo = self.fixture([rule('R-PLAN-91', hot=True), rule('R-RUN-92'), rule('R-STATE-93', cls='format')])
        code, out, err = run(repo)
        self.assertEqual(code, 0, err)
        keys = []

        def walk(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    keys.append(key)
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
        walk(json.loads(out))
        for word in ('pass', 'fail', 'threshold', 'recommend', 'verdict'):
            self.assertEqual([k for k in keys if word in k.lower()], [], word)
        code, text, _ = run(repo, fmt='md')
        self.assertEqual(code, 0)
        self.assertNotIn('recommend', text.decode('utf-8').lower())

    def test_invalid_ledger_exits_one(self):
        base = {'schema': 'tackle-rule-ledger/1', 'non_normative': []}
        cases = {
            'rules': dict(base, rules={'R-PLAN-91': rule('R-PLAN-91')}),
            'evidence.status': dict(base, rules=[rule('R-PLAN-91', status='proven')]),
            'class': dict(base, rules=[rule('R-PLAN-91', cls='docs')]),
            'schema': {'schema': 'other', 'rules': [], 'non_normative': []},
        }
        for field, ledger in cases.items():
            with self.subTest(field=field):
                repo = build(self.root / ('bad-' + field), None, ledger=ledger)
                code, out, err = run(repo)
                text = out.decode('utf-8')
                self.assertEqual(code, 1, err)
                self.assertEqual([l for l in text.split('\n') if l and not l.startswith('error: ')], [])
                self.assertIn(field, text)
                self.assertNotIn('|', text)
        gone = self.root / 'gone'
        gone.mkdir()
        code, out, _ = run(gone)
        self.assertEqual((code, out.startswith(b'error: ')), (1, True))
        broken = build(self.root / 'broken', [rule('R-PLAN-91')])
        (broken / 'eval/rules/ledger.json').write_text('{', encoding='utf-8')
        self.assertEqual(run(broken)[0], 1)
        both = build(self.root / 'twice', [rule('R-PLAN-91', status='proven'), rule('R-RUN-92', cls='docs')])
        self.assertEqual(run(both)[1].decode('utf-8').count('error: '), 2)

    def test_invalid_exceptions_file_exits_one(self):
        repo = self.fixture([rule('R-PLAN-91')])
        (repo / 'eval/rules/gate-exceptions.json').write_text('{"a": 1}', encoding='utf-8')
        code, out, _ = run(repo)
        self.assertEqual(code, 1)
        self.assertIn('gate-exceptions', out.decode('utf-8'))

    def test_invalid_arguments_exit_two(self):
        repo = self.fixture([rule('R-PLAN-91')])
        cases = [dict(as_of=None), dict(as_of='2026-13-40'), dict(as_of='2026-1-5'), dict(as_of='22-11-2026'),
                 dict(fmt='yaml')]
        for kwargs in cases:
            with self.subTest(**kwargs):
                code, out, err = run(repo, **kwargs)
                self.assertEqual((code, out), (2, b''))
                self.assertIn('usage', err.lower())
        code, out, err = run(self.root / 'missing-dir')
        self.assertEqual((code, out), (2, b''))
        self.assertIn('usage', err.lower())
        code, out, err = run(repo, '--unknown')
        self.assertEqual((code, out), (2, b''))

    def test_claims_block(self):
        data = report_of(self.fixture([rule('R-PLAN-91')]))
        claims = data['claims']
        self.assertEqual(sorted(claims), ['coverage', 'does_not_support', 'limitations', 'supports'])
        self.assertEqual(len(claims['supports']), 3)
        self.assertEqual(len(claims['does_not_support']), 6)
        self.assertIn('non_normative', claims['coverage'])
        self.assertIn('no scenario body is read', claims['coverage'])
        self.assertEqual(len(claims['limitations']), 3)
        self.assertTrue(any('does not open the record files' in s for s in claims['supports']))
        self.assertTrue(data['outside_ledger']['note'])

    def test_constants_match_the_checker(self):
        sys.path.insert(0, str(HERE))
        self.addCleanup(sys.path.remove, str(HERE))
        spec = importlib.util.spec_from_file_location('check_ledger_for_constants', CHECK)
        checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checker)
        spec = importlib.util.spec_from_file_location('effectiveness_report_constants', REPORT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(tuple(module.CLASSES), tuple(checker.CLASSES))
        self.assertEqual(tuple(module.STATUSES), tuple(checker.STATUSES))
        self.assertEqual(module.RULE_ID.pattern, checker.RULE_ID.pattern)
        self.assertEqual(tuple(module.EXCEPTION_FIELDS), tuple(checker.EXCEPTION_FIELDS))

    def test_registration(self):
        manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
        entry = [e for e in manifest['suites'] if e['path'] == FAMILY][0]
        self.assertIn(THIS, entry['files'])
        native = unittest.TestLoader().discover(str(REPO / FAMILY), pattern='test_*.py').countTestCases()
        self.assertEqual(entry['tests'], native)
        self.assertIn('effectiveness', entry['purpose'].lower())
        row = [l for l in README.read_text(encoding='utf-8').split('\n') if '[tooling/rules](tooling/rules/)' in l]
        self.assertEqual(len(row), 1)
        self.assertIn('effectiveness', row[0].lower())


if __name__ == '__main__':
    unittest.main()
