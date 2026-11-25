"""Every compiled brief keeps its six common verification fields, whether or not it has a rollout section.

`references/task.tmpl.md` places Task check, Related regression check, Quality axes, Verification ownership, Review and
Recovery as bullets under the shared acceptance heading, before the optional rollout section. A planner who omits the
rollout section for a task with no shipped path therefore keeps them, and the distributed brief keeps the section with
its deployment and reversal requirements. The shared field reader finds the fields by name, the plan template's rollout
section holds none of them, and fixtures with the fields misplaced, missing, written as prose or repeated with a
different value are rejected while valid alternative layouts are accepted.

The module also exposes `render`, `field_labels` and `missing_common_fields` for the acceptance script.
"""
import importlib.util
from pathlib import Path
import re
import sys
import unittest


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
TEMPLATE = INSTALL / 'references/task.tmpl.md'
PLAN_TEMPLATE = INSTALL / 'references/plan.tmpl.md'
_spec = importlib.util.spec_from_file_location('decompose_check_under_test', INSTALL / 'scripts/decompose_check.py')
decompose_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(decompose_check)

COMMON = ['Task check', 'Related regression check', 'Quality axes', 'Verification ownership', 'Review', 'Recovery']
READER_FIELDS = ['Detail', 'Write scope', 'Depends on', 'Effort', 'Related regression check', 'Consumes', 'Produces']
ACCEPTANCE = '## Acceptance and recovery'
ROLLOUT = '### Rollout and reversibility (only for a shipped path)'
READY = '### Definition of ready'
GUIDANCE_START = '{{Flag shipped paths here.'
OMIT = 'Omit this section when the Write scope has no shipped path.'
FIELD_LINE = re.compile(r'\s*(?:-\s*)?\*\*([^*:]+)(?:\*\*\s*:|:\*\*)\s*(.*?)\s*')
HEADING = re.compile(r'(#{1,6}) +\S')
DISTRIBUTED_SECTION = [
    '- **Revert procedure**: revert the task commit; no flag exists.',
    '- **Disabled behavior unchanged**: the flag-off check passes.',
]


def lines_of(text):
    return text.replace('\r\n', '\n').split('\n')


def heading_levels(lines):
    """(index, level) of each heading outside fenced code."""
    found, fenced = [], False
    for index, line in enumerate(lines):
        if line.startswith('```'):
            fenced = not fenced
        elif not fenced and HEADING.match(line):
            found.append((index, len(HEADING.match(line).group(1))))
    return found


def rollout_span(lines):
    """Half-open line range of the rollout section: its heading up to the next heading of level 3 or above."""
    start = next((i for i, line in enumerate(lines) if line.startswith('### Rollout')), None)
    if start is None:
        return None
    end = next((i for i, level in heading_levels(lines) if i > start and level <= 3), len(lines))
    return start, end


def render(template_text, mode):
    """The brief a planner copies: `internal` drops the whole rollout section, `internal-with-section` keeps it as
    the template words it, and `distributed` keeps it with a revert procedure and a disabled-behavior check in place
    of the guidance."""
    if mode not in ('internal', 'distributed', 'internal-with-section'):
        raise ValueError('unknown mode ' + mode)
    lines = lines_of(template_text)
    span = rollout_span(lines)
    if span is None or mode == 'internal-with-section':
        return '\n'.join(lines)
    start, end = span
    if mode == 'internal':
        return '\n'.join(lines[:start] + lines[end:])
    first = next((i for i in range(start, end) if lines[i].startswith(GUIDANCE_START)), None)
    last = next((i for i in range(start, end) if OMIT in lines[i]), None)
    if first is None or last is None:
        return '\n'.join(lines)
    return '\n'.join(lines[:first] + DISTRIBUTED_SECTION + lines[last + 1:])


def field_labels(brief_text):
    """The field names the shared reader finds in a brief."""
    return list(decompose_check.task_fields(brief_text))


def missing_common_fields(brief_text):
    """Common fields absent as bullets, plus one `duplicate <label>` entry for each repeated with a different value."""
    values = {label: [] for label in COMMON}
    for line in lines_of(brief_text):
        match = FIELD_LINE.fullmatch(line)
        if match and match[1] in values and line.lstrip().startswith('- '):
            values[match[1]].append(match[2])
    problems = [label for label in COMMON if not values[label]]
    problems += ['duplicate ' + label for label in COMMON if len(set(values[label])) > 1]
    return problems


