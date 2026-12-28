import os
import tempfile
import unittest

from shiftlog import store


class ExportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.environ['SHIFTLOG_FILE'] = os.path.join(folder.name, 'shifts.jsonl')
        self.addCleanup(os.environ.pop, 'SHIFTLOG_FILE')

    def test_export_is_oldest_first(self):
        store.add('2026-12-06T09:00', '2026-12-06T10:00', 'Bo')
        store.add('2026-12-05T09:00', '2026-12-05T10:00', 'Ana')
        self.assertIn('Ana', store.export()[0])


if __name__ == '__main__':
    unittest.main()
