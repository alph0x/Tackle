"""The plan view records what it was built from, a read-only check names the inputs that changed since, and the page
lists what waits on the owner.

Guarantee: the shipped script writes one sha256 per page input into a JSON meta element, and `--check` with the
build's arguments prints `view current` (exit 0) or `view stale: <inputs>` (exit 1) without writing anything; bad
arguments exit 2. The page's Waiting on you section lists open questions from `questions.md`, tasks Waiting on owner
or Blocked with their Verification cell, and Open board obligations with owner and trigger.
Failure it catches: a digest that misses an input, a check that compares only an overall value or always says
current, a check that writes, and a waiting section that drops or invents items.
Consumer: the coordinator's rebuild rule and the PLAN handoff in the plan-view and PLAN card guides.
The agent's timing of these runs is outside this oracle.
"""
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_view as base  # noqa: E402

WORKSPACE_INPUTS = ('task-board.md', 'plan.md', 'decisions.md', 'questions.md', 'history.md', 'resource-usage.md',
                    'AGENTS.md', 'readiness.md', 'map-delta.json', 'view/summary.json', 'summary.json',
                    'view/export-summary.json', 'export-summary.json')
ROLES = ('template', 'plan-view script', 'architecture-map script', 'map base')
T, R, D = base.task_id, base.req_id, base.decision_id


def Q(n):
    return 'Q' + '-%02d' % n


def write_files(workspace, files):
    for name, text in files.items():
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')


def script_in(root):
    """The plan-view script copied into root, with the map script beside it, so a test can edit or remove each one."""
    script = Path(root) / base.SCRIPT.name
    if not script.exists():
        base.write_script(script)
    return script


def call(root, args):
    return subprocess.run([sys.executable, '-I', str(script_in(root))] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=60)


def snapshot(root):
    """Every entry under root: file bytes and modification time, link targets, directory modification times."""
    found = {}
    for p in Path(root).rglob('*'):
        if p.is_symlink():
            found[p] = ('link', os.readlink(p), p.lstat().st_mtime_ns)
        elif p.is_dir():
            found[p] = ('dir', p.stat().st_mtime_ns)
        else:
            try:
                data = p.read_bytes()
            except OSError:
                data = b'<unreadable>'
            found[p] = (data, p.stat().st_mtime_ns)
    return found


def digest_meta(page):
    found = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', page)
    return json.loads(html.unescape(found.group(1))) if found else None


def stale_names(stdout):
    line = next((l for l in stdout.splitlines() if l.startswith('view stale: ')), None)
    return None if line is None else [name.strip() for name in line[len('view stale: '):].split(',')]


class Fixture:
    """One workspace three levels below a fake repository root, with its own copy of the template and scripts."""

    def __init__(self, tmp, files=None, template=None):
        self.root = Path(tmp)
        self.repo = self.root / 'repo'
        self.ws = self.repo / 'docs' / 'plans' / 'demo'
        self.page = self.ws / 'plan-view.html'
        write_files(self.ws, files if files is not None else base.workspace_files())
        self.template = template or base.TEMPLATE
        self.default_base = self.repo / '.tackle' / 'map' / 'architecture.json'

    def args(self, extra=()):
        return ['--template', self.template] + list(extra) + [self.ws, self.page]

    def build(self, extra=()):
        result = call(self.root, self.args(extra))
        assert result.returncode == 0, result.stdout + result.stderr
        return self.page.read_text(encoding='utf-8')

    def check(self, extra=()):
        before = snapshot(self.root)
        result = call(self.root, ['--check'] + self.args(extra))
        assert snapshot(self.root) == before, '--check wrote, changed or removed a file'
        return result


def copied_template(tmp):
    """A copy of the template, so a test can edit it."""
    folder = Path(tmp) / 'skill'
    folder.mkdir(parents=True)
    shutil.copy(base.TEMPLATE, folder / base.TEMPLATE.name)
    return folder / base.TEMPLATE.name


class SummaryCompletenessTests(unittest.TestCase):
    def test_full_missing_summaries_refuses_build_and_check_without_writes(self):
        names = ('view/summary.json', 'view/export-summary.json')
        for missing in (names, names[:1], names[1:]):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as tmp:
                fixture = Fixture(tmp)
                for name in names:
                    path = fixture.ws / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('{}', encoding='utf-8')
                fixture.build()
                for name in missing:
                    (fixture.ws / name).unlink()
                before = snapshot(tmp)
                expected = 'view incomplete: missing curated summary ' + ', '.join(missing) + '\n'
                for extra in ((), ('--check',)):
                    result = call(tmp, fixture.args(extra))
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', expected))
                    self.assertEqual(snapshot(tmp), before)
                fixture.page.unlink()
                before = snapshot(tmp)
                result = call(tmp, fixture.args())
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', expected))
                self.assertEqual(snapshot(tmp), before)

    def test_full_with_both_summaries_builds_and_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            write_files(fixture.ws, {'view/summary.json': '{}', 'view/export-summary.json': '{}'})
            fixture.build()
            result = fixture.check()
            self.assertEqual((result.returncode, result.stdout.strip()), (0, 'view current'))

    def test_focused_without_summaries_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, {'plan.md': base.lite_plan()})
            fixture.build()
            self.assertEqual(fixture.check().returncode, 0)

    def test_page_and_initiative_do_not_refuse_missing_summaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            write_files(fixture.ws, {'view/summary.json': '{}', 'view/export-summary.json': '{}'})
            fixture.build()
            (fixture.ws / 'view/summary.json').unlink()
            (fixture.ws / 'view/export-summary.json').unlink()
            fragment = Path(tmp) / 'fragment.html'
            fragment.write_text('<h1>Page</h1>', encoding='utf-8')
            page_args = ['--template', fixture.template, '--page', fragment, fixture.ws, fixture.ws / 'aux.html']
            page = call(tmp, page_args)
            self.assertEqual(page.returncode, 0, page.stdout + page.stderr)
            self.assertEqual(call(tmp, ['--check'] + page_args).returncode, 0)
            import test_plan_siblings as siblings
            alpha, _ = siblings.build(tmp)
            (alpha / 'view/summary.json').unlink()
            (alpha / 'view/export-summary.json').unlink()
            result, output = siblings.run(tmp, alpha, options=('--initiative',))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            check, _ = siblings.run(tmp, alpha, options=('--initiative', '--check'), output=output)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)


