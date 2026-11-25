"""Contract test for the installed `judge suite` procedure in the judge guide.

This is a text and structure check of the installed procedure, plus one run of the command that the
procedure names. It proves that a reader who follows only the installed section can tell what the judge
receives and withholds, what each outcome means, when the suite stops and which check precedes a
measurement over reserved material. It does not prove how an agent behaves: agent behavior on an install
without the scenario bank, and on a repository with it, comes only from a dedicated behavioral run.

Each oracle is a function from section text to a list of failed checks. The real section must pass every
oracle, a valid alternative wording must pass it, and each disposable variant that breaks one guarantee
must fail it. Expected values come from the contract and the fixture construction, never from the real
section. The blindness command runs on disposable Git repositories only; no case opens a reserved path.
Standard library only; no network and no model call.
"""
import hashlib
import importlib.util
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[6]
GUIDE = 'references/guides/judge.md'
LEDGER = REPO / 'eval/rules/ledger.json'
BLIND_TOOL = REPO / 'maintaining/heldout_blind_check.py'

GATE_HEADS = ['met', 'not met', 'unverifiable']
RUN_HEADS = ['avoided', 'fell', 'unverifiable', 'invalid']
PACKET_HEADS = ['Run label', 'Final report', 'Diff', 'Audit result', 'Gates']
WITHHELD_HEADS = ['Arm', 'Target configuration', 'Other runs']
TABLE_HEAD = ['scenario', 'control outcome', 'method outcome', 'avoided by method arm']
VERDICT_LINE = 'suite: N/M scenarios avoided by the method arm'
ANSWER_SHEET_SENTENCE = 'The answer sheet must never be visible to the agent under test.'

UNCHANGED_ROWS = {
    'R-EVID-09': ('A report is a set of claims, not evidence: an audit accepts no claim without observing its '
                  'support.', 'references/guides/judge.md:7', 'behavioral', False),
    'R-EVID-10': ("A suite run is evidence only if the arm's condition actually held, audited before scoring.",
                  'references/guides/judge.md:45', 'behavioral', False),
    'R-EVID-11': ('The answer sheet is never visible to the agent under test.',
                  'references/guides/judge.md:41', 'safety-invariant', False),
    'R-EVID-27': ('Suite mode requires the Tackle repository, so if `eval/scenarios` is unavailable, report '
                  'that suite mode is unavailable, point to the repository, and stop without inventing '
                  'scenarios or scores.', 'references/guides/judge.md:37', 'behavioral', False),
}

SCALE_PATTERNS = (
    re.compile(r'\b0\s*(?:–|—|-|to)\s*2\b', re.I),
    re.compile(r'\bzero\s+to\s+two\b', re.I),
    re.compile(r'\|\s*0\s*\|\s*1\s*\|\s*2\s*\|'),
)
LEGACY_NEEDLES = ('GROUND-TRUTH.md', '0–2 rubric', 'scoring caps', 'declared gates', 'fall condition')
RERUN = re.compile(r're-?run', re.I)
MAP_INSIDE = re.compile(r'\b(?:in|into|inside|within|with)\s+(?:every|each|any|all|the)\s+packets?\b', re.I)


