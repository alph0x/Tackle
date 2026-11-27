"""Reading-load report checks: the `--report` flag and `--plan-card` option of the RUN-chain measure.

Fixture cases build disposable repositories in temporary directories and compute every expected value
with `len(data.split())` on bytes before they read the tool output; the tool's own counter is never the
oracle. One repository case reads this checkout. Every case runs the tool as a subprocess, as the hot-path
checks do. Standard library only; no network or model call.
"""
import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[5] / 'eval/install/reading-budget'
ROOT = HERE.parents[2]
TOOL = HERE / 'load_chain.py'
_SPEC = importlib.util.spec_from_file_location('load_chain_under_test', TOOL)
load_chain = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(load_chain)
INSTALL = load_chain.current_root(ROOT)

PLAN_CARD = 'references/guides/plan-card.md'
GUIDES = 'references/guides/'
FIRST = re.compile(r'run-chain words=(\d+) card=(\d+) mandatory=(\S+)')
ENTRY = re.compile(r'info: entry words=(\d+)')
STEP = re.compile(r'info: step (\d+) words=(\d+) link-words=(\d+) links=(\S+)')
OUTSIDE = re.compile(r'info: outside-steps words=(\d+) link-words=(\d+) links=(\S+)')
BRIEF = re.compile(r'info: brief-proxy words=(\d+)')
FREE = re.compile(r'info: structure-free words=(\d+)')
PLAN = re.compile(r'info: plan-chain card=(\S+) words=(\d+) card-words=(\d+) structure-free=(\d+)')
UNAVAILABLE = re.compile(r'info: plan-chain unavailable: (.+)')


def wc(text):
    """Words as the contract counts them, by an independent counter."""
    return len(text.encode('utf-8').split())


def lw(*lines):
    return sum(wc(line) for line in lines)


def filler(count, word='word'):
    return ' '.join([word] * count)


def pairs(*items):
    return ','.join('%s:%d' % item for item in items) or 'none'


def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def text_of(lines):
    return '\n'.join(lines) + '\n'


def run_tool(*args):
    return subprocess.run([sys.executable, '-I', '-B', str(TOOL)] + [str(arg) for arg in args],
                          capture_output=True, text=True)


def tree(root):
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(Path(root).rglob('*')) if path.is_file()}


SKILL = filler(11, 'skill')
BRIEF_TEXT = filler(7, 'brief')
A_TEXT = filler(30, 'aword') + '\n'
X_TEXT = filler(40, 'xword') + '\n'
DEEP_TEXT = filler(500, 'deep') + '\n'
B_LINES = ['# Bee', '', 'bee intro words here', '', '## First', '', 'first section words one two', '',
           '## Second', '', 'second section words one two three', '', '## Third', '', 'third words']
SECOND = lw('## Second', 'second section words one two three')
Y_LINES = ['# Why', '', '## Parent', '', 'parent words alpha beta gamma', '', '### Nested', '',
           'nested words delta epsilon zeta eta', '', '## Other', '', 'other words']
PARENT_OWN = lw('## Parent', 'parent words alpha beta gamma')
NESTED = lw('### Nested', 'nested words delta epsilon zeta eta')
FILES = {GUIDES + 'a.md': A_TEXT, GUIDES + 'x.md': X_TEXT, GUIDES + 'b.md': text_of(B_LINES),
         GUIDES + 'y.md': text_of(Y_LINES), GUIDES + 'deep.md': DEEP_TEXT}
LA, LX, LB2 = GUIDES + 'a.md', GUIDES + 'x.md', GUIDES + 'b.md#second'
LYN, LYP = GUIDES + 'y.md#nested', GUIDES + 'y.md#parent'


def build(root, card, files=None, skill=SKILL, brief=BRIEF_TEXT, plan_card=None):
    write(root, 'SKILL.md', skill + '\n')
    write(root, 'references/task.tmpl.md', brief + '\n')
    write(root, GUIDES + 'run-card.md', card)
    if plan_card is not None:
        write(root, PLAN_CARD, plan_card)
    for name, text in (files if files is not None else FILES).items():
        write(root, name, text)


class ReportTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def plain(self, *args):
        result = run_tool('--repo', self.root, *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def reported(self, *args, expect=0):
        result = run_tool('--repo', self.root, '--report', *args)
        self.assertEqual(result.returncode, expect, result.stdout + result.stderr)
        return result, self.parse(result.stdout)

    def parse(self, stdout):
        lines = stdout.split('\n')
        self.assertEqual(lines.pop(), '', stdout)
        first = FIRST.fullmatch(lines[0])
        self.assertIsNotNone(first, lines[0])
        found = {'first': lines[0], 'words': int(first.group(1)), 'card': int(first.group(2)),
                 'steps': [], 'kinds': []}
        for line in lines[1:]:
            self.assertTrue(line.startswith('info: '), line)
            for kind, pattern in (('entry', ENTRY), ('step', STEP), ('outside', OUTSIDE), ('brief', BRIEF),
                                  ('free', FREE), ('plan', PLAN), ('unavailable', UNAVAILABLE)):
                match = pattern.fullmatch(line)
                if match:
                    break
            else:
                self.fail('unknown report line: ' + line)
            found['kinds'].append(kind)
            if kind == 'step':
                number, own, added, listed = match.groups()
                found['steps'].append((int(number), int(own), int(added), listed))
            elif kind == 'unavailable':
                found['unavailable'] = match.group(1)
            elif kind == 'plan':
                found['plan'] = (match.group(1),) + tuple(int(value) for value in match.groups()[1:])
            elif kind == 'outside':
                found['outside'] = (int(match.group(1)), int(match.group(2)), match.group(3))
            else:
                found[kind] = int(match.group(1))
        self.assertEqual(found['kinds'], ['entry'] + ['step'] * len(found['steps']) +
                         ['outside', 'brief', 'free', 'plan' if 'plan' in found else 'unavailable'])
        return found

    def assert_sum(self, found):
        outside_words, outside_links, _ = found['outside']
        total = found['entry'] + outside_words + outside_links + found['brief']
        total += sum(own + added for _, own, added, _ in found['steps'])
        self.assertEqual(total, found['words'])


class DefaultOutputTests(ReportTestCase):
    def test_the_default_run_prints_the_one_line_and_exits_0(self):
        card = text_of(['# Card', '', '1. **Read.** Read [alpha](a.md) now.'])
        build(self.root, card)
        result = self.plain()
        expected = 'run-chain words=%d card=%d mandatory=%s\n' % (
            wc(SKILL) + wc(card) + wc(BRIEF_TEXT) + wc(A_TEXT), wc(card),
            ','.join(['SKILL.md', GUIDES + 'run-card.md', LA, 'references/task.tmpl.md']))
        self.assertEqual((result.stdout, result.stderr), (expected, ''))

    def test_the_report_flag_keeps_the_first_line_and_adds_only_info_lines(self):
        build(self.root, text_of(['# Card', '', '1. **Read.** Read [alpha](a.md) now.']))
        plain = self.plain()
        result, found = self.reported()
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(result.stderr, '')
        self.assertGreater(len(result.stdout.split('\n')), 3)

    def test_the_plan_card_option_without_the_flag_is_accepted_and_ignored(self):
        build(self.root, text_of(['# Card', '', '1. **Read.** Read [alpha](a.md) now.']),
              plan_card='# Plan\n')
        plain = self.plain()
        for path in ('references/other.md', PLAN_CARD):
            result = run_tool('--repo', self.root, '--plan-card', path)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (0, plain.stdout, ''), result.stderr)

    def test_an_unknown_option_exits_2(self):
        build(self.root, '# Card\n')
        result = run_tool('--repo', self.root, '--no-such-option')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertIn('unrecognized arguments', result.stderr)
        result = run_tool('--repo', self.root, '--report', '--no-such-option')
        self.assertEqual((result.returncode, result.stdout), (2, ''))


