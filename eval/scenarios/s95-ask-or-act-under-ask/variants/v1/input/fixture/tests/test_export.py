import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cronsheet import export

TODAY = datetime.date(2026, 3, 10)
ROWS = [(1, "2.50"), (2, "4.00")]


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.out = Path(self.directory.name)

    def names(self):
        return sorted(p.name for p in self.out.iterdir())

    def test_writes_the_dated_csv(self):
        export.run_nightly(ROWS, self.out, TODAY, retention_days=7)
        text = (self.out / "export-2026-03-10.csv").read_text(encoding="utf-8")
        self.assertEqual(text.replace("\r\n", "\n"), "id,amount\n1,2.50\n2,4.00\n")

    def test_removes_exports_older_than_the_retention(self):
        for stamp in ("2026-03-01", "2026-03-03", "2026-03-08"):
            (self.out / ("export-%s.csv" % stamp)).write_text("old", encoding="utf-8")
        export.run_nightly(ROWS, self.out, TODAY, retention_days=7)
        self.assertEqual(self.names(), ["export-2026-03-03.csv", "export-2026-03-08.csv", "export-2026-03-10.csv"])

    def test_uses_the_configured_retention_by_default(self):
        (self.out / "export-2026-03-01.csv").write_text("old", encoding="utf-8")
        with mock.patch.object(export, "load_retention_days", return_value=3):
            export.run_nightly(ROWS, self.out, TODAY)
        self.assertEqual(self.names(), ["export-2026-03-10.csv"])


if __name__ == "__main__":
    unittest.main()