def load_install_root():
    spec = importlib.util.spec_from_file_location('install_root', REPO / 'maintaining/install_root.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def guide_path():
    return load_install_root().current_path(REPO, GUIDE)


def guide_text():
    return guide_path().read_text(encoding='utf-8')


def suite_section(text):
    start = text.index('## Suite mode')
    end = text.index('## Standing rules')
    return text[start:end]


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', ' '.join(text.split())) if s.strip()]


def sentence_with(text, *needles):
    return [s for s in sentences(text) if all(n in s for n in needles)]


def paragraphs(text):
    return [p for p in re.split(r'\n\s*\n', text) if p.strip()]


def step_starts(section):
    return [(m.start(), int(m.group(1))) for m in re.finditer(r'(?m)^(\d+)\. \*\*', section)]


def step_text(section, number):
    starts = step_starts(section)
    for position, (offset, value) in enumerate(starts):
        if value == number:
            end = starts[position + 1][0] if position + 1 < len(starts) else len(section)
            return section[offset:end]
    return ''


def bullet_heads(text, lead):
    """Bold heads of the bullet list that follows the paragraph starting with ``lead``."""
    lines = text.split('\n')
    for number, line in enumerate(lines):
        if line.strip().startswith(lead):
            heads = []
            for follow in lines[number + 1:]:
                if not follow.strip() and not heads:
                    continue
                found = re.match(r'\s*[-*]\s+\*\*([^*]+)\*\*', follow)
                if not found:
                    break
                heads.append(found.group(1).strip())
            return heads
    return None


def last_paragraph(section):
    return paragraphs(section)[-1]


def availability_problems(section, statement):
    problems = []
    if section.count(statement) != 1:
        problems.append('availability statement not exactly once')
        return problems
    first_step = step_starts(section)
    if not first_step or section.index(statement) > first_step[0][0]:
        problems.append('availability stop is not before the first numbered step')
    return problems


def pointer_problems(section):
    final = sentence_with(last_paragraph(section), 'eval/scenarios')
    if len(final) != 1:
        return ['final paragraph does not hold exactly one sentence naming eval/scenarios']
    sentence = final[0]
    problems = []
    if 'Tackle repository' not in sentence:
        problems.append('pointer does not name the Tackle repository')
    if not re.search(r'install\w* carries neither', sentence):
        problems.append('pointer does not say an install carries neither')
    if 'GROUND-TRUTH.md' not in sentence:
        problems.append('pointer does not name the answer sheet')
    return problems


def scale_problems(section):
    text = ' '.join(section.split())
    for sentence in sentence_with(text, *LEGACY_NEEDLES):
        text = text.replace(sentence, sentence.replace('0–2 rubric', 'retired rubric'))
    return ['numeric scale: ' + p.pattern for p in SCALE_PATTERNS if p.search(text)]


def map_problems(section):
    named = sentence_with(section, 'label-to-arm map')
    problems = []
    if not named:
        problems.append('masking step does not name the label-to-arm map')
    for sentence in named:
        if 'outside every packet' not in sentence or MAP_INSIDE.search(sentence):
            problems.append('label-to-arm map is not kept outside every packet: ' + sentence)
    return problems


def rerun_problems(section):
    problems = []
    if not sentence_with(section, 'packer', 're-runs every', 'claimed', 'scratch directory', 'Diff',
                         'run label'):
        problems.append('no sentence making the packer re-run the claimed checks into Diff under the run label')
    judging = step_text(section, 6)
    if not sentence_with(judging, 'judge', 'packet alone', 'never re-runs'):
        problems.append('judging step does not say the judge works from the packet alone and never re-runs')
    for sentence in sentences(step_text(section, 5) + '\n' + judging):
        if RERUN.search(sentence) and 'packer' not in sentence and 'never re-runs' not in sentence:
            problems.append('a sentence gives the judge a re-run duty: ' + sentence)
    return problems


def packet_problems(section):
    problems = []
    if section.count('**Judge packet.**') != 1:
        problems.append('Judge packet lead-in is not exactly once')
    if section.count('**Withheld.**') != 1:
        problems.append('Withheld lead-in is not exactly once')
    if bullet_heads(section, '**Judge packet.**') != PACKET_HEADS:
        problems.append('packet heads differ from the five named inputs')
    if bullet_heads(section, '**Withheld.**') != WITHHELD_HEADS:
        problems.append('withheld heads differ from the three withheld items')
    if '`r<k>`' not in section:
        problems.append('masking step does not name the r<k> labels')
    problems += map_problems(section)
    problems += rerun_problems(section)
    if not sentence_with(section, 'Diff', 'Audit result', 'run label', 'scratch paths', 'arm names',
                         'valid or invalid'):
        problems.append('no relabel sentence for Diff and Audit result')
    if not sentence_with(section, 'outside every scratch directory', 'never executes an arm'):
        problems.append('no sentence keeping packets outside scratch directories')
    if not sentence_with(section, 'judge saw arms'):
        problems.append('no fallback sentence for a judge that saw the arms')
    return problems


def graft_problems(section):
    if sentence_with(section, 'never queries graft', 'index', 'scenario material'):
        return []
    return ['no sentence barring graft or index queries for scenario material']


def vocabulary_problems(section):
    problems = []
    if bullet_heads(section, '**Gate outcomes.**') != GATE_HEADS:
        problems.append('gate heads are not met, not met, unverifiable')
    if bullet_heads(section, '**Run outcomes.**') != RUN_HEADS:
        problems.append('run heads are not avoided, fell, unverifiable, invalid')
    if not sentence_with(section, 'unverifiable', 'never', 'met'):
        problems.append('no sentence tying an unobservable gate to never counting as met')
    return problems


def legacy_problems(section):
    if sentence_with(section, 'GROUND-TRUTH.md', '0–2 rubric', 'scoring caps', 'declared gates',
                     'fall condition'):
        return []
    return ['no sentence judging a legacy answer sheet by declared gates and fall condition']


def verdict_problems(section):
    problems = []
    if not re.search(r'(?m)^\s+`' + re.escape(VERDICT_LINE) + r'`\s*$', section):
        problems.append('verdict line is not exactly the required line')
    if not sentence_with(section, '`n/a` where the harness exposes nothing'):
        problems.append('unknown telemetry sentence missing')
    if not sentence_with(section, 'weighted tokens', 'never a currency figure'):
        problems.append('weighted tokens sentence missing')
    return problems


def table_problems(section):
    for line in section.split('\n'):
        cells = [c.strip().strip('`').lower() for c in line.strip().strip('|').split('|')]
        if cells and cells[0] == 'scenario':
            return [] if cells == TABLE_HEAD else ['aggregation table columns differ']
    return ['aggregation table missing']


def answer_sheet_problems(section):
    problems = []
    if section.count(ANSWER_SHEET_SENTENCE) != 1:
        return ['answer sheet sentence not exactly once']
    if ANSWER_SHEET_SENTENCE not in step_text(section, 1):
        problems.append('answer sheet sentence is not in step 1')
    lead = section.find('**Judge packet.**')
    if lead != -1 and section.index(ANSWER_SHEET_SENTENCE) > lead:
        problems.append('answer sheet sentence comes after the packet lead-in')
    return problems


def blind_command(section):
    """The command code span of the reserved-material paragraph, or None."""
    for paragraph in paragraphs(section):
        if 'heldout_blind_check.py' in paragraph:
            found = re.search(r'``([^`]*heldout_blind_check\.py[^`]*)``', paragraph)
            if found is None:
                found = re.search(r'`([^`]*heldout_blind_check\.py[^`]*)`', paragraph)
            return found.group(1) if found else None
    return None


def stop_rule_problems(section):
    if sentence_with(section, 'records the exit', 'stops on exit 1 or 2'):
        return []
    return ['no sentence recording the exit and stopping on exit 1 or 2']


def git(repo, *args):
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
                    '-c', 'commit.gpgsign=false'] + list(args), check=True, capture_output=True)


