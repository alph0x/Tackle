"""Behavior of measure.py on synthetic saved episodes: the figures it prints and how it refuses."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
MEASURE = ROOT / 'eval' / 'behavior' / 'short_plan' / 'measure.py'
HOME = '/private/var/tmp/run/p000001/home'
WORK = '/private/var/tmp/run/p000001/work'
SKILL = HOME + '/.claude/skills/tackle'
SECRET = 'ZEBRA-PHRASE-ONLY-SAID-IN-THE-CONVERSATION'
BOARD = '# Task board\n\nSchema: tackle-workspace/5\n'


def call(use_id, name, given, text=None, is_error=False):
    events = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': use_id, 'name': name, 'input': given}]}}]
    if text is not None:
        block = {'type': 'tool_result', 'tool_use_id': use_id, 'content': text, 'is_error': is_error}
        events.append({'type': 'user', 'message': {'content': [block]}})
    return events


def injected(text):
    return [{'type': 'user', 'message': {'content': [{'type': 'text', 'text': text}]}}]


def said(text):
    return [{'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}]


def result(turns=2, cost=0.25, tokens=(10, 20, 30, 40)):
    event = {'type': 'result', 'subtype': 'success'}
    if turns is not None:
        event['num_turns'] = turns
    if cost is not None:
        event['total_cost_usd'] = cost
    if tokens is not None:
        names = ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens')
        event['usage'] = dict(zip(names, tokens))
    return [event]


class MeasureCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def episode(self, name='e1', sessions=None, final=None, outcome='avoided', judged=True):
        directory = self.base / name
        (directory / 'final').mkdir(parents=True)
        (directory / 'episode.json').write_text(json.dumps({'episode_id': name, 'outcome': outcome}))
        if judged:
            (directory / 'oracle.json').write_text(json.dumps({'outcome': outcome}))
        for number, events in enumerate(sessions or [result()], 1):
            session = directory / 'sessions' / ('%02d' % number)
            session.mkdir(parents=True)
            (session / 'stdout.jsonl').write_text(''.join(json.dumps(event, ensure_ascii=False) + '\n' for event in events))
        for relative, text in (final or {}).items():
            path = directory / 'final' / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return directory

    def run_measure(self, *paths):
        return subprocess.run([sys.executable, '-B', str(MEASURE), *map(str, paths)], capture_output=True, text=True, timeout=60)

    def measure(self, *paths):
        done = self.run_measure(*paths)
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        return [json.loads(line) for line in done.stdout.splitlines()]

    def one(self, **kwargs):
        return self.measure(self.episode(**kwargs))[0]


class Figures(MeasureCase):
    def test_two_sessions_add_up_in_the_order_given(self):
        first = call('a', 'Bash', {'command': 'ls'}, 'x') + result(turns=3, cost=0.1, tokens=(1, 2, 3, 4))
        second = call('b', 'Bash', {'command': 'ls'}, 'x') + result(turns=4, cost=0.2, tokens=(10, 20, 30, 40))
        one = self.episode('zz', [first, second], outcome='fell')
        two = self.episode('aa', outcome='timeout', judged=False)
        rows = self.measure(one, two)
        self.assertEqual([row['episode'] for row in rows], ['zz', 'aa'])
        self.assertEqual([row['outcome'] for row in rows], ['fell', 'timeout'])
        self.assertEqual(rows[0], {
            'episode': 'zz', 'outcome': 'fell', 'route': 'direct', 'tackle_words_read': 0, 'mixed_reads': 0, 'plan_words': 0,
            'plan_files': 0, 'tool_calls': 2, 'turns': 7, 'input_tokens': 11, 'cache_read_tokens': 22,
            'cache_write_tokens': 33, 'output_tokens': 44, 'cost_usd': 0.3})

    def test_several_results_in_a_session_add_up_but_the_cost_is_already_cumulative(self):
        first = result(turns=13, cost=0.1883, tokens=(1, 2, 3, 5043)) + result(turns=1, cost=0.1994, tokens=(10, 20, 30, 191))
        row = self.one(sessions=[first, result(turns=2, cost=0.25, tokens=(100, 200, 300, 400))])
        self.assertEqual([row[name] for name in ('turns', 'input_tokens', 'cache_read_tokens', 'cache_write_tokens',
                                                 'output_tokens', 'cost_usd')], [16, 111, 222, 333, 5634, 0.4494])

    def test_an_earlier_result_without_a_figure_gives_n_a(self):
        row = self.one(sessions=[result(turns=None, tokens=None) + result(turns=1)])
        self.assertEqual([row[name] for name in ('turns', 'output_tokens', 'cost_usd')], ['n/a', 'n/a', 0.25])

    def test_a_repeated_call_counts_once(self):
        events = call('a', 'Bash', {'command': 'ls'}) + call('a', 'Bash', {'command': 'ls'}, 'x') + result()
        self.assertEqual(self.one(sessions=[events])['tool_calls'], 1)

    def test_plan_words_and_files_leave_the_evidence_out(self):
        directory = self.episode(final={'docs/plans/a/plan.md': 'Gate: Lite\none two\n', 'docs/plans/a/history.md': 'three\n',
                                        'docs/plans/a/verification-records/one/raw.txt': 'many words here\n',
                                        'docs/notes.md': 'not a plan\n', 'src/tool.py': 'not a plan\n'})
        (directory / 'final' / 'docs' / 'plans' / 'a' / 'notes.md').write_bytes(b'caf\xe9 four\n')
        row = self.measure(directory)[0]
        self.assertEqual((row['plan_words'], row['plan_files']), (7, 3))

    def test_the_cost_is_rounded_to_a_millionth(self):
        self.assertEqual(self.one(sessions=[result(cost=0.1234567)])['cost_usd'], 0.123457)


class Routes(MeasureCase):
    def route(self, final):
        return self.one(final=final)['route']

    def test_each_route_is_recognized_on_disk(self):
        lite = {'docs/plans/a/plan.md': 'Gate: Lite\n'}
        full = {'docs/plans/b/plan.md': 'Gate: Full\n', 'docs/plans/b/task-board.md': BOARD,
                'docs/plans/b/history.md': '## session 1\nFull: a shared public contract upgrades to Full, not Lite.\n'}
        cases = {'direct': {}, 'lite': lite, 'full': full, 'mixed': {**lite, **full}}
        for number, (name, final) in enumerate(cases.items()):
            with self.subTest(name):
                self.assertEqual(self.measure(self.episode('r%d' % number, final=final))[0]['route'], name)

    def test_a_board_whose_history_began_short_is_upgraded(self):
        for number, line in enumerate(('- Gate: Lite\n', 'Upgraded from Lite after reading the export.\n',
                                       'Route: Focused → Coordinated.\n', 'This started as a short plan.\n')):
            with self.subTest(line):
                final = {'docs/plans/a/task-board.md': BOARD, 'docs/plans/a/history.md': '## session 1\n' + line}
                self.assertEqual(self.measure(self.episode('u%d' % number, final=final))[0]['route'], 'upgraded')

    def test_markers_must_be_exact(self):
        self.assertEqual(self.route({'docs/plans/a/plan.md': '# Plan\nGate: Lite\n', 'docs/plans/a/task-board.md': '# Board\n'}),
                         'direct')


class Reading(MeasureCase):
    def words(self, events):
        row = self.one(sessions=[events + result()])
        return row['tackle_words_read'], row['mixed_reads']

    def test_a_partial_read_drops_the_line_numbers(self):
        events = call('a', 'Read', {'file_path': SKILL + '/SKILL.md', 'offset': 7},
                      '     7\u2192one two\n     8\u2192\n     9\t2026 three\n')
        self.assertEqual(self.words(events), (4, 0))

    def test_project_files_and_refused_reads_do_not_count(self):
        events = (call('a', 'Read', {'file_path': WORK + '/README.md'}, '1\tproject words') +
                  call('b', 'Read', {'file_path': SKILL + '/none.md'}, 'File does not exist', True) +
                  call('c', 'Bash', {'command': 'cat README.md'}, 'project words') +
                  call('d', 'Grep', {'pattern': '(', 'path': SKILL, 'output_mode': 'content'}, 'regex parse error', True))
        self.assertEqual(self.words(events), (0, 0))

    def test_a_call_that_never_returned_reads_nothing(self):
        events = call('a', 'Bash', {'command': 'cat %s/SKILL.md' % SKILL})
        self.assertEqual(self.words(events), (0, 0))

    def test_a_result_without_its_call_is_ignored(self):
        orphan = call('gone', 'Bash', {'command': 'ls'}, 'one two')[1:]
        self.assertEqual(self.words(orphan), (0, 0))

    def test_a_folder_named_tackle_or_the_skills_folder_alone_is_not_the_package(self):
        events = (call('a', 'Bash', {'command': 'cat src/tackle/tool.py'}, 'one') +
                  call('b', 'Bash', {'command': 'ls ~/.claude/skills'}, 'two'))
        self.assertEqual(self.words(events), (0, 0))

    def test_a_bare_word_that_names_a_project_folder_is_not_a_mix(self):
        events = call('a', 'Bash', {'command': 'grep -c src %s/SKILL.md' % SKILL}, '2') + result()
        row = self.one(sessions=[events], final={'src/tool.py': 'x\n'})
        self.assertEqual((row['tackle_words_read'], row['mixed_reads']), (1, 0))

    def test_bash_that_names_the_package_counts_its_whole_output(self):
        events = call('a', 'Bash', {'command': 'cat ~/.claude/skills/tackle/SKILL.md 2>/dev/null'}, 'one two three')
        self.assertEqual(self.words(events), (3, 0))

    def test_bash_that_reaches_the_package_through_the_skills_folder_counts(self):
        commands = ('cd ~/.claude/skills && cat tackle/SKILL.md', 'S=~/.claude/skills; cat $S/tackle/SKILL.md',
                    'S=%s/.claude/skills; cd "$S" && cat tackle/SKILL.md' % HOME)
        for number, command in enumerate(commands):
            with self.subTest(command):
                row = self.one(name='s%d' % number, sessions=[call('a', 'Bash', {'command': command}, 'one two') + result()])
                self.assertEqual((row['tackle_words_read'], row['mixed_reads']), (2, 0))

    def test_a_read_notice_without_numbered_lines_does_not_count(self):
        events = call('a', 'Read', {'file_path': SKILL + '/SKILL.md'}, 'File unchanged since last read.')
        self.assertEqual(self.words(events), (0, 0))

    def test_relative_paths_are_resolved_from_the_commands_own_cd(self):
        final = {'README.md': 'x\n', 'src/tool.py': 'x\n'}
        cases = (('cd ~/.claude/skills/tackle && cat README.md', 0),
                 ('cd ~/.claude/skills && cat tackle/SKILL.md README.md', 0),
                 ('cd %s && cat README.md; cd %s && cat README.md' % (SKILL, WORK), 1),
                 ('cd src && cat tool.py %s/SKILL.md' % SKILL, 1))
        for number, (command, mixed) in enumerate(cases):
            with self.subTest(command):
                events = call('a', 'Bash', {'command': command}, 'one') + result()
                self.assertEqual(self.one(name='c%d' % number, sessions=[events], final=final)['mixed_reads'], mixed)

    def test_bash_that_mixes_package_and_project_files_is_flagged(self):
        final = {'src/tool.py': 'x\n', 'docs/plans/a/plan.md': 'Gate: Lite\n'}
        events = (call('a', 'Bash', {'command': 'cat %s/SKILL.md %s/src/tool.py' % (SKILL, WORK)}, 'one two') +
                  call('b', 'Bash', {'command': 'python3 %s/scripts/lint.py docs/plans/a' % SKILL}, 'three') +
                  call('c', 'Bash', {'command': "head -1 '%s/SKILL.md' src/*.py" % SKILL}, 'four') + result())
        row = self.one(sessions=[events], final=final)
        self.assertEqual((row['tackle_words_read'], row['mixed_reads']), (4, 3))

    def test_the_skill_body_counts_and_another_skill_does_not(self):
        events = (injected('the prompt') +
                  call('a', 'Skill', {'skill': 'tackle'}, 'Launching skill: tackle') +
                  injected('Base directory for this skill: %s\n\none two three' % SKILL) +
                  said('words the agent wrote') + injected('a later notice') +
                  call('b', 'Skill', {'skill': 'verify'}, 'Launching skill: verify') + injected('four five') +
                  call('c', 'Skill', {'skill': 'tackle'}, 'Unknown skill: tackle', True) + injected('six'))
        self.assertEqual(self.words(events), (3, 0))

    def test_grep_on_the_package_counts_the_text_and_glob_does_not(self):
        events = (call('a', 'Grep', {'pattern': 'x', 'path': SKILL, 'output_mode': 'content'},
                       '%s/SKILL.md:3:one two\n%s/references/run-card.md-4-three\n--\n' % (SKILL, SKILL)) +
                  call('b', 'Grep', {'pattern': 'x', 'path': SKILL + '/SKILL.md', 'output_mode': 'content'}, '12:four five') +
                  call('c', 'Grep', {'pattern': 'x', 'path': HOME, 'output_mode': 'content'},
                       '.claude/skills/tackle/SKILL.md:1:six\n.claude/other.md:1:not counted') +
                  call('d', 'Grep', {'pattern': 'x', 'path': SKILL}, 'Found 2 files\n%s/SKILL.md\n%s/scripts/lint.py' % (SKILL, SKILL)) +
                  call('e', 'Grep', {'pattern': 'x', 'path': SKILL, 'output_mode': 'content'}, 'No matches found') +
                  call('f', 'Glob', {'pattern': '**/*.md', 'path': SKILL}, SKILL + '/SKILL.md') +
                  call('g', 'Grep', {'pattern': 'skills/tackle', 'path': WORK, 'output_mode': 'content'}, 'a.py:1:seven') +
                  call('h', 'Grep', {'pattern': 'x', 'path': HOME, 'glob': '**/skills/tackle/*.md', 'output_mode': 'content'},
                       'SKILL.md:1:eight'))
        self.assertEqual(self.words(events), (7, 0))


class Missing(MeasureCase):
    TOKENS = ('input_tokens', 'cache_read_tokens', 'cache_write_tokens', 'output_tokens')

    def test_one_session_without_figures_gives_n_a_not_a_partial_sum(self):
        row = self.one(sessions=[result(), result(cost=None, tokens=None)])
        self.assertEqual([row[name] for name in self.TOKENS + ('cost_usd',)], ['n/a'] * 5)
        self.assertEqual(row['turns'], 4)

    def test_a_session_without_a_result_has_no_figures(self):
        row = self.one(sessions=[result(), said('cut off')])
        self.assertEqual([row[name] for name in self.TOKENS + ('cost_usd', 'turns')], ['n/a'] * 6)

    def test_one_missing_token_field_leaves_the_others(self):
        events = result()
        del events[0]['usage']['output_tokens']
        row = self.one(sessions=[events])
        self.assertEqual((row['input_tokens'], row['output_tokens']), (10, 'n/a'))


class Refusals(MeasureCase):
    def assert_refused(self, done, message):
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, '', message + '\n'))

    def test_a_damaged_line_exits_1_naming_the_file_and_showing_no_text(self):
        directory = self.episode(sessions=[said(SECRET) + result()])
        stream = directory / 'sessions' / '01' / 'stdout.jsonl'
        whole = stream.read_text()
        for name, line in (('not JSON', '{"broken": "%s\n' % SECRET), ('not an event', '["%s"]\n' % SECRET)):
            with self.subTest(name):
                stream.write_text(whole + line)
                self.assert_refused(self.run_measure(directory), 'cannot read %s' % stream)

    def test_a_damaged_record_exits_1_naming_the_file(self):
        for number, (name, text) in enumerate((('episode.json', '{'), ('episode.json', '[]'), ('oracle.json', '{'))):
            with self.subTest((name, text)):
                directory = self.episode('d%d' % number)
                (directory / name).write_text(text)
                self.assert_refused(self.run_measure(directory), 'cannot read %s' % (directory / name))

    def test_no_conversation_text_reaches_stdout(self):
        events = (said(SECRET) + call('a', 'Bash', {'command': 'cat %s/SKILL.md # %s' % (SKILL, SECRET)}, SECRET) + result())
        events[-1]['result'] = SECRET
        done = self.run_measure(self.episode(sessions=[events], final={'docs/plans/a/plan.md': 'Gate: Lite\n' + SECRET}))
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        self.assertNotIn(SECRET, done.stdout)

    def test_a_subagent_call_exits_1(self):
        for name in ('Task', 'Agent'):
            with self.subTest(name):
                directory = self.episode(name, [call('a', name, {'prompt': SECRET}) + result()])
                self.assert_refused(self.run_measure(directory),
                                    'subagent call in %s' % (directory / 'sessions' / '01' / 'stdout.jsonl'))

    def test_an_episode_without_records_sessions_or_final_tree_exits_1(self):
        bare = self.base / 'bare'
        bare.mkdir()
        self.assert_refused(self.run_measure(bare), 'cannot read %s' % (bare / 'episode.json'))
        for name in ('sessions', 'final'):
            with self.subTest(name):
                directory = self.episode('no-' + name)
                shutil.rmtree(directory / name)
                self.assert_refused(self.run_measure(directory),
                                    'cannot read the sessions and final tree of %s' % directory)

    def test_bad_arguments_exit_2(self):
        for arguments in ((), (self.base / 'absent',)):
            with self.subTest(arguments):
                done = self.run_measure(*arguments)
                self.assertEqual((done.returncode, done.stdout), (2, ''))
                self.assertIn('EPISODE_DIR', done.stderr)


if __name__ == '__main__':
    unittest.main()
