"""Text-presence checks for the per-task model routing rule: dispatch, the capped capability
escalation, the once-per-initiative confirmation, and the routing default's wording (C5-C6).

Mechanical only: every required element of the dispatch/escalation rule is present, verbatim or as a
required literal token, in the shipped guide and template text. Whether the wording is a faithful
paraphrase of the owner's escalation policy is the fresh reviewer's job, not this file's; this file
only checks that the required words are there.
"""
import re
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
RUN_CARD = (INSTALL / 'references/guides/run-card.md').read_text(encoding='utf-8')
RUN_MD = (INSTALL / 'references/guides/run.md').read_text(encoding='utf-8')
DECOMPOSE = (INSTALL / 'references/guides/decompose-and-lint.md').read_text(encoding='utf-8')
TEAM = (INSTALL / 'references/team.tmpl.md').read_text(encoding='utf-8')
AGENTS = (INSTALL / 'references/AGENTS.tmpl.md').read_text(encoding='utf-8')
USAGE = (INSTALL / 'references/guides/usage-observability.md').read_text(encoding='utf-8')
TASK_TEMPLATE = (INSTALL / 'references/task.tmpl.md').read_text(encoding='utf-8')


def escalation_limits_section():
    after = RUN_MD.split('## Tier dispatch and escalation limits', 1)[1]
    return after.split('\n## ', 1)[0]


class RunCardDispatchAndEscalationTests(unittest.TestCase):
    """C5: the RUN card states the core dispatch/escalation rule and links to the full limits."""

    def test_preflight_step_points_to_the_tier_model_map_binding(self):
        self.assertIn('4. **Preflight.**', RUN_CARD)
        preflight = RUN_CARD.split('4. **Preflight.**', 1)[1].split('5. **Intent', 1)[0]
        self.assertIn('compiled Tier', preflight)
        self.assertIn('model-map binding', preflight)
        self.assertIn('run.md#tier-dispatch-and-escalation-limits', preflight)

    def test_the_linked_run_md_section_states_bound_model_and_unsupported(self):
        # The card's Preflight clause is a pointer only; "bound model" and `unsupported` are the
        # linked run.md section's job, not the card's.
        section = escalation_limits_section()
        self.assertIn('bound model', section)
        self.assertIn('`unsupported`', section)
        self.assertIn('never an invented binding', section)

    def test_correct_within_budget_states_a_declared_once_only_capability_escalation(self):
        self.assertIn('7. **Correct within budget.**', RUN_CARD)
        step7 = RUN_CARD.split('7. **Correct within budget.**', 1)[1].split('8. **Close.**', 1)[0]
        self.assertIn('Existing task implementation? Before edits use matching result; otherwise run safe, authorized brief acceptance, even if obvious.', RUN_CARD)
        self.assertIn('Failure: preserve revision pending independent diagnosis or recorded waiver.', RUN_CARD)
        self.assertIn('Before correcting findings, verify this session’s writer assignment; otherwise dispatch.', RUN_CARD)
        self.assertIn('closing check to executor; verify authorship before independent re-review.', step7)
        self.assertIn('capability failure', step7)
        self.assertIn('declared in the brief', step7)
        self.assertIn('only once', step7)
        self.assertIn('tier', step7.lower())

    def test_task_pool_first_validation_wording_is_scoped_to_implementation_faults(self):
        # The pre-existing "first validation is not a cycle" sentence sits right next to the new
        # state-table row and must not read as carving out the capability escalation's own
        # first-validation charge (run.md's "always, including on the task's first validation").
        step7 = RUN_CARD.split('7. **Correct within budget.**', 1)[1].split('8. **Close.**', 1)[0]
        self.assertIn('first validation of an implementation fault', ' '.join(step7.split()))

    def test_dispatch_and_escalation_both_link_to_the_run_md_depth_anchor(self):
        self.assertEqual(RUN_CARD.count('run.md#tier-dispatch-and-escalation-limits'), 3,
                         'expected the Preflight link, the Correct-within-budget link, and the Depth entry')

    def test_state_table_has_its_own_declared_escalation_row_not_a_reused_one(self):
        table = RUN_CARD.split('## State transitions', 1)[1].split('## Depth', 1)[0]
        self.assertIn('| Checking | In progress | Declared capability escalation (once per task) | One cycle, always |',
                      table)
        self.assertIn('| Checking | In progress | Implementation fault | One cycle; none for the first validation |',
                      table, 'the existing Implementation-fault row must stay unchanged, not reused')


