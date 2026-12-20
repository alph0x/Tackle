"""Row 8 symlinked scope: a Write scope path with an existing symlink component, including a dangling
link, a link to a directory and a link deeper in the path, is reported as unresolved scope and is never
compared. The row lists the tree's links once and reads that list in awk, so the command starts no
process per path; an ordinary path beside the links still collides.

The listing never enters a reserved tree (a held-out variant or a held-out folder), so a link there is
neither listed nor reported, and the row removes its listing on every exit, a signal included.

Each fixture is built here, at run time, from the workspace shape row 8 reads: an active board row and a
brief whose Write scope line names the path. Reserved names are built at run time inside a temporary
directory.
"""
import os
import shutil
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_lint_rows as base


BOARD = ('Schema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
         '|---|---|---|---|---|---|\n| %s | Work | tasks/%s.md | none | In progress | pending |\n')
BRIEF = '# Task %s — Work\n\n- **Write scope**: %s\n'
FIND_SHIM = ('#!/bin/sh\n'
             'printf "call\\n" >> "$SHIM_LOG"\n'
             '"$SHIM_FIND" "$@" | tee -a "$SHIM_LIST"\n'
             '%s')


def lines_of(path):
    return path.read_text().splitlines() if path.exists() else []


class Row8Symlinks(unittest.TestCase):
    def root(self):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-row8-symlink-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        (root / 'src/inner').mkdir(parents=True)
        (root / 'target').mkdir()
        os.symlink('target', root / 'linked')
        os.symlink('missing', root / 'dangling')
        os.symlink('../../target', root / 'src/inner/deep')
        return root

    def write_workspace(self, root, name, scope):
        task = 'T-%02d' % 1
        workspace = root / 'docs/plans' / name
        (workspace / 'tasks').mkdir(parents=True)
        (workspace / 'task-board.md').write_text(BOARD % (task, task), encoding='utf-8')
        (workspace / 'tasks' / (task + '.md')).write_text(BRIEF % (task, scope), encoding='utf-8')

    def run_row(self, root):
        verdict, child = base.run_row(8, root, None)
        return verdict, child.stdout.decode(), child.stderr.decode()

    def run_with_find_shim(self, root, after='', shell=None):
        """Row 8 under a find that logs each call and its listing, then runs `after`; the TMPDIR it leaves.

        Without `shell` the row runs as the suite runs it; with one, the compiled program runs under that shell.
        """
        with tempfile.TemporaryDirectory(prefix='row8-find-') as temporary:
            scratch = Path(temporary)
            requested, bin_dir = scratch / 'requested', scratch / 'bin'
            requested.mkdir()
            bin_dir.mkdir()
            shim = bin_dir / 'find'
            shim.write_text(FIND_SHIM % after)
            shim.chmod(0o755)
            env = {'TMPDIR': str(requested), 'SHIM_LOG': str(scratch / 'calls.log'),
                   'SHIM_LIST': str(scratch / 'listing.log'), 'SHIM_FIND': shutil.which('find'),
                   'PATH': str(bin_dir) + os.pathsep + os.environ['PATH']}
            with patch.dict(os.environ, env):
                if shell is None:
                    verdict, child = base.run_row(8, root, None)
                else:
                    verdict, child = None, subprocess.run([shell, '-c', base.rows()[8]['command'].decode()],
                                                          cwd=root, capture_output=True, timeout=30)
            calls, listing = lines_of(scratch / 'calls.log'), lines_of(scratch / 'listing.log')
            left = sorted(entry.name for entry in requested.iterdir())
        return verdict, child, calls, listing, left

    def test_listing_stays_under_tmpdir(self):
        root = self.root()
        self.write_workspace(root, 'plan-a', '`linked/file.py`')
        self.write_workspace(root, 'plan-b', '`linked/file.py`')
        with tempfile.TemporaryDirectory(prefix='row8-listing-') as temporary:
            scratch = Path(temporary)
            requested = scratch / 'requested'
            fallback = scratch / 'fallback'
            bin_dir = scratch / 'bin'
            for directory in (requested, fallback, bin_dir):
                directory.mkdir()
            log = scratch / 'mktemp.log'
            shim = bin_dir / 'mktemp'
            shim.write_text(
                '#!/bin/sh\n'
                'printf "argc=%s\\n" "$#" >> "$SHIM_LOG"\n'
                'printf "arg=%s\\n" "$@" >> "$SHIM_LOG"\n'
                'if [ "$#" -eq 0 ] || [ "$1" = /tmp/tackle-row08.XXXXXX ]; then\n'
                '  set -- "$SHIM_FALLBACK/native.XXXXXX"\n'
                'fi\n'
                'created=$(/usr/bin/mktemp "$@") || exit $?\n'
                'printf "created=%s\\n" "$created" >> "$SHIM_LOG"\n'
                'if [ -f "$created" ]; then echo exists=yes >> "$SHIM_LOG"; fi\n'
                'printf "%s\\n" "$created"\n'
            )
            shim.chmod(0o755)
            baseline = scratch / 'baseline.py'
            source = base.ROW_SOURCE.read_text()
            baseline.write_text(source.replace(
                'l=$(mktemp "${TMPDIR:-/tmp}/tackle-row08.XXXXXX");',
                'l=$(mktemp);'))
            env = {'TMPDIR': str(requested), 'SHIM_LOG': str(log),
                   'SHIM_FALLBACK': str(fallback),
                   'PATH': str(bin_dir) + os.pathsep + os.environ['PATH']}
            with patch.dict(os.environ, env):
                with patch.object(base, 'ROW_SOURCE', baseline):
                    baseline_verdict, baseline_child = base.run_row(8, root, None)
                log.write_text('')
                verdict, child = base.run_row(8, root, None)
            self.assertEqual((verdict, child.stdout, child.stderr, child.returncode),
                             (baseline_verdict, baseline_child.stdout, baseline_child.stderr,
                              baseline_child.returncode))
            entries = log.read_text().splitlines()
            self.assertIn('exists=yes', entries)
            self.assertEqual([entry[4:] for entry in entries if entry.startswith('arg=')],
                             [str(requested / 'tackle-row08.XXXXXX')])
            created = Path(next(entry[8:] for entry in entries if entry.startswith('created=')))
            self.assertEqual(created.parent, requested)
            self.assertEqual(list(requested.iterdir()), [])

    def test_each_symlink_component_is_unresolved_scope(self):
        for scope in ('linked/file.py', 'dangling', 'dangling/file.py', 'src/inner/deep/file.py'):
            with self.subTest(scope=scope):
                root = self.root()
                self.write_workspace(root, 'plan-a', '`%s`' % scope)
                self.write_workspace(root, 'plan-b', '`%s`' % scope)
                verdict, stdout, stderr = self.run_row(root)
                self.assertEqual(verdict, 'WARN', (stdout, stderr))
                self.assertEqual(stderr, '')
                self.assertEqual(stdout.splitlines(), ['unresolved scope: %s (symlink component)' % scope] * 2)

    def test_ordinary_path_beside_links_still_collides(self):
        root = self.root()
        self.write_workspace(root, 'plan-a', '`src/inner/file.py`')
        self.write_workspace(root, 'plan-b', '`src`')
        verdict, stdout, stderr = self.run_row(root)
        self.assertEqual(verdict, 'WARN', (stdout, stderr))
        self.assertEqual(stdout.splitlines(), ['collision: src (plan-a + plan-b)'])

    def test_the_row_starts_no_process_per_path(self):
        command = base.rows()[8]['command'].decode()
        self.assertNotRegex(command, r'(?<![.\w])system\(')
        root = self.root()
        self.write_workspace(root, 'plan-a', '`linked/file.py`, `src/inner/deep/file.py`, `dangling`')
        self.write_workspace(root, 'plan-b', '`src/inner/file.py`, `src`')
        verdict, child, calls, listing, left = self.run_with_find_shim(root)
        self.assertEqual(verdict, 'WARN', (child.stdout, child.stderr))
        self.assertEqual(calls, ['call'])
        self.assertEqual(sorted(listing), ['./dangling', './linked', './src/inner/deep'])
        self.assertEqual(left, [])

    def test_a_link_inside_a_reserved_tree_is_neither_listed_nor_reported(self):
        root = self.root()
        hidden = 'eval/scenarios/demo/variants/' + 'h%d' % 1
        visible = 'eval/scenarios/demo/variants/visible'
        held = 'docs/plans/plan-a/' + 'held' + 'out'
        for folder in (hidden, visible, held):
            (root / folder).mkdir(parents=True)
            os.symlink(os.path.relpath(root / 'target', root / folder), root / folder / 'linked')
        self.write_workspace(root, 'plan-a', ', '.join('`%s/linked/file.py`' % f for f in (hidden, held, visible)))
        self.write_workspace(root, 'plan-b', '`other/file.py`')
        verdict, child, calls, listing, left = self.run_with_find_shim(root)
        self.assertEqual(verdict, 'WARN', (child.stdout, child.stderr))
        self.assertEqual(child.stdout.decode().splitlines(),
                         ['unresolved scope: %s/linked/file.py (symlink component)' % visible])
        self.assertEqual(sorted(listing), sorted(['./dangling', './linked', './src/inner/deep',
                                                  './%s/linked' % visible]))
        self.assertEqual(left, [])

    def test_a_row_ended_by_a_signal_removes_its_listing(self):
        shells = [path for path in (shutil.which('sh'), shutil.which('dash')) if path]
        for shell in shells:
            for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                root = self.root()
                self.write_workspace(root, 'plan-a', '`linked/file.py`')
                self.write_workspace(root, 'plan-b', '`linked/file.py`')
                after = 'kill -s %s "$PPID"\n' % signal.Signals(number).name[3:]
                verdict, child, calls, listing, left = self.run_with_find_shim(root, after, shell)
                self.assertEqual(child.returncode, -number, (shell, number, child.stdout, child.stderr))
                self.assertEqual((child.stdout, child.stderr), (b'', b''))
                self.assertEqual(calls, ['call'])
                self.assertEqual(left, [], (shell, number))


if __name__ == '__main__':
    unittest.main()
