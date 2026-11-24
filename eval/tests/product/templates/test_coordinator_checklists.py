"""The communication guide gives the coordinator an ordered owner-answer checklist and a five-part dispatch contract.

Guarantee: the guide holds a section `After an owner answer` with four ordered steps (record the decision with its
source, update the affected rows, run the workspace lint under the existing consent, act), a scope that keeps
standalone STATUS read-only, and a no-record path; it holds a section `Dispatch outside a task brief` with five ordered
parts (goal, inputs, forbidden actions, return shape, return check), a no-authority sentence, a worked example of at most
60 words that obeys the contract, and a pointer in the team template that names the contract anchor.
Failure it catches: steps in the wrong order, a record step without a source, a checklist that lets STATUS write, a
lint step that drops its consent, a contract without a return check, an example that drifts from the contract, a
broken anchor, and anchor words that sit in one paragraph and form no ordered list.
Consumer: the coordinator that reads the guide in every action and the reader of the team template.
Text shape only: this check reads source wording. It does not show that an agent follows either list.
Base-equality and placement against the start commit are checked once by the sealed acceptance, not here.
"""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
COMMUNICATION = (INSTALL / 'references/guides/communication.md').read_text(encoding='utf-8')
TEAM = (INSTALL / 'references/team.tmpl.md').read_text(encoding='utf-8')

ANSWER_HEADING = '## After an owner answer'
DISPATCH_HEADING = '## Dispatch outside a task brief'
ANSWER_ANCHOR = '<a id="after-an-owner-answer"></a>'
DISPATCH_ANCHOR = '<a id="dispatch-outside-a-task-brief"></a>'
POINTER_SPAN = '`references/guides/communication.md#dispatch-outside-a-task-brief`'
ORDINALS = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5}


def section_body(text, heading):
    """The lines after the heading up to the next level-two heading, or '' when the heading is absent."""
    lines = text.split('\n')
    for index, line in enumerate(lines):
        if line.startswith(heading):
            body = []
            for later in lines[index + 1:]:
                if later.startswith('## '):
                    break
                body.append(later)
            return '\n'.join(body)
    return ''


def strip_fences(text):
    return re.sub(r'(?ms)^```[^\n]*\n.*?^```[ \t]*\n?', '', text)


def item_start(line):
    """(ordinal, text) for a numbered item or a bullet that begins with an ordinal word; else None."""
    numbered = re.match(r'^\s*(\d+)\.\s+(.*)$', line)
    if numbered:
        return int(numbered.group(1)), numbered.group(2)
    bullet = re.match(r'^\s*[-*]\s+((first|second|third|fourth|fifth)\b.*)$', line, re.I)
    if bullet:
        return ORDINALS[bullet.group(2).lower()], bullet.group(1)
    return None


def steps(text):
    """List items of the text outside fences, each with its continuation lines (contiguous, non-blank)."""
    found = []
    current = None
    for line in strip_fences(text).split('\n'):
        start = item_start(line)
        if start:
            current = [start[0], start[1]]
            found.append(current)
        elif line.strip() and current is not None:
            current[1] += ' ' + line.strip()
        else:
            current = None
    return [(number, ' '.join(words.split())) for number, words in found]


def sentences(text):
    flat = ' '.join(strip_fences(text).split())
    return [s for s in re.split(r'(?<=[.!?])\s+', flat) if s]


def has(text, pattern):
    return re.search(pattern, text, re.I) is not None


