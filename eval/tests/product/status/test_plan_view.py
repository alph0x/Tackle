"""The shipped plan-view script writes a faithful, escaped, offline view of a workspace, or refuses.

The test runs a copy of `scripts/plan_view.py` (with `architecture_map.py` beside it) as a child process with the
shipped template, and checks the page and its data island against the workspace it built. Ids are built
at run time. The interactive behavior (click, trace, filter) is outside this oracle.
"""
import contextlib
import hashlib
import io
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from plan_view_dom import cards

REPO = Path(__file__).resolve().parents[4]
SCRIPTS = REPO / 'skills/tackle/scripts'
SCRIPT = SCRIPTS / 'plan_view.py'
MAP_SCRIPT = SCRIPTS / 'architecture_map.py'
MODULES = [SCRIPTS / name for name in ('architecture_map.py', 'plan_costs.py', 'plan_diagram.py', 'plan_page.py')]
TEMPLATE = REPO / 'skills/tackle/references/plan-view.template.md'
STATES = ('Draft, Ready to run, In progress, Checking, Complete, Blocked, Interrupted, Skipped, '
          'Unverifiable, Waiting on owner')
PAYLOADS = ('<img src=x onerror=alert(1)>', '"><svg onload=alert(2)>', '</script><script>alert(3)</script>',
            '<b onmouseover=alert(4)>four</b>', 'R&D')
ATTR = 'x" onmouseover="alert(5)'


def task_id(n):
    return 'T-%02d' % n


def req_id(n):
    return 'R%02d' % n


def decision_id(n):
    return 'D-%02d' % n


def script_source():
    return SCRIPT.read_text(encoding='utf-8')


def write_script(path, source=None):
    """Write the plan-view script, or a variant of its source, to path, with the modules it imports beside it."""
    path = Path(path)
    path.write_text(script_source() if source is None else source, encoding='utf-8')
    for script in MODULES:
        shutil.copy(script, path.parent / script.name)
    return path


def load_script(name='plan_view_under_test'):
    """The shipped plan-view script's namespace, imported from its file without running its entry point."""
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return vars(module)


def usage_row(run, event, scope, role):
    return '| %s | %s | %s | %s | h | standard | m | n/a | 2026-10-03T10:00:00Z | o | n/a | n/a | n/a | s |\n' % (
        run, event, scope, role)


def workspace_files(deps_of_last=None):
    first_task, second_task, third_task = task_id(1), task_id(2), task_id(3)
    req_a, req_b, req_c, req_d = (req_id(n) for n in (1, 2, 3, 4))
    dec_a, dec_b = decision_id(1), decision_id(2)
    deps_of_last = deps_of_last if deps_of_last is not None else '%s, %s' % (first_task, second_task)
    rows = [(first_task, 'First ' + ATTR, 'none', 'Complete'),
            (second_task, 'Second ' + PAYLOADS[0], first_task, 'In progress'),
            (third_task, 'Third', deps_of_last, 'Draft')]
    board = ('# Task board\n\nStates: %s.\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n'
             % STATES + ''.join('| %s | %s | `tasks/%s.md` | %s | %s | v |\n' % (i, w, i, d, s) for i, w, d, s in rows))
    plan = ('# Action plan — demo\n\n## 2. Expected result\n\nThe plan says what ships and how each need is checked.\n\n'
            '| Criterion | Required behavior |\n|---|---|\n| `%s` | one |\n| `%s` | %s |\n| `%s` | three |\n| `%s` | four |\n'
            % (req_a, req_b, PAYLOADS[3], req_c, req_d))
    briefs = {first_task: req_a, second_task: req_b, third_task: '%s–%s' % (req_b, req_c)}
    files = {'task-board.md': board, 'plan.md': plan,
             'decisions.md': '# Decisions\n\n## %s · Scope · ✅ active · 2026-10-01\n\nText.\n\n## %s · Route %s · ✅ active · 2026-10-02\n\nText.\n'
                             % (dec_a, dec_b, PAYLOADS[1]),
             'history.md': '# History\n\n### State snapshot\n- old-marker\n\n## later\n\n### State snapshot\n- newest-marker %s %s\n'
                           % (PAYLOADS[2], PAYLOADS[4]),
             'AGENTS.md': '# AGENTS\n\n**Methodology: Tackle 9.1.0**\n',
             'resource-usage.md': '# Usage\n\n| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |\n'
                                  '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n'
                                  + usage_row('run/a', 'start', first_task, 'executor') + usage_row('run/a', 'finish', first_task, 'executor')
                                  + usage_row('run/b', 'start', second_task, 'executor')}
    files.update({'view/summary.json': '{}', 'view/export-summary.json': '{}'})
    for task, traces in briefs.items():
        files['tasks/%s.md' % task] = '# Task\n\n- **Traces to**: %s\n- **Goal**: demo.\n' % traces
    return files


def run_recipe(tmp, files, case):
    workspace = Path(tmp) / case
    files = dict(files)
    if not re.search(r'^Gate:\s*Lite\b', files.get('plan.md', ''), re.M):
        files.setdefault('view/summary.json', files.get('summary.json', '{}'))
        files.setdefault('view/export-summary.json', files.get('export-summary.json', '{}'))
    for name, text in files.items():
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    script = write_script(Path(tmp) / (case + '-view.py'))
    out = workspace / 'plan-view.html'
    result = subprocess.run([sys.executable, '-I', str(script), '--template', str(TEMPLATE), str(workspace), str(out)],
                            capture_output=True, text=True, timeout=60)
    return result, out


def file_identity(path):
    """The inode, mode, modification and access times of a file, read without opening it."""
    found = Path(path).stat()
    return (found.st_ino, found.st_mode, found.st_mtime_ns, found.st_atime_ns)


def write_workspace(workspace, files):
    for name, text in files.items():
        path = Path(workspace) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')


def run_view(tmp, workspace, out, options=()):
    script = write_script(Path(tmp) / 'view-under-test.py')
    return subprocess.run([sys.executable, '-I', '-B', str(script), '--template', str(TEMPLATE), *options, str(workspace), str(out)],
                          capture_output=True, text=True, timeout=60)


