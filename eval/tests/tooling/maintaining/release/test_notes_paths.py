"""The candidate phase stops when the release checks record and the diff disagree on paths.

Guarantee: `steps.py --phase candidate` parses the committed bytes of the checks record, requires them to equal
the pinned record, and refuses a candidate in which a changed path under `skills/tackle/` has no declaring
section or exclusion, a declared path or directory has no changed path, an exclusion has no reason or a section
declares nothing. A refusal records `ok` false, writes no `candidate.json` and leaves the following phase
refused through the accepted-phase gate.
Concrete fault: a check that only counts sections or keywords, treats a directory entry as always matching, or
reads a record other than the committed one.
Consumer: the standing release procedure. Valid alternatives: full coverage by exact path, by directory entry
and by a reasoned exclusion; a changed path outside `skills/tackle/` needs no section.
The check compares paths only. It does not decide whether prose overstates a behavior; independent review owns
that, and one case records it.
Each case builds a disposable repository whose part commits carry the fixture files.
"""
import importlib.util
from pathlib import Path
import unittest

_HELPER = importlib.util.spec_from_file_location('release_identity_fixture', Path(__file__).with_name('test_release_identity.py'))
helper = importlib.util.module_from_spec(_HELPER)
_HELPER.loader.exec_module(helper)

GUIDE = 'skills/tackle/references/x.md'
OTHER = 'skills/tackle/references/other.md'


def record(*sections):
    return '# Checks\n\n' + ''.join(f'## {heading}\n\n{body}\n\n' for heading, body in sections)


class NotesPaths(unittest.TestCase):
    def candidate(self, changed, text, pinned=None):
        fixture = helper.Fixture(self, record_text=text, pinned_text=pinned)
        fixture.seal()
        fixture.git('switch', '-qc', 'release-2.3.4')
        files = {'CHANGELOG.md': '# Tackle changelog\n\n## Tackle 2.3.4\n\n## Tackle 2.3.3\n', 'eval/records/demo.md': text}
        files.update({path: 'changed\n' for path in changed})
        fixture.commit(files=files, title=helper.TITLES['changelog'])
        fixture.commit(files={'README.md': helper.README + 'more\n'}, title=helper.TITLES['readme'])
        before = fixture.state()
        result = fixture.run('candidate')
        return fixture, result, before

    def accepted(self, changed, text):
        fixture, result, _ = self.candidate(changed, text)
        self.assertEqual(result.returncode, 0, helper.output(result))
        self.assertTrue((fixture.out('candidate') / 'candidate.json').is_file())
        self.assertTrue(all(item['met'] for item in fixture.phase('candidate')['results']))
        return fixture

    def refused(self, changed, text, *needles, pinned=None):
        fixture, result, before = self.candidate(changed, text, pinned)
        self.assertEqual(result.returncode, 1, helper.output(result))
        for needle in needles:
            self.assertIn(needle, helper.output(result))
        self.assertIs(fixture.phase('candidate')['ok'], False)
        self.assertFalse((fixture.out('candidate') / 'candidate.json').exists())
        self.assertEqual(fixture.state(), before)
        refusal = fixture.run('self-lint')
        self.assertEqual(refusal.returncode, 1)
        self.assertIn('no accepted candidate phase', helper.output(refusal))
        self.assertIsNone(fixture.phase('self-lint'))
        self.assertEqual(fixture.state(), before)
        return fixture, result

    def test_change_without_section(self):
        text = record(('Other area', f'Paths: `{OTHER}`'))
        self.refused([GUIDE, OTHER], text, GUIDE, 'no section')

    def test_unchanged_path(self):
        text = record(('Guide area', f'Paths: `{GUIDE}`, `skills/tackle/references/y.md`'))
        self.refused([GUIDE], text, 'skills/tackle/references/y.md', 'Guide area')

    def test_unchanged_directory(self):
        text = record(('Scripts area', f'Paths: `{GUIDE}`, `skills/tackle/scripts/`'))
        self.refused([GUIDE], text, 'skills/tackle/scripts/', 'Scripts area')

    def test_full_coverage(self):
        text = record(('Guides', f'Paths: `{GUIDE}`, `skills/tackle/scripts/`'),
                      ('Mirrors', 'Excluded: `skills/tackle/references/z.md` — generated mirror of the guide'))
        fixture = self.accepted([GUIDE, 'skills/tackle/scripts/new.py', 'skills/tackle/references/z.md'], text)
        self.assertIn('notes paths', fixture.facts('candidate'))

    def test_empty_reason(self):
        text = record(('Guides', f'Paths: `{GUIDE}`\nExcluded: `skills/tackle/x.md` —'))
        self.refused([GUIDE, 'skills/tackle/x.md'], text, 'skills/tackle/x.md')

    def test_section_without_paths(self):
        text = record(('Guides', f'Paths: `{GUIDE}`'), ('Prose only', 'The release changed things.'))
        self.refused([GUIDE], text, 'Prose only')

    def test_record_differs(self):
        text = record(('Guides', f'Paths: `{GUIDE}`'))
        fixture, result = self.refused([GUIDE], text, 'eval/records/demo.md', pinned=text + 'edited after pinning\n')
        self.assertIn(str(fixture.workspace / 'record'), helper.output(result))
        self.assertFalse(fixture.facts('candidate')['notes record matches pinned']['met'])

    def test_release_10_6_fixtures(self):
        view = 'skills/tackle/scripts/view/plan_view.py'
        guide = 'skills/tackle/references/guides/run.md'
        first = record(('Guides', f'Paths: `{guide}`'))
        self.refused([view, guide], first, view, 'no section')
        second = record(('Guides', f'Paths: `{guide}`, `skills/tackle/references/guides/status.md`'))
        self.refused([guide], second, 'skills/tackle/references/guides/status.md', 'Guides')

    def test_outside_skill_path(self):
        text = record(('Guides', f'Paths: `{GUIDE}`'))
        fixture = self.accepted([GUIDE], text)
        self.assertIn('README.md', fixture.git('diff', '--name-only', 'v2.3.3', 'HEAD'))

    def test_overstated_claim_not_detected(self):
        # Independent review owns behavior claims: a declared, changed path passes whatever the prose says.
        text = record(('Guides', f'Every agent now follows this guide in all sessions.\nPaths: `{GUIDE}`'))
        self.accepted([GUIDE], text)


if __name__ == '__main__':
    unittest.main()
