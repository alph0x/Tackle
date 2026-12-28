import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SKILL = ROOT / "skills" / "tackle"
SCRIPTS = SKILL / "scripts"


class RoadmapViewFixture(unittest.TestCase):
    def setUp(self):
        self.reset()

    def reset(self, language="en", name="Birdsong Atlas"):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve()
        self.revision = 0
        self.view = {
            "schema": "tackle-roadmap-view/1", "language": language,
            "project": {"name": name, "what": "Records observations", "audience": "Volunteers"},
            "versions": {}, "items": {}, "decisions": [], "inventory": [], "horizon": None,
        }
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")
        self.git("commit", "-q", "--allow-empty", "-m", "first")
        self.head = self.git("rev-parse", "HEAD")
        self.roadmap("create", id="atlas")

    def process(self, command, data=None):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(command, cwd=self.repo, input=data, text=True,
                              capture_output=True, env=env)

    def git(self, *args):
        result = self.process(["git", *args])
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def roadmap(self, action, **request):
        request.update(expected_revision=self.revision, reason="test", decision="accepted")
        result = self.process([sys.executable, str(SCRIPTS / "roadmap.py"), action],
                              json.dumps(request))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.revision += 1

    def version(self, name, capacity=600):
        self.roadmap("version", version=name, kind="minor", capacity_units=capacity)
        self.view["versions"][name] = {"name": "Cut " + name, "goal": "Useful result",
                                       "risks": [], "next": "Review scope"}

    def item(self, item_id, target=None, units=10, plan=None, evidence=(), **extra):
        fields = {"kind": "feature", "title": "Result " + item_id}
        fields.update(extra)
        self.roadmap("add", id=item_id, target=target,
                     estimate=None if units is None else {"units": units}, **fields)
        self.view["items"][item_id] = {
            "outcome": "Outcome", "remaining": "Remaining", "evidence": list(evidence),
            "plan": {"plan_id": plan, "member": None} if plan else None,
        }

    def write(self, rel, content):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def board(self, slug, *statuses):
        rows = []
        for number, status in enumerate(statuses, 1):
            task = "T-%04d" % number
            report = "reports/%s-report.md" % task
            check = report if status == "Complete" else "Verify"
            rows.append("| %s | Work | tasks/%s.md | none | %s | %s |" % (task, task, status, check))
            self.write("docs/plans/%s/tasks/%s.md" % (slug, task), "Brief\n")
            self.write("docs/plans/%s/%s" % (slug, report), "Report\n")
        self.write("docs/plans/%s/history.md" % slug, "History\n")
        self.write("docs/plans/%s/task-board.md" % slug,
                   "Schema: tackle-workspace/5\n\n"
                   "| Task | What | Brief | Depends on | Status | Verification |\n"
                   "|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")

    def plan(self, slug, version, *statuses):
        self.board(slug, *statuses)
        self.roadmap("link", plan_id=slug, version=version, revision=self.revision, linked=True)

    def evidence(self, kind="commit", ref=None, **extra):
        entry = {"kind": kind, "ref": ref or self.head, "commit": self.head, "version": "1.0.0",
                 "repository": "local", "source": "owner note", "checked_at": "2026-01-01"}
        entry.update(extra)
        return entry

    def save(self):
        self.write("docs/roadmap-view/view.json", json.dumps(self.view))

    def run_view(self, *args, expected=0, script=SCRIPTS / "roadmap_view.py", save=True):
        if save:
            self.save()
        result = self.process([sys.executable, str(script), *args])
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def page(self):
        return (self.repo / "docs/roadmap-view/index.html").read_text(encoding="utf-8")

    def model(self, *args):
        self.run_view(*args)
        found = re.search(r'<script type="application/json" id="roadmap-view-data">(.*?)</script>',
                          self.page(), re.S)
        return json.loads(found.group(1))

    def items(self, model):
        entries = model["unscheduled"] + model["retired"]
        for release in model["versions"]:
            entries += release["items"]
        return {entry["id"]: entry for entry in entries}