def answer_problems(text):
    """Problems of an owner-answer section body. An empty list means the checklist is complete and ordered."""
    problems = []
    found = steps(text)
    if [number for number, _ in found] != [1, 2, 3, 4]:
        problems.append('steps: want list items 1 to 4 in order, got %r' % [n for n, _ in found])
    else:
        one, two, three, four = [words for _, words in found]
        if not (has(one, r'\brecords?\b') and has(one, r'\bdecisions?\b')):
            problems.append('step 1: record the decision')
        if not (has(one, r'\bsource\b|\bfrom\b') and has(one, r'\bdate\b|\bowner\b|\bquestion\b|\bq-id\b')):
            problems.append('step 1: name a source')
        if not (has(two, r'\bupdates?\b') and has(two, r'\brows?\b')):
            problems.append('step 2: update the rows')
        if not has(three, r'\blint\b'):
            problems.append('step 3: run the lint')
        if not (has(three, r'\bauthori[sz]es?d?\b') and has(three, r'\bharness capability\b')
                and has(three, r'\bnot run\b')):
            problems.append('step 3: the existing consent, the harness route and the not-run report')
        if not has(four, r'\b(act|acts|acting)\b'):
            problems.append('step 4: act')
    flat = sentences(text)
    if not (has(' '.join(flat), r'\bplan\b') and has(' '.join(flat), r'\brun\b')):
        problems.append('scope: PLAN or RUN')
    if not any(has(s, r'\bstatus\b') and has(s, r'read-only') and has(s, r'records nothing') for s in flat):
        problems.append('scope: standalone STATUS stays read-only and records nothing')
    if not any(has(s, r'\blite\b') and has(s, r'\bdecisions\b') and has(s, r'first entry') for s in flat):
        problems.append('scope: Lite creates its decisions file with the first entry')
    if not any(has(s, r'changes nothing') and has(s, r'no record') for s in flat):
        problems.append('no-record path: an answer that changes nothing needs no record')
    if not any(has(s, r'\bsays so\b') for s in flat):
        problems.append('no-record path: the coordinator says so')
    return problems


def dispatch_problems(text):
    """Problems of a dispatch contract or of a dispatch. An empty list means five ordered parts."""
    found = steps(text)
    if [number for number, _ in found] != [1, 2, 3, 4, 5]:
        return ['parts: want list items 1 to 5 in order, got %r' % [n for n, _ in found]]
    problems = []
    goal, inputs, forbidden, shape, check = [words for _, words in found]
    if not has(goal, r'\bgoal\b'):
        problems.append('part 1: goal')
    if not (has(inputs, r'\binputs?\b') and has(inputs, r'\babsolute\b|(^|\s)/\w')):
        problems.append('part 2: inputs as absolute paths')
    if not (has(forbidden, r'\bforbidden\b') and has(forbidden, r'\bactions?\b')):
        problems.append('part 3: forbidden actions')
    if not (has(shape, r'\breturn\b') and has(shape, r'\bshape\b')):
        problems.append('part 4: return shape')
    if not (has(check, r'\breturn\b') and has(check, r'\bchecks?\b')):
        problems.append('part 5: return check')
    return problems


def example_block(body):
    match = re.search(r'(?ms)^```[^\n]*\n(.*?)^```', body)
    return match.group(1) if match else ''


def renumber_swap(text, first, second):
    """Swap the words of two numbered items and keep their numbers."""
    lines = text.split('\n')
    marks = [i for i, line in enumerate(lines) if re.match(r'^\s*\d+\.\s', line)]
    a, b = lines[marks[first - 1]], lines[marks[second - 1]]
    head_a, tail_a = re.match(r'^(\s*\d+\.\s+)(.*)$', a).groups()
    head_b, tail_b = re.match(r'^(\s*\d+\.\s+)(.*)$', b).groups()
    lines[marks[first - 1]] = head_a + tail_b
    lines[marks[second - 1]] = head_b + tail_a
    return '\n'.join(lines)


def drop_item(text, number):
    lines = text.split('\n')
    marks = [i for i, line in enumerate(lines) if re.match(r'^\s*\d+\.\s', line)]
    index = marks[number - 1]
    end = index + 1
    while end < len(lines) and lines[end].strip() and item_start(lines[end]) is None:
        end += 1
    return '\n'.join(lines[:index] + lines[end:])