class InputDigestTests(unittest.TestCase):
    def test_a_fresh_build_records_every_input_and_checks_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            page = fixture.build()
            meta = digest_meta(page)
            self.assertIsNotNone(meta, 'the page has no input digest meta')
            names = list(meta['inputs'])
            self.assertEqual(names, sorted(names), 'entries are not sorted by name')
            for name in WORKSPACE_INPUTS + ROLES + tuple('tasks/%s.md' % base.task_id(n) for n in (1, 2, 3)):
                self.assertIn(name, meta['inputs'])
            for name in ('questions.md', 'readiness.md', 'map-delta.json', 'summary.json', 'map base'):
                self.assertEqual(meta['inputs'][name], 'absent', name)
            for name in ('view/summary.json', 'view/export-summary.json'):
                self.assertEqual(meta['inputs'][name], hashlib.sha256((fixture.ws / name).read_bytes()).hexdigest())
            self.assertRegex(meta['inputs']['plan.md'], r'^[0-9a-f]{64}$')
            self.assertRegex(meta['digest'], r'^[0-9a-f]{64}$')
            self.assertEqual((meta['map'], meta['map_scope']), ('default', 'all'))
            head = page.split('<body', 1)[0]
            for local in {str(Path(tmp)), str(Path(tmp).resolve())}:
                self.assertNotIn(local, head, 'the digest meta holds a local path')
            result = fixture.check()
            self.assertEqual((result.returncode, result.stdout.strip()), (0, 'view current'), result.stderr)

    def test_each_changed_workspace_input_is_named_stale_and_restoring_it_is_current(self):
        edits = {name: 'x\n' for name in WORKSPACE_INPUTS}
        edits['task-board.md'] = '| %s | Fourth | `tasks/%s.md` | none | Draft | v |\n' % (T(4), T(4))
        edits['tasks/%s.md' % T(2)] = 'edited\n'
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            for name, extra in edits.items():
                path = fixture.ws / name
                old = path.read_bytes() if path.exists() else None
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((old or b'') + extra.encode('utf-8'))
                result = fixture.check()
                self.assertEqual(result.returncode, 1, (name, result.stdout, result.stderr))
                names = stale_names(result.stdout)
                expected = [name, 'tasks/%s.md' % T(4)] if name == 'task-board.md' else [name]
                self.assertEqual(sorted(names or []), sorted(expected), (name, result.stdout))
                if old is None:
                    path.unlink()
                else:
                    path.write_bytes(old)
                result = fixture.check()
                self.assertEqual((result.returncode, result.stdout.strip()), (0, 'view current'), name)

    def test_a_line_ending_rewrite_counts_as_a_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            plan = fixture.ws / 'plan.md'
            plan.write_bytes(plan.read_bytes().replace(b'\n', b'\r\n'))
            result = fixture.check()
            self.assertEqual((result.returncode, stale_names(result.stdout)), (1, ['plan.md']))

    def test_the_template_and_each_script_are_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = copied_template(tmp)
            fixture = Fixture(tmp, template=template)
            fixture.build()
            self.assertEqual(fixture.check().returncode, 0)
            script = script_in(fixture.root)
            for role, path in (('template', template), ('plan-view script', script),
                               ('architecture-map script', script.parent / base.MAP_SCRIPT.name)):
                old = path.read_bytes()
                path.write_bytes(old + b'\n')
                result = fixture.check()
                self.assertEqual((result.returncode, stale_names(result.stdout)), (1, [role]), role)
                if role != 'plan-view script':
                    # The running script cannot be removed; a missing template is a usage error, as in the build,
                    # and a missing map script is recorded absent.
                    path.unlink()
                    result = fixture.check()
                    expected = (2, None) if role == 'template' else (1, [role])
                    self.assertEqual((result.returncode, stale_names(result.stdout)), expected, role + ' removed')
                path.write_bytes(old)
                self.assertEqual(fixture.check().returncode, 0, role)

    def test_a_missing_map_script_beside_the_view_script_is_recorded_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            (script_in(fixture.root).parent / base.MAP_SCRIPT.name).unlink()
            meta = digest_meta(fixture.build())
            self.assertEqual(meta['inputs']['architecture-map script'], 'absent')
            self.assertEqual(fixture.check().returncode, 0)

    def test_the_default_map_base_appearing_after_a_build_without_map_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            fixture.default_base.parent.mkdir(parents=True)
            fixture.default_base.write_text('{}', encoding='utf-8')
            result = fixture.check()
            self.assertEqual((result.returncode, stale_names(result.stdout)), (1, ['map base']))

    def test_an_explicit_map_base_and_the_map_options_are_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            explicit = Path(tmp) / 'elsewhere' / 'architecture.json'
            options = ['--map', explicit, '--map-scope', 'changed']
            meta = digest_meta(fixture.build(options))
            self.assertEqual((meta['map'], meta['map_scope'], meta['inputs']['map base']), ('given', 'changed', 'absent'))
            self.assertEqual(fixture.check(options).returncode, 0)
            explicit.parent.mkdir(parents=True)
            explicit.write_text('{}', encoding='utf-8')
            result = fixture.check(options)
            self.assertEqual((result.returncode, stale_names(result.stdout)), (1, ['map base']))
            stamp = stamp_of(fixture.page)
            kept = stamp.read_bytes()
            stamp.unlink()
            result = fixture.check(options)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('map base', stale_line(result.stdout))
            self.assertIn('stamp', stale_line(result.stdout))
            stamp.write_bytes(kept)
            explicit.unlink()
            result = fixture.check(['--map', explicit, '--map-scope', 'all'])
            self.assertEqual((result.returncode, stale_names(result.stdout)), (1, ['--map-scope']))
            result = fixture.check(['--map-scope', 'changed'])
            self.assertEqual((result.returncode, stale_names(result.stdout)), (1, ['--map']))

    def test_a_page_built_before_input_digests_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            page = fixture.build()
            fixture.page.write_text(re.sub(r'<meta name="tackle-input-digest" content="[^"]*">', '', page), encoding='utf-8')
            result = fixture.check()
            self.assertEqual(result.returncode, 1)
            self.assertTrue(result.stdout.startswith('view stale: '), result.stdout)

    def test_bad_arguments_exit_2_and_write_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            for args in (['--check'], ['--check', '--template', fixture.template, fixture.ws],
                         ['--check', fixture.ws, fixture.page],
                         ['--check', '--template', fixture.template, fixture.ws, fixture.ws / 'missing.html'],
                         ['--check', '--template', fixture.template, fixture.ws, fixture.ws],
                         ['--check', '--template', fixture.template, fixture.ws / 'missing', fixture.page],
                         ['--check', '--template', Path(tmp) / 'missing.md', fixture.ws, fixture.page],
                         ['--check', '--template', fixture.template, '--map-scope', 'some', fixture.ws, fixture.page]):
                before = snapshot(tmp)
                result = call(tmp, args)
                self.assertEqual(result.returncode, 2, (args, result.stdout, result.stderr))
                self.assertEqual(snapshot(tmp), before)

    def test_a_check_against_a_page_outside_the_workspace_leaves_both_folders_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.page = Path(tmp) / 'out' / 'view.html'
            fixture.page.parent.mkdir()
            fixture.build()
            self.assertEqual(fixture.check().returncode, 0)
            (fixture.ws / 'decisions.md').write_text('changed\n', encoding='utf-8')
            result = fixture.check()
            self.assertEqual((result.returncode, stale_names(result.stdout)), (1, ['decisions.md']))
            self.assertEqual(sorted(p.name for p in fixture.page.parent.iterdir()), ['view.html', 'view.stamp.js'])

    def test_an_escaped_brief_name_survives_the_meta(self):
        rows = base.plain_rows(brief_a='`tasks/a"b.md`')
        files = base.small_files('# Plan — demo\n\n| Criterion | Behavior |\n|---|---|\n| `%s` | one |\n' % R(1), rows)
        files['tasks/a"b.md'] = '# Task\n\n- **Traces to**: %s\n' % R(1)
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, files)
            page = fixture.build()
            self.assertIn('tasks/a"b.md', digest_meta(page)['inputs'])
            self.assertEqual(fixture.check().returncode, 0)


