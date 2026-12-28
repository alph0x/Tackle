"""Case: every harness adapter against one shared case matrix -- the claim rule, the probe record and its promotion."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location('hook_matrix_under_test', os.path.join(HERE, 'hook_matrix.py'))
hm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hm)
ROOT = hm.ROOT
FAMILY = 'eval/tests/tooling/maintaining/hook-event'


def load(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


MATRIX = load(os.path.join(HERE, 'matrix.json'))
REGISTRY = load(os.path.join(ROOT, MATRIX['registry']))
ADAPTER_SOURCE = open(os.path.join(ROOT, MATRIX['adapters'][0]['module']), encoding='utf-8').read()
FIXTURES = hm.json_files(os.path.join(ROOT, MATRIX['adapters'][0]['fixtures']))
MCP = ("frozenset(('pre_tool', 'turn_end', 'session_start'))",
       "frozenset(('pre_tool', 'turn_end', 'session_start', 'mcp'))")
EVENT_TARGETS = ('events = sorted(CAPABILITIES)', "events = ['pre_tool', 'session_start', 'turn_end']")
DECLARED = {'pre_tool': 'documented', 'session_start': 'documented', 'turn_end': 'documented',
            'task_start': 'no-credit'}


def probe(**changes):
    value = {
        'schema': 'tackle-hook-probe/1', 'harness': 'codex', 'surface': 'cli', 'version': '0.173.0',
        'authorization': 'owner message of 2026-12-20 for the codex cli probe', 'install': None,
        'isolation': {'project': '/private/tmp/probe/project', 'home': '/private/tmp/probe/home'},
        'marker_sha256': 'a' * 64, 'started_at': '2026-12-20T10:00:00Z', 'ended_at': '2026-12-20T10:05:00Z',
        'observed': {'pre_tool': 'yes', 'turn_end': 'no'},
        'guard': {'block': 'blocks', 'crash': 'continues', 'timeout': 'not-run', 'invalid_output': 'not-run',
                  'audit': 'recorded'},
        'log_sha256': 'b' * 64, 'ext': {}}
    value.update(changes)
    return value


def registry(**capabilities):
    """The tracked registry with the codex entry's capabilities changed."""
    value = copy.deepcopy(REGISTRY)
    entry = value['entries'][0]
    for name, change in capabilities.items():
        if change is None:
            entry['capabilities'].pop(name, None)
        else:
            entry['capabilities'][name] = change
    return value


def documented(source='Codex CLI documentation'):
    return {'status': 'documented-unverified', 'evidence_kind': 'doc', 'source': source, 'checked_at': '2026-12-15'}


def verified():
    return {'status': 'verified', 'evidence_kind': 'probe', 'source': 'probe a.json', 'checked_at': '2026-12-20'}


class MatrixCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='tackle-hook-matrix-')
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def assess(self, *replacements, reg=None, fixtures=None, probes=(), matrix=None, adapter='codex'):
        """Assess a copy of the reference adapter with the given source replacements."""
        source = ADAPTER_SOURCE
        for old, new in replacements:
            self.assertIn(old, source)
            source = source.replace(old, new)
        path = os.path.join(self.tmp, adapter + '.py')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(source)
        return hm.assess(MATRIX if matrix is None else matrix, adapter, path, REGISTRY if reg is None else reg,
                         FIXTURES if fixtures is None else fixtures, list(probes))

    def claimed(self, result):
        return {name: value for name, value in result['capabilities'].items() if value != 'unknown'}


