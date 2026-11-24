"""Structure checks for the retro's seed proposals (STRUCTURE ONLY).

These checks read the shipped retro guide, the retro template and the ledger. They show that the
required structure and statements are present. They do not show that an agent follows them: the
behavior evidence is a walkthrough review over the fixtures in `eval/lessons/fixtures/seed-proposals/`.

Every expected term is a literal in this file; the test reads no plan or brief.

Standard library only; no network, container or model call.
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
INSTALL = current_root(ROOT)

GUIDE = INSTALL / 'references/guides/retro.md'
TEMPLATE = INSTALL / 'references/retro.tmpl.md'
LEDGER = ROOT / 'eval/rules/ledger.json'
FIXTURES = ROOT / 'eval/lessons/fixtures/seed-proposals'

SECTION_ANCHOR = '<a id="seed-proposals-learning-loop"></a>'
SECTION_HEADING = '## Seed proposals (learning loop)'
RESULTS_HEADING = '## Where results go'
TEMPLATE_ANCHOR = '<a id="seed-proposals"></a>'
TEMPLATE_FIELDS = ['Action', 'Seed', 'Problem', 'Evidence', 'Relation to existing seeds',
                   'Closure proof', 'Owner answer']

REQUIRED_STATEMENTS = [
    ('per-candidate confirmation', 'confirm each seed candidate apart'),
    ('no write before a yes', 'no seed file changes before the explicit yes for that candidate'),
    ('silence is not a yes', 'silence is not a yes'),
    ('no re-ask after a no', 'never asks about a declined candidate again in the same retro'),
    ('match gives update or close', 'a match proposes an update or a closure, never a duplicate addition'),
    ('match judges the problem', 'match the problem, not the title'),
    ('closure cites revision and check', 'a closure cites a revision and a check'),
    ('closure needs proof', 'the retro proposes no closure without proof'),
    ('missing folder is reported', 'the retro reports a repository with no seed folder'),
    ('folder creation needs a yes', 'creating the folder needs its own yes'),
    ('ignore decision follows the scaffold', "follows the host repository's ignore decision"),
    ('states whether the folder is ignored', 'state whether the target folder is ignored'),
    ('tracked folders get references only', 'cites evidence by reference only'),
    ('intake list closure moves the item', 'moves the item from `## open` to `## shipped`'),
    ('closed seed is reopened by update', 'only as an update that reopens it'),
    ('seed without status is not edited', 'reports a seed without a status line and leaves it unedited'),
    ('intake list is exempt from the status line', 'the intake list carries no status line'),
    ('lesson goes to one place', 'a lesson is never proposed to both'),
    ('independent of the profile opt-in', 'do not depend on the profile opt-in'),
    ('seed answer leaves profile headers alone', 'never changes a profile header'),
    ('no side-effect writes', 'writes a seed only after the owner\'s yes for that candidate, never as a side effect'),
    ('no candidate states none', 'states `none` and asks no question'),
]


GUIDE_BATCH_FIELDS = ['Action', 'Seed', 'Problem', 'Evidence', 'Relation to existing seeds',
                      'Closure proof', 'Owner answer']
INTAKE_LIST_FIXTURE = 'intake-example.md'


def normalize(text):
    """Lower-case the text and collapse whitespace, so a literal matches across line wraps."""
    return re.sub(r'\s+', ' ', text.replace('’', "'")).strip().lower()


def seed_section(guide):
    """Return the text of the seed-proposals section of a guide, or None when it is missing."""
    if SECTION_ANCHOR not in guide or SECTION_HEADING not in guide:
        return None
    after = guide.split(SECTION_HEADING, 1)[1]
    return after.split('\n## ', 1)[0]


def missing_statements(guide):
    """Names of required statements absent from the guide's seed section."""
    section = seed_section(guide)
    if section is None:
        return ['section']
    flat = normalize(section)
    return [name for name, literal in REQUIRED_STATEMENTS if literal not in flat]


