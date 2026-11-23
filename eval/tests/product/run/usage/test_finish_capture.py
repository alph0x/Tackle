"""Role-close usage capture and token coverage.

Guarantee: every role close writes a role-scoped usage record with exact tokens or an explicit
`n/a: <reason>` record, and token coverage counts only role records that carry a numeric
`input_tokens` or `output_tokens`. Failure it catches: an empty-metric role line counted as
measured tokens, or a reasonless `n/a` close. Consumers: `scripts/record.py` (writer) and the
Lifecycle coverage and Exact-token coverage commands of `references/retro.tmpl.md` (readers).

Each case builds a disposable workspace, runs the real writer for the closes and the literal
template commands for the metrics, and computes the expected value independently with Python
JSON parsing before it reads the command output.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
INSTALL = current_root(ROOT)

SCRIPT = INSTALL / 'scripts/record.py'
RETRO_TMPL = INSTALL / 'references/retro.tmpl.md'
FIXTURES = ROOT / 'eval/lessons/fixtures'

LEDGER_HEAD = (
    '# Usage\n\nSchema: tackle-observability/2\n\n'
    '| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |\n'
    '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n')
SIDECAR = 'resource-usage.telemetry.jsonl'
TOKEN_KEYS = ('input_tokens', 'output_tokens')
RUN_A = 'alpha/role-a/1'
RUN_B = 'alpha/role-b/1'
TASK = 'unit-a'
ROLE = 'worker'


def command(metric):
    text = RETRO_TMPL.read_text(encoding='utf-8')
    return text.split('| ' + metric + ' | `', 1)[1].split('`', 1)[0]


def numeric(value):
    return type(value) in (int, float)


def terminals(usage_text):
    runs = set()
    for line in usage_text.splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) >= 2 and cells[1] in ('finish', 'observe-incomplete'):
            runs.add(cells[0])
    return runs


def expected_tokens(usage_text, sidecar_text):
    """Independent oracle: (measured, eligible) from ledger and sidecar by JSON parsing."""
    eligible = terminals(usage_text)
    measured = set()
    for line in sidecar_text.splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        metrics = record.get('metrics')
        if (record.get('scope') == 'role' and record.get('run_id') in eligible
                and isinstance(metrics, dict) and any(numeric(metrics.get(k)) for k in TOKEN_KEYS)):
            measured.add(record['run_id'])
    return len(measured), len(eligible)


def render(measured, eligible):
    if measured == 0:
        return 'tokens 0/N (0%)'
    return 'tokens %d/%d (%d%%)' % (measured, eligible, int(100 * measured / eligible + 0.5))


def telemetry_for(run, metrics, provenance='collector test', collector='test'):
    return {'captured_at': '2026-01-01T00:00:00Z', 'collector': collector, 'source': 'fixture',
            'scope': 'role', 'scope_id': run, 'run_id': run, 'metrics': metrics, 'provenance': provenance}


class FinishCapture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='finish-capture-')
        self.addCleanup(self.temp.cleanup)
        self.ws = Path(self.temp.name).resolve() / 'ws'
        self.ws.mkdir()
        (self.ws / 'resource-usage.md').write_text(LEDGER_HEAD)

    def record(self, kind, data, ws=None):
        ws = ws or self.ws
        (ws / 'spec.json').write_text(json.dumps({'schema': 'tackle-record/1', 'kind': kind, 'data': data}))
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--workspace', str(ws), '--spec', 'spec.json'],
                              capture_output=True, text=True, timeout=60)

    def start(self, run=RUN_A):
        done = self.record('lifecycle', {'run_id': run, 'event': 'start', 'task': TASK, 'role': ROLE})
        self.assertEqual(done.returncode, 0, done.stderr)

    def finish(self, run=RUN_A, **extra):
        data = {'run_id': run, 'event': 'finish', 'task': TASK, 'role': ROLE, 'outcome': 'success'}
        data.update(extra)
        return self.record('lifecycle', data)

    def closed(self, run=RUN_A, **extra):
        self.start(run)
        done = self.finish(run, **extra)
        self.assertEqual(done.returncode, 0, done.stderr)

    def interrupted(self, run=RUN_A):
        self.start(run)
        done = self.record('lifecycle', {'run_id': run, 'event': 'observe-incomplete', 'task': TASK, 'role': ROLE})
        self.assertEqual(done.returncode, 0, done.stderr)

    def usage(self):
        return (self.ws / 'resource-usage.md').read_text()

    def sidecar_text(self):
        path = self.ws / SIDECAR
        return path.read_text() if path.exists() else ''

    def sidecar_lines(self):
        return [json.loads(line) for line in self.sidecar_text().splitlines() if line.strip()]

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.ws.iterdir() if p.is_file() and p.name != 'spec.json'}

    def lines(self, metric):
        done = subprocess.run(['sh', '-c', command(metric)], cwd=self.ws, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        return done.stdout.splitlines()

    def assert_tokens(self, expect=None):
        """Both commands print the independently computed token line."""
        measured, eligible = expected_tokens(self.usage(), self.sidecar_text())
        want = render(measured, eligible)
        if expect is not None:
            self.assertEqual(want, expect, 'oracle disagrees with the case expectation')
        self.assertEqual(self.lines('**Exact-token coverage**'), [want])
        lifecycle = self.lines('**Lifecycle coverage**')
        self.assertEqual(len(lifecycle), 2)
        self.assertEqual(lifecycle[0], want)

    def test_case_01_exposed_telemetry(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'input_tokens': 120, 'output_tokens': 30}))
        (line,) = self.sidecar_lines()
        self.assertEqual((line['scope'], line['run_id']), ('role', RUN_A))
        self.assertEqual((line['metrics']['input_tokens'], line['metrics']['output_tokens']), (120, 30))
        self.assert_tokens('tokens 1/1 (100%)')

    def test_case_02_partial_metrics_in_another_order(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'requests': 2, 'output_tokens': 7}))
        self.assert_tokens('tokens 1/1 (100%)')

    def test_case_03_exact_zero_is_measured(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'input_tokens': 0, 'output_tokens': 0}, collector='named-collector'))
        self.assert_tokens('tokens 1/1 (100%)')

    def test_case_04_harness_without_telemetry(self):
        self.closed()
        (line,) = self.sidecar_lines()
        self.assertEqual(line['metrics'], {})
        self.assertTrue(isinstance(line['provenance'], str) and line['provenance'].startswith('n/a: ')
                        and line['provenance'][5:].strip(), line['provenance'])
        self.assertFalse(any(numeric(v) for v in line['metrics'].values()))
        self.assert_tokens('tokens 0/N (0%)')
        self.assertEqual(len(terminals(self.usage())), 1)
        # An empty-metric line whose provenance names a token key is still unmeasured.
        with (self.ws / SIDECAR).open('a') as handle:
            handle.write(json.dumps(dict(line, provenance={'input_tokens': 'n/a', 'output_tokens': 'n/a'}), separators=(',', ':')) + '\n')
        self.assert_tokens('tokens 0/N (0%)')

    def test_case_05_reasonless_na_is_refused(self):
        self.start()
        before = self.snapshot()
        done = self.finish(telemetry=telemetry_for(RUN_A, {}, provenance='n/a', collector='n/a'))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_case_06_na_with_reason_is_unmeasured(self):
        self.closed(telemetry=telemetry_for(RUN_A, {}, provenance='n/a: transcript not exported'))
        self.assertEqual(len(self.sidecar_lines()), 1)
        self.assert_tokens('tokens 0/N (0%)')

    def test_case_07_interrupted_role(self):
        self.start()
        done = self.record('lifecycle', {'run_id': RUN_A, 'event': 'observe-incomplete', 'task': TASK, 'role': ROLE,
                                         'telemetry': telemetry_for(RUN_A, {'input_tokens': 1})})
        self.assertNotEqual(done.returncode, 0)
        done = self.record('lifecycle', {'run_id': RUN_A, 'event': 'observe-incomplete', 'task': TASK, 'role': ROLE})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.sidecar_text(), '')
        rows = [[c.strip() for c in line.strip().strip('|').split('|')] for line in self.usage().splitlines()
                if '| observe-incomplete |' in line]
        self.assertEqual([row[8] for row in rows], ['n/a'])
        self.assertEqual(len(terminals(self.usage())), 1)
        self.assert_tokens('tokens 0/N (0%)')

    def test_case_08_duplicate_close_is_refused(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'input_tokens': 5}))
        before = self.snapshot()
        done = self.finish()
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.sidecar_lines()), 1)
        self.assertEqual(sum(1 for line in self.usage().splitlines() if '| finish |' in line), 1)

    def test_case_09_duplicate_sidecar_lines_count_once(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'input_tokens': 5, 'output_tokens': 6}))
        text = self.sidecar_text()
        (self.ws / SIDECAR).write_text(text + text)
        self.assertEqual(len(self.sidecar_lines()), 2)
        self.assert_tokens('tokens 1/1 (100%)')

    def test_case_10_session_and_unknown_records_do_not_count(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'input_tokens': 5}))
        self.interrupted(RUN_B)
        session ={'schema': 'tackle-observability-telemetry/1', 'captured_at': '2026-01-01T00:00:00Z', 'collector': 'test',
                   'source': 'fixture', 'scope': 'session', 'scope_id': 'session-1', 'run_id': 'n/a',
                   'metrics': {'input_tokens': 900, 'output_tokens': 90}, 'provenance': 'collector test'}
        ghost = dict(session, scope='role', scope_id='ghost', run_id='alpha/ghost/1')
        with (self.ws / SIDECAR).open('a') as handle:
            for record in (session, ghost):
                handle.write(json.dumps(record, separators=(',', ':')) + '\n')
        self.assertEqual(expected_tokens(self.usage(), self.sidecar_text()), (1, 2))
        self.assert_tokens('tokens 1/2 (50%)')

    def test_case_11_coverage_comes_from_the_records(self):
        lifecycle = (FIXTURES / 'coverage-lifecycle.md').read_text()
        sidecar = (FIXTURES / 'coverage-sidecar.jsonl').read_text()
        self.assertEqual(expected_tokens(lifecycle, sidecar), (3, 5))
        (self.ws / 'resource-usage.md').write_text(lifecycle)
        (self.ws / SIDECAR).write_text(sidecar)
        self.assertEqual(self.lines('**Lifecycle coverage**'), ['tokens 3/5 (60%)', 'duration 2/5 (40%)'])
        first = sidecar.splitlines()[0]
        stripped = first.replace('"metrics":{"input_tokens":100,"output_tokens":20}', '"metrics":{}')
        self.assertNotEqual(first, stripped)
        (self.ws / SIDECAR).write_text(sidecar.replace(first, stripped, 1))
        self.assertEqual(expected_tokens(lifecycle, self.sidecar_text()), (2, 5))
        self.assert_tokens('tokens 2/5 (40%)')
        self.assertEqual(self.lines('**Lifecycle coverage**')[1], 'duration 2/5 (40%)')

    def test_case_12_spaced_json_numeric_line(self):
        self.closed(telemetry=telemetry_for(RUN_A, {'requests': 1}, provenance='n/a: seeded for the join'))
        line = ('{"schema":"tackle-observability-telemetry/1","captured_at":"2026-01-01T00:00:00Z","collector":"test",'
                '"source":"fixture","scope":"role","scope_id":"x","run_id":"%s",'
                '"metrics": {"input_tokens": 14158, "output_tokens": 912}}\n' % RUN_A)
        (self.ws / SIDECAR).write_text(line)
        self.assert_tokens('tokens 1/1 (100%)')

    def test_case_13_no_token_metrics_need_a_reason(self):
        self.start()
        before = self.snapshot()
        for metrics, provenance in (({'requests': 1}, 'collector'),
                                    ({'requests': 1}, {'collector': 'test'}),
                                    ({'requests': 1}, 'n/a: '),
                                    ({}, 'n/a:no space')):
            with self.subTest(metrics=metrics, provenance=provenance):
                done = self.finish(telemetry=telemetry_for(RUN_A, metrics, provenance=provenance))
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(self.snapshot(), before)

    def test_case_14_standalone_non_token_session_record_is_accepted(self):
        self.interrupted()
        before = len(self.sidecar_lines())
        record = {'captured_at': '2026-01-01T00:00:00Z', 'collector': 'test', 'source': 'fixture', 'scope': 'session',
                  'scope_id': 'session-1', 'run_id': 'n/a',
                  'metrics': {'requests': 1, 'cost': 0.5, 'currency': 'USD'}, 'provenance': 'non-comparable subscription'}
        done = self.record('telemetry', record)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(self.sidecar_lines()), before + 1)
        self.assert_tokens('tokens 0/N (0%)')


if __name__ == '__main__':
    unittest.main()