class SharedMatrixTests(MatrixCase):
    def test_the_shared_matrix_is_valid_and_covers_every_capability_in_six_layers(self):
        self.assertEqual(hm.validate_matrix(MATRIX), [])
        self.assertEqual(hm.LAYERS, ('core', 'contract', 'translation', 'configuration', 'real', 'continuity'))
        self.assertEqual(hm.COLUMNS, ('event', 'binding', 'path_class', 'policy_row', 'expected_mode',
                                      'harness_group', 'sender'))
        self.assertEqual({row['capability'] for row in MATRIX['rows']} - {None}, set(hm.he.CAPABILITIES))
        for row in MATRIX['rows']:
            self.assertEqual(set(row['layers']), set(hm.LAYERS))
            self.assertEqual(set(row), {'id', 'capability', 'layers'} | set(hm.COLUMNS))
        self.assertEqual([a['id'] for a in MATRIX['adapters']], ['codex'])

    def test_the_reference_adapter_passes_the_matrix_and_claims_only_what_it_declares(self):
        result = hm.claims('codex')
        self.assertEqual((result['schema'], result['adapter'], result['group'], result['findings'], result['passed']),
                         ('tackle-hook-claims/1', 'codex', 'codex', [], True))
        self.assertEqual(sorted(result), ['adapter', 'capabilities', 'findings', 'group', 'passed', 'rows', 'schema'])
        self.assertEqual(self.claimed(result), DECLARED)
        self.assertEqual(sorted(result['capabilities']), sorted(hm.he.CAPABILITIES))
        self.assertEqual(result['rows']['pre_tool'], {'core': 'planned', 'contract': 'pass', 'translation': 'pass',
                                                      'configuration': 'pass', 'real': 'unverified'})
        self.assertEqual(result['rows']['session_start']['continuity'], 'planned')
        for name in ('pre_tool-project-path', 'pre_tool-foreign-sender', 'pre_tool-unknown-sender', 'unclaimed-event'):
            self.assertEqual(result['rows'][name]['translation'], 'pass')
        self.assertEqual(result['rows']['binding-row-without-binding'], {'core': 'planned'})
        self.assertNotIn('post_tool', result['rows'])
        self.assertNotIn('blocking', result['rows'])
        self.assertEqual(result, self.assess())

    def test_a_new_case_added_to_the_family_selects_only_this_family(self):
        spec = importlib.util.spec_from_file_location('selection_for_matrix', os.path.join(ROOT, 'eval', 'check_selection.py'))
        selection = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selection)
        baseline = load(os.path.join(ROOT, 'eval', 'suite-manifest.json'))
        mapping = load(os.path.join(ROOT, 'eval', 'check-selection.json'))
        current = copy.deepcopy(baseline)
        family = next(s for s in current['suites'] if s['path'] == FAMILY)
        family['files'].append('test_another_harness.py')
        family['tests'] += 1
        changed = ['eval/suite-manifest.json', FAMILY + '/matrix.json', FAMILY + '/test_another_harness.py',
                   FAMILY + '/fixtures/another/pre_tool.json']
        result = selection.select(Path(ROOT), current, changed, 'development', manifest_baseline=baseline)
        readers = [f for rule in mapping['rules'] if 'eval/suite-manifest.json' in rule['patterns'] for f in rule['families']]
        self.assertEqual(result['manifest_impact']['status'], 'qualified')
        self.assertEqual(result['manifest_impact']['classification']['affected_families'], [FAMILY])
        self.assertFalse(result['complete'])
        self.assertEqual(result['unknown_paths'], [])
        self.assertEqual(set(result['selected']), {FAMILY} | set(readers) | set(mapping['test_source_regressions']))
        self.assertLess(len(result['selected']), 6)

    def test_an_adapter_declaring_an_extra_capability_fails(self):
        result = self.assess(("frozenset(('pre_tool', 'turn_end', 'session_start'))",
                              "frozenset(('pre_tool', 'turn_end', 'session_start', 'post_tool'))"),
                             reg=registry(post_tool=documented()))
        self.assertFalse(result['passed'])
        self.assertIn('kit: missing-fixture: cli 0.173.0 post_tool', result['findings'])
        self.assertIn('uncovered: post_tool', result['findings'])
        self.assertEqual(result['capabilities']['post_tool'], 'fail')
        self.assertEqual(result['rows']['post_tool']['translation'], 'fail')
        unlisted = self.assess(MCP, EVENT_TARGETS)
        self.assertEqual(unlisted['findings'], ['kit: capability-not-in-registry: mcp'])
        self.assertEqual(self.claimed(unlisted), dict({c: 'fail' for c in ('pre_tool', 'session_start', 'turn_end',
                                                                            'mcp')}, task_start='no-credit'))

    def test_a_payload_cell_no_fixture_covers_fails_its_row(self):
        fixtures = [(n, f) for n, f in FIXTURES if n != 'foreign_unknown.json']
        result = self.assess(fixtures=fixtures)
        self.assertEqual(result['findings'], ['uncovered: pre_tool-unknown-sender'])
        self.assertEqual(result['capabilities']['pre_tool'], 'fail')
        self.assertEqual(result['capabilities']['turn_end'], 'documented')
        unclaimed = self.assess(fixtures=[(n, f) for n, f in FIXTURES if n != 'unclaimed.json'])
        self.assertEqual(unclaimed['findings'], ['kit: missing-fixture: unclaimed-event', 'uncovered: unclaimed-event'])
        self.assertEqual(set(self.claimed(unclaimed).values()), {'fail', 'no-credit'})

    def test_a_declared_capability_without_a_row_for_its_group_fails(self):
        matrix = copy.deepcopy(MATRIX)
        next(r for r in matrix['rows'] if r['id'] == 'mcp')['harness_group'] = 'claude_format'
        result = self.assess(MCP, EVENT_TARGETS,
                             reg=registry(mcp=documented()), matrix=matrix)
        self.assertEqual(result['findings'], ['no-row: mcp'])
        self.assertEqual(result['capabilities']['mcp'], 'fail')
        self.assertEqual(result['capabilities']['pre_tool'], 'documented')
        shared = self.assess(MCP, EVENT_TARGETS,
                             reg=registry(mcp=documented()))
        self.assertEqual((shared['findings'], shared['capabilities']['mcp'], shared['rows']['mcp']),
                         ([], 'documented', {'contract': 'pass', 'real': 'unverified'}))

    def test_a_declared_event_no_configuration_target_lists_fails(self):
        result = self.assess(('events = sorted(CAPABILITIES)', "events = ['pre_tool', 'session_start']"))
        self.assertEqual(result['findings'], ['no-target: turn_end'])
        self.assertEqual(result['rows']['turn_end']['configuration'], 'fail')
        self.assertEqual(result['capabilities']['turn_end'], 'fail')
        self.assertEqual(result['capabilities']['pre_tool'], 'documented')

    def test_kit_findings_reach_the_matrix_and_fail_every_declared_capability(self):
        result = self.assess(("NATIVE = {'PreToolUse': 'pre_tool',",
                              "NATIVE = {'PermissionRequest': 'pre_tool', 'PreToolUse': 'pre_tool',"))
        self.assertEqual(result['findings'], ['kit: unclaimed.json: claimed an event it should not claim',
                                              'uncovered: unclaimed-event'])
        self.assertEqual(self.claimed(result), dict({c: 'fail' for c in ('pre_tool', 'session_start', 'turn_end')},
                                                    task_start='no-credit'))
        broken = self.assess(('def respond(decision):', 'def respond_renamed(decision):'))
        self.assertEqual((broken['findings'], broken['capabilities'], broken['rows']),
                         (['kit: missing-attribute: respond'], {}, {}))
        marker = os.path.join(self.tmp, 'written-by-parse')
        effect = self.assess(('def parse(native):\n', 'def parse(native):\n    open(%r, "w").close()\n' % marker))
        self.assertFalse(os.path.exists(marker))
        self.assertEqual((effect['capabilities'], effect['rows'], effect['passed']), ({}, {}, False))
        self.assertIn('kit: forbidden-effect: pre_tool.json parse: open', effect['findings'])
        self.assertTrue(all(f.startswith('kit: ') for f in effect['findings']))

    def test_an_adapter_missing_from_the_index_is_not_assessed(self):
        result = self.assess(adapter='cursor')
        self.assertEqual(result, {'schema': 'tackle-hook-claims/1', 'adapter': 'cursor', 'group': None,
                                  'capabilities': {}, 'rows': {}, 'findings': ['not-indexed: cursor'], 'passed': False})

    def test_undeclared_capabilities_give_no_credit_and_unknown_is_never_a_pass(self):
        seen = probe(observed={'telemetry': 'yes', 'task_start': 'yes', 'post_tool': 'yes'})
        result = self.assess(probes=[('a.json', seen)])
        self.assertEqual((result['findings'], self.claimed(result)), ([], DECLARED))
        self.assertEqual(result['capabilities']['telemetry'], 'unknown')
        promoted, problems = hm.promote(REGISTRY, [('a.json', seen)])
        self.assertEqual(promoted, REGISTRY)
        self.assertEqual(problems, ['probe-status: codex post_tool is unknown', 'probe-status: codex task_start is unsupported',
                                    'probe-status: codex telemetry is unknown'])


