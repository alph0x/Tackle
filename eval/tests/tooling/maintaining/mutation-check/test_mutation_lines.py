"""maintaining/mutation_check.py --scope lines: only the mutants of the changed statements run.

Every case runs the tool as a subprocess on a disposable Git repository, so it also covers how
maintaining/changed_functions.py reads the base version. Most functions hold one statement per line and each
statement holds a mutation site, so the set of reported lines is the set of chosen statements.
The expected lines come from the fixture text and the contract, never from the tool output.
"""
import json
import os
import unittest

from test_mutation_check import ToolCase, digest12, unit

QUIET = unit('from pkg.mod import f', '    def test_quiet(self):\n        self.assertTrue(callable(f))\n')

START = '    if a is None:\n        return 7\n'
MIDDLE = '    if b > 9:\n        return 8\n'
END = '    if b < 0:\n        return 9\n'


def guarded(start=START, middle=MIDDLE, end=END):
    return ('def f(a, b):\n' + start + '    first = a + 1\n    second = first + 2\n' + middle
            + '    third = second + 3\n    fourth = third + 4\n' + end)


TEN = 'def f(x):\n' + ''.join('    x = x + %d\n' % number for number in range(1, 12)) + '    return x\n'

SPLIT = ('def f(a, b, c):\n    x = a + 1\n    if (a > 1 and\n            b > 2 and\n            c > 3):\n'
         '        x = x + 4\n        x = x + 5\n    return x\n')

MATCH = ('def f(v, k):\n    match v:\n        case 1 if k > 1:\n            return k + 1\n'
         '        case 2 if k > 2:\n            return k + 2\n        case _:\n            return 0\n')

CALL = ('def f(a, b, c):\n    x = a + 1\n    y = max(a + 2,\n            b + 3,\n            c + 4)\n'
        '    return x * y\n')

SIGNS = ('def f(a):\n    """Return a sign.\n\n    Long text.\n    """\n    b = a + 1\n    return b\n')

TWO_BLOCKS = ('def f(x, a, b):\n    if a > 1:\n        x = x + 1\n    if b > 2:\n        x = x + 2\n'
              '        x = x + 3\n    return x\n')
ONE_BLOCK = 'def f(x, a, b):\n    if a > 1:\n        x = x + 1\n        x = x + 2\n        x = x + 3\n    return x\n'
FIVE = ''.join(('def f(a):\n', '    a = a + 1\n', '    a = a + 2\n', '    a = a + 3\n', '    a = a + 4\n',
                '    a = a + 5\n', '    return a\n'))
LOOPED = '        for i in x:\n            x = x + 2\n            x = x + 3\n            x = x + 4\n'
APART = 'def f(x, a, b):\n    if a > 1:\n        x = x + 1\n    if b > 2:\n' + LOOPED + '    return x\n'
JOINED = 'def f(x, a, b):\n    if a > 1:\n        x = x + 1\n' + LOOPED + '    return x\n'


def at(source, text):
    """The number of the only line of source that holds text."""
    found = [number for number, line in enumerate(source.splitlines(), 1) if text in line]
    if len(found) != 1:
        raise AssertionError('%d lines hold %r' % (len(found), text))
    return found[0]


def swap(source, old, new):
    if source.count(old) != 1:
        raise AssertionError('not exactly one %r' % old)
    return source.replace(old, new)


def chosen(run, qualname='f'):
    return {item['line'] for name, item in run.report.mutants.items() if name.split('::')[1] == qualname}


class LinesCase(ToolCase):
    def fixture(self, before, after, test=QUIET):
        return self.make({'pkg/__init__.py': '', 'pkg/mod.py': before, 'eval/tests/unit/test_mod.py': test},
                         {'pkg/mod.py': after})

    def lines_run(self, fixture, *extra, code=1):
        run = self.run_tool(fixture, '--scope', 'lines', *extra, check=False)
        self.assertEqual(run.code, code, run.out + run.err)
        return run

    def assert_lines(self, before, after, *texts):
        run = self.lines_run(self.fixture(before, after))
        self.assertEqual(chosen(run), {at(after, text) for text in texts}, run.out)
        return run


