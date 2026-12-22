import importlib.util
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_heldout_blind_check as base

sys.path.insert(0, str(base.ROOT))
from maintaining.install_root import current_root

SCRIPTS = current_root(base.ROOT) / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("workspace_archive", SCRIPTS / "workspace_archive.py")
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)

ORIGINAL = "docs/plans/old-plan"
MOVED = "docs/plans/.archive/old-plan"
SUFFIX = "verification-records/T/heldout"
SECRET_NAME = "synthetic-private-filename-73.txt"
SECRET_CONTENT = "synthetic-private-content-84"


class ArchivedManifestTests(unittest.TestCase):
    def setUp(self):
        self.helper = base.HeldoutBlindChecks("runTest")
        self.addCleanup(self.helper.doCleanups)
        self.helper.setUp()

    def make_archived(self, **kwargs):
        options = {
            "entries": (),
            "nodes": ("public/node",),
            "gitignore": ("/docs/plans/.archive/",),
        }
        options.update(kwargs)
        repo = self.helper.make_repo(**options)
        archived = repo / MOVED
        reserved = archived / SUFFIX
        reserved.mkdir(parents=True, exist_ok=True)
        base.write(archived / "plan.md", "# Old plan\n")
        (archived / "reports").mkdir(exist_ok=True)
        base.write(reserved / SECRET_NAME, SECRET_CONTENT)
        self.publish(repo)
        return repo

    def publish(self, repo, mutate=None):
        plans = repo / "docs/plans"
        inventory = archive._inventory(repo / MOVED)
        card = dict(
            title="Old plan",
            purpose="p",
            accepted_result="r",
            exclusions=[],
            reusable_decisions=[],
            closed_at=None,
            delivery_state="unknown",
            delivery_links=[],
            verification_links=[],
        )
        entry = dict(
            id="old-plan",
            original=ORIGINAL,
            archive=MOVED,
            state="archived",
            revision=archive._revision(inventory),
            inventory=inventory,
            qualification="0" * 64,
            card=card,
        )
        if mutate is not None:
            mutate(entry)
        catalog = dict(schema=archive.CATALOG_SCHEMA, entries={"old-plan": entry})
        (plans / ".archive/catalog.json").write_bytes(archive._canonical(catalog))
        (plans / "archive-index.md").write_bytes(archive._render_index(catalog))

    def check(self, repo, entry, expected):
        manifest = self.helper.manifest((entry,), name="private-manifest.json")
        before = manifest.read_bytes()
        result = self.helper.run_check(repo, manifest)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertEqual(manifest.read_bytes(), before)
        output = result.stdout + result.stderr
        self.assertNotIn(SECRET_NAME, output)
        self.assertNotIn(SECRET_CONTENT, output)
        self.assertNotIn(before.decode("utf-8"), output)
        self.assertNotIn(manifest.name, output)
        return result

    def test_archived_original_and_explicit_spelling_pass(self):
        repo = self.make_archived()
        for entry in (ORIGINAL + "/" + SUFFIX, MOVED + "/" + SUFFIX):
            with self.subTest(entry=entry):
                result = self.check(repo, entry, 0)
                self.assertIn("entries=2", result.stdout)

    def test_exposure_under_both_spellings(self):
        historical = ORIGINAL + "/" + SUFFIX
        physical = MOVED + "/" + SUFFIX
        repo = self.make_archived(
            nodes=(historical + "/node", physical + "/node"),
            cards=(historical + "/card", physical + "/card"),
            tracked=(historical + "/tracked", physical + "/tracked"),
        )
        # make_repo creates the historical tracked path, so remove its worktree
        # directory while preserving its Git index entry.
        import shutil
        shutil.rmtree(repo / ORIGINAL)

        for entry in (historical, physical):
            with self.subTest(entry=entry):
                result = self.check(repo, entry, 1)
                for exposed in (historical, physical):
                    self.assertEqual(
                        base.counts(result.stdout, exposed),
                        {"index": 1, "cards": 1, "tree": 1},
                        result.stdout,
                    )

    def test_stale_index_is_rejected(self):
        repo = self.make_archived()
        (repo / "docs/plans/archive-index.md").write_text("stale\n", encoding="utf-8")
        self.check(repo, ORIGINAL + "/" + SUFFIX, 2)

    def test_absent_and_foreign_paths_are_rejected(self):
        repo = self.make_archived()
        for entry in (
            "docs/plans/missing/verification-records",
            "elsewhere/missing",
            MOVED + "/not-in-inventory",
        ):
            with self.subTest(entry=entry):
                self.check(repo, entry, 2)

    def test_both_original_and_archive_are_ambiguous(self):
        repo = self.make_archived()
        (repo / ORIGINAL).mkdir(parents=True)
        self.check(repo, ORIGINAL + "/" + SUFFIX, 2)

    def test_symlink_prefix_is_rejected(self):
        repo = self.make_archived()
        original = repo / ORIGINAL
        original.symlink_to(repo / MOVED, target_is_directory=True)
        self.check(repo, ORIGINAL + "/" + SUFFIX, 2)

    def test_non_directory_and_absent_inventory_rows_are_rejected(self):
        repo = self.make_archived()
        for suffix in (SUFFIX + "/" + SECRET_NAME, "verification-records/missing"):
            with self.subTest(suffix=suffix):
                self.check(repo, ORIGINAL + "/" + suffix, 2)

    def test_invalid_revision_is_rejected(self):
        repo = self.make_archived()
        self.publish(repo, lambda entry: entry.update(revision="invalid"))
        self.check(repo, ORIGINAL + "/" + SUFFIX, 2)

    def test_active_normal_path(self):
        entry = "docs/plans/active-plan/verification-records/heldout"
        repo = self.helper.make_repo(entries=(entry,), nodes=("public/node",))
        result = self.check(repo, entry, 0)
        self.assertIn("entries=1", result.stdout)

    def test_invalid_manifest_matrix(self):
        repo = self.make_archived()
        cases = (
            ("unreadable", "{", "unreadable", False),
            ("top-type", json.dumps([]), "schema", False),
            ("schema", json.dumps({"schema": "wrong-schema", "reserved": [MOVED]}), "schema", False),
            ("empty-list", json.dumps({"schema": base.SCHEMA, "reserved": []}), "reserved", False),
            ("reserved-type", json.dumps({"schema": base.SCHEMA, "reserved": "x"}), "reserved", False),
            ("nonstring", json.dumps({"schema": base.SCHEMA, "reserved": [42]}), "non-empty string", True),
            ("empty", json.dumps({"schema": base.SCHEMA, "reserved": [""]}), "non-empty string", True),
            ("backslash", json.dumps({"schema": base.SCHEMA, "reserved": ["public\\node"]}), "not POSIX", True),
            ("nul", json.dumps({"schema": base.SCHEMA, "reserved": ["public\0node"]}), "not POSIX", True),
            ("absolute", json.dumps({"schema": base.SCHEMA, "reserved": ["/public/node"]}), "absolute", True),
            ("dot", json.dumps({"schema": base.SCHEMA, "reserved": ["public/./node"]}), "segment", True),
            ("dotdot", json.dumps({"schema": base.SCHEMA, "reserved": ["public/../node"]}), "segment", True),
            ("empty-segment", json.dumps({"schema": base.SCHEMA, "reserved": ["public//node"]}), "segment", True),
            ("missing", json.dumps({"schema": base.SCHEMA, "reserved": ["missing/directory"]}), "directory", True),
        )
        for name, raw, cause, entry_error in cases:
            with self.subTest(name=name):
                manifest = self.helper.manifest(raw=raw, name="invalid-" + name + ".json")
                result = self.helper.run_check(repo, manifest)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 2, output)
                self.assertIn(cause, output)
                if name == "schema":
                    self.assertIn("schema", result.stderr.lower())
                if entry_error:
                    self.assertIn("entry 1", output)
                self.assertNotIn("unexpected", output.lower())
                self.assertNotIn(SECRET_NAME, output)
                self.assertNotIn(SECRET_CONTENT, output)
                self.assertNotIn(manifest.name, output)
                self.assertNotIn(manifest.read_text(), output)

        link = Path(self.helper.base) / "repo-link"
        link.symlink_to(repo, target_is_directory=True)
        manifest = self.helper.manifest(entries=(MOVED,), name="root-link-manifest.json")
        result = self.helper.run_check(link, manifest)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn("symlink", output.lower())
        for value in ("unexpected", SECRET_NAME, SECRET_CONTENT, manifest.name, manifest.read_text()):
            self.assertNotIn(value, output)

    def test_graft_index_symlinks_are_refused(self):
        for component in ("graft", ".graph", "wiring.json"):
            with self.subTest(component=component):
                repo = self.make_archived()
                target = {"graft": repo / "graft", ".graph": repo / "graft" / ".graph",
                          "wiring.json": repo / "graft" / ".graph" / "wiring.json"}[component]
                external = Path(self.helper.base) / ("relocated-" + component)
                is_directory = target.is_dir()
                target.rename(external)
                target.symlink_to(external, target_is_directory=is_directory)
                manifest = self.helper.manifest(entries=(MOVED,), name="symlink-" + component + ".json")
                result = self.helper.run_check(repo, manifest)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 2, output)
                self.assertIn("symlink", output.lower())
                for value in ("unexpected", SECRET_NAME, SECRET_CONTENT, str(external),
                              manifest.name, manifest.read_text()):
                    self.assertNotIn(value, output)

    def test_archived_roots_and_inventory_diagnostics(self):
        import shutil

        historical_child = ORIGINAL + "/reports/exposed"
        repo = self.make_archived(tracked=(historical_child,))
        shutil.rmtree(repo / ORIGINAL)
        for entry in (ORIGINAL, MOVED):
            with self.subTest(entry=entry):
                result = self.check(repo, entry, 1)
                self.assertEqual(base.counts(result.stdout, ORIGINAL)["tree"], 1)

        repo = self.make_archived()
        for suffix in ("verification-records/missing", SUFFIX + "/" + SECRET_NAME):
            with self.subTest(suffix=suffix):
                result = self.check(repo, ORIGINAL + "/" + suffix, 2)
                self.assertIn("inventory", result.stderr.lower())
                self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        shutil.rmtree(repo / MOVED / "reports")
        result = self.check(repo, ORIGINAL + "/reports", 2)
        self.assertIn("directory", result.stderr.lower())
        self.assertNotIn("inventory", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

    def test_component_failures_and_archive_parent_order(self):
        import shutil

        for broken in (False, True):
            with self.subTest(broken=broken):
                repo = self.make_archived()
                (repo / ORIGINAL).symlink_to(
                    repo / ("missing-target" if broken else MOVED),
                    target_is_directory=True,
                )
                result = self.check(repo, ORIGINAL + "/" + SUFFIX, 2)
                self.assertIn("symlink", result.stderr.lower())
                self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        base.write(repo / ORIGINAL, "not a directory\n")
        result = self.check(repo, ORIGINAL + "/" + SUFFIX, 2)
        self.assertIn("directory", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        shutil.rmtree(repo / "docs/plans/.archive")
        (repo / "docs/plans/.archive").symlink_to(
            repo / "missing-target", target_is_directory=True
        )
        base.write(repo / ORIGINAL, "not a directory\n")
        result = self.check(repo, ORIGINAL + "/" + SUFFIX, 2)
        self.assertIn("symlink", result.stderr.lower())
        self.assertNotIn("directory", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

    def test_invalid_id_and_missing_plan_parent(self):
        import shutil

        invalid = "INVALID_ID"
        self.assertIsNone(archive.ID_RE.fullmatch(invalid))
        self.assertNotIn(invalid, archive.RESERVED)

        repo = self.make_archived()
        (repo / "docs/plans" / invalid).mkdir()
        result = self.check(repo, "docs/plans/" + invalid, 0)
        self.assertNotIn("unexpected", result.stderr.lower())
        result = self.check(repo, "docs/plans/.archive/" + invalid, 2)
        self.assertIn("ambiguous", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        shutil.rmtree(repo / "docs/plans/.archive")
        (repo / "docs/plans/.archive").symlink_to(
            repo / "missing-target", target_is_directory=True
        )
        result = self.check(repo, "docs/plans/.archive/" + invalid, 2)
        self.assertIn("ambiguous", result.stderr.lower())
        self.assertNotIn("symlink", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        shutil.rmtree(repo / "docs/plans")
        result = self.check(repo, MOVED, 2)
        self.assertIn("directory", result.stderr.lower())
        self.assertNotIn("metadata", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

    def test_archive_location_and_metadata_diagnostics(self):
        import shutil

        repo = self.make_archived()
        (repo / ORIGINAL).mkdir(parents=True)
        result = self.check(repo, ORIGINAL, 2)
        self.assertIn("ambiguous", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        shutil.rmtree(repo / MOVED)
        result = self.check(repo, ORIGINAL, 2)
        self.assertIn("ambiguous", result.stderr.lower())
        self.assertNotIn("directory", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

        repo = self.make_archived()
        result = self.check(repo, ORIGINAL + "/" + SUFFIX, 0)
        self.assertNotIn("pending", result.stderr.lower())
        (repo / "docs/plans/.archive/catalog.json").write_text(
            "{", encoding="utf-8"
        )
        result = self.check(repo, ORIGINAL + "/" + SUFFIX, 2)
        self.assertIn("metadata", result.stderr.lower())
        self.assertNotIn("pending", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

    def test_unrecorded_physical_and_active_missing_suffix(self):
        repo = self.make_archived()
        result = self.check(repo, "docs/plans/.archive/unrecorded", 2)
        self.assertIn("ambiguous", result.stderr.lower())
        self.assertNotIn("directory", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

        entry = "docs/plans/active-plan/verification-records/heldout"
        repo = self.helper.make_repo(entries=(entry,), nodes=("public/node",))
        result = self.check(repo, entry + "/missing", 2)
        self.assertIn("directory", result.stderr.lower())
        self.assertNotIn("unexpected", result.stderr.lower())

    def test_pending_transaction_and_active_catalog(self):
        repo = self.make_archived()
        plans = repo / "docs/plans"
        cat = json.loads((plans / ".archive/catalog.json").read_text())
        row = cat["entries"]["old-plan"]
        tx = archive._transaction(
            repo, "archive", "old-plan", repo / ORIGINAL, repo / MOVED,
            row["revision"], row["inventory"], None, None, cat, "0" * 64, "0" * 64,
        )
        transaction = plans / ".archive/transaction.json"
        transaction.write_bytes(archive._canonical(tx))
        result = self.check(repo, ORIGINAL, 2)
        self.assertIn("archive transaction is pending", result.stdout + result.stderr)
        transaction.unlink()

        self.publish(repo, lambda r: r.update(state="active"))
        (repo / MOVED).rename(repo / ORIGINAL)
        result = self.check(repo, ORIGINAL, 1)
        self.assertEqual(base.counts(result.stdout, ORIGINAL)["tree"], 2)
        result = self.check(repo, MOVED, 2)
        self.assertIn("archive path is ambiguous", result.stdout + result.stderr)

    def test_cli_prefers_maintained_workspace_archive_over_decoy(self):
        import subprocess
        import tempfile

        repo = self.make_archived()
        manifest = self.helper.manifest(entries=(ORIGINAL,))
        code = (
            "import runpy, sys; "
            "sys.path.insert(0, sys.argv[1]); "
            "sys.argv = sys.argv[2:]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')"
        )
        with tempfile.TemporaryDirectory() as decoy_dir:
            decoy = Path(decoy_dir)
            (decoy / "workspace_archive.py").write_text(
                "raise AssertionError('decoy imported')\n", encoding="utf-8"
            )
            result = subprocess.run(
                [
                    sys.executable, "-I", "-B", "-c", code,
                    str(decoy), str(base.SCRIPT),
                    "--repo", str(repo), "--manifest", str(manifest),
                ],
                capture_output=True,
                text=True,
            )

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("entries=2", output)
        self.assertNotIn(SECRET_NAME, output)
        self.assertNotIn(SECRET_CONTENT, output)

    def test_graft_index_invalid_inputs(self):
        cases = (
            (None, "unreadable"),
            ("{", "unreadable"),
            ("{}", "node list"),
            ('{"nodes": []}', "node list"),
            ('{"nodes": "invalid"}', "node list"),
            ('{"nodes": [{}]}', "usable path"),
            ('{"nodes": [{"path": 1}]}', "usable path"),
            ('{"nodes": [{"path": ""}]}', "usable path"),
        )
        for raw, diagnostic in cases:
            repo = self.helper.make_repo(entries=("public",), wiring=raw)
            result = self.check(repo, "public", 2)
            output = (result.stdout + result.stderr).lower()
            self.assertIn(diagnostic, output)
            self.assertNotIn("unexpected", output)

    def test_standalone_cli_verifies_literal_archive_directory(self):
        import shutil
        import subprocess
        import tempfile

        repo = self.make_archived()
        manifest = self.helper.manifest(entries=("docs/plans/.archive",))

        with tempfile.TemporaryDirectory() as temp_dir:
            script = Path(temp_dir) / "tools" / "maintaining" / "check.py"
            script.parent.mkdir(parents=True)
            shutil.copyfile(base.SCRIPT, script)
            result = subprocess.run(
                [
                    sys.executable, "-I", "-B", str(script),
                    "--repo", str(repo), "--manifest", str(manifest),
                ],
                capture_output=True,
                text=True,
            )

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("entries=1", output)

    def test_symlinked_repo_ancestor_and_manifest_paths(self):
        repo = self.make_archived()
        manifest = self.helper.manifest(entries=(MOVED,))

        baseline = self.helper.run_check(repo, manifest)
        self.assertEqual(baseline.returncode, 0, baseline.stderr)

        repo_alias = self.helper.base / "repo-parent-alias"
        repo_alias.symlink_to(repo.parent, target_is_directory=True)
        manifest_alias = self.helper.base / "manifest-alias.json"
        manifest_alias.symlink_to(manifest)
        manifest_parent_alias = self.helper.base / "manifest-parent-alias"
        manifest_parent_alias.symlink_to(manifest.parent, target_is_directory=True)

        cases = (
            (repo_alias / repo.name, manifest, "repository"),
            (repo, manifest_alias, "manifest"),
            (repo, manifest_parent_alias / manifest.name, "manifest"),
        )
        for candidate_repo, candidate_manifest, category in cases:
            with self.subTest(category=category, path=str(candidate_manifest)):
                result = self.helper.run_check(candidate_repo, candidate_manifest)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 2, output)
                self.assertIn(category, output.lower())
                self.assertIn("symlink", output.lower())
                self.assertNotIn(SECRET_NAME, output)
                self.assertNotIn(SECRET_CONTENT, output)

    def test_archive_case_alias_cannot_hide_historical_exposure(self):
        repo = self.make_archived(nodes=(ORIGINAL + "/node",))
        alias = "docs/plans/.ARCHIVE/old-plan"
        canonical_dir = repo / MOVED
        alias_dir = repo / alias
        case_insensitive = alias_dir.exists() and alias_dir.samefile(canonical_dir)

        result = self.check(repo, alias, 2)
        output = (result.stdout + result.stderr).lower()
        if case_insensitive:
            self.assertIn("ambiguous", output)
        else:
            self.assertFalse(alias_dir.exists())

    def test_cards_scandir_error_is_reported_by_real_cli(self):
        import subprocess

        repo = self.make_archived(cards=(MOVED + "/card",))
        manifest = self.helper.manifest(entries=(MOVED,))
        target = repo / "graft" / MOVED
        child = r'''
import os
import runpy
import sys

script, repo, manifest, target = sys.argv[1:]
def audit(event, args):
    if event == "os.scandir" and os.fsdecode(args[0]) == target:
        raise OSError("synthetic directory access failure")
sys.addaudithook(audit)
sys.argv = [script, "--repo", repo, "--manifest", manifest]
runpy.run_path(script, run_name="__main__")
'''
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", child, str(base.SCRIPT),
             str(repo), str(manifest), str(target)],
            capture_output=True,
            text=True,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn("cards unreadable", output.lower())
        self.assertNotIn("unexpected", output.lower())
        self.assertNotIn(SECRET_NAME, output)
        self.assertNotIn(SECRET_CONTENT, output)

    def test_untracked_gitignore_in_ignored_archive_is_rejected(self):
        repo = self.make_archived(
            cards=(MOVED + "/card",),
            nodes=(ORIGINAL + "/node",),
        )
        (repo / MOVED / ".gitignore").write_bytes(
            b"*.txt # PRIVATEMARKER\n"
        )

        result = self.check(repo, MOVED, 2)
        output = result.stdout + result.stderr
        self.assertIn("ignore", output.lower())
        self.assertNotIn("PRIVATEMARKER", output)
        self.assertNotIn(SECRET_NAME, output)
        self.assertNotIn(SECRET_CONTENT, output)

    def test_tracked_gitignore_in_active_repo_is_rejected(self):
        repo = self.helper.make_repo(
            entries=("ordinary",),
            nodes=("public/node",),
            tracked=("ordinary/.gitignore",),
        )
        (repo / "ordinary" / ".gitignore").write_bytes(
            b"*.txt # PRIVATEMARKER\n"
        )

        result = self.check(repo, "ordinary", 2)
        output = result.stdout + result.stderr
        self.assertIn("ignore", output.lower())
        self.assertNotIn("PRIVATEMARKER", output)
        self.assertNotIn(SECRET_NAME, output)
        self.assertNotIn(SECRET_CONTENT, output)

    def test_prefix_case_alias_is_checked(self):
        repo = self.make_archived(cards=(MOVED + "/card",))
        entry = MOVED.replace("docs/plans/", "docs/PLANS/", 1)
        result = self.check(repo, entry, 2)
        self.assertIn("ambiguous", (result.stdout + result.stderr).lower())

    def test_card_exactly_at_moved(self):
        repo = self.make_archived(cards=(MOVED,))

        result = self.check(repo, MOVED, 1)
        self.assertEqual(base.counts(result.stdout, MOVED)["cards"], 1)

    def test_linked_prefix_is_counted_without_following(self):
        repo = self.make_archived(cards=())
        external = self.helper.base / "external-linked-prefix"
        base.write(external / "plans" / ".archive" / "old-plan" / "a", "a")
        base.write(external / "plans" / ".archive" / "old-plan" / "b", "b")
        base.write(external / "plans" / "old-plan" / "a", "a")
        base.write(external / "plans" / "old-plan" / "b", "b")

        prefix = repo / "graft" / "docs"
        prefix.parent.mkdir(parents=True, exist_ok=True)
        prefix.symlink_to(external, target_is_directory=True)

        for entry in (ORIGINAL, MOVED):
            with self.subTest(entry=entry):
                result = self.check(repo, entry, 1)
                self.assertEqual(base.counts(result.stdout, entry)["cards"], 1)

    def test_nested_physical_and_historical_cards(self):
        repo = self.make_archived(
            cards=(MOVED + "/deep/a", MOVED + "/deep/b", ORIGINAL + "/file")
        )

        for entry, expected in ((ORIGINAL, 1), (MOVED, 2)):
            with self.subTest(entry=entry):
                result = self.check(repo, entry, 1)
                self.assertEqual(base.counts(result.stdout, entry)["cards"], expected)

    def test_missing_repo_reports_repo_diagnostic(self):
        repo = self.helper.base / "missing-repo"
        manifest = self.helper.manifest(entries=(MOVED,))

        result = self.helper.run_check(repo, manifest)

        self.assertEqual(result.returncode, 2)
        diagnostic = (result.stdout + result.stderr).lower()
        self.assertIn("repo", diagnostic)
        self.assertNotIn("unexpected", diagnostic)

    def test_darwin_system_aliases(self):
        import os
        from unittest.mock import patch
        from maintaining import heldout_blind_check as checker

        previous_cwd = os.getcwd()
        try:
            os.chdir(self.helper.base)
            self.assertNotEqual(Path.cwd(), Path("/"))

            for alias in ("var", "tmp", "etc"):
                link = "/" + alias
                path = Path(link) / "complete" / "path"

                def is_link(component):
                    return str(component) == link

                with patch.object(Path, "is_symlink", is_link):
                    with patch.object(checker.os, "readlink", return_value="private/" + alias):
                        with patch.object(checker.sys, "platform", "darwin"):
                            checker.check_path_components(path, "invalid path")

                        with patch.object(checker.sys, "platform", "linux"):
                            with self.assertRaises(checker.InputError):
                                checker.check_path_components(path, "invalid path")

                    with patch.object(checker.os, "readlink", return_value="private/wrong"):
                        with patch.object(checker.sys, "platform", "darwin"):
                            with self.assertRaises(checker.InputError):
                                checker.check_path_components(path, "invalid path")

            def is_other_link(component):
                return str(component) == "/other"

            with patch.object(Path, "is_symlink", is_other_link):
                with patch.object(checker.os, "readlink", return_value="private/other"):
                    with patch.object(checker.sys, "platform", "darwin"):
                        with self.assertRaises(checker.InputError):
                            checker.check_path_components(
                                Path("/other/complete/path"), "invalid path"
                            )
        finally:
            os.chdir(previous_cwd)

    def test_empty_git_listing(self):
        repo = self.helper.make_repo(
            entries=("ordinary",), nodes=("public/node",), readme=False
        )
        manifest = self.helper.manifest(entries=("ordinary",))
        result = self.helper.run_check(repo, manifest)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("git listed no visible file", result.stdout + result.stderr)

    def test_git_could_not_run(self):
        import os
        from unittest import mock

        repo = self.make_archived()
        manifest = self.helper.manifest(entries=(MOVED,))
        with mock.patch.dict(os.environ, PATH=""):
            result = self.helper.run_check(repo, manifest)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn("git could not run", output)
        self.assertNotIn("unexpected", output.lower())

    def test_invalid_git_repo(self):
        import os
        from unittest import mock

        repo = self.make_archived()
        manifest = self.helper.manifest(entries=(MOVED,))
        (repo / ".git").rename(self.helper.base / (repo.name + "-git"))
        with mock.patch.dict(os.environ, GIT_CEILING_DIRECTORIES=str(repo.parent)):
            result = self.helper.run_check(repo, manifest)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn("git ls-files", output)

    def test_literal_pathspec_detects_reserved_ignore_file(self):
        repo = self.make_archived()
        base.write(repo / ":(exclude)*" / ".gitignore", SECRET_CONTENT)

        result = self.check(repo, ":(exclude)*", 2)

        self.assertIn("ignore", result.stdout + result.stderr)

    def test_index_only_non_utf8_path_counts_as_tree(self):
        import os
        import subprocess

        repo = self.make_archived()
        (repo / "ordinary").mkdir(parents=True, exist_ok=True)
        blob = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", ":README.md"],
            check=True,
            capture_output=True,
        ).stdout.strip()
        subprocess.run(
            [
                b"git", b"-C", os.fsencode(repo), b"update-index",
                b"--add", b"--cacheinfo", b"100644", blob,
                b"ordinary/nonutf-\xff",
            ],
            check=True,
            capture_output=True,
        )

        result = self.check(repo, "ordinary", 1)

        self.assertEqual(base.counts(result.stdout, "ordinary")["tree"], 1)

    def test_child_symlink_counts_as_one_card(self):
        repo = self.make_archived()
        outside = self.helper.base / "outside-cards"
        base.write(outside / "marker-one", "first marker")
        base.write(outside / "marker-two", "second marker")
        sub = repo / "graft" / MOVED / "sub"
        sub.parent.mkdir(parents=True, exist_ok=True)
        sub.symlink_to(outside, target_is_directory=True)

        result = self.check(repo, MOVED, 1)

        self.assertEqual(base.counts(result.stdout, MOVED)["cards"], 1)

    def test_reserved_prefix_without_trailing_slash_is_ambiguous(self):
        repo = self.make_archived()
        result = self.check(repo, "docs/PLANS", 2)
        self.assertIn("ambiguous", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