class MatrixDocumentTests(MatrixCase):
    def test_an_invalid_matrix_is_refused_whole(self):
        for change, problem in ((dict(mood='calm'), 'unknown-field: mood'),
                                (dict(schema='tackle-hook-matrix/2'), 'version-mismatch: tackle-hook-matrix/2'),
                                (dict(schema='tackle-hook-matrix/1.1'), "bad-schema: 'tackle-hook-matrix/1.1'"),
                                (dict(registry='/abs/registry.json'), 'bad-field: registry'),
                                (dict(groups=['codex', 'codex']), 'bad-field: groups')):
            with self.subTest(problem=problem):
                matrix = dict(copy.deepcopy(MATRIX), **change)
                result = self.assess(matrix=matrix)
                self.assertIn('matrix: ' + problem, result['findings'])
                self.assertEqual((result['capabilities'], result['rows'], result['passed'], result['group']),
                                 ({}, {}, False, None))
        missing = copy.deepcopy(MATRIX)
        del missing['pairs']
        self.assertEqual(hm.validate_matrix(missing), ['missing-field: pairs'])
        self.assertEqual(hm.claims('codex', matrix=missing)['findings'], ['matrix: missing-field: pairs'])

    def test_rows_layers_and_index_entries_are_checked(self):
        def problems(name, **change):
            matrix = copy.deepcopy(MATRIX)
            next(row for row in matrix['rows'] if row['id'] == name).update(change)
            return hm.validate_matrix(matrix)
        rows = {row['id']: row for row in MATRIX['rows']}
        layers = dict(rows['pre_tool']['layers'])
        self.assertEqual(problems('pre_tool', layers=dict(layers, real='verified')), ['row pre_tool: bad-layer: real'])
        self.assertEqual(problems('pre_tool', layers=dict(layers, extra=None)),
                         ['row pre_tool: layers: unknown-field: extra'])
        self.assertEqual(problems('pre_tool', layers={k: None for k in layers}), ['row pre_tool: no-layer'])
        self.assertEqual(problems('pre_tool', path_class='protected'), ['row pre_tool: bad-cell: translation'])
        self.assertEqual(problems('pre_tool', binding='bound'), ['row pre_tool: bad-cell: translation'])
        self.assertEqual(problems('pre_tool', event='turn_end'), ['row pre_tool: bad-cell: event'])
        self.assertEqual(problems('pre_tool', policy_row='some-row', layers=dict(layers, core=None)),
                         ['row pre_tool: bad-cell: policy_row'])
        self.assertEqual(problems('unclaimed-event', capability='mcp'), ['row unclaimed-event: bad-cell: expected_mode'])
        self.assertEqual(problems('cancellation', layers=dict(rows['cancellation']['layers'], configuration='targets')),
                         ['row cancellation: bad-cell: configuration'])
        self.assertEqual(problems('protected-path-without-binding', capability=None, layers=dict(
            rows['protected-path-without-binding']['layers'], real='probe')),
                         ['row protected-path-without-binding: bad-cell: real'])
        self.assertEqual(problems('pre_tool', sender='other', harness_group='nobody'),
                         ['row pre_tool: bad-field: harness_group', 'row pre_tool: bad-field: sender'])
        self.assertEqual(problems('post_tool', id='pre_tool', capability='mcp', event=None, layers=dict(
            layers, translation=None, configuration=None)),
                         ['duplicate-id: pre_tool', 'uncovered-capability: post_tool'])
        matrix = copy.deepcopy(MATRIX)
        matrix['adapters'].append(dict(matrix['adapters'][0], module='eval/codex_copy.py'))
        self.assertEqual(hm.validate_matrix(matrix), ['adapter 1: bad-entry', 'duplicate-id: codex'])

    def test_the_continuity_pairs_follow_the_pairs_rule(self):
        groups = MATRIX['groups']
        def problems(pairs):
            return hm.validate_matrix(dict(copy.deepcopy(MATRIX), pairs=pairs))
        self.assertEqual(len(MATRIX['pairs']), 17)
        every = [{'origin': a, 'successor': b, 'kind': 'representative', 'reason': 'all'}
                 for a in groups for b in groups if a != b]
        self.assertEqual(problems(every + [dict(every[0], kind='risky')]),
                         ['duplicate-pair: claude_format codex', 'too-many-pairs'])
        calm = [dict(p, kind='representative') for p in MATRIX['pairs']]
        self.assertEqual(problems(calm), ['no-risky-pair'])
        handover = next(p for p in MATRIX['pairs'] if (p['origin'], p['successor']) == ('codex', 'omp_pi'))
        self.assertEqual(handover['kind'], 'representative')
        self.assertEqual(problems([p for p in MATRIX['pairs'] if p is not handover]),
                         ['pair-uncovered: codex origin', 'pair-uncovered: omp_pi successor'])
        self.assertEqual(problems(MATRIX['pairs'] + [dict(handover, successor='codex')]), ['pair 17: bad-pair'])


