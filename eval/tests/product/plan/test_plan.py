"""The PLAN side: the plan template keeps the section order its consumers read, and every place that
chooses the route chooses it by risk."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[4]
import sys
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
INSTALL = current_root(ROOT)



class PlanProtocol(unittest.TestCase):
    def test_plan_template_keeps_stable_section_consumers(self):
        template = (INSTALL / "references/plan.tmpl.md").read_text()
        headings = [
            "## 5. Task decomposition",
            "## 6. Readiness and acceptance",
            "### 6.1 Universal per-task acceptance",
            "### 6.2 Initiative-level acceptance",
        ]
        positions = [template.index(heading) for heading in headings]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(template.index("### Behavior and outputs"), positions[0])
        self.assertLess(template.index("### Acceptance and test strategy"), positions[0])


def normalized(relative):
    return ' '.join((INSTALL / relative).read_text(encoding='utf-8').split())


LITE = 'references/lite-plan.tmpl.md'
INTAKE = 'references/guides/intake-and-gate.md'

# The part of each shorter place that restates the conditions, and its sentence against counting modules.
SUMMARIES = {
    'references/guides/plan-card.md': ('Evaluate the risk precedence', 'Among what stays eligible',
                                       'Risk, not the number of modules'),
    'references/guides/decompose-and-lint.md': ('Re-apply the **risk precedence**', 'If no Full trigger applies',
                                                'The number of modules does not decide'),
    'references/terminology.md': ('is **Full**:', 'Those conditions apply', 'whatever its module count'),
    'references/guides/system-one.md': ('`full_trigger` is `False`', '`no_progress_same',
                                        'The number of modules does not decide'),
}
OWNER_QUESTIONS = (
    "These need the owner's answer: an affected use that cannot be checked in this session; a break in something "
    'others use; an open product choice; a data migration, or a security or permissions change, that the request '
    'does not expressly order',
    'Ask, or upgrade with that question open. Either way the affected work waits: upgrading does not authorize '
    'the edit, and a later warning is too late',
    'A general request to plan and run is no answer; one that names that use or change and says what to do is')
PLAN_SETTLES = (
    'The others need only the Coordinated plan, and a request to plan and run authorizes its ready tasks: more '
    'than one session or team, a handoff between people or agents, an uncertain integration, and an expressly '
    'ordered migration or security change')
AFTER_ANSWER = 'After an answer, stay Focused only if the condition is gone; otherwise upgrade before editing'

# The sentence of the size rule that each place used to state.
OLD_RULE = {
    INTAKE: 'Write scope ≥2 modules OR changes public API',
    'references/guides/plan-card.md': 'write scope ≥2 modules',
    LITE: 'or a shared public contract upgrades to Full',
    'references/terminology.md': 'is **Full**: cross-module/API',
    'references/guides/decompose-and-lint.md': 'a public API, multi-module change',
    'references/guides/system-one.md': 'The four explicit Full triggers still force Coordinated',
    'scripts/system_one_state.py': 'Cross-module, public API, multiple sessions or coordination',
}


class ShortPlanClosure(unittest.TestCase):
    """The short template says when its records are checked and when corrections stop."""

    def assert_phrases(self, *phrases):
        template = normalized(LITE)
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, template)

    def test_the_records_are_checked_once_after_the_closure_write(self):
        self.assert_phrases(
            'Make one closure write',
            'then check the records once: from the project root run `python3 -I <skill>/scripts/lint.py <initiative>`',
            'fix only what it reports. If you fix something, run it once more; otherwise do not repeat it')

    def test_three_corrections_inform_and_only_named_things_stop(self):
        self.assert_phrases(
            'three failed implementation correction-validation cycles',
            'the number informs and never stops by itself',
            'two identical no-progress observations stop',
            'no stall and a product result whose failing checks shrank',
            '`references/guides/run.md#correction-and-round-budgets`',
            'Spend, campaign, experiment-round and capability-escalation limits still stop at their number')
        self.assertNotIn('at most three failed', normalized(LITE))
        self.assertIn('neither stops work by its number alone', normalized('references/guides/run.md'))


class RiskRoute(unittest.TestCase):
    """Risk, not size, decides when work needs a Coordinated plan."""

    def assert_phrases(self, text, *phrases):
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def assert_no_old_rule(self, relative, text):
        self.assertNotIn(OLD_RULE[relative], ' '.join(text.split()), relative)

    def step(self):
        return normalized(LITE).split('**Check the risk, not the size.**', 1)[-1].split('**Prepare.**', 1)[0]

    def test_the_risk_check_is_the_first_step_of_the_short_template(self):
        template = normalized(LITE)
        self.assert_phrases(template, '1. **Check the risk, not the size.**', '2. **Prepare.**')
        self.assertLess(template.index('## Procedure'), template.index('1. **Check the risk'))
        self.assertLess(template.index('1. **Check the risk'), template.index('2. **Prepare.**'))

    def test_the_plan_body_asks_who_else_uses_the_change_and_how_it_is_checked(self):
        body = (INSTALL / LITE).read_text().split('## plan.md body', 1)[1].split('## history.md body', 1)[0]
        line = ' '.join(body.split('- Affected uses → checks here:', 1)[-1].split('\n- ', 1)[0].split())
        self.assertIn('- Affected uses → checks here:', body)
        self.assert_phrases(line, 'caller', 'check in this session', 'where you looked')

    def test_an_unchecked_use_stops_the_edit_and_upgrades_or_asks(self):
        self.assert_phrases(
            self.step(),
            'With any condition below, do not edit the product on a Focused plan')

    def test_only_the_owner_questions_wait_for_an_answer(self):
        for text in (self.step(), normalized(INTAKE)):
            self.assert_phrases(text, *OWNER_QUESTIONS, PLAN_SETTLES)

    def test_the_plan_stays_focused_only_when_the_answer_removes_the_condition(self):
        for text in (self.step(), normalized(INTAKE)):
            self.assert_phrases(text, AFTER_ANSWER)
        self.assert_phrases(
            normalized('references/guides/decompose-and-lint.md'),
            "Only an actually removed condition permits re-sizing; an owner's answer that leaves it in place does not")

    def test_the_shorter_places_do_not_make_every_condition_wait(self):
        for relative, (start, end, _) in SUMMARIES.items():
            with self.subTest(file=relative):
                self.assertNotIn('waits', normalized(relative).split(start, 1)[1].split(end, 1)[0])

    def test_the_direct_route_applies_the_risk_rule(self):
        direct = normalized(INTAKE).split('## Bounded Direct route', 1)[1].split('After explicit execution', 1)[0]
        self.assert_phrases(direct, 'and no [risk condition](#risk-precedence) holds',
                            'a focused search for the callers of what changes')

    def test_the_coordinated_example_is_a_risk_condition(self):
        self.assert_phrases(normalized(INTAKE), 'change a file format that another team reads |')

    def test_the_run_step_does_not_override_the_risk_step(self):
        self.assert_phrases(
            normalized(LITE),
            'When no step 1 condition holds, explicit PLAN+RUN consent suffices',
            'Ask only for a step 1 owner answer or a material product choice')

    def test_ordinary_work_stays_focused(self):
        self.assert_phrases(
            self.step(),
            'Several modules, or a compatible public API addition, stay Focused when every affected use is '
            'checked here',
            'changing a function with all its callers breaks nothing for others')

    def test_a_condition_found_midway_stops_and_keeps_the_work(self):
        self.assert_phrases(
            self.step(),
            'A condition found later stops the affected work the same way; keep work, evidence and history',
            'When in doubt, upgrade')

    def test_the_guide_states_every_condition(self):
        self.assert_phrases(
            normalized(INTAKE),
            'the number of modules does not decide',
            'it lasts more than one session or spreads work across teams',
            'it expects a handoff between people or agents',
            'it breaks compatibility of something others use',
            'it affects a use that cannot be checked in this session',
            'it migrates stored data, or touches security or permissions',
            'it has an uncertain integration or open product decisions',
            'When in doubt')

    def test_each_summary_names_every_condition_and_rejects_module_count(self):
        for relative, (start, end, modules) in SUMMARIES.items():
            with self.subTest(file=relative):
                summary = normalized(relative).split(start, 1)[1].split(end, 1)[0]
                self.assert_phrases(summary, modules, 'session', 'team', 'handoff', 'breaking change',
                                    'cannot be checked in this session', 'stored-data migration',
                                    'security or permissions', 'uncertain integration', 'open product decision')

    def test_no_place_keeps_the_size_rule(self):
        for relative in OLD_RULE:
            with self.subTest(file=relative):
                self.assert_no_old_rule(relative, (INSTALL / relative).read_text(encoding='utf-8'))

    def test_a_restored_old_sentence_fails_and_names_the_file(self):
        for relative, sentence in OLD_RULE.items():
            with self.subTest(file=relative):
                copy = (INSTALL / relative).read_text(encoding='utf-8') + '\n' + sentence + '\n'
                with self.assertRaisesRegex(AssertionError, relative):
                    self.assert_no_old_rule(relative, copy)

    def test_a_requested_coordinated_plan_is_honored(self):
        self.assert_phrases(normalized(INTAKE), 'An explicit request for a Coordinated plan is always honored')