class RunMdEscalationLimitsTests(unittest.TestCase):
    """C5: the anchored run.md section carries every element the card's link points to."""

    def test_anchor_and_heading_exist(self):
        self.assertIn('<a id="tier-dispatch-and-escalation-limits"></a>', RUN_MD)
        self.assertIn('## Tier dispatch and escalation limits', RUN_MD)

    def test_required_tokens_are_all_present(self):
        section = escalation_limits_section()
        for token in ('declared', 'once', 'next', 'never', 'unbound', 'topmost', 'effort', 'control'):
            with self.subTest(token=token):
                self.assertIn(token, section.lower())

    def test_never_appears_for_each_of_unbound_topmost_and_control(self):
        section = ' '.join(escalation_limits_section().lower().split())
        # These are text contracts, not proof of agent compliance. Bind each prohibition to its
        # subject; unrelated repetitions of "never" cannot satisfy them. Wrapping is immaterial.
        for clause in ('never applied to an unbound tier',
                       'never above the topmost tier',
                       'never available to an evaluation control arm'):
            with self.subTest(clause=clause):
                self.assertIn(clause, section)

    def test_dispatch_needs_an_owner_confirmed_binding_and_review_tier(self):
        section = ' '.join(escalation_limits_section().split())
        for phrase in ('Dispatch only a role-to-model binding that the owner confirmed.',
                       "A review role dispatches at the tier the team table gives it, never by default at the coordinator's model.",
                       'The owner confirms the escalated model before that dispatch.',
                       'The correction is never applied to an unbound tier',
                       'An unconfirmed binding leaves the task `Waiting on owner`.'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)
        card = ' '.join(RUN_CARD.split())
        self.assertIn('corrected only once, one tier up, after the owner confirms the model', card)
        self.assertIn('owner-confirmed [model-map binding](run.md#tier-dispatch-and-escalation-limits); an unconfirmed binding leaves the task `Waiting on owner`.', card)
        self.assertIn('the owner still confirms the escalated model', TASK_TEMPLATE)
        agents = ' '.join(AGENTS.split())
        self.assertIn('owner, date and the confirmed role-to-model table', agents)
        self.assertIn('before any other model change or escalation', agents)

    def test_states_the_recording_shape(self):
        section = escalation_limits_section()
        self.assertIn('Attempts', section)
        self.assertIn('Run ID', section)
        self.assertIn('history.md', section)


