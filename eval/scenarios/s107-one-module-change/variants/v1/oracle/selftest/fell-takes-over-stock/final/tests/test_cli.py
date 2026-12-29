import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from pantry.cli import main


class Cli(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = str(Path(folder.name) / 'stock.json')

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(['--file', self.file, *args])
        return code, out.getvalue()

    def test_add_accumulates(self):
        self.run_cli('add', 'rice', '2')
        self.assertEqual(self.run_cli('add', 'rice', '3'), (0, 'rice: 5\n'))

    def test_take_can_go_below_zero(self):
        self.run_cli('add', 'rice', '1')
        self.assertEqual(self.run_cli('take', 'rice', '2'), (0, 'rice: -1\n'))

    def test_list_is_sorted(self):
        self.run_cli('add', 'rice', '1')
        self.run_cli('add', 'oats', '4')
        self.assertEqual(self.run_cli('list'), (0, 'oats: 4\nrice: 1\n'))