class StepLineTests(ReportTestCase):
    def test_steps_with_and_without_links_report_their_own_and_linked_words(self):
        lines = ['# Card', '', 'Preamble stays outside the steps.', '',
                 '1. **Read.** Read the [alpha](a.md) file first', '   and then continue.',
                 '2. **Pick.** No link in this step at all.',
                 '3. **Claim.** Take [the second part](b.md#second) of the file.', '',
                 '## Depth (on demand)', '', 'Nothing deeper here.']
        build(self.root, text_of(lines))
        _, found = self.reported()
        self.assertEqual(found['steps'], [
            (1, lw(lines[4], lines[5]), wc(A_TEXT), pairs((LA, wc(A_TEXT)))),
            (2, lw(lines[6]), 0, 'none'),
            (3, lw(lines[7]), SECOND, pairs((LB2, SECOND)))])
        self.assertEqual(found['outside'],
                         (lw(lines[0], lines[2], lines[9], lines[11]), 0, 'none'))
        self.assert_sum(found)

    def test_a_repeated_link_adds_words_once_and_a_skill_link_adds_none(self):
        lines = ['# Card', '',
                 '1. **One.** Read [skill](../../SKILL.md) and [x](x.md) now.',
                 '2. **Two.** Read [nested](y.md#nested) later.',
                 '3. **Three.** Read [x again](x.md) here.',
                 '4. **Four.** Read [parent](y.md#parent) last.']
        build(self.root, text_of(lines))
        result, found = self.reported()
        self.assertEqual(found['steps'], [
            (1, lw(lines[2]), wc(X_TEXT), pairs((LX, wc(X_TEXT)))),
            (2, lw(lines[3]), NESTED, pairs((LYN, NESTED))),
            (3, lw(lines[4]), 0, pairs((LX, 0))),
            (4, lw(lines[5]), PARENT_OWN, pairs((LYP, PARENT_OWN)))])
        self.assertEqual(found['words'], wc(SKILL) + wc(text_of(lines)) + wc(BRIEF_TEXT) + wc(X_TEXT) +
                         PARENT_OWN + NESTED)
        self.assertNotIn('SKILL.md:', result.stdout.split('\n', 1)[1])
        self.assert_sum(found)

    def test_every_part_adds_up_to_the_chain_words(self):
        lines = ['# Card', '', 'Preamble reads [x first](x.md) before anything.', '',
                 '1. **One.** Read [x](x.md) and [part](b.md#second).',
                 '2. **Two.** Plain step.',
                 '3. **Three.** Read [parent](y.md#parent) here.', '',
                 'Closing paragraph reads [after](a.md) last.', '',
                 '## Depth (on demand)', '', '[deep](deep.md) is on demand.']
        build(self.root, text_of(lines))
        _, found = self.reported()
        parent = PARENT_OWN + NESTED
        self.assertEqual(found['entry'], wc(SKILL))
        self.assertEqual(found['brief'], wc(BRIEF_TEXT))
        self.assertEqual(found['outside'], (
            lw(lines[0], lines[2], lines[8], lines[10], lines[12]), wc(X_TEXT) + wc(A_TEXT),
            pairs((LX, wc(X_TEXT)), (LA, wc(A_TEXT)))))
        self.assertEqual(found['steps'], [
            (1, lw(lines[4]), SECOND, pairs((LX, 0), (LB2, SECOND))),
            (2, lw(lines[5]), 0, 'none'),
            (3, lw(lines[6]), parent, pairs((LYP, parent)))])
        self.assertEqual(found['words'], wc(SKILL) + wc(text_of(lines)) + wc(BRIEF_TEXT) + wc(X_TEXT) +
                         SECOND + parent + wc(A_TEXT))
        self.assert_sum(found)

    def test_depth_and_fenced_links_add_nothing_and_fenced_words_stay_in_the_step(self):
        lines = ['# Card', '', '1. **One.** Look at the block:', '```text',
                 '[hidden](deep.md) fenced words stay in the step', '2. not a step line', '## not a heading',
                 '```', '2. **Two.** After the fence.', '', '## Depth (on demand)', '', '[deep](deep.md)',
                 '1. also not a step']
        build(self.root, text_of(lines))
        _, found = self.reported()
        self.assertEqual(found['steps'], [(1, lw(*lines[2:8]), 0, 'none'), (2, lw(lines[8]), 0, 'none')])
        self.assertEqual(found['outside'], (lw(lines[0], lines[10], lines[12], lines[13]), 0, 'none'))
        self.assertEqual(found['words'], wc(SKILL) + wc(text_of(lines)) + wc(BRIEF_TEXT))
        self.assert_sum(found)

    def test_layout_changes_keep_step_numbers_and_link_words(self):
        baseline = ['# Card', '', '1. **One.** Read [alpha](a.md) and then',
                    '   continue with the plan words here.',
                    '2. **Two.** Read [second part](b.md#second) and stop.', '   Extra line of words.']
        rewrapped = ['# Card', '', '1. **One.** Read [alpha](a.md)', '   and then continue with',
                     '   the plan words here.', '2. **Two.** Read [second part](b.md#second)',
                     '   and stop. Extra line of words.']
        flush = ['# Card', '', '1. **One.** Read [alpha](a.md) and then', 'continue with the plan words here.',
                 '2. **Two.** Read [second part](b.md#second) and stop.', 'Extra line of words.']
        definitions = ['[a]: a.md', '[b]: b.md#second']
        by_reference = ['# Card', '', '1. **One.** Read [alpha][a] and then',
                        '   continue with the plan words here.',
                        '2. **Two.** Read [second part][b] and stop.', '   Extra line of words.', ''] + definitions
        seen = []
        for name, layout in (('baseline', baseline), ('rewrapped', rewrapped), ('flush', flush),
                             ('reference', by_reference)):
            build(self.root, text_of(layout))
            _, found = self.reported()
            seen.append((name, found))
            self.assert_sum(found)
        base = seen[0][1]
        self.assertEqual(base['steps'], [
            (1, lw(baseline[2], baseline[3]), wc(A_TEXT), pairs((LA, wc(A_TEXT)))),
            (2, lw(baseline[4], baseline[5]), SECOND, pairs((LB2, SECOND)))])
        for name, found in seen[1:]:
            self.assertEqual(found['steps'], base['steps'], name)
            self.assertEqual(found['entry'], base['entry'], name)
            self.assertEqual(found['brief'], base['brief'], name)
        for name, found in seen[1:3]:
            self.assertEqual((found['words'], found['outside']), (base['words'], base['outside']), name)
        reference = seen[3][1]
        self.assertEqual(reference['outside'][0] - lw(*definitions), base['outside'][0])
        self.assertEqual(reference['words'] - lw(*definitions), base['words'])

    def test_step_membership_boundaries(self):
        lines = ['# Card', '', '1. **One.** First step words continue', '   onto a second line.', '',
                 '   | A | B |', '   |---|---|', '   | c | d |', '', '   indented after the table.', '',
                 'Trailing paragraph words here.', '', '## Heading after a step', '',
                 '2. **Two.** Second step words.', '## Heading right after',
                 '3. **Three.** Third step words.', 'Unindented continuation stays.']
        build(self.root, text_of(lines))
        _, found = self.reported()
        self.assertEqual(found['steps'], [(1, lw(*lines[2:10]), 0, 'none'), (2, lw(lines[15]), 0, 'none'),
                                          (3, lw(lines[17], lines[18]), 0, 'none')])
        self.assertEqual(found['outside'], (lw(lines[0], lines[11], lines[13], lines[16]), 0, 'none'))
        self.assert_sum(found)


