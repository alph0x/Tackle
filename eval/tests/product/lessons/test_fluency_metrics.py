"""The retro fluency script counts each metric from its named records, prints n/a with a reason where the
records cannot support one, and never prints an inferred zero.

Each case builds a workspace in a temporary folder from text written here, runs the command of the retro
template's own Fluency metrics row (as the retro does, with the skill root filled in) and compares the five
output lines with lines computed from how the workspace was built, before the output is read. The shipped text
checks show wording only; they do not show that an agent follows the guide. Identifiers are built at run time.
Standard library only; no network.
"""
import ast
import errno
import importlib.util
import json
import os
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
SCRIPT = INSTALL / 'scripts/fluency_metrics.py'
TEMPLATE = INSTALL / 'references/retro.tmpl.md'
GUIDE = INSTALL / 'references/guides/retro.md'
README = INSTALL / 'scripts/README.md'

EM = '—'
DOT = '·'
USAGE = b'usage: fluency_metrics.py\n'
INPUTS = {'history-archive.md', 'history.md', 'task-board.md', 'questions.md'}
LABELS = ('owner questions per Complete task', 'reconfirmations', 'extension requests', 'no-progress stops',
          'first-try closing-lint failures')
RECONFIRM = 'n/a: no record states a reconfirmation'
EXTENSION = 'n/a: no record states an extension request'
LINT = 'n/a: no record keeps the first closing-lint result'
NO_PACKET = 'n/a: no escalation packet recorded'
PLAIN_HISTORY = '# History\n\n## 2026-01-01 ' + DOT + ' session 1\nWork happened.\n'
COMMAND = 'python3 -I <skill>/scripts/fluency_metrics.py'

DRIVER = '''
import importlib.util, json, os, runpy, sys
events, opened = [], []
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
WATCHED = ('os.mkdir', 'os.rmdir', 'os.remove', 'os.rename', 'os.symlink', 'os.link', 'os.truncate',
           'os.system', 'os.posix_spawn', 'os.exec', 'os.fork', 'tempfile.mkdtemp', 'tempfile.mkstemp',
           'shutil.copyfile', 'shutil.rmtree', 'shutil.move')
stopped = []
def hook(name, args):
    if stopped:
        return
    if name == 'open':
        path, mode, flags = args
        if isinstance(path, int):
            return
        opened.append([str(path), bool(isinstance(flags, int) and flags & os.O_DIRECTORY)])
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & WRITE):
            events.append(['write-open', str(path)])
    elif name == 'subprocess.Popen':
        events.append(['spawn', list(args[1])])
    elif name in WATCHED:
        events.append([name])
sys.addaudithook(hook)
mode, events_path, script = sys.argv[1:4]
code, has_main = 0, None
try:
    if mode == 'import':
        spec = importlib.util.spec_from_file_location('probe_module', script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        has_main = callable(getattr(module, 'main', None))
    else:
        sys.argv = [script] + sys.argv[4:]
        runpy.run_path(script, run_name='__main__')
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
payload = json.dumps(dict(events=events, opened=opened, has_main=has_main))
stopped.append(True)
with open(events_path, 'w') as stream:
    stream.write(payload)
sys.exit(code)
'''


def ident(prefix, number):
    return '%s-%02d' % (prefix, number)


class Lines:
    """A text built line by line; add() returns the 1-based number of the first line it appended."""

    def __init__(self, *rows):
        self.rows = list(rows)

    def add(self, *rows):
        first = len(self.rows) + 1
        self.rows.extend(rows)
        return first

    def text(self):
        return '\n'.join(self.rows) + '\n'


def fence(*rows):
    return ['```'] + list(rows) + ['```']


def comment(*rows):
    return ['<!--'] + list(rows) + ['-->']


def packet(task, attempts, budget, reason, lead=()):
    return (['### Escalation %s %s' % (EM, task)] + list(lead)
            + ['- Attempts: %d (budget %d) %s reason: %s' % (attempts, budget, DOT, reason), '- Next: the owner decides'])


def expected(first, fourth):
    return [LABELS[0] + ': ' + first, LABELS[1] + ': ' + RECONFIRM, LABELS[2] + ': ' + EXTENSION,
            LABELS[3] + ': ' + fourth, LABELS[4] + ': ' + LINT]


def board(rows, alternate=False):
    lines = Lines()
    if alternate:
        lines.add('| Point | Title | Notes | Status |', '|:--|---|---|--:|')
        for task, status, note in rows:
            lines.add('| %s | Title | %s | %s |' % (task, note, status))
    else:
        lines.add('| Task | Title | Status | Notes |', '|---|---|---|---|')
        for task, status, note in rows:
            lines.add('| %s | Title | %s | %s |' % (task, status, note))
    return lines


def board_rows(prefix, alternate=False):
    """Eight tasks, one Complete in the Status column and the word Complete in another column of a second row."""
    rows = [(ident(prefix, 1), 'Complete', ''), (ident(prefix, 2), 'In progress', 'Complete soon'),
            (ident(prefix, 3), 'Blocked', ''), (ident(prefix, 4), 'Ready', ''), (ident(prefix, 5), 'Draft', ''),
            (ident(prefix, 6), 'Ready', ''), (ident(prefix, 7), 'Blocked', ''), (ident(prefix, 8), 'Ready', ''),
            (ident(prefix, 1), 'Complete', 'a repeated row')]
    if alternate:
        # An escaped pipe sits before the Status cell: splitting on every pipe would read the wrong cell.
        rows[0] = (ident(prefix, 1), 'Complete', 'x \\| y')
        rows[2] = (ident(prefix, 3), 'Blocked', 'a \\| Complete')
    return rows