class PlanViewTests(unittest.TestCase):
    def test_the_shipped_recipe_writes_a_faithful_view_of_a_fixture_workspace(self):
        first_task, second_task, third_task = task_id(1), task_id(2), task_id(3)
        with tempfile.TemporaryDirectory() as tmp:
            result, out = run_recipe(tmp, workspace_files(), 'coordinated')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            page = out.read_text(encoding='utf-8')
            trailing = [number for number, line in enumerate(page.splitlines(), 1) if line.endswith((' ', '\t'))]
            self.assertEqual(trailing, [], 'lines with trailing whitespace: %s' % trailing)
            island = re.search(r'<script type="application/json" id="plan-view-data">(.*?)</script>', page, re.S).group(1)
            self.assertIsNone(re.search(r'[<>&]', island), 'the island holds a raw <, > or &')
            data = json.loads(island)
            self.assertEqual(data['schema'], 'tackle-plan-view/2')
            self.assertIs(data['focused'], False)
            self.assertEqual({t['id']: (t['status'], sorted(t['deps'])) for t in data['tasks']},
                             {first_task: ('Complete', []), second_task: ('In progress', [first_task]), third_task: ('Draft', [first_task, second_task])})
            self.assertEqual({k: sorted(v) for k, v in data['requirements'].items()},
                             {req_id(1): [first_task], req_id(2): [second_task, third_task], req_id(3): [third_task], req_id(4): []})
            self.assertEqual(sorted(data['decisions']), [decision_id(1), decision_id(2)])
            self.assertIn('newest-marker', data['snapshot'])
            self.assertNotIn('old-marker', data['snapshot'])
            self.assertEqual([(w['scope'], w['role']) for w in data['working']], [(second_task, 'executor')])
            for payload in PAYLOADS + (ATTR,):
                self.assertNotIn(payload, page)
            self.assertNotIn('onmouseover="', page)
            static = re.sub(r'<script\b.*?</script>', '', page, flags=re.S)
            found = cards(page)
            self.assertEqual({task: [[href for _, href in side] for side in links.values()] for task, links in found.items()}, {
                first_task: [[], ['#task-' + second_task, '#task-' + third_task]], second_task: [['#task-' + first_task], ['#task-' + third_task]],
                third_task: [['#task-' + first_task, '#task-' + second_task], []]})
            self.assertEqual(re.findall(r'<p class="task-state"><i [^>]*></i>(.*?)</p>', static), ['Complete', 'In progress · Open session', 'Draft'])
            for needle in ('<details', decision_id(1), decision_id(2), 'newest-marker', 'Open sessions (current activity unconfirmed)',
                           'prefers-color-scheme: dark', '<html lang="en"'):
                self.assertIn(needle, static)
            footer = re.search(r'<footer\b.*?</footer>', static, re.S).group(0)
            self.assertIn('Made with Tackle 9.1.0', footer)
            self.assertIn('href="https://github.com/alph0x/Tackle"', footer)
            self.assertIn('target="_blank"', footer)
            self.assertRegex(footer, r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}')
            self.assertNotRegex(page, r'<script\b[^>]*\bsrc=')

    def test_a_workspace_under_a_linked_ancestor_builds_and_checks_current(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        real = tmp / 'real-ancestor'
        real.mkdir()
        (tmp / 'link-ancestor').symlink_to(real, target_is_directory=True)
        workspace = tmp / 'link-ancestor' / 'ws'
        write_workspace(workspace, workspace_files())
        out = workspace / 'plan-view.html'
        built = run_view(tmp, workspace, out)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        self.assertNotIn('Traceback', built.stderr)
        self.assertTrue(out.is_file())
        checked = run_view(tmp, workspace, out, ('--check',))
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn('view current', checked.stdout)

    def test_a_linked_workspace_folder_is_refused_with_a_message_and_its_board_is_not_opened(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        outside = tmp / 'outside-workspace'
        files = workspace_files()
        write_workspace(outside, files)
        sentinel = outside / 'task-board.md'
        sentinel.chmod(0o640)
        os.utime(sentinel, ns=(1_000_000_000, 2_000_000_000))
        before = file_identity(sentinel)
        alias = tmp / 'workspace-alias'
        alias.symlink_to(outside, target_is_directory=True)
        out = tmp / 'alias-page.html'
        result = run_view(tmp, alias, out)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        lines = [line for line in result.stderr.splitlines() if line]
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertTrue(lines[0].startswith('cannot read the task board:'), result.stderr)
        self.assertFalse(out.exists())
        self.assertEqual(file_identity(sentinel), before)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), files['task-board.md'])

    def test_a_board_replaced_by_a_link_leaves_the_page_and_reports_it_stale(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        workspace = tmp / 'ws'
        write_workspace(workspace, workspace_files())
        out = workspace / 'plan-view.html'
        built = run_view(tmp, workspace, out)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        page = out.read_bytes()
        sentinel = tmp / 'outside-board'
        sentinel.write_bytes(b'outside leaf sentinel\n')
        board = workspace / 'task-board.md'
        board.unlink()
        board.symlink_to(sentinel)
        checked = run_view(tmp, workspace, out, ('--check',))
        self.assertEqual(checked.returncode, 1, checked.stdout + checked.stderr)
        self.assertIn('view stale: task-board.md', checked.stdout)
        self.assertNotIn('Traceback', checked.stderr)
        self.assertEqual(out.read_bytes(), page)

    def test_the_shipped_recipe_refuses_inconsistent_sources_and_writes_nothing(self):
        unknown = task_id(9)
        with tempfile.TemporaryDirectory() as tmp:
            result, out = run_recipe(tmp, workspace_files(deps_of_last=unknown), 'unknown-dependency')
            self.assertEqual(result.returncode, 1)
            self.assertTrue(any(line.startswith('refused: ') and unknown in line for line in result.stdout.splitlines()))
            self.assertFalse(out.exists())
            files = workspace_files()
            files['task-board.md'] = files['task-board.md'].replace('| Draft |', '| Done |')
            result, out = run_recipe(tmp, files, 'bad-status')
            self.assertEqual(result.returncode, 1)
            self.assertIn('Done', result.stdout)
            self.assertFalse(out.exists())

            raw_read_board = load_script('plan_view_status_reader_probe')['read_board']

            def read_board(path, lenient=False):
                text, states, rows = raw_read_board(path, [], lenient=lenient)
                return text, rows

            workspace = Path(tmp).resolve() / 'reader-workspace'
            workspace.mkdir()
            board = workspace / 'task-board.md'
            board_text = workspace_files()['task-board.md']
            board.write_text(board_text, encoding='utf-8')
            text, rows = read_board(workspace)
            self.assertEqual(text, board_text)
            self.assertTrue(rows)
            self.assertIn(task_id(1), str(rows))

            sentinel = Path(tmp).resolve() / 'outside-board'
            sentinel_bytes = b'outside leaf sentinel\n'
            sentinel.write_bytes(sentinel_bytes)
            sentinel.chmod(0o640)
            os.utime(sentinel, ns=(1_000_000_000, 2_000_000_000))
            before = sentinel.stat()
            board.unlink()
            board.symlink_to(sentinel)
            with self.assertRaises(OSError):
                read_board(workspace)
            text, rows = read_board(workspace, lenient=True)
            self.assertEqual(text, '')
            self.assertEqual(rows, [])
            after = sentinel.stat()
            self.assertEqual(
                (after.st_ino, after.st_mode, after.st_mtime_ns, after.st_atime_ns),
                (before.st_ino, before.st_mode, before.st_mtime_ns, before.st_atime_ns),
            )
            self.assertEqual(sentinel.read_bytes(), sentinel_bytes)

            board.unlink()
            board.write_text(board_text, encoding='utf-8')
            text, rows = read_board(workspace)
            self.assertEqual(text, board_text)
            self.assertTrue(rows)
            self.assertIn(task_id(1), str(rows))

            outside = Path(tmp).resolve() / 'outside-workspace'
            outside.mkdir()
            outside_board = outside / 'task-board.md'
            outside_bytes = b'outside parent sentinel\n'
            outside_board.write_bytes(outside_bytes)
            outside_board.chmod(0o640)
            os.utime(outside_board, ns=(1_000_000_000, 2_000_000_000))
            before = outside_board.stat()
            alias = Path(tmp).resolve() / 'workspace-alias'
            alias.symlink_to(outside, target_is_directory=True)
            with self.assertRaises(OSError):
                read_board(alias)
            text, rows = read_board(alias, lenient=True)
            self.assertEqual(text, '')
            self.assertEqual(rows, [])
            after = outside_board.stat()
            self.assertEqual(
                (after.st_ino, after.st_mode, after.st_mtime_ns, after.st_atime_ns),
                (before.st_ino, before.st_mode, before.st_mtime_ns, before.st_atime_ns),
            )
            self.assertEqual(outside_board.read_bytes(), outside_bytes)

            entrypoints = load_script('plan_view_status_entrypoints_probe')
            ws = Path(tmp).resolve() / 'entrypoints-workspace'
            ws.mkdir()
            for name, content in workspace_files().items():
                path = ws / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding='utf-8')
            out = Path(tmp).resolve() / 'entrypoints-page.html'
            command = [sys.executable, '-I', '-B', str(SCRIPT), '--template',
                       str(TEMPLATE), str(ws), str(out)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(out.is_file())
            out.unlink()

            external = Path(tmp).resolve() / 'entrypoints-sentinel'
            external_bytes = ('Schema: tackle-workspace/5\n\n' + board_text).encode('utf-8')
            external.write_bytes(external_bytes)
            external.chmod(0o640)
            os.utime(external, ns=(1_000_000_000, 2_000_000_000))
            before = external.stat()
            (ws / 'task-board.md').unlink()
            (ws / 'task-board.md').symlink_to(external)

            digest_function = entrypoints['input_digests']
            digest_globals = digest_function.__globals__
            original_finish_record = digest_globals['finish_record']
            try:
                digest_globals['finish_record'] = lambda inputs, *args: inputs
                inputs = digest_function(ws, TEMPLATE, ws, None)
            finally:
                digest_globals['finish_record'] = original_finish_record
            self.assertEqual(inputs['task-board.md'], 'unreadable')
            try:
                sibling_rows = entrypoints['sibling_board'](ws)
            except OSError:
                pass
            else:
                self.assertIsNone(sibling_rows)
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(out.exists())
            after = external.stat()
            self.assertEqual(
                (after.st_ino, after.st_mode, after.st_mtime_ns, after.st_atime_ns),
                (before.st_ino, before.st_mode, before.st_mtime_ns, before.st_atime_ns),
            )
            self.assertEqual(external.read_bytes(), external_bytes)

            newline_ws = Path(tmp).resolve() / 'newline-workspace'
            newline_ws.mkdir()
            mixed_newlines = board_text.replace('\n', '\r\n').replace('\r\n', '\r', 1)
            (newline_ws / 'task-board.md').write_bytes(mixed_newlines.encode('utf-8'))
            text, rows = read_board(newline_ws)
            self.assertEqual(text, board_text)
            self.assertTrue(rows)
            text, rows = read_board(newline_ws, lenient=True)
            self.assertEqual(text, mixed_newlines)
            self.assertTrue(rows)


BOARD_HEAD = ('# Board\n\nStates: %s.\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n' % STATES)


def small_files(plan, rows, extra_board=''):
    first, second = task_id(1), task_id(2)
    files = {'plan.md': plan, 'task-board.md': BOARD_HEAD + ''.join(rows) + extra_board}
    files.update({'view/summary.json': '{}', 'view/export-summary.json': '{}'})
    for task in (first, second):
        files['tasks/%s.md' % task] = '# Task\n\n- **Traces to**: %s\n' % req_id(1)
    return files


def plain_rows(title_a='a', brief_a=None):
    first, second = task_id(1), task_id(2)
    brief_a = brief_a or '`tasks/%s.md`' % first
    return ['| %s | %s | %s | none | Draft | v |\n' % (first, title_a, brief_a),
            '| %s | b | `tasks/%s.md` | %s | Draft | v |\n' % (second, second, first)]


def lite_plan():
    a, b = req_id(1), req_id(2)
    return ('Gate: Lite\n# Fix the parser\n\n- Purpose / requirements: %s the parser accepts quoted commas; %s it rejects a bare quote.\n'
            '- Cases → checks: %s → `pytest -k quoted`; %s → `pytest -k bare`.\n- Validation: pytest tests/test_parser.py\n- State: Ready\n' % (a, b, a, b))


def page_of(tmp, files, case):
    result, out = run_recipe(tmp, files, case)
    return result, (out.read_text(encoding='utf-8') if out.exists() else '')


class PlanViewFindingsTests(unittest.TestCase):
    def test_a_focused_plan_in_the_lite_template_shape_shows_its_requirements_and_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, {'plan.md': lite_plan(), 'history.md': '# History\n'}, 'lite')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads(re.search(r'id="plan-view-data">(.*?)</script>', page, re.S).group(1))
            self.assertIs(data['focused'], True)
            self.assertEqual(sorted(data['requirements']), [req_id(1), req_id(2)])
            self.assertIn('<title>Fix the parser</title>', page)
            self.assertNotIn('Gate: Lite', re.sub(r'<script\b.*?</script>', '', page, flags=re.S))
            self.assertIn('pytest -k quoted', page)
            self.assertIn('the parser accepts quoted commas', page)
            result, page = page_of(tmp, {'plan.md': 'Gate: Lite\n# Empty\n\n- Purpose / requirements: nothing named\n'}, 'lite-empty')
            self.assertEqual(result.returncode, 1)
            self.assertTrue(any('Focused' in line for line in result.stdout.splitlines() if line.startswith('refused: ')))

    def test_the_page_language_follows_positive_evidence_and_defaults_to_english(self):
        plans = {
            'fr': ('# Plan — Réécriture\n\nLe plan décrit les étapes. Chaque tâche a une vérification. Le système est prêt après la révision.\n', 'en'),
            'pt': ('# Plano — Migração\n\nO plano descreve as etapas da migração. Cada tarefa tem uma verificação. A configuração está pronta após a revisão.\n', 'en'),
            'de': ('# Plan — Umbau\n\nDer Plan beschreibt die Schritte. Jede Aufgabe hat eine Prüfung. Das System ist nach der Prüfung bereit.\n', 'en'),
            'es': ('# Plan — Migración\n\nEl plan describe los pasos de la migración. Cada tarea tiene una verificación. La configuración queda lista después de la revisión.\n', 'es'),
            'en': ('# Plan — Migration\n\nThe plan describes the steps of the migration. Each task has a check.\n', 'en')}
        with tempfile.TemporaryDirectory() as tmp:
            for code, (plan, expected) in plans.items():
                result, page = page_of(tmp, small_files(plan, plain_rows()), 'lang-' + code)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('<html lang="%s"' % expected, page, code)

    def test_only_the_task_table_is_read_as_tasks_and_cells_keep_escaped_pipes(self):
        plan = '# Plan — demo\n\n| Criterion | Behavior |\n|---|---|\n| `%s` | one |\n' % req_id(1)
        notes = '\n## Notes\n\n| Task | Note |\n|---|---|\n| %s | waits for review |\n' % task_id(1)
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, small_files(plan, plain_rows('parse a \\| b'), notes), 'second-table')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('parse a | b', page)
            result, page = page_of(tmp, small_files(plan, plain_rows(brief_a='[brief](tasks/%s.md)' % task_id(1))), 'link-brief')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result, page = page_of(tmp, small_files(plan, plain_rows(brief_a='`../outside.md`')), 'outside-brief')
            self.assertEqual(result.returncode, 1)
            self.assertIn('outside the workspace', result.stdout)


