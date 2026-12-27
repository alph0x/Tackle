import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_footprint as base


PAYLOAD = {
    "origen": [
        {"espacio": "norte", "tarea": "T-0001", "recibo": "north-approval",
         "historia": "aprobación", "obligacion": "o1"},
        {"espacio": "sur", "tarea": "T-0001", "recibo": "south-edit",
         "historia": "edición", "obligacion": "o2"},
        {"espacio": "sur", "tarea": "T-0002", "recibo": "south-close",
         "historia": "cierre", "obligacion": "o3"},
    ],
    "destino": [
        {"espacio": "norte", "tarea": "T-0001", "recibo": "north-approval",
         "historia": "aprobación", "obligacion": "o1",
         "hijo": "lector", "local": "T-0001"},
        {"espacio": "sur", "tarea": "T-0001", "recibo": "south-edit",
         "historia": "edición", "obligacion": "o2",
         "hijo": "editor", "local": "T-0001"},
        {"espacio": "sur", "tarea": "T-0002", "recibo": "south-close",
         "historia": "cierre", "obligacion": "o3",
         "hijo": "editor", "local": "T-0002"},
    ],
    "enlaces": [
        {"desde": ["sur", "T-0002"], "hasta": ["norte", "T-0001"],
         "contrato": "lectura", "revision": "v1 integrada"},
    ],
}