def as_one_paragraph(text):
    """Every anchor word in a single paragraph, with no list markers."""
    lines = [re.sub(r'^\s*(\d+\.|[-*])\s+', '', line) for line in strip_fences(text).split('\n') if line.strip()]
    return ' '.join(lines)


ANSWER = section_body(COMMUNICATION, ANSWER_HEADING)
DISPATCH = section_body(COMMUNICATION, DISPATCH_HEADING)

GOOD_ANSWER = """
Under PLAN or RUN with a workspace, follow these steps after each owner answer.

1. Record the decision in the decisions file with its source, the date and the From field.
2. Update every row the decision affects.
3. Run the workspace lint with the script the request authorizes or an equivalent harness capability; otherwise report the lint as not run.
4. Act on the decision.

An answer that changes nothing needs no record. The coordinator handles it and says so.
Standalone STATUS stays read-only and records nothing. A Lite workspace creates its decisions file with the first entry.
"""

GOOD_DISPATCH = """
A role dispatched outside a task brief gets five parts.

1. Goal: one observable result.
2. Inputs: absolute paths and revisions.
3. Forbidden actions: the classes the owner's rules bar. The dispatch adds no authority.
4. Return shape: the exact form of the answer.
5. Return check: the check the coordinator runs before it trusts the return.
"""


class OwnerAnswerChecklist(unittest.TestCase):
    def test_steps_record_then_update_then_lint_then_act(self):
        self.assertIn(ANSWER_HEADING, COMMUNICATION)
        self.assertEqual(answer_problems(ANSWER), [])

    def test_the_record_step_names_a_source(self):
        found = steps(ANSWER)
        self.assertEqual(len(found), 4)
        first = found[0][1]
        self.assertRegex(first, r'(?i)\bsource\b')
        self.assertRegex(first, r'(?i)\bfrom\b')
        self.assertRegex(first, r'(?i)\bdate\b|\bowner\b|\bquestion\b')

    def test_scope_keeps_status_read_only_and_names_lite(self):
        flat = sentences(ANSWER)
        self.assertTrue(any(has(s, r'\bstatus\b') and has(s, r'read-only') and has(s, r'records nothing') for s in flat))
        self.assertTrue(any(has(s, r'\blite\b') and has(s, r'first entry') for s in flat))
        self.assertTrue(has(' '.join(flat), r'\bplan\b') and has(' '.join(flat), r'\brun\b'))

    def test_an_answer_that_changes_nothing_needs_no_record(self):
        flat = sentences(ANSWER)
        self.assertTrue(any(has(s, r'changes nothing') and has(s, r'no record') for s in flat))
        self.assertTrue(any(has(s, r'\bsays so\b') for s in flat))

    def test_the_lint_step_restates_the_existing_consent_and_adds_none(self):
        found = steps(ANSWER)
        self.assertEqual(len(found), 4)
        third = found[2][1]
        self.assertRegex(third, r'(?i)\blint\b')
        self.assertRegex(third, r'(?i)\bauthori[sz]es\b')
        self.assertRegex(third, r'(?i)\bharness capability\b')
        self.assertRegex(third, r'(?i)\bnot run\b')
        self.assertNotRegex(third, r'(?i)\bwithout (asking|consent)\b')

    def test_the_section_has_its_anchor_once(self):
        self.assertEqual(COMMUNICATION.count(ANSWER_ANCHOR), 1)


