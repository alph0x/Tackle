"""Case: harness events in one shared format -- the envelope, the registry entry and the adapter contract kit."""
import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', '..'))
SCRIPT = os.path.join(ROOT, 'maintaining', 'hook_event.py')
BINDING = os.path.join(ROOT, 'skills', 'tackle', 'scripts', 'binding.py')
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')
ADAPTER = os.path.join(FIXTURES, 'codex.py')
SPEC = importlib.util.spec_from_file_location('hook_event_under_test', SCRIPT)
he = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(he)


def load(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


REGISTRY = load(os.path.join(FIXTURES, 'registry.json'))
PAYLOADS = sorted((name, load(os.path.join(FIXTURES, 'codex', name)))
                  for name in os.listdir(os.path.join(FIXTURES, 'codex')) if name.endswith('.json'))
ADAPTER_SOURCE = open(ADAPTER, encoding='utf-8').read()


def fixture(name):
    return copy.deepcopy(dict(PAYLOADS)[name])


def reference():
    return he.load_adapter(ADAPTER)[0]


def build(native=None, env=None, adapter=None, **options):
    f = fixture('pre_tool.json')
    return he.make_envelope(adapter or reference(), f['native'] if native is None else native,
                            f['env'] if env is None else env, REGISTRY['entries'], clock=lambda: 0, **options)


def envelope():
    built, problems = build()
    assert not problems, problems
    return built


class Adapter:
    """A minimal in-memory adapter whose parse returns a fixed body."""
    ID = 'codex'
    TOOL_MAP = {'Bash': 'shell'}

    def __init__(self, body):
        self.body = body

    def parse(self, native):
        return copy.deepcopy(self.body)


def body(**changes):
    value = {'surface': None, 'version': None, 'event': 'pre_tool', 'native_event': 'PreToolUse',
             'session': 'sess-alpha', 'agent': None, 'parent_agent': None, 'call_id': 'call-alpha-one',
             'host_time': None, 'native_tool': 'Bash', 'paths': [], 'argv': ['ls'], 'cwd': '/work/demo'}
    value.update(changes)
    return value


class KitCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='tackle-hook-event-')
        self.addCleanup(self.tmp.cleanup)

    def variant(self, *replacements, fixtures=None, registry=None, name='codex.py'):
        """Run the kit on a copy of the reference adapter with the given source replacements."""
        source = ADAPTER_SOURCE
        for old, new in replacements:
            self.assertIn(old, source)
            source = source.replace(old, new)
        path = os.path.join(self.tmp.name, name)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(source)
        chosen = PAYLOADS if fixtures is None else fixtures
        return he.kit(path, REGISTRY if registry is None else registry, copy.deepcopy(chosen))