class TemplateSectionTests(unittest.TestCase):
    """Template section: the template carries the seed section after the reference plan candidate."""

    def setUp(self):
        self.text = TEMPLATE.read_text(encoding='utf-8')

    def test_the_anchor_exists_once(self):
        self.assertEqual(self.text.count(TEMPLATE_ANCHOR), 1)

    def test_the_section_follows_the_reference_plan_candidate(self):
        self.assertIn('## Reference plan candidate', self.text)
        self.assertGreater(self.text.index(TEMPLATE_ANCHOR), self.text.index('## Reference plan candidate'))

    def section(self):
        return self.text.split(TEMPLATE_ANCHOR, 1)[1].split('\nFor session usage', 1)[0]

    def test_the_section_carries_the_seven_fields_and_defaults_to_none(self):
        section = self.section()
        for field in TEMPLATE_FIELDS:
            self.assertIn('**%s**' % field, section, field)
        self.assertIn('{{none}}', section)
        self.assertIn('pending', section)

    def test_the_section_is_filled_whatever_the_profile_opt_in_says(self):
        section = self.section()
        self.assertIn('whatever the profile opt-in says', normalize(section))


class GuideSectionTests(unittest.TestCase):
    """Guide section: the guide's seed section exists above Where results go and states each rule."""

    def setUp(self):
        self.guide = GUIDE.read_text(encoding='utf-8')

    def test_the_heading_and_anchor_sit_above_where_results_go(self):
        self.assertEqual(self.guide.count(SECTION_ANCHOR), 1)
        self.assertEqual(self.guide.count(SECTION_HEADING), 1)
        self.assertLess(self.guide.index(SECTION_HEADING), self.guide.index(RESULTS_HEADING))
        self.assertLess(self.guide.index(SECTION_ANCHOR), self.guide.index(SECTION_HEADING))

    def test_every_required_statement_is_present(self):
        self.assertEqual(missing_statements(self.guide), [])

    def test_the_batch_fields_list_names_all_seven_fields(self):
        fields = self.guide.split('### Batch fields', 1)[1].split('\n### ', 1)[0]
        for field in GUIDE_BATCH_FIELDS:
            self.assertIn('**%s**' % field, fields, field)

    def test_the_section_cites_the_scaffold_guide_for_the_ignore_decision(self):
        self.assertIn('scaffold.md', seed_section(self.guide))


class ResultsBulletTests(unittest.TestCase):
    """Results bullet: Where results go carries a fourth bullet for batch-confirmed seeds."""

    def test_the_fourth_bullet_names_the_seed_file_and_stays_outside_the_install(self):
        guide = GUIDE.read_text(encoding='utf-8')
        results = guide.split(RESULTS_HEADING, 1)[1].split('\n## ', 1)[0]
        bullets = re.split(r'\n(?=- )', results.strip())
        self.assertEqual(len(bullets), 4)
        fourth = normalize(bullets[3])
        self.assertIn('docs/seeds/<name>.md', fourth)
        self.assertIn('batch-confirmed seed candidate', fourth)
        self.assertIn('host repository', fourth)
        self.assertIn('all of the above are outside the installed skill', normalize(results))


class ConsistencyTests(unittest.TestCase):
    """Consistency: the guide, the ledger and the shipped deliberate seed writes agree."""

    def test_the_guide_never_claims_the_retro_is_the_only_seed_writer(self):
        flat = normalize(GUIDE.read_text(encoding='utf-8'))
        for claim in ('only the retro workflow writes seeds', 'only the `retro` workflow writes seeds',
                      'only the retro writes seeds', 'the retro is the only seed writer',
                      'only retro writes seeds'):
            self.assertNotIn(claim, flat)

    def test_the_ledger_statement_for_the_batch_writes_lists_seeds(self):
        rules = {rule['rule_id']: rule for rule in json.loads(LEDGER.read_text(encoding='utf-8'))['rules']}
        statement = rules['R-LEARN-09']['statement'].lower()
        self.assertIn('seed', statement)
        self.assertEqual(rules['R-LEARN-09']['class'], 'behavioral')
        self.assertFalse(rules['R-LEARN-09']['hot_path'])

    def test_the_shipped_deliberate_seed_writes_still_name_seeds(self):
        task = (INSTALL / 'references/task.tmpl.md').read_text(encoding='utf-8')
        self.assertIn('separately authorized task or seed', normalize(task))
        decompose = (INSTALL / 'references/guides/decompose-and-lint.md').read_text(encoding='utf-8')
        self.assertIn('become new tasks or seeds', normalize(decompose))
        agents = (INSTALL / 'references/AGENTS.tmpl.md').read_text(encoding='utf-8')
        self.assertIn('seeds are deliberate writes', normalize(agents))

    def test_the_entry_file_keeps_the_deliberate_write_convention(self):
        entry = (INSTALL / 'SKILL.md').read_text(encoding='utf-8')
        self.assertIn('backlog ideas are deliberate writes', normalize(entry))