QUESTIONS = (
    '# Open questions\n\nSingle source.\n\n---\n\n'
    '## %s · Pick the route · 🔴 open\n\nWhich route?\n\n**Determines**: the release\nroute for %s.\n**Decides**: owner.\n\n'
    '## %s · Cache · or not · 🟡 open non-blocking\n\nText.\n\n**Determines**: cache policy.\n\n'
    '## %s · Unknown state · pendiente\n\nText.\n\n**Determines**: nothing yet.\n\n'
    '## %s · Resolved one · 🟢 resolved → %s\n\n**Determines**: closed-marker-a.\n\n'
    '## %s · Ticked one · ✅ resolved\n\n**Determines**: closed-marker-b.\n\n'
    '## %s · No field · ⚠️ provisional — awaiting user confirmation\n\nText.\n'
) % (Q(1), T(3), Q(2), Q(3), Q(4), D(1), Q(5), Q(6))
OBLIGATIONS = ('\n## Obligations\n\n| Obligation | What | Owner | Trigger | State | Discharge check | Reference |\n'
               '|---|---|---|---|---|---|---|\n| O-01 | Rotate the key | ops-team | before release | Open | key age | n/a |\n'
               '| O-02 | Old duty | someone | never | Discharged | done | %s |\n' % D(1))


def waiting_files(questions=QUESTIONS, obligations=OBLIGATIONS, plan=None):
    files = base.workspace_files()
    files['task-board.md'] = files['task-board.md'].replace(
        '| Draft | v |', '| Waiting on owner | needs the route answer |').replace(
        '| In progress | v |', '| Blocked | blocked by vendor |') + obligations
    if questions is not None:
        files['questions.md'] = questions
    if plan is not None:
        files['plan.md'] = plan
    return files


def waiting_section(page):
    main = re.search(r'<main\b.*?</main>', page, re.S).group(0)
    found = re.search(r'<section class="sec waiting" id="waiting">.*?</section>', main, re.S)
    return found.group(0) if found else None