class EnvelopeTests(unittest.TestCase):
    def test_every_recorded_payload_round_trips_through_the_envelope(self):
        claimed = 0
        for name, f in PAYLOADS:
            built, problems = he.make_envelope(reference(), f['native'], f['env'], REGISTRY['entries'],
                                               config_source=f['config_source'], clock=lambda: 0)
            self.assertEqual(problems, [], name)
            if f['expect']['event'] is None:
                self.assertIsNone(built, name)
                continue
            claimed += 1
            self.assertEqual(list(built), list(he.FIELDS), name)
            again = json.loads(json.dumps(built))
            self.assertEqual(again, built, name)
            self.assertEqual(he.validate_envelope(again), [], name)
            self.assertEqual({k: built[k] for k in f['expect']}, f['expect'], name)
            self.assertEqual(built['payload_sha256'], hashlib.sha256(
                json.dumps(f['native'], sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest())
            self.assertEqual(built['observed_at'], '1970-01-01T00:00:00Z')
        self.assertEqual(claimed, 5)

    def test_an_unknown_top_level_field_is_refused_and_never_dropped(self):
        value = envelope()
        value['mood'] = 'calm'
        self.assertEqual(he.validate_envelope(value), ['unknown-field: mood'])
        self.assertEqual(build(adapter=Adapter(body(mood='calm'))), (None, ['unknown-field: mood']))

    def test_a_missing_field_is_refused(self):
        value = envelope()
        del value['call_id']
        self.assertEqual(he.validate_envelope(value), ['missing-field: call_id'])
        parsed = body()
        del parsed['host_time']
        self.assertEqual(build(adapter=Adapter(parsed)), (None, ['missing-field: host_time']))

    def test_an_optional_extension_survives_unchanged(self):
        note = {'x-vendor-note': {'level': 2, 'tags': ['a', 'b']}}
        built, problems = build(adapter=Adapter(body(ext=note)))
        self.assertEqual(problems, [])
        self.assertEqual(built['ext'], note)
        self.assertEqual(json.loads(json.dumps(built))['ext'], note)
        self.assertEqual(he.validate_envelope(json.loads(json.dumps(built))), [])
        self.assertEqual(build(adapter=Adapter(body(ext={'vendor': 1})))[1], ['bad-ext-key: vendor'])
        self.assertEqual(build(adapter=Adapter(body(ext={'x-raw': {'prompt': 'hi'}})))[1], ['content-field: prompt'])

    def test_another_major_version_is_a_mismatch(self):
        for schema, problem in (('tackle-hook-event/2', ['version-mismatch: tackle-hook-event/2']),
                                ('tackle-hook-event/1.1', ["bad-schema: 'tackle-hook-event/1.1'"]),
                                ('tackle-binding/1', ["bad-schema: 'tackle-binding/1'"]),
                                (None, ['bad-schema: None'])):
            value = envelope()
            value['schema'] = schema
            self.assertEqual(he.validate_envelope(value), problem, schema)
        registry = copy.deepcopy(REGISTRY)
        registry['schema'] = 'tackle-harness-registry/2'
        self.assertEqual(he.validate_registry(registry), ['version-mismatch: tackle-harness-registry/2'])
        f = fixture('pre_tool.json')
        f['schema'] = 'tackle-hook-fixture/3'
        self.assertEqual(he.validate_fixture(f), ['version-mismatch: tackle-hook-fixture/3'])

    def test_each_envelope_field_is_checked(self):
        cases = (
            ('harness', 'Codex'), ('surface', ''), ('version', 3), ('event', 'teleport'), ('native_event', ''),
            ('sender', 'Cursor!'), ('sender_evidence', ['payload:permission_mode', 'payload:model']),
            ('session', ''), ('binding_session', 'other'), ('agent', 7), ('parent_agent', ''), ('call_id', 5),
            ('host_time', ''), ('tool', 'teleport'), ('native_tool', ''), ('paths', ['relative/path']),
            ('paths', ['/b', '/a']), ('paths', ['/a', '/a']), ('paths', ['/a/../b']), ('argv', 'ls -la'),
            ('argv', ['ls', 3]), ('cwd', 'work'), ('observed_at', '1970-01-01 00:00:00'), ('config_source', 'cloud'),
            ('payload_sha256', 'ABC'), ('harness', 5), ('sender', 5), ('sender_evidence', ['bogus']),
            ('sender_evidence', [5]))
        for name, value in cases:
            bad = envelope()
            bad[name] = value
            self.assertIn('bad-field: ' + name, he.validate_envelope(bad), (name, value))
        bad = envelope()
        bad['idempotency_key'] = '0' * 64
        self.assertEqual(he.validate_envelope(bad), ['bad-field: idempotency_key'])
        bad = envelope()
        bad['native_tool'], bad['tool'] = None, 'shell'
        self.assertEqual(he.validate_envelope(bad), ['bad-field: tool'])
        bad = envelope()
        bad['sender'], bad['binding_session'] = 'unknown', None
        bad['idempotency_key'] = he.idempotency_key('unknown', bad['session'], 'pre_tool', bad['call_id'],
                                                    bad['payload_sha256'])
        self.assertEqual(he.validate_envelope(bad), ['bad-field: sender_evidence'])
        self.assertEqual(he.validate_envelope(['not', 'an', 'object']), ['not-an-object'])
        self.assertEqual(he.validate_envelope(envelope()), [])

    def test_the_envelope_carries_no_content_field(self):
        self.assertEqual(set(he.FIELDS) & he.CONTENT, set())
        built = envelope()
        native = fixture('pre_tool.json')['native']
        self.assertNotIn('transcript_path', json.dumps(built))
        self.assertNotIn(native['transcript_path'], json.dumps(built))

    def test_the_same_payload_under_two_configuration_sources_has_one_key(self):
        project, _ = build(config_source='project')
        user, _ = build(config_source='user')
        self.assertEqual((project['config_source'], user['config_source']), ('project', 'user'))
        self.assertEqual(project['idempotency_key'], user['idempotency_key'])
        expected = hashlib.sha256(json.dumps(['codex', 'sess-alpha', 'pre_tool', 'call', 'call-alpha-one'],
                                             separators=(',', ':')).encode('utf-8')).hexdigest()
        self.assertEqual(project['idempotency_key'], expected)
        other, _ = build(adapter=Adapter(body(call_id='call-alpha-two')))
        self.assertNotEqual(other['idempotency_key'], project['idempotency_key'])
        first, _ = build(adapter=Adapter(body(call_id=None)))
        native = fixture('pre_tool.json')['native']
        native['tool_input'] = {'command': 'ls -la'}
        second, _ = build(native=native, adapter=Adapter(body(call_id=None)))
        self.assertNotEqual(first['idempotency_key'], second['idempotency_key'])
        self.assertEqual(first['idempotency_key'], hashlib.sha256(json.dumps(
            ['codex', 'sess-alpha', 'pre_tool', 'payload', first['payload_sha256']],
            separators=(',', ':')).encode('utf-8')).hexdigest())

    def test_paths_are_absolute_normalized_sorted_and_unique(self):
        built, problems = build(adapter=Adapter(body(paths=['b.txt', '/work/demo/a/../b.txt', 'sub/./c.txt'],
                                                     cwd='/work/demo/')))
        self.assertEqual(problems, [])
        self.assertEqual(built['paths'], ['/work/demo/b.txt', '/work/demo/sub/c.txt'])
        self.assertEqual(built['cwd'], '/work/demo')
        self.assertEqual(build(adapter=Adapter(body(paths=['b.txt'], cwd=None))), (None, ["bad-path: 'b.txt'"]))
        self.assertEqual(build(adapter=Adapter(body(paths='b.txt'))), (None, ['bad-path: None']))
        self.assertEqual(build(adapter=Adapter(body(paths=[], cwd='work'))), (None, ['bad-field: cwd']))

    def test_tools_go_through_the_adapter_map(self):
        self.assertEqual(build(adapter=Adapter(body(native_tool='Teleport')))[0]['tool'], 'other')
        self.assertEqual(build(adapter=Adapter(body(native_tool='Bash')))[0]['tool'], 'shell')
        self.assertIsNone(build(adapter=Adapter(body(native_tool=None)))[0]['tool'])

    def test_detection_fills_only_what_the_payload_does_not_say(self):
        detected = {'surface': 'cli', 'version': '0.173.0'}
        self.assertEqual([build(detected=detected)[0][k] for k in ('surface', 'version')], ['cli', '0.173.0'])
        built = build(adapter=Adapter(body(surface='desktop-app', version='9.9')), detected=detected)[0]
        self.assertEqual([built['surface'], built['version']], ['desktop-app', '9.9'])
        self.assertEqual([envelope()['surface'], envelope()['version']], [None, None])

    def test_a_parse_that_is_not_an_object_or_no_claim(self):
        self.assertEqual(build(adapter=Adapter(None)), (None, []))
        self.assertEqual(build(adapter=Adapter(['pre_tool'])), (None, ['bad-parse: not an object']))


class SenderTests(unittest.TestCase):
    def sender(self, env, native=None):
        return he.identify_sender(fixture('foreign_cursor.json')['native'] if native is None else native, env,
                                  REGISTRY['entries'])

    def test_a_payload_from_another_harness_is_attributed_to_its_real_sender(self):
        self.assertEqual(self.sender({'CURSOR_VERSION': '1', 'CLAUDE_PROJECT_DIR': '/w'}), ('cursor', ['env:CURSOR_VERSION']))
        self.assertEqual(self.sender({'CLAUDECODE': '1'}), ('claude_code', ['env:CLAUDECODE', 'payload:hook_event_name']))
        self.assertEqual(self.sender({'CLAUDE_PROJECT_DIR': '/w'}), ('unknown', []))
        self.assertEqual(self.sender({'CURSOR_VERSION': ''}), ('unknown', []))
        self.assertEqual(self.sender({}, native=fixture('pre_tool.json')['native']),
                         ('codex', ['payload:model', 'payload:permission_mode']))
        self.assertEqual(self.sender({}, native=['PreToolUse']), ('unknown', []))

    def test_two_matching_harnesses_leave_the_sender_unknown(self):
        self.assertEqual(self.sender({'CURSOR_VERSION': '1', 'CLAUDECODE': '1'}), ('unknown', []))
        self.assertEqual(self.sender({'CLAUDECODE': '1'}, native=fixture('pre_tool.json')['native']), ('unknown', []))

    def test_claude_project_dir_is_never_a_sender_signal(self):
        registry = copy.deepcopy(REGISTRY)
        registry['entries'][2]['sender_signals']['env'].append('CLAUDE_PROJECT_DIR')
        self.assertEqual(he.validate_registry(registry), ['entry 2: not-a-signal: CLAUDE_PROJECT_DIR'])

    def test_an_unknown_sender_gets_no_binding_session(self):
        self.assertIsNone(he.binding_session('unknown', 'sess-alpha'))
        self.assertEqual(he.binding_session('codex', 'sess-alpha'), 'sess-alpha')
        self.assertIsNone(he.binding_session('codex', 'has space'))
        self.assertIsNone(he.binding_session('codex', None))
        built = build(env={'CLAUDE_PROJECT_DIR': '/w'}, native=fixture('foreign_unknown.json')['native'])[0]
        self.assertEqual((built['sender'], built['binding_session']), ('unknown', None))

    def test_binding_sessions_follow_the_binding_script(self):
        with tempfile.TemporaryDirectory(prefix='tackle-hook-event-binding-') as checkout:
            for session in ('sess-alpha', 'a', 'A.b_c-d', 'x' * 128, 'x' * 129, '-lead', 'has space', 'é', ''):
                done = subprocess.run([sys.executable, '-I', '-B', BINDING, 'resolve', '--checkout', os.path.realpath(checkout),
                                       '--session', session], capture_output=True, text=True)
                self.assertEqual(done.returncode != 2, he.binding_session('codex', session) is not None, session)

    def test_the_response_is_translated_for_the_actual_sender(self):
        deny = {'event': 'pre_tool', 'verdict': 'deny', 'reason': 'protected path', 'context': None}
        own = envelope()
        response = he.respond_for(reference(), own, deny)
        self.assertEqual(response['exit'], 0)
        self.assertEqual(json.loads(response['stdout'])['hookSpecificOutput']['permissionDecision'], 'deny')
        foreign = build(env={'CURSOR_VERSION': '1'}, native=fixture('foreign_cursor.json')['native'])[0]
        self.assertEqual(he.respond_for(reference(), foreign, deny), {'exit': 2, 'stdout': '', 'stderr': 'protected path\n'})
        advise = dict(deny, verdict='advise', reason=None, context='note')
        self.assertEqual(he.respond_for(reference(), foreign, advise), {'exit': 0, 'stdout': '', 'stderr': ''})


class RegistryTests(unittest.TestCase):
    def entry(self, **capabilities):
        registry = copy.deepcopy(REGISTRY)
        registry['entries'][0]['capabilities'].update(capabilities)
        return he.validate_registry(registry)

    def test_the_reference_registry_is_valid(self):
        self.assertEqual(he.validate_registry(REGISTRY), [])

    def test_capability_status_needs_matching_evidence(self):
        ok = {'status': 'verified', 'evidence_kind': 'probe', 'source': 'probe record', 'checked_at': '2026-12-16'}
        self.assertEqual(self.entry(post_tool=ok), [])
        cases = (dict(ok, evidence_kind='changelog'), dict(ok, status='documented-unverified', evidence_kind='probe'),
                 dict(ok, status='unsupported', source=None), dict(ok, status='unsupported', source=''),
                 dict(ok, checked_at='16 Dec'), dict(ok, status='unknown'), dict(ok, status='maybe'),
                 dict(ok, status='partial', evidence_kind=None), dict(ok, checked_at=None))
        for value in cases:
            self.assertEqual(self.entry(post_tool=value), ['entry 0: bad-capability: post_tool'], value)
        self.assertEqual(self.entry(post_tool={'status': 'unknown', 'evidence_kind': None, 'source': 'a note',
                                               'checked_at': None}), [])
        self.assertEqual(self.entry(teleport=ok), ['entry 0: unknown-capability: teleport'])
        self.assertEqual(self.entry(post_tool=dict(ok, extra=1)), ['entry 0: post_tool unknown-field: extra'])
        self.assertEqual(self.entry(post_tool='verified'), ['entry 0: bad-capability: post_tool'])

    def test_entries_are_closed_and_named_by_their_adapter(self):
        def problems(change):
            registry = copy.deepcopy(REGISTRY)
            change(registry['entries'][0])
            return he.validate_registry(registry)
        self.assertEqual(problems(lambda e: e.update(adapter='codex_cli.py')), ['entry 0: bad-field: adapter'])
        self.assertEqual(problems(lambda e: e.update(level=4)), ['entry 0: unknown-field: level'])
        self.assertEqual(problems(lambda e: e.pop('name')), ['entry 0: missing-field: name'])
        self.assertEqual(problems(lambda e: e.update(id='Codex')), ['entry 0: bad-field: id', 'entry 0: bad-field: adapter'])
        self.assertEqual(problems(lambda e: e.update(name='')), ['entry 0: bad-field: name'])
        self.assertEqual(problems(lambda e: e.update(surfaces={'cli': []})), ['entry 0: bad-field: surfaces'])
        self.assertEqual(problems(lambda e: e.update(capabilities=[])), ['entry 0: bad-field: capabilities'])
        self.assertEqual(problems(lambda e: e.update(sender_signals={'env': [], 'payload_keys': []})),
                         ['entry 0: no-sender-signal'])
        self.assertEqual(problems(lambda e: e.update(sender_signals={'env': ['lower'], 'payload_keys': []})),
                         ['entry 0: bad-field: sender_signals'])
        self.assertEqual(problems(lambda e: e.update(ext={'x-cost': 'low', 'cost': 1})), ['entry 0: bad-ext-key: cost'])
        registry = copy.deepcopy(REGISTRY)
        registry['entries'].append(copy.deepcopy(registry['entries'][1]))
        self.assertEqual(he.validate_registry(registry), ['duplicate-id: cursor'])
        registry = copy.deepcopy(REGISTRY)
        registry['entries'][1]['sender_signals'] = {'env': [], 'payload_keys': []}
        self.assertEqual(he.validate_registry(registry), [])
        self.assertEqual(he.validate_registry({'schema': he.REGISTRY, 'entries': {}}), ['bad-field: entries'])
        self.assertEqual(he.validate_registry({'schema': he.REGISTRY}), ['missing-field: entries'])
        self.assertEqual(he.validate_registry(['entries']), ['not-an-object'])
        self.assertEqual(he.validate_registry({'schema': he.REGISTRY, 'entries': [5]}), ['entry 0: not-an-object'])
        self.assertEqual(problems(lambda e: e.update(id='unknown', adapter='unknown.py')), ['entry 0: bad-field: id'])
        self.assertEqual(problems(lambda e: e.update(sender_signals={'env': 'CURSOR', 'payload_keys': []})),
                         ['entry 0: bad-field: sender_signals'])
        self.assertEqual(problems(lambda e: e.update(ext=[])), ['entry 0: bad-field: ext'])

    def test_fixtures_are_checked(self):
        for name, f in PAYLOADS:
            self.assertEqual(he.validate_fixture(f), [], name)
        f = fixture('unclaimed.json')
        f['expect']['sender'] = 'codex'
        self.assertEqual(he.validate_fixture(f), ['bad-field: expect'])
        f = fixture('pre_tool.json')
        f['expect']['event'] = 'teleport'
        self.assertEqual(he.validate_fixture(f), ['bad-field: expect'])
        f = fixture('pre_tool.json')
        f['expect']['mood'] = 'calm'
        self.assertEqual(he.validate_fixture(f), ['bad-field: expect'])
        f = fixture('pre_tool.json')
        f['env']['N'] = 1
        f['source'] = ''
        self.assertEqual(he.validate_fixture(f), ['bad-field: source', 'bad-field: env'])
        for name, value in (('sender', 'Bad!'), ('sender', 5), ('surface', ''), ('version', ''),
                            ('config_source', 'cloud')):
            f = fixture('pre_tool.json')
            f[name] = value
            self.assertEqual(he.validate_fixture(f), ['bad-field: ' + name], (name, value))
        self.assertEqual(he.validate_fixture('fixture'), ['not-an-object'])

    def test_helpers_of_the_digest_and_the_leak_scan(self):
        self.assertEqual(he.digest({'b': 'é', 'a': [1, 2]}),
                         hashlib.sha256('{"a":[1,2],"b":"é"}'.encode('utf-8')).hexdigest())
        self.assertEqual(he.strings({'a': ['12345678', '1234567', {'b': 'abcdefgh'}]}), ['12345678', 'abcdefgh'])
        self.assertEqual(he.leaks({'a': [{'prompt': 'secret words here'}], 'b': 'not content at all'}),
                         ['secret words here'])
        self.assertEqual(he.response_problems({'exit': 255, 'stdout': '', 'stderr': ''}), [])
        for value in (True, -1, 256, '0'):
            self.assertEqual(he.response_problems({'exit': value, 'stdout': '', 'stderr': ''}), ['bad-response: types'])
        self.assertEqual(he.response_problems({'exit': 0, 'stdout': None, 'stderr': ''}), ['bad-response: types'])
        self.assertEqual(he.response_problems({'exit': 0, 'stdout': '', 'stderr': b''}), ['bad-response: types'])
        bad = envelope()
        bad['ext'] = []
        self.assertEqual(he.validate_envelope(bad), ['bad-field: ext'])
        bad = envelope()
        bad['capabilities'] = {}
        del bad['ext']
        self.assertEqual(he.validate_envelope(bad), ['missing-field: ext', 'unknown-field: capabilities'])


class ContractKitTests(KitCase):
    def test_the_codex_reference_adapter_passes_the_kit_without_exceptions(self):
        report = he.kit(ADAPTER, REGISTRY, copy.deepcopy(PAYLOADS))
        self.assertEqual(report, {'schema': 'tackle-hook-kit/1', 'adapter': 'codex', 'fixtures': 6, 'passed': True,
                                  'findings': []})
        source = open(SCRIPT, encoding='utf-8').read().lower()
        for name in ('codex', 'cursor', 'gemini', 'copilot', 'opencode'):
            self.assertNotIn(name, source)

    def test_an_unknown_event_yields_no_claim(self):
        report = self.variant(("NATIVE = {'PreToolUse'", "NATIVE = {'PermissionRequest': 'pre_tool', 'PreToolUse'"))
        self.assertEqual(report['findings'], ['unclaimed.json: claimed an event it should not claim'])

    def test_a_capability_declared_but_absent_from_the_registry_fails_the_kit(self):
        report = self.variant(("'session_start'))", "'session_start', 'post_tool'))"))
        self.assertIn('capability-not-in-registry: post_tool', report['findings'])
        report = self.variant(("'session_start'))", "'session_start', 'telemetry', 'task_start'))"))
        self.assertEqual(report['findings'][:2], ['capability-not-in-registry: task_start',
                                                  'capability-not-in-registry: telemetry'])
        registry = copy.deepcopy(REGISTRY)
        registry['entries'][0]['capabilities']['mcp'] = {
            'status': 'partial', 'evidence_kind': 'doc', 'source': 'docs', 'checked_at': '2026-12-15'}
        self.assertEqual(self.variant(registry=registry)['findings'], ['capability-not-declared: mcp'])
        self.assertEqual(self.variant(("frozenset(('pre_tool'", "frozenset(('teleport', 'pre_tool'"))['findings'],
                         ['unknown-capability: teleport'])

    def test_a_payload_from_another_harness_claimed_by_its_loader_fails_the_kit(self):
        registry = copy.deepcopy(REGISTRY)
        registry['entries'][0]['sender_signals'] = {'env': [], 'payload_keys': ['hook_event_name']}
        findings = self.variant(registry=registry)['findings']
        self.assertIn('foreign_cursor.json: sender is unknown, the payload came from cursor', findings)
        self.assertIn('foreign_unknown.json: sender is codex, the payload came from unknown', findings)

    def test_a_payload_leaking_content_fails_the_kit(self):
        report = self.variant(("'argv': shlex.split(command) if isinstance(command, str) else None",
                               "'argv': [native['last_assistant_message']] if 'last_assistant_message' in native "
                               "else shlex.split(command) if isinstance(command, str) else None"))
        self.assertIn('turn_end.json: content-leak', report['findings'])
        report = self.variant(("'parent_agent': None,", "'parent_agent': None, 'ext': {'x-said': native.get('last_assistant_message')},"))
        self.assertIn('turn_end.json: content-leak', report['findings'])

    def test_unexpected_fields_and_versions_fail_the_kit(self):
        report = self.variant(("'parent_agent': None,", "'parent_agent': None, 'mood': 'calm',"))
        self.assertIn('pre_tool.json: unknown-field: mood', report['findings'])
        self.assertEqual(self.variant(("tackle-adapter/1", "tackle-adapter/2")),
                         {'schema': 'tackle-hook-kit/1', 'adapter': 'codex', 'fixtures': 0, 'passed': False,
                          'findings': ['version-mismatch: tackle-adapter/2']})
        self.assertEqual(self.variant(("tackle-adapter/1", "tackle-adapter/1.1"))['findings'],
                         ["bad-schema: 'tackle-adapter/1.1'"])
        report = self.variant(("def respond(decision):\n", "def respond(decision):\n    try:\n        os.system('true')\n"
                               "    except PermissionError:\n        pass\n"))
        self.assertIn('forbidden-effect: pre_tool.json respond allow: os.system', report['findings'])
        self.assertEqual(self.variant(("ID = 'codex'", "ID = 'other'"), name='codex.py')['findings'][0], 'bad-attribute: ID')
        self.assertEqual(self.variant(("def respond(", "def answer("))['findings'], ['missing-attribute: respond'])
        self.assertEqual(self.variant(("'Bash': 'shell'", "'Bash': 'terminal'"))['findings'], ['bad-attribute: TOOL_MAP'])
        self.assertEqual(self.variant(("EVIDENCE = (", "EVIDENCE = () and ("))['findings'], ['bad-attribute: EVIDENCE'])
        self.assertEqual(self.variant(("LIMITS = (", "LIMITS = ('',) + ("))['findings'], ['bad-attribute: LIMITS'])
        self.assertEqual(self.variant(("SURFACES = {'cli': ['0.173.0']}", "SURFACES = {}"))['findings'], ['bad-attribute: SURFACES'])
        self.assertEqual(self.variant(("CAPABILITIES = frozenset(", "CAPABILITIES = str("))['findings'], ['bad-attribute: CAPABILITIES'])
        self.assertEqual(self.variant(("def detect(", "detect = 3\ndef unused("))['findings'], ['bad-attribute: detect'])
        report = self.variant(("SURFACES = {'cli': ['0.173.0']}", "SURFACES = {'cli': ['0.173.0', '0.174.0']}"))
        self.assertEqual(report['findings'], ['surfaces-differ'] + ['missing-fixture: cli 0.174.0 %s' % e
                                                                     for e in ('pre_tool', 'session_start', 'turn_end')])
        broken = os.path.join(self.tmp.name, 'broken.py')
        with open(broken, 'w', encoding='utf-8') as handle:
            handle.write('raise ImportError("no")\n')
        self.assertEqual(he.kit(broken, REGISTRY, PAYLOADS), {'schema': 'tackle-hook-kit/1', 'adapter': None, 'fixtures': 0,
                                                              'passed': False, 'findings': ['adapter-error: import: ImportError']})
        registry = copy.deepcopy(REGISTRY)
        registry['entries'][0]['adapter'] = None
        self.assertEqual(self.variant(registry=registry)['findings'], ['entry-adapter-differs'])
        registry['entries'] = registry['entries'][1:]
        self.assertEqual(self.variant(registry=registry), {'schema': 'tackle-hook-kit/1', 'adapter': 'codex', 'fixtures': 0,
                                                           'passed': False, 'findings': ['no-entry']})
        self.assertEqual(self.variant(("SURFACES = {'cli': ['0.173.0']}", "SURFACES = {'cli': []}"))['findings'],
                         ['bad-attribute: SURFACES'])
        self.assertEqual(self.variant(("SURFACES = {'cli': ['0.173.0']}", "SURFACES = {'': ['0.173.0']}"))['findings'],
                         ['bad-attribute: SURFACES'])
        registry['schema'] = 'tackle-harness-registry/2'
        self.assertEqual(self.variant(registry=registry)['findings'], ['registry: version-mismatch: tackle-harness-registry/2'])

    def test_missing_fixtures_fail_the_kit(self):
        def without(*names):
            return self.variant(fixtures=[(n, f) for n, f in PAYLOADS if n not in names])['findings']
        self.assertEqual(without('foreign_cursor.json', 'foreign_unknown.json'), ['missing-fixture: foreign-sender'])
        self.assertEqual(without('unclaimed.json'), ['missing-fixture: unclaimed-event'])
        self.assertEqual(without('turn_end.json'), ['missing-fixture: cli 0.173.0 turn_end'])
        self.assertEqual(without('pre_tool.json'), ['missing-fixture: cli 0.173.0 pre_tool'])
        report = self.variant(("NATIVE = {'PreToolUse': 'pre_tool', 'Stop': 'turn_end', ", "NATIVE = {'PreToolUse': 'pre_tool', "))
        self.assertEqual(report['findings'], ['turn_end.json: no envelope'])
        broken = copy.deepcopy(PAYLOADS) + [('broken.json', {'schema': 'tackle-hook-fixture/1'})]
        self.assertEqual(self.variant(fixtures=broken)['findings'][0], 'broken.json: missing-field: source')

    def test_an_expected_field_that_differs_fails_the_kit(self):
        fixtures = copy.deepcopy(PAYLOADS)
        dict(fixtures)['pre_tool.json']['expect']['tool'] = 'read'
        self.assertEqual(self.variant(fixtures=fixtures)['findings'], ["pre_tool.json: tool is 'shell', expected 'read'"])
        self.assertEqual(self.variant(("'cwd': native.get('cwd'),", "'cwd': 'relative',"))['findings'][:2],
                         ['foreign_cursor.json: bad-field: cwd', 'foreign_unknown.json: bad-field: cwd'])

    def test_deny_must_block_and_allow_must_be_silent(self):
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 0, 'stdout': '', 'stderr': ''}"))
        self.assertEqual(report['findings'], ['pre_tool.json respond deny: deny does not block'])
        report = self.variant(("    return {'exit': 0, 'stdout': '', 'stderr': ''}\n\n\ndef config",
                               "    return {'exit': 0, 'stdout': '', 'stderr': str(decision['context'] or '') + 'tackle contract kit refusal'}\n\n\ndef config"))
        self.assertIn('pre_tool.json respond allow: allow is not silent', report['findings'])
        report = self.variant(("    return {'exit': 0, 'stdout': '', 'stderr': ''}\n\n\ndef config",
                               "    return {'exit': 1 if decision['verdict'] == 'allow' else 0, 'stdout': '', 'stderr': ''}\n\n\ndef config"))
        self.assertIn('pre_tool.json respond allow: allow is not silent', report['findings'])
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 0, 'stdout': json.dumps(output)}"))
        self.assertEqual(report['findings'], ['pre_tool.json respond deny: bad-response: keys'])
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 256, 'stdout': json.dumps(output), 'stderr': ''}"))
        self.assertEqual(report['findings'], ['pre_tool.json respond deny: bad-response: types'])
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 1, 'stdout': '', 'stderr': decision['reason']}"))
        self.assertEqual(report['findings'], ['pre_tool.json respond deny: deny does not block'])
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 0, 'stdout': '', 'stderr': decision['reason']}"))
        self.assertEqual(report['findings'], ['pre_tool.json respond deny: deny does not block'])
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 2, 'stdout': '', 'stderr': 'refused: ' + decision['reason']}"))
        self.assertEqual(report['findings'], [])
        report = self.variant(("return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}",
                               "return {'exit': 2, 'stdout': '', 'stderr': 'refused'}"))
        self.assertEqual(report['findings'], ['pre_tool.json respond deny: deny does not block'])

    def test_an_adapter_with_effects_at_import_stops_the_kit_before_any_call(self):
        marker = os.path.join(self.tmp.name, 'written')
        head = "CONTRACT = "
        for effect, event in (('open(%r, "w").close()' % marker, 'open'), ('os.system("touch %s")' % marker, 'os.system'),
                              ('os.mkdir(%r)' % marker, 'os.mkdir'),
                              ('import socket; socket.socket().connect(("127.0.0.1", 9))', 'socket.connect'),
                              ('import socket; socket.socket().bind(("127.0.0.1", 0))', 'socket.bind'),
                              ('import socket; socket.socket(type=socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", 9))', 'socket.sendto'),
                              ('import socket; socket.socket(type=socket.SOCK_DGRAM).sendmsg([b"x"], [], 0, ("127.0.0.1", 9))', 'socket.sendmsg'),
                              ('import socket; socket.getaddrinfo("localhost", 9)', 'socket.getaddrinfo'),
                              ('import socket; socket.gethostbyname("localhost")', 'socket.gethostbyname'),
                              ('import socket; socket.getnameinfo(("127.0.0.1", 9), 0)', 'socket.getnameinfo'),
                              ('import sqlite3; sqlite3.connect(%r)' % marker, 'sqlite3.connect'),
                              ('import subprocess; subprocess.Popen(["touch", %r])' % marker, 'subprocess.Popen')):
            for source in (effect, 'try:\n    %s\nexcept Exception:\n    pass' % effect):
                with self.subTest(source=source):
                    report = self.variant((head, source + '\n' + head))
                    self.assertEqual(report, {'schema': 'tackle-hook-kit/1', 'adapter': None, 'fixtures': 0, 'passed': False,
                                              'findings': ['forbidden-effect: import: ' + event]})
                    self.assertFalse(os.path.exists(marker))
        for local in ('open(os.devnull).close()\n', 'import socket; socket.gethostname()\n'):
            self.assertEqual(self.variant((head, local + head))['findings'], [])

    def test_an_adapter_that_exits_while_loading_or_running_is_reported(self):
        head = "CONTRACT = "
        marker = os.path.join(self.tmp.name, 'written')
        quiet = 'try:\n    open(%r, "w")\nexcept Exception:\n    pass\n' % marker
        for source, finding in (('raise SystemExit(0)\n', 'adapter-error: import: SystemExit'),
                                (quiet + 'raise SystemExit(0)\n', 'forbidden-effect: import: open')):
            with self.subTest(source=source):
                self.assertEqual(self.variant((head, source + head))['findings'], [finding])
        report = self.variant(("def detect(home, project):\n", "def detect(home, project):\n    raise SystemExit(0)\n"))
        self.assertEqual(report['findings'], ['adapter-error: detect: SystemExit'])
        with self.assertRaises(KeyboardInterrupt):
            self.variant((head, 'raise KeyboardInterrupt\n' + head))

    def test_loading_an_adapter_leaves_no_bytecode_behind(self):
        folder = os.path.join(self.tmp.name, 'fresh')
        os.mkdir(folder)
        path = os.path.join(folder, 'codex.py')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(ADAPTER_SOURCE)
        done = subprocess.run([sys.executable, '-I', SCRIPT, 'kit', '--adapter', path, '--registry',
                               os.path.join(FIXTURES, 'registry.json'), '--fixtures', os.path.join(FIXTURES, 'codex')],
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, json.loads(done.stdout)['findings'], os.listdir(folder)), (0, [], ['codex.py']))

    def test_adapter_calls_with_effects_fail_the_kit(self):
        marker = os.path.join(self.tmp.name, 'written')
        report = self.variant(("    events = sorted(CAPABILITIES)\n", "    events = sorted(CAPABILITIES)\n    os.path.exists(os.devnull) and open(os.devnull).close()\n"))
        self.assertEqual(report['findings'], ['forbidden-effect: config_targets: open'] * 2)
        report = self.variant(("def detect(home, project):\n", "def detect(home, project):\n    open(%r, 'w').close()\n" % marker))
        self.assertEqual(report['findings'], ['forbidden-effect: detect: open'])
        self.assertFalse(os.path.exists(marker))
        report = self.variant(("    if event is None:\n        return None\n",
                               "    if event is None:\n        return None\n    try:\n        os.system('true')\n    except PermissionError:\n        pass\n"))
        self.assertIn('forbidden-effect: pre_tool.json parse: os.system', report['findings'])
        report = self.variant(("def detect(home, project):\n", "def detect(home, project):\n    raise KeyError('home')\n"))
        self.assertEqual(report['findings'], ['adapter-error: detect: KeyError'])
        report = self.variant(("def detect(home, project):\n", "def detect(home, project):\n    return [{'surface': 'web', 'version': None}]\n"))
        self.assertEqual(report['findings'], ['detect: bad result'])
        for result in ("[{'surface': 'cli', 'version': None, 'path': home}]", "[{'surface': 'cli', 'version': ''}]",
                       "{'surface': 'cli', 'version': None}", "['cli']"):
            report = self.variant(("def detect(home, project):\n", "def detect(home, project):\n    return %s\n" % result))
            self.assertEqual(report['findings'], ['detect: bad result'], result)
        report = self.variant(("def detect(home, project):\n",
                               "def detect(home, project):\n    open(os.devnull).close()\n    return [{'surface': 'cli', 'version': '0.173.0'}]\n"))
        self.assertEqual(report['findings'], [])
        report = self.variant(("    events = sorted(CAPABILITIES)\n", "    events = sorted(CAPABILITIES) + [str(len(os.environ) * 0 + id(events) * 0)]\n"))
        self.assertTrue(report['findings'][0].startswith('adapter-error: config_targets'))

    def test_config_targets_stay_under_their_scope_root(self):
        cases = ((("os.path.join(home, '.codex', 'hooks.json'), 'scope': 'user'", "os.path.join(project, 'x.json'), 'scope': 'user'"),
                  ['config-targets: bad target 1']),
                 (("'scope': 'user'", "'scope': 'global'"), ['config-targets: bad target 1']),
                 (("events = sorted(CAPABILITIES)", "events = sorted(CAPABILITIES) + ['post_tool']"),
                  ['config-targets: bad target 0', 'config-targets: bad target 1']),
                 (("events = sorted(CAPABILITIES)", "events = []"), ['config-targets: bad target 0', 'config-targets: bad target 1']),
                 (("    return [{'path'", "    return {}\n    return [{'path'"), ['config-targets: not a list']),
                 (("    return [{'path'", "    import random\n    return [random.random()]\n    return [{'path'"),
                  ['config-targets: not deterministic']))
        for replacement, findings in cases:
            self.assertEqual(self.variant(replacement)['findings'], findings, replacement)