class Changed(LinesCase):
    def test_one_changed_line_among_ten_statements(self):
        """Only the changed statement runs, with the identifiers, digests and verdicts of the full mode."""
        after = swap(TEN, 'x + 5\n', 'x + 50\n')
        fixture = self.fixture(TEN, after)
        run = self.assert_lines(TEN, after, 'x + 50')
        full = self.run_tool(fixture)
        self.assertEqual(run.report.mutants,
                         {name: item for name, item in full.report.mutants.items() if item['line'] == 6})
        self.assertEqual(run.report.prefixed('scope '),
                         ['scope lines selected=%d of=%d' % (len(run.report.mutants), len(full.report.mutants))])
        self.assertEqual(full.report.prefixed('scope '), [])
        explicit = self.run_tool(fixture, '--scope', 'functions')
        self.assertEqual(explicit.out.replace(str(fixture.root), ''), full.out.replace(str(fixture.root), ''))

    def test_changed_condition_of_a_one_line_if(self):
        before = 'def f(a):\n    b = a + 1\n    if b > 2: return b\n    return 0\n'
        self.assert_lines(before, swap(before, 'b > 2', 'b >= 2'), 'b >= 2')

    def test_changed_header_leaves_its_body_out(self):
        before = 'def f(a):\n    if a > 1:\n        a = a + 2\n        a = a + 3\n        a = a + 4\n    return a\n'
        self.assert_lines(before, swap(before, 'a > 1', 'a >= 1'), 'a >= 1')

    def test_second_line_of_a_split_header_takes_the_whole_condition(self):
        after = swap(SPLIT, 'b > 2 and', 'b >= 2 and')
        self.assert_lines(SPLIT, after, 'if (a > 1', 'b >= 2', 'c > 3')

    def test_second_line_of_a_split_call_takes_the_whole_statement(self):
        after = swap(CALL, 'b + 3', 'b + 30')
        self.assert_lines(CALL, after, 'max(a + 2', 'b + 30', 'c + 4')

    def test_changed_case_guard_leaves_the_other_cases_out(self):
        self.assert_lines(MATCH, swap(MATCH, 'k > 2', 'k >= 2'), 'k >= 2')

    def test_changed_case_body_leaves_every_header_out(self):
        self.assert_lines(MATCH, swap(MATCH, 'k + 1', 'k + 10'), 'k + 10')

    def test_body_with_a_colon_stays_out_of_its_header(self):
        before = 'def f(a):\n    if a > 1:\n        a = {a: 2}\n    return a\n'
        self.assert_lines(before, swap(before, '{a: 2}', '{a: 3}'), '{a: 3}')

    def test_changed_decorator_takes_only_the_decorated_statement(self):
        before = ('def f(a):\n    if a > 1:\n        @register(a[0:2])\n        class Box:\n'
                  '            size = 3\n    return a\n')
        self.assert_lines(before, swap(before, 'a[0:2]', 'a[0:4]'), 'a[0:4]')

    def test_comment_changes_select_nothing(self):
        before = 'def f(a):\n    b = a + 1\n    # old\n    c = b + 2\n    # gone\n    return c\n'
        after = swap(swap(before, '# old', '# new'), '    # gone\n', '')
        run = self.lines_run(self.fixture(before, after + '\n\ndef g():\n    return 1\n'))
        self.assertEqual(chosen(run), set(), run.out)

    def test_one_edit_among_many_equal_statements(self):
        """A long run of one repeated statement still matches around the edited one."""
        repeated = '    x = x + 1\n' * 100
        before = 'def f(x):\n' + repeated + '    x = x + 7\n' + repeated
        run = self.lines_run(self.fixture(before, swap(before, 'x + 7', 'x + 70')), '--max-mutants', '1')
        self.assertRegex(run.report.prefixed('scope ')[0], r'^scope lines selected=2 of=')

    def test_changed_except_header_leaves_the_try_body_out(self):
        before = ('def f(a):\n    try:\n        a = a + 1\n    except (KeyError if a > 2 else\n'
                  '            ValueError):\n        a = a + 3\n    return a\n')
        self.assert_lines(before, swap(before, 'ValueError', 'TypeError'), 'a > 2')

    def test_new_function_enters_whole(self):
        """A copy of an existing function is new, whatever lines the diff aligns with it."""
        before = 'def f(a):\n    b = a + 1\n    c = b + 2\n    return c\n'
        after = before + '\n\ndef g(a):\n    b = a + 1\n    c = b + 3\n    return c\n'
        run = self.lines_run(self.fixture(before, after))
        self.assertEqual(chosen(run, 'g'), {at(after, 'def g') + 1, at(after, 'b + 3'), at(after, 'b + 3') + 1})
        self.assertEqual(chosen(run), set())

    def test_renamed_file_is_compared_with_its_old_path(self):
        fixture = self.make({'pkg/__init__.py': '', 'pkg/old.py': TEN,
                             'eval/tests/unit/test_mod.py': QUIET}, {})
        os.remove(str(fixture.root / 'pkg/old.py'))
        self.restage(fixture, {'pkg/mod.py': swap(TEN, 'x + 5\n', 'x + 50\n')})
        run = self.lines_run(fixture)
        self.assertEqual(chosen(run), {6}, run.out)

    def test_added_else_line_takes_the_moved_statement_and_its_neighbours(self):
        before = 'def f(a):\n    b = a + 1\n    if a > 2:\n        b = b + 3\n        b = b + 4\n    return b\n'
        after = swap(before, '        b = b + 4\n', '    else:\n        b = b + 4\n')
        self.assert_lines(before, after, 'b + 3', 'b + 4', 'return b')

    def test_removed_else_beside_an_edit(self):
        before = ('def f(a):\n    b = a + 1\n    if a > 2:\n        b = b + 3\n    else:\n        b = b + 4\n'
                  '    c = b + 5\n    return c\n')
        after = swap(before, '    else:\n        b = b + 4\n', '        b = b + 40\n')
        self.assert_lines(before, after, 'b + 3', 'b + 40', 'b + 5')

    def test_removed_finally_with_its_body_dedented(self):
        before = ('def f(a):\n    a = a + 1\n    try:\n        a = a + 2\n    except KeyError:\n        a = a + 3\n'
                  '    finally:\n        a = a + 4\n    a = a + 5\n    return a\n')
        after = swap(before, '    finally:\n        a = a + 4\n', '    a = a + 4\n')
        self.assert_lines(before, after, 'a + 3', 'a + 4', 'a + 5')

    def test_function_with_the_body_of_a_removed_one_runs_that_whole_body(self):
        body = '    c = a * 2\n    d = c * 3\n    return d\n'
        before = 'def f(a):\n    b = a + 1\n    return b\n\n\ndef g(a):\n' + body
        self.assert_lines(before, 'def f(a):\n' + body, 'a * 2', 'c * 3', 'return d')


