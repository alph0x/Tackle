"""What a security scanner reads in the package: no install steps, no web pages, no variable loading.

The shipped guides tell no one to copy, replace or delete files of an installed skill and ask for no web
page or web search; the guarantees of an update live in the repository README. No shipped script loads
code by a computed name, and a script imports its neighbours from its own folder even when the current
folder and PYTHONPATH hold modules of the same names. Each cause is planted in a disposable copy and
must be reported with its file. Standard library only; no network, container or model call.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
SCRIPTS = INSTALL / 'scripts'

NEGATION = re.compile(r'\b(?:never|no|neither|nor|not)\b', re.I)
INSTALL_VERBS = r'(?:copy|copies|replaces?|overwrites?|deletes?|removes?|installs?|extracts?|downloads?)'
# Every verb is its own match, and each text is one sentence, so `.` may cross the dot of a file name.
INSTALL_ORDER = re.compile(
    r'\b' + INSTALL_VERBS + r'\b(?=.*?'
    r'(?:installed (?:skill|resources|tree)|install(?:ation)? (?:tree|director|folder|content|artifact)|'
    r'skill (?:director|folder)|tackle-check))', re.I)
# The comma of a list of verbs joins them under one negation; any other comma ends the clause.
VERB_COMMA = re.compile(r'\b(%s),' % INSTALL_VERBS, re.I)
CLAUSE_END = re.compile(r'[,;:]|\b(?:but|then)\b', re.I)
WEB_ORDER = re.compile(
    r'\b(?:open|visit|fetch|browse|consult|check|read|follow)(?:s|ing)?\b[^.]{0,40}?'
    r'\b(?:web ?pages?|web ?sites?|URLs?|online|internet)\b|'
    r'\b(?:search|look(?:ing)? up)\b[^.]{0,40}?\b(?:web|internet|online)\b', re.I)
LINK = re.compile(r'(?:https?:)?//[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+[^\s)>\]`"\']*|\bwww\.[A-Za-z0-9-]+\.[a-z]+')
FONT_LICENSE = {('references/plan-view.template.md', 'https://github.com/Outfitio/Outfit-Fonts'),
                ('references/plan-view.template.md', 'https://scripts.sil.org/OFL')}
# The migration catalog names who may remove the old entry, and orders nothing; its checker pins the sentence.
RESTRICTIONS = frozenset((('references/guides/migration-catalog.json',
                           'Only the owner-controlled update procedure may remove its exact verified legacy '
                           'tombstone tackle-check, preserving tackle and unrelated sentinels;'),))
LOADERS = frozenset(('spec_from_file_location', 'module_from_spec', 'exec_module', 'load_module',
                     'SourceFileLoader', 'run_path', 'run_module'))


def guides(install):
    """The Markdown and JSON an agent reads: the entry, the references and the script catalog."""
    paths = [install / 'SKILL.md', install / 'scripts/README.md']
    paths += [path for path in (install / 'references').rglob('*') if path.suffix in ('.md', '.json')]
    return sorted(paths)


def sentences(text):
    for paragraph in re.split(r'\n\s*\n|\n(?=\s*(?:[-*|#]|\d+\. ))', text):
        yield from re.split(r'(?<=[.;:!?])\s+', ' '.join(paragraph.split()))


def ordered(pattern, sentence):
    """True when the sentence asks for the action: no negation stands in the clause of the verb."""
    return any(not NEGATION.search(CLAUSE_END.split(VERB_COMMA.sub(r'\1', sentence[:match.start()]))[-1])
               for match in pattern.finditer(sentence))


def loading(source):
    """The ways one script loads or runs code that its text does not name."""
    for node in ast.walk(ast.parse(source)):
        name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
        if name in LOADERS:
            yield name
        if not isinstance(node, ast.Call):
            continue
        called = node.func
        if isinstance(called, ast.Name) and called.id in ('exec', 'eval'):
            yield called.id
        attribute = called.attr if isinstance(called, ast.Attribute) else called.id if isinstance(called, ast.Name) else None
        if attribute in ('import_module', '__import__') and not (node.args and isinstance(node.args[0], ast.Constant)):
            yield 'variable import'


def problems(install):
    """(file, cause) for everything a shipped file gives a scanner to report."""
    found = []
    for path in guides(install):
        relative = path.relative_to(install).as_posix()
        text = path.read_text(encoding='utf-8')
        found += [(relative, 'external link') for link in LINK.findall(text) if (relative, link) not in FONT_LICENSE]
        for sentence in sentences(text):
            if ordered(INSTALL_ORDER, sentence) and not any(
                    relative == name and sentence.endswith(allowed) for name, allowed in RESTRICTIONS):
                found.append((relative, 'install order'))
            if ordered(WEB_ORDER, sentence):
                found.append((relative, 'web order'))
    for path in sorted((install / 'scripts').rglob('*.py')):
        found += [(path.relative_to(install).as_posix(), cause) for cause in loading(path.read_bytes())]
    return found


PLANTS = {
    'install order without a link': ('references/guides/status.md', 'Then copy the new release into the skill directory.',
                                     'install order'),
    'delete order': ('SKILL.md', 'Remove the old files from the installed skill.', 'install order'),
    'order naming files with dots': ('references/guides/status.md',
                                     'The owner-controlled installer may copy only `SKILL.md`, `references/` and '
                                     '`scripts/` into the skill directory after verification.', 'install order'),
    'order after a negated condition': ('references/guides/status.md',
                                        'If the skill is not current, copy the new release into the skill directory.',
                                        'install order'),
    'browse the internet': ('references/guides/verify.md', 'Browse the internet for an example.', 'web order'),
    'external link': ('references/guides/communication.md', 'Reference: [x](https://example.org/x).', 'external link'),
    'web search without a link': ('references/guides/verify.md', 'Search the web for the current version.', 'web order'),
    'open a page without a link': ('references/plan.tmpl.md', 'Open the web page of the library.', 'web order'),
    'loader by path': ('scripts/path_guard.py', 'import importlib.util\nimportlib.util.spec_from_file_location("a", "b")',
                       'spec_from_file_location'),
    'variable import': ('scripts/plan_view.py', 'import importlib\nimportlib.import_module(sys.argv[1])',
                        'variable import'),
    'exec': ('scripts/change_impact.py', 'exec(sys.argv[1])', 'exec'),
    'eval': ('scripts/lint.py', 'eval(sys.argv[1])', 'eval'),
}


class PackageCauses(unittest.TestCase):
    """Cases: no install instructions, no web pages, no variable loading, and the check detects."""

    def test_the_package_gives_no_cause(self):
        self.assertEqual(problems(INSTALL), [])

    def test_the_update_guide_is_gone_and_the_intake_guide_keeps_its_anchor(self):
        self.assertFalse((INSTALL / 'references/guides/update.md').exists())
        intake = (INSTALL / 'references/guides/intake-and-gate.md').read_text(encoding='utf-8')
        section = intake.split('## Update boundary (explicit user control)\n', 1)[1].split('\n# ', 1)[0]
        self.assertIn('Tackle never installs, replaces or deletes a skill', ' '.join(section.split()))

    def test_each_planted_cause_is_reported_with_its_file(self):
        with tempfile.TemporaryDirectory(prefix='tackle-causes-') as scratch:
            install = Path(scratch) / 'tackle'
            shutil.copytree(INSTALL, install, ignore=shutil.ignore_patterns('__pycache__'))
            baseline = problems(install)
            for label, (relative, line, cause) in PLANTS.items():
                with self.subTest(label):
                    path = install / relative
                    original = path.read_bytes()
                    path.write_bytes(original + ('\n\n%s\n' % line).encode())
                    self.assertEqual(set(problems(install)) - set(baseline), {(relative, cause)})
                    path.write_bytes(original)


class UpdateGuarantees(unittest.TestCase):
    """Case: update guarantees -- the README keeps all six."""

    def test_the_readme_keeps_every_guarantee(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        section = ' '.join(readme.split('\n## Update the installed skill\n', 1)[1].split('\n## ', 1)[0].split())
        for guarantee in (
                "verify its source, version and integrity before touching the installed skill",
                'Do not execute fetched content',
                'remove the exact legacy basename `tackle-check` if present. Never remove a file named `tackle`, '
                'and never use recursive or prefix cleanup',
                'Unrelated neighboring files remain untouched',
                'Any failed source, version, integrity or artifact check leaves the current install untouched',
                'Updating the skill migrates no plan'):
            with self.subTest(guarantee):
                self.assertIn(guarantee, section)


class MigrationWrites(unittest.TestCase):
    """Case: the list of writes names what a migration leaves outside the project."""

    def test_the_security_guide_names_the_kept_migration_files(self):
        guide = (INSTALL / 'references/guides/security.md').read_text(encoding='utf-8')
        section = ' '.join(guide.split('\n## File writes\n', 1)[1].split('\n## ', 1)[0].split())
        self.assertIn('The migration also writes its manifest, lint preflight and job directory at the absolute '
                      'paths the owner names; these are kept for restore.', section)


DECOYS = ('binding', 'decompose_check', 'plan_view', 'plan_page', 'plan_costs', 'architecture_map')
# Runs a script as a caller that did not put its folder on the import path: the current folder and
# PYTHONPATH come first.
CALLER = 'import runpy, sys; sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")'
TASK = 'T-%02d' % 1


class OwnFolderImports(unittest.TestCase):
    """Cases: decoy modules are never loaded, and the three scripts answer as before from another folder."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-decoys-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(os.path.realpath(temporary.name))
        self.decoys = self.root / 'decoys'
        self.decoys.mkdir()
        for name in DECOYS:
            (self.decoys / (name + '.py')).write_text('raise SystemExit("decoy %s")\n' % name, encoding='utf-8')
        self.install = self.root / 'install'
        shutil.copytree(INSTALL, self.install, ignore=shutil.ignore_patterns('__pycache__'))
        self.project = self.root / 'project'
        self.plan = self.project / 'docs/plans/demo'
        (self.plan / 'tasks').mkdir(parents=True)

    def run_both(self, script, *args, environment=None):
        """The answer under python -I, after checking that a decoyed caller gets the same one."""
        script = str(self.install / 'scripts' / script)
        base = dict(os.environ, **(environment or {}))
        answers = []
        for command, env in (([sys.executable, '-I', script], base),
                             ([sys.executable, '-c', CALLER, script], dict(base, PYTHONPATH=str(self.decoys)))):
            done = subprocess.run([*command, *map(str, args)], cwd=self.decoys, env=env, capture_output=True,
                                  text=True, timeout=60)
            answers.append((done.returncode, done.stdout, done.stderr))
        self.assertEqual(answers[1], answers[0])
        self.assertEqual(list((self.install / 'scripts').rglob('__pycache__')), [])
        return answers[0]

    def test_path_guard_loads_the_binding_and_brief_readers_of_the_package(self):
        (self.plan / 'task-board.md').write_text(
            'Schema: workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
            '|---|---|---|---|---|---|\n| {0} | Work | `tasks/{0}.md` | none | In progress | pending |\n'.format(TASK),
            encoding='utf-8')
        (self.plan / 'tasks' / (TASK + '.md')).write_text('# %s\n\n- **Write scope**: `src/`\n' % TASK, encoding='utf-8')
        (self.root / 'tmp').mkdir()
        bound = subprocess.run([sys.executable, '-I', '-B', str(SCRIPTS / 'binding.py'), 'bind', '--checkout',
                                str(self.project), '--session', 's', '--workspace', str(self.plan), '--task', TASK,
                                '--role', 'executor', '--ttl-seconds', '600'], capture_output=True, text=True,
                               timeout=60)
        self.assertEqual(bound.returncode, 0, bound.stdout + bound.stderr)
        code, out, _ = self.run_both('path_guard.py', '--checkout', self.project, '--session', 's', '--action',
                                     'write', '--path', 'src/a', environment={'TMPDIR': str(self.root / 'tmp')})
        answer = json.loads(out)
        self.assertEqual((code, answer['task'] is not None, answer['paths'][0]['reason']), (0, True, 'in-scope'))

    def test_change_impact_loads_the_readers_of_the_package(self):
        (self.plan / 'plan.md').write_text('Gate: Lite\n\n# Demo\n', encoding='utf-8')
        code, out, error = self.run_both('change_impact.py', '--workspace', self.plan, '--artifact', 'thing')
        self.assertEqual((code, error), (0, ''))
        self.assertIn('gate=lite artifact=thing', out)

    def test_plan_view_loads_its_three_neighbours_from_the_package(self):
        (self.plan / 'plan.md').write_text('Gate: Lite\n\n# Demo\n\n- Purpose / requirements: R%02d show it.\n' % 1,
                                           encoding='utf-8')
        page = self.root / 'page.html'
        code, out, error = self.run_both('plan_view.py', '--template',
                                         self.install / 'references/plan-view.template.md', '--map',
                                         self.root / 'no-map.json', self.plan, page)
        self.assertEqual(code, 0, out + error)
        self.assertIn('<html', page.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