def example_tables():
    """Whole example tables inside a fence and a comment, each with a Complete row that must not count."""
    rows = Lines('', 'Example:')
    rows.add(*fence('| Task | Title | Status |', '|---|---|---|', '| %s | x | Complete |' % ident('T', 90)))
    rows.add(*comment('| Task | Title | Status |', '|---|---|---|', '| %s | x | Complete |' % ident('T', 91)))
    return rows.rows


def rich_board(alternate=False):
    prefix = 'P' if alternate else 'T'
    lines = board(board_rows(prefix, alternate), alternate)
    lines.add(*example_tables())
    return lines.text()


def heading_questions():
    out = Lines('# Questions', '', 'A question was asked about %s in passing.' % ident('Q', 4))
    out.add('## %s %s One thing to settle' % (ident('Q', 1), DOT), '- the body mentions a question and %s' % ident('Q', 5))
    out.add(*fence('## %s %s example only' % (ident('Q', 2), DOT)))
    out.add(*comment('## %s %s hidden' % (ident('Q', 3), DOT)))
    out.add('## %s %s One thing to settle' % (ident('Q', 1), DOT), 'The same entry again counts once.')
    return out.text()


def table_questions():
    out = Lines('| ID | Question | Status |', '|---|---|---|', '| %s | Settle it | open |' % ident('Q', 1),
                '| see %s | not an id | open |' % ident('Q', 4), '| Settle it | %s | open |' % ident('Q', 5), '|', '')
    out.add(*fence('| %s | example |' % ident('Q', 2)))
    out.add(*comment('| %s | hidden |' % ident('Q', 3)))
    return out.text()


def rich_history(split=False):
    """Two budget packets, one no-progress packet and a repeat of the first; hidden packets in a fence and a
    comment. With split=True the packets sit in two texts, the repeat crossing both."""
    task = lambda n: ident('T', n)
    first = Lines('# History', '', '## 2026-01-01 %s session 1' % DOT,
                  'A task escalated, a no-progress stop was discussed and an extension was requested.')
    first.add(*packet(task(1), 3, 3, 'budget'))
    first.add(*packet(task(3), 1, 3, 'no-progress'))
    second = Lines('# History', '', '## 2026-01-02 %s session 2' % DOT)
    second.add(*packet(task(2), 2, 3, 'budget'))
    second.add(*packet(task(1), 3, 3, 'budget'))
    hidden = Lines()
    hidden.add(*fence(*packet(task(4), 1, 3, 'no-progress')))
    hidden.add(*comment(*packet(task(5), 1, 3, 'no-progress')))
    hidden.add('### State snapshot', '- Attempts: 1 (budget 3) %s reason: no-progress' % DOT, '## 2026-01-03')
    if split:
        return first.text(), second.text() + hidden.text()
    first.add(*second.rows[3:])
    first.add(*hidden.rows)
    return first.text(), None


def rich_files(alternate=False):
    files = {'task-board.md': rich_board(alternate),
             'questions.md': table_questions() if alternate else heading_questions()}
    archive, history = rich_history(split=alternate)
    if alternate:
        files['history-archive.md'] = archive
        files['history.md'] = history
    else:
        files['history.md'] = archive
    return files


RICH_LINES = expected('1.00 (questions=1, Complete=1)', '1 (escalation packets recorded: 3)')


def command_of(skill):
    template = (Path(skill) / 'references/retro.tmpl.md').read_text(encoding='utf-8')
    row = next(line for line in template.splitlines() if line.startswith('| Fluency metrics | `'))
    return row.split('`')[1]


def run_row(workspace, skill=INSTALL):
    command = command_of(skill)
    if 'scripts/fluency_metrics.py' not in command:
        raise AssertionError('the Fluency metrics command does not name the shipped script: ' + command)
    return subprocess.run(['sh', '-c', command.replace('<skill>', str(skill))], cwd=str(workspace),
                          capture_output=True, timeout=60, stdin=subprocess.DEVNULL)


def load_controlled_writing():
    path = INSTALL / 'scripts/controlled_writing.py'
    spec = importlib.util.spec_from_file_location('controlled_writing', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(self.temp.name).resolve()
        self.made = 0

    def workspace(self, files=None, eol='\n', links=None, folders=()):
        self.made += 1
        path = self.top / ('workspace%d' % self.made)
        path.mkdir()
        for name, data in (files or {}).items():
            raw = data if isinstance(data, bytes) else data.replace('\n', eol).encode('utf-8')
            (path / name).write_bytes(raw)
        for name, target in (links or {}).items():
            (path / name).symlink_to(target)
        for name in folders:
            (path / name).mkdir()
        return path

    def lines(self, files=None, skill=INSTALL, **options):
        process = run_row(self.workspace(files, **options), skill)
        self.assertEqual(process.stderr, b'')
        self.assertEqual(process.returncode, 0)
        self.assertTrue(process.stdout.endswith(b'\n'), process.stdout)
        found = process.stdout.decode('utf-8').split('\n')[:-1]
        self.assertEqual(len(found), 5, found)
        return found

    def tree(self, workspace):
        seen = {}
        for path in sorted(Path(workspace).rglob('*')):
            if path.is_symlink():
                seen[str(path)] = ('link', os.readlink(path))
            elif path.is_dir():
                seen[str(path)] = ('dir',)
            else:
                seen[str(path)] = ('file', path.read_bytes())
        return seen

    def audited(self, mode, workspace, *args):
        events = self.top / 'audit-events.json'
        if events.exists():
            events.unlink()
        environment = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'PYTHONDONTWRITEBYTECODE': '1'}
        process = subprocess.run([sys.executable, '-I', '-B', '-c', DRIVER, mode, str(events), str(SCRIPT)]
                                 + list(args), cwd=str(workspace), env=environment, capture_output=True,
                                 timeout=60, stdin=subprocess.DEVNULL)
        return process, json.loads(events.read_text())