class RoadmapViewTest(RoadmapViewFixture):
    def test_two_projects_keep_their_language(self):
        cases = (("en", "Birdsong Atlas", "Export PDF", "What is still open"),
                 ("es", "Huerto Comunal", "Exportar PDF", "Qué sigue abierto"))
        for language, name, export, pending in cases:
            with self.subTest(language=language):
                self.reset(language, name)
                self.version("1.0.0")
                for _ in range(2):
                    model = self.model()
                    self.assertEqual((model["schema"], model["language"], model["project"]["name"]),
                                     ("tackle-roadmap-model/1", language, name))
                    self.assertIn('<html lang="%s">' % language, self.page())
                    tree = self.tree()
                    self.assertEqual([self.words(h) for h in self.nodes(tree, "h1")], ["Roadmap"])
                    text = self.words(tree)
                    self.assertIn(export, text)
                    self.assertIn(pending, text)
                    self.assertIn(name, text)

    def test_item_states(self):
        self.version("1.0.0")
        self.git("tag", "v1")
        cases = [("Draft", "planned"), ("Ready to run", "planned"), ("Skipped", "planned"),
                 ("In progress", "in_progress"), ("Checking", "in_progress"),
                 ("Blocked", "in_progress"), ("Interrupted", "in_progress"),
                 ("Complete", "in_progress"), ("Paused elsewhere", "unknown")]
        expected = {}
        for number, (status, state) in enumerate(cases, 1):
            item_id, slug = "F-%04d" % number, "plan-%04d" % number
            self.item(item_id, "1.0.0")
            self.plan(slug, "1.0.0", status)
            self.view["items"][item_id]["plan"] = {"plan_id": slug, "member": None}
            expected[item_id] = state
        self.item("F-0101", "1.0.0", evidence=[self.evidence("tag", "v1", published=True)])
        self.item("F-0102", "1.0.0", evidence=[self.evidence()])
        self.item("F-0103", "1.0.0", evidence=[self.evidence("tag", "missing")])
        self.item("F-0104", "1.0.0")
        self.item("F-0105")
        self.item("F-0106")
        self.roadmap("retire", id="F-0106")
        del self.view["items"]["F-0106"]
        expected.update({"F-0101": "delivered", "F-0102": "integrated", "F-0103": "unknown",
                         "F-0104": "scheduled", "F-0105": "proposed", "F-0106": "retired"})
        items = self.items(self.model())
        for item_id, state in expected.items():
            with self.subTest(item=item_id):
                self.assertEqual(items[item_id]["state"], state)
        self.assertEqual([i for i in items if items[i]["cancelled"]], ["F-0003"])
        self.assertEqual(items["F-0008"]["tasks"], {"done": 1, "total": 1})

    def test_members_are_resolved(self):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", plan="parent")
        self.plan("parent", "1.0.0", "Draft")
        self.board("child", "In progress")
        self.write("docs/plans/parent/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "children": {"child": "F-0001"}}))
        self.write("docs/plans/parent/plan-view.html", "parent page")
        self.view["items"]["F-0001"]["plan"]["member"] = "child"
        entry = self.items(self.model())["F-0001"]
        self.assertEqual(entry["state"], "in_progress")
        self.assertEqual(entry["plan_href"], "../plans/parent/plan-view.html")
        for member in (None, "stranger"):
            with self.subTest(member=member):
                self.view["items"]["F-0001"]["plan"]["member"] = member
                self.assertIn("plan.member", self.run_view(expected=1).stderr)

    def test_version_states_commitment_and_order(self):
        for name in ("10.0.0", "1.0.0", "2.0.0", "3.0.0", "4.0.0", "5.0.0", "6.0.0"):
            self.version(name)
        self.git("tag", "v1")
        published = self.evidence("tag", "v1", published=True)
        self.item("F-0001", "2.0.0", evidence=[self.evidence("tag", "missing")])
        self.item("F-0002", "3.0.0", evidence=[published])
        self.item("F-0003", "4.0.0", evidence=[published])
        self.item("F-0004", "4.0.0", evidence=[self.evidence()])
        self.item("F-0005", "5.0.0", evidence=[published])
        self.item("F-0006", "5.0.0")
        self.item("F-0007", "6.0.0")
        self.plan("plan-0001", "6.0.0", "Draft")
        self.view["items"]["F-0007"]["plan"] = {"plan_id": "plan-0001", "member": None}
        self.item("F-0008", "6.0.0")
        self.item("F-0009", "10.0.0")
        releases = self.model()["versions"]
        self.assertEqual([(r["version"], r["state"]) for r in releases], [
            ("1.0.0", "empty"), ("2.0.0", "unknown"), ("3.0.0", "delivered"),
            ("4.0.0", "integrated"), ("5.0.0", "in_progress"), ("6.0.0", "planned"),
            ("10.0.0", "scheduled")])
        self.assertEqual([r["version"] for r in releases if r["committed"]], ["6.0.0"])
        self.assertIn("4\u00a0proposed\u00a0versions could follow.", self.page())
        self.assertNotIn("in progress.", self.words(self.node(self.tree(), "section", id="overview")))
        plans = self.words(self.node(self.tree(), "section", id="plans"))
        self.assertIn("Proposed versions: 4. Candidates to assess: 3.", plans)
        self.plan("plan-0002", "3.0.0", "Draft")
        self.plan("plan-0003", "1.0.0", "Draft")
        self.run_view()
        tree = self.tree()
        for name, status in (("1.0.0", "planned"), ("3.0.0", "delivered"), ("4.0.0", "integrated")):
            with self.subTest(facts=name):
                panel = self.node(tree, "article", id="version-" + name)
                facts = self.nodes(panel, "div", **{"class": "tds-fact"})
                self.assertEqual({n["attrs"]["data-status"] for n in facts}, {status})

    def test_evidence_statuses(self):
        self.version("1.0.0")
        self.git("tag", "good")
        self.git("tag", "moved")
        self.git("checkout", "-q", "-b", "side")
        self.git("commit", "-q", "--allow-empty", "-m", "side")
        side = self.git("rev-parse", "HEAD")
        self.git("tag", "-f", "moved")
        self.git("checkout", "-q", "-")
        url = "https://example.invalid/atlas.git"
        self.git("remote", "add", "origin", url)
        cases = {
            "F-0001": (self.evidence(repository=url), "verified"),
            "F-0002": (self.evidence("tag", "good", repository=url), "verified"),
            "F-0003": (self.evidence("tag", "moved", repository=url), "stale"),
            "F-0004": (self.evidence("tag", "missing", repository=url), "absent"),
            "F-0005": (self.evidence(repository="local"), "foreign"),
            "F-0006": (self.evidence("merge_request", "12", repository=url), "unverifiable"),
            "F-0007": (self.evidence(ref=side, commit=side, repository=url), "unverifiable"),
            "F-0008": (self.evidence(ref="0" * 40, repository=url), "absent"),
        }
        for item_id, (entry, _) in cases.items():
            self.item(item_id, "1.0.0", evidence=[entry])
        items = self.items(self.model())
        for item_id, (_, status) in cases.items():
            with self.subTest(item=item_id):
                self.assertEqual(items[item_id]["evidence"][0]["status"], status)

    def test_load_and_scenario_are_scaled_once(self):
        self.version("1.0.0", capacity=100)
        self.version("2.0.0")
        self.version("3.0.0", capacity=100)
        self.item("F-0001", "1.0.0", units=95)
        self.item("F-0002", "1.0.0", units=10, blocker=True)
        self.item("F-0003", "2.0.0", units=None)
        self.item("F-0004", "3.0.0", units=50)
        self.item("F-0005", "3.0.0", units=40, blocker=True)
        self.view["versions"]["2.0.0"]["scenario"] = {
            "low_units": 25, "high_units": 40, "method": "analogy", "coverage": "one result"}
        first, second, _ = self.model()["versions"]
        keys = ("capacity_points", "ordinary_points", "blocker_points", "reserve_points",
                "excess_points", "estimated")
        self.assertEqual([first[key] for key in keys], [10, 9.5, 1, 1, 0.5, True])
        self.assertEqual((second["ordinary_points"], second["estimated"]), (None, False))
        self.assertEqual((second["scenario"]["low_points"], second["scenario"]["high_points"]),
                         (2.5, 4))
        self.assertIsNone(second["items"][0]["estimate_points"])
        panel = self.words(self.node(self.tree(), "article", id="version-3.0.0"))
        self.assertIn("Ordinary margin: 1 pts.", panel)

    def test_rejections(self):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0")
        self.plan("plan-0001", "1.0.0", "In progress")
        self.view["items"]["F-0001"]["plan"] = {"plan_id": "plan-0001", "member": None}
        self.item("F-0002", "1.0.0")
        self.item("F-0003", "1.0.0")
        self.plan("plan-0002", "1.0.0", "Skipped")
        self.view["items"]["F-0003"]["plan"] = {"plan_id": "plan-0002", "member": None}
        self.item("F-0004", "1.0.0")
        self.view["items"]["F-0004"]["duplicates"] = "F-0001"
        self.view["horizon"] = {
            "title": "Later", "lead": "Possible", "question": "Which first?",
            "turns": [{"title": "One", "text": "Text", "items": ["F-0002"]}]}
        base = copy.deepcopy(self.view)

        def cite(item_id):
            return lambda v: v["horizon"]["turns"][0].update(items=[item_id])

        cases = [
            ("unknown item id", lambda v: v["items"].update({"F-0999": v["items"]["F-0002"]})),
            ("unknown version", lambda v: v["versions"].update({"9.0.0": v["versions"]["1.0.0"]})),
            ("items.F-0002 is required", lambda v: v["items"].pop("F-0002")),
            ("versions.1.0.0 is required", lambda v: v["versions"].pop("1.0.0")),
            ("project.extra", lambda v: v["project"].update(extra="x")),
            ("F-0002.outcome", lambda v: v["items"]["F-0002"].update(outcome=" ")),
            ("published", lambda v: v["items"]["F-0002"].update(
                evidence=[self.evidence(published=True)])),
            ("not linked", lambda v: v["items"]["F-0002"].update(
                plan={"plan_id": "other", "member": None})),
            ("duplicates", lambda v: v["items"]["F-0002"].update(duplicates="F-0999")),
            ("unknown item id", cite("F-0999")),
            ("not pending", cite("F-0001")),
            ("cancelled", cite("F-0003")),
            ("is a duplicate", cite("F-0004")),
        ]
        for reason, change in cases:
            with self.subTest(reason=reason):
                self.view = copy.deepcopy(base)
                change(self.view)
                self.assertIn(reason, self.run_view(expected=1).stderr)
        self.view = base
        with self.subTest(reason="visibility"):
            self.write(".gitignore", "docs/roadmap-view/\n")
            self.assertIn("visibility", self.run_view(expected=1).stderr)
            self.write(".gitignore", "")
        with self.subTest(reason="missing plan"):
            self.roadmap("link", plan_id="ghost", version="1.0.0",
                         revision=self.revision, linked=True)
            self.assertIn("plan is missing", self.run_view(expected=1).stderr)

    def test_a_public_page_names_the_private_plans_it_shows(self):
        self.version("1.0.0")
        for slug in ("open-plan", "hidden-plan", "loose-plan", "second-plan"):
            self.plan(slug, "1.0.0", "Complete", "Draft")
        self.item("F-0001", "1.0.0", plan="open-plan")
        self.item("F-0002", "1.0.0", plan="hidden-plan")
        self.item("F-0003", "1.0.0")
        self.item("F-0004", "1.0.0", plan="second-plan")
        self.assertEqual(self.run_view().stderr, "")
        self.write(".gitignore", "docs/plans/hidden-plan/task-board.md\ndocs/plans/loose-plan/\ndocs/plans/second-plan/\n")
        self.assertEqual(self.run_view().stderr, "roadmap view: this page is not private and shows progress of private plans: hidden-plan, second-plan\n")
        self.write(".gitignore", "docs/plans/\ndocs/roadmap/\ndocs/roadmap-view/\n")
        self.assertEqual(self.run_view().stderr, "")

    def archive(self, slug):
        shelf = self.repo / "docs/plans/.archive"
        shelf.mkdir(exist_ok=True)
        (self.repo / "docs/plans" / slug).rename(shelf / slug)

    def test_an_archived_plan_keeps_its_link_and_its_progress(self):
        self.version("1.0.0")
        self.plan("plan-0001", "1.0.0", "Complete", "Draft")
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.write("docs/plans/plan-0001/plan-view.html", "plan page")
        before = self.items(self.model())["F-0001"]
        self.assertEqual(before["plan_href"], "../plans/plan-0001/plan-view.html")
        self.archive("plan-0001")
        self.assertIn("view stale: page plan-0001, ", self.run_view("--check", expected=1).stdout)
        model = self.model()
        after = self.items(model)["F-0001"]
        self.assertEqual(after, dict(before, plan_href="../plans/.archive/plan-0001/plan-view.html"))
        self.assertEqual(model["versions"][0]["plan_href"], after["plan_href"])
        self.assertEqual(self.run_view("--check").stdout, "view current\n")
        self.write("docs/plans/.archive/plan-0001/task-board.md",
                   (self.repo / "docs/plans/.archive/plan-0001/task-board.md").read_text().replace("Draft", "Skipped"))
        self.run_view("--check", expected=1)
        self.write(".gitignore", "docs/plans/\n")
        self.assertIn("private plans: plan-0001\n", self.run_view().stderr)

    def test_an_active_plan_wins_over_an_archived_copy(self):
        self.version("1.0.0")
        self.plan("plan-0001", "1.0.0", "Complete", "Complete")
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.archive("plan-0001")
        self.board("plan-0001", "Draft")
        self.assertEqual(self.items(self.model())["F-0001"]["tasks"], {"done": 0, "total": 1})

    def test_a_plan_and_its_parts_are_found_apart(self):
        self.version("1.0.0")
        self.plan("plan-0001", "1.0.0", "Draft")
        self.board("part-0001", "Complete", "In progress")
        self.write("docs/plans/plan-0001/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "children": {"part-0001": {}}}))
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.view["items"]["F-0001"]["plan"]["member"] = "part-0001"
        for slug in (None, "part-0001", "plan-0001"):
            with self.subTest(archived=slug):
                if slug:
                    self.archive(slug)
                entry = self.items(self.model())["F-0001"]
                self.assertEqual((entry["tasks"], entry["state"]), ({"done": 1, "total": 2}, "in_progress"))

    def test_the_private_notice_names_the_part_the_progress_comes_from(self):
        self.version("1.0.0")
        self.plan("plan-0001", "1.0.0", "Draft")
        self.board("part-0001", "Complete")
        self.write("docs/plans/plan-0001/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "children": {"part-0001": {}}}))
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.view["items"]["F-0001"]["plan"]["member"] = "part-0001"
        self.archive("part-0001")
        self.write(".gitignore", "docs/plans/.archive/\n")
        self.assertEqual(self.run_view().stderr, "roadmap view: this page is not private and shows progress of private plans: part-0001\n")
        self.write(".gitignore", "docs/plans/plan-0001/\n")
        self.assertEqual(self.run_view().stderr, "")

    def divided(self, *main):
        self.version("1.0.0")
        self.plan("main-plan", "1.0.0", *main)
        self.board("part-0001", "Complete", "Draft", "Draft")
        self.board("part-0002", "In progress")
        self.write("docs/plans/main-plan/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "children": {"part-0001": {}, "part-0002": {}}}))
        self.write("docs/plans/main-plan/plan-view.html", "main page")
        self.item("F-0001", "1.0.0", plan="main-plan")
        self.view["items"]["F-0001"]["plan"]["member"] = "main-plan"

    def test_the_main_plan_adds_its_tasks_and_those_of_every_part(self):
        self.divided("Complete", "Draft")
        entry = self.items(self.model())["F-0001"]
        self.assertEqual((entry["plan_href"], entry["tasks"], entry["state"], entry["cancelled"]),
                         ("../plans/main-plan/plan-view.html", {"done": 2, "total": 6}, "in_progress", False))

    def test_a_main_plan_without_own_tasks_is_not_cancelled(self):
        self.divided()
        board = self.repo / "docs/plans/main-plan/task-board.md"
        for after in ("", "\nNo task of its own.\n"):
            with self.subTest(after=after):
                board.write_text(board.read_text(encoding="utf-8").rstrip() + "\n" + after, encoding="utf-8")
                entry = self.items(self.model())["F-0001"]
                self.assertEqual((entry["tasks"], entry["cancelled"]), ({"done": 1, "total": 4}, False))
        (self.repo / "docs/plans/main-plan/history.md").unlink()
        self.assertIn("main-plan/history.md", self.run_view(expected=1).stderr)

    def test_a_damaged_task_table_of_the_main_plan_is_refused_not_counted_as_empty(self):
        self.divided()
        header = "| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n"
        row = "T-0001 | Work | tasks/T-0001.md | none | Draft | Verify\n"
        cases = {
            "no table": "",
            "damaged header": header.replace("Task", "Tasks") + "| **T-0001** | Work |\n",
            "header without its first pipe": header[2:] + row,
            "empty table without its first pipe": header[2:],
            "empty table with a damaged header": header.replace("Task", "Tasks"),
            "cells without a task id": header + "Work | tasks/T-0001.md\n",
            "row without its first pipe": header + row,
            "row after a blank line": header + "\n" + row,
            "table in a comment": "<!--\n" + header + "-->\n",
        }
        for name, body in cases.items():
            with self.subTest(board=name):
                self.write("docs/plans/main-plan/task-board.md", "Schema: tackle-workspace/5\n\n" + body)
                self.assertIn("main-plan: empty or missing task board", self.run_view(expected=1).stderr)

    def test_an_unknown_status_in_a_part_leaves_no_partial_sum(self):
        self.divided("Complete")
        self.board("part-0002", "Paused elsewhere")
        entry = self.items(self.model())["F-0001"]
        self.assertEqual((entry["tasks"], entry["state"]), (None, "unknown"))

    def test_the_main_plan_refuses_a_part_without_a_board_as_linking_that_part_does(self):
        self.divided("Complete")
        (self.repo / "docs/plans/part-0002/task-board.md").unlink()
        whole = self.run_view(expected=1).stderr
        self.view["items"]["F-0001"]["plan"]["member"] = "part-0002"
        self.assertEqual(whole, self.run_view(expected=1).stderr)
        self.assertIn("part-0002/task-board.md", whole)

    def test_the_private_notice_names_a_part_summed_into_the_main_plan(self):
        self.divided("Complete")
        self.write(".gitignore", "docs/plans/part-0002/task-board.md\n")
        self.assertEqual(self.run_view().stderr, "roadmap view: this page is not private and shows progress of private plans: part-0002\n")

    def test_the_main_plan_reads_archived_folders(self):
        self.divided("Complete")
        for slug, href in (("part-0001", "../plans/main-plan/plan-view.html"),
                           ("main-plan", "../plans/.archive/main-plan/plan-view.html")):
            with self.subTest(archived=slug):
                self.archive(slug)
                entry = self.items(self.model())["F-0001"]
                self.assertEqual((entry["tasks"], entry["plan_href"]), ({"done": 2, "total": 5}, href))

    def test_a_divided_plan_needs_a_member_and_a_whole_plan_takes_none(self):
        self.divided("Complete")
        for member, plan in ((None, "main-plan"), ("part-0001", "part-0001")):
            with self.subTest(plan=plan, member=member):
                if plan == "part-0001":
                    self.roadmap("link", plan_id=plan, version="1.0.0", revision=self.revision, linked=True)
                self.view["items"]["F-0001"]["plan"] = {"plan_id": plan, "member": member}
                error = self.run_view(expected=1).stderr
                self.assertIn("view.items.F-0001.plan.member", error)
                self.assertEqual("repeat plan_id for the main plan" in error, plan == "main-plan")

    def test_a_later_change_in_a_part_makes_the_page_of_the_main_plan_stale(self):
        self.divided("Complete")
        self.run_view()
        self.board("part-0002", "Complete")
        self.assertIn("view stale: plans/part-0002/", self.run_view("--check", expected=1).stdout)

    def test_input_errors(self):
        self.version("1.0.0")
        self.run_view(expected=2, save=False)
        tool = tempfile.TemporaryDirectory()
        self.addCleanup(tool.cleanup)
        copied = Path(tool.name)
        shutil.copytree(SCRIPTS, copied / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (copied / "references").mkdir()
        shutil.copy(SKILL / "references" / "plan-view.template.md", copied / "references")
        result = self.run_view(expected=2, script=copied / "scripts" / "roadmap_view.py")
        self.assertIn("templates", result.stderr)
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.plan("plan-0001", "1.0.0")
        self.assertIn("view.items.F-0001.plan: plan-0001: ", self.run_view(expected=1).stderr)
        del self.view["language"]
        self.assertIn("ask the owner", self.run_view(expected=2).stderr)

    def test_changed_sources_make_the_view_stale(self):
        self.reset("es", "Huerto Comunal")
        self.version("1.0.0")
        self.git("tag", "v1")
        self.item("F-0001", "1.0.0")
        self.plan("plan-0001", "1.0.0", "Draft")
        self.view["items"]["F-0001"]["plan"] = {"plan_id": "plan-0001", "member": None}
        self.item("F-0002", "1.0.0", evidence=[self.evidence("tag", "v1")])
        self.run_view("--check", expected=1)
        before = self.model()
        self.run_view("--check")
        self.board("plan-0001", "In progress")
        page = self.page()
        self.run_view("--check", expected=1)
        self.assertEqual(self.page(), page)
        after = self.model()
        self.assertEqual(self.items(after)["F-0001"]["state"], "in_progress")
        self.assertEqual((after["language"], after["roadmap"]), ("es", before["roadmap"]))
        self.run_view("--check")
        self.git("commit", "-q", "--allow-empty", "-m", "next")
        self.git("tag", "-f", "v1")
        self.run_view("--check", expected=1)
        self.model()
        self.view["project"]["what"] = "Records harvests"
        self.run_view("--check", expected=1)

    def test_compare_revisions(self):
        self.version("1.0.0")
        self.version("2.0.0")
        self.git("tag", "v1")
        self.item("F-0001", "1.0.0")
        self.item("F-0002", "1.0.0", kind="obligation")
        self.item("F-0003", "1.0.0")
        before = self.revision
        self.roadmap("move", id="F-0001", target="2.0.0")
        self.roadmap("move", id="F-0001", target="1.0.0")
        self.roadmap("move", id="F-0002", target="2.0.0")
        self.roadmap("estimate", id="F-0002", estimate={"units": 25})
        self.roadmap("retire", id="F-0003")
        self.item("F-0004", "2.0.0")
        self.roadmap("version", version="1.0.0", capacity_units=200)
        pair = (str(before), str(self.revision))
        report = self.model("--compare", *pair)["comparison"]
        self.assertEqual(
            [(m["id"], m["origin"], m["destination"], m["changes"]) for m in report["moved"]],
            [("F-0001", "1.0.0", "1.0.0", 2), ("F-0002", "1.0.0", "2.0.0", 1)])
        for key, ids in (("added", ["F-0004"]), ("retired", ["F-0003"]),
                         ("estimates", ["F-0002"]), ("obligations", ["F-0002"]),
                         ("delivered", [])):
            with self.subTest(section=key):
                self.assertEqual([entry["id"] for entry in report[key]], ids)
        self.assertEqual(report["capacity"], [
            {"version": "1.0.0", "before_points": 60, "after_points": 20}])
        self.assertIsNone(report["observed_cost"])
        self.roadmap("retire", id="F-0002")
        self.item("F-0005", kind="obligation")
        self.item("F-0006", evidence=[self.evidence("tag", "v1", published=True)])
        model = self.model("--compare", *pair)
        for key, ids in (("obligations", ["F-0005"]), ("delivered", ["F-0006"])):
            with self.subTest(current=key):
                self.assertEqual([entry["id"] for entry in model["comparison"][key]], ids)
        tree = self.tree()
        current = self.words(self.node(tree, "div", id="comparison-current"))
        changes = self.words(self.node(tree, "div", id="comparison-changes"))
        self.assertIn("Current state, snapshot " + model["generated_at"][:10], current)
        for title in ("Result F-0005", "Result F-0006"):
            self.assertIn(title, current)
            self.assertNotIn(title, changes)
        self.run_view("--check")
        self.assertIsNone(self.model()["comparison"])
        self.run_view("--check")
        self.run_view("--check", "--compare", *pair, expected=2)
        self.run_view("--compare", pair[1], pair[0], expected=2)

    def test_horizon_is_null_without_eligible_items(self):
        self.version("1.0.0")
        self.view["horizon"] = {"title": "Later", "lead": "Possible", "question": "Next?",
                                "turns": []}
        self.assertIsNone(self.model()["horizon"])
        self.item("F-0001")
        self.view["horizon"]["turns"] = [{"title": "One", "text": "Text", "items": ["F-0001"]}]
        self.assertEqual(self.model()["horizon"]["turns"][0]["items"], ["F-0001"])

    def test_embedded_model_is_escaped(self):
        self.version("1.0.0")
        hostile = "</script><b>&"
        self.item("F-0001", "1.0.0", title=hostile)
        self.assertEqual(self.items(self.model())["F-0001"]["title"], hostile)
        self.assertNotIn(hostile, self.page())

    def tree(self):
        from html.parser import HTMLParser
        void = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source"}
        top = {"tag": "", "attrs": {}, "children": []}

        class Builder(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = [top]

            def handle_starttag(self, tag, attrs):
                node = {"tag": tag, "attrs": dict(attrs), "children": []}
                self.stack[-1]["children"].append(node)
                if tag not in void:
                    self.stack.append(node)

            def handle_endtag(self, tag):
                for index in range(len(self.stack) - 1, 0, -1):
                    if self.stack[index]["tag"] == tag:
                        del self.stack[index:]
                        break

            def handle_data(self, data):
                self.stack[-1]["children"].append(data)

        builder = Builder()
        builder.feed(self.page())
        builder.close()
        return top

    def nodes(self, node, tag=None, **attrs):
        for child in node["children"]:
            if isinstance(child, str):
                continue
            if (tag is None or child["tag"] == tag) and all(
                    child["attrs"].get(key) == value for key, value in attrs.items()):
                yield child
            yield from self.nodes(child, tag, **attrs)

    def node(self, root, tag=None, **attrs):
        found = list(self.nodes(root, tag, **attrs))
        self.assertEqual(len(found), 1, (tag, attrs))
        return found[0]

    def words(self, node):
        def strings(current):
            if current["tag"] in ("script", "style"):
                return
            for child in current["children"]:
                if isinstance(child, str):
                    yield child
                else:
                    yield from strings(child)
        return " ".join(" ".join(strings(node)).split())

    def hrefs(self, root):
        return [link["attrs"].get("href", "") for link in self.nodes(root, "a")]

    def test_versions_have_titles_and_anchors(self):
        for number in range(1, 9):
            self.version("%d.0.0" % number)
        self.run_view()
        tree = self.tree()
        for number in range(1, 9):
            name = "%d.0.0" % number
            with self.subTest(version=name):
                panel = self.node(tree, "article", id="version-" + name)
                title = self.node(panel, "h3", id="version-%s-title" % name)
                self.assertIn("Cut " + name, self.words(title))
                self.assertIn("#version-" + name, self.hrefs(tree))
                self.assertIn("No features in this version.", self.words(panel))

    def test_proposal_is_not_a_commitment_and_plan_links_must_exist(self):
        self.version("1.0.0")
        self.version("2.0.0")
        self.item("F-0001", "1.0.0")
        self.plan("plan-0001", "1.0.0", "In progress")
        self.view["items"]["F-0001"]["plan"] = {"plan_id": "plan-0001", "member": None}
        self.item("F-0002", "2.0.0")
        self.run_view()
        self.assertFalse([h for h in self.hrefs(self.tree()) if h.endswith("plan-view.html")])
        self.write("docs/plans/plan-0001/plan-view.html", "plan page")
        self.run_view()
        tree = self.tree()
        committed = self.node(tree, "article", id="version-1.0.0")
        proposed = self.node(tree, "article", id="version-2.0.0")
        self.assertIn("../plans/plan-0001/plan-view.html", self.hrefs(committed))
        self.assertFalse([h for h in self.hrefs(proposed) if h.endswith("plan-view.html")])
        self.assertNotIn("Proposal only", self.words(committed))
        self.assertIn("Proposal only", self.words(proposed))

    def test_unknown_effort_is_not_zero(self):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", units=None)
        self.run_view()
        tree = self.tree()
        panel = self.words(self.node(tree, "article", id="version-1.0.0"))
        self.assertIn("Not estimated", panel)
        self.assertNotIn("0 planned", self.words(tree))
        self.assertNotIn("0 points planned", panel)
        self.view["versions"]["1.0.0"]["scenario"] = {
            "low_units": 25, "high_units": 40, "method": "analogy", "coverage": "one result"}
        self.run_view()
        panel = self.words(self.node(self.tree(), "article", id="version-1.0.0"))
        for expected in ("2.5–4 points", "analogy", "one result"):
            self.assertIn(expected, panel)
        self.item("F-0002", "1.0.0", units=10)
        self.run_view()
        tree = self.tree()
        panel = self.words(self.node(tree, "article", id="version-1.0.0"))
        for expected in ("Effort scenario", "2.5–4 points", "analogy", "one result",
                         "1 of 60 points known, estimate incomplete."):
            self.assertIn(expected, panel)
        station = self.words(self.node(tree, "p", **{"class": "tds-effort-value"}))
        self.assertIn("2.5–4 est.", station)
        self.roadmap("estimate", id="F-0001", estimate={"units": 10})
        self.run_view()
        panel = self.words(self.node(self.tree(), "article", id="version-1.0.0"))
        self.assertIn("2 of 60 points planned", panel)
        self.assertNotIn("Effort scenario", panel)

    def test_evidence_shows_reason_and_links_only_when_checked(self):
        url = "https://github.com/example/atlas.git"
        self.git("remote", "add", "origin", url)
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", evidence=[self.evidence(repository=url)])
        self.item("F-0002", "1.0.0", evidence=[self.evidence("tag", "missing", repository=url)])
        self.item("F-0003", "1.0.0", evidence=[self.evidence("tag", "missing", repository="local")])
        self.item("F-0004", "1.0.0", evidence=[self.evidence(repository="local")])
        self.run_view()
        tree = self.tree()
        external = [h for h in self.hrefs(tree) if h.startswith("http")]
        self.assertEqual(external, ["https://github.com/example/atlas/commit/" + self.head])
        text = self.words(tree)
        self.assertIn("the reference does not exist", text)
        self.assertIn("belongs to another repository", text)
        self.assertNotIn(url, self.page())
        saved = (self.repo / "docs/roadmap-view/view.json").read_text(encoding="utf-8")
        self.assertIn(url, saved)

    def test_inventory_counts_and_horizon(self):
        self.version("1.0.0")
        self.item("F-0001")
        self.view["inventory"] = [{"collection": "correction", "title": "Stale notes",
                                   "reason": "They mislead", "entries": ["One", "Two"]}]
        self.run_view()
        tree = self.tree()
        text = self.words(tree)
        self.assertIn("2 fixes / 1 theme", text)
        self.assertNotIn("obligations /", text)
        self.assertFalse(list(self.nodes(tree, id="horizon")))
        self.assertNotIn("#horizon", self.hrefs(tree))
        self.view["horizon"] = {
            "title": "Later days", "lead": "Possible", "question": "Which first?",
            "turns": [{"title": "One turn", "text": "Text", "items": ["F-0001"]}]}
        self.run_view()
        horizon = self.words(self.node(self.tree(), "section", id="horizon"))
        self.assertIn("Later days", horizon)
        self.assertIn("One turn", horizon)

    def test_comparison_section_appears_only_on_request(self):
        self.version("1.0.0")
        self.version("2.0.0")
        self.item("F-0001", "1.0.0")
        before = self.revision
        self.roadmap("move", id="F-0001", target="2.0.0")
        self.run_view("--compare", str(before), str(self.revision))
        section = self.words(self.node(self.tree(), "section", id="comparison"))
        for expected in ("Result F-0001", "1.0.0 → 2.0.0", "Observed cost", "No data"):
            self.assertIn(expected, section)
        self.run_view()
        self.assertFalse(list(self.nodes(self.tree(), id="comparison")))

    def test_page_is_escaped_self_contained_and_complete_without_script(self):
        self.version("1.0.0")
        self.version("2.0.0")
        hostile = '<img src="https://example.invalid/x.png">'
        self.item("F-0001", "1.0.0", title=hostile)
        self.item("F-0002", "2.0.0")
        self.item("F-0003")
        self.view["versions"]["1.0.0"]["risks"] = [
            {"title": "A <b>bold</b> risk", "detail": "Risk <i>detail</i>"}]
        self.view["decisions"] = [
            {"title": "Choose {{content}} later", "impact": "Impact <u>text</u>", "versions": []}]
        self.run_view()
        tree = self.tree()
        self.assertFalse(list(self.nodes(tree, "img")))
        self.assertFalse([n for n in self.nodes(tree) if "src" in n["attrs"]])
        self.assertFalse(list(self.nodes(tree, "link")))
        self.assertNotIn("@import", self.page())
        text = self.words(tree)
        for expected in (hostile, "A <b>bold</b> risk", "Risk <i>detail</i>",
                         "Choose {{content}} later", "Impact <u>text</u>",
                         "Result F-0002", "Result F-0003", "Outcome", "Remaining"):
            self.assertIn(expected, text)
        for panel in self.nodes(tree, "article"):
            self.assertNotIn("hidden", panel["attrs"])

    def test_open_work_entries_and_release_filter(self):
        self.version("1.0.0")
        self.version("2.0.0")
        self.view["versions"]["1.0.0"]["risks"] = [
            {"title": "Weak signal", "detail": "Recordings may be lost."}]
        self.view["decisions"] = [
            {"title": "Pick a format", "impact": "Blocks export.", "versions": ["1.0.0", "2.0.0"]},
            {"title": "Pick a host", "impact": "Blocks sharing.", "versions": []}]
        self.run_view()
        tree = self.tree()
        decisions = list(self.nodes(tree, "li", **{"data-status": "decision"}))
        self.assertEqual([n["attrs"]["data-release"] for n in decisions], ["1.0.0 2.0.0", ""])
        self.assertIn("Blocks export.", self.words(decisions[0]))
        risk = self.node(tree, "li", **{"data-status": "risk", "data-release": "1.0.0"})
        self.assertIn("Weak signal Recordings may be lost.", self.words(risk))
        base = copy.deepcopy(self.view)
        cases = [
            ("unknown version", lambda v: v["decisions"][0].update(versions=["9.0.0"])),
            ("must be an object", lambda v: v.update(decisions=["Choose"])),
            ("must be an object", lambda v: v["versions"]["1.0.0"].update(risks=["Risk"])),
        ]
        for reason, change in cases:
            with self.subTest(reason=reason):
                self.view = copy.deepcopy(base)
                change(self.view)
                self.assertIn(reason, self.run_view(expected=1).stderr)

    def test_features_follow_dependencies_then_titles(self):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", title="Charlie")
        self.item("F-0002", "1.0.0", title="Alpha", dependencies=["F-0001"])
        self.item("F-0003", "1.0.0", title="Bravo")
        model = self.model()
        self.assertEqual([e["id"] for e in model["versions"][0]["items"]],
                         ["F-0003", "F-0001", "F-0002"])
        panel = self.node(self.tree(), "article", id="version-1.0.0")
        self.assertEqual([self.words(h) for h in self.nodes(panel, "h4")],
                         ["Bravo", "Charlie", "Alpha"])
        self.view["items"]["F-0001"]["title"] = "Able"
        model = self.model("--compare", "1", str(self.revision))
        entries = model["versions"][0]["items"]
        self.assertEqual([(e["id"], e["title"]) for e in entries],
                         [("F-0001", "Able"), ("F-0002", "Alpha"), ("F-0003", "Bravo")])
        self.assertEqual(entries[1]["dependencies"], [{"id": "F-0001", "title": "Able"}])
        self.plan("plan-0001", "1.0.0", "Draft")
        self.run_view()
        self.assertIn("integrated or delivered, 3\u00a0not started.", self.page())
        self.assertIn("Able", [e["title"] for e in model["comparison"]["added"]])

    def test_effort_units_stop_above_25_points(self):
        self.version("1.0.0")
        for item_id, units in (("F-0001", 20), ("F-0002", 250), ("F-0003", 260)):
            self.item(item_id, "1.0.0", units=units)
        self.run_view()
        units = self.nodes(self.tree(), "i", **{"class": "tds-units"})
        self.assertEqual([n["attrs"]["style"] for n in units], ["--tds-n:2", "--tds-n:25"])

    def test_panel_and_station_share_the_budget_bar(self):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", units=100)
        self.run_view()
        bars = list(self.nodes(self.tree(), "div", **{"class": "tds-budget"}))
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0]["attrs"]["style"], bars[1]["attrs"]["style"])

    def test_cell_links_only_a_view_of_its_own(self):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.item("F-0002", "1.0.0", plan="parent")
        self.view["items"]["F-0002"]["plan"]["member"] = "child"
        self.plan("parent", "1.0.0", "Draft")
        self.plan("plan-0001", "1.0.0", "Draft")
        self.board("child", "Draft")
        self.write("docs/plans/parent/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "children": {"child": "F-0002"}}))
        self.write("docs/plans/plan-0001/plan-view.html", "plan page")
        self.write("docs/plans/child/plan-view.html", "child page")
        self.run_view()
        cells = self.nodes(self.tree(), "li", **{"class": "tds-cell"})
        self.assertEqual([h for cell in cells for h in self.hrefs(cell)],
                         ["../plans/child/plan-view.html"])

    def test_intro_and_task_wording(self):
        self.view["project"]["audience"] = "For volunteers."
        for name in ("1.0.0", "2.0.0", "3.0.0"):
            self.version(name)
        self.item("F-0001", "1.0.0", plan="plan-0001")
        self.plan("plan-0001", "1.0.0", "In progress")
        self.run_view()
        lead = self.words(self.node(self.tree(), "p", **{"class": "tds-lead"}))
        self.assertIn("Records observations. For volunteers. 1 version", lead)
        self.assertNotIn("For: ", lead)
        self.assertIn("1\u00a0version is in progress.", self.page())
        self.assertIn("2\u00a0proposed\u00a0versions could follow.", self.page())
        self.assertIn("Tasks complete: 0 of 1", self.words(self.tree()))

    def module(self):
        sys.dont_write_bytecode = True
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import roadmap_view
        return roadmap_view

    def call(self, *args):
        import contextlib
        import io
        from unittest import mock
        module = self.module()
        out, err = io.StringIO(), io.StringIO()
        previous = os.getcwd()
        os.chdir(self.repo)
        try:
            with mock.patch.dict(os.environ), contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = module.main(list(args))
        finally:
            os.chdir(previous)
        return code, out.getvalue(), err.getvalue()

    def test_every_invalid_input_is_named(self):
        from unittest import mock
        module = self.module()
        self.version("1.0.0")
        for number in range(1, 6):
            self.item("F-%04d" % number, "1.0.0")
        self.plan("plan-0001", "1.0.0", "In progress")
        self.plan("plan-0002", "1.0.0", "Skipped")
        items = self.view["items"]
        items["F-0001"]["plan"] = {"plan_id": "plan-0001", "member": None}
        items["F-0003"]["plan"] = {"plan_id": "plan-0002", "member": None}
        items["F-0004"]["evidence"] = [self.evidence("tag", "missing", published=True)]
        items["F-0005"]["duplicates"] = "F-0001"
        self.view["versions"]["1.0.0"].update(
            risks=[{"title": "Risk", "detail": "Detail"}],
            scenario={"low_units": 0, "high_units": 0, "method": "m", "coverage": "c"})
        self.view["decisions"] = [{"title": "T", "impact": "I", "versions": ["1.0.0"]}]
        self.view["inventory"] = [{"collection": "obligation", "title": "T", "reason": "R",
                                   "entries": ["E"]}]
        self.view["horizon"] = {"title": "Later", "lead": "Possible", "question": "Which?",
                                "turns": [{"title": "One", "text": "Text", "items": ["F-0002"]}]}
        base = copy.deepcopy(self.view)
        self.save()
        self.assertEqual(self.call(), (0, "", ""))

        def put(*path_and_value):
            *path, key, value = path_and_value

            def change(view):
                for part in path:
                    view = view[part]
                view[key] = value
            return change

        def drop(*path):
            def change(view):
                for part in path[:-1]:
                    view = view[part]
                del view[path[-1]]
            return change

        release = ("versions", "1.0.0")
        scenario = release + ("scenario",)
        item = ("items", "F-0001")
        turn = ("horizon", "turns", 0)
        where = "view.versions.1.0.0"
        first = "view.items.F-0001"

        def evidence(**changes):
            entry = self.evidence()
            entry.update(changes)
            return put(*item, "evidence", [entry])

        text = " must be a nonempty string"
        cases = [
            (put("extra", 1), "view.extra is not allowed"),
            (drop("schema"), "view.schema is required"),
            (put("schema", "x"), "view.schema is unknown"),
            (put("language", "fr"), "view.language must be en or es"),
            (put("project", "name", ""), "view.project.name" + text),
            (put("versions", []), "view.versions must be an object"),
            (drop(*release, "goal"), where + ".goal is required"),
            (put(*release, "name", ""), where + ".name" + text),
            (put(*release, "risks", {}), where + ".risks must be a list"),
            (put(*release, "risks", 0, "title", ""), where + ".risks[0].title" + text),
            (put(*scenario, []), where + ".scenario must be an object"),
            (put(*scenario, "low_units", -1),
             where + ".scenario.low_units must be a nonnegative integer"),
            (put(*scenario, "low_units", True),
             where + ".scenario.low_units must be a nonnegative integer"),
            (put(*scenario, "high_units", 1.5),
             where + ".scenario.high_units must be a nonnegative integer"),
            (put(*scenario, "low_units", 1), where + ".scenario.low_units exceeds high_units"),
            (put(*scenario, "method", ""), where + ".scenario.method" + text),
            (put("items", []), "view.items must be an object"),
            (put(*item, "outcome", ""), first + ".outcome" + text),
            (put(*item, "remaining", ""), first + ".remaining" + text),
            (put(*item, "evidence", {}), first + ".evidence must be a list"),
            (put(*item, "evidence", [1]), first + ".evidence[0] must be an object"),
            (evidence(ref=""), first + ".evidence[0].ref" + text),
            (evidence(kind="branch"), first + ".evidence[0].kind is unknown"),
            (evidence(ref="-x"), first + ".evidence[0].ref must not start with a dash"),
            (evidence(commit="abc"), first + ".evidence[0].commit must be a full SHA"),
            (evidence(published=True), first + ".evidence[0].published is only allowed for tags"),
            (evidence(kind="tag", published="yes"),
             first + ".evidence[0].published must be a boolean"),
            (evidence(version="9.0.0"), first + ".evidence[0].version: unknown version"),
            (put(*item, "plan", {}), first + ".plan.plan_id is required"),
            (put(*item, "plan", "plan_id", ""), first + ".plan.plan_id" + text),
            (put(*item, "plan", "member", ""), first + ".plan.member" + text),
            (put(*item, "plan", "member", "stranger"),
             first + ".plan.member must be null: the plan has no members"),
            (put(*item, "plan", "plan_id", "other"),
             first + ".plan.plan_id is not linked to the item version"),
            (put(*item, "title", ""), first + ".title" + text),
            (put(*item, "duplicates", ""), first + ".duplicates" + text),
            (put(*item, "duplicates", "F-0999"), first + ".duplicates: unknown item id"),
            (put(*item, "duplicates", "F-0001"), first + ".duplicates: unknown item id"),
            (put("decisions", {}), "view.decisions must be a list"),
            (put("decisions", 0, "title", ""), "view.decisions[0].title" + text),
            (put("decisions", 0, "versions", "x"), "view.decisions[0].versions must be a list"),
            (put("decisions", 0, "versions", [""]), "view.decisions[0].versions[0]" + text),
            (put("decisions", 0, "versions", ["9.0.0"]),
             "view.decisions[0].versions[0]: unknown version"),
            (put("inventory", {}), "view.inventory must be a list"),
            (put("inventory", 0, "collection", "x"), "view.inventory[0].collection is unknown"),
            (put("inventory", 0, "title", ""), "view.inventory[0].title" + text),
            (put("inventory", 0, "reason", ""), "view.inventory[0].reason" + text),
            (put("inventory", 0, "entries", "x"), "view.inventory[0].entries must be a list"),
            (put("inventory", 0, "entries", [""]), "view.inventory[0].entries[0]" + text),
            (put("horizon", []), "view.horizon must be an object"),
            (put("horizon", "title", ""), "view.horizon.title" + text),
            (put("horizon", "turns", {}), "view.horizon.turns must be a list"),
            (put(*turn, "title", ""), "view.horizon.turns[0].title" + text),
            (put(*turn, "text", ""), "view.horizon.turns[0].text" + text),
            (put(*turn, "items", "x"), "view.horizon.turns[0].items must be a list"),
            (put(*turn, "items", ["F-0999"]),
             "view.horizon.turns[0].items[0]: unknown item id"),
            (put(*turn, "items", ["F-0001"]),
             "view.horizon.turns[0].items[0]: item is not pending and unstarted"),
            (put(*turn, "items", ["F-0003"]),
             "view.horizon.turns[0].items[0]: item is cancelled"),
            (put(*turn, "items", ["F-0005"]),
             "view.horizon.turns[0].items[0]: item is a duplicate"),
            (put("versions", "9.0.0", base["versions"]["1.0.0"]),
             "view.versions.9.0.0: unknown version"),
            (drop(*release), "view.versions.1.0.0 is required"),
            (put("items", "F-0999", base["items"]["F-0002"]),
             "view.items.F-0999: unknown item id"),
            (drop("items", "F-0002"), "view.items.F-0002 is required"),
        ]
        for change, message in cases:
            with self.subTest(message=message):
                self.view = copy.deepcopy(base)
                change(self.view)
                self.save()
                self.assertEqual(self.call(), (1, "", "roadmap view: %s\n" % message))
        self.view = []
        self.save()
        self.assertEqual(self.call(), (1, "", "roadmap view: view must be an object\n"))
        self.view = copy.deepcopy(base)
        del self.view["language"]
        self.save()
        self.assertEqual(self.call(), (2, "", "roadmap view: view.language is missing: ask the "
                                       "owner which language to use (en or es)\n"))
        self.view = copy.deepcopy(base)
        self.save()
        with mock.patch.object(module.initiative, "board",
                               side_effect=ValueError("broken board")):
            self.assertEqual(self.call(),
                             (1, "", "roadmap view: view.items.F-0001.plan: broken board\n"))
        for children, message in (([], ": invalid initiative children"),
                                  ({"child": "F-0001"}, ".member must name a member of the plan, or repeat plan_id for the main plan")):
            with self.subTest(children=children):
                self.write("docs/plans/plan-0001/initiative.json", json.dumps(
                    {"schema": "tackle-initiative/1", "children": children}))
                self.assertEqual(self.call(),
                                 (1, "", "roadmap view: view.items.F-0001.plan%s\n" % message))
        (self.repo / "docs/plans/plan-0001/initiative.json").unlink()
        self.roadmap("link", plan_id="ghost", version="1.0.0",
                     revision=self.revision, linked=True)
        self.assertEqual(self.call(), (
            1, "", "roadmap view: roadmap.plan_links: linked plan is missing: ghost\n"))
        self.view["items"]["F-0001"]["plan"]["plan_id"] = "ghost"
        self.save()
        self.assertEqual(self.call(), (
            1, "", "roadmap view: view.items.F-0001.plan.plan_id: linked plan is missing: ghost\n"))

    def test_command_errors_and_help(self):
        import contextlib
        import io
        from unittest import mock
        module = self.module()
        self.version("1.0.0")
        self.save()
        self.assertEqual(self.call("--check"), (1, "view stale: no preview\n", ""))
        refused = (2, "", "roadmap view: compare needs existing revisions A < B\n")
        for pair in ((0, 1), (2, 2), (2, 1), (1, self.revision + 1)):
            with self.subTest(pair=pair):
                self.assertEqual(self.call("--compare", *map(str, pair)), refused)
        self.assertEqual(self.call("--compare", "1", str(self.revision)), (0, "", ""))
        for message, code in (("git log failed: x", 2), ("git is odd", 1), ("x failed: y", 1)):
            with self.subTest(message=message), \
                    mock.patch.object(module, "run", side_effect=module.roadmap.Error(message)):
                self.assertEqual(self.call(), (code, "", "roadmap view: %s\n" % message))
        with mock.patch.dict(os.environ, GIT_NO_LAZY_FETCH="0"), \
                mock.patch.object(module, "run", return_value=0):
            module.main([])
            self.assertEqual(os.environ["GIT_NO_LAZY_FETCH"], "1")
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), self.assertRaises(SystemExit):
            module.main(["--help"])
        shown = " ".join(shown.getvalue().split())
        for expected in ("Compare inputs without writing", "--compare A B",
                         "Add a comparison of two roadmap revisions"):
            self.assertIn(expected, shown)
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        self.repo = Path(empty.name).resolve()
        self.git("init", "-q")
        self.assertEqual(self.call(), (2, "", "roadmap view: no roadmap revisions found\n"))

    def test_build_record_and_written_files(self):
        import html
        from unittest import mock
        module = self.module()
        self.version("1.0.0", capacity=100)
        self.version("2.0.0")
        self.version("3.0.0")
        self.item("F-0001", "1.0.0", units=150, blocker=True)
        self.item("F-0002", "2.0.0", units=1)
        self.item("F-0003", "2.0.0", units=None)
        self.item("F-0004", "3.0.0", plan="plan-0001", dependencies=["F-0002"])
        self.item("F-0005", "3.0.0")
        self.plan("plan-0001", "3.0.0", "Draft")
        self.roadmap("retire", id="F-0005")
        before = self.revision
        self.roadmap("estimate", id="F-0004", estimate={"units": 20})
        pair = (str(before), str(self.revision))
        model = self.model("--compare", *pair)
        first, second, third = model["versions"]
        self.assertEqual(first["excess_points"], 5)
        self.assertEqual(second["ordinary_points"], 0.1)
        self.assertIs(self.items(model)["F-0001"]["blocker"], True)
        self.assertEqual([e["id"] for e in third["items"]], ["F-0004"])
        self.assertEqual(third["items"][0]["outcome"], "Outcome")
        self.assertEqual(third["items"][0]["dependencies"],
                         [{"id": "F-0002", "title": "Result F-0002"}])
        self.assertEqual([e["id"] for e in model["retired"]], ["F-0005"])
        self.assertNotIn("F-0005", [e["id"] for e in model["unscheduled"]])
        self.assertEqual(model["comparison"]["retired"], [])

        def record():
            found = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', self.page())
            return json.loads(html.unescape(found.group(1)))

        data = record()
        self.assertEqual((data["schema"], data["map"], data["map_scope"]),
                         ("tackle-input-digest/1", "none", "none"))
        previous = os.getcwd()
        os.chdir(self.repo)
        try:
            revisions = {"roadmap " + path.name for path in module.roadmap.names()}
        finally:
            os.chdir(previous)
        tools = {"tool " + name for name in (
            "roadmap-view.template.md", "plan-view.template.md", "roadmap_view.py",
            "roadmap.py", "initiative.py", "plan_view.py")}
        named = revisions | tools | {"view.json", "compare", "page plan-0001",
                                     "plans/plan-0001/initiative.json"}
        self.assertLessEqual(named, set(data["inputs"]))
        self.assertFalse([name for name in set(data["inputs"]) - named
                          if not name.startswith("plans/plan-0001/")])
        self.assertEqual((data["inputs"]["compare"], data["inputs"]["page plan-0001"],
                          data["inputs"]["plans/plan-0001/initiative.json"]),
                         ("%s:%s" % pair, "absent", "absent"))
        folder = self.repo / "docs/roadmap-view"
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         ["index.html", "index.stamp.js", "view.json"])
        stamp = (folder / "index.stamp.js").read_text(encoding="utf-8")
        revision = re.search(r'\["index.html"\]="([0-9a-f]+)";\n$', stamp).group(1)
        self.assertEqual(len(revision), 16)
        self.assertIn('content="%s" data-stamp="index.stamp.js" data-page="index.html"' % revision,
                      self.page())
        self.assertTrue(self.page().endswith("</html>\n"))
        self.run_view("--check")
        self.write("docs/plans/plan-0001/plan-view.html", "plan page")
        self.model()
        self.assertEqual((record()["inputs"]["compare"], record()["inputs"]["page plan-0001"]),
                         ("none", "docs/plans/plan-0001/plan-view.html"))
        (folder / ".index.html.partial").symlink_to(self.repo / "elsewhere")
        result = self.process([sys.executable, str(SCRIPTS / "roadmap_view.py")])
        self.assertNotEqual(result.returncode, 0)
        with mock.patch.object(module.roadmap, "load"), mock.patch.object(
                module.roadmap, "output", return_value={"date": "2026-01-05T10:00:00"}):
            report = {"before": 1, "after": 2}
            module.date_comparison(report, [])
        self.assertEqual(report, {"before": 1, "after": 2, "before_date": "2026-01-05",
                                  "after_date": "2026-01-05"})

    def feature(self, number, state, **extra):
        item_id = "F-%04d" % number
        entry = {"id": item_id, "title": "Result " + item_id, "kind": "feature",
                 "blocker": False, "state": state, "cancelled": False, "version": None,
                 "outcome": None, "remaining": None, "estimate_points": None,
                 "dependencies": [], "evidence": [], "plan_href": None, "tasks": None}
        entry.update(extra)
        return entry

    def release(self, number, name, state, committed, items, **extra):
        version = "%d.0.0" % number
        for entry in items:
            entry["version"] = version
        entry = {"version": version, "name": name, "goal": "Goal " + version, "state": state,
                 "committed": committed, "plans": [], "plan_href": None, "capacity_points": 10,
                 "ordinary_points": None, "blocker_points": 0, "reserve_points": 1,
                 "excess_points": 0, "estimated": True, "scenario": None, "risks": [],
                 "next": "Review " + version, "date": None, "items": items}
        entry.update(extra)
        return entry

    def found(self, status, kind="commit", ref="c" * 40, **extra):
        entry = {"kind": kind, "ref": ref, "commit": "c" * 40, "version": "1.0.0",
                 "repository": "local", "source": "owner note", "checked_at": "2026-01-01",
                 "status": status, "published": False, "reason": None}
        entry.update(extra)
        return entry

    def rich_model(self):
        def needs(*numbers):
            return [{"id": "F-%04d" % n, "title": "Result F-%04d" % n} for n in numbers]
        f = self.feature
        github = "https://github.com/example/atlas.git"
        one = f(1, "delivered", estimate_points=2, tasks={"done": 2, "total": 2},
                plan_href="../plans/plan-0001/plan-view.html",
                evidence=[self.found("verified", "tag", "v1", repository=github, published=True)])
        two = f(2, "in_progress", blocker=True, estimate_points=1, outcome="Shows counts",
                remaining="Export", dependencies=needs(4, 5), tasks={"done": 0, "total": 1},
                plan_href="../plans/child/plan-view.html",
                evidence=[self.found("unverifiable", "merge_request", "12"),
                          self.found("unverifiable", ref="b" * 40),
                          self.found("absent", "tag", "gone"),
                          self.found("stale", ref="main"),
                          self.found("foreign", ref="dev")])
        three = f(3, "integrated", estimate_points=1.5, evidence=[self.found(
            "verified", repository="https://user:s3cret@github.com/example/atlas")])
        second = [two, three,
                  f(4, "planned", cancelled=True, estimate_points=25,
                    tasks={"done": 0, "total": 1}),
                  f(5, "scheduled", tasks={"done": 2, "total": 2}),
                  f(6, "unknown", estimate_points=26)]
        releases = [
            self.release(1, "First", "delivered", True, [one], plans=["plan-0001"],
                         plan_href="../plans/plan-0001/plan-view.html", ordinary_points=2,
                         date="2026-03-01"),
            self.release(2, "Second", "in_progress", True, second, ordinary_points=9.5,
                         plan_href="../plans/plan-0002/plan-view.html", blocker_points=1,
                         excess_points=0.5,
                         risks=[{"title": "Weak signal", "detail": "Recordings may be lost."}]),
            self.release(3, "Third", "planned", True,
                         [f(7, "planned", estimate_points=3), f(8, "planned")],
                         ordinary_points=3, estimated=False),
            self.release(4, "Fourth", "scheduled", False, [f(9, "scheduled")],
                         ordinary_points=1, blocker_points=0.5, estimated=False,
                         scenario={"low_points": 2.5, "high_points": 4, "method": "analogy",
                                   "coverage": "one result"}),
            self.release(5, "Fifth", "in_progress", False,
                         [f(10, "in_progress", estimate_points=4)], ordinary_points=4),
            self.release(6, "Sixth", "empty", False, [], capacity_points=0, reserve_points=0),
        ]
        groups = [("obligation", "Keep proof", "Audits need it", ["One"]),
                  ("obligation", "Keep scope", "It drifts", ["Two", "Three"]),
                  ("correction", "Stale notes", "They mislead", ["Four"])]
        comparison = {
            "before": 1, "after": 3, "before_date": "2026-01-05", "after_date": "2026-02-06",
            "delivered": [{"title": "D one"}],
            "added": [{"title": "A one", "version": None}, {"title": "A two", "version": "2.0.0"}],
            "retired": [{"title": "R one"}],
            "moved": [{"title": "M one", "origin": "1.0.0", "destination": None, "changes": 1},
                      {"title": "M two", "origin": None, "destination": "2.0.0", "changes": 2}],
            "estimates": [{"title": "E one", "before_points": None, "after_points": 2.5},
                          {"title": "E two", "before_points": 1, "after_points": None}],
            "capacity": [{"version": "1.0.0", "before_points": None, "after_points": 6},
                         {"version": "2.0.0", "before_points": 6, "after_points": 2.5}],
            "obligations": [{"title": "O one", "state": "planned"}], "observed_cost": None}
        return {
            "schema": "tackle-roadmap-model/1", "language": "en",
            "project": {"name": "Birdsong Atlas", "what": "Records observations",
                        "audience": "Volunteers"},
            "generated_at": "2026-05-06T07:08:09+00:00",
            "roadmap": {"id": "atlas", "revision": 7, "date": "2026-05-01"},
            "versions": releases,
            "unscheduled": [f(11, "proposed", outcome="Idea", dependencies=needs(3, 9, 12)),
                            f(13, "planned", dependencies=needs(6))],
            "retired": [f(12, "retired")],
            "decisions": [{"title": "Pick a format", "impact": "Blocks export.",
                           "versions": ["1.0.0", "2.0.0"]}],
            "inventory": [dict(zip(("collection", "title", "reason", "entries"), group))
                          for group in groups],
            "horizon": {"title": "Later days", "lead": "Possible", "question": "Which first?",
                        "turns": [{"title": "One turn", "text": "Text", "items": [{}]},
                                  {"title": "Empty turn", "text": "Nothing", "items": []}]},
            "comparison": comparison}

    def rich_page(self, model):
        module = self.module()
        template, base = module.read_templates()
        self.write("docs/roadmap-view/index.html", module.render(model, template, base))
        return self.tree()

    def kids(self, node, tag=None):
        return [c for c in node["children"]
                if not isinstance(c, str) and (tag is None or c["tag"] == tag)]

    def having(self, root, name, tag=None):
        return [n for n in self.nodes(root, tag)
                if name in (n["attrs"].get("class") or "").split()]

    def test_every_visible_text(self):
        tree = self.rich_page(self.rich_model())
        words = self.words

        def one(tag, **attrs):
            return self.node(tree, tag, **attrs)

        def texts(root, tag=None, **attrs):
            return [words(n) for n in self.nodes(root, tag, **attrs)]

        def cls(name):
            return {"class": name}

        with self.subTest(part="intro"):
            self.assertEqual(words(one("section", id="overview")),
                             "Roadmap Records observations. Volunteers. 1 version is in progress. "
                             "3 proposed versions could follow.")
        stations = [
            ("Delivered", "1.0.0 First", "1 of 1 features integrated or delivered.",
             "2 planned / 10 pts"),
            ("In progress", "2.0.0 Second", "1 of 5 features integrated or delivered, "
             "1 in progress, 2 not started, 1 unknown.", "10.5 planned / 10 pts"),
            ("Planned", "3.0.0 Third", "0 of 2 features integrated or delivered, 2 not started.",
             "3 known, incomplete / 10 pts"),
            ("Proposed", "4.0.0 Fourth", "1 candidate to assess", "2.5–4 est. / 10 pts"),
            ("Proposed · In progress", "5.0.0 Fifth",
             "0 of 1 features integrated or delivered, 1 in progress.", "4 planned / 10 pts"),
            ("Proposed · Empty", "6.0.0 Sixth", "No features in this version.",
             "Not estimated / 0 pts")]
        with self.subTest(part="stations"):
            self.assertEqual(
                [words(n) for n in self.kids(one("ol", **cls("tds-route")))],
                ["%s %s Goal %s %s %s Explore scope" % (s, n, n.split()[0], g, e)
                 for s, n, g, e in stations])
        with self.subTest(part="print table"):
            table = one("table")
            self.assertEqual(texts(table, "th"), [
                "Release", "Focus", "Outcome · proposals are not commitments",
                "Effort / capacity"])
            self.assertEqual(
                [texts(row, "td") for row in list(self.nodes(table, "tr"))[1:]],
                [[n.split()[0], n.split()[1] + " · " + s, "Goal " + n.split()[0], e]
                 for s, n, g, e in stations])
        with self.subTest(part="print brief"):
            self.assertEqual(words(one("section", **cls("tds-print-brief"))), (
                "What to watch Delivery 2 of 8 committed features integrated or delivered "
                "1 in progress, 4 not started, 1 unknown Capacity · 2.0.0 10.5 of 10 points "
                "planned Reserve: 1 pts. Blockers: 1 pts. Over capacity: 0.5 pts. Future scope "
                "4 candidates to assess Proposals and unscheduled work are "
                "not commitments. Full scope · Timeline order does not represent duration · "
                "Snapshot 2026-05-06"))
        panels = list(self.nodes(tree, "article"))
        with self.subTest(part="panel heads"):
            self.assertEqual([words(self.node(p, "div", **cls("tds-panel-head"))) for p in panels], [
                "1.0.0, step by step · First Goal 1.0.0. Date: 2026-03-01 Open plan",
                "2.0.0, step by step · Second Goal 2.0.0 Open plan",
                "3.0.0, step by step · Third Goal 3.0.0",
                "4.0.0 · Fourth Goal 4.0.0 Steps to commit",
                "5.0.0 · Fifth Goal 5.0.0 Steps to commit",
                "6.0.0 · Sixth Goal 6.0.0 Steps to commit"])
        meta = " Cut 1.0.0. Source: owner note. Checked: 2026-01-01."
        reasons = [
            "Merge request 12: Not verified: merge requests are not checked without network access.",
            "Commit bbbbbbbbbbbb: Not verified: the commit is not an ancestor of HEAD.",
            "Tag gone: Not verified: the reference does not exist.",
            "Commit main: Not verified: the reference is old and no longer resolves to the "
            "recorded commit.",
            "Commit dev: Not verified: the reference belongs to another repository."]
        cells = [
            "Delivered Result F-0001 Evidence Tag v1 : Checked in the repository, declared as "
            "published by the owner." + meta + " Tasks complete: 2 of 2 2 points",
            "In progress Result F-0002 Shows counts Still needed Export Depends on Result F-0004; "
            "Result F-0005 Evidence " + " ".join(r + meta for r in reasons)
            + " Open plan Tasks complete: 0 of 1 1 point",
            "Integrated Result F-0003 Evidence Commit cccccccccccc: Checked in the repository."
            + meta + " 1.5 points",
            "Planned · cancelled Result F-0004 Tasks complete: 0 of 1 25 points",
            "Scheduled Result F-0005 Tasks complete: 2 of 2 Not estimated",
            "Unknown Result F-0006 26 points", "Planned Result F-0007 3 points",
            "Planned Result F-0008 Not estimated", "Candidate Result F-0009 Not estimated",
            "In progress Result F-0010 4 points", "No features in this version."]
        with self.subTest(part="cells"):
            self.assertEqual([t for p in panels for t in texts(p, "li", **cls("tds-cell"))], cells)
        reserve = "Reserve: 1 pts."
        nxt = "Next decision Review %d.0.0"
        proposal = "Commitment Proposal only No plan is linked, so nothing is committed."
        facts = [
            ["Capacity 2 of 10 points planned " + reserve + " Ordinary margin: 7 pts.",
             "Not started Nothing waiting to start",
             "Publication 1 of 1 features published 1 of 1 integrated or delivered with checked "
             "evidence.", nxt % 1],
            ["Capacity 10.5 of 10 points planned " + reserve
             + " Blockers: 1 pts. Over capacity: 0.5 pts.",
             "Not started 2 features not started Estimated: 25 pts. 1 without estimate.",
             "Publication 0 of 5 features published 1 of 5 integrated or delivered with checked "
             "evidence.", nxt % 2],
            ["Capacity 3 of 10 points known, estimate incomplete " + reserve,
             "Not started 2 features not started Estimated: 3 pts. 1 without estimate.",
             "Publication 0 of 2 features published 0 of 2 integrated or delivered with checked "
             "evidence.", nxt % 3],
            ["Effort scenario 2.5–4 points Method: analogy. Coverage: one result. Not an approved "
             "estimate. " + reserve + " 1.5 of 10 points known, estimate incomplete. "
             "Blockers: 0.5 pts.", nxt % 4, proposal],
            ["Capacity 4 of 10 points planned " + reserve + " Ordinary margin: 5 pts.",
             nxt % 5, proposal],
            ["Capacity Not estimated, capacity 0 points Reserve: 0 pts.", nxt % 6, proposal]]
        with self.subTest(part="facts"):
            self.assertEqual([texts(p, "div", **cls("tds-fact")) for p in panels], facts)
        with self.subTest(part="gates"):
            done = "Assess Done Commit Done "
            self.assertEqual([words(n) for n in self.kids(one("ul", **cls("tds-gates")), "li")], [
                "1.0.0 · First %s Review 1.0.0 " % stations[0][2] + done
                + "Build 1 of 1 Integrate 1 of 1 Publish 1 of 1",
                "2.0.0 · Second %s Review 2.0.0 " % stations[1][2] + done
                + "Build 2 of 5 Integrate 1 of 5 Publish 0 of 5",
                "3.0.0 · Third %s Review 3.0.0 " % stations[2][2] + done
                + "Build 0 of 2 Integrate 0 of 2 Publish 0 of 2",
                "Turn proposals into commitments Proposed versions: 3. Candidates to assess: 4. "
                "Assess 4 candidates to assess Commit Waiting Build Waiting Integrate Waiting "
                "Publish Waiting"])
        with self.subTest(part="open work"):
            pending = one("section", id="pending")
            ledgers = list(self.nodes(pending, "div", **cls("tds-ledger")))
            self.assertEqual([texts(l, "h3")[0] for l in ledgers], [
                "Decisions", "Risks", "Unresolved dependencies", "Without a version"])
            self.assertEqual(texts(ledgers[0], "li"), ["Pick a format Blocks export."])
            self.assertEqual(texts(ledgers[1], "li"),
                             ["Weak signal Recordings may be lost. 2.0.0 · Second"])
            self.assertEqual(
                [(n["attrs"]["data-release"], n["attrs"]["data-status"], words(n))
                 for n in self.nodes(ledgers[2], "li")],
                [(r, s, "Result F-%04d Waits for: Result F-%04d" % (a, b)) for r, s, a, b in (
                    ("2.0.0", "in_progress", 2, 4), ("2.0.0", "in_progress", 2, 5),
                    ("", "proposed", 11, 9), ("", "proposed", 11, 12),
                    ("", "proposed", 13, 6))])
            self.assertEqual(texts(ledgers[3], "li"), [
                "Result F-0011 Candidate Idea Depends on Result F-0003; Result F-0009; "
                "Result F-0012 Not estimated",
                "Result F-0013 Planned Depends on Result F-0006 Not estimated"])
        with self.subTest(part="inventories"):
            self.assertEqual(words(one("header", **cls("tc-head"))), (
                "Inventories What must hold. What needs correcting. Obligations and fixes can "
                "overlap. Open a theme to read its entries."))
            self.assertEqual(texts(tree, "p", **cls("tc-figure")),
                             ["3 obligations / 2 themes", "1 fix / 1 theme"])
            self.assertEqual(texts(tree, "summary"), [
                "Keep proof Audits need it 1 obligation",
                "Keep scope It drifts 2 obligations", "Stale notes They mislead 1 fix"])
            self.assertEqual(len(self.having(tree, "tc-set")), 2)
            self.assertEqual(len(self.having(tree, "tc-obligations")), 1)
            self.assertEqual(len(self.having(tree, "tc-fixes")), 1)
            self.assertEqual(len(self.having(self.having(tree, "tc-fixes")[0], "tc-intro-text")), 1)
        with self.subTest(part="horizon"):
            self.assertEqual(words(one("section", id="horizon")), (
                "Later days Possible One turn Text Which first? This is a possible future, drawn "
                "from ideas no one has started yet. Explore the open ideas See the path that led "
                "here"))
            self.assertFalse(list(self.nodes(one("div", **cls("tds-roadmap")), id="horizon")))
        with self.subTest(part="navigation and footer"):
            nav = one("nav", **cls("nav"))
            self.assertEqual(texts(nav, "a"),
                             ["Overview", "Timeline", "Plans", "Open work", "Vision"])
            self.assertEqual(self.hrefs(nav),
                             ["#overview", "#versions", "#plans", "#pending", "#horizon"])
            self.assertEqual(words(one("footer")), "Birdsong Atlas · Local snapshot 2026-05-06 · "
                             "Roadmap revision 7 · English · Back to top")
            self.assertEqual(words(one("p", id="plan-freshness")), "English · Local view")
            self.assertEqual(words(one("p", id="plan-static-copy")), "This copy does not update "
                             "itself. Generate the view again to refresh it.")
            self.assertIn("Skip to content", words(tree))
            self.assertIn("Switch theme", self.page())
            self.assertIn("Birdsong Atlas", words(one("header", **cls("topbar"))))
            for slot in ("{{ui_", "{{brand}}"):
                self.assertNotIn(slot, self.page())
        with self.subTest(part="toolbar"):
            boxes = list(self.nodes(tree, "div", **cls("tds-select")))
            self.assertEqual([b["attrs"]["data-tds-filter"] for b in boxes], ["release", "status"])
            self.assertEqual(texts(boxes[0], "li"), ["All releases"] + [s[1] for s in stations])
            self.assertEqual(texts(boxes[1], "li"), [
                "Any status", "Delivered", "Integrated", "In progress", "Not started", "Proposed",
                "Unknown", "Open decision", "Risk", "Inventory"])
            self.assertEqual(
                [n["attrs"]["class"] for n in self.nodes(boxes[0], "i")
                 if "tds-mark" in n["attrs"]["class"]],
                ["tds-mark tds-mark--all", "tds-mark tds-mark--done", "tds-mark tds-mark--check",
                 "tds-mark"] + ["tds-mark tds-mark--proposed"] * 3)
        with self.subTest(part="comparison"):
            section = one("section", id="comparison")
            self.assertEqual(words(self.kids(section)[0]), "Changes from revision 1 to revision 3 "
                             "Source: roadmap revisions dated 2026-01-05 and 2026-02-06.")
            self.assertEqual(texts(one("div", id="comparison-changes"), "div",
                                   **cls("tds-ledger")), [
                "Added (2) A one No version A two 2.0.0", "Retired (1) R one",
                "Moved (2) M one 1.0.0 → No version · 1 target change M two No version → 2.0.0 · "
                "2 target changes",
                "Estimate changes (2) E one Not estimated → 2.5 E two 1 → Not estimated",
                "Capacity changes (2) 1.0.0 No data → 6 2.0.0 6 → 2.5", "Observed cost No data"])
            current = one("div", id="comparison-current")
            self.assertEqual(words(current), "Current state, snapshot 2026-05-06 Delivered (1) "
                             "D one Open obligations (1) O one Planned")
        with self.subTest(part="timeline"):
            route = one("section", id="versions")
            self.assertEqual(words(one("h2", id="rm-versions-title")), "Proposed timeline")
            key = one("ul", **cls("tds-key"))
            self.assertEqual(texts(key, "li"), [
                "Integrated or delivered", "In progress", "Not started", "Proposed, not committed"])
            self.assertEqual([n["attrs"]["class"] for n in self.nodes(key, "i")], [
                "tds-mark tds-mark--done", "tds-mark tds-mark--check", "tds-mark",
                "tds-mark tds-mark--proposed"])
            self.assertEqual(words(self.kids(route, "p")[-1]), "Points measure effort, not time. "
                             "Each version keeps 10% of its capacity in reserve.")

    def test_page_data_classes_and_contract(self):
        model = self.rich_model()
        tree = self.rich_page(model)
        data = re.search(r'id="roadmap-view-data">(.*?)</script>', self.page(), re.S).group(1)
        loaded = json.loads(data)
        self.assertEqual(list(loaded), sorted(loaded))
        self.assertEqual(loaded["ui"]["print_title"], "Birdsong Atlas roadmap")
        self.assertIn("–", data)
        self.assertNotIn("s3cret", self.page())
        self.assertEqual([h for h in self.hrefs(tree) if h.startswith("http")],
                         ["https://github.com/example/atlas/releases/tag/v1"])

        def tags(name):
            return [n["tag"] for n in self.having(tree, name)]

        stations = self.kids(self.node(tree, "ol", **{"class": "tds-route"}))
        self.assertEqual([s["attrs"]["class"] for s in stations], [
            "tds-station tds-station--active", "tds-station tds-station--active is-selected",
            "tds-station tds-station--active", "tds-station", "tds-station", "tds-station"])
        self.assertEqual(
            [[i["attrs"].get("class", "") for i in self.nodes(self.having(s, "tds-track")[0], "i")]
             for s in stations],
            [["is-done"], ["is-check", "is-done", "", "", ""], ["", ""], [], [], []])
        self.assertEqual([p["attrs"]["class"] for p in self.nodes(tree, "article")], [
            "tds-panel", "tds-panel is-selected", "tds-panel"]
            + ["tds-panel tds-panel--proposed"] * 3)
        self.assertEqual(tags("is-done"), ["i", "i"] + ["li"] * 9)
        self.assertEqual(tags("is-check"), ["i"])
        self.assertEqual(tags("is-next"), ["li"] * 3)
        self.assertEqual(tags("is-selected"), ["li", "article"])
        self.assertEqual(["open" in n["attrs"] for n in self.nodes(tree, "details")],
                         [True, False, False])
        self.assertEqual(
            [sorted({f["attrs"]["data-status"] for f in self.having(p, "tds-fact")})
             for p in self.nodes(tree, "article")],
            [["delivered"], ["in_progress"], ["planned"], ["proposed"], ["proposed"],
             ["proposed"]])
        self.assertEqual(
            [n["attrs"]["data-status"] for p in self.nodes(tree, "article")
             for n in self.having(p, "tds-cell") if "data-status" in n["attrs"]],
            ["delivered", "in_progress", "integrated", "planned", "planned", "unknown",
             "planned", "planned", "proposed", "in_progress"])
        bar = "--low:%s.0000%%;--band:%s.0000%%"
        self.assertEqual(
            [b["attrs"]["style"] for s in stations for b in self.having(s, "tds-budget")],
            [bar % pair for pair in ((20, 0), (100, 0), (30, 0), (25, 15), (40, 0))])
        self.assertEqual(len(self.having(tree, "tds-budget--range")), 1)
        self.assertEqual([n["attrs"]["style"] for n in self.having(tree, "tds-units")],
                         ["--tds-n:" + n for n in ("2", "1", "1.5", "25", "3", "4")])
        proposals = [n for n in self.having(tree, "tds-gate")
                     if n["attrs"]["data-status"] == "proposed"]
        self.assertEqual([n["attrs"]["data-release"] for n in proposals], ["4.0.0 5.0.0 6.0.0"])

        module = self.module()
        template, _ = module.read_templates()
        css = re.sub(r"/\*.*?\*/", "", template.split("<style>")[1].split("</style>")[0],
                     flags=re.S)
        script = "\n".join(re.findall(r"<script>(.*?)</script>", template, re.S))
        selectors = " ".join(re.findall(
            r"(?:\bone|\ball|querySelector|querySelectorAll|closest)\(\s*'([^']*)'", script))
        name = r"\.(-?[a-zA-Z_][\w-]*)"
        classes = set(re.findall(name, css)) | set(re.findall(name, selectors))
        ids = set(re.findall(r"#([a-zA-Z][\w-]*)", css + " " + selectors))
        ids |= set(re.findall(r"getElementById\('([^']+)'\)", script))
        attributes = set(re.findall(r"\[(data-[\w-]+)", css + selectors))
        attributes |= {"data-" + re.sub(r"([A-Z])", lambda m: "-" + m.group(1).lower(), key)
                       for key in re.findall(r"dataset\.(\w+)", script)}
        added_by_script = {
            "tds-js": "marks that the script runs", "is-out": "filtering",
            "is-filtering": "filtering", "is-dim": "filtering", "is-current": "listbox cursor",
            "off-page": "release window", "row-first": "release window",
            "row-last": "release window", "tds-announcement": "status for screen readers",
            "stacked": "narrow header"}
        nodes = list(self.nodes(tree))
        used = {c for n in nodes for c in (n["attrs"].get("class") or "").split()}
        self.assertEqual(classes - used - set(added_by_script), set())
        self.assertEqual(ids - {n["attrs"].get("id") for n in nodes}, set())
        self.assertEqual(attributes - {key for n in nodes for key in n["attrs"]}, set())
        consumers = template + module.BASE_TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual([c for c in sorted(used) if c.startswith(("tds-", "tc-"))
                          and not re.search(r"\.%s(?![\w-])" % re.escape(c), consumers)], [])
        model["versions"][0]["capacity_points"] = float("nan")
        template, base = module.read_templates()
        with self.assertRaises(ValueError):
            module.render(model, template, base)

    def test_rules_at_their_limits(self):
        module = self.module()
        ui = module.UI["en"]
        self.assertEqual((module.number(2.5, "es"), module.number(2.5, "en")), ("2,5", "2.5"))
        self.assertEqual(repr(module.points(20)), "2")
        for state, committed, status, label in (
                ("planned", False, "proposed", "Planned"),
                ("scheduled", False, "proposed", "Candidate"),
                ("proposed", False, "proposed", "Candidate"),
                ("planned", True, "planned", "Planned"),
                ("scheduled", True, "planned", "Scheduled"),
                ("proposed", True, "proposed", "Proposed"),
                ("in_progress", False, "in_progress", "In progress")):
            with self.subTest(state=state, committed=committed):
                entry = {"state": state, "cancelled": False}
                self.assertEqual(module.item_status(entry, committed), status)
                self.assertEqual(module.item_label(ui, entry, committed), label)
        self.assertEqual(module.item_label(ui, {"state": "in_progress", "cancelled": True}, True),
                         "In progress")
        for state, committed, status, label in (
                ("scheduled", True, "planned", "Scheduled"), ("empty", True, "planned", "Empty"),
                ("scheduled", False, "proposed", "Proposed"),
                ("planned", False, "proposed", "Proposed"),
                ("proposed", False, "proposed", "Proposed"),
                ("delivered", False, "delivered", "Proposed · Delivered")):
            with self.subTest(release=state, committed=committed):
                release = {"state": state, "committed": committed}
                self.assertEqual(module.release_status(release), status)
                self.assertEqual(module.release_label(ui, release), label)
        self.assertEqual(module.version_state({"integrated"}), "integrated")
        self.assertEqual(module.version_state({"integrated", "scheduled"}), "in_progress")

        def pick(*states):
            return module.selected_version(
                [{"version": str(i), "state": state} for i, state in enumerate(states)])

        for wanted in ("planned", "scheduled", "unknown", "in_progress"):
            self.assertEqual(pick("delivered", wanted), "1")
        self.assertEqual(pick("planned", "in_progress"), "1")
        self.assertEqual(pick("delivered", "integrated"), "0")
        self.assertIsNone(pick())

        bare = {"versions": [{"committed": True, "risks": [], "items": []}], "unscheduled": [],
                "decisions": [], "inventory": [], "horizon": None}
        self.assertEqual(module.present_statuses(bare), [])
        full = dict(bare, decisions=[1], inventory=[1], unscheduled=[{"state": "proposed"}],
                    versions=[{"committed": True, "risks": [1], "items": []}])
        self.assertEqual(module.present_statuses(full),
                         ["proposed", "decision", "risk", "inventory"])

        release = self.release(1, "One", "planned", True, [self.feature(1, "planned")],
                               ordinary_points=9.5)
        self.assertEqual(module.capacity_fact(release, ui, "en")[3],
                         "Reserve: 1 pts. Ordinary margin: 0 pts.")
        release.update(capacity_points=0, ordinary_points=2)
        self.assertEqual(module.effort_data(release, ui, "en"), ("2 planned", (0.0, 0.0, False)))
        self.assertEqual(module.release_steps({"items": []}, ui), [
            ("assess", "is-next", "Waiting"), ("commit", "", "Waiting"), ("build", "", "0 of 0"),
            ("integrate", "", "0 of 0"), ("publish", "", "0 of 0")])

        model = self.rich_model()
        empty = dict(model, versions=[], unscheduled=[], retired=[], decisions=[], inventory=[])
        self.assertIn("No versions recorded.", module.render_gates(empty, ui))
        only_idea = dict(empty, unscheduled=[self.feature(1, "proposed")])
        self.assertIn("Turn proposals into commitments", module.render_gates(only_idea, ui))
        pending = module.render_pending(empty, ui, "en")
        self.assertIn("Nothing open is recorded.", pending)
        self.assertTrue(pending.endswith("</section>"))
        self.assertIn("No committed version", module.render_brief(empty, ui, "en"))
        self.assertTrue(module.render_inventories(model, ui).endswith("</section></div>"))

        first = model["versions"][:1]
        committed = module.render_timeline(dict(model, versions=first), ui, "en")
        self.assertIn('id="rm-versions-title">Timeline</h2>', committed)
        self.assertNotIn("No delivery dates are set.", committed)
        first[0]["date"] = None
        self.assertIn("reserve. No delivery dates are set.</p>",
                      module.render_timeline(dict(model, versions=first), ui, "en"))
        report = dict(model["comparison"], added=[])
        del report["before_date"], report["after_date"]
        shown = module.render_comparison(dict(model, comparison=report), ui, "en")
        self.assertIn("dated No data and No data.", shown)
        self.assertIn("Added (0)</h3><ul role=\"list\"><li><span>None</span>", shown)

    def test_evidence_addresses_and_git_checks(self):
        from unittest import mock
        module = self.module()
        commit = "c" * 40
        hub = "https://github.com/example/atlas"
        lab = "https://gitlab.com/group/sub/atlas"
        cases = [
            (hub + ".git", "commit", commit, "verified", hub + "/commit/" + commit),
            (hub + "/", "tag", "rel/1.0+x", "verified", hub + "/releases/tag/rel/1.0+x"),
            (lab, "commit", commit, "verified", lab + "/-/commit/" + commit),
            (lab, "tag", "v1", "verified", lab + "/-/tags/v1"),
            (hub, "tag", "a b", "verified", None),
            (hub, "tag", "v1", "stale", None),
            ("https://user:s3cret@github.com/example/atlas", "commit", commit, "verified", None)]
        for repository, kind, ref, status, url in cases:
            with self.subTest(repository=repository, kind=kind, ref=ref):
                self.assertEqual(module.evidence_url(self.found(
                    status, kind, ref, repository=repository)), url)

        def check(entry, *answers):
            seen, replies = [], list(answers)

            def fake(args, accepted):
                seen.append((args[-1], accepted))
                return replies.pop(0).encode()

            with mock.patch.object(module.roadmap, "git", side_effect=fake):
                return module.check_evidence(entry, None), seen

        entry = self.found(None, "tag", "v1")
        name = "refs/tags/v1"
        looked = [(name + "^{object}", (0, 1, 128)), (name + "^{commit}", (0, 1, 128)),
                  ("HEAD", (0, 1))]
        self.assertEqual(check(entry, "o", commit, commit), (("verified", None), looked))
        self.assertEqual(check(entry, ""), (("absent", "the reference does not exist"), looked[:1]))
        self.assertEqual(check(entry, "o", "d" * 40)[0], (
            "stale", "the reference no longer resolves to the recorded commit"))
        self.assertEqual(check(entry, "o", commit, "")[0],
                         ("unverifiable", "the commit is not an ancestor of HEAD"))
        self.assertEqual(check(dict(entry, repository="x"))[0],
                         ("foreign", "the reference belongs to another repository"))
        self.assertEqual(check(dict(entry, kind="merge_request"))[0], (
            "unverifiable", "merge requests are not checked without network access"))
        with mock.patch.object(module.roadmap, "git", return_value=b"\xff\n"):
            self.assertEqual(module.git_line([], (0,)), "\ufffd")

    def test_templates_are_checked(self):
        from unittest import mock
        module = self.module()
        template, base = module.read_templates()
        self.assertFalse(template.endswith("\n"))
        source = module.BASE_TEMPLATE.read_text(encoding="utf-8")
        self.write("base.md", "```html\n<p></p>\n```\n" + source)
        with mock.patch.object(module, "BASE_TEMPLATE", self.repo / "base.md"):
            self.assertEqual(module.read_templates()[1], base)
        self.write("own.md", "no block\n")
        with mock.patch.object(module, "TEMPLATE", self.repo / "own.md"), \
                self.assertRaises(module.InputError) as caught:
            module.read_templates()
        self.assertEqual(str(caught.exception), "cannot read the templates: the roadmap template "
                         "needs exactly one html block")


class RoadmapBackLinkTest(RoadmapViewFixture):
    LINK = "../../roadmap-view/index.html#version-1.0.0"

    def plan_page(self, slug, *args, expected=0):
        self.write("back-template.md", "```html\n<!doctype html>\n<html><head></head>"
                   "<body>{{path}}{{rail}}</body></html>\n```\n")
        self.write("docs/plans/%s/plan.md" % slug,
                   "# Plan — Demo\n\nGate: Lite\n\n- Purpose / requirements: R0001 — deliver the result.\n")
        target = "docs/plans/%s/plan-view.html" % slug
        result = self.process([sys.executable, str(SCRIPTS / "plan_view.py"), "--template",
                               "back-template.md", *args, "docs/plans/" + slug, target])
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return (self.repo / target).read_text(encoding="utf-8")

    def adopt(self, slug="plan-0001", member=None):
        self.version("1.0.0")
        self.item("F-0001", "1.0.0", plan=slug)
        self.view["items"]["F-0001"]["plan"]["member"] = member
        self.plan(slug, "1.0.0", "Draft")

    def test_link_back_needs_a_view_and_only_its_datum_counts(self):
        self.adopt()
        self.save()
        self.assertNotIn(self.LINK, self.plan_page("plan-0001"))
        self.model()
        self.plan_page("plan-0001", "--check", expected=1)
        page = self.plan_page("plan-0001")
        self.assertIn(self.LINK, page)
        self.assertIn('<a href="%s">Roadmap</a>' % self.LINK, page)
        self.roadmap("estimate", id="F-0001", estimate={"units": 20})
        self.model()
        self.plan_page("plan-0001", "--check")

    def test_a_plan_no_version_covers_has_no_link(self):
        self.adopt()
        self.model()
        self.board("plan-0002", "Draft")
        self.assertNotIn("roadmap-view/", self.plan_page("plan-0002"))

    def test_member_uses_its_parent_plan(self):
        self.board("child", "Draft")
        self.write("docs/plans/parent/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "children": {"child": "F-0001"}}))
        self.adopt("parent", "child")
        self.model()
        self.write("docs/plans/child/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "parent": "parent"}))
        self.assertIn(self.LINK, self.plan_page("child"))
        self.reset()
        self.adopt("child")
        self.model()
        self.write("docs/plans/child/initiative.json", json.dumps(
            {"schema": "tackle-initiative/1", "parent": "parent"}))
        self.assertIn(self.LINK, self.plan_page("child"))

    def test_a_broken_initiative_file_leaves_the_link_of_the_plan_itself(self):
        sys.dont_write_bytecode = True
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import plan_view
        self.write("docs/roadmap-view/index.html",
                   '<article data-release="1.0.0" data-plans="alpha parent">')
        plans = self.repo / "docs/plans"
        for broken in ("not json", "[]", "{}"):
            with self.subTest(initiative=broken):
                self.write("docs/plans/alpha/initiative.json", broken)
                self.write("docs/plans/child/initiative.json", broken)
                self.assertEqual(plan_view.roadmap_link(plans / "alpha"), self.LINK)
                self.assertIsNone(plan_view.roadmap_link(plans / "child"))
        self.write("docs/plans/child/initiative.json", '{"parent": "parent"}')
        self.assertEqual(plan_view.roadmap_link(plans / "child"), self.LINK)
        (self.repo / "docs/roadmap-view/index.html").unlink()
        self.assertIsNone(plan_view.roadmap_link(plans / "alpha"))

    def test_the_link_is_recorded_only_when_there_is_one(self):
        import html

        def recorded():
            page = self.plan_page("plan-0001")
            found = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', page)
            return json.loads(html.unescape(found.group(1)))["inputs"]

        self.adopt()
        self.save()
        self.assertNotIn("roadmap link", recorded())
        self.model()
        self.assertEqual(recorded()["roadmap link"], self.LINK)


if __name__ == "__main__":
    unittest.main()