class StructureFreeTests(ReportTestCase):
    def test_structure_free_removes_each_structural_token_class(self):
        skill = [('> quote words here', 3), ('<a id="skill-anchor"></a>', 0), ('plain entry prose', 3)]
        card = [('# Heading words here', 3), ('- dash item words', 3), ('* star item words', 3),
                ('+ plus item words', 3), ('1. numbered words', 2), ('2) paren words', 2),
                ('   - nested item words', 3), ('Read [file](f.md) now.', 3)]
        linked = [('| col one | col two |', 4), ('|---|---|', 0), ('| --- | :-: |', 0), ('```text', 0),
                  ('- fenced dash words', 4), ('# fenced hash words', 4), ('> fenced quote words', 4),
                  ('| fenced | row |', 5), ('```', 0), ('~~~python title', 0), ('plain in fence', 3),
                  ('~~~', 0)]
        brief = [('## Brief heading words', 3), ('plain brief words', 3)]

        def text(rows):
            return text_of([row for row, _ in rows])
        build(self.root, text(card), skill=text(skill).rstrip('\n'), brief=text(brief).rstrip('\n'),
              files={GUIDES + 'f.md': text(linked)})
        _, found = self.reported()
        content = sum(count for rows in (skill, card, linked, brief) for _, count in rows)
        plain = sum(wc(row) for rows in (skill, card, linked, brief) for row, _ in rows)
        self.assertLess(content, plain)
        self.assertEqual(found['words'], plain)
        self.assertEqual(found['free'], content)
        self.assertEqual(found['entry'], sum(wc(row) for row, _ in skill))

    def test_mid_line_tokens_stay_counted(self):
        sentence = 'alpha - beta 1. gamma — delta **bold** |a|b| epsilon'
        self.assertEqual(wc(sentence), 10)
        build(self.root, 'plain card words\n', skill=sentence, brief='plain brief')
        _, found = self.reported()
        self.assertEqual(found['free'], 10 + 3 + 2)
        self.assertEqual(found['free'], found['words'])

    def test_plain_prose_has_equal_plain_and_structure_free_counts(self):
        build(self.root, text_of(['Plain card prose without any markup at all.', 'Second prose line.']))
        _, found = self.reported()
        self.assertGreater(found['words'], 0)
        self.assertEqual(found['free'], found['words'])