class WaitingSectionTests(unittest.TestCase):
    def test_open_questions_waiting_tasks_and_open_obligations_are_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Fixture(tmp, waiting_files()).build()
            section = waiting_section(page)
            self.assertIsNotNone(section, 'no waiting section inside <main>')
            self.assertIn('Waiting on you', section)
            for needle in (Q(1), 'Pick the route', 'the release route for %s' % T(3), Q(2), 'Cache · or not', 'cache policy',
                           Q(3), 'Unknown state', Q(6), 'No field', T(3), 'needs the route answer', T(2),
                           'blocked by vendor', 'O-01', 'Rotate the key', 'ops-team', 'before release'):
                self.assertIn(html.escape(needle, quote=False), section, needle)
            for absent in (Q(4), Q(5), 'closed-marker', 'O-02', 'Old duty', 'Decides', T(1)):
                self.assertNotIn(absent, section, absent)
            self.assertIn('href="#waiting"', re.search(r'<nav\b.*?</nav>', page, re.S).group(0))
            reports = re.search(r'<div class="print-reports">.*', page, re.S).group(0)
            self.assertNotIn('id="waiting"', reports)

    def test_nothing_open_shows_one_line(self):
        files = base.workspace_files()
        files['questions.md'] = '# Open questions\n\n## %s · Done · 🟢 resolved → %s\n' % (Q(1), D(1))
        with tempfile.TemporaryDirectory() as tmp:
            section = waiting_section(Fixture(tmp, files).build())
            self.assertIsNotNone(section)
            self.assertIn('Nothing waits on you.', section)
            self.assertNotIn('<li', section)

    def test_a_focused_plan_shows_its_open_questions_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = {'plan.md': base.lite_plan(), 'questions.md': QUESTIONS}
            section = waiting_section(Fixture(tmp, files).build())
            self.assertIn('Pick the route', section)
            self.assertNotIn('O-01', section)

    def test_a_spanish_plan_gets_spanish_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Fixture(tmp, waiting_files(plan=base.SPANISH_PLAN + '\n| Criterion | Behavior |\n|---|---|\n| `%s` | one |\n' % R(1))).build()
            section = waiting_section(page)
            self.assertIn('Esperando por ti', section)
            self.assertIn('Determina', section)
            self.assertNotIn('Waiting on you', section)
            files = waiting_files(questions='# Preguntas\n', obligations='', plan=base.SPANISH_PLAN)
            files['task-board.md'] = base.workspace_files()['task-board.md']
            self.assertIn('Nada espera por ti.', waiting_section(Fixture(Path(tmp) / 'b', files).build()))

    def test_workspace_text_in_the_section_is_escaped(self):
        payloads = base.PAYLOADS
        questions = '## %s · %s · open\n\n**Determines**: %s\n' % (Q(1), payloads[0], payloads[2])
        obligations = OBLIGATIONS.replace('ops-team', payloads[1])
        with tempfile.TemporaryDirectory() as tmp:
            page = Fixture(tmp, waiting_files(questions=questions, obligations=obligations)).build()
            for payload in payloads:
                self.assertNotIn(payload, page)
            self.assertIn(html.escape(payloads[0], quote=False), waiting_section(page))


RUNNER = r'''
import builtins, io, json, os, sys
TARGET = os.path.realpath(sys.argv[1])
CAP = int(sys.argv[2])
SCRIPT = sys.argv[3]
sys.argv = sys.argv[3:]
READS = []
FDS = set()


def is_target(path):
    try:
        return os.path.realpath(os.fspath(path)) == TARGET
    except (TypeError, ValueError):
        return False


class Counted:
    def __init__(self, handle):
        self._handle = handle

    def _note(self, data):
        READS.append(len(data) if isinstance(data, (bytes, bytearray)) else len(data.encode('utf-8')))
        return data

    def _limit(self, size):
        return CAP if CAP and (size is None or size < 0 or size > CAP) else size

    def read(self, size=-1):
        return self._note(self._handle.read(self._limit(size)))

    def readline(self, size=-1):
        return self._note(self._handle.readline(self._limit(size)))

    def readlines(self, hint=-1):
        lines = self._handle.readlines(hint)
        for line in lines:
            self._note(line)
        return lines

    def __iter__(self):
        for line in self._handle:
            yield self._note(line)

    def __enter__(self):
        self._handle.__enter__()
        return self

    def __exit__(self, *exc):
        return self._handle.__exit__(*exc)

    def __getattr__(self, name):
        return getattr(self._handle, name)


real_open = io.open


class CountingOpen:
    """A callable object, not a function, so pathlib's class attribute does not bind it as a method."""
    def __call__(self, file, *args, **kwargs):
        handle = real_open(file, *args, **kwargs)
        return Counted(handle) if isinstance(file, (str, bytes, os.PathLike)) and is_target(file) else handle


builtins.open = io.open = CountingOpen()
real_os_open, real_os_read, real_os_close = os.open, os.read, os.close


def os_open(path, *args, **kwargs):
    fd = real_os_open(path, *args, **kwargs)
    if kwargs.get('dir_fd') is None and is_target(path):
        FDS.add(fd)
    return fd


def os_read(fd, size):
    if fd in FDS and CAP and size > CAP:
        size = CAP
    data = real_os_read(fd, size)
    if fd in FDS:
        READS.append(len(data))
    return data


def os_close(fd):
    FDS.discard(fd)
    real_os_close(fd)


os.open, os.read, os.close = os_open, os_read, os_close
import runpy
code = 0
try:
    runpy.run_path(SCRIPT, run_name='__main__')
except SystemExit as stop:
    code = stop.code
sys.stderr.write('TACKLE-READS %s\n' % json.dumps(READS))
sys.stderr.flush()
sys.exit(code)
'''