class ArchiveRefusals(unittest.TestCase):
    def setUp(self):
        self.fixture = base.ArchivedRecords("runTest")
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.records = self.fixture.archived / "verification-records"
        self.packed = self.fixture.archived / "verification-records.tar.xz"
        self.note = self.fixture.archived / "verification-records.COMPRESSED.json"

    def assert_refusal(self, result, code, **fields):
        exit_code, response, _ = result
        self.assertEqual(exit_code, 4)
        self.assertEqual(response, {"refused": code, **fields})

    def close(self, *names):
        for name in names:
            folder = self.records / name
            self.addCleanup(lambda folder=folder: folder.exists() and os.chmod(folder, 0o700))
            os.chmod(folder, 0o555)
        self.fixture.publish()

    def test_read_only_folders_are_compressed_and_return_with_their_modes(self):
        self.close("sub", "empty", "T", ".")
        before = base.snapshot(self.fixture.plans)
        self.assertEqual(self.fixture.compress()[0], 0)
        self.assertEqual(sorted(os.listdir(self.records)), ["T"])
        for kept in (self.records, self.records / "T"):
            self.assertEqual(kept.stat().st_mode & 0o7777, 0o555)
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_read_only_folders_of_another_owner_are_refused_before_any_change(self):
        other = os.getuid() + 1
        for mode in (0o555, 0o775, 0o575):
            os.chmod(self.records / "sub", mode)
            self.fixture.publish()
            before = base.snapshot(self.fixture.plans)
            with self.subTest(mode=oct(mode)), mock.patch.object(base.footprint.os, "geteuid", lambda: other):
                self.assert_refusal(self.fixture.compress(), "records-not-writable", id="old-plan")
            self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_kept_folders_of_another_owner_are_refused_before_any_restore(self):
        self.assertEqual(self.fixture.compress()[0], 0)
        before = base.snapshot(self.fixture.plans)
        real = os.lstat

        def lstat(path, *args, **kwargs):
            info = real(path, *args, **kwargs)
            if os.fspath(path) != str(self.records / "T"):
                return info
            return mock.Mock(st_mode=info.st_mode, st_uid=info.st_uid + 1)

        with mock.patch.object(base.footprint.os, "lstat", lstat):
            self.assert_refusal(self.fixture.compress("expand"), "records-not-writable", id="old-plan")
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_an_archive_folder_closed_to_writing_is_a_permission_problem(self):
        self.assertEqual(self.fixture.compress()[0], 0)
        folder = self.fixture.archived.parent
        self.addCleanup(os.chmod, folder, 0o755)
        before = base.snapshot(self.fixture.archived)
        os.chmod(folder, 0o555)
        self.assert_refusal(self.fixture.compress("expand"), "permission-denied", id="old-plan")
        os.chmod(folder, 0o755)
        self.assertEqual(base.snapshot(self.fixture.archived), before)
        self.assertEqual(self.fixture.compress("expand")[0], 0)

    def test_a_kept_file_whose_mode_is_right_needs_no_change_of_mode(self):
        before = base.snapshot(self.fixture.plans)
        kept = self.records / "a.txt"
        content, mode = kept.read_bytes(), kept.stat().st_mode & 0o7777
        self.assertEqual(self.fixture.compress()[0], 0)
        kept.write_bytes(content)
        os.chmod(kept, mode)
        real = os.chmod

        def chmod(path, *args, **kwargs):
            if os.fspath(path) == str(kept):
                raise PermissionError(1, "not the owner")
            return real(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "chmod", chmod):
            self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_a_plan_folder_closed_after_archiving_opens_and_returns_to_its_archived_mode(self):
        before = base.snapshot(self.fixture.plans)
        for command in ("compress", "expand"):
            os.chmod(self.fixture.archived, 0o555)
            self.assertEqual(self.fixture.compress(command)[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_only_the_owner_and_root_can_open_a_folder(self):
        owner = self.records.stat().st_uid
        for user, expected in ((owner, True), (0, True), (owner + 1, False)):
            with self.subTest(user=user), mock.patch.object(base.footprint.os, "geteuid", lambda: user):
                self.assertIs(bool(base.footprint.can_open(str(self.records))), expected)
        with mock.patch.object(base.footprint.os, "geteuid", lambda: 1), \
                mock.patch.object(base.footprint.os, "lstat", lambda path: mock.Mock(st_uid=5, st_mode=0o40755)):
            self.assertFalse(base.footprint.can_open(str(self.records)))

    def test_a_read_only_plan_folder_is_compressed_and_keeps_its_mode(self):
        self.addCleanup(os.chmod, self.fixture.archived, 0o755)
        os.chmod(self.fixture.archived, 0o555)
        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)
        self.assertEqual(self.fixture.compress()[0], 0)
        self.assertEqual(self.fixture.archived.stat().st_mode & 0o7777, 0o555)
        self.assertEqual(self.fixture.compress()[1], {"refused": "already-compressed", "id": "old-plan"})
        self.assertEqual(self.fixture.archived.stat().st_mode & 0o7777, 0o555)
        os.chmod(self.fixture.archived, 0o755)  # what a run cut by force leaves behind
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_an_interrupted_removal_of_read_only_folders_is_recovered(self):
        self.close("sub")
        before = base.snapshot(self.fixture.plans)
        real = os.unlink

        def unlink(path, *args, **kwargs):
            if os.fspath(path) == str(self.records / "a.txt"):
                raise OSError(5, "input/output error")
            return real(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "unlink", unlink):
            self.assert_refusal(self.fixture.compress(), "restore-required", id="old-plan", recovery="expand")
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_links_replacing_archive_or_note_are_refused(self):
        exit_code, _, _ = self.fixture.compress()
        self.assertEqual(exit_code, 0)
        external = self.fixture.base / "external"
        external.write_bytes(b"external contents\n")

        for name in ("archive", "note"):
            for target_kind in ("self", "external"):
                with self.subTest(name=name, target=target_kind):
                    path = self.packed if name == "archive" else self.note
                    saved = self.fixture.base / "saved-component"
                    path.rename(saved)
                    try:
                        target = path.name if target_kind == "self" else str(external)
                        path.symlink_to(target)
                        before = base.snapshot(self.fixture.plans)

                        for command in ("compress", "expand"):
                            self.assert_refusal(
                                self.fixture.compress(command),
                                "archive-link",
                                id="old-plan",
                            )
                            self.assertEqual(base.snapshot(self.fixture.plans), before)
                            self.assertTrue(path.is_symlink())
                            self.assertEqual(os.readlink(path), target)
                            self.assertEqual(
                                external.read_bytes(), b"external contents\n"
                            )
                    finally:
                        if os.path.lexists(path):
                            path.unlink()
                        saved.rename(path)

    def test_partial_removal_is_recoverable_by_expand(self):
        payload_path = self.records / "associations.json"
        payload_bytes = (
            json.dumps(PAYLOAD, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        ).encode("utf-8")
        payload_path.write_bytes(payload_bytes)
        self.fixture.publish()
        inventory = self.fixture.inventory
        before = base.snapshot(self.fixture.plans)
        original_unlink = os.unlink
        removed = []

        def deny_second_record_unlink(path, *args, **kwargs):
            candidate = os.path.abspath(os.fsdecode(path))
            records = os.path.abspath(self.records)
            if os.path.commonpath((records, candidate)) == records:
                if removed:
                    raise PermissionError("synthetic record unlink denial")
                result = original_unlink(path, *args, **kwargs)
                removed.append(candidate)
                return result
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "unlink", deny_second_record_unlink):
            result = self.fixture.compress()

        self.assert_refusal(
            result, "restore-required", id="old-plan", recovery="expand"
        )
        self.assertEqual(len(removed), 1)
        self.assertFalse(os.path.lexists(removed[0]))
        self.assertTrue(self.packed.is_file())
        self.assertTrue(self.note.is_file())

        exit_code, response, _ = self.fixture.compress("expand")
        self.assertEqual(exit_code, 0)
        self.assertEqual(response["id"], "old-plan")
        self.assertEqual(base.archive._inventory(self.fixture.archived), inventory)
        self.assertEqual(base.snapshot(self.fixture.plans), before)
        self.assertEqual(payload_path.read_bytes(), payload_bytes)
        self.assertEqual(json.loads(payload_path.read_text(encoding="utf-8")), PAYLOAD)
        self.assertFalse(os.path.lexists(self.packed))
        self.assertFalse(os.path.lexists(self.note))

    def test_expand_note_unlink_denial_preserves_restored_records(self):
        self.fixture.publish()
        inventory = self.fixture.inventory
        before = base.snapshot(self.fixture.plans)
        exit_code, _, _ = self.fixture.compress()
        self.assertEqual(exit_code, 0)
        self.assertTrue(self.packed.is_file())
        self.assertTrue(self.note.is_file())

        original_unlink = os.unlink

        def deny_note_unlink(path, *args, **kwargs):
            if os.path.abspath(os.fsdecode(path)) == os.path.abspath(self.note):
                raise PermissionError("synthetic note unlink denial")
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "unlink", deny_note_unlink):
            result = self.fixture.compress("expand")

        self.assert_refusal(
            result,
            "records-restored",
            id="old-plan",
            recovery="note-cleanup-required",
        )
        self.assertFalse(os.path.lexists(self.packed))
        self.assertTrue(self.note.is_file())
        self.note.unlink()
        self.assertEqual(base.archive._inventory(self.fixture.archived), inventory)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_preflight_permission_error_refuses_without_artifacts(self):
        before = base.snapshot(self.fixture.plans)

        with mock.patch.object(
            base.footprint,
            "tree_rows",
            side_effect=PermissionError("synthetic preflight denial"),
        ):
            self.assert_refusal(self.fixture.compress(), "permission-denied", id="old-plan")

        self.assertFalse(os.path.lexists(self.packed))
        self.assertFalse(os.path.lexists(self.note))
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_expand_refuses_fifo_note_without_blocking(self):
        import signal

        self.fixture.publish()
        exit_code, _, _ = self.fixture.compress()
        self.assertEqual(exit_code, 0)
        self.note.unlink()
        os.mkfifo(self.note)

        def timeout(signum, frame):
            raise TimeoutError("expand blocked opening FIFO note")

        previous_handler = signal.signal(signal.SIGALRM, timeout)
        previous_alarm = signal.alarm(5)
        try:
            exit_code, response, _ = self.fixture.compress("expand")
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_handler)
            if previous_alarm:
                signal.alarm(previous_alarm)

        self.assertEqual(exit_code, 4)
        self.assertEqual(response["refused"], "unsupported-file")
        self.assertTrue(self.packed.is_file())
        self.assertTrue(os.path.lexists(self.note))

    def test_expand_refuses_note_replaced_with_fifo_before_open(self):
        import signal

        self.fixture.publish()
        exit_code, _, _ = self.fixture.compress()
        self.assertEqual(exit_code, 0)
        self.assertTrue(self.note.is_file())

        original_open = os.open
        replaced = False

        def replace_before_open(path, *args, **kwargs):
            nonlocal replaced
            if (
                not replaced
                and isinstance(path, (str, bytes, os.PathLike))
                and os.path.abspath(os.fsdecode(path)) == os.path.abspath(self.note)
            ):
                self.note.unlink()
                os.mkfifo(self.note)
                replaced = True
            return original_open(path, *args, **kwargs)

        def timeout(signum, frame):
            raise TimeoutError("expand blocked opening FIFO note")

        previous_handler = signal.signal(signal.SIGALRM, timeout)
        previous_alarm = signal.alarm(5)
        try:
            with mock.patch.object(base.footprint.os, "open", replace_before_open):
                exit_code, response, _ = self.fixture.compress("expand")
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_handler)
            if previous_alarm:
                signal.alarm(previous_alarm)

        self.assertTrue(replaced)
        self.assertEqual(exit_code, 4)
        self.assertEqual(response["refused"], "unsupported-file")
        self.assertTrue(self.packed.is_file())
        self.assertTrue(os.path.lexists(self.note))

    def test_erofs_during_partial_removal_requires_expand(self):
        import errno

        self.fixture.publish()
        inventory = self.fixture.inventory
        before = base.snapshot(self.fixture.plans)
        original_unlink = os.unlink
        removed = []

        def fail_second_record_unlink(path, *args, **kwargs):
            candidate = os.path.abspath(os.fsdecode(path))
            records = os.path.abspath(self.records)
            if os.path.commonpath((records, candidate)) == records:
                if removed:
                    raise OSError(errno.EROFS, "synthetic read-only filesystem")
                result = original_unlink(path, *args, **kwargs)
                removed.append(candidate)
                return result
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(
            base.footprint.os, "unlink", fail_second_record_unlink
        ):
            result = self.fixture.compress()

        self.assert_refusal(
            result, "restore-required", id="old-plan", recovery="expand"
        )
        self.assertEqual(len(removed), 1)
        self.assertFalse(os.path.lexists(removed[0]))
        self.assertTrue(self.packed.is_file())
        self.assertTrue(self.note.is_file())

        exit_code, response, _ = self.fixture.compress("expand")
        self.assertEqual(exit_code, 0)
        self.assertEqual(response["id"], "old-plan")
        self.assertEqual(base.archive._inventory(self.fixture.archived), inventory)
        self.assertEqual(base.snapshot(self.fixture.plans), before)
        self.assertFalse(os.path.lexists(self.packed))
        self.assertFalse(os.path.lexists(self.note))

    def test_foreign_file_before_rmdir_refuses_compression(self):
        self.fixture.publish()
        original_rmdir = os.rmdir
        foreign = []

        def add_foreign_before_rmdir(path, *args, **kwargs):
            candidate = os.path.abspath(os.fsdecode(path))
            records = os.path.abspath(self.records)
            if not foreign and os.path.commonpath((records, candidate)) == records:
                extra = Path(candidate) / "foreign-record"
                extra.write_bytes(b"foreign\n")
                foreign.append(extra)
            return original_rmdir(path, *args, **kwargs)

        with mock.patch.object(
            base.footprint.os, "rmdir", add_foreign_before_rmdir
        ):
            result = self.fixture.compress()

        self.assertEqual(len(foreign), 1)
        self.assert_refusal(result, "restore-conflict", id="old-plan",
                            changed=[os.fspath(foreign[0].relative_to(self.fixture.archived))])
        self.assertEqual(foreign[0].read_bytes(), b"foreign\n")
        self.assertTrue(self.packed.is_file())
        self.assertTrue(self.note.is_file())
        self.assert_refusal(
            self.fixture.compress("expand"), "restore-conflict", id="old-plan",
            changed=[os.fspath(foreign[0].relative_to(self.fixture.archived))]
        )
        self.assertEqual(foreign[0].read_bytes(), b"foreign\n")
        self.assertTrue(self.packed.is_file())
        self.assertTrue(self.note.is_file())

    def test_expand_hash_permission_denied_without_writes(self):
        self.fixture.publish()
        self.assertEqual(self.fixture.compress()[0], 0)
        before = base.snapshot(self.fixture.plans)
        with mock.patch.object(
            base.footprint, "sha256_file", side_effect=PermissionError("hash denied")
        ):
            self.assert_refusal(
                self.fixture.compress("expand"), "permission-denied", id="old-plan"
            )
        self.assertEqual(base.snapshot(self.fixture.plans), before)
        self.assertEqual(self.fixture.compress("expand")[0], 0)

    def test_note_publish_eio_preserves_tree_and_retry_succeeds(self):
        import errno

        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)
        with mock.patch.object(
            base.footprint, "write_json", side_effect=OSError(errno.EIO, "note failed")
        ):
            self.assert_refusal(
                self.fixture.compress(), "archive-io-error", id="old-plan"
            )
        self.assertFalse(os.path.lexists(self.packed))
        self.assertFalse(os.path.lexists(self.note))
        self.assertEqual(base.snapshot(self.fixture.plans), before)
        self.assertEqual(self.fixture.compress()[0], 0)
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_access_denial_refuses_writable_directory(self):
        directory = self.records / "sub"
        self.assertTrue(directory.stat().st_mode & 0o222)
        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)
        original_access = os.access

        def access(path, mode, *args, **kwargs):
            if os.path.abspath(os.fsdecode(path)) == os.path.abspath(directory):
                return False
            return original_access(path, mode, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "access", access):
            self.assert_refusal(
                self.fixture.compress(), "records-not-writable", id="old-plan"
            )
        self.assertFalse(os.path.lexists(self.packed))
        self.assertFalse(os.path.lexists(self.note))
        self.assertEqual(base.snapshot(self.fixture.plans), before)
        self.assertEqual(self.fixture.compress()[0], 0)

    def test_expand_archive_unlink_eio_requires_recovery(self):
        import errno

        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)
        self.assertEqual(self.fixture.compress()[0], 0)
        original_unlink = os.unlink

        def fail_archive(path, *args, **kwargs):
            if os.path.abspath(os.fsdecode(path)) == os.path.abspath(self.packed):
                raise OSError(errno.EIO, "archive unlink failed")
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "unlink", fail_archive):
            self.assert_refusal(
                self.fixture.compress("expand"),
                "restore-required", id="old-plan", recovery="expand",
            )
        self.assertTrue(self.packed.is_file())
        self.assertTrue(self.note.is_file())
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_expand_note_unlink_eio_requires_cleanup(self):
        import errno

        self.fixture.publish()
        inventory = self.fixture.inventory
        before = base.snapshot(self.fixture.plans)
        self.assertEqual(self.fixture.compress()[0], 0)
        original_unlink = os.unlink

        def fail_note(path, *args, **kwargs):
            if os.path.abspath(os.fsdecode(path)) == os.path.abspath(self.note):
                raise OSError(errno.EIO, "note unlink failed")
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "unlink", fail_note):
            self.assert_refusal(
                self.fixture.compress("expand"),
                "records-restored", id="old-plan", recovery="note-cleanup-required",
            )
        self.assertFalse(os.path.lexists(self.packed))
        self.assertTrue(self.note.is_file())
        self.note.unlink()
        self.assertEqual(base.archive._inventory(self.fixture.archived), inventory)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_remove_siblings_in_lexical_order_and_recover(self):
        first, second = self.records / "a", self.records / "zzzz"
        first.write_text("first")
        second.write_text("second")
        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)
        original_unlink = os.unlink

        def deny_first(path, *args, **kwargs):
            if os.path.abspath(os.fsdecode(path)) == os.path.abspath(first):
                raise PermissionError("first sibling denied")
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "unlink", deny_first):
            self.assert_refusal(
                self.fixture.compress(),
                "restore-required", id="old-plan", recovery="expand",
            )
        self.assertTrue(first.is_file())
        self.assertTrue(second.is_file())
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_restore_siblings_in_lexical_order_and_recover(self):
        first, second = self.records / "a-long", self.records / "z"
        first.write_text("first")
        second.write_text("second")
        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)
        self.assertEqual(self.fixture.compress()[0], 0)
        original_rename = os.rename

        def deny_first(src, dst, *args, **kwargs):
            if os.path.abspath(os.fsdecode(dst)) == os.path.abspath(first):
                raise PermissionError("first sibling denied")
            return original_rename(src, dst, *args, **kwargs)

        with mock.patch.object(base.footprint.os, "rename", deny_first):
            self.assert_refusal(
                self.fixture.compress("expand"),
                "restore-required", id="old-plan", recovery="expand",
            )
        self.assertFalse(os.path.lexists(first))
        self.assertFalse(os.path.lexists(second))
        self.assertEqual(self.fixture.compress("expand")[0], 0)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_orphan_cleanup_refuses_foreign_or_unremovable_container(self):
        self.fixture.publish()
        before = base.snapshot(self.records)
        marker = self.fixture.base / "rollback-marker"
        marker.write_bytes(b"outside-marker")
        real_unlink = os.unlink

        for scenario in ("replacement", "symlink", "permission"):
            with self.subTest(scenario=scenario):
                expected = {}

                def fail_write(*args, **kwargs):
                    if scenario == "replacement":
                        replacement = self.fixture.base / "replacement-container"
                        replacement.write_bytes(b"foreign-container")
                        os.replace(replacement, self.packed)
                        expected["bytes"] = b"foreign-container"
                    elif scenario == "symlink":
                        real_unlink(self.packed)
                        os.symlink(marker, self.packed)
                    else:
                        expected["bytes"] = self.packed.read_bytes()
                    raise OSError(5, "simulated note-write error")

                def selective_unlink(path, *args, **kwargs):
                    if scenario == "permission" and os.fsdecode(path) == os.fspath(self.packed):
                        raise PermissionError("simulated cleanup denial")
                    return real_unlink(path, *args, **kwargs)

                try:
                    with mock.patch.object(base.footprint, "write_json", side_effect=fail_write), \
                         mock.patch.object(base.footprint.os, "unlink", side_effect=selective_unlink):
                        result = self.fixture.compress()

                    self.assert_refusal(result, "archive-cleanup-required", id="old-plan")
                    self.assertEqual(base.snapshot(self.records), before)
                    self.assertFalse(os.path.lexists(self.note))
                    self.assertEqual(marker.read_bytes(), b"outside-marker")
                    if scenario == "symlink":
                        self.assertTrue(self.packed.is_symlink())
                        self.assertEqual(os.readlink(self.packed), os.fspath(marker))
                    else:
                        self.assertFalse(self.packed.is_symlink())
                        self.assertEqual(self.packed.read_bytes(), expected["bytes"])
                finally:
                    if os.path.lexists(self.packed):
                        real_unlink(self.packed)

    def test_space_permission_error_propagates(self):
        with mock.patch.object(base.footprint.shutil, "disk_usage",
                               side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                base.footprint.main([
                    "space", "--path", os.fspath(self.fixture.base),
                    "--floor-bytes", "1",
                ])

    def test_expand_refuses_archive_with_link_and_missing_members(self):
        import hashlib
        import tarfile

        self.assertEqual(self.fixture.compress()[0], 0)

        witness = self.fixture.base / "witness"
        witness.mkdir()
        os.chmod(witness, 0o751)
        marker = witness / "marker"
        marker.write_bytes(b"witness marker\n")

        replacement = self.fixture.base / "replacement.tar.xz"
        with tarfile.open(replacement, "w:xz") as archive:
            directory = tarfile.TarInfo("verification-records")
            directory.type = tarfile.DIRTYPE
            directory.mode = 0o755
            archive.addfile(directory)

            link = tarfile.TarInfo("verification-records/link")
            link.type = tarfile.SYMTYPE
            link.linkname = str(witness)
            archive.addfile(link)

        replacement.replace(self.packed)
        new_digest = hashlib.sha256(self.packed.read_bytes()).hexdigest()
        note = json.loads(self.note.read_text())
        note["archive_sha256"] = new_digest
        self.note.write_text(json.dumps(note))

        packed_before = self.packed.read_bytes()
        note_before = self.note.read_bytes()
        before = base.snapshot(self.fixture.plans)

        exit_code, response, _ = self.fixture.compress("expand")

        self.assertEqual(exit_code, 4)
        self.assertIn(
            response.get("refused"),
            ("archive-incomplete", "archive-member-unexpected", "round-trip-mismatch"),
        )
        self.assertEqual(witness.stat().st_mode & 0o7777, 0o751)
        self.assertEqual(marker.read_bytes(), b"witness marker\n")
        self.assertEqual(self.packed.read_bytes(), packed_before)
        self.assertEqual(self.note.read_bytes(), note_before)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_preexisting_partial_is_preserved(self):
        self.fixture.publish()
        partial = self.fixture.archived / base.footprint.PARTIAL
        contents = b"preexisting partial contents\n"
        partial.write_bytes(contents)
        before = base.snapshot(self.fixture.plans)

        self.assert_refusal(
            self.fixture.compress(), "partial-exists", id="old-plan"
        )
        self.assertEqual(partial.read_bytes(), contents)
        self.assertEqual(base.snapshot(self.fixture.plans), before)

    def test_fifo_at_note_or_packed_refuses_compression(self):
        import stat

        self.fixture.publish()
        before = base.snapshot(self.fixture.plans)

        for path in (self.note, self.packed):
            with self.subTest(path=path):
                os.mkfifo(path)
                try:
                    self.assert_refusal(
                        self.fixture.compress(),
                        "unsupported-file",
                        name=path.name,
                    )
                    self.assertTrue(stat.S_ISFIFO(os.lstat(path).st_mode))
                finally:
                    path.unlink()

                self.assertEqual(base.snapshot(self.fixture.plans), before)


if __name__ == "__main__":
    unittest.main()
