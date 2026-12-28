"""One session transcript becomes one usage record.

Guarantee: `scripts/session_usage.py` counts each request once, turns an absent figure into `n/a`,
refuses what it cannot read exactly, and no word of the conversation reaches stdout or stderr.
Failure it catches: a sum that counts a repeated or earlier request, a missing figure read as zero,
or transcript text leaking into the record or the refusal. Consumers: the coordinator and
`scripts/record.py`, which takes the record at role close.

Every session is synthetic and lives in a disposable directory.
"""
import datetime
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

SCRIPT = INSTALL / 'scripts/session_usage.py'
RECORD = INSTALL / 'scripts/record.py'
RUN = 'alpha/role-a/1'
PHRASE = 'the quiet heron waits'
FORMATS = ('claude-code', 'omp')
METRICS = ('input_tokens', 'output_tokens', 'reasoning_tokens', 'cache_read_tokens', 'cache_write_tokens')
NATIVE = {'claude-code': ('input_tokens', 'output_tokens', None, 'cache_read_input_tokens', 'cache_creation_input_tokens'),
          'omp': ('input', 'output', 'reasoningTokens', 'cacheRead', 'cacheWrite')}


def usage(form, values):
    """Native usage object for the five figures; None leaves a figure out."""
    native = {key: value for key, value in zip(NATIVE[form], values) if key and value is not None}
    if form == 'claude-code' and values[2] is not None:
        native['output_tokens_details'] = {'thinking_tokens': values[2]}
    return native


def response(form, request, values=(10, 20, 3, 40, 50), at='2026-01-01T00:00:00Z', model='model-a'):
    message = {'role': 'assistant', 'model': model, 'usage': usage(form, values),
               'content': [{'type': 'text', 'text': PHRASE}, {'type': 'tool_use', 'input': {'command': PHRASE}}]}
    if form == 'claude-code':
        message['id'] = request
        return {'type': 'assistant', 'timestamp': at, 'sessionId': 'session-1', 'message': message}
    message.update(requestId=request, timestamp=1)
    return {'type': 'message', 'id': 'entry-' + request, 'timestamp': at, 'message': message}


def session(form, *responses):
    noise = [{'type': 'user', 'message': {'role': 'user', 'content': PHRASE}},
             {'type': 'message', 'message': {'role': 'toolResult', 'content': PHRASE}},
             ['list', PHRASE]]
    head = [{'type': 'session', 'id': 'session-1', 'title': PHRASE}] if form == 'omp' else []
    return head + noise + list(responses)