class DispatchContract(unittest.TestCase):
    def test_contract_has_five_parts_in_order(self):
        self.assertIn(DISPATCH_HEADING, COMMUNICATION)
        self.assertEqual(dispatch_problems(DISPATCH), [])

    def test_contract_adds_no_authority_and_requires_a_return_check(self):
        flat = sentences(DISPATCH)
        self.assertTrue(any(has(s, r'dispatch adds no authority') for s in flat))
        self.assertTrue(any(has(s, r'without a return check') and has(s, r'incomplete') for s in flat))

    def test_worked_example_obeys_the_contract_in_sixty_words(self):
        block = example_block(DISPATCH)
        self.assertTrue(block.strip(), 'the section needs a fenced worked example')
        self.assertLessEqual(len(block.split()), 60)
        self.assertEqual(dispatch_problems(block), [])

    def test_the_section_has_its_anchor_once(self):
        self.assertEqual(COMMUNICATION.count(DISPATCH_ANCHOR), 1)

    def test_team_template_points_to_the_contract_anchor(self):
        lines = [line for line in TEAM.split('\n') if POINTER_SPAN in line]
        self.assertEqual(len(lines), 1)
        pointer = lines[0]
        self.assertRegex(pointer, r'(?i)outside a task brief')
        self.assertRegex(pointer, r'(?i)\bfollows?\b')
        self.assertEqual(len(sentences(pointer)), 1)
        self.assertNotIn('](', pointer, 'a Markdown link would not resolve in a workspace copy')
        self.assertIn(DISPATCH_ANCHOR, COMMUNICATION)

    def test_the_pointer_follows_the_sizing_paragraph(self):
        lines = TEAM.split('\n')
        pointer = next((i for i, line in enumerate(lines) if POINTER_SPAN in line), -1)
        sizing = next(i for i, line in enumerate(lines) if line.startswith('## Team sizing'))
        wave = next(i for i, line in enumerate(lines) if line.startswith('## Wave gates'))
        self.assertTrue(sizing < pointer < wave)
        self.assertTrue(any('create no second lifecycle or budget' in line for line in lines[sizing:pointer]))


class NewTextWriting(unittest.TestCase):
    def test_new_sentences_stay_within_twenty_five_words(self):
        pointer = [line for line in TEAM.split('\n') if POINTER_SPAN in line]
        for name, text in (('answer', ANSWER), ('dispatch', DISPATCH), ('pointer', '\n'.join(pointer))):
            self.assertTrue(text.strip(), name)
            plain = re.sub(r'`[^`]*`', ' ', strip_fences(text))
            plain = re.sub(r'(?m)^\s*(\d+\.|[-*])\s+', '', plain)
            for sentence in re.split(r'(?<=[.!?:;])\s+', ' '.join(plain.split())):
                with self.subTest(name=name, sentence=sentence[:40]):
                    self.assertLessEqual(len(sentence.split()), 25)

    def test_new_text_holds_no_workspace_id_or_case_label(self):
        pointer = [line for line in TEAM.split('\n') if POINTER_SPAN in line]
        text = '\n'.join([ANSWER, DISPATCH] + pointer)
        self.assertTrue(text.strip())
        self.assertIsNone(re.search(r'\b(?:[DQRT]-\d+|P\d|[ADNRV]\d)\b', text))

    def test_new_text_names_no_vendor_model_or_harness(self):
        pointer = [line for line in TEAM.split('\n') if POINTER_SPAN in line]
        text = '\n'.join([ANSWER, DISPATCH] + pointer)
        self.assertTrue(text.strip())
        self.assertIsNone(re.search(r'(?i)\b(claude|anthropic|opus|sonnet|haiku|gpt|gemini|codex|cursor)\b', text))


