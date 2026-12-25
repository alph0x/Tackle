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

REPO = Path(__file__).resolve().parents[4]
SCRIPTS = REPO / 'skills/tackle/scripts'
SCRIPT = SCRIPTS / 'plan_view.py'
MAP_SCRIPT = SCRIPTS / 'architecture_map.py'
TIMELINE_SCRIPT = SCRIPTS / 'plan_timeline.py'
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
    """Write the plan-view script, or a variant of its source, to path, with the two scripts it imports beside it."""
    path = Path(path)
    path.write_text(script_source() if source is None else source, encoding='utf-8')
    for script in (MAP_SCRIPT, TIMELINE_SCRIPT):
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
            self.assertEqual(data['schema'], 'tackle-plan-view/1')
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
            for task, up, down in ((first_task, '', '%s %s' % (second_task, third_task)), (second_task, first_task, third_task), (third_task, '%s %s' % (first_task, second_task), '')):
                node = re.search(r'<[a-z]+\b[^>]*\bid="task-%s"[^>]*>' % task, static).group(0)
                self.assertIn('data-upstream="%s"' % up, node)
                self.assertIn('data-downstream="%s"' % down, node)
                self.assertEqual('data-live="true"' in node, task == second_task)
            for status in ('Complete', 'In progress', 'Draft'):
                self.assertIn('data-filter="%s"' % status, static)
            for needle in ('<details', decision_id(1), decision_id(2), 'newest-marker', 'id="working-now"',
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
    def test_a_stage_sentence_and_translated_board_states_follow_the_plan_language(self):
        rows = ['| %s | a | `tasks/%s.md` | none | In progress | v |\n' % (task_id(1), task_id(1)),
                '| %s | b | `tasks/%s.md` | %s | Complete | v |\n' % (task_id(2), task_id(2), task_id(1))]
        english = '# Plan — Migration\n\nThe plan describes the steps of the migration. Each task has a check.\n'
        with tempfile.TemporaryDirectory() as tmp:
            result, page = page_of(tmp, small_files(SPANISH_PLAN, rows), 'es-states')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('Una etapa es una columna del grafo, no un orden de trabajo.', page)
            text = visible_text(page)
            self.assertNotIn('In progress', text)
            self.assertNotIn('Complete ', text)
            self.assertIn('En curso', text)
            self.assertIn('Completa', text)
            self.assertIn('data-filter="In progress"', page)
            self.assertIn('data-status="Complete"', page)
            result, page = page_of(tmp, small_files(english, rows), 'en-states')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('A stage is a column of the graph, not an order of work.', page)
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
            self.assertEqual(len(re.findall(r'<g class="node ', page)), count)
            self.assertLess(elapsed, 8, 'the layout took %.1f seconds' % elapsed)


def island_of(page):
    return json.loads(re.search(r'<script type="application/json" id="plan-view-data">(.*?)</script>', page, re.S).group(1))


def waiting_part(page):
    return re.search(r'<section class="sec waiting" id="waiting">.*?</section>', page, re.S).group(0)


def waiting_items(section):
    """The (head, text) items of each block of a waiting section, by block heading."""
    return {heading: re.findall(r'<li><b>(.*?)</b>(?:<span>(.*?)</span>)?</li>', body)
            for heading, body in re.findall(r'<h3>(.*?)</h3><ul class="status-list">(.*?)</ul>', section)}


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
        self.assertIn('<dd>3 / 4</dd>', page)
        self.assertIn('>four<', page)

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
        self.assertIn('Blocked · The check waits for the faster tool.</span>', section)
        self.assertIn('Waiting on owner · The cap waits for the owner.</span>', section)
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
        self.assertIn('Blocked · No reason recorded</span>', section)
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
        blocks = re.findall(r'<div class="status-block is-open"><h3>(.*?)</h3>(.*?)</ul></div>', waiting_part(page), re.S)
        holders = {heading: body for heading, body in blocks}
        for ident in ('O-01', 'O-04', 'O-05', 'O-06', 'O-07'):
            self.assertIn(ident, holders['Open obligations'])
            self.assertNotIn(ident, holders['Waiting on the team'])
        for ident in ('O-02', 'O-03'):
            self.assertIn(ident, holders['Waiting on the team'])
            self.assertNotIn(ident, holders['Open obligations'])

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

    def test_the_waiting_section_prints_every_field_of_its_questions_tasks_and_obligations(self):
        script = load_script('plan_view_waiting')
        section, ui = script['waiting_section'], script['UI']['en']
        question, bare, owner, team = 'Q-%02d' % 1, 'Q-%02d' % 2, 'O-%02d' % 1, 'O-%02d' % 2
        questions = [dict(id=question, title='Which route', determines='the release path'), dict(id=bare, title='', determines='')]
        tasks = [dict(id=task_id(2), title='Plain cell', status='Blocked', verification='  needs the sign-off  '),
                 dict(id=task_id(3), title='Path cell', status='Waiting on owner', verification='see reports/x-report.md'),
                 dict(id=task_id(4), title='Own reason', status='Blocked', verification='reports/y.md', reason='Held for the owner.'),
                 dict(id=task_id(5), title='Empty reason', status='Blocked', verification='plain', reason=''),
                 dict(id=task_id(6), title='Finished', status='Complete', verification='ok')]
        obligations = [dict(obligation=owner, what='Sign off', owner='Owner', trigger='Before release'),
                       dict(obligation=team, what='Prepare notes', owner='Coordinator', trigger='After merge')]
        absent = 'no recommendation recorded</span><span>no cost recorded'
        self.assertEqual(waiting_items(section(questions, tasks, obligations, ui)), {
            'Open questions': [('%s · Which route' % question, 'Determines: the release path</span><span>' + absent), (bare, absent)],
            'Tasks waiting or blocked': [('%s · Plain cell' % task_id(2), 'Blocked · needs the sign-off'),
                                         ('%s · Path cell' % task_id(3), 'Waiting on owner · No reason recorded'),
                                         ('%s · Own reason' % task_id(4), 'Blocked · Held for the owner.'),
                                         ('%s · Empty reason' % task_id(5), 'Blocked · No reason recorded')],
            'Open obligations': [('%s · Sign off' % owner, 'Owner: Owner · Trigger: Before release')],
            'Waiting on the team': [('%s · Prepare notes' % team, 'Owner: Coordinator · Trigger: After merge')]})

    def test_the_waiting_section_says_nothing_waits_when_only_the_team_has_work_and_reads_in_spanish(self):
        script = load_script('plan_view_waiting_none')
        section, ui = script['waiting_section'], script['UI']
        team = [dict(obligation='O-%02d' % 2, what='Prepare notes', owner='Coordinator', trigger='After merge')]
        self.assertEqual(waiting_items(section([], [], [], ui['en'])), {})
        self.assertIn('Nothing waits on you.', section([], [], [], ui['en']))
        only_team = section([], [], team, ui['en'])
        self.assertIn('Nothing waits on you.', only_team)
        self.assertEqual(waiting_items(only_team), {'Waiting on the team': [('O-%02d · Prepare notes' % 2, 'Owner: Coordinator · Trigger: After merge')]})
        tasks = [dict(id=task_id(3), title='Path cell', status='Waiting on owner', verification='see reports/x-report.md')]
        spanish = waiting_items(section([], tasks, team + [dict(obligation='O-%02d' % 3, what='Firmar', owner='la responsable', trigger='Ya')], ui['es']))
        self.assertEqual(spanish, {
            'Tareas en espera o bloqueadas': [('%s · Path cell' % task_id(3), '%s · Sin motivo registrado' % ui['es']['states']['Waiting on owner'])],
            'Obligaciones abiertas': [('O-%02d · Firmar' % 3, 'Responsable: la responsable · Disparador: Ya')],
            'Esperando al equipo': [('O-%02d · Prepare notes' % 2, 'Responsable: Coordinator · Disparador: After merge')]})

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


def after_card(page, cid):
    found = re.search(r'<article class="acard" data-pic="after" data-cid="%s".*?</article>' % re.escape(cid), page, re.S)
    return found.group(0) if found else ''


def refs(ids):
    return ', '.join('<span class="tid">%s</span>' % ident for ident in ids)


class PlanViewMapAndLabelTests(unittest.TestCase):
    def test_many_task_ids_on_one_component_are_separate_ids_under_its_title(self):
        base, delta, many = label_map()
        with tempfile.TemporaryDirectory() as tmp:
            result, page = map_page(tmp, base, delta)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        ids = sorted([task_id(11)] + many)
        self.assertEqual(len(ids), 15)
        self.assertIn('<li><span class="abadge add">New</span><span class="change-title">Assistant adapters</span>'
                      '<span class="change-tasks">%s</span></li>' % refs(ids), page)
        self.assertIn('<div class="abadges"><span class="abadge add">New</span><span class="abadge plain">%s</span>'
                      '<span class="abadge plain">Planned</span></div>' % refs(ids), after_card(page, 'adapters'))

    def test_the_map_summary_counts_affected_components_as_new_plus_changed(self):
        base, delta, _ = label_map()
        with tempfile.TemporaryDirectory() as tmp:
            result, page = map_page(tmp, base, delta)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        figures = re.findall(r'<div><dt>(.*?)</dt><dd>(\d+)</dd></div>', re.search(r'<dl class="arch-figures">(.*?)</dl>', page).group(1))
        self.assertEqual(figures, [('Components', '12'), ('Affected components', '3'), ('New', '2'), ('Changed', '1')])

    def test_a_component_that_several_entries_touch_keeps_its_first_description_and_lists_each_change(self):
        base, delta, many = label_map()
        with tempfile.TemporaryDirectory() as tmp:
            result, page = map_page(tmp, base, delta)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        role = '<p class="component-role"><span class="visually-hidden">Role in the project: </span>%s</p>'
        listed = lambda card: re.findall(r'<li><span class="tid">(.*?)</span> (.*?)</li>', (re.search(
            r'<ul class="component-changes" aria-label="Changes by task">(.*?)</ul>', card) or [None, ''])[1])
        adapters, checks, view = after_card(page, 'adapters'), after_card(page, 'checks'), after_card(page, 'view')
        self.assertIn('<h5>Assistant adapters</h5>', adapters)
        self.assertIn(role % 'Thin adapters for every assistant.', adapters)
        self.assertEqual(listed(adapters), [(task_id(11), 'Thin adapters for every assistant.')] +
                         [(task, 'Adapter %d.' % n) for n, task in enumerate(many)])
        self.assertIn('<h5>Change verification</h5>', checks)
        self.assertIn(role % 'Tests changes.', checks)
        self.assertEqual(listed(checks), [(task_id(12), 'Tests changes.'), (task_id(13), 'Runs screens in parallel.')])
        self.assertIn('<span class="change-title">Change verification</span>', page)
        self.assertNotIn('Mutation checks</', page)
        self.assertIn(role % 'Shows the plan as it is.', view)
        self.assertNotIn('component-changes', view)
        self.assertIn(role % 'What view does.', re.search(r'<article class="acard" data-pic="today" data-cid="view".*?</article>', page, re.S).group(0))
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
        absent = 'no recommendation recorded</span><span>no cost recorded'
        self.assertEqual(waiting_items(waiting_part(page))['Open questions'], [
            ('%s to %s · Owner decisions' % (q(5), q(10)), 'Determines: the release path</span><span>' + absent),
            ('%s · Spend cap' % q(11), absent),
            ('%s a %s · Decisiones' % (q(13), q(14)), absent), ('%s–%s · Dashed range' % (q(15), q(16)), absent)])
        self.assertEqual([line for line in result.stderr.splitlines() if 'questions.md' in line],
                         ['note: questions.md heading %s has no state, so it counts as open' % q(11)])

    def test_the_hero_and_export_label_the_planning_method_and_task_cards_show_no_brief_path(self):
        for plan, label in (('# Plan — Labels\n\nThe plan names its method.\n', 'Planned with'), (SPANISH_PLAN, 'Planificado con')):
            files = small_files(plan, plain_rows())
            files['AGENTS.md'] = '# AGENTS\n\n**Methodology: Tackle 9.1.0**\n'
            with tempfile.TemporaryDirectory() as tmp:
                result, page = page_of(tmp, files, 'labels')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('<p class="tb-method">%s Tackle 9.1.0</p>' % label, page)
            self.assertEqual(page.count('<dt>%s</dt><dd>Tackle 9.1.0</dd>' % label), 3)
            cards = re.findall(r'<article class="task .*?</article>', page, re.S)
            self.assertEqual(len(cards), 2)
            self.assertEqual([card for card in cards if 'tasks/' in card], [])
            self.assertIn('<code>tasks/%s.md</code>' % task_id(1), re.search(r'<details class="technical-details">.*</details>', page, re.S).group(0))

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

    def test_the_title_block_prints_each_count_and_cell_for_full_and_focused_plans(self):
        script = load_script('plan_view_title_block')
        title_block, ui = script['title_block'], script['UI']['en']
        rows = [(task_id(1), 'First <b>', 'Complete', 'done'), (task_id(2), 'Second', 'Parked', 'draft'),
                (task_id(3), 'Third', 'In progress', 'prog'), (task_id(4), 'Fourth', 'Complete', 'done'), (task_id(5), 'Fifth', 'Draft', 'draft')]
        tasks = [dict(id=i, title=t, status=s) for i, t, s, _ in rows]
        reqs = {req_id(1): ('one', 'check one'), req_id(2): ('two', '')}
        cover = {req_id(1): [task_id(1)], req_id(2): []}
        decisions, working, stamp = [{}, {}, {}], [{}], '2026-12-17 10:00'
        cells = ''.join('<a role="listitem" class="tb-cell s-%s" href="#task-%s" data-task="%s" title="%s · %s · %s" tabindex="-1">'
                        '<span class="visually-hidden">%s %s</span></a>' % (k, i, i, i, t.replace('<', '&lt;').replace('>', '&gt;'), s, i, s)
                        for i, t, s, k in rows)
        grid = lambda *pairs: '<dl class="tb-grid">%s</dl>' % ''.join('<div class="tb-cell-k"><dt>%s</dt><dd>%s</dd></div>' % pair for pair in pairs)
        self.assertEqual(title_block(tasks, reqs, cover, decisions, working, {}, False, stamp, 'Tackle 9.1.0', ui),
                         '<aside class="title-block" aria-label="Progress"><p class="tb-label">Progress</p>'
                         '<p class="tb-figure"><b>2</b><span class="tb-of">/5</span><span>tasks complete</span></p>'
                         '<div class="tb-strip" role="list" aria-label="One cell per task, in task order" style="--cells:5">%s</div>'
                         '<ul class="tb-states"><li><span class="glyph g-draft" aria-hidden="true"></span>Draft <b>1</b></li>'
                         '<li><span class="glyph g-prog" aria-hidden="true"></span>In progress <b>1</b></li>'
                         '<li><span class="glyph g-done" aria-hidden="true"></span>Complete <b>2</b></li>'
                         '<li><span class="glyph g-draft" aria-hidden="true"></span>Parked <b>1</b></li></ul>%s'
                         '<p class="tb-method">Planned with Tackle 9.1.0</p></aside>' % (
                             cells, grid(('Requirements with a task', '1 / 2'), ('Decisions', '3'), ('Open sessions', '1'), ('Built', stamp))))
        self.assertIn('style="--cells:1"', title_block([], {}, {}, [], [], {}, False, stamp, 'Tackle 9.1.0', ui))
        many = [dict(id=task_id(n), title='t', status='Draft') for n in range(1, 31)]
        self.assertIn('style="--cells:24"', title_block(many, {}, {}, [], [], {}, False, stamp, 'Tackle 9.1.0', ui))
        focused = '<aside class="title-block" aria-label="Progress"><p class="tb-label">Progress</p><p class="tb-figure"><b>2</b><span>Requirements</span></p>' \
                  '<p class="tb-note">This plan has no task board. It lists 2 requirements.</p>%s%s<p class="tb-method">n/a</p></aside>'
        focused_grid = grid(('Checks', '1'), ('Decisions', '3'), ('Open sessions', '1'), ('Built', stamp))
        self.assertEqual(title_block([], reqs, {}, decisions, working, {'state': 'Ready'}, True, stamp, 'n/a', ui),
                         focused % ('<p class="tb-state"><span class="tb-k">State</span> Ready</p>', focused_grid))
        self.assertEqual(title_block([], reqs, {}, decisions, working, {}, True, stamp, 'n/a', ui), focused % ('', focused_grid))

    def test_task_cards_print_their_state_links_purpose_and_traced_requirements(self):
        script = load_script('plan_view_task_list')
        task_list, ui = script['task_list'], script['UI']['en']
        first, second = task_id(1), task_id(2)
        tasks = [dict(id=first, status='Parked', deps=[], title='First', brief='tasks/%s.md' % first),
                 dict(id=second, status='Complete', deps=[first], title='Second <i>', brief='tasks/%s.md' % second)]
        cover = {req_id(1): [first], req_id(2): [first, second]}
        out = task_list(tasks, cover, {first: [second], second: []}, {second}, {'tasks': {first: 'Purpose one'}}, ui,
                        {'Parked': 1, 'Complete': 1}, ['Complete', 'Parked'])
        self.assertIn('<button type="button" class="chip" data-filter="all" aria-pressed="true">All <b>2</b></button>'
                      '<button type="button" class="chip" data-filter="Complete" aria-pressed="false"><span class="glyph g-done" aria-hidden="true"></span>Complete <b>1</b></button>'
                      '<button type="button" class="chip" data-filter="Parked" aria-pressed="false"><span class="glyph g-draft" aria-hidden="true"></span>Parked <b>1</b></button>', out)
        actions = ('<p class="task-actions"><button type="button" class="tool" data-trace="up">Trace what it needs</button>'
                   '<button type="button" class="tool" data-trace="down">Trace what it unblocks</button></p></div></article>')
        ref = lambda prefix, ident: '<a class="ref" href="#%s%s">%s</a>' % (prefix, ident, ident)
        self.assertIn(
            '<div class="tasks"><article class="task s-draft" id="task-{a}" data-status="Parked" data-upstream="" data-downstream="{b}">'
            '<button type="button" class="task-head" aria-expanded="false" aria-controls="detail-{a}"><span class="task-id">{a}</span>'
            '<span class="pill"><span class="glyph g-draft" aria-hidden="true"></span>Parked</span><span class="task-title">First</span>'
            '<span class="task-purpose">Purpose one</span><span class="task-links">Needs 0 · Unblocks 1</span></button>'
            '<div class="detail" id="detail-{a}"><dl class="task-facts"><div><dt>Needs</dt><dd><span class="none">nothing</span></dd></div>'
            '<div><dt>Unblocks</dt><dd>{rb}</dd></div><div><dt>Requirements</dt><dd>{need_a}{need_b}</dd></div></dl>{act}'
            '<article class="task s-done" id="task-{b}" data-status="Complete" data-upstream="{a}" data-downstream="" data-live="true">'
            '<button type="button" class="task-head" aria-expanded="false" aria-controls="detail-{b}"><span class="task-id">{b}</span>'
            '<span class="pill"><span class="glyph g-done" aria-hidden="true"></span>Complete</span> <span class="live">Open session</span>'
            '<span class="task-title">Second &lt;i&gt;</span><span class="task-links">Needs 1 · Unblocks 0</span></button>'
            '<div class="detail" id="detail-{b}"><dl class="task-facts"><div><dt>Needs</dt><dd>{ra}</dd></div>'
            '<div><dt>Unblocks</dt><dd><span class="none">nothing</span></dd></div><div><dt>Requirements</dt><dd>{need_b}</dd></div></dl>{act}</div>'.format(
                a=first, b=second, ra=ref('task-', first), rb=ref('task-', second), need_a=ref('requirement-', req_id(1)),
                need_b=ref('requirement-', req_id(2)), act=actions), out)

    def test_the_before_and_after_section_prints_both_pictures_with_their_notes_counts_and_relations(self):
        script = load_script('plan_view_arch_section')
        arch_section, ui = script['arch_section'], script['UI']['en']
        spec = importlib.util.spec_from_file_location('plan_view_arch_map', MAP_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        mapm = vars(module)
        comp = lambda ident, group, title, sources: dict(id=ident, group=group, title=title, text='What %s does.' % ident, sources=sources)
        base = {'schema': 'tackle-map/1', 'project': 'Demo <p>', 'summary': 'Four parts.', 'verified_at': {'revision': 'v2'},
                'groups': [{'id': 'core', 'title': 'Core'}, {'id': 'tools', 'title': 'Tools'}],
                'components': [comp('intake', 'core', 'Intake', ['src/a.py', 'src/b.py']), comp('store', 'core', 'Store', []),
                               comp('report', 'tools', 'Report', ['tools/r.py']), comp('lint', 'tools', 'Lint', [])],
                'relations': [['intake', 'store', 'calls'], ['report', 'intake', 'notifies'], ['report', 'lint', 'gates']]}
        changes = [dict(op='change', id='store', text='Keeps more.', task=task_id(1), state='planned'),
                   dict(op='add', id='viewer', group='tools', title='Viewer', text='Shows.', task=task_id(2), state='done',
                        relations=[['viewer', 'store', 'reads']])]
        delta = dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1', changes=changes)
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('src/a.py', 'src/b.py', 'tools/r.py'):
                (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / name).write_text('x\n', encoding='utf-8')
            page, island = arch_section(mapm, base, delta, 'all', Path(tmp), ui)
            narrow, narrow_island = arch_section(mapm, base, delta, 'changed', Path(tmp), ui)
            still, _ = arch_section(mapm, base, dict(schema='tackle-map-delta/1', changes=[]), 'all', Path(tmp), ui)
        picture = lambda html_text, pic: re.search(r'<div class="arch-pic" data-pic="%s">.*?(?=<div class="arch-pic" |<aside class="lens")' % pic, html_text, re.S).group(0)
        self.assertEqual(island, dict(today=['intake', 'lint', 'report', 'store'], after=['intake', 'lint', 'report', 'store', 'viewer'],
                                      changed=['store', 'viewer'], stale=[]))
        today, after = picture(page, 'today'), picture(page, 'after')
        self.assertIn('<div class="arch-pic-head"><h3>Today</h3><span>Recorded connections: 3.</span></div>', today)
        self.assertIn('<div class="arch-pic-head"><h3>After this plan</h3><span>Recorded connections: 4.</span></div>', after)
        self.assertNotIn(':::', re.search(r'<script type="text/plain" id="plan-view-mermaid-today">(.*?)</script>', today, re.S).group(1))
        after_text = re.search(r'<script type="text/plain" id="plan-view-mermaid-after">(.*?)</script>', after, re.S).group(1)
        self.assertIn('["Viewer"]:::added', after_text)
        self.assertIn('data-mermaid-copy="plan-view-mermaid-after"', after)
        self.assertIn('["Store"]:::changed', after_text)
        self.assertIn('<path class="aedge new" data-from="viewer" data-to="store"', after)
        self.assertNotIn('class="aedge new"', today)
        self.assertIn('<div class="apics segmented" role="radiogroup" aria-label="Which picture to show">', page)
        self.assertIn('<p class="anote">Showing: the whole project The map was verified at v2, and the delta expects v1.</p>', page)
        self.assertIn('<div class="arch-project"><h3>Demo &lt;p&gt;</h3><p>Four parts.</p></div>', page)
        self.assertIn('<ul><li><span class="abadge add">New</span><span class="change-title">Viewer</span><span class="change-tasks">%s</span></li>'
                      '<li><span class="abadge change">Changed</span><span class="change-title">Store</span><span class="change-tasks">%s</span></li></ul>'
                      % (refs([task_id(2)]), refs([task_id(1)])), page)
        self.assertIn('<dl class="arch-figures"><div><dt>Components</dt><dd>5</dd></div><div><dt>Affected components</dt><dd>2</dd></div>'
                      '<div><dt>New</dt><dd>1</dd></div><div><dt>Changed</dt><dd>1</dd></div></dl>', page)
        self.assertIn('<span class="agroup-index">01</span><h4>Core</h4><span>2 components</span>', today)
        self.assertIn('<span class="agroup-index">02</span><h4>Tools</h4><span>2 components</span>', today)
        self.assertIn('<span class="agroup-index">02</span><h4>Tools</h4><span>3 components</span>', after)
        intake, report, store = (re.search(r'<article class="acard" data-pic="today" data-cid="%s".*?</article>' % c, today, re.S).group(0)
                                 for c in ('intake', 'report', 'store'))
        after_store = re.search(r'<article class="acard" data-pic="after" data-cid="store".*?</article>', after, re.S).group(0)
        after_viewer = re.search(r'<article class="acard" data-pic="after" data-cid="viewer".*?</article>', after, re.S).group(0)
        self.assertIn('<p class="component-counts"><span>Incoming <b>1</b></span><span>Outgoing <b>1</b></span></p>', intake)
        self.assertIn('<p class="asrc"><b>Sources</b>: <code>src/a.py</code>, <code>src/b.py</code></p>', intake)
        self.assertIn('<p class="arel"><b>Uses</b>: notifies → Intake; gates → Lint</p>', report)
        self.assertNotIn('<b>Used by</b>', report)
        self.assertIn('<p class="arel"><b>Used by</b>: calls ← Intake</p><p class="asrc"><b>Sources</b>: –</p>', store)
        self.assertNotIn('<b>Uses</b>', store)
        self.assertIn('<p class="arel"><b>Used by</b>: calls ← Intake; reads ← Viewer</p>', after_store)
        self.assertIn('<div class="abadges"><span class="abadge change">Changed</span><span class="abadge plain">%s</span>'
                      '<span class="abadge plain">Planned</span></div><p class="component-role"><span class="visually-hidden">Role in the project: </span>'
                      'Keeps more.</p><p class="component-counts">' % refs([task_id(1)]), after_store)
        self.assertIn('<div class="abadges"><span class="abadge add">New</span><span class="abadge plain">%s</span>'
                      '<span class="abadge plain">Done</span></div>' % refs([task_id(2)]), after_viewer)
        self.assertEqual(narrow_island['after'], ['intake', 'store', 'viewer'])
        self.assertIn('<h3>Today</h3><span>Recorded connections: 1.</span>', narrow)
        self.assertIn('<h3>After this plan</h3><span>Recorded connections: 2.</span>', narrow)
        self.assertIn('<p class="anote">Showing: only what changes, with its neighbors The map was verified at v2, and the delta expects v1.</p>', narrow)
        self.assertIn('<p class="anote">Showing: the whole project This plan changes nothing in the map.</p>', still)
        self.assertNotIn('data-pic="after"', still)
        self.assertNotIn('class="apics', still)
        self.assertNotIn('class="arch-changes"', still)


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
    def test_the_critical_path_is_the_longest_unfinished_chain_and_is_marked_in_the_graph_stage_list_and_status(self):
        deps = {1: [], 2: [1], 3: [2], 4: [3], 5: [], 6: [5], 7: [6], 8: [4, 7], 9: [], 10: [9]}
        rows = [(n, 'Step %d' % n, deps[n], 'Complete' if n <= 3 else 'Draft') for n in range(1, 11)]
        result, page = scale_page(scale_files(rows), 'critical')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        chain = [task_id(n) for n in (5, 6, 7, 8)]
        self.assertIn('<div class="gscroll canvas" tabindex="-1" data-readable="0.91" data-critical="%s" ' % ' '.join(chain), page)
        self.assertEqual(re.findall(r'<a class="stage-task [^"]*" href="#task-(T-\d+)" data-task="T-\d+" data-critical="true">', page), chain)
        self.assertEqual(page.count('<span class="stage-task-crit">On the critical path</span>'), 4)
        self.assertIn('<p class="status-critical"><span class="status-k">Critical path</span>Next on the critical path: %s · Step 5. '
                      '4 unfinished tasks lead to the end: %s.</p>' % (task_id(5), ' → '.join(chain)), page)

    def test_a_fan_in_from_most_of_a_column_is_one_connector_and_a_small_one_keeps_its_arrows(self):
        deps = {6: [1, 2, 3, 4, 5], 10: [7, 8, 9]}
        rows = [(n, 'Step %d' % n, deps.get(n, []), 'Draft') for n in range(1, 11)]
        result, page = scale_page(scale_files(rows), 'fan-in')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        bundles = [dict(to=task_id(6), sources=[task_id(n) for n in range(1, 6)], rep=task_id(3))]
        self.assertIn(' data-bundles="%s" data-bundle-label="{count} tasks" ' % esc_text(json.dumps(bundles, separators=(',', ':'))), page)
        into = lambda n: re.findall(r'<path class="edge ([^"]*)" data-from="([^"]*)" data-to="%s"' % task_id(n), page)
        self.assertEqual(into(6), [('open', task_id(3))])
        self.assertEqual(into(10), [('open', task_id(n)) for n in (7, 8, 9)])

    def test_without_script_every_dependency_of_a_bundled_fan_in_stays_listed_on_the_page(self):
        deps = {6: [1, 2, 3, 4, 5]}
        rows = [(n, 'Step %d' % n, deps.get(n, []), 'Draft') for n in range(1, 7)]
        result, page = scale_page(scale_files(rows), 'no-script')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        sources = [task_id(n) for n in range(1, 6)]
        self.assertEqual(len(re.findall(r'<path class="edge [^"]*" data-from="[^"]*" data-to="%s"' % task_id(6), page)), 1)
        stage = re.search(r'<a class="stage-task [^"]*" href="#task-%s".*?</a>' % task_id(6), page, re.S).group(0)
        self.assertEqual(re.findall(r'<span class="nb">(T-\d+)</span>', stage), sources)
        card = re.search(r'<article class="task [^"]*" id="task-%s".*?</article>' % task_id(6), page, re.S).group(0)
        needs = re.search(r'<dt>Needs</dt><dd>(.*?)</dd>', card).group(1)
        self.assertEqual(re.findall(r'<a class="ref" href="#task-(T-\d+)">', needs), sources)
        self.assertIn('data-upstream="%s"' % ' '.join(sources), card)

    def test_a_large_plan_lists_its_stages_first_and_its_hero_strip_holds_no_tab_stop(self):
        rows = lambda count: [(n, 'Step %d' % n, [n - 1] if n > 1 else [], 'Draft') for n in range(1, count + 1)]
        result, page = scale_page(scale_files(rows(41)), 'large')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('<section class="sec flow" id="graph" data-large="true">', page)
        self.assertIn('<p class="flow-large">This plan has 41 tasks, so the stage list shows first. Open the diagram to see the arrows.</p>', page)
        self.assertRegex(page, r'<button type="button" class="tool flow-toggle" aria-expanded="false" data-show="[^"]*" data-hide="[^"]*">')
        self.assertIn('<div class="gscroll canvas" tabindex="-1" data-readable="0.91" data-critical="%s" ' % ' '.join(task_id(n) for n in range(1, 42)), page)
        cells = re.findall(r'<a role="listitem" class="tb-cell [^>]*>', page)
        self.assertEqual(len(cells), 41)
        self.assertTrue(all(cell.endswith(' tabindex="-1">') for cell in cells))
        _, small = scale_page(scale_files(rows(40)), 'small')
        self.assertIn('<section class="sec flow" id="graph">', small)
        self.assertRegex(small, r'<button type="button" class="tool flow-toggle" aria-expanded="false" data-show="[^"]*" data-hide="[^"]*" hidden>')


class PlanViewGraphUnitTests(unittest.TestCase):
    def test_bundles_and_the_critical_path_follow_their_rules_at_each_edge(self):
        script = load_script('plan_view_graph_units')
        fan_in, critical_path, choose_layout = script['fan_in'], script['critical_path'], script['choose_layout']
        names = [task_id(n) for n in range(1, 10)]
        columns = dict({name: 0 for name in names[:8]}, **{names[8]: 1})
        four = [(names[n], names[8]) for n in range(4)]
        self.assertEqual(fan_in(names, columns, four), ([four[2]], [dict(to=names[8], sources=names[:4], rep=names[2])]))
        self.assertEqual(fan_in(names, columns, four[:3]), (four[:3], []))
        many = dict(columns, extra=0)
        nine = names + ['extra']
        self.assertEqual(fan_in(nine, many, four), (four, []), 'four of nine boxes are under half the column')
        five = [(names[n], names[8]) for n in range(5)]
        self.assertEqual(fan_in(nine, many, five), ([five[2]], [dict(to=names[8], sources=names[:5], rep=names[2])]))
        two = [(names[0], names[8]), (names[1], names[8]), (names[2], names[7]), (names[3], names[7])]
        self.assertEqual(fan_in(names[:4] + names[7:], dict({n: 0 for n in names[:4]}, **{names[7]: 1, names[8]: 1}), two)[1], [])
        stage = {names[n]: 0 for n in range(5)}
        stage[names[5]] = 1
        self.assertEqual(choose_layout(names[:6], stage, five[:0] + [(names[n], names[5]) for n in range(5)])[3],
                         [dict(to=names[5], sources=names[:5], rep=names[2])])
        tasks = [dict(id=task_id(n), status=status, deps=deps) for n, status, deps in (
            (1, 'Complete', []), (2, 'Draft', [task_id(1)]), (3, 'Draft', [task_id(2)]), (4, 'Draft', []), (5, 'Draft', [task_id(4)]),
            (6, 'Draft', [task_id(3), task_id(5)]), (7, 'Draft', []))]
        self.assertEqual(critical_path(tasks), [task_id(2), task_id(3), task_id(6)])
        self.assertEqual(critical_path(list(reversed(tasks))), [task_id(2), task_id(3), task_id(6)])
        self.assertEqual(critical_path([dict(t, status='Complete') for t in tasks]), [])
        self.assertEqual(critical_path([dict(id=task_id(1), status='Draft', deps=[])]), [task_id(1)])
        wide = [dict(id=task_id(n), status='Draft', deps=[]) for n in (9, 10)] + [dict(id=task_id(11), status='Draft', deps=[task_id(10), task_id(9)])]
        self.assertEqual(critical_path(wide), [task_id(9), task_id(11)], 'a tie goes to the earlier task by number, not by text')

    def test_the_status_section_prints_its_lead_blocks_critical_line_and_snapshot(self):
        script = load_script('plan_view_status_section')
        status_section, ui = script['status_section'], script['UI']['en']
        tasks = [dict(id=task_id(1), title='One', status='Complete', deps=[]), dict(id=task_id(2), title='Two <b>', status='Draft', deps=[task_id(1)])]
        summary = {'now': 'Now text', 'owner': ['Decide <x>'], 'next': ['Summary next'], 'objective': 'Objective'}
        progress = {'achievements': [dict(title='Won', text='Yes')], 'open_work': [dict(title='Left', text='No')], 'next': []}
        page = status_section(summary, {'progress': progress}, {}, tasks, False, 'snap', '<div>work</div>', 'Title', '', ui, 'then')
        self.assertEqual(page, (
            '<section class="sec status" id="snapshot"><header class="sec-head"><h2>Where we are</h2><p class="status-headline">'
            '1 of 2 recorded tasks are complete. 1 recorded task remains open or unfinished.</p></header><div class="status-grid"><div class="status-lead">'
            '<p class="status-stale" role="note">%s</p><p class="status-now"><span class="status-k">Now</span>Now text</p>'
            '<p class="status-critical"><span class="status-k">Critical path</span>Next on the critical path: %s · Two &lt;b&gt;. 1 unfinished tasks lead '
            'to the end: %s.</p><div class="status-you"><h3>You</h3><ul><li>Decide &lt;x&gt;</li></ul></div><div>work</div></div><div class="status-blocks">'
            '<div class="status-block"><h3>Recorded achievements</h3><ul class="status-list"><li><b>Won</b><span>Yes</span></li></ul></div>'
            '<div class="status-block is-open"><h3>Open work</h3><ul class="status-list"><li><b>Left</b><span>No</span></li></ul></div>'
            '<div class="status-block"><h3>Next recorded steps</h3><ol class="status-steps"><li>Summary next</li></ol></div></div></div>'
            '<details class="snapshot-source"><summary>%s</summary><p class="mission-purpose"><b>Purpose</b>: Objective</p><pre class="snap">snap</pre>'
            '</details></section>') % (esc_text(ui['stale_prose'].format(as_of='then')), task_id(2), task_id(2), esc_text(ui['mission_raw_snapshot'])))
        quiet = status_section(None, None, {'state': 'Ready'}, [], True, '', '', 'Title', '# Plan\n\nThe objective line.\n', ui)
        self.assertIn('<p class="status-headline">%s</p>' % esc_text(ui['mission_no_board']), quiet)
        self.assertIn('<div class="status-lead"></div><div class="status-blocks"></div>', quiet)
        self.assertIn('<pre class="snap">Ready</pre>', quiet)
        self.assertIn('<pre class="snap">%s</pre>' % esc_text(ui['snapshot_none']), status_section(None, None, {}, [], True, '', '', 'Title', '', ui))
        done = status_section(None, None, {}, [dict(tasks[0])], False, '', '', 'Title', '', ui)
        self.assertIn('<p class="status-headline">1 of 1 recorded task is complete.</p>', done)
        self.assertNotIn('status-critical', done)
        open_only = status_section({'next': ['Summary step']}, {'progress': {'next': ['Export step']}}, {}, tasks[1:], False, '', '', 'Title', '', ui)
        self.assertIn('<p class="status-headline">0 of 1 recorded task is complete. 1 recorded task remains open or unfinished.</p>', open_only)
        self.assertIn('<ol class="status-steps"><li>Export step</li></ol>', open_only)

    def test_the_stage_list_prints_each_stage_with_states_needs_marks_and_sibling_links(self):
        script = load_script('plan_view_stage_list')
        stage_list, ui = script['stage_list'], script['UI']['en']
        tasks = [dict(id=task_id(1), title='One', status='Complete', deps=[]),
                 dict(id=task_id(2), title='Two', status='Draft', deps=[task_id(1)], sib_deps=[('core', task_id(4)), ('lib', task_id(5))]),
                 dict(id=task_id(3), title='Three <i>', status='In progress', deps=[task_id(11), task_id(1), task_id(1), 'my-app:' + task_id(2)])]
        externals = [dict(id='x:core:' + task_id(4), href='../core/plan-view.html#task-' + task_id(4))]
        row = ('<li><a class="stage-task s-{k}" href="#task-{i}" data-task="{i}"{c}><span class="glyph g-{k}" aria-hidden="true"></span>'
               '<span class="stage-task-id">{i}</span><span class="stage-task-title">{t}</span><span class="stage-task-state">{s}</span>{m}'
               '<span class="stage-task-needs">Needs: {n}</span></a>{x}</li>')
        crit = ' data-critical="true"', '<span class="stage-task-crit">On the critical path</span>'
        self.assertEqual(stage_list(tasks, {task_id(1): 0, task_id(2): 1, task_id(3): 1}, [], ui, externals, [task_id(2)]), (
            '<ol class="stage-list" aria-label="Tasks by stage"><li class="stage-group"><p class="stage-head"><span>Stage 1</span><span>1 of 1 complete</span></p><ol>'
            + row.format(k='done', i=task_id(1), c='', t='One', s='Complete', m='', n='nothing', x='')
            + '</ol></li><li class="stage-group"><p class="stage-head"><span>Stage 2</span><span>0 of 2 complete</span></p><ol>'
            + row.format(k='draft', i=task_id(2), c=crit[0], t='Two', s='Draft', m=crit[1],
                         n='<span class="nb">%s</span>, <span class="nb">core · %s</span>, <span class="nb">lib · %s</span>' % (task_id(1), task_id(4), task_id(5)),
                         x='<a class="stage-sibling" href="../core/plan-view.html#task-%s" data-sibling="core">Open core · %s in its plan</a>' % (task_id(4), task_id(4)))
            + row.format(k='prog', i=task_id(3), c='', t='Three &lt;i&gt;', s='In progress', m='',
                         n='<span class="nb">%s</span>, <span class="nb">my-app:%s</span>, <span class="nb">%s</span>' % (task_id(1), task_id(2), task_id(11)), x='')
            + '</ol></li></ol>'))

    def test_the_graph_section_marks_large_plans_and_carries_the_path_and_bundles(self):
        script = load_script('plan_view_graph_section')
        graph_section, ui = script['graph_section'], script['UI']['es']
        tasks = [dict(id=task_id(n), title='Paso %d' % n, status='Draft', deps=[task_id(n - 1)] if n > 1 else []) for n in range(1, 42)]
        stage = {task_id(n): n - 1 for n in range(1, 42)}
        page = graph_section(tasks, ['Draft', 'Parked'], stage, set(), ui)
        self.assertIn('<li><span class="glyph g-draft" aria-hidden="true"></span>Parked</li>', page)
        self.assertIn('data-mermaid-copy="plan-view-mermaid-tasks"', page)
        self.assertIn('data-mermaid-download="plan-view-mermaid-tasks" data-file="tasks.mmd"', page)
        self.assertIn('<script type="text/plain" id="plan-view-mermaid-tasks">', page)
        self.assertTrue(page.startswith('<section class="sec flow" id="graph" data-large="true"><header class="sec-head"><h2>'))
        self.assertIn('<p class="flow-large">Este plan tiene 41 tareas, así que primero se muestra la lista por etapas. Abre el diagrama para ver las flechas.</p></header>', page)
        self.assertIn('data-bundles="[]" data-bundle-label="{count} tareas" role="region"', page)
        self.assertIn('class="tool flow-toggle" aria-expanded="false" data-show="%s" data-hide="%s">' % (esc_text(ui['show_diagram']), esc_text(ui['hide_diagram'])), page)
        self.assertEqual(page.count('data-critical="true"'), 41)
        small = graph_section(tasks[:40], ['Draft'], stage, set(), ui)
        self.assertTrue(small.startswith('<section class="sec flow" id="graph"><header class="sec-head">'))
        self.assertNotIn('flow-large', small)
        self.assertIn('data-hide="%s" hidden>' % esc_text(ui['hide_diagram']), small)


if __name__ == '__main__':
    unittest.main()