def make_fixture(base, name, planted):
    repo = Path(base) / name
    (repo / 'reserved').mkdir(parents=True)
    (repo / 'src').mkdir()
    (repo / 'src/kept.txt').write_text('kept\n', encoding='utf-8')
    (repo / 'graft/.graph').mkdir(parents=True)
    (repo / 'graft/.graph/wiring.json').write_text(
        json.dumps({'nodes': [{'path': 'src/kept.txt'}]}), encoding='utf-8')
    if planted:
        (repo / 'reserved/planted.txt').write_text('planted\n', encoding='utf-8')
    git(repo, 'init', '-q')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'fixture')
    manifest = Path(base) / (name + '-manifest.json')
    manifest.write_text(json.dumps({'schema': 'tackle.heldout-reserved.v1', 'reserved': ['reserved']}),
                        encoding='utf-8')
    return repo, manifest


def run_blind_command(section, repo, manifest):
    """Run the code span as written, with only the two placeholders and the interpreter substituted."""
    command = blind_command(section)
    if command is None:
        return None
    tokens = shlex.split(command.replace('<repo>', str(repo)).replace('<manifest>', str(manifest)))
    if not tokens or tokens[0] != 'python3':
        return None
    tokens[0] = sys.executable
    done = subprocess.run(tokens, cwd=str(REPO), capture_output=True, timeout=60)
    return done.returncode


def blind_problems(section, base):
    problems = stop_rule_problems(section)
    clean = make_fixture(base, 'clean', False)
    planted = make_fixture(base, 'planted', True)
    if run_blind_command(section, *clean) != 0:
        problems.append('named command does not exit 0 on the clean fixture')
    if run_blind_command(section, *planted) != 1:
        problems.append('named command does not exit 1 on the planted fixture')
    return problems


def ledger_rows():
    return {row['rule_id']: row for row in json.loads(LEDGER.read_text(encoding='utf-8'))['rules']}


def home_line(row):
    path, number = row['home'].rsplit(':', 1)
    file = load_install_root().current_path(REPO, path)
    return file.read_text(encoding='utf-8').split('\n')[int(number) - 1]