class SessionUsage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='session-usage-')
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()

    def write(self, events, name='session.jsonl'):
        path = self.dir / name
        path.write_text(''.join(line if isinstance(line, str) else json.dumps(line) + '\n' for line in events))
        return path

    def run_script(self, path, *extra):
        before = sorted(self.dir.iterdir())
        done = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), str(path), '--run-id', RUN, *extra],
                              capture_output=True, text=True, timeout=60, cwd=self.dir)
        for word in PHRASE.split()[1:]:
            self.assertNotIn(word, done.stdout + done.stderr)
        self.assertEqual(sorted(self.dir.iterdir()), before)
        return done

    def record(self, events, *extra):
        done = self.run_script(self.write(events), *extra)
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        self.assertEqual(done.stdout.count('\n'), 1)
        return json.loads(done.stdout)

    def refused(self, events, cause, *extra):
        done = self.run_script(self.write(events), *extra)
        self.assertEqual((done.returncode, done.stdout), (1, ''))
        self.assertEqual(done.stderr.count('\n'), 1, done.stderr)
        self.assertIn(cause, done.stderr)

    def test_both_formats_sum_exactly(self):
        for form in FORMATS:
            with self.subTest(form=form):
                record = self.record(session(
                    form, response(form, 'first', (1, 2, 3, 4, 5), '2026-01-01T00:00:01Z', 'model-b'),
                    response(form, 'second', (10, 20, 30, 40, 50), '2026-01-01T00:00:02.5Z')))
                captured = datetime.datetime.fromisoformat(record.pop('captured_at').replace('Z', '+00:00'))
                self.assertIsNotNone(captured.tzinfo)
                self.assertEqual(record, {
                    'schema': 'tackle-observability-telemetry/1', 'collector': 'session_usage.py',
                    'source': form + ' session', 'scope': 'role', 'scope_id': 'session-1', 'run_id': RUN,
                    'metrics': dict(zip(METRICS, (11, 22, 33, 44, 55)), requests=2),
                    'provenance': {'models': ['model-a', 'model-b'], 'first_request': '2026-01-01T00:00:01Z',
                                   'last_request': '2026-01-01T00:00:02.500000Z'}})

    def test_subagent_id_wins_over_the_session_id(self):
        event = dict(response('claude-code', 'first'), agentId='agent-7')
        self.assertEqual(self.record([event])['scope_id'], 'agent-7')

    def test_repeated_request_counts_its_last_event_once(self):
        for form in FORMATS:
            with self.subTest(form=form):
                events = (response(form, request, (n,) * 5)
                          for request, n in (('first', 100), ('second', 1), ('first', 200), ('first', 7)))
                record = self.record(session(form, *events))
                self.assertEqual(record['metrics'], dict.fromkeys(METRICS, 8) | {'requests': 2})

    def test_since_counts_only_later_instants_and_says_so(self):
        times = ('2026-01-01T00:00:00Z', '2026-01-01T00:00:00.999Z', '2026-01-01T00:00:01Z',
                 '2026-01-01T00:00:01.001Z', '2026-01-01T02:00:00+01:00')
        for form in FORMATS:
            events = session(form, *(response(form, 'r%d' % i, (10 ** i,) * 5, at) for i, at in enumerate(times)))
            for since in ('2026-01-01T00:00:01Z', '2026-01-01T01:00:01.000+01:00', '2025-12-31T19:00:01-05:00'):
                with self.subTest(form=form, since=since):
                    record = self.record(events, '--since', since)
                    self.assertEqual((record['metrics']['input_tokens'], record['metrics']['requests']), (11100, 3))
                    self.assertEqual(record['provenance']['since'], '2026-01-01T00:00:01Z')
                    self.assertEqual(record['provenance']['first_request'], '2026-01-01T00:00:01Z')
                    self.assertEqual(record['provenance']['last_request'], '2026-01-01T01:00:00Z')

    def test_bad_arguments_exit_2(self):
        path = self.write([response('claude-code', 'first')])
        for since in ('2026-01-01T00:00:00', '2026-01-01', 'yesterday'):
            with self.subTest(since=since):
                done = self.run_script(path, '--since', since)
                self.assertEqual((done.returncode, done.stdout), (2, ''))
                self.assertIn('time with a zone', done.stderr)
        for run_id in ('', 'n/a', 'two words'):
            with self.subTest(run_id=run_id):
                done = self.run_script(path, '--run-id', run_id)
                self.assertEqual((done.returncode, done.stdout), (2, ''))
                self.assertIn('expected a Run ID', done.stderr)
        done = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), str(path)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout), (2, ''))
        self.assertIn('--run-id', done.stderr)

    def test_zero_is_a_figure_and_a_missing_model_is_na(self):
        event = response('claude-code', 'first', (0, 0, 0, 0, 0))
        del event['message']['model']
        record = self.record([event])
        self.assertEqual(record['metrics'], dict.fromkeys(METRICS, 0) | {'requests': 1})
        self.assertEqual(record['provenance']['models'], ['n/a'])

    def test_absent_figure_is_na_and_the_others_add_up(self):
        for form in FORMATS:
            with self.subTest(form=form):
                record = self.record(session(form, response(form, 'first', (1, 2, 3, 4, 5)),
                                             response(form, 'second', (1, 2, None, None, 5))))
                self.assertEqual(record['metrics'], {
                    'input_tokens': 2, 'output_tokens': 4, 'reasoning_tokens': 'n/a',
                    'cache_read_tokens': 'n/a', 'cache_write_tokens': 10, 'requests': 2})

    def test_invalid_figure_is_refused_without_repeating_it(self):
        for form in FORMATS:
            for position, metric in enumerate(METRICS):
                for value in (-987654, True, PHRASE, 1.5):
                    with self.subTest(form=form, metric=metric, value=value):
                        values = [1] * 5
                        values[position] = value
                        events = session(form, response(form, 'first', values))
                        self.refused(events, 'invalid ' + metric)
                        self.assertNotIn('987654', self.run_script(self.write(events)).stderr)
        event = response('claude-code', 'first')
        event['message']['usage'] = PHRASE
        self.refused([event], 'invalid usage')
        event['message']['usage'] = {'input_tokens': 1, 'output_tokens_details': PHRASE}
        self.refused([event], 'invalid reasoning_tokens')

    def test_damaged_identifiers_are_refused_without_repeating_them(self):
        for field, label in (('id', 'request id'), ('model', 'model')):
            with self.subTest(field=field):
                event = response('claude-code', 'first')
                event['message'][field] = PHRASE
                self.refused([event], 'line 1 has a missing or invalid ' + label)
        for field, value, cause in (('sessionId', PHRASE, 'session id'), ('sessionId', None, 'session id'),
                                    ('timestamp', PHRASE, 'time'), ('timestamp', '2026-01-01T00:00:00', 'time'),
                                    ('timestamp', 5, 'time'), ('timestamp', '0001-01-01T00:00:00+01:00', 'time'),
                                    ('message', PHRASE, 'message')):
            with self.subTest(field=field, value=value):
                self.refused([dict(response('claude-code', 'first'), **{field: value})], 'invalid ' + cause)
        events = session('omp', response('omp', 'first'))
        del events[0]['id']
        self.refused(events, 'line 1 has a missing or invalid session id')
        self.refused(session('omp', response('omp', 'first'))[1:], 'session id')

    def test_two_sessions_in_one_file_are_refused(self):
        second = dict(response('claude-code', 'second'), sessionId='session-2')
        self.refused([response('claude-code', 'first'), second], 'session id')

    def test_broken_line_is_named_by_number_only(self):
        for line in ('{"text": "%s\n' % PHRASE, PHRASE + '\n', '[' * 100000 + '\n'):
            with self.subTest(line=line[:10]):
                self.refused([response('claude-code', 'first'), '\n', line], 'line 3 ')

    def test_session_without_figures_is_refused(self):
        for form in FORMATS:
            with self.subTest(form=form):
                self.refused(session(form), 'no model responses')
                self.refused(session(form, response(form, 'first')), 'at or after', '--since', '2027-01-01T00:00:00Z')
                self.refused(session(form, response(form, 'first', (None, None, 3, 4, 5))), 'no complete input or output total')
        self.refused([], 'no model responses')

    def test_one_of_input_or_output_is_enough(self):
        record = self.record([response('claude-code', 'first', (None, 2, None, None, None))])
        self.assertEqual((record['metrics']['input_tokens'], record['metrics']['output_tokens']), ('n/a', 2))

    def test_unknown_and_mixed_formats_are_refused(self):
        self.refused([{'type': 'turn.completed', 'usage': {'input_tokens': 1}},
                      {'type': 'token_usage_record', 'payload': {'text': PHRASE}}], 'no model responses')
        self.refused(session('omp', response('omp', 'first'), response('claude-code', 'second')), 'mixed')

    def test_link_and_unreadable_paths_are_refused(self):
        target = self.write([response('claude-code', 'first')])
        link = self.dir / 'link.jsonl'
        link.symlink_to(target)
        for path, cause in ((link, 'link'), (self.dir / 'absent.jsonl', 'cannot read'), (self.dir, 'cannot read')):
            with self.subTest(cause=cause, path=path.name):
                done = self.run_script(path)
                self.assertEqual((done.returncode, done.stdout, done.stderr.count('\n')), (1, '', 1))
                self.assertIn(cause, done.stderr)

    def run_on_altered_os(self, alteration, path):
        code = ('import os, runpy, sys; %s; sys.argv = sys.argv[1:]; '
                'runpy.run_path(sys.argv[0], run_name="__main__")' % alteration)
        return subprocess.run([sys.executable, '-I', '-B', '-c', code, str(SCRIPT), str(path), '--run-id', RUN],
                              capture_output=True, text=True, timeout=60)

    def test_link_is_refused_without_no_follow_and_when_it_appears_after_the_check(self):
        target = self.write([response('claude-code', 'first')])
        link = self.dir / 'link.jsonl'
        link.symlink_to(target)
        no_flag, after_check = 'del os.O_NOFOLLOW', 'os.path.islink = lambda path: False'
        self.assertEqual(self.run_on_altered_os(no_flag, target).returncode, 0)
        for alteration in (no_flag, after_check):
            with self.subTest(alteration=alteration):
                done = self.run_on_altered_os(alteration, link)
                self.assertEqual((done.returncode, done.stdout), (1, ''))

    def test_record_writer_takes_the_record_at_role_close(self):
        record = self.record(session('omp', response('omp', 'first')))
        del record['schema']
        ws = self.dir / 'ws'
        ws.mkdir()
        (ws / 'resource-usage.md').write_text(
            '# Usage\n\nSchema: tackle-observability/2\n\n'
            '| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |\n'
            '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n')
        row = {'run_id': RUN, 'task': 'unit-a', 'role': 'worker'}
        for data in (dict(row, event='start'), dict(row, event='finish', outcome='success', telemetry=record)):
            (ws / 'spec.json').write_text(json.dumps({'schema': 'tackle-record/1', 'kind': 'lifecycle', 'data': data}))
            done = subprocess.run([sys.executable, '-I', '-B', str(RECORD), '--workspace', str(ws), '--spec', 'spec.json'],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
        (line,) = (ws / 'resource-usage.telemetry.jsonl').read_text().splitlines()
        written = json.loads(line)
        self.assertEqual((written['run_id'], written['metrics']), (RUN, record['metrics']))


if __name__ == '__main__':
    unittest.main()
