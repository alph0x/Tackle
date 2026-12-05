"""The RUN side: one state machine and an integrated close bar in the RUN card, and templates bound
to RUN without competing loops."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[5]
import sys
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
INSTALL = current_root(ROOT)

# The RUN chain: the RUN card and its depth, run.md.
RUN = "\n".join((INSTALL / "references/guides" / name).read_text()
                for name in ("run-card.md", "run.md"))


class RunProtocol(unittest.TestCase):
    def test_protocol_has_one_state_machine_and_integrated_close_bar(self):
        for phrase in [
            "single execution protocol", "explicit execution intent", "| Ready to run | In progress |",
            "PLAN-selected task and regression checks", "affected integration checks on the merged tree", "deliverable acceptance", "complete",
            "with `migrate first`",
        ]:
            self.assertIn(phrase, RUN)
        self.assertEqual(RUN.count("## State transitions"), 1)
        self.assertIn("All tasks passing is insufficient", RUN)

    def test_docs_bind_templates_to_run_without_competing_loops(self):
        team = (INSTALL / "references/team.tmpl.md").read_text()
        agents = (INSTALL / "references/AGENTS.tmpl.md").read_text()
        current_work = (INSTALL / "references/current-work.tmpl.md").read_text()
        for text in [team, agents]:
            self.assertIn("references/guides/run.md", text)
            self.assertNotIn("Pre-wave verification gate", text)
            self.assertNotIn("Rework bound", text)
        self.assertIn("non-goals are explicit exclusions", agents)
        self.assertNotIn("Rework bound", current_work)
        self.assertIn("Initiative unowned-integration cycles", current_work)

    def test_run_guidance_refuses_an_older_workspace_before_its_first_write(self):
        references = INSTALL / "references"
        card = " ".join((references / "guides/run-card.md").read_text().split())
        refusal = card.index("stop with `migrate first` before any write unless it declares `Schema: tackle-workspace/5`")
        self.assertLess(card.index("1. **Read.**"), refusal)
        self.assertLess(refusal, card.index("3. **Claim.**"))
        focused = " ".join((references / "lite-plan.tmpl.md").read_text().split())
        stop = focused.index("Before any write, stop with `migrate first`")
        self.assertLess(focused.index("1. **Prepare.**"), stop)
        self.assertLess(stop, focused.index("create plan.md, history.md and resource-usage.md"))
        status = " ".join((references / "guides/status.md").read_text().split())
        self.assertIn("On a workspace that reads `migrate first`, the handoff writes nothing", status)
        self.assertIn("a bucket other than `5`, or a Focused plan on older paths, reads `migrate first`", status)

    def test_close_lint_step_is_linked_from_card_step_eight(self):
        card = (INSTALL / "references/guides/run-card.md").read_text()
        step = card.split("8. **Close.**", 1)[1].split("\n9. ", 1)[0]
        self.assertIn("[Update the board](run.md#close-lint)", step)
        self.assertIn('<a id="close-lint"></a>', (INSTALL / "references/guides/run.md").read_text())

    def test_close_lint_step_orders_lint_after_board_history_and_usage(self):
        run = (INSTALL / "references/guides/run.md").read_text()
        section = run.split("### Close lint", 1)[1].split("\n## ", 1)[0]
        order = [section.index(word) for word in ("board", "history", "usage", "lint")]
        self.assertEqual(order, sorted(order))
        self.assertIn("before the close is reported", section)

    def test_run_guide_reads_records_by_facts(self):
        run = " ".join((INSTALL / "references/guides/run.md").read_text().split())
        self.assertIn("Read verification records by their facts (exit, counts, hashes, named lines), not whole streams.", run)

    def test_run_guide_prefers_pinned_generators_for_crossing_parts(self):
        run = " ".join((INSTALL / "references/guides/run.md").read_text().split())
        self.assertIn("Prefer a pinned generator script over hand patches for artifacts that later tasks consume.", run)


if __name__ == "__main__":
    unittest.main()