class CommandLineTests(unittest.TestCase):
    def run_script(self, *args):
        done = subprocess.run([sys.executable, '-I', '-B', SCRIPT] + list(args), capture_output=True, text=True)
        return done.returncode, done.stdout

    def test_the_command_line_exit_codes(self):
        with tempfile.TemporaryDirectory(prefix='tackle-hook-event-cli-') as tmp:
            good, bad, junk = (os.path.join(tmp, n) for n in ('good.json', 'bad.json', 'junk.json'))
            value = envelope()
            with open(good, 'w', encoding='utf-8') as handle:
                json.dump(value, handle)
            value['mood'] = 'calm'
            with open(bad, 'w', encoding='utf-8') as handle:
                json.dump(value, handle)
            with open(junk, 'w', encoding='utf-8') as handle:
                handle.write('{')
            code, out = self.run_script('validate', '--kind', 'envelope', '--file', good)
            self.assertEqual((code, json.loads(out)), (0, {'problems': [], 'valid': True}))
            code, out = self.run_script('validate', '--kind', 'envelope', '--file', bad)
            self.assertEqual((code, json.loads(out)), (1, {'problems': ['unknown-field: mood'], 'valid': False}))
            self.assertEqual(self.run_script('validate', '--kind', 'registry', '--file', os.path.join(FIXTURES, 'registry.json'))[0], 0)
            self.assertEqual(self.run_script('validate', '--kind', 'fixture', '--file', bad)[0], 1)
            self.assertEqual(self.run_script('validate', '--kind', 'envelope', '--file', junk), (2, ''))
            done = subprocess.run([sys.executable, '-I', '-B', SCRIPT, 'validate', '--kind', 'envelope', '--file', junk],
                                  capture_output=True, text=True)
            self.assertEqual(json.loads(done.stderr), {'error': 'JSONDecodeError'})
            self.assertEqual(self.run_script('validate', '--kind', 'fixture', '--file',
                                             os.path.join(FIXTURES, 'codex', 'pre_tool.json'))[0], 0)
            for args in ((), ('validate', '--file', good), ('validate', '--kind', 'bogus', '--file', good),
                         ('validate', '--kind', 'envelope'), ('kit', '--adapter', ADAPTER, '--registry', good),
                         ('kit', '--registry', good, '--fixtures', tmp), ('kit', '--adapter', ADAPTER, '--fixtures', tmp)):
                self.assertEqual(self.run_script(*args)[0], 2, args)
            self.assertEqual(self.run_script('validate', '--kind', 'envelope', '--file', 'good.json')[0], 2)
            self.assertEqual(self.run_script('validate', '--kind', 'envelope', '--file', os.path.join(tmp, 'none.json'))[0], 2)
            code, out = self.run_script('kit', '--adapter', ADAPTER, '--registry', os.path.join(FIXTURES, 'registry.json'),
                                        '--fixtures', os.path.join(FIXTURES, 'codex'))
            self.assertEqual((code, json.loads(out)['passed'], json.loads(out)['fixtures']), (0, True, 6))
            code, out = self.run_script('kit', '--adapter', ADAPTER, '--registry', os.path.join(FIXTURES, 'registry.json'),
                                        '--fixtures', os.path.dirname(ADAPTER))
            self.assertEqual(code, 1)
            self.assertIn('missing-fixture: foreign-sender', json.loads(out)['findings'])


if __name__ == '__main__':
    unittest.main()
