"""The shipped architecture-map script validates, applies, scopes and folds a map, and the plan view draws it.

The test imports `scripts/architecture_map.py` from its file, calls its functions on fixture
maps, then runs the shipped plan-view script as a child process with `--map` over a throwaway repository
laid out as `<root>/docs/plans/<name>`. Ids are built at run time. The interactive behavior (tabs, picture
toggle, selection) is outside this oracle; the markup and data it needs are inside it.
"""
import ast
import copy
import importlib.util
import json
import re
import subprocess
import sys
import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
MAP_SCRIPT = REPO / 'skills/tackle/scripts/architecture_map.py'
VIEW_SCRIPT = REPO / 'skills/tackle/scripts/plan_view.py'
TEMPLATE = REPO / 'skills/tackle/references/plan-view.template.md'
STATES = ('Draft, Ready to run, In progress, Checking, Complete, Blocked, Interrupted, Skipped, '
          'Unverifiable, Waiting on owner')
FORBIDDEN = {'socket', 'ssl', 'urllib', 'http', 'subprocess', 'requests', 'asyncio', 'webbrowser', 'multiprocessing'}
PAYLOAD = '<img src=x onerror=alert(1)>'
ATTR = 'x" onmouseover="alert(2)'


def task_id(n):
    return 'T-%02d' % n


def req_id(n):
    return 'R%02d' % n