class Moved(LinesCase):
    def test_statement_that_moves_to_another_block_of_the_same_type(self):
        self.assert_lines(TWO_BLOCKS, ONE_BLOCK, 'x + 1', 'x + 2', 'x + 3', 'return x')

    def test_nested_block_that_changes_holder_takes_all_its_statements(self):
        self.assert_lines(APART, JOINED, 'x + 1', 'x + 2', 'x + 3', 'x + 4', 'return x')

    def test_header_added_above_a_nested_block_takes_all_its_statements(self):
        self.assert_lines(JOINED, APART, 'x + 1', 'b > 2', 'x + 2', 'x + 3', 'x + 4', 'return x')

    def test_header_added_inside_a_block_splits_it(self):
        after = swap(ONE_BLOCK, '        x = x + 2\n        x = x + 3\n',
                     '    if b > 2:\n        x = x + 2\n        x = x + 3\n')
        self.assert_lines(ONE_BLOCK, after, 'x + 1', 'b > 2', 'x + 2', 'x + 3', 'return x')

    def test_swapped_statements_take_their_neighbours(self):
        lines = ['    p = a + 1\n', '    a = a * 2\n', '    q = p + 3\n', '    r = q + 4\n', '    b = b * a\n',
                 '    return a + b\n']
        before = 'def f(a, b):\n' + ''.join(lines)
        lines[1], lines[4] = lines[4], lines[1]
        self.assert_lines(before, 'def f(a, b):\n' + ''.join(lines), 'a + 1', 'a * 2', 'p + 3', 'q + 4', 'b * a',
                          'a + b')

    def test_swap_between_branches_takes_the_neighbours(self):
        before = ('def f(a):\n    if a:\n        a = a + 1\n        a = a * 2\n        a = a + 3\n    else:\n'
                  '        a = a + 4\n        a = a * 5\n        a = a + 6\n    return a\n')
        after = swap(swap(swap(before, 'a * 2', 'HOLD'), 'a * 5', 'a * 2'), 'HOLD', 'a * 5')
        self.assert_lines(before, after, 'a + 1', 'a * 5', 'a + 3', 'a + 4', 'a * 2', 'a + 6')

    def test_statement_moved_further_on_leaves_no_edit_in_place_behind(self):
        after = swap(FIVE, '    a = a + 2\n    a = a + 3\n', '    a = a * 9\n    a = a + 3\n    a = a + 2\n')
        self.assert_lines(FIVE, after, 'a + 1', 'a * 9', 'a + 3', 'a + 2', 'a + 4')

    def test_statement_moved_over_another_one_is_no_edit_in_place(self):
        after = swap(FIVE, '    a = a + 2\n    a = a + 3\n    a = a + 4\n', '    a = a + 3\n    a = a + 2\n')
        self.assert_lines(FIVE, after, 'a + 1', 'a + 3', 'a + 2', 'a + 5')

    def test_removed_except_whose_body_joins_the_previous_one(self):
        before = ('def f(a):\n    try:\n        a = a + 1\n    except KeyError:\n        a = a + 2\n'
                  '    except ValueError:\n        a = a + 3\n    a = a + 4\n    return a\n')
        self.assert_lines(before, swap(before, '    except ValueError:\n', ''), 'a + 2', 'a + 3', 'a + 4')

    def test_edit_into_a_copy_of_an_untouched_statement_stays_in_place(self):
        after = swap(FIVE, 'a + 4', 'a + 1')
        run = self.lines_run(self.fixture(FIVE, after))
        self.assertEqual(chosen(run), {5}, run.out)

    def test_removed_case_whose_body_joins_the_previous_one(self):
        before = ('def f(v):\n    match v:\n        case 1:\n            v = v + 2\n        case 3:\n'
                  '            v = v + 4\n    return v\n')
        self.assert_lines(before, swap(before, '        case 3:\n', ''), 'v + 2', 'v + 4', 'return v')

    def test_edited_condition_leaves_its_nested_blocks_out(self):
        before = ('def f(a):\n    if a > 1:\n        if a > 2:\n            a = a + 3\n        else:\n'
                  '            a = a + 4\n    return a\n')
        self.assert_lines(before, swap(before, 'a > 1', 'a >= 1'), 'a >= 1')


