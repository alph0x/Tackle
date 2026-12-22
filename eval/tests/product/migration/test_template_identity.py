"""Identity checks for migration template preparation."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from eval.tests.product.migration import test_compact_migration as migration
from eval.tests.product.migration import test_content_symlinks as links


class TemplateIdentityTests(unittest.TestCase):
    def setUp(self):
        self.harness = migration.CompactMigrationTests('runTest')

    def test_installed_identity_matches_real_copy(self):
        with tempfile.TemporaryDirectory() as scratch:
            lab = Path(scratch)
            identity = self.harness.installed_tree_sha(lab)
            installed = self.harness.install(lab)
            self.assertEqual(identity, migration.tree_sha(installed))

    def test_internal_links_and_directory_modes_match_real_copy(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            original = root / 'original'
            shutil.copytree(migration.current_root(ROOT), original, symlinks=True)
            directory = original / 'references' / 'identity-empty'
            directory.mkdir()
            directory.chmod(0o751)
            (original / 'references' / 'identity-link').symlink_to('identity-empty')
            lab = root / 'lab'
            lab.mkdir()
            with mock.patch.object(migration, 'current_root', return_value=original):
                identity = self.harness.installed_tree_sha(lab)
                installed = self.harness.install(lab)
            self.assertEqual(identity, migration.tree_sha(installed))

    def test_key_uses_real_sources_without_installing(self):
        setups = (
            self.harness.standard_inputs,
            self.harness.snapshot_inputs,
            links.nanoid_inputs(self.harness),
        )
        for setup in setups:
            with self.subTest(setup=setup):
                with tempfile.TemporaryDirectory() as scratch:
                    lab = Path(scratch)
                    _, source, _ = setup(lab, install=False)
                    expected_source = migration.tree_sha(source)
                with mock.patch.object(self.harness, 'install', side_effect=AssertionError('unexpected copy')):
                    key = self.harness.template_key('ready', setup, {})
                self.assertEqual(key[1], expected_source)

    def test_changed_adapter_is_rejected_on_key_lookup(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            original = root / 'original'
            shutil.copytree(migration.current_root(ROOT), original, symlinks=True)
            name = next(iter(migration.ADAPTER_PINS))
            adapter = original / 'scripts' / 'migrate' / name
            adapter.write_bytes(adapter.read_bytes() + b'\n# changed\n')
            with mock.patch.object(migration, 'current_root', return_value=original):
                with self.assertRaises(AssertionError):
                    self.harness.template_key('ready', self.harness.standard_inputs, {})

    def test_key_reflects_mutations_and_restoration(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            original = root / 'original'
            shutil.copytree(migration.current_root(ROOT), original, symlinks=True)
            target = original / 'SKILL.md'
            before = target.read_bytes()
            with mock.patch.object(migration, 'current_root', return_value=original):
                first = self.harness.template_key('ready', self.harness.standard_inputs, {})
                target.write_bytes(before + b'\nchanged\n')
                changed = self.harness.template_key('ready', self.harness.standard_inputs, {})
                target.write_bytes(before)
                restored = self.harness.template_key('ready', self.harness.standard_inputs, {})
            self.assertNotEqual(first, changed)
            self.assertEqual(first, restored)

    def test_same_size_reference_change_invalidates_key(self):
        with tempfile.TemporaryDirectory() as scratch:
            original = Path(scratch) / 'original'
            shutil.copytree(migration.current_root(ROOT), original, symlinks=True)
            target = original / 'references/guides/migration-catalog.json'
            before = target.read_bytes()
            self.assertTrue(before)
            with mock.patch.object(migration, 'current_root', return_value=original):
                first = self.harness.template_key('ready', self.harness.standard_inputs, {})
                target.write_bytes(bytes([before[0] ^ 1]) + before[1:])
                changed = self.harness.template_key('ready', self.harness.standard_inputs, {})
                target.write_bytes(before)
                restored = self.harness.template_key('ready', self.harness.standard_inputs, {})
            self.assertNotEqual(first, changed)
            self.assertEqual(first, restored)

    def test_argument_order_preserves_identity(self):
        first = self.harness.template_key('ready', self.harness.standard_inputs, {'a': 1, 'b': 2})
        reordered = self.harness.template_key('ready', self.harness.standard_inputs, {'b': 2, 'a': 1})
        self.assertEqual(first, reordered)

    def test_relocated_relative_adapter_link_fails_on_install_and_key(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            original = root / 'original'
            shutil.copytree(migration.current_root(ROOT), original, symlinks=True)
            name = next(iter(migration.ADAPTER_PINS))
            adapter = original / 'scripts' / 'migrate' / name
            contents = adapter.read_bytes()
            outside = root / 'outside'
            outside.mkdir()
            (outside / name).write_bytes(contents)
            adapter.unlink()
            adapter.symlink_to(Path('../../../outside') / name)
            lab = root / 'lab'
            lab.mkdir()
            with mock.patch.object(migration, 'current_root', return_value=original):
                with self.assertRaises(FileNotFoundError):
                    self.harness.install(lab)
                with self.assertRaises(FileNotFoundError):
                    self.harness.template_key('ready', self.harness.standard_inputs, {})


if __name__ == '__main__':
    unittest.main()