class ProbeTests(MatrixCase):
    def test_a_probe_record_without_harness_version_and_surface_is_rejected(self):
        self.assertEqual(hm.validate_probe(probe()), [])
        for name in ('harness', 'surface', 'version'):
            with self.subTest(name=name):
                record = probe()
                del record[name]
                self.assertEqual(hm.validate_probe(record), ['missing-field: ' + name])
                self.assertEqual(hm.validate_probe(probe(**{name: ''})), ['bad-field: ' + name])
                result = self.assess(probes=[('a.json', record)])
                self.assertEqual(result['findings'], ['probe: a.json: missing-field: ' + name])
                self.assertFalse(result['passed'])
        self.assertEqual(hm.validate_probe(probe(harness='unknown')), ['bad-field: harness'])

    def test_probe_record_fields_and_versions_are_checked(self):
        cases = (
            (dict(mood='calm'), ['unknown-field: mood']),
            (dict(schema='tackle-hook-probe/2'), ['version-mismatch: tackle-hook-probe/2']),
            (dict(authorization=''), ['bad-field: authorization']),
            (dict(install={'decision': 'owner decision', 'version': '0.173.0', 'uninstalled': False}),
             ['bad-field: install']),
            (dict(isolation={'project': '/private/tmp/probe', 'home': '/private/tmp/probe/home'}), ['bad-field: isolation']),
            (dict(isolation={'project': '/private/tmp/a', 'home': 'b'}), ['bad-field: isolation']),
            (dict(marker_sha256='A' * 64), ['bad-field: marker_sha256']),
            (dict(started_at='2026-12-20T11:00:00Z'), ['bad-field: ended_at']),
            (dict(guard={'block': 'blocks'}), ['bad-field: guard']),
            (dict(observed={'blocking': 'yes'}, guard=dict(probe()['guard'], block='continues')), ['bad-field: observed']),
            (dict(observed={}), ['bad-field: observed']),
            (dict(observed={'mood': 'yes'}), ['bad-field: observed']),
            (dict(ext={'x-note': {'prompt': 'hello'}}), ['content-field: prompt']),
        )
        for change, expected in cases:
            with self.subTest(change=sorted(change)):
                self.assertEqual(hm.validate_probe(probe(**change)), expected)
        self.assertEqual(hm.validate_probe(probe(
            install={'decision': 'owner decision', 'version': '0.173.0', 'uninstalled': True},
            observed={'blocking': 'yes'})), [])

    def test_a_probe_changes_only_the_entry_it_observed(self):
        other = dict(copy.deepcopy(REGISTRY['entries'][0]), id='other_host', name='Other host', adapter=None)
        both = dict(copy.deepcopy(REGISTRY), entries=REGISTRY['entries'] + [other])
        promoted, problems = hm.promote(both, [('a.json', probe())])
        self.assertEqual(problems, [])
        self.assertEqual(hm.he.validate_registry(promoted), [])
        self.assertEqual(promoted['entries'][0]['capabilities']['pre_tool'],
                         {'status': 'verified', 'evidence_kind': 'probe', 'source': 'probe a.json',
                          'checked_at': '2026-12-20'})
        expected = copy.deepcopy(both)
        expected['entries'][0]['capabilities']['pre_tool'] = promoted['entries'][0]['capabilities']['pre_tool']
        self.assertEqual(promoted, expected)
        self.assertEqual(both['entries'][0]['capabilities']['pre_tool']['status'], 'documented-unverified')

    def test_a_capability_is_verified_only_when_every_surface_and_version_was_probed(self):
        wide = copy.deepcopy(REGISTRY)
        wide['entries'][0]['surfaces'] = {'cli': ['0.173.0', '0.174.0']}
        first = ('a.json', probe())
        second = ('b.json', probe(version='0.174.0', authorization='a second authorization',
                                  ended_at='2026-12-21T10:00:00Z'))
        self.assertEqual(hm.promote(wide, [first]), (wide, []))
        promoted, problems = hm.promote(wide, [first, second])
        self.assertEqual((problems, promoted['entries'][0]['capabilities']['pre_tool']),
                         ([], {'status': 'verified', 'evidence_kind': 'probe', 'source': 'probe a.json, b.json',
                               'checked_at': '2026-12-21'}))
        result = self.assess(reg=registry(pre_tool=verified()), probes=[first])
        self.assertEqual((result['findings'], result['capabilities']['pre_tool'], result['rows']['pre_tool']['real']),
                         ([], 'verified', 'pass'))
        alone = self.assess(reg=registry(pre_tool=verified()))
        self.assertEqual((alone['findings'], alone['capabilities']['pre_tool']),
                         (['verified-without-probe: pre_tool'], 'documented'))
        pending = self.assess(probes=[first])
        self.assertEqual((pending['findings'], pending['capabilities']['pre_tool'], pending['rows']['pre_tool']['real']),
                         ([], 'documented', 'pass'))
        for value in ('not-run', 'no'):
            seen = ('c.json', probe(observed={'pre_tool': value, 'turn_end': 'yes'}))
            promoted, problems = hm.promote(REGISTRY, [seen])
            self.assertEqual((problems, promoted['entries'][0]['capabilities']['pre_tool']['status'],
                              promoted['entries'][0]['capabilities']['turn_end']['status']),
                             ([], 'documented-unverified', 'verified'))
            claimed = self.assess(reg=registry(pre_tool=verified()), probes=[seen])
            self.assertEqual((claimed['findings'], claimed['capabilities']['pre_tool'],
                              claimed['rows']['pre_tool']['real']),
                             (['verified-without-probe: pre_tool'], 'documented', 'unverified'))

    def test_probes_of_another_harness_surface_or_a_shared_authorization_count_for_nothing(self):
        records = [('a.json', probe()), ('b.json', probe(harness='cursor', authorization='b')),
                   ('c.json', probe(version='9.9.9', authorization='c')), ('d.json', probe())]
        result = self.assess(reg=registry(pre_tool=verified()), probes=records[1:3])
        self.assertEqual(result['findings'], ['probe-other-harness: b.json', 'probe-other-surface: c.json',
                                              'verified-without-probe: pre_tool'])
        shared = self.assess(probes=records[:1] + records[3:])
        self.assertEqual(shared['findings'], ['shared-authorization: d.json'])
        promoted, problems = hm.promote(REGISTRY, records[1:3] + [('e.json', probe(harness='nobody'))])
        self.assertEqual((promoted, problems), (REGISTRY, ['probe-other-harness: e.json', 'probe-other-surface: c.json',
                                                          'probe-other-surface: b.json']))
        self.assertEqual(hm.promote(REGISTRY, [('f.json', probe(harness='nobody', version=''))])[1],
                         ['probe: f.json: bad-field: version'])


if __name__ == '__main__':
    unittest.main()