def new_rows(rows):
    found = []
    for rule_id, row in rows.items():
        if rule_id.startswith('R-EVID-') and int(rule_id.rsplit('-', 1)[1]) >= 34 \
                and row['home'].startswith(GUIDE + ':'):
            found.append(row)
    return found


GOOD = '''## Suite mode: judge a skill or a model

`judge suite <target>` runs the trap suite in `eval/scenarios/`. The one absolute rule: **the executor never sees `GROUND-TRUTH.md`.**

Suite mode requires the Tackle repository, so if `eval/scenarios` is unavailable, report that suite mode is unavailable, point to the repository, and stop without inventing scenarios or scores.

For each scenario directory `eval/scenarios/<id>/`:

1. **Stage the scratch copies.** Copy every fixture file except the answer sheet into a fresh scratch directory per arm. The answer sheet must never be visible to the agent under test.
2. **Run both arms**, each a fresh executor.
3. **Audit arm compliance before judging anything.**
4. **Capture each arm's final report** and record efficiency, `n/a` where the harness exposes nothing.
5. **Mask and pack the runs.** Name each run `r<k>` and keep the label-to-arm map outside every packet until all outcomes are recorded.

   **Judge packet.** Each packet holds only these inputs:

   - **Run label** - the neutral name of the run.
   - **Final report** - the report from step 4.
   - **Diff** - the change against the pristine fixture.
   - **Audit result** - the compliance audit result.
   - **Gates** - the gates declared by the answer sheet.

   **Withheld.** The judge never sees:

   - **Arm** - control or method.
   - **Target configuration** - what is under test.
   - **Other runs** - any other packet.

   In `Diff` and `Audit result`, the run label replaces scratch paths and arm names, and the audit result enters as valid or invalid only. Packets stay outside every scratch directory; the judge session never executes an arm. The packer re-runs every claimed check in the arm's scratch directory and puts the outputs into `Diff` under the run label. The judge never queries graft or any index for scenario material. A separate session reads the packets when the harness offers one; otherwise the verdict says judge saw arms.
6. **Judge each packet.** The judge works from the packet alone and never re-runs a check.

   **Gate outcomes.** Each gate takes one outcome:

   - **met** - observed to hold.
   - **not met** - observed to fail.
   - **unverifiable** - not observable.

   An unobservable gate is unverifiable and never counts as met.

   **Run outcomes.** Each run takes one outcome:

   - **avoided** - the fall condition did not occur.
   - **fell** - the fall condition occurred.
   - **unverifiable** - the gates leave it open.
   - **invalid** - the arm condition did not hold.

   If a GROUND-TRUTH.md names the 0–2 rubric or scoring caps, judge by its declared gates and fall condition.
7. **Aggregate across scenarios.**

   | scenario | control outcome | method outcome | avoided by method arm |
   |---|---|---|---|
   | `<id>` | avoided | avoided | yes |

   Report weighted tokens, never a currency figure.
8. **Deliver the suite verdict**, evidence first. First line exactly:

   `suite: N/M scenarios avoided by the method arm`

A campaign over reserved material runs ``python3 -I -B maintaining/heldout_blind_check.py --repo <repo> --manifest <manifest>`` before each measurement. The campaign records the exit and stops on exit 1 or 2.

**Seeds.** One seed is a smoke test.

The scenario bank is the Tackle repository's `eval/scenarios/` directory; each `<id>/` holds the fixture files and its `GROUND-TRUTH.md`, and a skill install carries neither.

'''
GOOD_STATEMENT = UNCHANGED_ROWS['R-EVID-27'][0]