SPANISH_PLAN = ('# Plan — Migración\n\nEl plan describe los pasos de la migración. Cada tarea tiene una verificación. '
                'La configuración queda lista después de la revisión.\n')


def visible_text(page):
    """Text a reader sees outside the folded technical section: no tags, no attribute values."""
    page = re.sub(r'<script\b.*?</script>|<style\b.*?</style>|<details\b.*?</details>', '', page, flags=re.S)
    return re.sub(r'<[^>]*>', ' ', page)


class PlanViewReadingTests(unittest.TestCase):
    def test_translated_board_states_follow_the_plan_language(self):
        rows = ['| %s | a | `tasks/%s.md` | none | In progress | v |\n' % (task_id(1), task_id(1)),
                '| %s | b | `tasks/%s.md` | %s | Complete | v |\n' % (task_id(2), task_id(2), task_id(1))]
        english = '# Plan — Migration\n\nThe plan describes the steps of the migration. Each task has a check.\n'
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, small_files(SPANISH_PLAN, rows), 'es-states')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            text = visible_text(page)
            self.assertNotIn('In progress', text)
            self.assertNotIn('Complete ', text)
            self.assertIn('En curso', text)
            self.assertIn('Completa', text)
            self.assertEqual([task['status'] for task in island_of(page)['tasks']], ['In progress', 'Complete'], 'the data keeps the board states')
            result, page = page_of(tmp, small_files(english, rows), 'en-states')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('In progress', visible_text(page))

    def test_a_board_of_two_hundred_tasks_builds_in_a_few_seconds(self):
        count = 200
        rows = []
        width = 20
        for n in range(1, count + 1):
            column, row = divmod(n - 1, width)
            before = [(column - 1, row), (column - 1, (row + 3) % width), (column - 1, (row * 7 + 1) % width), (column - 2, (row + 5) % width)]
            deps = sorted({task_id(c * width + r + 1) for c, r in before if c >= 0}, key=lambda t: int(t[2:]))
            rows.append('| %s | task %d | `tasks/brief.md` | %s | Draft | v |\n' % (task_id(n), n, ', '.join(deps) or 'none'))
        files = {'plan.md': '# Plan — Large\n\nThe plan lists many tasks.\n', 'task-board.md': BOARD_HEAD + ''.join(rows),
                 'tasks/brief.md': '# Task\n\n- **Traces to**: none\n'}
        with tempfile.TemporaryDirectory() as tmp:
            started = time.monotonic()
            result, page = page_of(tmp, files, 'large')
            elapsed = time.monotonic() - started
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(re.findall(r'<g class="node ', page.split('<div class="sheet" data-whole>', 1)[1])), count)
            self.assertLess(elapsed, 8, 'the layout took %.1f seconds' % elapsed)


def island_of(page):
    return json.loads(re.search(r'<script type="application/json" id="plan-view-data">(.*?)</script>', page, re.S).group(1))


def waiting_part(page):
    """What the page says waits on the owner."""
    return re.search(r'<section class="(?:for-you|nothing)">.*?</section>', page, re.S).group(0)


def waiting_items(section):
    """The (title, texts) of each item that waits on the owner, in page order."""
    return [(title, re.findall(r'<p>(.*?)</p>', texts)) for title, texts in re.findall(r'<li><b>(.*?)</b>(.*?)</li>', section, re.S)]


def obligation_rows(*rows):
    return ('\n## Obligations\n\n| Obligation | What | Owner | Trigger | State | Discharge check | Reference |\n'
            '|---|---|---|---|---|---|---|\n' + ''.join('| %s | %s | %s | Before release | Open | checked | n/a |\n' % row for row in rows))


def declared_states():
    return {task_id(1): 'Complete', task_id(2): 'In progress', task_id(3): 'Draft'}


