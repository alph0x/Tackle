import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from worklog import store
from worklog.cli import main


class Cli(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / 'log.json'

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(['--file', str(self.file), *args])
        return out.getvalue()

    def test_list_shows_entries_and_their_total(self):
        self.run_cli('add', 'garden', '30', '--date', '2026-03-02')
        self.run_cli('add', 'roof', '15', '--date', '2026-03-03')
        self.assertEqual(self.run_cli('list'), '2026-03-02  garden  30\n2026-03-03  roof  15\ntotal: 45\n')

    def test_store_filters_by_project(self):
        store.add(self.file, 'garden', 30, '2026-03-02')
        store.add(self.file, 'roof', 15, '2026-03-03')
        self.assertEqual([e['minutes'] for e in store.entries(self.file, project='roof')], [15])

    def test_report_adds_up_each_project(self):
        self.run_cli('add', 'roof', '15', '--date', '2026-03-01')
        self.run_cli('add', 'roof', '20', '--date', '2026-03-04')
        self.assertEqual(self.run_cli('report'), 'roof: 35\n')