SWAP = r'''
import importlib.util, os, sys
MODE, MEMBER, SCRIPT = sys.argv[1], sys.argv[2], sys.argv[3]
sys.argv = sys.argv[3:]
spec = importlib.util.spec_from_file_location('plan_view_swapped', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
real = module.sibling_board


def swapped(folder):
    rows = real(folder)
    if sys._getframe(1).f_code.co_name == 'initiative_gather' and folder.name == MEMBER:
        board = folder / 'task-board.md'
        board.unlink()
        if MODE == 'directory':
            board.mkdir()
    return rows


module.sibling_board = swapped
sys.exit(module.main())
'''
CHUNK_LIMIT = 65536
META_REVISION = re.compile(r'<meta name="tackle-file-revision"[^>]*>')
META_DIGEST = re.compile(r'<meta name="tackle-input-digest"[^>]*>')


def tool_in(root, name, text):
    path = Path(root) / name
    if not path.exists():
        path.write_text(text, encoding='utf-8')
    return path


CLOCK_RUNNER = r'''
import datetime, runpy, sys
MINUTES = int(sys.argv[1])
SCRIPT = sys.argv[2]
sys.argv = sys.argv[2:]
REAL = datetime.datetime


class Shifted(REAL):
    @classmethod
    def now(cls, tz=None):
        return REAL.now(tz) + datetime.timedelta(minutes=MINUTES)


datetime.datetime = Shifted
runpy.run_path(SCRIPT, run_name='__main__')
'''


def shifted_run(root, minutes, args):
    """Run the plan-view script with its clock moved forward by whole minutes, so no sleep is needed."""
    runner = tool_in(root, 'clock_runner.py', CLOCK_RUNNER)
    return subprocess.run([sys.executable, '-I', str(runner), str(minutes), str(script_in(root))] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=60)


def shifted_build(fixture, minutes):
    """Build the fixture's page with the shifted clock and return the page text."""
    result = shifted_run(fixture.root, minutes, fixture.args())
    assert result.returncode == 0, result.stdout + result.stderr
    return fixture.page.read_text(encoding='utf-8')


def build_minutes(page):
    """Every date and minute the page shows, which includes its build time and so changes with the clock."""
    return re.findall(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}', page)


def parse_reads(stderr):
    found = re.search(r'^TACKLE-READS (\[.*\])$', stderr, re.M)
    assert found, stderr
    return json.loads(found.group(1))


def counted_check(fixture, extra=(), cap=0):
    """Run --check through the byte-count runner: (result, the size of each read on the HTML path). Writes nothing."""
    runner = tool_in(fixture.root, 'counting_runner.py', RUNNER)
    script = script_in(fixture.root)
    before = snapshot(fixture.root)
    args = [sys.executable, '-I', str(runner), str(fixture.page), str(cap), str(script), '--check'] + [str(a) for a in fixture.args(extra)]
    result = subprocess.run(args, capture_output=True, text=True, timeout=120)
    assert snapshot(fixture.root) == before, '--check wrote, changed or removed a file'
    return result, parse_reads(result.stderr)


def stamp_of(page):
    page = Path(page)
    return page.with_name(page.stem + '.stamp.js')


def stamp_text(name, revision):
    return 'window.TacklePlanViewStamp=window.TacklePlanViewStamp||{};window.TacklePlanViewStamp[%s]=%s;\n' % (
        json.dumps(name), json.dumps(revision))


def revision_of(page):
    return re.search(r'<meta name="tackle-file-revision" content="([0-9a-f]+)"', page).group(1)


def stale_line(stdout):
    lines = [l for l in stdout.splitlines() if l.startswith('view stale: ')]
    return lines[0] if len(lines) == 1 else None


def header_end(data):
    return re.search(rb'(?i)</head>|<body', data).start()


def padded_template(tmp, name, head_pad=0, body_pad=0, fill='x'):
    """A copy of the template with a comment before <head> and/or inside <body>."""
    folder = Path(tmp) / name
    folder.mkdir(parents=True)
    text = base.TEMPLATE.read_text(encoding='utf-8')
    if head_pad:
        text = text.replace('<!DOCTYPE html>\n', '<!DOCTYPE html>\n<!--%s-->\n' % (fill * head_pad), 1)
    if body_pad:
        text = text.replace('<body>\n', '<body>\n<!--%s-->\n' % ('x' * body_pad), 1)
    path = folder / base.TEMPLATE.name
    path.write_text(text, encoding='utf-8')
    return path