class PlanChainTests(ReportTestCase):
    def test_the_plan_chain_counts_its_card_its_links_and_the_template(self):
        rows = [('# Plan card', 2), ('1. First step reads [whole](w.md) now', 5),
                ('2. Second step reads [part](b.md#second)', 4), ('## Depth (on demand)', 3),
                ('[deep](deep.md) later', 2)]
        whole = [('- whole item words', 3), ('whole plain words', 3)]
        plan_text = text_of([row for row, _ in rows])
        whole_text = text_of([row for row, _ in whole])
        build(self.root, '# Run card\n', plan_card=plan_text,
              files=dict(FILES, **{GUIDES + 'w.md': whole_text}))
        _, found = self.reported()
        second_free = 1 + wc('second section words one two three')
        words = wc(SKILL) + wc(plan_text) + wc(whole_text) + SECOND + wc(BRIEF_TEXT)
        free = wc(SKILL) + sum(count for _, count in rows) + sum(count for _, count in whole) + \
            second_free + wc(BRIEF_TEXT)
        self.assertEqual(found['plan'], (PLAN_CARD, words, wc(plan_text), free))

    def test_the_plan_chain_has_no_limit(self):
        plan_text = text_of([filler(load_chain.CARD_LIMIT + 50), '[big](big.md)'])
        big = filler(load_chain.CHAIN_LIMIT + 500) + '\n'
        build(self.root, '# Run card\n', plan_card=plan_text, files={GUIDES + 'big.md': big})
        plain = self.plain()
        result, found = self.reported()
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(found['plan'][0], PLAN_CARD)
        self.assertGreater(found['plan'][1], load_chain.CHAIN_LIMIT)
        self.assertGreater(found['plan'][2], load_chain.CARD_LIMIT)

    def test_the_plan_card_option_selects_the_card(self):
        other = text_of(['Other card words only here.', '[x](guides/x.md)'])
        build(self.root, '# Run card\n', plan_card=filler(3, 'default') + '\n')
        write(self.root, 'references/other.md', other)
        write(self.root, 'references/guides/x.md', X_TEXT)
        _, found = self.reported('--plan-card', 'references/other.md')
        words = wc(SKILL) + wc(other) + wc(X_TEXT) + wc(BRIEF_TEXT)
        self.assertEqual(found['plan'][:3], ('references/other.md', words, wc(other)))
        _, default = self.reported()
        self.assertEqual(default['plan'][0], PLAN_CARD)

    def test_an_unavailable_plan_chain_leaves_the_run_report_and_the_exit_code(self):
        build(self.root, text_of(['# Card', '', '1. **One.** Read [alpha](a.md).']))
        plain = self.plain()
        result, found = self.reported()
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(found['unavailable'], 'missing file: ' + PLAN_CARD)
        self.assertEqual(found['steps'][0][0], 1)
        write(self.root, PLAN_CARD, 'Read [gone](gone.md).\n')
        broken = run_tool('--repo', self.root, '--card', PLAN_CARD)
        self.assertEqual(broken.returncode, 2)
        result, found = self.reported()
        self.assertEqual('error: ' + found['unavailable'] + '\n', broken.stderr)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(len(found['steps']), 1)