class Sites(LinesCase):
    def test_annotated_assignment_yields_the_mutants_of_its_value(self):
        before = 'def f(a):\n    x: int = a + 2\n    return x\n'
        run = self.lines_run(self.fixture(before, swap(before, 'a + 2', 'a + 1')))
        self.assertEqual(set(run.report.mutants), {'pkg/mod.py::f::arith::1', 'pkg/mod.py::f::constant::1'}, run.out)

    def test_nested_sums_are_numbered_from_the_outer_one(self):
        after = 'def f(a, b, c):\n    return a + b + c\n'
        journal = self.work / 'sites.jsonl'
        run = self.lines_run(self.fixture(swap(after, 'a + b + c', 'a'), after), '--journal', journal)
        records = [json.loads(line) for line in journal.read_text().splitlines()]
        spans = {item['mutant']: (item['start'], item['end']) for item in records if '::arith::' in item['mutant']}
        start = after.index('a + b + c')
        self.assertEqual(spans, {'pkg/mod.py::f::arith::1': (start, start + len('a + b + c')),
                                 'pkg/mod.py::f::arith::2': (start, start + len('a + b'))})
        self.assertEqual({run.report.mutants[name]['line'] for name in spans}, {2})


class Deleted(LinesCase):
    def test_deleted_guard_takes_the_statements_around_it(self):
        cases = {
            'at the start': (guarded(start=''), ('first = a + 1',)),
            'in the middle': (guarded(middle=''), ('second = first + 2', 'third = second + 3')),
            'at the end': (guarded(end=''), ('fourth = third + 4',)),
        }
        for label, (after, texts) in cases.items():
            with self.subTest(label=label):
                self.assert_lines(guarded(), after, *texts)

    def test_deleted_guard_among_blank_lines_and_comments(self):
        def around(guard):
            return '\n    # before\n\n' + guard + '\n    # after\n\n'

        before = guarded(middle=around(MIDDLE))
        for label, after in (('guard alone', guarded(middle=around(''))), ('all of it', guarded(middle=''))):
            with self.subTest(label=label):
                self.assert_lines(before, after, 'second = first + 2', 'third = second + 3')
        with self.subTest(label='last statement'):
            self.assert_lines(guarded(end=around(END)), guarded(end='    # after\n'), 'fourth = third + 4')

    def test_deleted_line_inside_a_split_condition(self):
        after = swap(SPLIT, '            b > 2 and\n', '')
        self.assert_lines(SPLIT, after, 'if (a > 1', 'c > 3')

    def test_deleted_guard_beside_a_nested_function(self):
        """A nested function holds no statement of the outer one, so the neighbour is the one beyond it."""
        nested = '    def inner(c):\n        return c\n'
        guard = '    if a:\n        return 2\n'
        for label, first, second in (('after it', nested, guard), ('before it', guard, nested)):
            with self.subTest(label=label):
                before = 'def f(a):\n    b = a + 1\n' + first + second + '    return b + 3\n'
                self.assert_lines(before, swap(before, guard, ''), 'a + 1', 'b + 3')

    def test_guard_replaced_by_as_many_statements(self):
        after = guarded(middle='    second = second * 2\n    second = second - 1\n')
        self.assert_lines(guarded(), after, 'second = first + 2', 'second * 2', 'second - 1', 'third = second + 3')

    def test_deleted_guard_beside_a_changed_statement(self):
        """A removal beside an edit is no edit in place, so the statements on both sides of the pair enter."""
        after = swap(guarded(middle=''), 'third = second + 3', 'third = second + 30')
        self.assert_lines(guarded(), after, 'second = first + 2', 'third = second + 30', 'fourth = third + 4')

    def test_deleted_last_guard_before_an_added_function(self):
        after = guarded(end='') + '\n\ndef g(a):\n    return a + 70\n'
        self.assert_lines(guarded(), after, 'fourth = third + 4')

    def test_deleted_header_keeps_the_dedented_body_and_its_neighbours(self):
        before = 'def f(a):\n    b = a + 1\n    if a > 2:\n        b = b + 3\n    c = b + 4\n    return c\n'
        after = swap(before, '    if a > 2:\n        b = b + 3\n', '    b = b + 3\n')
        self.assert_lines(before, after, 'a + 1', 'b + 3', 'b + 4')

    def test_deletion_inside_a_nested_function_stays_there(self):
        before = ('def f(a):\n    b = a + 1\n\n    def inner(c):\n        c = c + 2\n        c = c + 3\n'
                  '        return c\n\n    return inner(b) + 4\n')
        after = swap(before, '        c = c + 3\n', '')
        run = self.lines_run(self.fixture(before, after))
        self.assertEqual(chosen(run), set(), run.out)
        self.assertEqual(chosen(run, 'f.<locals>.inner'), {at(after, 'c + 2'), at(after, 'return c')}, run.out)