class StampCurrencyTests(unittest.TestCase):
    def assert_current(self, result, label=''):
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'view current'), (label, result.stderr))

    def assert_stamp_stale(self, result, label):
        self.assertEqual(result.returncode, 1, (label, result.stdout, result.stderr))
        line = stale_line(result.stdout)
        self.assertIsNotNone(line, (label, result.stdout))
        self.assertIn('stamp', line, label)
        self.assertNotIn('Traceback', result.stderr, label)

    def test_every_stamp_state_is_judged_beside_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            revision = revision_of(fixture.build())
            stamp = stamp_of(fixture.page)
            self.assertEqual(stamp.name, 'plan-view.stamp.js')
            good = stamp.read_text(encoding='utf-8')
            self.assert_current(fixture.check(), 'fresh')
            stamp.unlink()
            self.assert_stamp_stale(fixture.check(), 'absent')
            for label, text in (('malformed', 'not a stamp'), ('empty', ''),
                                ('no value', 'window.TacklePlanViewStamp["plan-view.html"]=;\n'),
                                ('another page', stamp_text('other.html', revision)),
                                ('wrong revision', stamp_text('plan-view.html', '0' * 16))):
                stamp.write_text(text, encoding='utf-8')
                self.assert_stamp_stale(fixture.check(), label)
            stamp.write_text('window.TacklePlanViewStamp = window.TacklePlanViewStamp || {};\r\n\n  '
                             'window.TacklePlanViewStamp[ "plan-view.html" ]  =  "%s" ;\n\n' % revision, encoding='utf-8')
            self.assert_current(fixture.check(), 'whitespace alternative')
            stamp.write_text(good, encoding='utf-8')
            (fixture.ws / 'decisions.md').write_text('changed\n', encoding='utf-8')
            fixture.build()
            stamp.write_text(good, encoding='utf-8')
            result = fixture.check()
            self.assert_stamp_stale(result, 'behind')
            self.assertNotIn('decisions.md', result.stdout)

    def test_a_stamp_that_is_a_directory_or_unreadable_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            stamp = stamp_of(fixture.page)
            good = stamp.read_text(encoding='utf-8')
            stamp.unlink()
            stamp.mkdir()
            result = fixture.check()
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn('usage: cannot read the stamp', result.stderr)
            self.assertNotIn('view stale', result.stdout)
            stamp.rmdir()
            stamp.write_text(good, encoding='utf-8')
            if os.getuid() == 0:
                self.skipTest('uid 0 reads a mode 000 file; the directory case ran')
            stamp.chmod(0)
            try:
                result = fixture.check()
            finally:
                stamp.chmod(0o644)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn('usage: cannot read the stamp', result.stderr)
            self.assertNotIn('view stale', result.stdout)

    def test_a_stamp_symlink_counts_when_valid_and_is_stale_when_dangling(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            stamp = stamp_of(fixture.page)
            target = Path(tmp) / 'stamp-copy.js'
            target.write_text(stamp.read_text(encoding='utf-8'), encoding='utf-8')
            stamp.unlink()
            stamp.symlink_to(target)
            self.assert_current(fixture.check(), 'valid link')
            stamp.unlink()
            stamp.symlink_to(Path(tmp) / 'nowhere.js')
            self.assert_stamp_stale(fixture.check(), 'dangling link')
            self.assertFalse((Path(tmp) / 'nowhere.js').exists())

    def test_both_reasons_appear_when_an_input_and_the_stamp_disagree(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.build()
            (fixture.ws / 'decisions.md').write_text('changed\n', encoding='utf-8')
            stamp_of(fixture.page).unlink()
            result = fixture.check()
            self.assert_stamp_stale(result, 'both')
            self.assertIn('decisions.md', stale_line(result.stdout))

    def test_an_interrupted_write_is_stale_and_a_rebuild_recovers_it(self):
        for shift in (0, 1):
            with self.subTest(shift=shift), tempfile.TemporaryDirectory() as tmp:
                fixture = Fixture(tmp)
                fixture.build()
                stamp = stamp_of(fixture.page)
                earlier = stamp.read_bytes()
                (fixture.ws / 'decisions.md').write_text('changed\n', encoding='utf-8')
                page = fixture.build()
                later = stamp.read_bytes()
                self.assertNotEqual(earlier, later)
                stamp.write_bytes(earlier)
                self.assert_stamp_stale(fixture.check(), 'interrupted')
                rebuilt = shifted_build(fixture, shift)
                self.assertEqual(stamp.read_bytes(), stamp_text(fixture.page.name, revision_of(rebuilt)).encode('utf-8'))
                if shift:
                    self.assertNotEqual(build_minutes(page), build_minutes(rebuilt), 'the shift did not reach the page')
                self.assert_current(fixture.check(), 'recovered')

    def test_a_page_with_digests_but_no_revision_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            page = fixture.build()
            fixture.page.write_text(META_REVISION.sub('', page, count=1), encoding='utf-8')
            result = fixture.check()
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('revision', stale_line(result.stdout))
            (fixture.ws / 'decisions.md').write_text('changed\n', encoding='utf-8')
            line = stale_line(fixture.check().stdout)
            self.assertIn('revision', line)
            self.assertIn('decisions.md', line)

    def test_focused_plan_and_a_non_default_output_name_keep_their_own_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, {'plan.md': base.lite_plan()})
            fixture.build()
            self.assert_current(fixture.check(), 'focused')
            stamp_of(fixture.page).unlink()
            self.assert_stamp_stale(fixture.check(), 'focused without stamp')
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            fixture.page = Path(tmp) / 'out' / 'team.v2.html'
            fixture.page.parent.mkdir()
            revision = revision_of(fixture.build())
            stamp = fixture.page.parent / 'team.v2.stamp.js'
            self.assertEqual(sorted(p.name for p in fixture.page.parent.iterdir()), ['team.v2.html', 'team.v2.stamp.js'])
            self.assert_current(fixture.check(), 'team.v2')
            stamp.write_text(stamp_text('plan-view.html', revision), encoding='utf-8')
            self.assert_stamp_stale(fixture.check(), 'stamp for another page')
            stamp.unlink()
            (fixture.page.parent / 'plan-view.stamp.js').write_text(stamp_text('team.v2.html', revision), encoding='utf-8')
            self.assert_stamp_stale(fixture.check(), 'a neighbor stamp is not this page stamp')

    def test_an_initiative_view_keeps_its_stamp_current(self):
        import test_plan_initiative as initiative
        import test_plan_siblings as siblings
        for shift in (0, 1):
            with self.subTest(shift=shift), tempfile.TemporaryDirectory() as tmp:
                root = initiative.make(tmp)
                output = Path(tmp) / 'initiative.html'
                stamp = Path(tmp) / 'initiative.stamp.js'
                built, _ = siblings.run(tmp, root, options=('--initiative',), output=output)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                self.assertTrue(stamp.exists())

                def state():
                    files = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (output, stamp) if p.exists()}
                    return snapshot(Path(tmp) / 'repo'), files

                def check():
                    before = state()
                    result, _ = siblings.run(tmp, root, options=('--initiative', '--check'), output=output)
                    self.assertEqual(state(), before, '--check wrote')
                    return result
                self.assert_current(check(), 'initiative')
                good = stamp.read_bytes()
                stamp.unlink()
                self.assert_stamp_stale(check(), 'initiative without stamp')
                stamp.write_bytes(good)
                (root / 'plan.md').write_text((root / 'plan.md').read_text(encoding='utf-8') + '\nmore\n', encoding='utf-8')
                built, _ = siblings.run(tmp, root, options=('--initiative',), output=output)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                later = stamp.read_bytes()
                self.assertNotEqual(good, later)
                page = output.read_text(encoding='utf-8')
                stamp.write_bytes(good)
                self.assert_stamp_stale(check(), 'initiative interrupted')
                built = shifted_run(tmp, shift, ['--template', base.TEMPLATE, '--initiative', root, output])
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                rebuilt = output.read_text(encoding='utf-8')
                self.assertEqual(stamp.read_bytes(), stamp_text(output.name, revision_of(rebuilt)).encode('utf-8'))
                if shift:
                    self.assertNotEqual(build_minutes(page), build_minutes(rebuilt), 'the shift did not reach the page')
                self.assert_current(check(), 'initiative recovered')


