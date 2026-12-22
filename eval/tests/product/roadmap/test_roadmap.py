import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / "skills" / "tackle" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import roadmap


class RoadmapCoreTests(unittest.TestCase):
    def setUp(self):
        self.current = None

    def change(self, action, **fields):
        request = {
            "expected_revision": self.current["revision"] if self.current else 0,
            "reason": "test",
            **fields,
        }
        self.current = roadmap.mutate(action, request, self.current)
        return self.current

    def rejected(self, action, **fields):
        before = copy.deepcopy(self.current)
        request = {
            "expected_revision": self.current["revision"] if self.current else 0,
            "reason": "test",
            **fields,
        }
        with self.assertRaises(roadmap.Error):
            roadmap.mutate(action, request, self.current)
        self.assertEqual(self.current, before)

    def create_versions(self):
        self.change("create", id="roadmap")
        self.change("version", version="1.2.0", kind="minor")
        self.change("version", version="1.3.0", kind="minor")

    def test_movement_and_capacity_boundary(self):
        self.create_versions()
        self.change("add", id="busqueda", title="Busqueda", kind="feature",
                    estimate={"units": 50}, source={"id": "plan", "revision": 1},
                    target="1.2.0")
        prior = self.current
        unchanged = copy.deepcopy(prior)
        versions = roadmap.derived(prior)["versions"]
        self.assertEqual((versions["1.2.0"]["ordinary_units"],
                          versions["1.3.0"]["ordinary_units"]), (50, 0))
        self.change("move", id="busqueda", target="1.3.0")
        self.assertEqual(prior, unchanged)
        versions = roadmap.derived(self.current)["versions"]
        self.assertEqual((versions["1.2.0"]["ordinary_units"],
                          versions["1.3.0"]["ordinary_units"]), (0, 50))
        self.change("version", version="1.2.0", capacity_units=51)
        self.change("add", id="fits", title="Fits", kind="feature",
                    estimate={"units": 45}, target="1.2.0")
        self.rejected("add", id="extra", title="Extra", kind="feature",
                      estimate={"units": 1}, target="1.2.0")
        self.change("add", id="extra", title="Extra", kind="feature",
                    estimate={"units": 1}, target="1.2.0", decision="accept")
        version = roadmap.derived(self.current)["versions"]["1.2.0"]
        self.assertEqual(version["reserve_scaled_units"], 51)
        self.assertEqual(version["ordinary_excess_scaled_units"], 1)

    def test_validation_boundaries(self):
        for value in (True, False, -1, 1.0, "1", None):
            with self.subTest(value=value), self.assertRaises(roadmap.Error):
                roadmap.uint(value, "number")
        self.assertEqual(roadmap.uint(0, "number"), 0)
        for value in ("01.2.3", "1.2", "1.2.3-beta", 123):
            with self.subTest(version=value), self.assertRaises(roadmap.Error):
                roadmap.ver(value)
        for value in ("", "../x", "a/b", "a" * 129, None):
            with self.subTest(identifier=value), self.assertRaises(roadmap.Error):
                roadmap.ident(value)
        for value in ("2024-02-30", "2024-2-01", 1):
            with self.subTest(date=value), self.assertRaises(roadmap.Error):
                roadmap.date(value)
        self.assertEqual(roadmap.date("2024-02-29"), "2024-02-29")
        for value in (
            {}, {"units": True}, {"units": -1}, {"units": 1, "tasks": []},
            {"tasks": []}, {"tasks": [{"work": 0, "verification": 1, "review": 1}]},
            {"tasks": [{"work": 1, "verification": 4, "review": 1}]},
            {"tasks": [{"work": 1, "verification": 1, "review": True}]},
        ):
            with self.subTest(estimate=value), self.assertRaises(roadmap.Error):
                roadmap.estimate(value)
        tasks = {"tasks": [
            {"work": 1, "verification": 2, "review": 3},
            {"work": 3, "verification": 1, "review": 1},
        ]}
        self.assertEqual(roadmap.amount(roadmap.estimate(tasks)), 110)
        self.assertIsNone(roadmap.amount(None))
        for text in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":{"a":1,"a":2}}'):
            with self.subTest(text=text), self.assertRaises(roadmap.Error):
                roadmap.decode(io.StringIO(text))

    def test_load_limits_decisions_and_blockers(self):
        self.change("create", id="r")
        for name, kind, capacity in (
            ("1.0.1", "patch", 150),
            ("1.1.0", "minor", 600),
            ("2.0.0", "major", 1200),
        ):
            self.change("version", version=name, kind=kind)
            self.assertEqual(self.current["versions"][name]["capacity_units"], capacity)
        self.change("version", version="1.0.1", capacity_units=100, date="2027-01-01")
        self.change("add", id="ordinary", title="Ordinary", kind="feature",
                    estimate={"units": 90}, target="1.0.1")
        self.change("add", id="blocker", title="Blocker", kind="obligation",
                    estimate={"units": 10}, target="1.0.1", blocker=True)
        load = roadmap.derived(self.current)["versions"]["1.0.1"]
        self.assertEqual(load, {
            "capacity_units": 100,
            "reserve_scaled_units": 100,
            "ordinary_units": 90,
            "blocker_units": 10,
            "total_known_units": 100,
            "ordinary_limit_scaled_units": 900,
            "ordinary_excess_scaled_units": 0,
            "total_excess_units": 0,
            "scaled_unit_divisor": 10,
            "incomplete_items": [],
            "delivery_date_missing": False,
        })
        self.rejected("estimate", id="ordinary", estimate={"units": 91})
        self.change("estimate", id="ordinary", estimate={"units": 91}, decision="accept")
        load = roadmap.derived(self.current)["versions"]["1.0.1"]
        self.assertEqual(load["ordinary_excess_scaled_units"], 10)
        self.assertEqual(load["total_excess_units"], 1)
        self.rejected("add", id="unknown", title="Unknown", kind="fix", target="1.0.1")
        try:
            roadmap.mutate("add", {
                "expected_revision": self.current["revision"], "reason": "test",
                "id": "unknown", "title": "Unknown", "kind": "fix", "target": "1.0.1",
            }, self.current)
        except roadmap.Error as exc:
            details = json.loads(str(exc).split(": ", 1)[1])
            self.assertEqual(details["version"], "1.0.1")
            self.assertEqual(details["load"]["incomplete_items"], ["unknown"])
            self.assertEqual(set(details["alternatives"]),
                             {"move work", "change capacity", "accept excess or uncertainty"})
        else:
            self.fail("unknown estimate requires a decision")
        self.change("add", id="unknown", title="Unknown", kind="fix",
                    target="1.0.1", decision="accept uncertainty")
        self.assertEqual(roadmap.derived(self.current)["versions"]["1.0.1"]
                         ["incomplete_items"], ["unknown"])
        self.rejected("link", plan_id="p", version="1.0.1",
                      revision=1, linked=True)
        self.change("link", plan_id="p", version="1.0.1",
                    revision=2, linked=True, decision="accept")
        self.rejected("link", plan_id="p", version="1.0.1",
                      revision=2, linked=True, decision="accept")
        self.change("link", plan_id="p", version="1.0.1", revision=2, linked=False)
        self.assertEqual(self.current["plan_links"], [])

    def test_dependencies_retirement_and_movement(self):
        self.create_versions()
        self.change("add", id="dependency", title="Dependency", kind="fix",
                    estimate={"units": 10}, target="1.3.0")
        self.change("add", id="busqueda", title="Busqueda", kind="feature",
                    source={"id": "plan", "revision": 1}, dependencies=["dependency"],
                    estimate={"units": 50}, target="1.2.0")
        self.change("link", plan_id="plan", version="1.2.0", revision=2, linked=True)
        before = copy.deepcopy(self.current)
        derived = roadmap.derived(before)
        self.assertEqual(derived["versions"]["1.2.0"]["ordinary_units"], 50)
        self.assertEqual(derived["versions"]["1.3.0"]["ordinary_units"], 10)
        self.assertEqual([(w["item"], w["dependency"]) for w in derived["warnings"]],
                         [("busqueda", "dependency")])
        self.rejected("dependencies", id="dependency", dependencies=["busqueda"])
        self.rejected("dependencies", id="busqueda", dependencies=["missing"])
        self.rejected("retire", id="dependency")
        self.change("move", id="busqueda", target="1.3.0")
        after = roadmap.derived(self.current)
        self.assertEqual(after["versions"]["1.2.0"]["ordinary_units"], 0)
        self.assertEqual(after["versions"]["1.3.0"]["ordinary_units"], 60)
        self.assertEqual(after["warnings"], [])
        self.assertEqual(self.current["plan_links"], before["plan_links"])
        self.assertEqual(self.current["items"]["busqueda"]["source"],
                         before["items"]["busqueda"]["source"])
        self.change("schedule", id="busqueda", target=None)
        self.assertEqual(roadmap.derived(self.current)["unscheduled_items"], ["busqueda"])
        self.change("dependencies", id="busqueda", dependencies=[])
        self.change("retire", id="dependency")
        self.assertTrue(self.current["items"]["dependency"]["retired"])
        self.assertIsNone(self.current["items"]["dependency"]["target"])
        self.rejected("move", id="dependency", target="1.2.0")
        self.change("schedule", id="busqueda", target="1.2.0")
        self.assertEqual(self.current["items"]["busqueda"]["target"], "1.2.0")

    def test_invalid_mutations_and_snapshot_types(self):
        self.create_versions()
        self.rejected("create", id="another")
        self.rejected("version", version="1.4.0", kind="other")
        self.rejected("version", version="1.4.0", kind="patch", capacity_units=True)
        self.rejected("add", id="x", title="X", kind="feature", blocker=1)
        self.rejected("add", id="x", title="X", kind="feature", target="9.9.9")
        self.rejected("add", id="x", title="X", kind="feature", dependencies=["x", "x"])
        self.rejected("add", id="x", title="X", kind="feature", extra=1)
        self.rejected("move", id="missing", target=None)
        self.rejected("unknown")
        self.rejected("version", expected_revision=0, version="1.4.0", kind="patch")
        self.rejected("version", expected_revision=True, version="1.4.0", kind="patch")
        self.rejected("version", reason="", version="1.4.0", kind="patch")
        self.change("add", id="x", title="X", kind="feature")
        self.rejected("add", id="x", title="X", kind="feature")
        for key, value in (("revision", True), ("previous_revision", True),
                           ("versions", []), ("items", []), ("plan_links", {})):
            snapshot = copy.deepcopy(self.current)
            snapshot[key] = value
            with self.subTest(key=key), self.assertRaises(roadmap.Error):
                roadmap.validate(snapshot, self.current["revision"])

    def test_primitive_validation_context(self):
        cases = [
            (roadmap.obj, ([], {"x"}), None),
            (roadmap.obj, ({"x": 1}, set()), None),
            (roadmap.obj, ({}, {"x"}, {"x"}), None),
            (roadmap.string, (" ", "title"), "title"),
            (roadmap.string, (7, "title"), "title"),
            (roadmap.ident, ("bad id",), None),
            (roadmap.ver, ("1.02.3",), None),
            (roadmap.uint, (True, "count"), "count"),
            (roadmap.uint, ("1", "count"), "count"),
            (roadmap.uint, (1, "count", 2), "count"),
            (roadmap.estimate, ({},), None),
            (roadmap.estimate, ({"units": -1},), "estimate units"),
            (roadmap.estimate, ({"tasks": []},), None),
            (roadmap.estimate, ({"tasks": [
                {"work": 4, "verification": 1, "review": 1}
            ]},), "work"),
            (roadmap.dependencies, ("a",), None),
            (roadmap.dependencies, (["a", "a"],), None),
        ]
        for function, args, field in cases:
            with self.subTest(function=function.__name__, args=args):
                with self.assertRaises(roadmap.Error) as caught:
                    function(*args)
                message = str(caught.exception)
                self.assertTrue(message.strip())
                if field:
                    self.assertIn(field, message)
                if function is roadmap.string:
                    self.assertIn("string", message.lower())
                    self.assertTrue(
                        any(word in message.lower() for word in ("nonempty", "empty", "blank"))
                    )
                if function is roadmap.estimate and field == "estimate units":
                    self.assertIn("integer", message.lower())
                    self.assertIn("0", message)
                if function is roadmap.estimate and field == "work":
                    self.assertIn("1", message)
                    self.assertIn("3", message)

        self.assertEqual(roadmap.uint(2, "count", 2), 2)

    def test_date_validation(self):
        for value in ("", " ", 42, "2023-02-29", "2024-13-01",
                      "20240229", "2024-2-29"):
            with self.subTest(value=value):
                with self.assertRaises(roadmap.Error) as caught:
                    roadmap.date(value)
                message = str(caught.exception)
                self.assertTrue(message.strip())
                self.assertIn("date", message.lower())
        for value in (None, "2024-02-29", "2023-12-31"):
            with self.subTest(value=value):
                self.assertEqual(roadmap.date(value), value)

    def test_decode_rejects_duplicates_and_constants(self):
        for text in (
            '{"key": 1, "key": 2}',
            '{"outer": {"key": 1, "key": 2}}',
            '{"value": NaN}',
            '[Infinity]',
            '[-Infinity]',
        ):
            with self.subTest(text=text):
                with self.assertRaises(roadmap.Error) as caught:
                    roadmap.decode(io.StringIO(text))
                message = str(caught.exception)
                self.assertTrue(message.strip())
                if '"key": 1, "key": 2' in text:
                    self.assertIn("duplicate", message.lower())
                    self.assertIn("key", message.lower())
        for text, expected in (
            ('{"a": 1, "b": {"a": 2}}', {"a": 1, "b": {"a": 2}}),
            ('[null, true, 1.5]', [None, True, 1.5]),
        ):
            with self.subTest(text=text):
                self.assertEqual(roadmap.decode(io.StringIO(text)), expected)

    def test_validate_snapshot_boundaries(self):
        base = {
            "schema": "tackle-roadmap/1",
            "id": "roadmap",
            "revision": 2,
            "previous_revision": 1,
            "date": "2026-01-01",
            "reason": "test",
            "decision": None,
            "versions": {
                "1.0.0": {"kind": "major", "capacity_units": 10, "date": "2026-01-01"},
            },
            "items": {
                "a": {
                    "title": "A", "kind": "feature",
                    "source": {"id": "source", "revision": 1},
                    "dependencies": ["b"], "estimate": None,
                    "target": "1.0.0", "blocker": False, "retired": False,
                },
                "b": {
                    "title": "B", "kind": "fix", "source": None,
                    "dependencies": [], "estimate": None,
                    "target": None, "blocker": False, "retired": False,
                },
            },
            "plan_links": [{"plan_id": "plan", "version": "1.0.0", "revision": 1}],
        }

        def set_path(obj, path, value):
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value

        for link_revision in (1, 2):
            with self.subTest(valid_link_revision=link_revision):
                snapshot = copy.deepcopy(base)
                snapshot["plan_links"][0]["revision"] = link_revision
                roadmap.validate(snapshot, 2)
                result = roadmap.output(snapshot)
                self.assertIn(
                    {"plan_id": "plan", "version": "1.0.0", "revision": link_revision},
                    result["plan_links"],
                )

        cases = [
            (("schema",), "wrong", ()),
            (("id",), "", ()),
            (("revision",), 3, ()),
            (("revision",), True, ()),
            (("previous_revision",), None, ()),
            (("previous_revision",), True, ()),
            (("date",), "", ("date",)),
            (("date",), "not-a-date", ("date",)),
            (("reason",), "", ("reason",)),
            (("decision",), "", ("decision",)),
            (("versions",), [], ()),
            (("items",), [], ()),
            (("plan_links",), {}, ()),
            (("versions", "1.0.0", "kind"), "unknown", ()),
            (("versions", "1.0.0", "capacity_units"), True, ("capacity",)),
            (("versions", "1.0.0", "capacity_units"), -1, ("capacity",)),
            (("versions", "1.0.0", "date"), "not-a-date", ("date",)),
            (("items", "a", "title"), "", ("title",)),
            (("items", "a", "kind"), "unknown", ()),
            (("items", "a", "source", "id"), "", ()),
            (("items", "a", "source", "revision"), 0, ("source revision",)),
            (("items", "a", "source", "revision"), True, ("source revision",)),
            (("items", "a", "dependencies"), ["missing"], ("unknown dependency", "missing")),
            (("items", "b", "dependencies"), ["a"], ("cycle",)),
            (("items", "b", "retired"), True, ("retired", "b")),
            (("items", "a", "blocker"), 1, ()),
            (("items", "a", "retired"), 1, ()),
            (("items", "a", "retired"), True, ()),
            (("items", "a", "target"), "2.0.0", ()),
            (("plan_links", 0, "plan_id"), "", ()),
            (("plan_links", 0, "version"), "2.0.0", ()),
            (("plan_links", 0, "revision"), 0, ("link revision",)),
            (("plan_links", 0, "revision"), True, ("link revision",)),
            (("plan_links", 0, "revision"), 3, ("future revision",)),
            (("plan_links",), [base["plan_links"][0], base["plan_links"][0]], ()),
        ]
        for path, value, expected in cases:
            with self.subTest(path=path, value=value):
                snapshot = copy.deepcopy(base)
                set_path(snapshot, path, copy.deepcopy(value))
                with self.assertRaises(roadmap.Error) as caught:
                    roadmap.validate(snapshot, 2)
                diagnostic = str(caught.exception)
                self.assertTrue(diagnostic.strip())
                for text in expected:
                    self.assertIn(text, diagnostic.lower())

    def test_mutate_rejections(self):
        def reject(action, request, current, context=None):
            before = copy.deepcopy(current)
            with self.assertRaises(roadmap.Error) as caught:
                roadmap.mutate(action, request, current)
            message = str(caught.exception)
            self.assertTrue(message.strip())
            if context:
                self.assertIn(context, message)
            self.assertEqual(current, before)

        reject("create", None, None)
        for request, context in [
            ({"expected_revision": -1, "reason": "test"}, "expected_revision"),
            ({"expected_revision": 0, "reason": ""}, "reason"),
            ({"expected_revision": 0, "reason": "test", "decision": ""}, "decision"),
            ({"expected_revision": 1, "reason": "test", "decision": ""}, "decision"),
        ]:
            reject("create", request, None, context)
        reject("version", {"expected_revision": 0, "reason": "test"}, None)
        self.create_versions()
        self.change("add", id="item", title="Item", kind="feature")
        self.change("retire", id="item")
        base = {"expected_revision": self.current["revision"], "reason": "test"}
        link = {"plan_id": "plan", "version": "1.2.0", "revision": 1}
        cases = [
            ("create", {"id": "other"}, None),
            ("unknown-action", {}, None),
            ("version", {"version": "1.4.0", "kind": "invalid"}, None),
            ("version", {"version": "1.4.0", "kind": "minor", "capacity_units": -1}, "capacity"),
            ("add", {"id": "item", "title": "Duplicate", "kind": "feature"}, None),
            ("move", {"id": "missing", "target": "1.2.0"}, None),
            ("schedule", {"id": "item", "target": "1.2.0"}, None),
            ("link", {**link, "revision": 0, "linked": True}, "revision"),
            ("link", {**link, "revision": self.current["revision"] + 1, "linked": True}, None),
            ("link", {**link, "version": "9.9.9", "linked": True}, None),
            ("link", {**link, "linked": "yes"}, None),
            ("link", {**link, "linked": False}, None),
        ]
        for action, fields, context in cases:
            with self.subTest(action=action, fields=fields):
                reject(action, {**base, **fields}, self.current, context)
        self.change("link", **link, linked=True)
        reject("link", {"expected_revision": self.current["revision"],
                        "reason": "test", **link, "linked": True}, self.current)

    def test_version_edits_and_incomplete_scheduling(self):
        self.create_versions()
        self.change("version", version="1.2.0", date="2030-01-02", capacity_units=321)
        self.change("version", version="1.2.0", capacity_units=456)
        self.assertEqual(self.current["versions"]["1.2.0"]["date"], "2030-01-02")
        self.change("version", version="1.2.0", date="2030-02-03")
        self.assertEqual(self.current["versions"]["1.2.0"]["capacity_units"], 456)
        self.change("add", id="dep", title="Dependency", kind="feature")
        self.change("add", id="item", title="Item", kind="feature",
                    source={"id": "source", "revision": 1}, dependencies=["dep"])
        self.assertEqual(self.current["items"]["item"]["source"],
                         {"id": "source", "revision": 1})
        for action, target in [("schedule", "1.2.0"), ("move", "1.3.0")]:
            with self.subTest(action=action):
                self.rejected(action, id="item", target=target)
                self.change(action, id="item", target=target, decision="accept uncertainty")
                self.assertEqual(self.current["items"]["item"]["target"], target)
                self.assertEqual(self.current["decision"], "accept uncertainty")
                warnings = roadmap.derived(self.current)["warnings"]
                self.assertTrue(any(w.get("item") == "item" and
                                    w.get("dependency") == "dep" and
                                    isinstance(w.get("message"), str) and
                                    w["message"].strip() for w in warnings))

    def test_link_at_current_revision(self):
        self.create_versions()
        revision = self.current["revision"]
        link = {"plan_id": "plan", "version": "1.2.0", "revision": revision}
        self.change("link", **link, linked=True)
        self.assertIn(link, self.current["plan_links"])
        self.rejected("link", plan_id="future", version="1.2.0",
                      revision=self.current["revision"] + 1, linked=True)
        self.change("link", **link, linked=False)
        self.assertNotIn(link, self.current["plan_links"])


class RoadmapGitTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.root = Path(self.tempdir.name)
        self.env = os.environ.copy()
        self.env.pop("GIT_INDEX_FILE", None)
        self.env.pop("GIT_INDEX_VERSION", None)
        self.env.update({
            "HOME": self.tempdir.name,
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
        })
        self.git("init", "-q")

    def git(self, *args, check=True):
        return subprocess.run(
            ["git", *args], cwd=self.root, env=self.env, check=check,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def command(self, *args, data=None, ok=True):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPTS / "roadmap.py"), *args],
            cwd=self.root, env=self.env, input=data, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return json.loads(result.stdout if ok else result.stderr)

    def mutate(self, action, expected_revision, ok=True, **fields):
        return self.command(
            action, ok=ok,
            data=json.dumps({
                "expected_revision": expected_revision, "reason": "test", **fields,
            }),
        )

    def test_cli_history_visibility_and_concurrent_writers(self):
        from concurrent.futures import ThreadPoolExecutor

        self.assertIsNone(self.command("show"))
        created = self.mutate("create", 0, id="r")
        self.assertEqual(created["revision"], 1)
        version = self.mutate("version", 1, version="1.2.0", kind="minor")
        self.assertEqual(version["previous_revision"], 1)
        comparison = self.command("compare", "1", "2")
        self.assertEqual(comparison["before"]["revision"], 1)
        self.assertEqual(comparison["after"]["versions"]["1.2.0"]["capacity_units"], 600)
        self.assertEqual(self.command("show", "--revision", "1")["id"], "r")
        self.command("version", data=json.dumps({
            "expected_revision": 1, "reason": "stale",
            "version": "1.3.0", "kind": "minor",
        }), ok=False)
        self.command(
            "add",
            data='{"expected_revision":2,"expected_revision":2,"reason":"x"}',
            ok=False,
        )

        history = self.root / "docs" / "roadmap"
        latest = history / "2.json"
        original = latest.read_bytes()
        latest.write_text('{"duplicate":1,"duplicate":2}', encoding="utf-8")
        self.command("show", ok=False)
        latest.write_bytes(original)
        (history / "4.json").write_text("{}", encoding="utf-8")
        self.command("show", ok=False)
        (history / "4.json").unlink()
        (history / ".roadmap-crash").write_text("ignored", encoding="utf-8")
        self.assertEqual(self.command("show")["revision"], 2)

        latest.chmod(0o444)
        history.chmod(0o555)
        try:
            self.assertEqual(self.command("show")["revision"], 2)
            self.assertEqual(
                self.command("compare", "1", "2")["before"]["revision"], 1
            )
        finally:
            history.chmod(0o755)
            latest.chmod(0o644)

        ignore = self.root / ".gitignore"
        ignore.write_text("docs/plans/\n", encoding="utf-8")
        self.command("show", ok=False)
        ignore.write_text("docs/plans/\ndocs/roadmap/\n", encoding="utf-8")
        self.assertEqual(self.command("show")["revision"], 2)
        self.git("add", "-f", "docs/roadmap/1.json")
        self.command("show", ok=False)
        self.git("reset", "-q", "--", "docs/roadmap/1.json")
        ignore.write_text("docs/roadmap/2.json\n", encoding="utf-8")
        self.command("show", ok=False)
        ignore.write_text("", encoding="utf-8")

        payloads = [
            json.dumps({
                "expected_revision": 2, "reason": "race",
                "version": name, "kind": "minor",
            })
            for name in ("1.3.0", "1.4.0")
        ]

        def run_writer(payload):
            return subprocess.run(
                [sys.executable, "-I", "-B", str(SCRIPTS / "roadmap.py"), "version"],
                cwd=self.root, env=self.env, input=payload, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(run_writer, payloads))

        self.assertEqual(sorted(result.returncode for result in results), [0, 1])
        for result in results:
            parsed = json.loads(
                result.stdout if result.returncode == 0 else result.stderr
            )
            self.assertIn("revision" if result.returncode == 0 else "error", parsed)
        self.assertEqual(self.command("show")["revision"], 3)
        self.assertEqual(self.command("show", "--revision", "2")["revision"], 2)

    def test_private_snapshot_temp_must_be_ignored(self):
        (self.root / ".gitignore").write_text(
            "/docs/plans/\n/docs/roadmap/*.json\n", encoding="utf-8"
        )
        self.assertEqual(
            self.git("check-ignore", "-q", "--", "docs/plans/plan.md",
                     check=False).returncode, 0
        )
        self.assertEqual(
            self.git("check-ignore", "-q", "--", "docs/roadmap/1.json",
                     check=False).returncode, 0
        )
        self.assertEqual(
            self.git("check-ignore", "-q", "--", "docs/roadmap/.roadmap-probe",
                     check=False).returncode, 1
        )

        self.mutate("create", 0, ok=False, id="private-roadmap")
        storage = self.root / "docs" / "roadmap"
        if storage.exists():
            self.assertFalse(any(p.is_file() and p.stat().st_size
                                 for p in storage.rglob("*")))

    def test_markdown_only_private_plan_rejects_public_roadmap(self):
        (self.root / ".gitignore").write_text(
            "/docs/plans/*.md\n", encoding="utf-8"
        )
        plans = self.root / "docs" / "plans"
        plans.mkdir(parents=True)
        (plans / "plan.md").write_text("private plan\n", encoding="utf-8")
        self.assertEqual(
            self.git("check-ignore", "-q", "--", "docs/plans/plan.md",
                     check=False).returncode, 0
        )
        self.assertEqual(
            self.git("check-ignore", "-q", "--", "docs/roadmap/1.json",
                     check=False).returncode, 1
        )

        self.mutate("create", 0, ok=False, id="private-roadmap")
        self.assertFalse((self.root / "docs" / "roadmap" / "1.json").exists())

        (self.root / ".gitignore").write_text(
            "/docs/plans/*.md\n/docs/roadmap/\n", encoding="utf-8"
        )
        self.mutate("create", 0, id="private-roadmap")
        roadmap = self.command("show")
        self.assertEqual(roadmap["revision"], 1)
        self.assertEqual(roadmap["id"], "private-roadmap")

    def test_link_requires_decision_for_pinned_revision_load(self):
        self.mutate("create", 0, id="roadmap")
        self.mutate("version", 1, version="1.2.0", kind="minor")
        self.mutate(
            "add", 2, id="item", title="Unestimated", kind="feature",
            target="1.2.0", decision="accept uncertainty",
        )
        self.mutate("estimate", 3, id="item", estimate={"units": 10})

        pinned = self.command("show", "--revision", "3")
        current = self.command("show")
        self.assertEqual(
            pinned["load"]["versions"]["1.2.0"]["incomplete_items"], ["item"]
        )
        self.assertEqual(
            current["load"]["versions"]["1.2.0"]["incomplete_items"], []
        )
        self.assertEqual(current["revision"], 4)

        link = {
            "plan_id": "plan", "version": "1.2.0",
            "revision": 3, "linked": True,
        }
        self.mutate("link", 4, ok=False, **link)
        self.assertEqual(self.command("show")["revision"], 4)
        result = self.mutate(
            "link", 4, decision="accept pinned uncertainty", **link
        )
        self.assertEqual(result["revision"], 5)
        self.assertIn(
            {"plan_id": "plan", "version": "1.2.0", "revision": 3},
            result["plan_links"],
        )

    def _enter_repo(self):
        from unittest.mock import patch
        old = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, old)
        environment = patch.dict(os.environ, self.env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    def _assert_storage_error(self, call, *clues):
        with self.assertRaises(roadmap.Error) as caught:
            call()
        message = str(caught.exception).strip()
        self.assertTrue(message)
        for clue in clues:
            self.assertIn(str(clue), message)
        if len(clues) == 1:
            self.assertTrue(message.replace(str(clues[0]), "").strip(" :.-"))

    def test_plan_visibility(self):
        self._enter_repo()
        plans = self.root / "docs/plans"
        plans.mkdir(parents=True)
        ignore = self.root / ".gitignore"
        revision = Path("docs/roadmap/1.json")
        markers = [plans / name for name in
                   ("plan.md", "task-board.md", "example/plan.md",
                    "example/task-board.md")]
        markers[2].parent.mkdir()
        for present in ((markers[0],), (markers[3],), tuple(markers)):
            for marker in markers:
                marker.unlink(missing_ok=True)
            for marker in present:
                marker.write_text("synthetic")
            for rules in ("/docs/plans/\n/docs/roadmap/\n", ""):
                ignore.write_text(rules)
                self.assertEqual(roadmap.names(), [])
        for omitted in markers:
            with self.subTest(omitted=omitted):
                ignore.write_text("".join(
                    "/" + str(marker.relative_to(self.root)) + "\n"
                    for marker in markers if marker != omitted))
                self._assert_storage_error(
                    roadmap.names, "inconsistent", "visibility")
        for marker in markers:
            marker.unlink()
        for filename in ("plan.md", "task-board.md"):
            with self.subTest(probe=filename):
                ignore.write_text("/docs/plans/*/" + filename + "\n")
                self._assert_storage_error(
                    lambda: roadmap.visibility([revision]), "visibility", revision)
        ignore.write_text("/docs/plans/\n/docs/roadmap/\n")
        store = self.root / "docs/roadmap"
        store.mkdir()
        (store / "1.json").write_text("{}")
        self.assertEqual(roadmap.names(), [revision])

    def test_plan_links_and_tracked_files(self):
        self._enter_repo()
        plans = self.root / "docs/plans"
        plans.mkdir(parents=True)
        (self.root / ".gitignore").write_text(
            "/docs/plans/\n/docs/roadmap/\n")
        for name in (".hidden", "heldout", "variants"):
            (plans / name).symlink_to("missing")
        self.assertEqual(roadmap.names(), [])
        link = plans / "unrelated"
        link.symlink_to("missing")
        self._assert_storage_error(roadmap.names, "symbolic link", "unrelated")
        link.unlink()
        marker = plans / "plan.md"
        marker.write_text("synthetic")
        self.git("add", "-f", "docs/plans/plan.md")
        self._assert_storage_error(roadmap.names, "tracked files")

    def test_plan_storage(self):
        self._enter_repo()
        plans = self.root / "docs/plans"
        plans.parent.mkdir(parents=True, exist_ok=True)
        (self.root / ".gitignore").write_text(
            "/docs/plans/\n/docs/roadmap/\n")
        plans.write_text("not a directory")
        self._assert_storage_error(roadmap.names, "plans", "directory")
        plans.unlink()
        plans.mkdir()
        for relative in ("plan.md", "example/task-board.md"):
            with self.subTest(marker=relative):
                marker = plans / relative
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.mkdir()
                self._assert_storage_error(roadmap.names, "invalid", relative)
                marker.rmdir()
        store = self.root / "docs/roadmap"
        store.write_text("not a directory")
        self._assert_storage_error(roadmap.names, "roadmap", "directory")
        store.unlink()
        store.mkdir()
        for name, clues in (("01.json", ("invalid", "01.json")),
                            ("2.json", ("revision", "gap"))):
            with self.subTest(entry=name):
                entry = store / name
                entry.write_text("{}")
                self._assert_storage_error(roadmap.names, *clues)
                entry.unlink()
        entry = store / "1.json"
        entry.mkdir()
        self._assert_storage_error(roadmap.names, "invalid", "1.json")
        entry.rmdir()
        entry.symlink_to("missing")
        self._assert_storage_error(roadmap.names, "symbolic link", "1.json")

    def test_cli_help(self):
        import re
        from contextlib import redirect_stderr, redirect_stdout
        from unittest import mock

        commands = {
            "create": ("id",),
            "version": ("version", "kind", "capacity_units", "date"),
            "add": ("id", "title", "kind", "dependencies", "estimate", "target"),
            "move": ("id", "target"),
            "schedule": ("id", "target"),
            "retire": ("id",),
            "dependencies": ("id", "dependencies"),
            "estimate": ("id", "estimate"),
            "link": ("plan_id", "version", "revision", "linked"),
            "show": ("--revision",),
            "compare": ("before", "after"),
        }

        def help_for(*args):
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.dict(os.environ, {"COLUMNS": "120"}), \
                    mock.patch.object(sys, "argv", ["roadmap.py", *args]), \
                    redirect_stdout(stdout), redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as exit_code:
                    roadmap.main()
            return exit_code.exception.code, stdout.getvalue(), stderr.getvalue()

        code, text, _ = help_for("--help")
        self.assertEqual(code, 0)
        for name, hints in commands.items():
            with self.subTest(command=name):
                self.assertRegex(
                    text, r"(?m)^[ \t]+" + re.escape(name) + r"[ \t]+\S[^\n]*$"
                )
                code, detail, _ = help_for(name, "--help")
                self.assertEqual(code, 0)
                fields = hints if name in ("show", "compare") else (
                    *hints, "expected_revision", "reason"
                )
                for field in fields:
                    self.assertRegex(
                        detail, r"(?<![\w-])" + re.escape(field) + r"(?![\w-])"
                    )
        code, _, error = help_for()
        self.assertEqual(code, 2)
        self.assertTrue(error.strip())

    def test_snapshot_identity_and_pinned_version(self):
        self.mutate("create", 0, id="roadmap")
        self.mutate("version", 1, version="1.2.0", kind="minor")

        def assert_error(operation):
            before = set((self.root / "docs" / "roadmap").glob("*.json"))
            error = operation()
            self.assertIsInstance(error.get("error"), str)
            self.assertTrue(error["error"].strip())
            self.assertEqual(
                before, set((self.root / "docs" / "roadmap").glob("*.json"))
            )

        assert_error(lambda: self.command("show", "--revision", "3", ok=False))
        for revision in (3, 1):
            with self.subTest(revision=revision):
                assert_error(lambda: self.mutate(
                    "link", 2, ok=False, plan_id="plan", version="1.2.0",
                    revision=revision, linked=True,
                ))

        second = self.root / "docs" / "roadmap" / "2.json"
        snapshot = json.loads(second.read_text())
        snapshot["id"] = "different-roadmap"
        second.write_text(json.dumps(snapshot))
        assert_error(lambda: self.mutate(
            "link", 2, ok=False, plan_id="plan", version="1.2.0",
            revision=2, linked=True,
        ))

    def test_link_rejects_concurrent_snapshot_id_change(self):
        from contextlib import redirect_stderr, redirect_stdout
        from unittest import mock

        self.mutate("create", 0, id="roadmap")
        self.mutate("version", 1, version="1.2.0", kind="minor")
        self.mutate("version", 2, version="1.3.0", kind="minor")
        self._enter_repo()
        real_load = roadmap.load

        def changed_load(paths, revision):
            snapshot = real_load(paths, revision)
            if revision == 2:
                snapshot["id"] = "different-roadmap"
            return snapshot

        def run_link(request):
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(roadmap, "load", side_effect=changed_load), \
                    mock.patch.object(sys, "argv", ["roadmap.py", "link"]), \
                    mock.patch.object(sys, "stdin", io.StringIO(json.dumps(request))), \
                    redirect_stdout(stdout), redirect_stderr(stderr):
                code = roadmap.main()
            return code, stderr.getvalue()

        code, stderr = run_link({
            "expected_revision": 3, "reason": "test", "plan_id": "plan",
            "version": "1.2.0", "revision": 2, "linked": True,
        })
        self.assertNotEqual(code, 0)
        error = json.loads(stderr)
        self.assertIsInstance(error.get("error"), str)
        self.assertTrue(error["error"].strip())
        self.assertRegex(error["error"].lower(), r"\b(id|identity)\b")
        self.assertFalse((self.root / "docs" / "roadmap" / "4.json").exists())

    def test_publish_conflict_temporary_visibility_and_unicode(self):
        self._enter_repo()
        snapshot = {"revision": 1, "title": "Café 東京"}
        roadmap.publish(snapshot)
        path = self.root / "docs" / "roadmap" / "1.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), snapshot)
        self.assertEqual([p.name for p in roadmap.names()], ["1.json"])

        target = path.parent / "2.json"
        target.write_text("competitor", encoding="utf-8")
        with self.assertRaises(roadmap.Error) as caught:
            roadmap.publish({"revision": 2})
        self.assertTrue(str(caught.exception).strip())
        self.assertEqual(target.read_text(encoding="utf-8"), "competitor")
        self.assertEqual(list(path.parent.glob(".roadmap-*")), [])

        target.unlink()
        with self.assertRaises((UnicodeEncodeError, roadmap.Error)):
            roadmap.publish({"revision": 2, "title": "\ud800"})
        self.assertFalse(target.exists())
        self.assertEqual(list(path.parent.glob(".roadmap-*")), [])
        self.assertEqual([p.name for p in roadmap.names()], ["1.json"])

        (self.root / ".gitignore").write_text(".roadmap-*\n", encoding="utf-8")
        with self.assertRaises(roadmap.Error) as caught:
            roadmap.publish({"revision": 2})
        self.assertTrue(str(caught.exception).strip())
        self.assertFalse(target.exists())
        self.assertEqual(list(path.parent.glob(".roadmap-*")), [])

    def test_git_errors_and_invalid_repository_bytes(self):
        from unittest import mock

        self._enter_repo()
        subdirectory = self.root / "subdirectory"
        subdirectory.mkdir()
        os.chdir(subdirectory)
        try:
            with self.assertRaises(roadmap.Error) as caught:
                roadmap.repository()
            self.assertIn("root", str(caught.exception).lower())
        finally:
            os.chdir(self.root)

        with self.assertRaises(roadmap.Error) as caught:
            roadmap.git(["not-a-real-command"])
        message = str(caught.exception)
        self.assertIn("git", message)
        self.assertIn("not-a-real-command", message)
        self.assertIn("failed", message)

        failed = subprocess.CompletedProcess(
            ["git", "rev-parse", "--show-toplevel"],
            128, stdout=b"", stderr=b"bad \xff",
        )
        with mock.patch.object(roadmap.subprocess, "run", return_value=failed):
            with self.assertRaises(roadmap.Error) as caught:
                roadmap.repository()
        message = str(caught.exception)
        for part in ("git", "rev-parse", "failed", "bad"):
            self.assertIn(part, message)

    def test_reloaded_warnings_are_sorted_by_item_id(self):
        self._enter_repo()
        snapshot = None
        actions = [
            ("create", {}),
            ("version", {"version": "1.0.0", "kind": "major"}),
            ("add", {"id": "dep", "title": "Dependency", "kind": "feature"}),
            ("add", {"id": "z", "title": "Z", "kind": "feature",
                     "target": "1.0.0", "estimate": {"units": 1},
                     "dependencies": ["dep"]}),
            ("add", {"id": "a", "title": "A", "kind": "feature",
                     "target": "1.0.0", "estimate": {"units": 1},
                     "dependencies": ["dep"]}),
        ]
        for revision, (action, fields) in enumerate(actions):
            request = {"expected_revision": revision, "reason": "test",
                       "decision": "test", **fields}
            snapshot = roadmap.mutate(action, request, snapshot)
            roadmap.publish(snapshot)

        warnings = roadmap.derived(roadmap.load(roadmap.names(), 5))["warnings"]
        self.assertEqual([warning["item"] for warning in warnings], ["a", "z"])
        reopened = roadmap.derived(roadmap.load(roadmap.names(), 5))["warnings"]
        self.assertEqual(warnings, reopened)

    def test_unicode_cli_json(self):
        from contextlib import redirect_stderr, redirect_stdout
        from unittest import mock

        self._enter_repo()

        def invoke(request):
            stdout_bytes = io.BytesIO()
            stderr_bytes = io.BytesIO()
            stdout = io.TextIOWrapper(stdout_bytes, encoding="ascii", errors="strict")
            stderr = io.TextIOWrapper(
                stderr_bytes, encoding="ascii", errors="backslashreplace"
            )
            try:
                with mock.patch.object(sys, "argv", ["roadmap.py", "create"]), \
                     mock.patch.object(sys, "stdin", io.StringIO(request)), \
                     redirect_stdout(stdout), redirect_stderr(stderr):
                    status = roadmap.main()
                stdout.flush()
                stderr.flush()
                out = stdout_bytes.getvalue().decode("ascii")
                err = stderr_bytes.getvalue().decode("ascii")
                return status, json.loads(out) if out else None, json.loads(err) if err else None
            finally:
                stdout.close()
                stderr.close()

        status, result, error = invoke(json.dumps({
            "expected_revision": 0, "id": "roadmap", "reason": "café"
        }))
        self.assertEqual(status, 0)
        self.assertIsNone(error)
        self.assertIn("café", json.dumps(result, ensure_ascii=False))

        status, result, error = invoke(
            '{"expected_revision":1,"id":"roadmap","reason":"x","é":1,"é":2}'
        )
        self.assertEqual(status, 1)
        self.assertIsNone(result)
        self.assertIsInstance(error, dict)
        self.assertIn("é", error["error"])
        self.assertFalse((self.root / "docs" / "roadmap" / "2.json").exists())

    def test_publish_rejects_swapped_symlink(self):
        import json
        from unittest import mock

        self._enter_repo()
        snapshot = roadmap.mutate(
            "create", {"expected_revision": 0, "id": "roadmap", "reason": "abc"}, None
        )
        target = self.root / "symlink-target"
        target.write_bytes(b"unchanged")
        revision = self.root / "docs" / "roadmap" / f"{snapshot['revision']}.json"
        real_link = os.link

        for replacement in ("regular", "original-symlink", "unrelated-symlink"):
            with self.subTest(replacement=replacement):
                saved = self.root / f"saved-original-{replacement}"
                temporary_paths = []

                def swap_link(source, destination, *args, **kwargs):
                    temporary_paths.append(source)
                    os.rename(source, saved)
                    if replacement == "regular":
                        with open(source, "wb") as stream:
                            stream.write(b"replacement")
                    elif replacement == "original-symlink":
                        os.symlink(saved, source)
                    else:
                        os.symlink(target, source)
                    return real_link(source, destination, *args, **kwargs)

                with mock.patch.object(roadmap.os, "link", side_effect=swap_link):
                    with self.assertRaises(roadmap.Error) as caught:
                        roadmap.publish(snapshot)

                self.assertTrue(str(caught.exception).strip())
                self.assertEqual(len(temporary_paths), 1)
                self.assertFalse(os.path.lexists(revision))
                self.assertFalse(os.path.lexists(temporary_paths[0]))
                self.assertEqual(target.read_bytes(), b"unchanged")
                with saved.open(encoding="utf-8") as stream:
                    self.assertEqual(json.load(stream), snapshot)
                saved.unlink()

                roadmap.publish(snapshot)
                with revision.open(encoding="utf-8") as stream:
                    self.assertEqual(json.load(stream), snapshot)
                self.assertEqual(target.read_bytes(), b"unchanged")
                if replacement != "unrelated-symlink":
                    revision.unlink()

    def test_reader_does_not_observe_rejected_publication(self):
        import fcntl
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from unittest import mock

        self._enter_repo()
        snapshot = roadmap.mutate(
            "create", {"expected_revision": 0, "id": "roadmap", "reason": "abc"}, None
        )
        revision = self.root / "docs" / "roadmap" / "1.json"
        real_link = os.link
        real_flock = fcntl.flock

        for variant in ("regular", "symlink"):
            with self.subTest(variant=variant):
                saved = self.root / f"saved-original-{variant}"
                reader_started_or_finished = threading.Event()
                readers = []

                def observe_flock(fd, operation):
                    if operation & fcntl.LOCK_SH:
                        reader_started_or_finished.set()
                    return real_flock(fd, operation)

                def read_names():
                    try:
                        return roadmap.names()
                    finally:
                        reader_started_or_finished.set()

                def swap_link(source, destination, *args, **kwargs):
                    os.rename(source, saved)
                    if variant == "symlink":
                        os.symlink(saved, source)
                    else:
                        with open(source, "w", encoding="utf-8") as stream:
                            json.dump(snapshot, stream)
                    result = real_link(source, destination, *args, **kwargs)
                    self.assertTrue(os.path.lexists(revision))
                    readers.append(executor.submit(read_names))
                    self.assertTrue(
                        reader_started_or_finished.wait(timeout=5),
                        "reader neither attempted a shared lock nor finished",
                    )
                    return result

                with ThreadPoolExecutor(max_workers=1) as executor:
                    with mock.patch.object(fcntl, "flock", side_effect=observe_flock):
                        with mock.patch.object(roadmap.os, "link", side_effect=swap_link):
                            with self.assertRaises(roadmap.Error):
                                roadmap.publish(snapshot)
                    self.assertEqual(len(readers), 1)
                    self.assertEqual(readers[0].result(timeout=5), [])

                self.assertFalse(os.path.lexists(revision))


if __name__ == "__main__":
    unittest.main()