def placement_problems(template_text):
    """Why the template misplaces the common fields or the rollout guidance; empty when it places them correctly."""
    lines = lines_of(template_text)
    problems = []
    acceptance = next((i for i, line in enumerate(lines) if line.startswith(ACCEPTANCE)), None)
    span = rollout_span(lines)
    ready = next((i for i, line in enumerate(lines) if line == READY), None)
    if acceptance is None or span is None or ready is None:
        return ['acceptance, rollout or ready heading missing']
    start, end = span
    acceptance_end = next((i for i, level in heading_levels(lines) if i > acceptance and level <= 2), len(lines))
    at = {}
    for label in COMMON:
        hits = [i for i, line in enumerate(lines) if line.startswith('- **' + label + '**:')]
        if len(hits) != 1:
            problems.append('%s occurs %d times' % (label, len(hits)))
            continue
        at[label] = hits[0]
        if not acceptance < hits[0] < acceptance_end:
            problems.append(label + ' stands outside the acceptance section')
        if hits[0] > start:
            problems.append(label + ' stands after the rollout heading')
    positions = [at[label] for label in COMMON if label in at]
    if positions != sorted(positions):
        problems.append('common fields are out of order')
    for index in range(start, end):
        match = FIELD_LINE.fullmatch(lines[index])
        if match and match[1] in COMMON:
            problems.append(match[1] + ' stands inside the rollout section')
    for marker in (GUIDANCE_START, OMIT):
        hits = [i for i, line in enumerate(lines) if marker in line]
        if len(hits) != 1:
            problems.append('rollout guidance text %r occurs %d times' % (marker, len(hits)))
        elif not start < hits[0] < ready:
            problems.append('rollout guidance text %r stands outside the rollout section' % marker)
    return problems


def block_span(lines):
    """The contiguous run of non-blank lines that starts at the Task check bullet."""
    first = next(i for i, line in enumerate(lines) if line.startswith('- **Task check**:'))
    last = first
    while last + 1 < len(lines) and lines[last + 1].strip():
        last += 1
    return first, last + 1


def fields_under_rollout(template_text):
    """The base layout: the six bullets after the rollout guidance, inside the rollout section."""
    lines = lines_of(template_text)
    first, last = block_span(lines)
    block = lines[first:last]
    rest = lines[:first] + lines[last + 1:]
    insert = next(i for i, line in enumerate(rest) if line == READY) - 1
    return '\n'.join(rest[:insert] + [''] + block + rest[insert:])


def guidance_above_heading(template_text):
    lines = lines_of(template_text)
    start = next(i for i, line in enumerate(lines) if line.startswith('### Rollout'))
    first = next(i for i, line in enumerate(lines) if line.startswith(GUIDANCE_START))
    last = next(i for i, line in enumerate(lines) if OMIT in line)
    paragraph = lines[first:last + 1]
    rest = lines[:first] + lines[last + 1:]
    return '\n'.join(rest[:start] + paragraph + [''] + rest[start:])


class CommonFieldsKeepTheirPlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = TEMPLATE.read_text(encoding='utf-8')

    def test_shipped_template_places_the_common_fields_before_the_rollout_section(self):
        self.assertEqual(placement_problems(self.template), [])

    def test_internal_brief_keeps_every_common_and_reader_field_without_the_rollout_section(self):
        brief = render(self.template, 'internal')
        self.assertNotIn('Rollout', ''.join(line for line in lines_of(brief) if line.startswith('#')))
        self.assertEqual(missing_common_fields(brief), [])
        labels = field_labels(brief)
        for label in COMMON + READER_FIELDS:
            self.assertIn(label, labels)

    def test_distributed_brief_keeps_the_rollout_section_after_the_common_fields(self):
        raw = lines_of(self.template)
        start, end = rollout_span(raw)
        guidance = '\n'.join(raw[start:end])
        self.assertIn('revert procedure', guidance)
        self.assertIn('disabled behavior unchanged', guidance)
        brief = render(self.template, 'distributed')
        self.assertEqual(missing_common_fields(brief), [])
        lines = lines_of(brief)
        start, end = rollout_span(lines)
        section = '\n'.join(lines[start:end])
        for label in COMMON:
            self.assertNotIn('**' + label + '**', section)
        self.assertIn('Revert procedure', section)
        self.assertIn('Disabled behavior unchanged', section)
        review = next(i for i, line in enumerate(lines) if line.startswith('- **Recovery**:'))
        self.assertLess(review, start)

    def test_headings_and_the_shared_inputs_match_in_both_briefs(self):
        renders = {mode: lines_of(render(self.template, mode)) for mode in ('internal', 'distributed')}
        for mode, lines in renders.items():
            levels = heading_levels(lines)
            for (_, before), (_, after) in zip(levels, levels[1:]):
                self.assertLessEqual(after - before, 1, mode)
        distributed = renders['distributed']
        levels = dict((distributed[i], level) for i, level in heading_levels(distributed))
        self.assertEqual(levels[rollout_heading(distributed)], 3)
        self.assertEqual(levels[READY], 3)
        self.assertEqual(next(level for line, level in levels.items() if line.startswith(ACCEPTANCE)), 2)

        def outside(lines):
            span = rollout_span(lines)
            return lines if span is None else lines[:span[0]] + lines[span[1]:]
        self.assertEqual(outside(renders['internal']), outside(renders['distributed']))

    def test_rollout_heading_and_the_optional_section_mention_keep_their_form(self):
        lines = lines_of(self.template)
        headings = [line for line in lines if line.startswith('### Rollout')]
        self.assertEqual(len(headings), 1)
        self.assertTrue(headings[0].startswith(ROLLOUT))
        self.assertIn('optional Rollout section', self.template)

    def test_plan_template_rollout_section_holds_no_common_field(self):
        lines = lines_of(PLAN_TEMPLATE.read_text(encoding='utf-8'))
        start, end = rollout_span(lines)
        section = '\n'.join(lines[start:end])
        for label in COMMON:
            self.assertNotIn('**' + label + '**', section)
        self.assertRegex(section.lower(), r'revert|coexistence')

    def test_fields_moved_back_under_the_rollout_section_are_rejected(self):
        fixture = fields_under_rollout(self.template)
        self.assertNotEqual(placement_problems(fixture), [])
        self.assertEqual(sorted(missing_common_fields(render(fixture, 'internal'))), sorted(COMMON))

    def test_missing_check_stays_visible_to_the_readers(self):
        lines = lines_of(self.template)
        kept = [line for line in lines if not line.startswith('- **Related regression check**:')]
        fixture = '\n'.join(kept)
        self.assertEqual(missing_common_fields(fixture), ['Related regression check'])
        self.assertNotIn('Related regression check', decompose_check.task_fields(fixture))
        self.assertNotEqual(placement_problems(fixture), [])

    def test_labels_named_in_prose_do_not_count_as_fields(self):
        lines = lines_of(self.template)
        first, last = block_span(lines)
        prose = 'Every brief states ' + ', '.join(COMMON) + '.'
        fixture = '\n'.join(lines[:first] + [prose] + lines[last:])
        fields = decompose_check.task_fields(fixture)
        for label in COMMON:
            self.assertNotIn(label, fields)
        self.assertEqual(sorted(missing_common_fields(fixture)), sorted(COMMON))

    def test_conflicting_duplicate_of_a_common_field_is_reported(self):
        lines = lines_of(self.template)
        start, end = rollout_span(lines)
        fixture = '\n'.join(lines[:start + 1] + ['', '- **Review**: a different rubric entirely.'] + lines[start + 1:])
        with self.assertRaises(ValueError):
            decompose_check.task_fields(fixture)
        self.assertEqual(missing_common_fields(fixture), ['duplicate Review'])
        identical = '\n'.join(lines[:start + 1] + ['', next(l for l in lines if l.startswith('- **Review**:'))]
                              + lines[start + 1:])
        self.assertEqual(missing_common_fields(identical), [])

    def test_valid_alternative_layouts_are_accepted(self):
        lines = lines_of(self.template)
        first, _ = block_span(lines)
        subheading = '\n'.join(lines[:first] + ['### Common verification fields', ''] + lines[first:])
        self.assertEqual(missing_common_fields(subheading), [])
        self.assertEqual(placement_problems(subheading), [])
        self.assertEqual(missing_common_fields(render(subheading, 'internal')), [])
        crlf = self.template.replace('\n', '\r\n')
        self.assertIn('\r\n', crlf)
        self.assertEqual(missing_common_fields(crlf), [])
        self.assertEqual(missing_common_fields(render(crlf, 'internal')), [])
        self.assertEqual(placement_problems(crlf), [])
        recovery = next(i for i, line in enumerate(lines) if line.startswith('- **Recovery**:'))
        self.assertTrue(lines[recovery + 1].startswith('  '), 'the shipped Recovery bullet wraps onto a continuation line')

    def test_rollout_guidance_moved_above_its_heading_is_rejected(self):
        fixture = guidance_above_heading(self.template)
        problems = placement_problems(fixture)
        self.assertTrue(any('guidance' in problem for problem in problems), problems)


def rollout_heading(lines):
    return next(line for line in lines if line.startswith('### Rollout'))


if __name__ == '__main__':
    unittest.main()