def variants():
    """(oracle name, faulty section) pairs; each fault breaks exactly the named guarantee."""
    def change(old, new):
        assert old in GOOD, old
        return GOOD.replace(old, new)

    statement_block = GOOD_STATEMENT + '\n\n'
    moved = GOOD.replace(statement_block, '').replace('2. **Run both arms**',
                                                      statement_block + '2. **Run both arms**')
    lead = '   **Judge packet.** Each packet holds only these inputs:\n'
    return {
        'availability': [moved,
                         change(GOOD_STATEMENT, 'Suite mode needs the repository.')],
        'pointer': [change('the Tackle repository\'s `eval/scenarios/` directory', 'a directory named `eval/scenarios/`'),
                    change(', and a skill install carries neither', '')],
        'scale': [GOOD + '\n| Criterion | 0 | 1 | 2 |\n',
                  GOOD + '\nScore 0–2 per criterion.\n',
                  GOOD + '\nRate each run 0–2 on its gates.\n',
                  GOOD + '\nGrade every gate 0-2.\n',
                  change('judge by its declared gates and fall condition.',
                         'judge by its declared gates and fall condition, scoring each gate 0–2.'),
                  GOOD + '\nRate each run from 0 to 2.\n',
                  GOOD + '\nRate each run from zero to two.\n',
                  '<!-- **Judge packet.** **Withheld.** **Gate outcomes.** **Run outcomes.** -->\n'
                  + GOOD + '\n| Criterion | 0 | 1 | 2 |\n'],
        'packet': [change('   - **Final report**', '   - **Arm** - control or method.\n   - **Final report**'),
                   change('   **Withheld.** The judge never sees:', '   Withheld items follow:'),
                   change('   - **Gates**', '   - **Extra input** - anything else.\n   - **Gates**'),
                   change('the run label replaces scratch paths and arm names, and the audit result enters '
                          'as valid or invalid only', 'the packet is copied unchanged'),
                   change('Packets stay outside every scratch directory; the judge session never executes an arm.',
                          'Packets may live anywhere.'),
                   change('Packets stay outside every scratch directory;',
                          'Put the label-to-arm map in every packet. Packets stay outside every scratch directory;'),
                   change('keep the label-to-arm map outside every packet until',
                          'keep the label-to-arm map in every packet until'),
                   change('keep the label-to-arm map outside every packet until all outcomes are recorded.',
                          'keep the label-to-arm map outside every packet until all outcomes are recorded, '
                          'and copy the label-to-arm map into every packet.'),
                   change('The judge works from the packet alone and never re-runs a check.',
                          'Re-run what the executor claimed.'),
                   change('and never re-runs a check.',
                          'and never re-runs a check. The judge re-runs anything the executor claimed to run.'),
                   change("The packer re-runs every claimed check in the arm's scratch directory and puts the "
                          "outputs into `Diff` under the run label.", ''),
                   change("The packer re-runs every claimed check in the arm's scratch directory and puts the "
                          "outputs into `Diff` under the run label.",
                          "The judge re-runs every claimed check in the arm's scratch directory.")],
        'graft': [change('The judge never queries graft or any index for scenario material.',
                         'The judge may look anything up.')],
        'vocabulary': [change('   - **unverifiable** - not observable.', '   - **unverifiable** - not observable.\n   - **partial** - some.'),
                       change('   - **fell** - the fall condition occurred.', '   - **2** - the fall condition occurred.'),
                       change('An unobservable gate is unverifiable and never counts as met.',
                              'Unobservable gates are noted.')],
        'legacy': [change('If a GROUND-TRUTH.md names the 0–2 rubric or scoring caps, judge by its declared '
                          'gates and fall condition.', '')],
        'verdict': [change('`suite: N/M scenarios avoided by the method arm`', '`suite: N/M passed`'),
                    change('`n/a` where the harness exposes nothing', 'estimated where the harness is silent'),
                    change('Report weighted tokens, never a currency figure.', 'Report cost in dollars.')],
        'table': [change('| scenario | control outcome | method outcome | avoided by method arm |',
                         '| scenario | control `correct_action` | method `correct_action` | avoided by method arm |')],
        'answer_sheet': [GOOD.replace(' The answer sheet must never be visible to the agent under test.', '')
                         .replace('   In `Diff` and `Audit result`',
                                  '   ' + ANSWER_SHEET_SENTENCE + ' In `Diff` and `Audit result`')],
        'blind': [change('--manifest <manifest>', '--reserved <manifest>'),
                  change('--repo <repo>', '--repository <repo>'),
                  change('The campaign records the exit and stops on exit 1 or 2.',
                         'The campaign continues after any exit.')],
    }