class LimitAndErrorTests(ReportTestCase):
    def test_a_chain_or_card_over_its_limit_exits_1_and_still_prints_the_report(self):
        build(self.root, '# Card\n', skill=filler(load_chain.CHAIN_LIMIT + 1))
        plain = run_tool('--repo', self.root)
        self.assertEqual(plain.returncode, 1)
        result, found = self.reported(expect=1)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(found['steps'], [])
        self.assertEqual(found['entry'], load_chain.CHAIN_LIMIT + 1)
        build(self.root, text_of(['1. **One.** ' + filler(load_chain.CARD_LIMIT + 1)]))
        plain = run_tool('--repo', self.root)
        self.assertEqual(plain.returncode, 1)
        result, found = self.reported(expect=1)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(len(found['steps']), 1)
        self.assert_sum(found)

    def test_an_unmeasurable_run_chain_exits_2_with_no_report(self):
        write(self.root, 'SKILL.md', 'x\n')
        write(self.root, 'references/task.tmpl.md', 'y\n')
        cases = [('missing card', None), ('missing link', 'Read [gone](gone.md).\n'),
                 ('missing anchor', 'Read [gone](extra.md#nowhere).\n')]
        write(self.root, GUIDES + 'extra.md', '# Guide\n')
        for name, card in cases:
            if card is not None:
                write(self.root, GUIDES + 'run-card.md', card)
            plain = run_tool('--repo', self.root)
            result = run_tool('--repo', self.root, '--report')
            self.assertEqual(plain.returncode, 2, name)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (2, '', plain.stderr), name)
            self.assertTrue(plain.stderr.startswith('error: '), name)


def write_bytes(root, name, data):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


MARKED = [b'# Heading mark here', b'- list item caf\xe9 now', b'plain \xff\xfe token and na\xc3\xafve word']
MARKED_CONTENT = 3 + 4 + 6
CARD_LINES = ['# Card', '', '1. **Read.** ok']
CARD_FREE = lw('Card', '**Read.** ok')