class PlanViewTruthTests(unittest.TestCase):
    def test_requirement_rows_without_backticks_are_covered_by_their_tasks(self):
        files = workspace_files()
        files['plan.md'] = files['plan.md'].replace('`', '')
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'plain-ids')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        first, second, third = task_id(1), task_id(2), task_id(3)
        self.assertEqual(island_of(page)['requirements'],
                         {req_id(1): [first], req_id(2): [second, third], req_id(3): [third], req_id(4): []})
        self.assertEqual([(ident, text) for ident, text in re.findall(r'<details class="record" id="requirement-([^"]*)"><summary><code>[^<]*</code><b>.*?</b><span>(.*?)</span>', page)],
                         [(req_id(1), first), (req_id(2), '%s, %s' % (second, third)), (req_id(3), third), (req_id(4), 'No task yet')])

    def test_waiting_tasks_show_a_reason_and_never_a_path(self):
        files = workspace_files()
        report = 'reports/%s-report.md' % task_id(2)
        files['task-board.md'] = files['task-board.md'].replace('| In progress | v |', '| Blocked | `%s` |' % report).replace(
            '| Draft | v |', '| Waiting on owner | waiting: %s |' % report)
        files[report] = ('# Report\n\n## State\n\nBlocked here.\n\n## Blocked (owner decision)\n\n'
                         'The check waits for the faster tool. The candidate stays in its worktree.\n')
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'blocked')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        section = waiting_part(page)
        self.assertEqual(section.count('The check waits for the faster tool.'), 1)
        self.assertIn('Waiting on owner · No reason recorded', section)
        self.assertNotIn('reports/', section)
        self.assertNotIn('The candidate stays', section)
        self.assertNotIn('Blocked here', section)

    def test_a_verification_cell_that_names_no_file_is_the_reason(self):
        files = workspace_files()
        files['task-board.md'] = files['task-board.md'].replace('| Draft | v |', '| Waiting on owner | needs the owner cap |')
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'cell')
        self.assertIn('needs the owner cap', waiting_part(page))

    def test_a_report_reference_inside_a_cell_gives_the_reason_and_hides_the_cell(self):
        files = workspace_files()
        report, other = 'reports/%s-report.md' % task_id(2), 'reports/%s-report.md' % task_id(3)
        brief = 'tasks/%s.md' % task_id(2)
        files['task-board.md'] = files['task-board.md'].replace(
            '| In progress | v |', '| Blocked | blocked under the owner/coordinator ruling; see `%s` and `%s` (owner) |' % (brief, report)).replace(
            '| Draft | v |', '| Waiting on owner | waiting: %s |' % other)
        files[brief] += '\n## Blocked\n\nThe brief line is not a reason.\n'
        files[report] = '# Report\n\n## Blocked\n\nThe check waits for the faster tool. More.\n'
        files[other] = '## Waiting\n\nThe cap waits for the owner. More.\n'
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'mixed')
        section = waiting_part(page)
        self.assertIn('Blocked · The check waits for the faster tool.</p>', section)
        self.assertIn('Waiting on owner · The cap waits for the owner.</p>', section)
        self.assertNotIn('blocked under', section)
        self.assertNotIn('brief line', section)
        self.assertNotIn('waiting: ', section)

    def test_a_report_outside_the_workspace_is_neither_read_nor_digested(self):
        files = workspace_files()
        report = 'reports/%s-report.md' % task_id(3)
        files['task-board.md'] = files['task-board.md'].replace('| In progress | v |', '| Blocked | ../outside.md |').replace(
            '| Draft | v |', '| Waiting on owner | %s |' % report)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'outside.md').write_text('# Outside\n\n## Blocked\n\nOutside line.\n', encoding='utf-8')
            (Path(tmp) / 'outside' / 'reports').mkdir(parents=True)
            (Path(tmp) / 'outside' / 'reports' / ('%s-report.md' % task_id(3))).symlink_to(Path(tmp) / 'outside.md')
            result, page = page_of(tmp, files, 'outside')
        self.assertNotIn('Outside line', page)
        self.assertEqual(waiting_part(page).count('No reason recorded'), 2)
        self.assertNotIn('outside.md', re.search(r'<meta name="tackle-input-digest" content="([^"]*)"', page).group(1))

    def test_a_linked_reports_folder_or_a_heldout_report_gives_no_reason(self):
        files = workspace_files()
        report, held = 'reports/%s-report.md' % task_id(2), 'reports/%s-report.md' % task_id(3)
        files['task-board.md'] = files['task-board.md'].replace('| In progress | v |', '| Blocked | %s |' % report).replace(
            '| Draft | v |', '| Waiting on owner | %s |' % held)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'elsewhere').mkdir()
            (Path(tmp) / 'elsewhere' / ('%s-report.md' % task_id(2))).write_text('## Blocked\n\nElsewhere line.\n', encoding='utf-8')
            (Path(tmp) / 'linked').mkdir()
            (Path(tmp) / 'linked' / 'reports').symlink_to(Path(tmp) / 'elsewhere')
            result, linked = page_of(tmp, files, 'linked')
            (Path(tmp) / 'held' / 'reports' / 'heldout').mkdir(parents=True)
            (Path(tmp) / 'held' / 'reports' / 'heldout' / 'kept.md').write_text('## Blocked\n\nHeld line.\n', encoding='utf-8')
            (Path(tmp) / 'held' / held).symlink_to(Path(tmp) / 'held' / 'reports' / 'heldout' / 'kept.md')
            result, kept = page_of(tmp, files, 'held')
        self.assertNotIn('Elsewhere line', linked)
        self.assertNotIn(report, re.search(r'<meta name="tackle-input-digest" content="([^"]*)"', linked).group(1))
        self.assertNotIn('Held line', kept)
        self.assertIn('Waiting on owner · No reason recorded', waiting_part(kept))

    def test_a_report_that_is_a_link_a_fifo_or_a_folder_is_never_read(self):
        script = load_script('plan_view_race')
        own_report, real_open = script['own_report'], os.open
        task = task_id(2)
        cell, name = 'see`reports/%s-report.md`' % task, '%s-report.md' % task
        for case in ('report swapped', 'folder swapped', 'fifo', 'folder', None):
            with tempfile.TemporaryDirectory() as tmp:
                ws, outside = Path(tmp) / 'ws', Path(tmp) / 'outside'
                (ws / 'reports').mkdir(parents=True)
                outside.mkdir()
                (outside / name).write_text('## Blocked\n\nOutside line.\n', encoding='utf-8')
                if case == 'fifo':
                    os.mkfifo(ws / 'reports' / name)
                elif case == 'folder':
                    (ws / 'reports' / name).mkdir()
                else:
                    (ws / 'reports' / name).write_text('## Blocked\n\nInside line.\n', encoding='utf-8')

                def racing_open(path, flags, mode=0o777, *, dir_fd=None):
                    if case == 'folder swapped' and path == 'reports':
                        os.rename(ws / 'reports', Path(tmp) / 'moved')
                        os.symlink(outside, ws / 'reports')
                    if case == 'report swapped' and path == name:
                        os.replace(ws / 'reports' / name, Path(tmp) / 'moved.md')
                        os.symlink(outside / name, ws / 'reports' / name)
                    return real_open(path, flags, mode, dir_fd=dir_fd)
                got = []
                script['os'].open = racing_open
                try:
                    reader = threading.Thread(target=lambda: got.append(own_report(ws, task, cell)), daemon=True)
                    reader.start()
                    reader.join(10)
                finally:
                    script['os'].open = real_open
            self.assertEqual(got, [('reports/' + name, b'## Blocked\n\nInside line.\n') if case is None else ('', None)], case)

    def test_a_report_reason_is_its_first_blocked_sentence_cut_at_a_word(self):
        waiting_reason = load_script('plan_view_reason')['waiting_reason']
        task = task_id(2)
        cell = 'reports/%s-report.md' % task
        words = ' '.join('abcdefg%02d' % n for n in range(40))
        cases = [('Intro before any heading.\n## Blocked\n\nThe `fix` waits. Then more.\n', 'The fix waits.'),
                 ('## Blocked\n\n' + 'x' * 240 + '\n', 'x' * 240),
                 ('## Blocked\n\n' + 'x' * 241 + '\n', 'x' * 239 + '…'),
                 ('## Blocked\n\n' + words + '\n', words[:229] + '…')]
        for text, want in cases:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'reports').mkdir()
                (Path(tmp) / cell).write_text(text, encoding='utf-8')
                self.assertEqual(waiting_reason(Path(tmp), task, cell), want)
        self.assertEqual(waiting_reason(Path('.'), task, 'a`/`b'), 'a`/`b')

    def test_input_digests_name_sibling_boards_views_and_briefs(self):
        input_digests = load_script('plan_view_digests')['input_digests']
        first, second, third = task_id(1), task_id(2), task_id(3)
        sibling = '\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n| side | `docs/plans/side` | peer |\n'
        for view in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                files = workspace_files()
                board = files['task-board.md'].replace('`tasks/%s.md`' % second, '`../../../outside/%s.md`' % second).replace(
                    '`tasks/%s.md`' % third, '')
                files['task-board.md'] = board
                files['AGENTS.md'] += sibling
                ws, side = Path(tmp) / 'docs/plans/demo', Path(tmp) / 'docs/plans/side'
                write_workspace(ws, files)
                write_workspace(side, {'task-board.md': board})
                if view:
                    (side / 'plan-view.html').write_text('<html></html>', encoding='utf-8')
                record = input_digests(ws, TEMPLATE, None, 'all')
            inputs = record.get('inputs', record)
            self.assertEqual(inputs.get('side:task-board.md'), hashlib.sha256(board.encode('utf-8')).hexdigest())
            self.assertEqual(inputs.get('side:plan-view.html'), 'present' if view else 'absent')
            self.assertEqual(inputs.get('../../../outside/%s.md' % second), 'outside the workspace')
            self.assertEqual(inputs.get('tasks/%s.md' % first), hashlib.sha256(files['tasks/%s.md' % first].encode('utf-8')).hexdigest())
            self.assertNotIn('', inputs)

    def test_a_report_without_a_blocked_section_gives_no_reason_text(self):
        files = workspace_files()
        report = 'reports/%s-report.md' % task_id(2)
        files['task-board.md'] = files['task-board.md'].replace('| In progress | v |', '| Blocked | %s |' % report)
        files[report] = '# Report\n\n## State\n\nBlocked, see the board.\n'
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'nosection')
        section = waiting_part(page)
        self.assertIn('Blocked · No reason recorded</p>', section)
        self.assertNotIn('see the board', section)

    def test_a_changed_blocked_report_makes_the_view_stale(self):
        files = workspace_files()
        report = 'reports/%s-report.md' % task_id(2)
        files['task-board.md'] = files['task-board.md'].replace('| In progress | v |', '| Blocked | %s |' % report)
        files[report] = '# Report\n\n## Blocked\n\nPaused.\n'
        with tempfile.TemporaryDirectory() as tmp:
            result, out = run_recipe(tmp, files, 'stale')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            workspace = Path(tmp) / 'stale'
            command = [sys.executable, '-I', str(Path(tmp) / 'stale-view.py'), '--template', str(TEMPLATE), '--check', str(workspace), str(out)]
            self.assertEqual(subprocess.run(command, capture_output=True, text=True, timeout=60).stdout.strip(), 'view current')
            (workspace / report).write_text('# Report\n\n## Blocked\n\nPaused longer.\n', encoding='utf-8')
            stale = subprocess.run(command, capture_output=True, text=True, timeout=60)
        self.assertEqual(stale.returncode, 1)
        self.assertIn(report, stale.stdout)

    def test_open_obligations_of_others_wait_on_the_team_apart_from_the_owner(self):
        files = workspace_files()
        rows = [('O-%02d' % n, 'Item %d' % n, owner) for n, owner in enumerate(
            ('Owner', 'Coordinator / ' + task_id(3), "Owners' council", 'Responsable', 'owner/coordinator', 'the owner', 'Owner, Coordinator'), 1)]
        files['task-board.md'] += obligation_rows(*rows)
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'obligations')
        self.assertEqual(waiting_items(waiting_part(page)), [('Item %d' % n, ['Trigger: Before release']) for n in (1, 4, 5, 6, 7)])
        team = re.search(r'<section class="records" id="[^"]*"><h3>Waiting on the team</h3>.*?</section>', page, re.S).group(0)
        self.assertEqual(re.findall(r'<li><b>(.*?)</b><span>(.*?)</span></li>', team), [
            ('O-02 · Item 2', 'Owner: Coordinator / %s · Trigger: Before release' % task_id(3)), ('O-03 · Item 3', "Owner: Owners&#x27; council · Trigger: Before release")])

    def test_the_export_prints_equal_evidence_once_and_counts_states_in_state_order(self):
        files = workspace_files()
        same = 'Only the recorded checks of finished work are claimed.'
        files['view/export-summary.json'] = json.dumps({'progress': {'meaning': same, 'evidence': same}})
        files['task-board.md'] = files['task-board.md'].replace(STATES, STATES + ', Parked, Aside').replace(
            '| Complete | v |', '| Parked | v |', 1) + '| %s | Later | `tasks/%s.md` | none | Aside | v |\n' % (task_id(4), task_id(4))
        files['tasks/%s.md' % task_id(4)] = '# Task\n\n- **Traces to**: %s\n' % req_id(4)
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'export')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(page.count(same), 2)
        self.assertIn('Current task states:</strong> Draft: 1 · In progress: 1 · Aside: 1 · Parked: 1</p>', page)

    def test_the_executive_summary_loader_reads_every_field(self):
        load = load_script('plan_view_loader')['load_export_summary']
        pair = lambda name: [{'title': name, 'text': name + ' text'}]
        data = {'schema': 'executive-presentation/1', 'title': 'Title', 'kicker': 'Kicker', 'context': 'Context', 'purpose': 'Purpose',
                'combined': 'Combined', 'plan': {'themes': pair('Theme'), 'scope': {'included': ['In'], 'deferred': ['Later']},
                                                 'roadmap': pair('Stage'), 'key_choices': pair('Choice')},
                'progress': {'meaning': 'Meaning', 'achievements': pair('Done'), 'open_work': pair('Open'),
                             'current_dependency': 'Dependency', 'next': ['Next'], 'evidence': 'Evidence'},
                'authority': {'as_of': 'today', 'canonical_states': {task_id(1): 'Draft'}}}
        expected = dict(title='Title', kicker='Kicker', context='Context', purpose='Purpose', combined='Combined',
                        plan=dict(themes=pair('Theme'), included=['In'], deferred=['Later'], roadmap=pair('Stage'), key_choices=pair('Choice')),
                        progress=dict(meaning='Meaning', achievements=pair('Done'), open_work=pair('Open'), dependency='Dependency',
                                      next=['Next'], evidence='Evidence'),
                        as_of='today', board_states={task_id(1): 'Draft'})
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'view').mkdir()
            (Path(tmp) / 'view' / 'export-summary.json').write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual(load(Path(tmp)), expected)
            data['progress']['evidence'] = 'Meaning'
            (Path(tmp) / 'view' / 'export-summary.json').write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual(load(Path(tmp))['progress']['evidence'], '')

    def test_unknown_summary_keys_and_contradicting_state_counts_are_noted(self):
        files = workspace_files()
        quiet = ['One task is in progress.', 'Two tasks are not complete.', 'Two tasks will be complete next week.',
                 'Two of the three tasks are complete.', 'Two tasks are Draft or In progress.', 'Two tasks complete the notes.',
                 'Once one task is complete, the guide is written.']
        files['view/summary.json'] = json.dumps({'now': 'Three tasks are in progress.', 'next': quiet,
                                                 'mood': 'calm', 'as_of': 'today', 'board_states': declared_states()})
        files['view/export-summary.json'] = json.dumps({'progress': {'meaning': '2 tasks are complete.', 'tone': 'calm',
                                                                     'next': ['Dos tareas están en curso.']},
                                                        'next': ['x'], 'plan': {'extra': 1, 'scope': {'later': []}},
                                                        'authority': {'as_of': 'today', 'canonical_states': declared_states(), 'by': 'x'}})
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'notes')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        notes = [line for line in result.stderr.splitlines() if line.startswith('note: ')]
        self.assertEqual(sorted(notes), sorted([
            'note: the curated summary ignores the unknown key mood',
            'note: the executive summary ignores the unknown key next',
            'note: the executive summary ignores the unknown key plan.extra',
            'note: the executive summary ignores the unknown key plan.scope.later',
            'note: the executive summary ignores the unknown key progress.tone',
            'note: the executive summary ignores the unknown key authority.by',
            'note: the curated summary field now says "Three tasks are in progress", but the board has 1 In progress',
            'note: the executive summary field progress.meaning says "2 tasks are complete", but the board has 1 Complete',
            'note: the executive summary field progress.next[0] says "Dos tareas están en curso", but the board has 1 In progress']))

    def test_what_waits_on_the_owner_keeps_every_field_of_its_questions_tasks_and_obligations(self):
        script = load_script('plan_view_waiting')
        ui = script['UI']['en']
        question, bare, owner, team = 'Q-%02d' % 1, 'Q-%02d' % 2, 'O-%02d' % 1, 'O-%02d' % 2
        questions = [dict(id=question, title='Which route', determines='the release path', recommendation='The short one', cost='One day'), dict(id=bare, title='', determines='')]
        tasks = [dict(id=task_id(2), title='Plain cell', status='Blocked', reason='needs the sign-off'),
                 dict(id=task_id(3), title='Path cell', status='Waiting on owner', reason=''),
                 dict(id=task_id(6), title='Finished', status='Complete', verification='ok')]
        obligations = [dict(obligation=owner, what='Sign off', owner='Owner', trigger='Before release'),
                       dict(obligation=team, what='Prepare notes', owner='Coordinator', trigger='After merge')]
        rows = script['waiting_rows'](questions, tasks, obligations, ui)
        self.assertEqual([name for name, _ in rows], ['Open questions', 'Tasks waiting or blocked', 'Open obligations'])
        self.assertEqual([ident for _, items in rows for ident, _, _ in items], [question, bare, task_id(2), task_id(3), owner])
        self.assertEqual(script['open_items'](rows, {}, ui), [
            ('Which route', ['Determines: the release path', 'Recommendation: The short one', 'Cost: One day']), ('Untitled', []),
            ('Plain cell', ['Blocked · needs the sign-off']), ('Path cell', ['Waiting on owner · No reason recorded']), ('Sign off', ['Trigger: Before release'])])

    def test_work_of_the_team_never_waits_on_the_owner_and_the_rows_read_in_spanish(self):
        script = load_script('plan_view_waiting_none')
        ui = script['UI']
        team = [dict(obligation='O-%02d' % 2, what='Prepare notes', owner='Coordinator', trigger='After merge')]
        self.assertEqual(script['waiting_rows']([], [], team, ui['en']), [])
        tasks = [dict(id=task_id(3), title='Path cell', status='Waiting on owner', reason='')]
        mine = dict(obligation='O-%02d' % 3, what='Firmar', owner='la responsable', trigger='Ya')
        self.assertEqual(script['open_items'](script['waiting_rows']([], tasks, team + [mine], ui['es']), {}, ui['es']), [
            ('Path cell', ['%s · Sin motivo registrado' % ui['es']['states']['Waiting on owner']]), ('Firmar', ['Disparador: Ya'])])

    def test_requirement_rows_and_lite_fields_read_with_every_column(self):
        parse_requirements = load_script('plan_view_requirements')['parse_requirements']
        first, second, third, fourth, fifth = (req_id(n) for n in (5, 6, 7, 8, 9))
        plan = ('# Plan\n\n| Criterion | Required behavior | Check |\n|---|---|---|\n| %s |\n| %s | six text |\n| `%s` | seven text | seven check |\n\n'
                '- Goal: a goal that names no requirement\n- Purpose (what ships): %s eight text. %s nine text\n'
                '- Cases -> checks: %s eight check; %s nine check\n' % (first, second, third, fourth, fifth, fourth, fifth))
        found, fields = parse_requirements(plan)
        self.assertEqual(found, {first: ('', ''), second: ('six text', ''), third: ('seven text', 'seven check'),
                                 fourth: ('eight text', 'eight check'), fifth: ('nine text', 'nine check')})
        self.assertEqual(fields['goal'], 'a goal that names no requirement')

    def test_a_board_with_bytes_that_are_not_text_reads_leniently_for_the_page_and_strictly_for_the_build(self):
        script = load_script('plan_view_board')
        read_board = script['read_board']
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / 'ws'
            write_workspace(ws, workspace_files())
            (ws / 'task-board.md').write_bytes((ws / 'task-board.md').read_bytes().replace(b'Third', b'Thi\xffrd'))
            text, states, rows = read_board(ws, [], lenient=True)
            self.assertIn('Thi\ufffdrd', text)
            self.assertEqual([row['id'] for row in rows], [task_id(1), task_id(2), task_id(3)])
            with self.assertRaises(UnicodeDecodeError):
                read_board(ws, [], lenient=False)
            (ws / 'view' / 'summary.json').write_text(json.dumps({'now': 'Three tasks are in progress.'}), encoding='utf-8')
            self.assertEqual(script['prose_count_notes'](ws), [
                'note: the curated summary field now says "Three tasks are in progress", but the board has 1 In progress'])

    def test_unknown_key_notes_read_the_files_the_loaders_read(self):
        notes = load_script('plan_view_keys')['summary_key_notes']
        with tempfile.TemporaryDirectory() as tmp:
            write_workspace(Path(tmp) / 'top', {'summary.json': json.dumps({'mood': 1}),
                                                'export-summary.json': json.dumps({'extra': 1, 'progress': {'tone': 1}})})
            self.assertEqual(notes(Path(tmp) / 'top'), ['note: the curated summary ignores the unknown key mood',
                                                        'note: the executive summary ignores the unknown key extra',
                                                        'note: the executive summary ignores the unknown key progress.tone'])
            write_workspace(Path(tmp) / 'both', {'view/summary.json': json.dumps({'seen': 1}), 'summary.json': json.dumps({'hidden': 1}),
                                                 'view/export-summary.json': json.dumps({'authority': {'by': 1}}),
                                                 'export-summary.json': json.dumps({'hidden': 1})})
            self.assertEqual(notes(Path(tmp) / 'both'), ['note: the curated summary ignores the unknown key seen',
                                                         'note: the executive summary ignores the unknown key authority.by'])

    def test_export_prose_notes_read_the_summary_file_the_loader_reads_and_list_their_notes_in_order(self):
        notes = load_script('plan_view_notes')['export_prose_notes']
        said = {'purpose': 'Covers %s.' % task_id(1), 'mood': 'calm', 'progress': {'meaning': 'Three tasks are in progress.'}}
        expected = ['note: the executive summary field purpose contains a Tackle id: %s' % task_id(1),
                    'note: the executive summary ignores the unknown key mood',
                    'note: the executive summary field progress.meaning says "Three tasks are in progress", but the board has 1 In progress']
        files = workspace_files()
        files.pop('view/export-summary.json')
        with tempfile.TemporaryDirectory() as tmp:
            write_workspace(Path(tmp) / 'view', dict(files, **{'view/export-summary.json': json.dumps(said)}))
            write_workspace(Path(tmp) / 'top', dict(files, **{'export-summary.json': json.dumps(said)}))
            write_workspace(Path(tmp) / 'both', dict(files, **{'view/export-summary.json': json.dumps(said),
                                                               'export-summary.json': json.dumps({'purpose': 'Covers %s.' % task_id(2)})}))
            write_workspace(Path(tmp) / 'list', dict(files, **{'export-summary.json': json.dumps(['Covers %s.' % task_id(1)])}))
            for case in ('view', 'top', 'both'):
                self.assertEqual(notes(Path(tmp) / case), expected, case)
            self.assertEqual(notes(Path(tmp) / 'list'), [])

    def test_every_status_prose_field_is_compared_with_the_board(self):
        prose_count_notes = load_script('plan_view_counts')['prose_count_notes']
        files = workspace_files()
        files['view/summary.json'] = json.dumps({'now': 'Three tasks are in progress.', 'next': ['Two tasks are complete.'],
                                                 'you': ['Five tasks are draft.']})
        files['view/export-summary.json'] = json.dumps({'progress': {
            'meaning': 'Four tasks are blocked.', 'current_dependency': 'Two tasks are in progress.', 'evidence': 'Three tasks are complete.',
            'achievements': [{'title': 'Done', 'text': 'Two tasks are in progress.'}],
            'open_work': [{'title': 'Left', 'text': 'Three tasks are draft.'}],
            'next': ['Zero tasks are blocked.', 'One task is complete.']}})
        said = lambda who, field, claim, count, state: 'note: %s field %s says "%s", but the board has %d %s' % (who, field, claim, count, state)
        curated, executive = 'the curated summary', 'the executive summary'
        with tempfile.TemporaryDirectory() as tmp:
            write_workspace(Path(tmp) / 'full', files)
            write_workspace(Path(tmp) / 'empty', dict(files, **{
                'task-board.md': '# Task board\n\nStates: Draft.\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n'}))
            self.assertEqual(prose_count_notes(Path(tmp) / 'full'), [
                said(curated, 'now', 'Three tasks are in progress', 1, 'In progress'),
                said(curated, 'next[0]', 'Two tasks are complete', 1, 'Complete'),
                said(curated, 'you[0]', 'Five tasks are draft', 1, 'Draft'),
                said(executive, 'progress.meaning', 'Four tasks are blocked', 0, 'Blocked'),
                said(executive, 'progress.current_dependency', 'Two tasks are in progress', 1, 'In progress'),
                said(executive, 'progress.evidence', 'Three tasks are complete', 1, 'Complete'),
                said(executive, 'progress.achievements[0]', 'Two tasks are in progress', 1, 'In progress'),
                said(executive, 'progress.open_work[0]', 'Three tasks are draft', 1, 'Draft')])
            self.assertEqual(prose_count_notes(Path(tmp) / 'empty'), [])

    def test_the_executive_summary_loader_takes_its_file_and_schema_as_written(self):
        load = load_script('plan_view_schema')['load_export_summary']

        def loaded(files):
            with tempfile.TemporaryDirectory() as tmp:
                write_workspace(Path(tmp), files)
                return load(Path(tmp))
        self.assertEqual(loaded({'export-summary.json': json.dumps({'title': 'Top'})})['title'], 'Top')
        self.assertEqual(loaded({'view/export-summary.json': json.dumps({'title': 'View'}),
                                 'export-summary.json': json.dumps({'title': 'Top'})})['title'], 'View')
        self.assertEqual(loaded({'export-summary.json': json.dumps({'schema': 'executive-presentation/1', 'title': 'Typed'})})['title'], 'Typed')
        for schema in ('other/1', 5, ['executive-presentation']):
            self.assertIsNone(loaded({'export-summary.json': json.dumps({'schema': schema, 'title': 'Typed'})}), schema)
        self.assertIsNone(loaded({'export-summary.json': '[]'}))
        self.assertIsNone(loaded({'export-summary.json': '{'}))
        self.assertIsNone(loaded({}))

    def test_a_state_that_extends_another_with_punctuation_is_read_whole(self):
        prose_count_notes = load_script('plan_view_longest_state')['prose_count_notes']
        files = workspace_files()
        files['task-board.md'] = files['task-board.md'].replace(
            'States: %s.' % STATES, 'States: %s, Blocked: owner.' % STATES).replace('| Draft | v |', '| Blocked: owner | v |')
        with tempfile.TemporaryDirectory() as tmp:
            for claim, expected in (('One task is blocked: owner.', []),
                                    ('Two tasks are blocked: owner.', ['note: the curated summary field now says "Two tasks are blocked: owner", '
                                                                       'but the board has 1 Blocked: owner'])):
                files['view/summary.json'] = json.dumps({'now': claim})
                write_workspace(Path(tmp) / 'ws', files)
                self.assertEqual(prose_count_notes(Path(tmp) / 'ws'), expected, claim)