class CountingFromRecordsTests(Base):
    def test_structured_records_give_the_counts_and_prose_and_hidden_text_add_nothing(self):
        self.assertEqual(self.lines(rich_files()), RICH_LINES)

    def test_a_second_layout_with_windows_line_endings_gives_the_same_lines(self):
        files = rich_files(alternate=True)
        self.assertIn('history-archive.md', files)
        self.assertEqual(self.lines(files), RICH_LINES)
        self.assertEqual(self.lines(files, eol='\r\n'), RICH_LINES)

    def test_the_ratio_rounds_half_up_to_two_decimals(self):
        pairs = ((1, 8), (3, 8), (5, 8), (7, 8), (1, 3), (2, 3), (1, 1), (0, 3), (12, 7), (25, 2), (199, 100))
        for questions, complete in pairs:
            with self.subTest(questions=questions, complete=complete):
                value = (Decimal(questions) / Decimal(complete)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                ids = [(ident('T', number + 1), 'Complete', '') for number in range(complete)]
                text = '# Questions\n' + ''.join('## %s %s Entry\n' % (ident('Q', number + 1), DOT)
                                                 for number in range(questions))
                found = self.lines({'task-board.md': board(ids).text(), 'questions.md': text, 'history.md': PLAIN_HISTORY})
                self.assertEqual(found, expected('%s (questions=%d, Complete=%d)' % (format(value, 'f'), questions,
                                                                                    complete), NO_PACKET))

    def test_an_empty_workspace_gives_five_lines_with_the_missing_record_reasons(self):
        self.assertEqual(self.lines(), expected('n/a: task-board.md: missing file', 'n/a: history.md: missing file'))

    def test_each_missing_or_unusable_record_gives_its_own_reason_for_the_first_line(self):
        complete = board([(ident('T', 1), 'Complete', '')]).text()
        questions = '# Questions\n## %s %s Entry\n' % (ident('Q', 1), DOT)
        no_status = '| Task | Title |\n|---|---|\n| %s | Complete |\n' % ident('T', 1)
        no_separator = '| Task | Status |\n| %s | Complete |\n' % ident('T', 1)
        lone_pipe = '| Task | Status |\n|\n| %s | Complete |\n' % ident('T', 1)
        prose = 'Status: Complete. Every task is Complete.\n'
        none_complete = board([(ident('T', 1), 'Draft', ''), (ident('X', 1), 'Complete', '')]).text()
        empty_table = board([]).text().rstrip('\n')
        cases = (
            ('questions missing', {'task-board.md': complete}, 'n/a: questions.md: missing file'),
            ('board missing', {'questions.md': questions}, 'n/a: task-board.md: missing file'),
            ('no status column', {'task-board.md': no_status, 'questions.md': questions},
             'n/a: task-board.md: no Status column'),
            ('header without separator', {'task-board.md': no_separator, 'questions.md': questions},
             'n/a: task-board.md: no Status column'),
            ('lone pipe line as separator', {'task-board.md': lone_pipe, 'questions.md': questions},
             'n/a: task-board.md: no Status column'),
            ('prose only', {'task-board.md': prose, 'questions.md': questions}, 'n/a: task-board.md: no Status column'),
            ('no complete row', {'task-board.md': none_complete, 'questions.md': questions},
             'n/a: task-board.md: no Complete task'),
            ('no rows', {'task-board.md': empty_table, 'questions.md': questions},
             'n/a: task-board.md: no Complete task'),
            ('board checked before questions: no Complete', {'task-board.md': none_complete},
             'n/a: task-board.md: no Complete task'),
            ('board checked before questions: no Status', {'task-board.md': no_status},
             'n/a: task-board.md: no Status column'),
        )
        for name, files, first in cases:
            with self.subTest(case=name):
                self.assertEqual(self.lines(dict(files, **{'history.md': PLAIN_HISTORY})), expected(first, NO_PACKET))

    def test_a_readable_questions_file_without_entries_is_a_recorded_zero(self):
        rows = [(ident('T', number), 'Complete', '') for number in (1, 2, 3)]
        found = self.lines({'task-board.md': board(rows).text(), 'questions.md': '# Questions\n\nNothing yet.\n',
                            'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=3)', NO_PACKET))
        found = self.lines({'task-board.md': board(rows).text(), 'questions.md': '', 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=3)', NO_PACKET))

    def test_a_status_cell_counts_only_when_it_equals_complete(self):
        text = Lines('| Task | Title | Status |', '|---|---|---|')
        text.add('| %s | x | Complete |' % ident('T', 1), '| %s | x | complete |' % ident('T', 2),
                 '| %s | x | Completed |' % ident('T', 3), '| %s | x | Complete (partly) |' % ident('T', 4),
                 '| %s | x | Incomplete |' % ident('T', 5), '|%s|x|   Complete   |' % ident('T', 6),
                 '| %s | Complete |' % ident('T', 7), '| %s | Complete | Draft |' % ident('T', 8),
                 '| %s | Complete | Complete |' % ident('T', 1) + ' ', '| %s | x | Draft |' % ident('T', 1),
                 '|%s|x|Complete|' % ident('T', 9))
        found = self.lines({'task-board.md': text.text(), 'questions.md': '# Questions\n', 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=3)', NO_PACKET))

    def test_each_table_reads_its_status_by_its_own_header(self):
        text = Lines('| Task | Status |', '|---|---|', '| %s | Complete |' % ident('T', 1),
                     '| %s | Draft |' % ident('T', 2), '', 'Prose between the tables.', '',
                     '| Point | Title | Status |', '|---|---|---|', '| %s | Complete | Draft |' % ident('P', 1),
                     '| %s | x | Complete |' % ident('P', 2), '| %s | x |' % ident('P', 3), '',
                     '| Task | Title |', '|---|---|', '| %s | Complete |' % ident('T', 4), '',
                     '| %s | x | Complete |' % ident('T', 5))
        found = self.lines({'task-board.md': text.text().rstrip('\n'), 'questions.md': '# Questions\n',
                            'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=2)', NO_PACKET))

    def test_a_task_row_needs_a_plain_task_or_point_identifier_in_its_first_cell(self):
        text = Lines('| Task | Status |', '|---|---|')
        text.add('| %s | Complete |' % ident('T', 1), '| %s | Complete |' % ident('X', 2),
                 '| %s | Complete |' % ident('TT', 3), '| %s extra | Complete |' % ident('T', 4),
                 '| T- | Complete |', '| T-A1-b | Complete |', '| P-a | Complete |', '| %s | Complete |' % ident('T', 1).lower(),
                 '| Task | Complete |')
        found = self.lines({'task-board.md': text.text(), 'questions.md': '# Questions\n', 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=3)', NO_PACKET))

    def test_a_duplicated_task_counts_once_whatever_its_other_rows_say(self):
        rows = [(ident('T', 1), 'Complete', ''), (ident('T', 1), 'Draft', ''), (ident('T', 2), 'Draft', ''),
                (ident('T', 2), 'Complete', '')]
        found = self.lines({'task-board.md': board(rows).text(), 'questions.md': '# Questions\n',
                            'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=2)', NO_PACKET))

    def test_question_headings_count_at_every_level_by_their_first_token(self):
        text = Lines()
        text.add('# %s a' % ident('Q', 1), '## %s a' % ident('Q', 2), '### %s a' % ident('Q', 3),
                 '#### %s a' % ident('Q', 4), '##### %s a' % ident('Q', 5), '###### %s a' % ident('Q', 6),
                 '####### %s seven marks are not a heading' % ident('Q', 7), '#%s no space' % ident('Q', 8),
                 '## Open question %s' % ident('Q', 9), '## %s lower case' % ident('Q', 10).lower(), '## Q- empty', '## Q-A1-b letters',
                 '##   %s   spaces around' % ident('Q', 11), '  ## %s indented' % ident('Q', 12),
                 '## %s: colon token' % ident('Q', 13))
        found = self.lines({'task-board.md': board([(ident('T', 1), 'Complete', '')]).text(),
                            'questions.md': text.text(), 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('8.00 (questions=8, Complete=1)', NO_PACKET))

    def test_a_question_counts_once_across_the_heading_and_table_layouts(self):
        text = Lines('## %s %s Entry' % (ident('Q', 1), DOT), '| ID | Question |', '|---|---|',
                     '| %s | Entry |' % ident('Q', 1), '| %s | Entry |' % ident('Q', 2),
                     '|%s|Entry' % ident('Q', 3), '| **%s** | Entry |' % ident('Q', 4))
        found = self.lines({'task-board.md': board([(ident('T', 1), 'Complete', '')]).text(),
                            'questions.md': text.text(), 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('3.00 (questions=3, Complete=1)', NO_PACKET))

    def test_fences_comments_and_snapshots_hide_their_entries_until_their_own_end(self):
        question = lambda number: '## %s %s Entry' % (ident('Q', number), DOT)
        text = Lines(question(1))
        text.add('````', question(90), '```', question(91), '````', question(2))
        text.add('~~~', question(92), '```', question(93), '~~~', question(3))
        text.add('   ```   ', question(94), '   ``` closing text', question(4))
        text.add('<!-- ' + question(95) + ' -->', question(5))
        text.add('  <!-- start', question(96), question(101), 'end --> trailing', question(6))
        text.add('text <!--', question(7), '-->')
        text.add('```text', question(100), '```', question(11))
        text.add('### State snapshot', '| %s | hidden |' % ident('Q', 97), question(8), '| %s | visible |' % ident('Q', 12))
        text.add('### STATE SNAPSHOT', '| %s | hidden |' % ident('Q', 98), '# ' + ident('Q', 9) + ' next heading')
        text.add('### Other heading', '| %s | visible |' % ident('Q', 10))
        text.add('```', question(99))
        found = self.lines({'task-board.md': board([(ident('T', 1), 'Complete', '')]).text(),
                            'questions.md': text.text(), 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('12.00 (questions=12, Complete=1)', NO_PACKET))

    def test_example_tables_and_snapshots_in_the_board_do_not_count(self):
        text = board([(ident('T', 1), 'Complete', '')])
        text.add(*example_tables())
        text.add('### State snapshot', '| Task | Title | Status |', '|---|---|---|', '| %s | x | Complete |' % ident('T', 92),
                 '## Next entry', '')
        text.add('~~~', '| Task | Title | Status |', '|---|---|---|', '| %s | x | Complete |' % ident('T', 93), '~~~')
        found = self.lines({'task-board.md': text.text(), 'questions.md': '# Questions\n', 'history.md': PLAIN_HISTORY})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=1)', NO_PACKET))

    def test_invalid_utf8_in_a_record_is_replaced_and_the_rest_still_counts(self):
        files = {'task-board.md': board([(ident('T', 1), 'Complete', '')]).text(),
                 'questions.md': b'# Questions\n\xff\xfe\n## ' + ident('Q', 1).encode() + b' Entry \xc3\n',
                 'history.md': PLAIN_HISTORY}
        self.assertEqual(self.lines(files), expected('1.00 (questions=1, Complete=1)', NO_PACKET))


class PacketTests(Base):
    def history_lines(self, history, archive=None, board_text=None):
        files = {'task-board.md': board_text or board([(ident('T', 1), 'Complete', '')]).text(),
                 'questions.md': '# Questions\n', 'history.md': history}
        if archive is not None:
            files['history-archive.md'] = archive
        return self.lines(files)[3]

    def test_a_history_without_a_packet_is_not_zero_even_when_the_prose_describes_stops(self):
        prose = Lines('# History', '', '## 2026-01-01 %s session 1' % DOT,
                      'The task escalated. A no-progress stop was recorded in prose. An extension was requested.',
                      '- Attempts: 3 (budget 3) %s reason: no-progress' % DOT, 'Escalation %s %s' % (EM, ident('T', 1)))
        for text in (PLAIN_HISTORY, prose.text()):
            self.assertEqual(self.history_lines(text), LABELS[3] + ': ' + NO_PACKET)

    def test_only_budget_packets_count_toward_the_total_and_never_as_stops_or_extensions(self):
        text = Lines('## 2026-01-01')
        text.add(*packet(ident('T', 1), 3, 3, 'budget'))
        text.add(*packet(ident('T', 2), 3, 3, 'budget'))
        files = {'task-board.md': board([(ident('T', 1), 'Complete', '')]).text(), 'questions.md': '# Questions\n',
                 'history.md': text.text()}
        found = self.lines(files)
        self.assertEqual(found, expected('0.00 (questions=0, Complete=1)', '0 (escalation packets recorded: 2)'))

    def test_a_packet_is_distinct_by_task_attempts_budget_and_reason_across_both_files(self):
        task = ident('T', 1)
        distinct = [packet(task, 1, 3, 'no-progress'), packet(ident('T', 2), 1, 3, 'no-progress'),
                    packet(task, 2, 3, 'no-progress'), packet(task, 1, 4, 'no-progress'), packet(task, 1, 3, 'budget')]
        history = Lines('## 2026-01-01')
        archive = Lines('## 2025-12-01')
        for rows in distinct:
            history.add(*rows)
        for rows in distinct[:3]:
            archive.add(*rows)
        self.assertEqual(self.history_lines(history.text(), archive.text()), LABELS[3] + ': 4 (escalation packets recorded: 5)')

    def test_a_packet_in_the_archive_alone_counts_and_a_missing_archive_changes_nothing(self):
        archive = Lines('## 2025-12-01')
        archive.add(*packet(ident('T', 1), 1, 3, 'no-progress'))
        self.assertEqual(self.history_lines(PLAIN_HISTORY, archive.text()), LABELS[3] + ': 1 (escalation packets recorded: 1)')

    def test_the_reason_line_belongs_to_the_nearest_heading_and_may_end_the_file(self):
        task = ident('T', 1)
        tail = Lines('## 2026-01-01', '### Escalation %s %s' % (EM, task), '', 'Retained observations:',
                     '- Attempts: 1 (budget 3) %s reason: no-progress' % DOT)
        self.assertEqual(self.history_lines(tail.text().rstrip('\n')), LABELS[3] + ': 1 (escalation packets recorded: 1)')
        self.assertEqual(self.history_lines(tail.text()), LABELS[3] + ': 1 (escalation packets recorded: 1)')
        stolen = Lines('## 2026-01-01')
        number = stolen.add('### Escalation %s %s' % (EM, task), '### Other heading',
                            '- Attempts: 1 (budget 3) %s reason: budget' % DOT)
        self.assertEqual(self.history_lines(stolen.text()),
                         LABELS[3] + ': n/a: history.md:%d: escalation packet without a reason line' % number)

    def test_the_first_valid_reason_line_names_the_packet(self):
        history = Lines('## 2026-01-01', '### Escalation %s %s' % (EM, ident('T', 1)),
                        '- Attempts: 1 (budget 3) %s reason: retry' % DOT,
                        '- Attempts: 2 (budget 3) %s reason: budget' % DOT,
                        '- Attempts: 3 (budget 3) %s reason: no-progress' % DOT)
        self.assertEqual(self.history_lines(history.text()), LABELS[3] + ': 0 (escalation packets recorded: 1)')

    def test_only_the_exact_packet_heading_makes_a_packet(self):
        reason = '- Attempts: 1 (budget 3) %s reason: no-progress' % DOT
        text = Lines('## 2026-01-01', '## Escalation %s %s' % (EM, ident('T', 1)), reason,
                     '#### Escalation %s %s' % (EM, ident('T', 2)), reason,
                     '### Escalation - %s' % ident('T', 3), reason, '### Escalation %s later' % EM, reason,
                     '### escalation %s %s' % (EM, ident('T', 4)), reason, reason, 'Escalation %s %s' % (EM, ident('T', 5)))
        self.assertEqual(self.history_lines(text.text()), LABELS[3] + ': ' + NO_PACKET)

    def test_a_packet_without_a_valid_reason_line_is_named_by_file_and_line(self):
        task = lambda number: ident('T', number)
        valid = packet(task(1), 1, 3, 'no-progress')
        for name, rows in (('no reason', ['text only']), ('unknown reason', ['- Attempts: 1 (budget 3) %s reason: retry' % DOT]),
                           ('no budget', ['- Attempts: 1 %s reason: budget' % DOT]),
                           ('no number', ['- Attempts: x (budget 3) %s reason: budget' % DOT]),
                           ('ascii dot', ['- Attempts: 1 (budget 3) . reason: budget']),
                           ('no bullet', ['Attempts: 1 (budget 3) %s reason: budget' % DOT])):
            with self.subTest(case=name):
                history = Lines('# History', '## 2026-01-01')
                history.add(*valid)
                number = history.add('### Escalation %s %s' % (EM, task(2)), *rows)
                history.add(*packet(task(3), 1, 3, 'budget'))
                self.assertEqual(self.history_lines(history.text()),
                                 LABELS[3] + ': n/a: history.md:%d: escalation packet without a reason line' % number)
        for eol in ('\n', '\r\n'):
            history = Lines('## 2026-01-01')
            first = history.add('### Escalation %s %s' % (EM, task(2)))
            history.add('### Escalation %s %s' % (EM, task(3)), '- Attempts: 1 (budget 3) %s reason: retry' % DOT)
            found = self.lines({'task-board.md': board([(task(1), 'Complete', '')]).text(), 'questions.md': '# Questions\n',
                                'history.md': history.text()}, eol=eol)
            self.assertEqual(found[3], LABELS[3] + ': n/a: history.md:%d: escalation packet without a reason line' % first)

    def test_the_archive_is_read_before_the_history_when_both_hold_a_faulty_packet(self):
        archive = Lines('# Archive', '## 2025-12-01')
        archive.add(*packet(ident('T', 1), 1, 3, 'budget'))
        first = archive.add('### Escalation %s %s' % (EM, ident('T', 2)))
        history = Lines('## 2026-01-01', '', '')
        history.add('### Escalation %s %s' % (EM, ident('T', 3)))
        self.assertEqual(self.history_lines(history.text(), archive.text()),
                         LABELS[3] + ': n/a: history-archive.md:%d: escalation packet without a reason line' % first)

    def test_a_reason_line_inside_a_fence_or_a_comment_is_not_a_reason(self):
        reason = '- Attempts: 1 (budget 3) %s reason: no-progress' % DOT
        for hidden in (fence(reason), comment(reason)):
            history = Lines('## 2026-01-01')
            number = history.add('### Escalation %s %s' % (EM, ident('T', 1)))
            history.add(*hidden)
            self.assertEqual(self.history_lines(history.text()),
                             LABELS[3] + ': n/a: history.md:%d: escalation packet without a reason line' % number)

    def test_reason_like_lines_in_a_snapshot_never_make_a_packet(self):
        history = Lines('## 2026-01-01', '### State snapshot', '- Attempts: 1 (budget 3) %s reason: no-progress' % DOT,
                        '## 2026-01-02')
        self.assertEqual(self.history_lines(history.text()), LABELS[3] + ': ' + NO_PACKET)

    def test_an_unreadable_archive_or_history_gives_its_own_reason(self):
        board_text = board([(ident('T', 1), 'Complete', '')]).text()
        packets = Lines('## 2026-01-01')
        packets.add(*packet(ident('T', 1), 1, 3, 'no-progress'))
        base = {'task-board.md': board_text, 'questions.md': '# Questions\n', 'history.md': packets.text()}
        found = self.lines(base, links={'history-archive.md': 'history.md'})
        self.assertEqual(found[3], LABELS[3] + ': n/a: history-archive.md: symbolic link')
        found = self.lines(base, folders=('history-archive.md',))
        self.assertEqual(found[3], LABELS[3] + ': n/a: history-archive.md: not a regular file')
        found = self.lines({'task-board.md': board_text, 'questions.md': '# Questions\n'}, folders=('history.md',))
        self.assertEqual(found[3], LABELS[3] + ': n/a: history.md: not a regular file')
        self.assertEqual(found[0], LABELS[0] + ': 0.00 (questions=0, Complete=1)')
        found = self.lines({'task-board.md': board_text, 'questions.md': '# Questions\n'},
                           links={'history.md': 'missing-target.md'})
        self.assertEqual(found[3], LABELS[3] + ': n/a: history.md: symbolic link')


class FixedLineTests(Base):
    def test_three_lines_stay_fixed_whatever_the_workspace_and_prose_say(self):
        prose = Lines('# History', '## 2026-01-01', 'We must reconfirm. The closing lint failed on the first try.',
                      'An extension was requested and a reconfirmation was recorded: 3 reconfirmations.',
                      'Lint: 2/9 failed. Extension requests: 4.')
        files = rich_files()
        files['history.md'] = files['history.md'] + prose.text()
        files['questions.md'] = files['questions.md'] + 'Extension requested. Reconfirm. Lint failed.\n'
        for text in (files, dict(rich_files(), **{'history.md': prose.text()})):
            found = self.lines(text)
            for index in (1, 2, 4):
                self.assertEqual(found[index], expected('', '')[index])
                self.assertNotRegex(found[index], '[0-9]')
        self.assertEqual(self.lines(files)[3], LABELS[3] + ': 1 (escalation packets recorded: 3)')

    def test_prose_with_the_key_words_and_no_record_adds_no_count(self):
        words = 'Question: is the task Complete? The escalation says Complete, question and escalation again.\n'
        found = self.lines({'task-board.md': words, 'questions.md': words, 'history.md': words})
        self.assertEqual(found, expected('n/a: task-board.md: no Status column', NO_PACKET))
        found = self.lines({'task-board.md': board([(ident('T', 1), 'Complete', 'question')]).text(),
                            'questions.md': words, 'history.md': words})
        self.assertEqual(found, expected('0.00 (questions=0, Complete=1)', NO_PACKET))
        for line in found:
            self.assertNotRegex(line.split(': ', 1)[1], r'^[1-9]')


class RefusedRecordTests(Base):
    def test_links_and_folders_are_refused_with_their_reason_and_the_other_lines_stay_whole(self):
        board_text = board([(ident('T', 1), 'Complete', '')]).text()
        questions = '## %s %s Entry\n' % (ident('Q', 1), DOT)
        packets = Lines('## 2026-01-01')
        packets.add(*packet(ident('T', 1), 1, 3, 'no-progress'))
        found = self.lines({'task-board.md': board_text, 'questions.md': questions, 'real-history.md': packets.text()},
                           links={'history.md': 'real-history.md'})
        self.assertEqual(found, expected('1.00 (questions=1, Complete=1)', 'n/a: history.md: symbolic link'))
        found = self.lines({'task-board.md': board_text, 'history.md': packets.text()}, folders=('questions.md',))
        self.assertEqual(found, expected('n/a: questions.md: not a regular file', '1 (escalation packets recorded: 1)'))
        found = self.lines({'questions.md': questions, 'history.md': packets.text(), 'real-board.md': board_text},
                           links={'task-board.md': 'real-board.md'})
        self.assertEqual(found, expected('n/a: task-board.md: symbolic link', '1 (escalation packets recorded: 1)'))
        found = self.lines({'questions.md': questions, 'history.md': packets.text()}, folders=('task-board.md',))
        self.assertEqual(found[0], LABELS[0] + ': n/a: task-board.md: not a regular file')


class UnreadableRecordTests(Base):
    def test_a_record_the_system_refuses_to_open_gives_the_system_message(self):
        workspace = self.workspace({'task-board.md': board([(ident('T', 1), 'Complete', '')]).text(),
                                    'questions.md': '# Questions\n', 'history.md': PLAIN_HISTORY})
        path = workspace / 'questions.md'
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)
        if os.access(str(path), os.R_OK):
            return
        process = run_row(workspace)
        found = process.stdout.decode('utf-8').split('\n')[:-1]
        self.assertEqual(found[0], LABELS[0] + ': n/a: questions.md: ' + os.strerror(errno.EACCES))
        self.assertEqual(found[3], LABELS[3] + ': ' + NO_PACKET)


class ScriptContractTests(Base):
    def rich_workspace(self):
        files = rich_files(alternate=True)
        files['AGENTS.md'] = 'Default loop budget: 3 attempts\n'
        return self.workspace(files)

    def test_an_argument_ends_in_one_usage_line_before_any_read(self):
        workspace = self.rich_workspace()
        for arguments in (('--help',), ('x',), ('x', 'y')):
            before = self.tree(workspace)
            process, record = self.audited('run', workspace, *arguments)
            self.assertEqual(process.returncode, 2, arguments)
            self.assertEqual((process.stdout, process.stderr), (b'', USAGE), arguments)
            self.assertEqual([path for path, _ in record['opened'] if not Path(path).is_absolute()], [], arguments)
            self.assertEqual(record['events'], [], arguments)
            self.assertEqual(self.tree(workspace), before)

    def test_a_run_opens_only_the_four_input_files_and_writes_and_spawns_nothing(self):
        workspace = self.rich_workspace()
        before = self.tree(workspace)
        process, record = self.audited('run', workspace)
        self.assertEqual((process.returncode, process.stderr), (0, b''))
        self.assertEqual(process.stdout.decode('utf-8').split('\n')[:-1], RICH_LINES)
        self.assertEqual(record['events'], [])
        relative = [(path, directory) for path, directory in record['opened'] if not Path(path).is_absolute()]
        self.assertEqual(sorted(path for path, _ in relative), sorted(INPUTS))
        self.assertFalse([path for path, directory in relative if directory])
        self.assertFalse([path for path, _ in record['opened'] if path.startswith(str(workspace))])
        self.assertEqual(self.tree(workspace), before)

    def test_a_run_over_an_empty_workspace_writes_and_spawns_nothing(self):
        workspace = self.workspace()
        process, record = self.audited('run', workspace)
        self.assertEqual((process.returncode, process.stderr), (0, b''))
        self.assertEqual(record['events'], [])
        self.assertEqual(self.tree(workspace), {})

    def test_importing_the_script_has_no_effect(self):
        workspace = self.rich_workspace()
        before = self.tree(workspace)
        process, record = self.audited('import', workspace)
        self.assertEqual((process.returncode, process.stdout, process.stderr), (0, b'', b''))
        self.assertEqual(record['events'], [])
        self.assertTrue(record['has_main'])
        self.assertEqual([path for path, _ in record['opened'] if not Path(path).is_absolute()], [])
        self.assertEqual(self.tree(workspace), before)

    def test_the_script_uses_the_standard_library_and_never_executes_program_text(self):
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        calls = [node.func.id for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                 and node.func.id in ('exec', 'eval', 'compile', '__import__')]
        self.assertEqual(calls, [])
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split('.')[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or '').split('.')[0])
        self.assertTrue(imported)
        self.assertLessEqual(imported, set(sys.stdlib_module_names))
        self.assertFalse(imported & {'subprocess', 'socket', 'ssl', 'urllib', 'http', 'shutil', 'tempfile', 'ctypes',
                                     'multiprocessing', 'asyncio', 'webbrowser', 'pathlib'})

    def test_an_install_holding_only_the_skill_files_runs_the_same_command(self):
        files = rich_files(alternate=True)
        reference = run_row(self.workspace(files))
        installed = self.top / 'installed'
        installed.mkdir()
        shutil.copy2(INSTALL / 'SKILL.md', installed / 'SKILL.md')
        for name in ('references', 'scripts'):
            shutil.copytree(INSTALL / name, installed / name, ignore=shutil.ignore_patterns('__pycache__'))
        self.assertEqual(sorted(path.name for path in installed.iterdir()), ['SKILL.md', 'references', 'scripts'])
        again = run_row(self.workspace(files), installed)
        self.assertEqual((again.returncode, again.stderr, again.stdout),
                         (reference.returncode, reference.stderr, reference.stdout))
        self.assertEqual(again.stdout.decode('utf-8').split('\n')[:-1], RICH_LINES)

    def test_two_runs_over_one_workspace_give_identical_bytes(self):
        workspace = self.rich_workspace()
        first = run_row(workspace)
        second = run_row(workspace)
        self.assertEqual((first.returncode, first.stdout, first.stderr), (second.returncode, second.stdout, second.stderr))
        self.assertTrue(first.stdout)


class ShippedTextTests(unittest.TestCase):
    def guide_block(self):
        lines = GUIDE.read_text(encoding='utf-8').split('\n')
        starts = [index for index, line in enumerate(lines) if line.startswith('- **Fluency metrics**')]
        self.assertEqual(len(starts), 1)
        self.assertTrue(lines[starts[0] - 1].startswith('- **History growth**'), lines[starts[0] - 1][:40])
        block = [lines[starts[0]]]
        for line in lines[starts[0] + 1:]:
            if not line.startswith('  - '):
                break
            block.append(line)
        return block

    def test_the_template_row_follows_the_last_row_and_holds_the_command_and_the_five_metrics(self):
        template = TEMPLATE.read_text(encoding='utf-8')
        lines = template.splitlines()
        rows = [line for line in lines if line.startswith('| Fluency metrics |')]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(len(re.split(r'(?<!\\)\|', row)), 5)
        spans = re.findall(r'`([^`]*)`', row)
        self.assertEqual(spans[0], COMMAND)
        for span in spans:
            self.assertNotIn('|', span)
        self.assertTrue(row.endswith('| {{...}} |'))
        for label in LABELS:
            self.assertIn(label, row)
        self.assertIn('script consent', row)
        self.assertIn('declined, missing or changed script', row)
        self.assertIn('n/a', row)
        previous = lines[lines.index(row) - 1]
        self.assertTrue(previous.startswith('| **Totals and recommendations** |'), previous[:40])
        self.assertEqual(command_of(INSTALL), COMMAND)

    def test_the_guide_bullet_holds_every_required_element_and_one_sub_bullet_per_metric(self):
        block = self.guide_block()
        self.assertEqual(len(block), 6)
        bullet = block[0]
        for phrase in ('python3 -I <skill>/scripts/fluency_metrics.py', 'no arguments', "owner's authorization",
                       'script consent', 'sha256', 'manifest row', 'n/a: script not authorized', 'n/a: script missing',
                       'n/a: script hash differs from the manifest', 'no case reports zero', 'fenced blocks',
                       'HTML comments', '`### State snapshot` blocks', 'no rule, gate or threshold reads them'):
            self.assertIn(phrase, bullet, phrase)
        records = {
            LABELS[0]: ('questions.md', 'task-board.md', 'Status', 'entries only', 'recorded there'),
            LABELS[1]: ('no record states a reconfirmation',),
            LABELS[2]: ('no record states an extension request',),
            LABELS[3]: ('history-archive.md', 'history.md', 'reason: no-progress', 'lower bound', 'recorded packets only'),
            LABELS[4]: ('no record keeps the first closing-lint result',),
        }
        for label, phrases in records.items():
            matching = [line for line in block[1:] if line.startswith('  - **%s**' % label)]
            self.assertEqual(len(matching), 1, label)
            for phrase in phrases:
                self.assertIn(phrase, matching[0], (label, phrase))
        self.assertNotIn('AGENTS.md', ''.join(block))

    def test_the_scripts_manifest_lists_the_script_once_after_the_attempts_row(self):
        lines = README.read_text(encoding='utf-8').split('\n')
        rows = [index for index, line in enumerate(lines) if line.startswith('| [fluency_metrics.py](fluency_metrics.py) | ')]
        self.assertEqual(len(rows), 1)
        self.assertRegex(lines[rows[0]], r'^\| \[fluency_metrics\.py\]\(fluency_metrics\.py\) \| `[0-9a-f]{64}` \|$')
        self.assertTrue(lines[rows[0] - 1].startswith('| [attempts_over_budget.py](attempts_over_budget.py) | '))

    def test_every_added_guide_sentence_obeys_the_controlled_writing_rules(self):
        module = load_controlled_writing()
        block = self.guide_block()
        self.assertEqual(module.findings('\n'.join(block), 'en'), [])
        for line in block:
            self.assertEqual(module.findings(line, 'en'), [], line)
        sentences = [part for line in block for part in re.split(r'(?<=[.;:])\s+', re.sub('`[^`]*`', ' ', line))]
        self.assertGreater(len(sentences), 10)
        for sentence in sentences:
            self.assertLessEqual(len(sentence.split()), 25, sentence)


if __name__ == '__main__':
    unittest.main()