class LoadBearingTermTests(unittest.TestCase):
    """Load-bearing terms: the guide-section check fails on each copy of the guide that lacks one required statement."""

    def setUp(self):
        self.guide = GUIDE.read_text(encoding='utf-8')

    def test_the_shipped_guide_passes(self):
        self.assertEqual(missing_statements(self.guide), [])

    def test_each_copy_lacking_one_statement_fails(self):
        section = seed_section(self.guide)
        for name, literal in REQUIRED_STATEMENTS:
            with self.subTest(statement=name):
                pattern = re.compile(r'\s+'.join(re.escape(word) for word in literal.split(' ')), re.I)
                flat = section.replace('’', "'")
                self.assertTrue(pattern.search(flat), 'literal is not matchable in the section: %s' % name)
                broken = self.guide.replace(section, pattern.sub('removed', flat, count=1))
                self.assertEqual(missing_statements(broken), [name])

    def test_a_copy_without_the_section_fails(self):
        broken = self.guide.replace(SECTION_ANCHOR, '').replace(SECTION_HEADING, '## Other')
        self.assertEqual(missing_statements(broken), ['section'])

    def test_a_keyword_only_section_fails(self):
        keywords = '\n'.join(literal.split(' ')[-1] for _, literal in REQUIRED_STATEMENTS)
        stub = '%s\n%s\n\n%s\n' % (SECTION_ANCHOR, SECTION_HEADING, keywords)
        self.assertNotEqual(missing_statements(stub), [])


class FixtureShapeTests(unittest.TestCase):
    """The walkthrough fixtures exist in the shape the scenarios need."""

    def test_each_scenario_has_evidence_and_owner_answers(self):
        for name in ('none', 'match', 'new', 'no-folder'):
            with self.subTest(scenario=name):
                self.assertTrue((FIXTURES / name / 'retro-evidence.md').is_file())
                self.assertTrue((FIXTURES / name / 'owner-answers.md').is_file())

    def test_seed_folders_exist_where_a_scenario_needs_them(self):
        for name in ('none', 'match', 'new'):
            self.assertTrue(list((FIXTURES / name / 'seeds').glob('*.md')), name)
        self.assertFalse((FIXTURES / 'no-folder' / 'seeds').exists())
        self.assertTrue((FIXTURES / 'match' / 'seeds' / 'intake-example.md').is_file())

    def test_every_seed_but_the_intake_list_carries_a_status_line_in_its_first_five_lines(self):
        for path in sorted(FIXTURES.glob('*/seeds/*.md')):
            if path.name == INTAKE_LIST_FIXTURE:
                continue
            with self.subTest(seed=path.name):
                head = path.read_text(encoding='utf-8').splitlines()[:5]
                self.assertTrue(any(re.match(r'\*{0,2}Status:', line) for line in head))

    def test_the_intake_fixture_has_open_and_shipped_lists(self):
        text = (FIXTURES / 'match' / 'seeds' / 'intake-example.md').read_text(encoding='utf-8')
        self.assertIn('\n## Open\n', text)
        self.assertIn('\n## Shipped\n', text)

    def test_fixtures_carry_no_workspace_shaped_identifier(self):
        shape = re.compile(r'\b[PTDQRCM]-[0-9]{2}\b')
        for path in sorted(FIXTURES.rglob('*.md')):
            with self.subTest(file=str(path.relative_to(FIXTURES))):
                self.assertIsNone(shape.search(path.read_text(encoding='utf-8')))


if __name__ == '__main__':
    unittest.main()