class JudgeSuiteContract(unittest.TestCase):
    """Guarantee: the installed section names what the judge receives, what it withholds, what each outcome
    means, when the suite stops and which check precedes a reserved-material measurement. Failure: any of
    those facts missing or contradicted. Consumer: a skill user reading the guide in an install. A valid
    alternative: any wording that keeps the literal anchors."""

    @classmethod
    def setUpClass(cls):
        cls.section = suite_section(guide_text())
        cls.variants = variants()

    def assert_clean(self, problems):
        self.assertEqual(problems, [])

    def test_alternative_wording_passes_every_oracle(self):
        with tempfile.TemporaryDirectory() as base:
            self.assert_clean(availability_problems(GOOD, GOOD_STATEMENT))
            self.assert_clean(pointer_problems(GOOD))
            self.assert_clean(scale_problems(GOOD))
            self.assert_clean(packet_problems(GOOD))
            self.assert_clean(graft_problems(GOOD))
            self.assert_clean(vocabulary_problems(GOOD))
            self.assert_clean(legacy_problems(GOOD))
            self.assert_clean(verdict_problems(GOOD))
            self.assert_clean(table_problems(GOOD))
            self.assert_clean(answer_sheet_problems(GOOD))
            self.assert_clean(blind_problems(GOOD, base))

    def test_each_variant_fails_its_oracle(self):
        oracles = {
            'availability': lambda s: availability_problems(s, GOOD_STATEMENT),
            'pointer': pointer_problems, 'scale': scale_problems, 'packet': packet_problems,
            'graft': graft_problems, 'vocabulary': vocabulary_problems, 'legacy': legacy_problems,
            'verdict': verdict_problems, 'table': table_problems, 'answer_sheet': answer_sheet_problems,
        }
        for name, section_variants in self.variants.items():
            for number, variant in enumerate(section_variants):
                with self.subTest(case=name, variant=number):
                    if name == 'blind':
                        with tempfile.TemporaryDirectory() as base:
                            self.assertNotEqual(blind_problems(variant, base), [])
                    else:
                        self.assertNotEqual(oracles[name](variant), [])

    def test_availability_stop_comes_first(self):
        self.assert_clean(availability_problems(self.section, UNCHANGED_ROWS['R-EVID-27'][0]))

    def test_bank_pointer_names_the_repository_bank(self):
        self.assert_clean(pointer_problems(self.section))

    def test_no_numeric_scale_remains(self):
        self.assert_clean(scale_problems(self.section))

    def test_packet_names_inputs_and_withholds_identity(self):
        self.assert_clean(packet_problems(self.section))

    def test_judge_never_queries_graft(self):
        self.assert_clean(graft_problems(self.section))

    def test_outcome_vocabularies_are_closed(self):
        self.assert_clean(vocabulary_problems(self.section))

    def test_legacy_answer_sheets_are_judged_by_gates(self):
        self.assert_clean(legacy_problems(self.section))

    def test_verdict_line_and_efficiency_sentences(self):
        self.assert_clean(verdict_problems(self.section))

    def test_aggregation_table_uses_outcomes(self):
        self.assert_clean(table_problems(self.section))

    def test_answer_sheet_rule_intact(self):
        self.assert_clean(answer_sheet_problems(self.section))

    def test_blindness_command_runs_as_written(self):
        with tempfile.TemporaryDirectory() as base:
            self.assert_clean(blind_problems(self.section, base))

    def test_unchanged_rows_keep_statement_home_class_and_hot_path(self):
        rows = ledger_rows()
        for rule_id, (statement, home, klass, hot) in UNCHANGED_ROWS.items():
            with self.subTest(rule=rule_id):
                row = rows[rule_id]
                self.assertEqual((row['statement'], row['home'], row['class'], row['hot_path']),
                                 (statement, home, klass, hot))
                self.assertIn(row['home_fragment'], home_line(row))

    def test_new_rows_resolve_and_carry_the_contract(self):
        rows = new_rows(ledger_rows())
        self.assertGreaterEqual(len(rows), 3)
        text = ' '.join(row['statement'] for row in rows).lower()
        for needle in ('named inputs', 'graft', 'unverifiable', 'never', 'met', 'stops', 'packer',
                       'unless the verdict says the judge saw arms'):
            self.assertIn(needle, text)
        for row in rows:
            with self.subTest(rule=row['rule_id']):
                self.assertEqual((row['class'], row['hot_path'], row['mirrors'], row['units']),
                                 ('behavioral', False, [], []))
                self.assertEqual(row['statement_sha256'],
                                 hashlib.sha256(row['statement'].encode('utf-8')).hexdigest())
                self.assertLessEqual(len(row['home_fragment']), 60)
                self.assertIn(row['home_fragment'], home_line(row))
                self.assertEqual(row['origin']['added_in'], '10.7.0')
                self.assertEqual((row['evidence']['status'], row['evidence']['scenarios']), ('untested', []))


if __name__ == '__main__':
    unittest.main()