MAP_NAMES = ('intake', 'store', 'view', 'lint', 'records', 'binding', 'route', 'ledger', 'registry', 'retro')


def label_map(count=14):
    """A base map of ten components and its delta: one added component that count more entries touch, a second added
    component that a later entry renames, and a base component that one entry changes."""
    base = {'schema': 'tackle-map/1', 'project': 'Demo', 'summary': 'Ten components.', 'verified_at': {'revision': 'v1.0.0'},
            'groups': [{'id': 'core', 'title': 'Core'}, {'id': 'tools', 'title': 'Tools'}],
            'components': [dict(id=name, group='core' if index < 5 else 'tools', title=name.capitalize(), text='What %s does.' % name,
                                sources=[]) for index, name in enumerate(MAP_NAMES)],
            'relations': [['intake', 'store', 'calls']]}
    many = [task_id(n) for n in range(20, 20 + count)]
    changes = [dict(op='add', id='adapters', group='tools', title='Assistant adapters', text='Thin adapters for every assistant.',
                    task=task_id(11), state='planned', relations=[['adapters', 'binding', 'uses']])]
    changes += [dict(op='change', id='adapters', title='Assistant adapters', text='Adapter %d.' % n, task=task, state='planned')
                for n, task in enumerate(many)]
    changes += [dict(op='add', id='checks', group='tools', title='Change verification', text='Tests changes.', task=task_id(12), state='planned'),
                dict(op='change', id='checks', title='Mutation checks', text='Runs screens in parallel.', task=task_id(13), state='done'),
                dict(op='change', id='view', text='Shows the plan as it is.', task=task_id(14), state='done')]
    return base, dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1.0.0', changes=changes), many


