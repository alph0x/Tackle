"""History-bound committed-text regression: needs the real repository's v9.0.0 tag."""

import hashlib
from pathlib import Path
import subprocess
import sys
import unittest

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / 'eval/rules'))
import test_committed_text as shared
from committed_text import ID_PATTERN


class CommittedTextHistoryTests(unittest.TestCase):
    repository = shared.CommittedTextTests.repository
    git = shared.CommittedTextTests.git
    write = shared.CommittedTextTests.write
    scan = shared.CommittedTextTests.scan

    def test_inherited_note_without_historical_git_proof_is_rejected(self):
        root, base = self.repository()
        digest = '3896f92f66de37480f7b52a44d13fd8038016a2a151c67ca6e56a025d745bbb0'
        relative = 'skills/tackle/references/guides/lint-spec.md'
        historical = subprocess.run(
            ['git', '-C', str(REPO), 'show', 'v9.0.0:references/guides/lint-spec.md'],
            capture_output=True, check=True, timeout=120).stdout
        self.assertEqual(hashlib.sha256(historical).hexdigest(),
                         '5aeab0c7be0715b8b3f61e9490a4809139b8beac9d4919c9643eade49f8a3b93')
        matching = [raw for raw in historical.splitlines()
                    if hashlib.sha256(raw).hexdigest() == digest]
        self.assertEqual(len(matching), 1)
        line = matching[0].decode('utf-8', 'surrogateescape')
        self.assertTrue(ID_PATTERN.search(line))
        self.write(root, relative, line + '\n')
        self.git(root, 'add', relative)
        findings = self.scan(root, base)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].path, relative)
        self.assertEqual(findings[0].kind, 'workspace-id')


if __name__ == '__main__':
    unittest.main()