class Results(LinesCase):
    def test_changed_line_without_a_test_survives(self):
        test = unit('from pkg.mod import f', '    def test_value(self):\n        self.assertEqual(f(-1), -1)\n')
        before = 'def f(a):\n    if a < 0:\n        return a\n    return a + 1\n'
        run = self.lines_run(self.fixture(before, swap(before, 'a + 1', 'a + 2'), test))
        self.assertIn('pkg/mod.py::f::arith::1', run.report.mutants)
        self.assertEqual(run.report.mutants['pkg/mod.py::f::arith::1']['status'], 'survived')

    def test_docstring_change_selects_nothing_and_is_complete(self):
        bare = swap(SIGNS, '    """Return a sign.\n\n    Long text.\n    """\n', '')
        cases = {'one line of it': (SIGNS, swap(SIGNS, 'Long text.', 'Other text.')),
                 'shortened': (SIGNS, swap(SIGNS, 'sign.\n\n    Long text.\n    """', 'sign."""')),
                 'added': (bare, SIGNS), 'removed': (SIGNS, bare)}
        for label, (before, after) in cases.items():
            with self.subTest(label=label):
                run = self.lines_run(self.fixture(before, after), code=0)
                self.assertEqual(run.report.mutants, {})
                self.assertRegex(run.report.prefixed('scope ')[0], r'^scope lines selected=0 of=[1-9]\d*$')
                self.assertEqual(run.report.result, 'complete')

    def test_statement_after_a_docstring_is_compared(self):
        self.assert_lines(SIGNS, swap(SIGNS, 'a + 1', 'a + 2'), 'a + 2')

    def test_justification_out_of_scope_is_not_stale(self):
        after = swap(TEN, 'x + 5\n', 'x + 50\n')
        path = self.justification_file([{'mutant': 'pkg/mod.py::f::arith::1', 'digest': digest12(after),
                                         'reason': 'equivalent'}])
        run = self.lines_run(self.fixture(TEN, after), '--justifications', path)
        self.assertNotIn('pkg/mod.py::f::arith::1', run.report.mutants)
        self.assertEqual(run.report.prefixed('stale-justification '), [])

    def test_journal_of_one_scope_resumes_the_other(self):
        fixture = self.fixture(TEN, swap(TEN, 'x + 5\n', 'x + 50\n'))
        for first, second in (('functions', 'lines'), ('lines', 'functions')):
            with self.subTest(first=first):
                journal = self.work / (first + '.jsonl')
                one = self.run_tool(fixture, '--scope', first, '--journal', journal, check=False)
                two = self.run_tool(fixture, '--scope', second, '--journal', journal, check=False)
                common = sorted(set(one.report.mutants) & set(two.report.mutants))
                self.assertTrue(common)
                self.assertEqual(two.report.prefixed('journal '), ['journal reused=%d ignored=0' % len(common)])
                self.assertEqual(two.report.prefixed('journal-reused '), ['journal-reused ' + name for name in common])

    def test_cap_applies_after_the_scope(self):
        after = swap(TEN, 'x + 5\n', 'x + 50\n')
        fixture = self.fixture(TEN, after)
        whole = self.lines_run(fixture)
        for extra, reason in ((('--max-mutants', '1'), 'capped'), (('--sample', '1'), 'sampled')):
            with self.subTest(reason=reason):
                run = self.lines_run(fixture, *extra)
                self.assertEqual(len(run.report.mutants), 1)
                self.assertEqual(chosen(run), {6})
                self.assertEqual(run.report.prefixed('scope '), whole.report.prefixed('scope '))
                self.assertEqual(run.report.result, 'incomplete (%s)' % reason)

    def test_unknown_scope_exits_two(self):
        fixture = self.fixture(TEN, swap(TEN, 'x + 5\n', 'x + 50\n'))
        self.assert_one_error(self.run_tool(fixture, '--scope', 'files', check=False))


if __name__ == '__main__':
    unittest.main()