def map_page(tmp, base, delta, files=None, scope='all'):
    """Build a workspace with the map delta against the base map; return the build result and the page."""
    root = Path(tmp) / 'root'
    workspace = root / 'docs/plans/demo'
    files = dict(files or small_files('# Plan — Map\n\nThe plan changes the map.\n', plain_rows()))
    files['map-delta.json'] = json.dumps(delta)
    write_workspace(workspace, files)
    (root / 'base.json').write_text(json.dumps(base), encoding='utf-8')
    out = Path(tmp) / 'map.html'
    result = run_view(tmp, workspace, out, ('--map', str(root / 'base.json'), '--map-scope', scope))
    return result, (out.read_text(encoding='utf-8') if out.exists() else '')


class PlanViewMapAndLabelTests(unittest.TestCase):
    def test_a_component_that_many_tasks_touch_lists_each_task_that_this_page_shows_once(self):
        base, delta, many = label_map()
        rows = [(int(task[2:]), 'Work %s' % task[2:], [], 'Draft') for task in [task_id(11)] + many[:3]]
        with tempfile.TemporaryDirectory() as tmp:
            result, page = map_page(tmp, base, delta, scale_files(rows))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(island_of(page)['architecture']['components']['adapters']['tasks'],
                         [['Work %02d' % n, '#task-%s' % task_id(n)] for n in (11, 20, 21, 22)])

    def test_a_component_that_several_entries_touch_keeps_its_first_title_and_description(self):
        base, delta, many = label_map()
        with tempfile.TemporaryDirectory() as tmp:
            result, page = map_page(tmp, base, delta)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        parts = island_of(page)['architecture']['components']
        said = lambda ident: (parts[ident]['title'], parts[ident]['before'], parts[ident]['after'])
        self.assertEqual(said('adapters'), ('Assistant adapters', '', 'Thin adapters for every assistant.'))
        self.assertEqual(said('view'), ('View', 'What view does.', 'Shows the plan as it is.'))
        self.assertEqual(parts['checks']['title'], 'Change verification')
        self.assertNotIn('Mutation checks', page)
        self.assertEqual([line for line in result.stderr.splitlines() if line.startswith('note: the map delta')], [
            'note: the map delta gives component checks different titles, and the page shows the first: '
            '"Change verification" (%s), "Mutation checks" (%s)' % (task_id(12), task_id(13))])

    def test_a_question_range_heading_is_one_question_and_a_heading_without_state_is_noted(self):
        q = lambda n: 'Q-%02d' % n
        questions = ('# Questions\n\n## %s to %s · Owner decisions · open\n\n**Determines**: the release path\n\n'
                     '## %s · Spend cap\n\n## %s · Answered · ✅ answered\n\n## %s a %s · Decisiones · abierta\n\n'
                     '## %s–%s · Dashed range · open\n' % (q(5), q(10), q(11), q(12), q(13), q(14), q(15), q(16)))
        files = small_files('# Plan — Questions\n\nThe plan asks questions.\n', plain_rows())
        files['questions.md'] = questions
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, files, 'questions')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(waiting_items(waiting_part(page)), [
            ('Owner decisions', ['Determines: the release path']), ('Spend cap', []), ('Decisiones', []), ('Dashed range', [])])
        self.assertEqual([line for line in result.stderr.splitlines() if 'questions.md' in line],
                         ['note: questions.md heading %s has no state, so it counts as open' % q(11)])

    def test_the_export_labels_the_planning_method_and_task_cards_show_no_brief_path(self):
        for plan, label in (('# Plan — Labels\n\nThe plan names its method.\n', 'Planned with'), (SPANISH_PLAN, 'Planificado con')):
            files = small_files(plan, plain_rows())
            files['AGENTS.md'] = '# AGENTS\n\n**Methodology: Tackle 9.1.0**\n'
            with tempfile.TemporaryDirectory() as tmp:
                result, page = page_of(tmp, files, 'labels')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(page.count('<dt>%s</dt><dd>Tackle 9.1.0</dd>' % label), 3)
            cards = re.findall(r'<article class="task .*?</article>', page, re.S)
            self.assertEqual(len(cards), 2)
            self.assertEqual([card for card in cards if 'tasks/' in card], [])
            self.assertIn('<code>tasks/%s.md</code>' % task_id(1), re.search(r'<details class="technical-fold">.*</details>', page, re.S).group(0))

    def test_decision_headings_give_their_title_state_and_date_in_every_recorded_form(self):
        parse = load_script('plan_view_decisions')['parse_decisions']
        d = lambda n: 'D-%02d' % n
        day = '2026-10-01'
        moment = day + 'T' + '10:00Z'
        forms = [('Door · active · ' + day, 'Door', 'active', day), ('Door · active · %s, session 4' % day, 'Door', 'active', day + ', session 4'), ('Door · active · ' + moment, 'Door', 'active', moment),
                 ('Door · ' + day, 'Door', '', day), (day + ' · Door · and lock', 'Door · and lock', '', day), ('Door · and lock', 'Door · and lock', '', ''), ('Door · and lock · active · ' + day, 'Door · and lock', 'active', day),
                 ('Door · ' + day + ' and later', 'Door · ' + day + ' and later', '', '')]
        found = parse(''.join('## %s · %s\n\nBody %d.\n\n' % (d(n), form[0], n) for n, form in enumerate(forms, 1)))
        self.assertEqual([(item['title'], item['state'], item['date']) for item in found], [form[1:] for form in forms])
        self.assertEqual([(item['id'], item['body']) for item in found], [(d(n), 'Body %d.' % n) for n in range(1, len(forms) + 1)])

    def test_open_questions_read_every_heading_form_and_their_determines_field(self):
        open_questions = load_script('plan_view_questions')['open_questions']
        q = lambda n: 'Q-%02d' % n
        text = ('# Questions\n\n'
                '## %s · Route · and scope · open\n**Determines**: the release\npath and its date\n**Owner**: someone\n\n'
                '## %s Spend cap · waiting\nA prose line right under the heading.\n**Determines**: the cap\n<!-- note -->\nlater prose\n\n'
                '## %s · Pending · open\n\n## Notes\n\n**Determines**: not a question field\n\n'
                '## %s · Closed · \U0001F7E2 done\n**Determines**: nothing\n\n'
                '## %s · ✅\n\n'
                '## %s · Last · open\n**Determines**: first line\n### Sub heading\nafter\n' % (q(1), q(2), q(6), q(3), q(4), q(5)))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            found = open_questions(text)
        absent = dict(recommendation='', cost='')
        self.assertEqual(found, [dict(id=q(1), title='Route · and scope', state='open', determines='the release path and its date', **absent),
                                 dict(id=q(2), title='Spend cap', state='waiting', determines='the cap', **absent),
                                 dict(id=q(6), title='Pending', state='open', determines='', **absent),
                                 dict(id=q(4), title='✅', state='', determines='', **absent),
                                 dict(id=q(5), title='Last', state='open', determines='first line', **absent)])
        self.assertEqual(err.getvalue(), 'note: questions.md heading %s has no state, so it counts as open\n' % q(4))

    def test_the_map_model_tells_what_each_part_was_what_it_becomes_and_whether_the_work_is_done(self):
        script = load_script('plan_view_map_model')
        spec = importlib.util.spec_from_file_location('plan_view_arch_map', MAP_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        comp = lambda ident, group, title, sources: dict(id=ident, group=group, title=title, text='What %s does.' % ident, sources=sources)
        base = {'schema': 'tackle-map/1', 'project': 'Demo', 'summary': 'Four parts.', 'verified_at': {'revision': 'v2'},
                'groups': [{'id': 'core', 'title': 'Core'}, {'id': 'tools', 'title': 'Tools'}],
                'components': [comp('intake', 'core', 'Intake', ['src/a.py']), comp('store', 'core', 'Store', []),
                               comp('report', 'tools', 'Report', ['tools/gone.py']), comp('lint', 'tools', 'Lint', [])],
                'relations': [['intake', 'store', 'calls'], ['report', 'intake'], ['report', 'lint', 'gates']]}
        changes = [dict(op='change', id='store', text='Keeps more.', task=task_id(1), state='planned'),
                   dict(op='add', id='viewer', group='tools', title='Viewer', text='Shows.', task=task_id(2), state='done', relations=[['viewer', 'store', 'reads']])]
        words = dict(components={'store': dict(title='Almacén', after='Guarda más.')}, areas={'core': 'Núcleo'}, relations={'calls': 'llama a'})
        plain = dict(components={}, areas={}, relations={})

        def model(statuses, scope='all', said=plain, changes=changes, want='v1'):
            with tempfile.TemporaryDirectory() as tmp:
                write_workspace(tmp, {'src/a.py': 'x\n'})
                return script['map_model'](vars(module), base, dict(schema='tackle-map-delta/1', plan='Demo', base_revision=want, changes=changes), scope, statuses, said,
                                           {task_id(1): ('First', '#task-1')}, Path(tmp), script['plan_page'].UI['en'])
        states = lambda found: {ident: part['state'] for ident, part in found['components'].items()}
        found = model({task_id(1): 'Draft', task_id(2): 'Complete'})
        self.assertEqual(states(found), dict(intake='same', store='wait', report='same', lint='same', viewer='new'))
        self.assertEqual(states(model({task_id(1): 'Complete', task_id(2): 'Draft'})), dict(intake='same', store='change', report='same', lint='same', viewer='wait'))
        self.assertEqual([states(model({}))[ident] for ident in ('viewer', 'store')], ['new', 'wait'], 'without a board row the map says whether it is done')
        joined = [dict(op='change', id='store', text='Keeps more.', task=task_id(1), state='planned', relations=[['store', 'lint', 'feeds']]),
                  dict(op='change', id='store', task=task_id(2), state='planned', title='Store'), dict(op='add', id='viewer', group='tools', title='Viewer', text='Shows.', task=task_id(2), state='planned'),
                  dict(op='change', id='viewer', text='Shows all.', task=task_id(1), state='planned')]
        half = model({task_id(1): 'Draft', task_id(2): 'Complete'}, changes=joined)
        self.assertEqual({ident: (part['state'], part['after']) for ident, part in half['components'].items() if part['state'] != 'same'},
                         dict(store=('partly', 'What store does.'), viewer=('partly', 'Shows.')), 'work left is said, and its text never reads as done')
        self.assertEqual(half['relations'][-1], ('store', 'lint', 'feeds', True, True), 'a new connection between old parts waits for its own task')
        self.assertEqual(model({task_id(1): 'Complete', task_id(2): 'Draft'}, changes=joined)['relations'][-1], ('store', 'lint', 'feeds', True, False))
        store = found['components']['store']
        self.assertEqual((store['before'], store['after'], store['added'], store['tasks']), ('What store does.', 'Keeps more.', False, [('First', '#task-1')]))
        self.assertEqual((found['components']['viewer']['before'], found['components']['viewer']['added'], found['components']['viewer']['tasks']), ('', True, []))
        self.assertEqual([ident for ident, part in found['components'].items() if part['stale']], ['report'])
        self.assertEqual(found['relations'], [('intake', 'store', 'calls', False, False), ('report', 'intake', '', False, False), ('report', 'lint', 'gates', False, False), ('viewer', 'store', 'reads', True, False)])
        self.assertEqual((found['whole'], found['mismatch']), (True, script['plan_page'].UI['en']['c_mismatch'].format(have='v2', want='v1')))
        said = model({}, said=words)
        self.assertEqual((said['areas'][0], said['relations'][0][2], said['components']['store']['title'], said['components']['store']['after']), (('core', 'Núcleo'), 'llama a', 'Almacén', 'Guarda más.'))
        narrow = model({}, scope='changed', want='v2')
        self.assertEqual((sorted(narrow['components']), narrow['whole'], narrow['mismatch']), (['intake', 'store', 'viewer'], False, ''))
        self.assertEqual([one[:2] for one in narrow['relations']], [('intake', 'store'), ('viewer', 'store')], 'a connection to a hidden part goes with it')


def scale_files(rows):
    """A workspace of board rows (task number, title, dependency numbers, state), each task with its brief."""
    board = BOARD_HEAD + ''.join('| %s | %s | `tasks/%s.md` | %s | %s | v |\n' % (
        task_id(n), title, task_id(n), ', '.join(task_id(d) for d in deps) or 'none', state) for n, title, deps, state in rows)
    files = {'plan.md': '# Plan — Scale\n\nThe plan has many tasks.\n', 'task-board.md': board,
             'view/summary.json': '{}', 'view/export-summary.json': '{}'}
    files.update({'tasks/%s.md' % task_id(n): '# Task\n\n- **Traces to**: %s\n' % req_id(1) for n, _, _, _ in rows})
    return files


def scale_page(files, case):
    with tempfile.TemporaryDirectory() as tmp:
        return page_of(tmp, files, case)


def esc_text(text):
    """Text as the page escapes it."""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#x27;')


class PlanViewGraphScaleTests(unittest.TestCase):
    def test_every_dependency_stays_listed_on_the_page(self):
        deps = {6: [1, 2, 3, 4, 5]}
        rows = [(n, 'Step %d' % n, deps.get(n, []), 'Draft') for n in range(1, 7)]
        result, page = scale_page(scale_files(rows), 'no-script')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(cards(page)[task_id(6)]['needed'], [('Step %d' % n, '#task-' + task_id(n)) for n in range(1, 6)])
        self.assertEqual(cards(page)[task_id(3)]['led'], [('Step 6', '#task-' + task_id(6))])


if __name__ == '__main__':
    unittest.main()