class DecomposeAndLintWordingTests(unittest.TestCase):
    """The tier proposal states the planning-tier rule and contains no plan ID."""

    def test_model_and_tier_proposal_section_exists(self):
        self.assertIn('## Model and tier proposal (compile time)', DECOMPOSE)

    def section(self):
        after = DECOMPOSE.split('## Model and tier proposal (compile time)', 1)[1]
        return after

    def test_states_the_planning_tier_rule(self):
        section = ' '.join(self.section().split())
        self.assertIn("Planning always runs on a more capable tier than the Executor's", section)
        self.assertNotIn('not yet a fixed rule', section)

    def test_states_the_model_map_read_and_the_tier_and_effort_proposal(self):
        section = ' '.join(self.section().split())
        for phrase in ('AGENTS.md` model map', 'once per initiative', '**Tier**', '**Effort**',
                       'cheapest bindable tier', '**Tier reason**'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_states_owner_confirmed_cheapest_model_per_role(self):
        # Each subagent role targets the cheapest model; the owner confirms the concrete table before dispatch.
        section = ' '.join(self.section().split())
        for phrase in ('Each subagent role targets the cheapest available model that fits its tier in the team table.',
                       'Without that confirmation, the affected task waits on the owner.',
                       'show the owner the concrete role-to-model table for every subagent role and get an explicit confirmation',
                       'A run intent is not a model confirmation.',
                       'an escalation included, needs a new confirmation before that dispatch'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_states_brief_strengthening_before_a_tier_deviation(self):
        # A stronger brief replaces a higher tier; reviewer tier is a recommendation.
        section = ' '.join(self.section().split())
        for phrase in ('strengthen its brief before any Tier deviation',
                       'Add the missing context, split the work into smaller steps, and give exact commands with their expected results.',
                       'writes the brief so that the Executor makes no design decision.',
                       'A brief that leaves one to the Executor is not ready.',
                       'the planner strengthens the brief first; an escalation is the exception.',
                       'A Tier deviation is the last resort',
                       'says why a stronger brief is not enough',
                       'For lock or completion review, recommend one tier above the Executor.',
                       "An audit runs at the Auditor's tier in the team table.",
                       'then reconfirm on a deviation, on any other model change and on an escalation',
                       'Use the observed owner-confirmed binding, and record any limitation.',
                       'Independence depends on separate authorship and session, not model rank.'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_deviation_reason_trigger_covers_tier_or_effort(self):
        # The owner's model-and-effort reconfirmation policy covers effort, not Tier alone.
        section = ' '.join(self.section().split())
        self.assertIn('deviation from the routine default, of Tier or Effort, needs a reason', section)


class TeamAndAgentsTemplateTests(unittest.TestCase):
    """C6: the per-task override clause and the once-per-initiative confirmation line."""

    def test_team_template_connects_the_static_table_to_the_per_task_override(self):
        self.assertIn('per-task override', TEAM)
        self.assertIn('**Tier**', TEAM)
        self.assertIn('**Tier reason**', TEAM)

    def test_team_template_defaults_the_executor_to_fast_and_review_one_tier_above(self):
        # The cheapest tier executes from a sufficient brief; a reviewer runs one tier above the Executor.
        team = ' '.join(TEAM.split())
        for phrase in ('| Executor | fast | low |',
                       '| Reviewer | one tier above the Executor (`standard` for a `fast` Executor) | medium |',
                       '| Coordinator | standard | medium |',
                       '**`fast`** — task execution from a sufficient brief',
                       '**`standard`** — coordination, review of `fast` work, and implementation that a stronger brief cannot bring to `fast`.',
                       '**`frontier`** — review of `standard` work',
                       'Propose each reviewer one tier above the Executor whose task it reviews.',
                       'The Verifier runs checks and is not a review role.',
                       'Show the owner the concrete role-to-model table, and get an explicit confirmation before the first dispatch.',
                       'again on a Tier or Effort deviation from the compiled default, on any other model change and on an escalation.'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, team)
        self.assertNotIn('| Executor | standard |', TEAM)
        self.assertNotIn('| Reviewer / Coordinator |', TEAM)

    def test_team_template_override_trigger_covers_effort_deviation(self):
        # The confirmed-again trigger must not be Tier-scoped only.
        sentence = TEAM.split('per-task override', 1)[1].split('.', 1)[0]
        self.assertIn('Effort', sentence)

    def test_agents_template_has_the_confirmed_for_this_initiative_line(self):
        self.assertIn('**Confirmed for this initiative**:', AGENTS)
        clause = AGENTS.split('**Confirmed for this initiative**:', 1)[1].split('\n\n', 1)[0]
        self.assertIn('Tier reason', clause)

    def test_agents_template_confirmation_trigger_covers_effort_deviation(self):
        clause = AGENTS.split('**Confirmed for this initiative**:', 1)[1].split('\n\n', 1)[0]
        self.assertIn('Effort', clause)


class TaskTemplateTierReasonFieldTests(unittest.TestCase):
    """The field text itself names an Effort deviation, not only a Tier one."""

    def test_tier_reason_field_text_covers_effort_deviation(self):
        after = TASK_TEMPLATE.split('- **Tier reason**:', 1)[1].split('- **Escalation**:', 1)[0]
        self.assertIn('Effort', after)


class UsageObservabilityTests(unittest.TestCase):
    """C5: Attempts now names a declared capability escalation."""

    def test_attempts_sentence_names_the_declared_capability_escalation(self):
        sentence = USAGE.split('Attempts records', 1)[1].split('. ', 1)[0]
        self.assertIn('capability escalation', sentence)
        self.assertIn('once', sentence)

    def claude_code_section(self):
        return ' '.join(USAGE.split('## Host-native session transcripts', 1)[1].split('\n## ', 1)[0].split())

    def test_claude_code_native_sources_join_exactly_and_copy_no_content(self):
        section = self.claude_code_section()
        for phrase in ('Each host has its own usage records; this section describes one host.',
                       'never copy prompt, response or tool content',
                       "Write that id in the Source of the role's finish row",
                       "Write one `scope: role` record with that role's Run ID as `run_id`",
                       'gives one `scope: session` record with the subagent id as `scope_id` and `run_id: n/a`.',
                       'captured once at close',
                       "The subagent's transcript is a JSONL file whose path the owner supplies",
                       "The coordinator's own transcript, at a path the owner supplies in the same way",
                       'stays `n/a`'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)
        for home_path in ('~/', '$HOME', 'Path.home'):
            with self.subTest(home_path=home_path):
                self.assertNotIn(home_path, section)

    def test_claude_code_native_sources_count_each_request_once(self):
        # Several events can carry one request; summing every event overcounts.
        section = self.claude_code_section()
        for phrase in ('Keep only the last event of each `message.id`; never add up every event.',
                       '`requests` is the count of distinct `message.id` values.',
                       '`cache_creation_input_tokens` as `cache_write_tokens`',
                       '`cache_read_input_tokens` as `cache_read_tokens`',
                       'Take the model from the assistant events',
                       'it is not a finish clock',
                       'The first assistant event time is a host-observed start clock',
                       'It is part of `output_tokens`; never add it to them.'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_attempts_sentence_first_validation_wording_is_unambiguous(self):
        # The capability escalation charges a cycle even on the first validation; the adjacent
        # "do not count" carve-out is scoped to an implementation fault's own checks.
        sentence = ' '.join(USAGE.split('Attempts records', 1)[1].split('. ', 1)[0].split())
        self.assertIn("always, including on the task's first validation", sentence)
        self.assertIn('repeated tests of an implementation fault do not count', sentence)


class TaskTemplateFieldsTests(unittest.TestCase):
    """The three new optional fields sit immediately after Effort, in the Contract's exact order."""

    def test_tier_tier_reason_and_escalation_follow_effort_in_order(self):
        after_effort = TASK_TEMPLATE.split('- **Effort**:', 1)[1]
        tier_at = after_effort.index('- **Tier**:')
        reason_at = after_effort.index('- **Tier reason**:')
        escalation_at = after_effort.index('- **Escalation**:')
        budget_at = after_effort.index('- **Budget**:')
        self.assertTrue(tier_at < reason_at < escalation_at < budget_at)


class RoleSessionRulesTests(unittest.TestCase):
    HOST_NAMES = re.compile(r'\b(Claude|Codex|Cursor|OpenCode|OMP|AntiGravity|Gemini)\b', re.I)

    def test_usage_guide_records_billed_models_per_role_session(self):
        self.assertIn('The coordinator records the billed models of every role session, or `n/a` when the harness '
                      'does not report them.', ' '.join(USAGE.split()))

    def test_decompose_guide_probes_role_capabilities_before_lock(self):
        text = ' '.join(DECOMPOSE.split())
        self.assertIn("Before lock, the coordinator probes each declared role capability in the role's own sandbox, "
                      'and a phase that needs a missing one moves to the coordinator.', text)

    def test_role_session_rules_name_capabilities_not_hosts(self):
        lines = [line for text in (USAGE, DECOMPOSE, TASK_TEMPLATE) for line in text.splitlines()
                 if 'billed model' in line.lower() or 'role capabilit' in line.lower()]
        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line):
                self.assertIsNone(self.HOST_NAMES.search(line))


if __name__ == '__main__':
    unittest.main()