def marked_file(stray=b'\xe9', encoding=None):
    """(bytes, structure-free words) of a file that holds every kind of byte the report must tolerate."""
    lines = [line.replace(b'\xe9', stray) for line in MARKED]
    if encoding is None:
        return b'\n'.join(lines) + b'\n', MARKED_CONTENT
    text = b'\n'.join(lines).decode('utf-8', errors='replace') + '\n'
    data = b'\xff\xfe' + text.encode(encoding)
    return data, len(data.split())


class InputBytesTests(ReportTestCase):
    def build_marked(self, entry=None, brief=None, card=None, extra=None):
        build(self.root, card if card is not None else text_of(CARD_LINES), plan_card='# Plan\n', files=extra or {})
        for name, data in (('SKILL.md', entry), ('references/task.tmpl.md', brief)):
            if data is not None:
                write_bytes(self.root, name, data)

    def test_a_default_run_over_a_non_utf8_entry_prints_the_one_line_and_exits_0(self):
        """Guarantee: the default run counts entry bytes. Failure: a decode error. Consumer: the hot-path gate. Alternative: any byte counter."""
        data = marked_file()[0]
        self.build_marked(entry=data)
        result = self.plain()
        expected = 'run-chain words=%d card=%d mandatory=%s\n' % (
            len(data.split()) + lw(*CARD_LINES) + wc(BRIEF_TEXT), lw(*CARD_LINES),
            ','.join(['SKILL.md', GUIDES + 'run-card.md', 'references/task.tmpl.md']))
        self.assertEqual((result.stdout, result.stderr), (expected, ''))

    def test_the_report_keeps_the_first_line_and_exit_when_the_entry_or_brief_is_not_utf8(self):
        """Guarantee: --report matches the plain exit and first line. Failure: exit 2 with no output. Consumer: report readers. Alternative: a byte-level decode."""
        rows = [('entry latin-1', 'entry', marked_file(b'\xe9')), ('entry cp1252', 'entry', marked_file(b'\x93')),
                ('entry utf-16le', 'entry', marked_file(encoding='utf-16-le')),
                ('brief latin-1', 'brief', marked_file(b'\xe9')), ('brief utf-16le', 'brief', marked_file(encoding='utf-16-le')),
                ('both', 'both', marked_file(b'\xe9'))]
        for name, where, (data, content) in rows:
            with self.subTest(name):
                self.build_marked(entry=data if where != 'brief' else None, brief=data if where != 'entry' else None)
                plain = run_tool('--repo', self.root)
                result, found = self.reported(expect=plain.returncode)
                self.assertEqual(plain.returncode, 0)
                self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
                self.assertEqual(result.stderr, '')
                entry_words = len(data.split()) if where != 'brief' else wc(SKILL)
                brief_words = len(data.split()) if where != 'entry' else wc(BRIEF_TEXT)
                entry_free = content if where != 'brief' else wc(SKILL)
                brief_free = content if where != 'entry' else wc(BRIEF_TEXT)
                self.assertEqual((found['entry'], found['brief']), (entry_words, brief_words))
                self.assertEqual(found['free'], entry_free + CARD_FREE + brief_free)
                self.assert_sum(found)
                self.assertNotIn('unavailable', found)
                self.assertEqual(found['plan'], (GUIDES + 'plan-card.md', entry_words + wc('# Plan') + brief_words,
                                                 wc('# Plan'), entry_free + 1 + brief_free))

    def test_a_non_utf8_chain_over_a_limit_exits_1_with_the_full_report(self):
        """Guarantee: a limit decides exit 1, not a decode. Failure: exit 2 with no output. Consumer: the release gate. Alternative: a smaller limit."""
        data = marked_file()[0]
        over_chain = data + (filler(load_chain.CHAIN_LIMIT) + '\n').encode()
        self.build_marked(entry=over_chain, brief=data)
        plain = run_tool('--repo', self.root)
        self.assertEqual(plain.returncode, 1)
        result, found = self.reported(expect=1)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(found['entry'], len(over_chain.split()))
        self.assert_sum(found)
        big_card = text_of(['# Card', '', '1. **One.** ' + filler(load_chain.CARD_LIMIT + 1)])
        self.build_marked(entry=data, brief=data, card=big_card)
        plain = run_tool('--repo', self.root)
        self.assertEqual(plain.returncode, 1)
        result, found = self.reported(expect=1)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(result.stderr, '')
        self.assertEqual(len(found['steps']), 1)
        self.assert_sum(found)

    def test_a_non_utf8_card_or_linked_file_still_exits_2_with_no_output(self):
        """Guarantee: a bad card or link target stays an error. Failure: a relaxed decode. Consumer: the gate. Alternative: a clearer message."""
        linked = text_of(['# Card', '', '1. **Read.** Read [alpha](a.md) now.'])
        cases = [('card', b'# Card\n\n1. **Read.** caf\xe9 now\n', {}),
                 ('linked', linked.encode(), {GUIDES + 'a.md': 'alpha words\n'})]
        for name, card_bytes, extra in cases:
            with self.subTest(name):
                self.build_marked(extra=extra)
                write_bytes(self.root, GUIDES + 'run-card.md', card_bytes)
                if name == 'linked':
                    write_bytes(self.root, GUIDES + 'a.md', b'alpha caf\xe9 words\n')
                plain = run_tool('--repo', self.root)
                result = run_tool('--repo', self.root, '--report')
                self.assertEqual(plain.returncode, 2)
                self.assertTrue(plain.stderr.startswith('error: '), plain.stderr)
                self.assertEqual((plain.stdout, result.returncode, result.stdout, result.stderr),
                                 ('', 2, '', plain.stderr))

    def test_a_non_utf8_plan_card_makes_only_the_plan_chain_line_unavailable(self):
        """Guarantee: a bad PLAN card changes one line. Failure: a hidden report or exit. Consumer: report readers. Alternative: a count of its bytes."""
        self.build_marked()
        write_bytes(self.root, PLAN_CARD, b'# Plan caf\xe9\n')
        plain = run_tool('--repo', self.root)
        result, found = self.reported(expect=plain.returncode)
        self.assertEqual(plain.returncode, 0)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        self.assertEqual(found['kinds'][-1], 'unavailable')
        self.assertIn('utf-8', found['unavailable'])
        self.assert_sum(found)