class BoundedHeaderTests(unittest.TestCase):
    def assert_current(self, result, label=''):
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'view current'), (label, result.stderr))

    def test_the_byte_count_runner_counts_each_read_path_and_honors_the_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data.html'
            data.write_bytes(b'a' * 100000)
            runner = tool_in(tmp, 'counting_runner.py', RUNNER)
            readers = {'open': "f = open(sys.argv[1], 'rb'); f.read(5000)",
                       'io-open': "import io; io.open(sys.argv[1], 'rb').read(7000)",
                       'os-read': "fd = os.open(sys.argv[1], os.O_RDONLY); os.read(fd, 9000)",
                       'whole-file': "from pathlib import Path; Path(sys.argv[1]).read_text(encoding='utf-8')"}
            expected = {'open': 5000, 'io-open': 7000, 'os-read': 9000, 'whole-file': 100000}
            for name, body in readers.items():
                script = Path(tmp) / (name + '.py')
                script.write_text('import os, sys\n' + body + '\n', encoding='utf-8')
                result = subprocess.run([sys.executable, '-I', str(runner), str(data), '0', str(script), str(data)],
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertGreaterEqual(sum(parse_reads(result.stderr)), expected[name], name)
            capped = subprocess.run([sys.executable, '-I', str(runner), str(data), '7', str(Path(tmp) / 'open.py'), str(data)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(parse_reads(capped.stderr), [7])

    def test_a_long_header_is_read_to_its_end_and_not_much_further(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, template=padded_template(tmp, 'long', head_pad=300000))
            fixture.build()
            end = header_end(fixture.page.read_bytes())
            self.assertGreater(end, 300000)
            result, reads = counted_check(fixture)
            self.assert_current(result)
            self.assertGreaterEqual(sum(reads), end)
            self.assertLessEqual(sum(reads), end + CHUNK_LIMIT)

    def test_a_meta_tag_split_across_any_read_boundary_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, template=padded_template(tmp, 'wide', head_pad=1200000))
            fixture.build()
            data = fixture.page.read_bytes()
            self.assertGreater(header_end(data), 1 << 20)
            result, reads = counted_check(fixture)
            self.assert_current(result)
            self.assertGreaterEqual(len(reads), 3, 'the header was read in one piece: %r' % (reads[:6],))
            offsets, total = {50000}, 0
            for size in reads[:6]:
                total += size
                offsets.add(total)
            text = data.decode('utf-8')
            head = re.search(r'(?i)<head\b[^>]*>', text).end()
            revision, digest = META_REVISION.search(text).group(0), META_DIGEST.search(text).group(0)
            self.assertEqual(text.index(revision), head)
            # Each tag as (offset from the revision tag start, length); the digest tag follows the revision tag.
            tags = ((0, len(revision.encode('utf-8'))), (len(revision.encode('utf-8')), len(digest.encode('utf-8'))))
            head_bytes = len(text[:head].encode('utf-8'))
            starts = set()
            for offset in offsets:
                for inner, size in tags:
                    for anchor in (0, size // 2, size):
                        for shift in range(-8, 9):
                            starts.add(offset - anchor - shift - inner)
            for offset in offsets:
                self.assertTrue(any(start + inner < offset < start + inner + size for start in starts for inner, size in tags),
                                'no page places offset %d inside a tag' % offset)
            comment = data.index(b'<!--') + 4
            run = data.index(b'-->') - comment
            folder = Path(tmp) / 'shifted'
            folder.mkdir()
            revision_value = revision_of(text)
            for start in starts:
                body = data[:comment] + b'x' * (run + start - head_bytes) + data[comment + run:]
                (folder / ('p%d.html' % start)).write_bytes(body)
                (folder / ('p%d.stamp.js' % start)).write_text(stamp_text('p%d.html' % start, revision_value), encoding='utf-8')
            script = script_in(tmp)

            def run_one(start):
                out = subprocess.run([sys.executable, '-I', str(script), '--check', '--template', str(fixture.template),
                                      str(fixture.ws), str(folder / ('p%d.html' % start))],
                                     capture_output=True, text=True, timeout=120)
                return start, out.returncode, out.stdout.strip(), out.stderr
            with ThreadPoolExecutor(max_workers=4) as pool:
                outcomes = list(pool.map(run_one, sorted(starts)))
            bad = [o for o in outcomes if o[1:3] != (0, 'view current')]
            self.assertEqual(bad[:3], [], 'pages judged stale or failing: %d of %d' % (len(bad), len(outcomes)))

    def test_forced_short_reads_still_find_the_header_metas(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, template=padded_template(tmp, 'multibyte', head_pad=2000, fill='é'))
            fixture.build()
            end = header_end(fixture.page.read_bytes())
            for cap in (1, 7, 4096):
                result, reads = counted_check(fixture, cap=cap)
                self.assert_current(result, 'cap %d' % cap)
                self.assertLessEqual(max(reads), cap)
                self.assertGreaterEqual(sum(reads), end)
                self.assertLessEqual(sum(reads), end + CHUNK_LIMIT)

    def test_a_header_without_a_meta_is_stale_and_the_read_stops_at_the_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            page = fixture.build()
            cases = {'no revision': (META_REVISION.sub('', page, count=1), 'revision'),
                     'no digest': (META_DIGEST.sub('', page, count=1), 'no input digest'),
                     'neither': (META_DIGEST.sub('', META_REVISION.sub('', page, count=1), count=1), 'no input digest')}
            for label, (text, reason) in cases.items():
                fixture.page.write_text(text, encoding='utf-8')
                result, reads = counted_check(fixture)
                self.assertEqual(result.returncode, 1, (label, result.stdout, result.stderr))
                self.assertIn(reason, stale_line(result.stdout), label)
                self.assertLessEqual(sum(reads), header_end(text.encode('utf-8')) + CHUNK_LIMIT, label)

    def test_metas_that_only_appear_in_the_body_never_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp)
            page = fixture.build()
            revision, digest = META_REVISION.search(page).group(0), META_DIGEST.search(page).group(0)
            bare = META_DIGEST.sub('', META_REVISION.sub('', page, count=1), count=1)
            fixture.page.write_text(bare.replace('<body>', '<body>' + revision + digest, 1), encoding='utf-8')
            result = fixture.check()
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertTrue(result.stdout.startswith('view stale: '), result.stdout)
            decoy_digest = '<meta name="tackle-input-digest" content="{&quot;schema&quot;:&quot;x&quot;}">'
            decoy_revision = '<meta name="tackle-file-revision" content="ffffffffffffffff" data-page="plan-view.html">'
            fixture.page.write_text(page.replace('<body>', '<body>' + decoy_digest + decoy_revision, 1), encoding='utf-8')
            self.assert_current(fixture.check(), 'real header with a decoy body')

    def test_the_html_bytes_read_do_not_grow_with_the_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            reads, sizes = {}, {}
            for label, pad in (('small', 20 * 1024), ('large', 2 * 1024 * 1024)):
                root = Path(tmp) / label
                root.mkdir()
                fixture = Fixture(root, template=padded_template(root, 'tpl', body_pad=pad))
                fixture.build()
                sizes[label] = fixture.page.stat().st_size
                result, found = counted_check(fixture)
                self.assert_current(result, label)
                reads[label] = sum(found)
            self.assertGreater(reads['large'], 0)
            self.assertLessEqual(abs(reads['large'] - reads['small']), CHUNK_LIMIT, reads)
            self.assertLess(reads['large'] * 10, sizes['large'], (reads, sizes))


class InitiativeResidualTests(unittest.TestCase):
    def test_a_linked_member_folder_is_refused_without_a_traceback(self):
        import test_plan_initiative as initiative
        import test_plan_siblings as siblings
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        root = initiative.make(tmp)
        real = tmp / 'beta-real'
        (root.parent / 'beta').rename(real)
        (root.parent / 'beta').symlink_to(real)
        output = tmp / 'initiative.html'
        result, _ = siblings.run(tmp, root, options=('--initiative',), output=output)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('refused: sibling api has no tackle-workspace/5 task-board.md at docs/plans/beta', result.stdout)
        self.assertFalse(output.exists())

    def test_an_outside_sibling_is_reported_by_the_build_only(self):
        import test_plan_initiative as initiative
        import test_plan_siblings as siblings
        changes = {'beta/AGENTS.md': initiative.declares(('delta', 'delta')),
                   **initiative.member('delta', initiative.board(initiative.row('T-0001', 'Delta', 'none', 'Complete')),
                                       siblings.AGENTS_HEAD)}
        with tempfile.TemporaryDirectory() as tmp:
            root = initiative.make(tmp, changes)
            output = Path(tmp) / 'initiative.html'
            built, _ = siblings.run(tmp, root, options=('--initiative',), output=output)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(built.stderr.count('outside the initiative: delta'), 1, built.stderr)
            checked, _ = siblings.run(tmp, root, options=('--initiative', '--check'), output=output)
            self.assertEqual((checked.returncode, checked.stdout.strip()), (0, 'view current'), checked.stderr)
            self.assertNotIn('outside the initiative', checked.stderr)

    def test_a_member_board_that_changes_between_the_check_and_the_read_exits_2(self):
        import test_plan_initiative as initiative
        for mode in ('directory', 'vanished'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = initiative.make(tmp)
                (Path(tmp) / 'swapbin').mkdir()
                script = base.write_script(Path(tmp) / 'swapbin' / 'plan_view.py')
                swap = tool_in(Path(tmp) / 'swapbin', 'swap_runner.py', SWAP)
                output = Path(tmp) / 'initiative.html'
                result = subprocess.run([sys.executable, '-I', str(swap), mode, 'beta', str(script), '--template',
                                         str(base.TEMPLATE), '--initiative', str(root), str(output)],
                                        capture_output=True, text=True, timeout=60)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn('cannot read the task board', result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
