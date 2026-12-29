import json
import tempfile
import unittest
from pathlib import Path

from club import export, store


class Export(unittest.TestCase):
    def test_one_record_per_member(self):
        with tempfile.TemporaryDirectory() as folder:
            members, out = Path(folder) / 'members.json', Path(folder) / 'out.json'
            store.add(members, 'Ada Park', 25)
            export.write(out, store.load(members))
            self.assertEqual(json.loads(out.read_text(encoding='utf-8')), [{'id': 1, 'name': 'Ada Park', 'fee': 25}])