def load_module(path, name):
    """A shipped script's namespace, imported from its file without running its entry point."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return vars(module)


def load_map_recipe():
    source = MAP_SCRIPT.read_text(encoding='utf-8')
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported |= {a.name.split('.')[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split('.')[0])
    assert not imported & FORBIDDEN, 'the map script imports %s' % sorted(imported & FORBIDDEN)
    return load_module(MAP_SCRIPT, 'architecture_map_under_test')


def base_map():
    return {'schema': 'tackle-map/1', 'project': 'Demo', 'summary': 'A demo.',
            'verified_at': {'revision': 'v1.0.0', 'commit': 'abc1234', 'date': '2026-10-01'},
            'groups': [{'id': 'core', 'title': 'Core'}, {'id': 'tools', 'title': 'Tools'}],
            'components': [
                {'id': 'intake', 'group': 'core', 'title': 'Intake', 'text': 'Reads requests.', 'sources': ['src/intake.py']},
                {'id': 'store', 'group': 'core', 'title': 'Store', 'text': 'Keeps records.', 'sources': ['src/store.py']},
                {'id': 'report', 'group': 'tools', 'title': 'Report', 'text': 'Writes reports.',
                 'sources': ['tools/report.py', 'tools/removed.py']},
                {'id': 'lint', 'group': 'tools', 'title': 'Lint', 'text': 'Checks files.', 'sources': ['tools/lint.py']},
                {'id': 'ship', 'group': 'tools', 'title': 'Ship', 'text': 'Publishes.', 'sources': ['tools/ship.py']}],
            'relations': [['intake', 'store', 'calls'], ['store', 'report', 'feeds'], ['lint', 'ship', 'gates']]}


def delta_of(extra_changes=()):
    return {'schema': 'tackle-map-delta/1', 'plan': 'Demo two', 'base_revision': 'v1.0.0',
            'changes': [
                {'op': 'change', 'id': 'store', 'text': 'Keeps records, faster.', 'task': task_id(1), 'state': 'done'},
                {'op': 'add', 'id': 'viewer', 'group': 'core', 'title': 'Viewer', 'text': 'Shows the map.',
                 'task': task_id(2), 'state': 'planned', 'relations': [['intake', 'viewer', 'calls']]}] + list(extra_changes)}


def invalid_deltas():
    other = task_id(3)
    cases = {
        'change of an unknown component': {'op': 'change', 'id': 'ghost', 'text': 'x', 'task': other, 'state': 'planned'},
        'add of an existing component': {'op': 'add', 'id': 'intake', 'group': 'core', 'title': 'Again', 'text': 'x', 'task': other, 'state': 'planned'},
        'add into an unknown group': {'op': 'add', 'id': 'wander', 'group': 'nowhere', 'title': 'W', 'text': 'x', 'task': other, 'state': 'planned'},
        'change into an unknown group': {'op': 'change', 'id': 'lint', 'group': 'nowhere', 'task': other, 'state': 'planned'},
        'state outside the vocabulary': {'op': 'change', 'id': 'lint', 'text': 'x', 'task': other, 'state': 'maybe'},
        'op outside the vocabulary': {'op': 'remove', 'id': 'ship', 'task': other, 'state': 'planned'},
        'relation to a missing component': {'op': 'add', 'id': 'extra', 'group': 'core', 'title': 'E', 'text': 'x', 'task': other,
                                            'state': 'planned', 'relations': [['extra', 'phantom', 'calls']]},
    }
    named = {'change of an unknown component': 'ghost', 'add of an existing component': 'intake',
             'add into an unknown group': 'nowhere', 'change into an unknown group': 'nowhere',
             'state outside the vocabulary': 'maybe', 'op outside the vocabulary': 'remove',
             'relation to a missing component': 'phantom'}
    return [(name, delta_of([change]), named[name]) for name, change in cases.items()]


def ids_of(map_):
    return sorted(c['id'] for c in map_['components'])


def lay_out_sources(root, skip=('tools/removed.py',)):
    for relative in ('src/intake.py', 'src/store.py', 'tools/report.py', 'tools/removed.py', 'tools/lint.py', 'tools/ship.py'):
        if relative in skip:
            continue
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('x\n', encoding='utf-8')


def workspace(root, delta, plan_text=None, running=False):
    ws = root / 'docs/plans/demo'
    (ws / 'tasks').mkdir(parents=True)
    (ws / 'view').mkdir()
    for name in ('summary.json', 'export-summary.json'):
        (ws / 'view' / name).write_text('{}', encoding='utf-8')
    first, second = task_id(1), task_id(2)
    (ws / 'task-board.md').write_text(
        '# Board\n\nStates: %s.\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n'
        '| %s | Speed up the store | `tasks/%s.md` | none | Complete | v |\n'
        '| %s | Add the viewer | `tasks/%s.md` | %s | In progress | v |\n' % (STATES, first, first, second, second, first),
        encoding='utf-8')
    for task in (first, second):
        (ws / 'tasks' / (task + '.md')).write_text('# Task\n\n- **Traces to**: %s\n' % req_id(1), encoding='utf-8')
    (ws / 'plan.md').write_text(plan_text or '# Action plan — demo\n\nThe plan adds a viewer and speeds up the store.\n\n| `%s` | one | o |\n' % req_id(1),
                                encoding='utf-8')
    (ws / 'history.md').write_text('# History\n', encoding='utf-8')
    if running:
        (ws / 'resource-usage.md').write_text(
            '# Usage\n\n| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |\n'
            '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n'
            '| run/a | start | %s | executor | h | standard | m | n/a | 2026-10-03T10:00:00Z | o | n/a | n/a | n/a | s |\n' % second,
            encoding='utf-8')
    if delta is not None:
        (ws / 'map-delta.json').write_text(json.dumps(delta), encoding='utf-8')
    return ws


def run_view(tmp, case, delta, base=None, extra=(), plan_text=None, running=False):
    root = Path(tmp) / case
    root.mkdir()
    lay_out_sources(root)
    ws = workspace(root, delta, plan_text, running)
    script = root / 'plan_view.py'
    shutil.copy(VIEW_SCRIPT, script)
    for name in ('architecture_map.py', 'plan_costs.py', 'plan_diagram.py', 'plan_page.py'):
        shutil.copy(VIEW_SCRIPT.with_name(name), root / name)
    arguments = []
    if base is not None:
        (root / 'base.json').write_text(json.dumps(base), encoding='utf-8')
        arguments = ['--map', str(root / 'base.json')]
    out = ws / 'plan-view.html'
    result = subprocess.run([sys.executable, '-I', str(script), '--template', str(TEMPLATE)] + arguments + list(extra) + [str(ws), str(out)],
                            cwd=root, capture_output=True, text=True, timeout=60)
    page = out.read_text(encoding='utf-8') if out.exists() else ''
    return result, page, out


def island_of(page):
    raw = re.search(r'<script type="application/json" id="plan-view-data">(.*?)</script>', page, re.S).group(1)
    assert not re.search(r'[<>&]', raw), 'the island holds a raw <, > or &'
    return json.loads(raw)


def components_of(page):
    """{component id: its mark} of the drawn map."""
    return dict((ident, mark) for mark, ident in re.findall(r'<g class="component c-([^"]*)" id="component-([^"]*)"', page))


def static_part(page):
    return re.sub(r'<script\b.*?</script>', '', page, flags=re.S)


class ArchitectureMapTests(unittest.TestCase):
    def test_the_shipped_recipe_draws_and_folds_a_fixture_map(self):
        m = load_map_recipe()
        base, delta = base_map(), delta_of()
        self.assertEqual(m['validate'](base, delta), [])
        for name, bad, needle in invalid_deltas():
            problems = m['validate'](base, bad)
            self.assertTrue(problems, name)
            self.assertTrue(any(needle in line for line in problems), '%s: %s' % (name, problems))
            with self.assertRaises(ValueError, msg=name):
                m['after'](base, bad)
            with self.assertRaises(ValueError, msg=name):
                m['fold'](base, bad, 'v2.0.0')
        later = m['after'](base, delta)
        self.assertEqual(ids_of(later), ['intake', 'lint', 'report', 'ship', 'store', 'viewer'])
        self.assertEqual([c for c in later['components'] if c['id'] == 'store'][0]['text'], 'Keeps records, faster.')
        self.assertIn(['intake', 'viewer', 'calls'], [list(r) for r in later['relations']])
        self.assertEqual(sorted(m['neighbors'](later, {'viewer'})), ['intake', 'viewer'])
        self.assertEqual(sorted(m['neighbors'](later, {'store'})), ['intake', 'report', 'store'])
        with tempfile.TemporaryDirectory() as tmp:
            lay_out_sources(Path(tmp))
            self.assertEqual(m['stale'](base, Path(tmp)), ['report'])
        folded = m['fold'](base, delta, 'v2.0.0')
        self.assertEqual(ids_of(folded), ids_of(base))
        self.assertEqual([c for c in folded['components'] if c['id'] == 'store'][0]['text'], 'Keeps records, faster.')
        self.assertEqual(folded['verified_at']['revision'], 'v2.0.0')
        self.assertEqual(sorted(map(list, folded['relations'])), sorted(map(list, base['relations'])))
        # Done relations fold in; planned ones stay out; a done relation to a planned component is refused.
        done_add = delta_of()
        done_add['changes'][1]['state'] = 'done'
        folded = m['fold'](base, done_add, 'v2.0.0')
        self.assertIn('viewer', ids_of(folded))
        self.assertIn(['intake', 'viewer', 'calls'], [list(r) for r in folded['relations']])
        dangling = delta_of([{'op': 'change', 'id': 'lint', 'text': 'x', 'task': task_id(3), 'state': 'done',
                              'relations': [['lint', 'viewer', 'reads']]}])
        self.assertEqual(m['validate'](base, dangling), [])
        with self.assertRaises(ValueError):
            m['fold'](base, dangling, 'v2.0.0')
        self.assertEqual(base, base_map())
        self.assertEqual(delta, delta_of())

    def test_the_view_draws_today_and_after_scopes_them_and_refuses_a_bad_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, page, _ = run_view(tmp, 'full', delta_of(), base_map())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = island_of(page)
            self.assertEqual(data['map'], {'today': ['intake', 'lint', 'report', 'ship', 'store'],
                                           'after': ['intake', 'lint', 'report', 'ship', 'store', 'viewer'],
                                           'changed': ['store', 'viewer'], 'stale': ['report']})
            static = static_part(page)
            self.assertEqual(components_of(page), dict(intake='same', store='change', viewer='wait is-added', lint='same', report='same', ship='same'))
            self.assertIn('These components name files that are gone: Report.', static)
            self.assertIn('id="architecture"', static)
            result, page, _ = run_view(tmp, 'scoped', delta_of(), base_map(), ['--map-scope', 'changed'])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(island_of(page)['map'], {'today': ['intake', 'report', 'store'],
                                                      'after': ['intake', 'report', 'store', 'viewer'],
                                                      'changed': ['store', 'viewer'], 'stale': ['report']})
            self.assertEqual(sorted(components_of(page)), ['intake', 'report', 'store', 'viewer'])
            self.assertIn('with its neighbors', static_part(page))
            result, page, _ = run_view(tmp, 'nomap', delta_of())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = island_of(page)
            self.assertIn('map', data)
            self.assertIsNone(data['map'])
            self.assertEqual(components_of(page), {})
            self.assertIn('id="architecture"', static_part(page))
            result, page, _ = run_view(tmp, 'plain', None)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn('id="architecture"', static_part(page))
            self.assertIsNone(island_of(page)['map'])
            for name, bad, needle in invalid_deltas():
                result, page, out = run_view(tmp, 'bad-' + re.sub(r'\W+', '-', name), bad, base_map())
                self.assertEqual(result.returncode, 1, name)
                self.assertTrue(any(line.startswith('refused: ') and needle in line for line in result.stdout.splitlines()), name)
                self.assertFalse(out.exists(), name)
            result, page, out = run_view(tmp, 'missing-base', delta_of(), base_map(), ['--map', str(Path(tmp) / 'nowhere.json')])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(components_of(page), {})
            self.assertIn('id="architecture"', static_part(page))
            self.assertIsNone(island_of(page)['map'])
            broken = Path(tmp) / 'broken'
            broken.mkdir()
            (broken / 'base.json').write_text('{not json', encoding='utf-8')
            result, page, out = run_view(tmp, 'broken-base', delta_of(), None, ['--map', str(broken / 'base.json')])
            self.assertEqual(result.returncode, 1)
            self.assertFalse(out.exists())

    def test_the_view_escapes_every_map_string(self):
        base = base_map()
        base['project'] = PAYLOAD
        base['groups'][0]['title'] = PAYLOAD
        base['components'][0].update(title=PAYLOAD, text='"><svg onload=alert(3)>', sources=['src/intake.py', ATTR])
        base['relations'][0][2] = PAYLOAD
        delta = delta_of()
        delta['changes'][1].update(title='</script><script>alert(4)</script>', text=PAYLOAD)
        with tempfile.TemporaryDirectory() as tmp:
            result, page, _ = run_view(tmp, 'hostile', delta, base)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            island_of(page)
            for needle in (PAYLOAD, '<svg onload', '</script><script>alert(4)', 'onmouseover="alert(2)"'):
                self.assertNotIn(needle, page)

    def test_open_session_labels_do_not_claim_current_activity(self):
        spanish = ('# Plan — Migración\n\nEl plan describe los pasos de la migración. Cada tarea tiene una verificación. '
                   'La configuración queda lista después de la revisión.\n\n| `%s` | uno | o |\n' % req_id(1))
        with tempfile.TemporaryDirectory() as tmp:
            result, page, _ = run_view(tmp, 'es', None, plan_text=spanish, running=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            static = static_part(page)
            self.assertIn('En curso · Sesión abierta</p>', static)
            self.assertIn('Sesiones abiertas (actividad actual sin confirmar)', static)
            result, page, _ = run_view(tmp, 'en', None, running=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            static = static_part(page)
            self.assertIn('In progress · Open session</p>', static)
            self.assertIn('Open sessions (current activity unconfirmed)', static)


class ArchitectureFindingsTests(unittest.TestCase):
    def test_a_source_glob_is_stale_only_when_it_matches_nothing(self):
        m = load_map_recipe()
        base = base_map()
        base['components'][0]['sources'] = ['src/*.py']
        base['components'][1]['sources'] = ['nothing/*.py']
        base['components'][3]['sources'] = ['tools/**/*.py', '../outside.py']
        with tempfile.TemporaryDirectory() as tmp:
            lay_out_sources(Path(tmp))
            self.assertEqual(m['stale'](base, Path(tmp)), ['lint', 'report', 'store'])

    def test_bad_field_types_are_refused_with_the_field_named(self):
        m = load_map_recipe()
        cases = []
        broken = base_map()
        broken['verified_at'] = 'v1'
        cases.append(('verified_at', broken, delta_of()))
        broken = base_map()
        del broken['components'][0]['title']
        cases.append(('title', broken, delta_of()))
        broken = base_map()
        broken['components'][0]['sources'] = 'src/intake.py'
        cases.append(('sources', broken, delta_of()))
        later = delta_of()
        later['changes'][0]['title'] = 5
        cases.append(('title', base_map(), later))
        later = delta_of()
        later['changes'][0]['title'] = ''
        cases.append(('title', base_map(), later))
        later = delta_of()
        later['changes'][1]['sources'] = [4]
        cases.append(('sources', base_map(), later))
        later = delta_of()
        later['changes'][0]['text'] = {'a': 1}
        cases.append(('text', base_map(), later))
        broken = base_map()
        broken['groups'][0]['title'] = None
        cases.append(('title', broken, delta_of()))
        later = delta_of()
        later['changes'][0]['task'] = 7
        cases.append(('task', base_map(), later))
        later = delta_of()
        later['changes'][0]['task'] = ['T']
        cases.append(('task', base_map(), later))
        broken = base_map()
        broken['components'][0]['id'] = 5
        cases.append(('id', broken, delta_of()))
        broken = base_map()
        broken['groups'][0]['id'] = ['core']
        cases.append(('id', broken, delta_of()))
        broken = base_map()
        broken['components'][0]['sources'] = ['src/**x/*.py']
        cases.append(('sources', broken, delta_of()))
        with tempfile.TemporaryDirectory() as tmp:
            for index, (field, base, delta) in enumerate(cases):
                problems = m['validate'](base, delta)
                self.assertTrue(any(field in line for line in problems), (index, problems))
                result, page, out = run_view(tmp, 'types-%d' % index, delta, base)
                self.assertEqual(result.returncode, 1, (index, result.stdout))
                self.assertTrue(any(line.startswith('refused: ') and field in line for line in result.stdout.splitlines()), (index, result.stdout))
                self.assertNotIn('Traceback', result.stderr)
                self.assertFalse(out.exists())

    def test_an_empty_change_set_shows_one_sentence_when_only_the_changes_are_asked_for(self):
        empty = {'schema': 'tackle-map-delta/1', 'plan': 'Empty', 'base_revision': 'v1.0.0', 'changes': []}
        with tempfile.TemporaryDirectory() as tmp:
            result, page, _ = run_view(tmp, 'empty', empty, base_map(), ['--map-scope', 'changed'])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            static = static_part(page)
            self.assertIn('This plan changes nothing in the map.', static)
            self.assertIn('id="architecture"', static)
            self.assertEqual(components_of(page), {})
            self.assertEqual(island_of(page)['map'], {'today': [], 'after': [], 'changed': [], 'stale': []})
            result, page, _ = run_view(tmp, 'empty-all', empty, base_map())
            self.assertEqual(set(components_of(page).values()), {'same'})


if __name__ == '__main__':
    unittest.main()
