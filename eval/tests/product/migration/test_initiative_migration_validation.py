"""compact.py initiative refuses each malformed specification or board with its own reason."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from test_initiative_migration import InitiativeMigrationFixture
finally:
    sys.path.pop(0)


class InitiativeMigrationValidation(InitiativeMigrationFixture, unittest.TestCase):
    def test_invalid_specifications_are_rejected_with_reasons(self):
        self.setup_flat()
        base = self.spec
        first, second, third = "T-0001", "T-0002", "T-0003"
        moved = {f"parent:{first}": f"child:{first}"}
        kept = {f"parent:{second}": f"parent:{second}"}
        contract = base["contracts"][0]
        longest = "a" * 2 ** 7
        for overrides in ({}, {"revision": int(True)}, {"operation": longest}):
            with self.subTest(valid=overrides):
                self.save_spec({**base, **overrides})
                self.success(self.phase("diagnose"))

        def children(**extra):
            return {"children": {**base["children"], **extra}}

        def mapping(source, destination):
            return {"mapping": {source: destination, **kept}}

        def edge(**changes):
            return {"contracts": [{**contract, **changes}]}

        keys = "Invalid specification keys"
        identity = "Invalid task identity"
        entry = "Invalid mapping entry"
        relation = "Invalid relation between sources and members"
        endpoint = "Invalid contract identity"
        unknown = "Unknown contract member"
        external = "Invalid external edge"
        rows = (
            ({"extra": None}, keys),
            ({"operation": "Bad"}, "Invalid slug"),
            ({"operation": longest + "a"}, "Invalid slug"),
            ({"version": "bad"}, "Invalid version"),
            ({"revision": int()}, "Invalid revision"),
            ({"children": {}, "contracts": [], "mapping": {
                f"parent:{first}": f"parent:{first}", **kept}},
             "Invalid children"),
            (children(Bad="feature-other"), "Invalid child slug"),
            ({"children": {"child": ""}}, "Invalid feature ID"),
            (children(other="FEATURE-CHILD"), "Duplicate feature IDs"),
            (children(parent="feature-other"), "Duplicate members"),
            ({"sources": {"parent": None}}, "Invalid sources"),
            ({"sources": ["parent", "Bad"]}, "Invalid source slug"),
            ({"sources": ["parent", "parent"]}, "Duplicate sources"),
            ({"sources": ["parent", "stranger"]}, relation),
            ({"sources": ["child"]}, relation),
            ({"mapping": []}, "Invalid mapping"),
            (mapping("bad", f"child:{first}"), identity),
            (mapping(f"parent:{first}", "bad"), identity),
            (mapping(f"parent.:{first}", f"child:{first}"), identity),
            (mapping(f"stranger:{first}", f"child:{first}"), entry),
            (mapping(f"parent:{first}", f"stranger:{first}"), entry),
            (mapping(f"parent:{first}", f"child:{third}"), entry),
            ({"sources": ["parent", "child"], "mapping": {
                **moved, f"child:{first}": f"child:{first}", **kept}},
             "Duplicate destinations"),
            ({"contracts": {}}, "Invalid contracts"),
            (edge(note=None), "Invalid contract"),
            (edge(**{"from": "bad"}), endpoint),
            (edge(to="bad"), endpoint),
            (edge(**{"from": f"stranger:{first}"}), unknown),
            (edge(to=f"stranger:{second}"), unknown),
            (edge(to=f"child:{second}"), external),
            (edge(**{"from": f"parent:{second}", "to": f"child:{first}"}),
             external),
            (edge(receipt="forged"), "Receipt not allowed"),
            ({"contracts": [contract, contract]}, "Duplicate contract"),
            ({"mapping": moved},
             "The mapping does not exactly cover the source tasks"),
            (children(other="feature-other"),
             "Every member must receive tasks"),
            ({"contracts": []},
             "External edges do not match the contracts"),
            (edge(**{"from": f"child:{third}"}),
             "Contract names an unknown task"),
        )
        for overrides, reason in rows:
            with self.subTest(reason=reason, overrides=overrides):
                self.save_spec({**base, **overrides})
                self.failure(self.phase("diagnose"), reason)

    def test_board_shapes_are_accepted_or_rejected_with_reasons(self):
        self.setup_flat()
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        tasks, mark, obligations = text.partition("\n## Obligations\n\n")
        self.assertTrue(mark)
        escaped = text.replace(
            "| Delivery | tasks", "| Delivery \\| scope | tasks"
        )
        self.assertNotEqual(escaped, text)
        valid = (
            text,
            tasks,
            tasks + "\n## Obligations\n" + obligations,
            tasks + "\n" + obligations,
            escaped,
        )
        for content in valid:
            with self.subTest(valid=content):
                board.write_text(content, encoding="utf-8")
                self.success(self.phase("diagnose"))
        separator = "|---|---|---|---|---|---|\n"
        schema = "Schema: tackle-workspace/5\n"
        rows = (
            ("| a |\n" + text, "Unsupported table before task table"),
            (schema + "\nbody\n", "Missing task table"),
            (text.replace(schema, ""), "Missing workspace schema"),
            (tasks + mark, "Obligations heading without table"),
            (tasks + "\njunk\n", "Unsupported content after task table"),
            (tasks + "\njunk\n" + obligations,
             "Unsupported content after task table"),
            (text + "\njunk\n", "Unsupported content after obligation table"),
            (text.replace(separator, "x" + separator[1:], 1),
             "Missing or invalid table separator"),
            (text.replace("| Verify work |" + "\n" + mark,
                          "| Verify work \\" + "\n" + mark),
             "Trailing escape in table"),
        )
        for content, reason in rows:
            with self.subTest(reason=reason):
                self.assertNotEqual(content, text)
                board.write_text(content, encoding="utf-8")
                self.failure(self.phase("diagnose"), reason)

    def test_invalid_dependencies_are_rejected_with_reasons(self):
        self.setup_flat()
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        first, second, third = "T-0001", "T-0002", "T-0003"
        old = f"tasks/{second}.md | {first} |"
        self.assertIn(old, text)
        self.success(self.phase("diagnose"))
        rows = (
            ("bad", "Malformed dependency"),
            (f"{first}, {first}", "Duplicate dependency"),
            (f"{first}, {third}", "Unknown dependency"),
            (f"{first}, {second}", "Task cycle"),
        )
        for dependency, reason in rows:
            with self.subTest(reason=reason):
                board.write_text(
                    text.replace(old, f"tasks/{second}.md | {dependency} |"),
                    encoding="utf-8",
                )
                self.failure(self.phase("diagnose"), reason)

    def test_local_dependencies_are_kept_in_the_staged_board(self):
        self.setup_flat()
        first, second, third, fourth = (
            "T-0001", "T-0002", "T-0003", "T-0004"
        )
        self.task_files(self.parent, third, "preparation")
        self.task_files(self.parent, fourth, "review")
        self.board(
            self.parent,
            [(first, "Delivery", "none"), (second, "Integration", first),
             (third, "Preparation", "none"),
             (fourth, "Review", f"{second}, {third}")],
        )
        for task in (third, fourth):
            self.spec["mapping"][f"parent:{task}"] = f"parent:{task}"
        self.save_spec(self.spec)
        self.success(self.phase("diagnose"))
        self.success(self.phase("prepare"))
        staged = (
            self.plans / ".initiative-recovery" / self.spec["operation"]
            / "prepared" / "docs" / "plans" / "parent" / "task-board.md"
        )
        self.assertIn(
            f"| {fourth} | Review | tasks/{fourth}.md | {second}, {third} | "
            "Ready to run | Verify work |",
            staged.read_text(encoding="utf-8").splitlines(),
        )

    def test_table_cells_and_statuses_are_accepted_or_rejected(self):
        self.setup_flat()
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        first, second = f"T-{1:04d}", f"T-{2:04d}"
        row = (f"| {first} | Delivery | tasks/{first}.md | none | "
               "Ready to run | Verify work |\n")
        last = (f"| {second} | Integration | tasks/{second}.md | {first} | "
                "Ready to run | Verify work |\n")
        self.assertIn(row, text)
        self.assertIn(last, text)
        valid = [
            (row, row.replace("| Delivery |", "| `Delivery|scope` |")),
            (row, row.replace("| Delivery |", "| `Delivery`|")),
            (row, row.replace(f"| {first} |", f"| `{first}` |")),
            (last, last.replace("| Verify work |", "| `Verify work`")),
            (last, last.replace("| Verify work |", "| Verify work \\.")),
        ]
        valid.extend(
            (row, row.replace("Ready to run", status))
            for status in ("Draft", "Blocked", "Waiting on owner",
                           "Unverifiable", "Skipped")
        )
        for old, new in valid:
            with self.subTest(valid=new):
                board.write_text(text.replace(old, new), encoding="utf-8")
                self.success(self.phase("diagnose"))
        schema = "Schema: tackle-workspace/5\n\n"
        header = "| Task | What | Brief | Depends on | Status | Verification |\n"
        rows = (
            (text.replace(row, row.replace("| Delivery |", "| `Delivery |")),
             "Unclosed code span in table"),
            (text.replace(row, row.replace("| Delivery |", "| Delivery | extra |")),
             "Invalid table row width"),
            (text.replace(row, row.replace(f"| {first} |", "| " + "T-" + "1" + " |")),
             "Invalid table identifier"),
            (text.replace(row, row + row), "Duplicate table identifier"),
            (text.replace(row, row.replace("Ready to run", "Ready to run\\x")),
             "Invalid task status"),
            (schema + header, "Missing or invalid table separator"),
            (text.replace(schema, schema + "\f"),
             "Header must end at a line boundary"),
        )
        for content, reason in rows:
            with self.subTest(reason=reason):
                self.assertNotEqual(content, text)
                board.write_text(content, encoding="utf-8")
                self.failure(self.phase("diagnose"), reason)

    def test_unadoptable_source_files_are_rejected_with_reasons(self):
        self.setup_flat()
        self.success(self.phase("diagnose"))
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        rows = (
            ("initiative.json", b"{}\n", "Initiative descriptor already exists"),
            ("back\\slash.txt", b"notes\n", "Invalid source path or content"),
            ("task-board.md", b"\xff\n", "Invalid task board encoding"),
            ("task-board.md", None, "Missing task board"),
        )
        for name, content, reason in rows:
            with self.subTest(reason=reason):
                path = self.parent / name
                if content is None:
                    path.unlink()
                else:
                    path.write_bytes(content)
                self.failure(self.phase("diagnose"), reason)
                if path == board:
                    board.write_bytes(original)
                else:
                    path.unlink()
                self.success(self.phase("diagnose"))

    def test_unusable_member_entries_are_rejected_with_reasons(self):
        self.setup_flat()
        self.success(self.phase("diagnose"))
        variant = self.plans / "Child"
        child = self.child
        rows = (
            (variant.mkdir, variant.rmdir, "plan-name-collision:Child"),
            (lambda: child.symlink_to("neighbor"), child.unlink,
             "plan-link-refused:child"),
            (lambda: child.write_bytes(b"file\n"), child.unlink,
             "plan-destination-collision:child"),
            (child.mkdir, child.rmdir, "plan-destination-collision:child"),
        )
        for create, remove, reason in rows:
            with self.subTest(reason=reason):
                create()
                self.failure(self.phase("diagnose"), reason)
                remove()
                self.success(self.phase("diagnose"))
        self.save_spec({**self.spec, "sources": ["parent", "child"]})
        self.failure(self.phase("diagnose"), "missing-source:child")

    def test_case_variant_neighbors_are_ambiguous(self):
        self.setup_flat()
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        script = self.root / "listing.py"
        script.write_text(
            "import os\n"
            "import sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import compact\n"
            "listdir = os.listdir\n"
            "def listed(path='.'):\n"
            "    names = listdir(path)\n"
            "    if str(path).endswith('plans'):\n"
            "        names += sys.argv[3:]\n"
            "    return names\n"
            "os.listdir = listed\n"
            "raise SystemExit(compact.main(\n"
            "    ['initiative', 'diagnose', '--spec', sys.argv[2]]))\n",
            encoding="utf-8",
        )
        args = (script, compact.parent, self.spec_path)
        self.success(self.run_cli(*args, "extra"))
        self.failure(self.run_cli(*args, "Extra", "extra"), "ambiguous-plan:extra")

    def test_only_verification_record_trees_count_as_records(self):
        self.setup_flat()
        first, third = f"T-{1:04d}", f"T-{3:04d}"
        self.common_files(self.child, "child")
        self.task_files(self.child, third, "child")
        self.board(self.child, [(third, "Child work", "none")])
        self.spec["sources"].append("child")
        self.spec["mapping"][f"child:{third}"] = f"child:{third}"
        self.save_spec(self.spec)
        for name in (f"verification-records/{first}", f"notes/{first}/extra.txt"):
            with self.subTest(name=name):
                path = self.child / name
                self.write(path, b"child notes\n")
                self.success(self.phase("diagnose"))
                path.unlink()

    def test_board_header_and_row_citations_name_the_board(self):
        self.setup_flat()
        self.set_obligations()
        self.assertEqual(self.relocated(), [])
        report, task = "reports/T-0001-report.md", "tasks/T-0001.md"
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        schema = "Schema: tackle-workspace/5\n\n"
        text = text.replace(schema, schema + f"See {report}\n\n")
        text = text.replace("| Integration |", f"| Integrate {task} |")
        board.write_text(text, encoding="utf-8")
        self.assertEqual(self.relocated(), [
            self.relocation("parent/task-board.md", path,
                            "parent/" + path, "child/" + path)
            for path in (report, task)
        ])

    def test_staged_board_of_a_new_member_is_written_exactly(self):
        self.setup_flat()
        self.success(self.phase("prepare"))
        staged = (
            self.plans / ".initiative-recovery" / self.spec["operation"]
            / "prepared" / "docs" / "plans" / "child" / "task-board.md"
        )
        expected = (
            "# Task board — child\n\nSchema: tackle-workspace/5\n\n"
            "| Task | What | Brief | Depends on | Status | Verification |\n"
            "|---|---|---|---|---|---|\n"
            "| T-0001 | Delivery | tasks/T-0001.md | none | Ready to run | "
            "Verify work |\n"
            "\n## Obligations\n\n"
            "| Obligation | What | Owner | Trigger | State | Discharge check | "
            "Reference |\n"
            "|---|---|---|---|---|---|---|\n"
            "| O-0001 | Preserve delivery obligation | T-0001 | Delivery | Open | "
            "Review evidence | usage.log |\n"
        )
        self.assertEqual(staged.read_bytes(), expected.encode("utf-8"))

    def test_unmovable_sources_and_owners_are_rejected_with_reasons(self):
        self.setup_flat()
        first, unknown = "T-0001", "T-0009"
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        task = self.parent / "tasks" / f"{first}.md"
        report = self.parent / "reports" / f"{first}-report.md"
        origins = self.parent / "initiative-origins.json"
        owner = f"| Preserve delivery obligation | {first} |"
        status = "| none | Ready to run |"
        self.assertIn(owner, text)
        self.assertIn(status, text)
        for old, new in (
            (status, "| none | `Ready to run` |"),
            (owner, "| Preserve delivery obligation | maintainer |"),
        ):
            with self.subTest(valid=new):
                board.write_text(text.replace(old, new), encoding="utf-8")
                self.success(self.phase("diagnose"))
        board.write_text(text, encoding="utf-8")
        self.success(self.phase("diagnose"))
        rows = (
            ({board: text.replace(
                owner, f"| Preserve delivery obligation | {unknown} |"
            ).encode()}, "Unknown obligation owner"),
            ({task: None}, f"Missing task file: tasks/{first}.md"),
            ({board: text.replace(status, "| none | Complete |").encode(),
              report: None},
             f"Missing task file: reports/{first}-report.md"),
            ({origins: b"{}\n"}, "File collision: initiative-origins.json"),
        )
        for changes, reason in rows:
            with self.subTest(reason=reason):
                previous = {
                    path: path.read_bytes() if path.exists() else None
                    for path in changes
                }
                for path, content in changes.items():
                    if content is None:
                        path.unlink()
                    else:
                        path.write_bytes(content)
                self.failure(self.phase("diagnose"), reason)
                for path, content in previous.items():
                    if content is None:
                        path.unlink()
                    else:
                        path.write_bytes(content)
                self.success(self.phase("diagnose"))
        self.save_spec({**self.spec, "children": {"child": "\ud800"}})
        self.failure(self.phase("diagnose"), "Invalid initiative descriptor")

    def test_citation_with_trailing_slash_is_reported(self):
        self.setup_flat()
        self.set_obligations()
        self.assertEqual(self.relocated(), [])
        self.set_obligations("usage.log/")
        self.assertEqual(self.relocated(), [
            self.relocation("child/task-board.md", "usage.log/",
                            "parent/usage.log", "parent/usage.log"),
        ])

    def test_staged_cells_files_and_directory_modes_are_exact(self):
        import stat

        self.setup_flat()
        first = "T-0001"
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        self.assertIn("| Delivery | tasks", text)
        board.write_text(
            text.replace("| Delivery | tasks", "| Delivery \\. scope | tasks"),
            encoding="utf-8",
        )
        extra = f"verification-records/{first}-extra"
        self.write(self.parent / extra / "other.txt", b"other record\n")
        (self.parent / "notes").mkdir()
        moved = ("tasks", "reports", "verification-records",
                 f"verification-records/{first}")
        for name in (*moved, "notes"):
            (self.parent / name).chmod(0o710)
        self.success(self.phase("prepare"))
        staged = (
            self.plans / ".initiative-recovery" / self.spec["operation"]
            / "prepared" / "docs" / "plans"
        )
        child = staged / "child"
        self.assertIn(
            f"| {first} | Delivery \\. scope | tasks/{first}.md | none | "
            "Ready to run | Verify work |",
            (child / "task-board.md").read_text(encoding="utf-8").splitlines(),
        )
        descriptor = child / "initiative.json"
        self.assertEqual(
            descriptor.read_bytes(),
            b'{\n  "schema": "tackle-initiative/1",\n'
            b'  "parent": "parent",\n  "feature": "feature-child"\n}\n',
        )
        self.assertEqual(stat.S_IMODE(descriptor.stat().st_mode), 0o644)
        paths = [child / name for name in moved] + [staged / "parent" / "notes"]
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o710)
        for name in (extra, "notes"):
            with self.subTest(absent=name):
                self.assertFalse((child / name).exists())

    def test_history_of_a_new_member_names_every_origin(self):
        revision = self.setup_roadmap(["feature-child", "feature-sibling"])
        sibling = self.plans / "sibling"
        first, second, third, fourth = "T-0001", "T-0002", "T-0003", "T-0004"
        for workspace, moving, kept in (
            (self.parent, first, second), (sibling, third, fourth)
        ):
            self.common_files(workspace, workspace.name)
            for task in (moving, kept):
                self.task_files(workspace, task, workspace.name)
            self.board(workspace, [(moving, "Move", "none"), (kept, "Keep", "none")])
        self.save_spec({
            "operation": "history-migration",
            "parent": "parent",
            "version": "1.0.0",
            "revision": revision,
            "children": {"child": "feature-child", "sibling": "feature-sibling"},
            "sources": ["parent", "sibling"],
            "mapping": {
                f"parent:{first}": f"child:{first}",
                f"parent:{second}": f"parent:{second}",
                f"sibling:{third}": f"child:{third}",
                f"sibling:{fourth}": f"sibling:{fourth}",
            },
            "contracts": [],
        })
        self.success(self.phase("prepare"))
        history = (
            self.plans / ".initiative-recovery" / self.spec["operation"]
            / "prepared" / "docs" / "plans" / "child" / "history.md"
        )
        self.assertEqual(
            history.read_bytes(), b"# History\n\nOrigin: parent, sibling\n"
        )

    def test_case_variant_destination_path_is_rejected(self):
        self.setup_flat()
        first, third = "T-0001", "T-0003"
        self.common_files(self.child, "child")
        self.task_files(self.child, third, "child")
        self.board(self.child, [(third, "Child work", "none")])
        self.write(
            self.child / "reports" / f"{first.lower()}-report.md", b"stray\n"
        )
        self.spec["sources"].append("child")
        self.spec["mapping"][f"child:{third}"] = f"child:{third}"
        self.save_spec(self.spec)
        self.success(self.phase("diagnose"))
        self.failure(self.phase("prepare"), "ambiguous-path:reports/")

    def neighbor_digests(self):
        return self.success(self.phase("diagnose"))["neighbors"]

    def test_conflicting_directory_modes_are_rejected(self):
        self.setup_flat()
        third = f"T-{3:04d}"
        self.common_files(self.child, "child")
        self.task_files(self.child, third, "child")
        self.board(self.child, [(third, "Child work", "none")])
        self.spec["sources"].append("child")
        self.spec["mapping"][f"child:{third}"] = f"child:{third}"
        self.save_spec(self.spec)
        (self.parent / "tasks").chmod(0o710)
        (self.child / "tasks").chmod(0o750)
        self.failure(self.phase("prepare"), "directory-mode-collision:tasks")
        (self.child / "tasks").chmod(0o710)
        self.success(self.phase("prepare"))

    def test_neighbors_are_directories_and_unfollowed_links(self):
        self.setup_flat()
        outside = self.root / "outside"
        self.write(outside / "note.txt", b"outside\n")
        (self.neighbor / "out").symlink_to(outside / "note.txt")
        (self.plans / "alias").symlink_to(outside, target_is_directory=True)
        self.write(self.plans / ".hidden" / "note.txt", b"hidden\n")
        self.write(self.plans / "loose.txt", b"loose\n")
        before = self.neighbor_digests()
        self.assertEqual(set(before), {"alias", "neighbor"})
        self.write(outside / "note.txt", b"changed\n")
        self.write(outside / "added.txt", b"added\n")
        self.assertEqual(self.neighbor_digests(), before)

    def test_every_neighbor_change_alters_its_digest(self):
        self.setup_flat()
        witness = self.neighbor / "witness.txt"
        folder = self.neighbor / "sub"
        folder.mkdir()
        folder.chmod(0o755)
        entry = folder / "entry"
        link = self.neighbor / "link"
        link.symlink_to(witness.name)

        def retarget(target):
            link.unlink()
            os.symlink(target, os.fsencode(link))

        def fifo():
            entry.unlink()
            os.mkfifo(entry)

        def directory():
            entry.unlink()
            entry.mkdir()

        def symlink():
            entry.rmdir()
            entry.symlink_to("missing")

        changes = (
            ("content", lambda: witness.write_bytes(b"other witness\n")),
            ("mode", lambda: witness.chmod(0o640)),
            ("directory-mode", lambda: folder.chmod(0o700)),
            ("added", lambda: entry.write_bytes(b"")),
            ("nested-content", lambda: entry.write_bytes(b"nested\n")),
            ("fifo", fifo),
            ("directory", directory),
            ("symlink", symlink),
            ("removed", lambda: entry.unlink()),
            ("target-bytes", lambda: retarget(b"target-\xfe")),
            ("other-target-bytes", lambda: retarget(b"target-\xff")),
            ("renamed", lambda: witness.rename(self.neighbor / "renamed.txt")),
        )
        previous = self.neighbor_digests()
        self.assertEqual(self.neighbor_digests(), previous)
        for name, change in changes:
            with self.subTest(change=name):
                change()
                current = self.neighbor_digests()
                self.assertNotEqual(current["neighbor"], previous["neighbor"])
                previous = current

    def test_undecodable_neighbor_name_gets_a_hex_key(self):
        self.setup_flat()
        (self.plans / "empty").mkdir()
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        script = self.root / "alias.py"
        script.write_text(
            "import os\n"
            "import sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import compact\n"
            "alias = b'name-\\xff'\n"
            "plans = os.fsencode(os.path.join(os.getcwd(), 'docs', 'plans'))\n"
            "listdir, lstat = os.listdir, os.lstat\n"
            "def real(path):\n"
            "    if isinstance(path, bytes):\n"
            "        return path.replace(alias, b'empty')\n"
            "    return path\n"
            "def listed(path='.'):\n"
            "    names = listdir(real(path))\n"
            "    return names + [alias] if path == plans else names\n"
            "os.listdir = listed\n"
            "os.lstat = lambda path, **options: lstat(real(path), **options)\n"
            "raise SystemExit(compact.main(\n"
            "    ['initiative', 'diagnose', '--spec', sys.argv[2]]))\n",
            encoding="utf-8",
        )
        found = self.success(
            self.run_cli(script, compact.parent, self.spec_path)
        )["neighbors"]
        key = "/" + b"name-\xff".hex()
        self.assertEqual(set(found), {"empty", "neighbor", key})
        self.assertEqual(found[key], found["empty"])

    def test_changed_or_unreadable_neighbor_blocks_adopt_and_warns_restore(self):
        if os.geteuid() == 0:
            self.skipTest("root reads files without permission")
        self.setup_flat()
        witness = self.neighbor / "witness.txt"
        original = witness.read_bytes()
        self.addCleanup(witness.chmod, 0o600)
        unreadable = "could not inventory neighbors"
        witness.chmod(0)
        self.failure(self.phase("diagnose"), unreadable)
        witness.chmod(0o600)
        approval = self.prepare_verified()
        witness.write_bytes(b"later\n")
        self.failure(self.phase("adopt", approval), "initiative-neighbors-changed")
        witness.write_bytes(original)
        self.success(self.phase("adopt", approval))
        witness.chmod(0)
        result = self.phase("restore", approval)
        self.success(result)
        self.assertIn(unreadable, result.stderr)
        self.assertIn("neighbors have changed", result.stderr)
        self.assertFalse(self.child.exists())

    def test_diagnosis_reports_mapping_and_exact_before_digests(self):
        import stat

        self.setup_flat()
        compact = self.engine()
        digest = compact._sha(compact._canonical({
            "mode": stat.S_IMODE(self.parent.stat().st_mode),
            "inventory": compact._tree(self.parent).inventory,
        }))
        diagnosis = self.success(self.phase("diagnose"))
        self.assertEqual(diagnosis["mapping"], self.spec["mapping"])
        self.assertEqual(diagnosis["before"], {"parent": digest, "child": None})

    def test_linked_aliased_and_ambiguous_member_files_are_refused(self):
        self.setup_flat()
        self.success(self.phase("diagnose"))
        alias = (
            "tree, lstat = compact._tree, Path.lstat\n"
            "def aliased(path):\n"
            "    if path.name == 'usage.log':\n"
            "        path = path.with_name('history.md')\n"
            "    return lstat(path)\n"
            "def listed(root):\n"
            "    result = tree(root)\n"
            "    Path.lstat = aliased\n"
            "    return result\n"
            "compact._tree = listed\n"
        )
        variant = (
            "tree = compact._tree\n"
            "def listed(root):\n"
            "    result = tree(root)\n"
            "    result.inventory['HISTORY.MD'] = result.inventory['history.md']\n"
            "    return result\n"
            "compact._tree = listed\n"
        )
        for patch, reason in (
            (alias, "alias-refused:"), (variant, "ambiguous-path:HISTORY.MD")
        ):
            with self.subTest(reason=reason):
                self.failure(self.injected(patch, "diagnose"), reason)
        os.link(self.parent / "history.md", self.parent / "linked.md")
        self.rejected_without_writes("hardlink-refused:")

    def test_move_failures_are_named_and_linux_moves_without_replacing(self):
        self.setup_flat()
        job = self.plans / ".initiative-recovery" / self.spec["operation"]
        patch = (
            "move = compact._initiative_move\n"
            "def renameat2(old, source, new, destination, flags):\n"
            "    if flags != 1 or os.path.lexists(destination):\n"
            "        return -1\n"
            "    os.rename(source, destination)\n"
            "    return 0\n"
            "class Library:\n"
            "    pass\n"
            "def patched(source, destination):\n"
            "    saved, loader = sys.platform, ctypes.CDLL\n"
            "    if platform is None:\n"
            "        Path(destination).mkdir()\n"
            "    else:\n"
            "        library = Library()\n"
            "        if present:\n"
            "            library.renameat2 = renameat2\n"
            "        sys.platform = platform\n"
            "        ctypes.CDLL = lambda *args, **kwargs: library\n"
            "    try:\n"
            "        return move(source, destination)\n"
            "    finally:\n"
            "        sys.platform, ctypes.CDLL = saved, loader\n"
            "compact._initiative_move = patched\n"
        )
        rows = (
            (None, False, "no-replace rename failed"),
            ("linux", False, "renameat2 is unavailable"),
            ("darwin", False, "renamex_np is unavailable"),
            ("other", False, "atomic no-replace rename is unsupported"),
            ("linux", True, None),
        )
        for platform, present, reason in rows:
            with self.subTest(platform=platform, present=present):
                result = self.injected(
                    f"platform, present = {platform!r}, {present!r}\n" + patch,
                    "prepare",
                )
                if reason is None:
                    self.success(result)
                    self.assertTrue((job / "state.json").is_file())
                else:
                    self.failure(result, reason)
                    if platform is None:
                        job.rmdir()

    def test_prepare_creates_a_private_recovery_directory(self):
        import stat

        self.setup_flat()
        self.success(self.phase("prepare"))
        recovery = self.plans / ".initiative-recovery"
        self.assertEqual(stat.S_IMODE(recovery.stat().st_mode), 0o700)

    def test_altered_staging_is_rejected_by_verify_with_reasons(self):
        import json
        import shutil

        for case in ("descriptor", "not-a-directory"):
            with self.subTest(case=case):
                self.setUp()
                self.setup_flat()
                self.success(self.phase("prepare"))
                self.success(self.phase("verify"))
                job = self.plans / ".initiative-recovery" / self.spec["operation"]
                staged = job / "prepared" / "docs" / "plans"
                if case == "descriptor":
                    path = staged / "parent" / "initiative.json"
                    data = json.loads(path.read_bytes())
                    data["contracts"] = []
                    path.write_text(json.dumps(data), encoding="utf-8")
                    state = json.loads((job / "state.json").read_bytes())
                    state["after"]["parent"] = self.engine()._initiative_snapshot(
                        staged / "parent"
                    )[2]
                    (job / "state.json").write_text(
                        json.dumps(state), encoding="utf-8"
                    )
                    reason = "initiative-descriptor-mismatch"
                else:
                    shutil.rmtree(staged / "child")
                    (staged / "child").write_bytes(b"file\n")
                    reason = "invalid-inventory-root:"
                self.failure(self.phase("verify"), reason)

    def engine(self):
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        sys.path.insert(0, str(compact.parent))
        try:
            import compact as module
        finally:
            sys.path.pop(0)
        return module

    def injected(self, patch, phase):
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        script = self.root / "injected.py"
        script.write_text(
            "import ctypes\nimport os\nimport sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\nimport compact\n"
            + patch
            + "raise SystemExit(compact.main(sys.argv[2:]))\n",
            encoding="utf-8",
        )
        return self.run_cli(
            script, compact.parent, "initiative", phase, "--spec", self.spec_path
        )

    def test_command_line_is_checked_and_output_is_sorted(self):
        import json

        self.setup_flat()
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        mandatory = "--approve is required for adopt and restore"
        forbidden = "--approve is only allowed for adopt and restore"
        spec = ("--spec", self.spec_path)
        before = self.snapshot(self.plans)
        rows = (
            (("initiative", "adopt", *spec), mandatory),
            (("initiative", "restore", *spec), mandatory),
            (("initiative", "diagnose", *spec, "--approve", "other"), forbidden),
            (("initiative", "diagnose"), "required: --spec"),
            ((), "required: command"),
        )
        for args, reason in rows:
            with self.subTest(args=args):
                result = self.run_cli(compact, *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn(reason, result.stderr)
        self.assertEqual(self.snapshot(self.plans), before)
        usage = self.run_cli(compact, "diagnose", "--help")
        self.assertEqual(usage.returncode, 0, usage.stderr)
        self.assertIn("--workspace", usage.stdout)
        result = self.phase("diagnose")
        self.assertEqual(
            result.stdout,
            json.dumps(self.success(result), sort_keys=True) + "\n",
        )

    def test_linked_or_missing_plan_paths_are_rejected(self):
        self.setup_flat()
        self.success(self.phase("diagnose"))
        aside = self.root / "aside"
        outside = self.root / "outside"
        outside.mkdir()
        unreal = "docs/plans must be a real directory"
        linked = "The recovery path cannot contain symbolic links"
        for path in (self.plans.parent, self.plans):
            with self.subTest(linked=path):
                path.rename(aside)
                path.symlink_to(aside, target_is_directory=True)
                self.failure(self.phase("diagnose"), unreal)
                path.unlink()
                aside.rename(path)
        with self.subTest(missing=self.plans):
            self.plans.rename(aside)
            self.failure(self.phase("diagnose"), unreal)
            aside.rename(self.plans)
        recovery = self.plans / ".initiative-recovery"
        job = recovery / self.spec["operation"]
        for path in (recovery, job):
            with self.subTest(linked=path):
                path.parent.mkdir(exist_ok=True)
                path.symlink_to(outside, target_is_directory=True)
                self.failure(self.phase("diagnose"), linked)
                path.unlink()
        self.success(self.phase("diagnose"))

    def test_prepare_keeps_private_directories_and_hidden_leftovers(self):
        import json
        import stat

        self.setup_flat()
        recovery = self.plans / ".initiative-recovery"
        result = self.injected(
            "os.umask(0)\n"
            "compact._initiative_move = lambda *args: os._exit(77)\n",
            "prepare",
        )
        self.assertEqual(result.returncode, 77, result.stdout + result.stderr)
        leftovers = [path.name for path in recovery.iterdir()]
        self.assertEqual(len(leftovers), 1)
        self.assertTrue(leftovers[0].startswith(".initiative-"), leftovers)
        state = self.success(self.injected("os.umask(0)\n", "prepare"))
        job = recovery / self.spec["operation"]
        self.assertEqual(state, json.loads((job / "state.json").read_bytes()))
        for path in (recovery, job, job / "original"):
            with self.subTest(path=path):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700)

    def test_edited_state_or_changed_inventory_is_refused_by_verify(self):
        import json

        self.setup_flat()
        self.success(self.phase("prepare"))
        path = (
            self.plans / ".initiative-recovery" / self.spec["operation"]
            / "state.json"
        )
        original = path.read_bytes()
        invalid = "invalid-initiative-state"
        rows = (
            (lambda state: state.update(spec={}), invalid),
            (lambda state: state.update(phase="adopted"), invalid),
            (lambda state: state.update(after=[]), invalid),
            (lambda state: state.pop("before"), invalid),
            (lambda state: state.pop("neighbors"), invalid),
            (lambda state: state.pop("frontier"), invalid),
            (lambda state: state["after"].update(stranger="other"),
             "invalid-staged-member"),
            (lambda state: state.update(frontier="other"),
             "initiative-frontier-mismatch"),
        )
        for number, (edit, reason) in enumerate(rows):
            with self.subTest(number=number, reason=reason):
                state = json.loads(original)
                edit(state)
                path.write_text(json.dumps(state), encoding="utf-8")
                self.failure(self.phase("verify"), reason)
        path.write_bytes(original)
        for changed in (self.neighbor / "witness.txt", self.parent / "usage.log"):
            with self.subTest(changed=changed):
                content = changed.read_bytes()
                changed.write_bytes(b"later\n")
                self.failure(
                    self.phase("verify"), "initiative-inventory-mismatch"
                )
                changed.write_bytes(content)
        first = self.success(self.phase("verify"))
        self.assertEqual(self.success(self.phase("verify")), first)

    def flat_orders(self):
        absent = self.root / "absent"
        job = {"--job": absent / "job"}
        return {
            "diagnose": {
                "--workspace": absent / "workspace",
                "--target": "10.9.0",
                "--context": absent / "context.json",
                "--output": absent / "plan.json",
            },
            "prepare": {"--manifest": absent / "manifest.json", **job},
            "usage-prefix": {
                "--workspace": absent / "workspace",
                "--repo": absent / "repo",
                "--commit": "0" * 40,
                "--path": "resource-usage.md",
                "--decision": "D-" + "1",
            },
            "verify": job,
            "adopt": job,
            "restore": job,
        }

    def flat_order(self, command, arguments):
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        flat = [item for pair in arguments.items() for item in pair]
        return self.run_cli(compact, command, *flat)

    def refused_order(self, result, codes):
        self.assertIn(result.returncode, codes, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertRegex(result.stderr, r"\Acompact:\S")

    def test_flat_orders_require_each_mandatory_argument(self):
        for command, arguments in self.flat_orders().items():
            for flag in arguments:
                with self.subTest(command=command, missing=flag):
                    rest = {
                        name: value
                        for name, value in arguments.items()
                        if name != flag
                    }
                    result = self.flat_order(command, rest)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(
                        f"compact.py {command}: error: the following "
                        f"arguments are required: {flag}\n",
                        result.stderr,
                    )

    def test_flat_orders_refuse_missing_inputs(self):
        exact = {
            "diagnose": "compact:missing-workspace\n",
            "usage-prefix": "compact:missing-workspace\n",
            "verify": "compact:missing-job\n",
            "adopt": "compact:missing-job\n",
            "restore": "compact:missing-job\n",
        }
        for command, arguments in self.flat_orders().items():
            with self.subTest(command=command):
                result = self.flat_order(command, arguments)
                if command in exact:
                    self.refused_order(result, (2,))
                    self.assertEqual(result.stderr, exact[command])
                else:
                    self.refused_order(result, (1, 2))

    def test_existing_job_orders_report_conflict_for_an_empty_job(self):
        job = self.root / "empty-job"
        job.mkdir()
        for command in ("verify", "adopt", "restore"):
            with self.subTest(command=command):
                result = self.flat_order(command, {"--job": job})
                self.refused_order(result, (1,))
                self.assertTrue(
                    result.stderr.startswith(
                        "compact:existing-operation-conflict:"
                    ),
                    result.stderr,
                )

    def test_repeated_prepare_is_rejected_without_changing_plans(self):
        import errno

        self.setup_flat()
        self.success(self.phase("prepare"))
        before = self.snapshot(self.plans)
        self.failure(self.phase("prepare"), os.strerror(errno.EEXIST))
        self.assertEqual(self.snapshot(self.plans), before)

    def test_main_propagates_the_flat_order_return_code(self):
        compact = sys.modules[InitiativeMigrationFixture.__module__].COMPACT
        job = self.root / "job"
        job.mkdir()
        script = self.root / "injected.py"
        for code in (1, 0):
            with self.subTest(code=code):
                script.write_text(
                    "import sys\n"
                    "sys.path.insert(0, sys.argv[1])\n"
                    "import compact\n"
                    f"compact._cmd_verify = lambda args: {code}\n"
                    "raise SystemExit(compact.main(\n"
                    "    ['verify', '--job', sys.argv[2]]))\n",
                    encoding="utf-8",
                )
                result = self.run_cli(script, compact.parent, job)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