class PredicateFaults(unittest.TestCase):
    """Each mutation breaks one property; the clean source must pass first, so a vacuous result cannot hide."""

    def mutated(self, source, predicate, mutate):
        self.assertEqual(predicate(source), [], 'the clean source must pass before it is mutated')
        changed = mutate(source)
        self.assertNotEqual(changed, source, 'the mutation must change the text')
        return predicate(changed)

    def sources(self):
        return (('good fixture', GOOD_ANSWER, GOOD_DISPATCH), ('shipped text', ANSWER, DISPATCH))

    def test_swapped_lint_and_act_steps_fail(self):
        for name, answer, _ in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, lambda t: renumber_swap(t, 3, 4)))

    def test_swapped_record_and_update_steps_fail(self):
        for name, answer, _ in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, lambda t: renumber_swap(t, 1, 2)))

    def test_a_record_step_without_a_source_fails(self):
        def strip_source(text):
            text = re.sub(r'(?i)\bsource\b', 'reason', text)
            text = re.sub(r'(?i)\bFrom\b', 'Field', text)
            return text.replace('question id', 'note').replace('date', 'time').replace("owner's", 'their')
        for name, answer, _ in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, strip_source))

    def test_a_checklist_without_the_status_sentence_fails(self):
        def drop(text):
            return '\n'.join(line for line in text.split('\n') if 'read-only' not in line)
        for name, answer, _ in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, drop))

    def test_a_contract_without_the_return_check_part_fails(self):
        for name, _, dispatch in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(dispatch, dispatch_problems, lambda t: drop_item(t, 5)))

    def test_a_worked_example_without_a_return_check_fails(self):
        example = '1. Goal: one result.\n2. Inputs: /work/repo.\n3. Forbidden actions: edits.\n4. Return shape: a table.\n'
        self.assertTrue(dispatch_problems(example))
        block = example_block(DISPATCH)
        self.assertEqual(dispatch_problems(block), [], 'the shipped example must pass before it is mutated')
        trimmed = drop_item(block, 5)
        self.assertNotEqual(trimmed, block)
        self.assertTrue(dispatch_problems(trimmed))

    def test_a_step_four_with_only_the_word_exact_fails(self):
        def exact_only(text):
            return re.sub(r'(?m)^(\s*4\.\s+).*$', r'\1Report the exact lint result.', text)
        for name, answer, _ in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, exact_only))

    def test_anchor_words_in_one_paragraph_without_list_items_fail(self):
        for name, answer, dispatch in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, as_one_paragraph))
                self.assertTrue(self.mutated(dispatch, dispatch_problems, as_one_paragraph))

    def test_a_missing_no_record_path_fails(self):
        for name, answer, _ in self.sources():
            with self.subTest(source=name):
                self.assertTrue(self.mutated(answer, answer_problems, lambda t: t.replace('says so', 'acts')))


class ValidAlternatives(unittest.TestCase):
    def test_reworded_numbered_steps_with_then_pass(self):
        text = """
Under PLAN or RUN, handle each owner answer in this order.

1. Record the decision in the decisions file with its source, the heading date and the From field, then tell the owner.
2. Update each affected row in the question, board and plan tables.
3. Run the workspace lint, using the authorized script or an equivalent harness capability, and report the lint as not run when neither exists.
4. Then act on the decision.

An answer that changes nothing needs no record; the coordinator says so.
Standalone STATUS stays read-only, so it records nothing. A Lite workspace creates its decisions file with the first entry.
"""
        self.assertEqual(answer_problems(text), [])

    def test_bullets_that_begin_with_ordinal_words_pass(self):
        text = """
In a PLAN or RUN session, answer in order.

- First, record the decision with its source: the date and the From field.
- Second, update every row the decision touches.
- Third, run the lint with the script the request authorizes or an equivalent harness capability, else report it as not run.
- Fourth, act on the decision.

An answer that changes nothing needs no record, and the coordinator says so.
Standalone STATUS is read-only and records nothing. A Lite workspace creates its decisions file with the first entry.
"""
        self.assertEqual(answer_problems(text), [])
        dispatch = """
- First, state the goal.
- Second, list the inputs as absolute paths.
- Third, name the forbidden actions.
- Fourth, give the return shape.
- Fifth, give the return check.
"""
        self.assertEqual(dispatch_problems(dispatch), [])

    def test_fixtures_pass_their_own_predicates(self):
        self.assertEqual(answer_problems(GOOD_ANSWER), [])
        self.assertEqual(dispatch_problems(GOOD_DISPATCH), [])


if __name__ == '__main__':
    unittest.main()