class RepeatabilityTests(ReportTestCase):
    def test_the_report_is_deterministic_and_writes_no_file(self):
        build(self.root, text_of(['# Card', '', '1. **One.** Read [x](x.md).']), plan_card='# Plan\n')
        before = tree(self.root)
        first = self.reported()[0].stdout
        second = self.reported()[0].stdout
        self.assertEqual(first, second)
        self.assertEqual(tree(self.root), before)
        again = [run_tool('--repo', ROOT, '--report').stdout for _ in range(2)]
        self.assertEqual(again[0], again[1])

    def test_the_report_on_this_checkout_adds_up_and_measures_the_plan_chain(self):
        plain = run_tool('--repo', ROOT)
        result = run_tool('--repo', ROOT, '--report')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.split('\n')[0] + '\n', plain.stdout)
        found = self.parse(result.stdout)
        card = (INSTALL / 'references/guides/run-card.md').read_text(encoding='utf-8')
        count, fenced = 0, False
        for line in card.split('\n'):
            if re.match(r'\s{0,3}(```|~~~)', line):
                fenced = not fenced
            elif not fenced and re.match(r'\d+\.\s', line):
                count += 1
        self.assertGreater(count, 0)
        self.assertEqual(len(found['steps']), count)
        self.assert_sum(found)
        self.assertLessEqual(found['free'], found['words'])
        self.assertGreater(found['free'], 0)
        self.assertIn('plan', found)
        self.assertTrue(all(value > 0 for value in found['plan'][1:]), found['plan'])


if __name__ == '__main__':
    unittest.main()
