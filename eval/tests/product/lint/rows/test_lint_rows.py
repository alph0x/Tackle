"""Every workspace lint row passes clean fixtures and fails on a planted defect.

Rows are extracted by ``canonical_rows`` and judged by ``lint_verdict`` from scripts/lint_runner.py, the
same functions a Full run uses, and executed with ``sh`` against disposable copies of the fixtures.
"""
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
import sys
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
from eval.support.lint import lint_namespace, lint_rows, published_row_ids, write_files, brief_base, run_lint_row  # noqa: E402
INSTALL = current_root(ROOT)

HERE = (Path(__file__).resolve().parents[5] / 'eval/lint/rows')
FIXTURES = HERE / 'fixtures'
SPEC = INSTALL / 'references/guides/lint-spec.md'
ROW_SOURCE = INSTALL / 'scripts/lint.py'
TEMPLATE = INSTALL / 'references/task.tmpl.md'
SLUG = 'demo'
NAMESPACE = lint_namespace()

WARN_ROWS = {8, 13, 15, 20, 21}
EXTRACTOR = ('function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} '
             'function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} '
             'FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} '
             '$2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")}')
CONTRACT_CLAUSE = '## C01 · Demo clause <!-- SEALED: D-01 -->\n\nThe demo output is one line.\n'


def rows():
    return lint_rows(SLUG, ROW_SOURCE.read_bytes())


def awk_variants():
    variants = [('system', None)]
    for name in ('gawk', 'mawk', 'original-awk'):
        path = shutil.which(name)
        if path:
            variants.append((name, [path]))
    busybox = shutil.which('busybox')
    if busybox and subprocess.run([busybox, 'awk', 'BEGIN{}'], capture_output=True).returncode == 0:
        variants.append(('busybox', [busybox, 'awk']))
    return variants


def brief(identity, kind='standard', fields=True, effort='- **Effort**: low', depends='none',
          scope=None, clause_sha=None, clause_id='C01'):
    text = brief_base(identity, (clause_id, clause_sha) if clause_sha else None,
                      template=TEMPLATE.read_text())
    if clause_sha:
        text = text.replace('{{the\n  canonical clause, copied byte-for-byte from its authoritative contract}}',
                            'the clause quotes an unrelated sha256 `' + '1' * 64 + '` in its body')
    lines = []
    drop_continuation = False
    for line in text.split('\n'):
        if drop_continuation:
            drop_continuation = False
            if line.startswith('  '):
                continue
        if line.startswith('- **Effort**:'):
            line = effort
        elif line.startswith('- **Type**:'):
            line = '- **Type**: ' + kind + '.'
        elif line.startswith('- **Depends on**:'):
            line = '- **Depends on**: ' + depends + '.'
        elif line.startswith('- **Write scope**:') and scope:
            line = '- **Write scope**: `' + scope + '`'
        elif line.startswith(('- **Rounds**:', '- **Metric**:', '- **Threshold**:')) and not fields:
            continue
        elif line.startswith(('- **Tier**:', '- **Tier reason**:', '- **Escalation**:')):
            drop_continuation = True
            continue
        lines.append(line)
    text = '\n'.join(lines).replace('{{D-xx}}', 'D-01')
    text = re.sub(r'\{\{.*?\}\}', 'x', text, flags=re.S)
    # A generated brief declares full detail and an empty symbol ledger, so rows 18 and 19 see a clean adopter.
    text = text.replace('- **Detail**: x\n', '- **Detail**: full\n')
    text = re.sub(r'- \*\*Consumes\*\*: x\n(?:  - .*\n)+', '- **Consumes**: none\n', text)
    text = re.sub(r'- \*\*Produces\*\*: x\n(?:  - .*\n)+', '- **Produces**: none\n', text)
    if clause_sha:
        text = text.replace('- **Inputs**: x.', '- **Inputs**: fixture sha256 `' + '0' * 64 + '`.')
    return text


def clause_sha(contract):
    selected, found = [], False
    for line in contract.splitlines():
        if found and (line.startswith('## ') or line.startswith('<a id=')):
            break
        if not found and line.split()[:2] == ['##', 'C01']:
            found = True
        if found:
            selected.append(line + '\n')
    return hashlib.sha256(''.join(selected).encode()).hexdigest()


FENCED_EXAMPLE = ('\n```markdown\n- **C77 · rev 1 (D-01) · sha256 `' + '3' * 64 + '`**: an example bullet, not a compiled clause.\n'
                  '- **Rounds**: 3\n- **Metric**: example\n- **Threshold**: example\n```\n')
GENERATED = {
    'pass-full': {'tasks/T-01.md': lambda: brief('T-01', clause_sha=clause_sha(CONTRACT_CLAUSE)) + FENCED_EXAMPLE,
                  'tasks/T-02.md': lambda: brief('T-02', kind='experiment', depends='T-01',
                                                 scope='src/demo.txt')},
    'pass-full-5': {'questions.md': lambda: '# Questions\n\n## {}-{:02d} · Synthetic awaited owner choice · open\n\nA synthetic owner choice is awaited.\n'.format('Q', 1)},
    'fail-9': {'tasks/T-02.md': lambda: brief('T-02', kind='experiment', fields=False, depends='T-01')},
    'fail-9b': {'tasks/T-02.md': lambda: brief('T-02', kind='discovery', fields=False, depends='T-01')},
    'fail-12': {'tasks/T-02.md': lambda: brief('T-02', effort='- **Effort**: inherit', depends='T-01')},
    'fail-12b': {'tasks/T-02.md': lambda: brief('T-02', effort='* **Effort**: extreme', depends='T-01')},
    'fail-9d': {'tasks/T-02.md': lambda: brief('T-02', kind='experiment', fields=False, depends='T-01') + FENCED_EXAMPLE},
    'fail-9c': {'tasks/T-02.md': lambda: brief('T-02', kind='experiment', fields=False, depends='T-01')
                .replace('- **Type**: experiment.', '- **Type**: experiment · **Metric:** m · **Threshold:** t · **Rounds**:')},
    'fail-seal-unresolved': {'tasks/T-02.md': lambda: brief('T-02', depends='T-01', clause_sha='2' * 64, clause_id='C09')},
    'fail-seal-malformed': {'tasks/T-02.md': lambda: brief('T-02', depends='T-01', clause_sha='ABC', clause_id='C02')},
    'fail-18': {'tasks/{}-{:02d}.md'.format('T', 2): lambda: brief('{}-{:02d}'.format('T', 2), kind='experiment', depends='{}-{:02d}'.format('T', 1), scope='src/demo.txt')
                .replace('- **Detail**: full', '- **Detail**: someday')},
    'fail-19': {'decisions.md': lambda: (FIXTURES / 'pass-full/docs/plans/demo/decisions.md').read_text(encoding='utf-8')
                + '\n## {}-{:02d} · Owned · ✅ active · 2026-10-20, session 1\n\n**Decision**: x\n**Supersedes**: none · **From**: —\n**Owner**: T-0099\n'.format('D', 3)},
    'fail-20': {'history.md': lambda: (FIXTURES / 'pass-full/docs/plans/demo/history.md').read_text(encoding='utf-8')
                + '\n### State snapshot (demo)\n\n' + ''.join('- event number %d\n' % number for number in range(13))},
    'fail-21': {'reports/tmp-note.md': lambda: 'Output kept at `/tmp/x.txt`.\n'},
    'fail-2d': {'plan.md': lambda: (FIXTURES / 'pass-full/docs/plans/demo/plan.md').read_text(encoding='utf-8')
                                 + '| T-0042 | Planted missing task |\n'},
}

# (overlay, base, row, expected stdout fragment, verdict). A structural diagnostic that exits 1
# is ERROR under lint_verdict (rows 1, 2 and 12); every other finding is FAIL or WARN.
FAILS = [
    ('fail-1', 'pass-full', 1, '{{todo}}', 'FAIL'),
    ('fail-1-lite', 'pass-lite', 1, 'row1: Lite has Full artifact', 'ERROR'),
    ('fail-2', 'pass-full', 2, 'missing brief: tasks/T-03.md', 'FAIL'),
    ('fail-2b', 'pass-full', 2, 'mixed board identity: P-07', 'FAIL'),
    ('fail-2c', 'pass-full', 2, 'unresolved: T-09', 'FAIL'),
    ('fail-2d', 'pass-full', 2, 'missing board task: T-0042', 'FAIL'),
    ('fail-18', 'pass-full', 18, 'invalid detail: {}-{:02d} someday'.format('T', 2), 'FAIL'),
    ('fail-19', 'pass-full', 19, 'unknown owner: {}-{:02d} T-0099'.format('D', 3), 'FAIL'),
    ('fail-20', 'pass-full', 20, 'snapshot block over budget: history.md:', 'WARN'),
    ('fail-21', 'pass-full', 21, 'session tmp path: reports/', 'WARN'),
    ('fail-3', 'pass-full', 3, 'bad status', 'FAIL'),
    ('fail-4', 'pass-full', 4, 'malformed', 'FAIL'),
    ('fail-4b', 'pass-full', 4, 'stale: decisions.md:1', 'FAIL'),
    ('fail-5', 'pass-full', 5, 'duplicated Status declaration', 'FAIL'),
    ('fail-6', 'pass-full', 6, 'out of order', 'FAIL'),
    ('fail-6b', 'pass-full', 6, 'archive newer than log oldest', 'FAIL'),
    ('fail-7', 'pass-full', 7, 'superseded seal: D-02', 'FAIL'),
    ('fail-7b', 'pass-full', 7, 'missing seal: D-09', 'FAIL'),
    ('fail-8', 'pass-full', 8, 'collision', 'WARN'),
    ('fail-8b', 'pass-full', 8, 'unresolved scope', 'WARN'),
    ('fail-9', 'pass-full', 9, 'experiment task missing metric fields', 'FAIL'),
    ('fail-9b', 'pass-full', 9, 'discovery task without Rounds budget', 'FAIL'),
    ('fail-9c', 'pass-full', 9, 'experiment task missing metric fields', 'FAIL'),
    ('fail-9d', 'pass-full', 9, 'experiment task missing metric fields', 'FAIL'),
    ('fail-10', 'pass-full', 10, 'terminal task without verification reference', 'FAIL'),
    ('fail-11', 'pass-full', 11, 'done task without usage row: T-01', 'FAIL'),
    ('fail-12', 'pass-full', 12, 'inherit', 'FAIL'),
    ('fail-12b', 'pass-full', 12, 'extreme', 'FAIL'),
    ('fail-13', 'pass-full', 13, 'over archive threshold', 'WARN'),
    ('fail-13b', 'pass-full', 13, '121 > 120', 'WARN'),
    ('fail-13c', 'pass-full', 13, '121 > 120', 'WARN'),
    ('fail-13d', 'pass-obligations', 13, 'snapshot drift: ## 2026-09-25 · session 3', 'WARN'),
    ('fail-13e', 'pass-obligations', 13, 'snapshot drift: - 2026-09-25 T-0042 moved to Complete.', 'WARN'),
    ('fail-13f', 'pass-full', 13, 'undated heading: ## Session notes', 'WARN'),
    ('fail-13g', 'pass-obligations', 13, 'snapshot drift: ## 2026-09-26 · session 4', 'WARN'),
    ('fail-13h', 'pass-obligations', 13, 'snapshot drift: ## 2026-09-27 · session 5', 'WARN'),
    ('fail-13i', 'pass-obligations', 13, 'undated heading: ## Undated notes', 'WARN'),
    ('fail-13j', 'pass-obligations', 13, 'snapshot drift: ## 2026-09-28 · session 6', 'WARN'),
    ('fail-13k', 'pass-obligations', 13, 'snapshot drift: ## 2026-09-28 · session 6', 'WARN'),
    ('fail-14', 'pass-full', 14, 'done task without closure report: T-02', 'FAIL'),
    ('fail-14b', 'pass-full', 14, 'done task without closure report: T-02', 'FAIL'),
    ('fail-15', 'pass-full', 15, 'stale reference-doc', 'WARN'),
    ('fail-16', 'pass-full', 16, 'duplicate start', 'FAIL'),
    ('fail-16b', 'pass-full', 16, 'unknown Event', 'FAIL'),
    ('fail-16-unsupported-lite', 'pass-lite', 16, 'invalid finish Outcome', 'FAIL'),
    # Row 17: one defect per overlay of the obligations workspace.
    ('fail-17', 'pass-obligations', 17, 'O-01', 'FAIL'),
    ('fail-17b', 'pass-obligations', 17, 'O-02', 'FAIL'),
    ('fail-17c', 'pass-obligations', 17, 'O-01', 'FAIL'),
    ('fail-17d', 'pass-obligations', 17, 'O-03', 'FAIL'),
    ('fail-17e', 'pass-obligations', 17, 'Done', 'FAIL'),
    ('fail-17f', 'pass-obligations', 17, 'T-A', 'FAIL'),
    ('fail-17g', 'pass-obligations', 17, 'T-A', 'FAIL'),
    ('fail-17h', 'pass-obligations', 17, 'O-01 (T-A)', 'FAIL'),
    ('fail-17i', 'pass-obligations', 17, '**O-01**', 'FAIL'),
    # /5 cases. An uncited Ready to run row fails row 10's citation check.
    ('fail-10-uncited-ready-v5', 'pass-full-5', 10, 'ready-to-run task missing ready citation', 'FAIL'),
    # C4: two /5 workspaces, one In progress and the other Waiting on owner, with colliding scope.
    ('fail-8-waiting-v5', 'pass-full-5', 8, 'collision', 'WARN'),
    # C5: a /5 workspace whose brief declares Status: (row 5 forbids it outside board.md).
    ('fail-5-status-in-brief-v5', 'pass-full-5', 5, 'duplicated Status declaration', 'FAIL'),
]
PASSES = [('pass-full', None), ('pass-lite', None),
          # C1: a full /5 workspace covering all ten states, a cited Ready row and a waiting: row.
          ('pass-full-5', None)]


def materialize(root, name, base=None):
    if base:
        materialize(root, base)
    source = FIXTURES / name
    if source.is_dir():
        shutil.copytree(source, root, dirs_exist_ok=True)
    workspace = root / 'docs/plans' / SLUG
    write_files(workspace, {relative: content() for relative, content in GENERATED.get(name, {}).items()})


def run_row(number, root, awk):
    env = dict(os.environ)
    tracker = env.get('TACKLE_AWK_INVOCATIONS')
    command = list(awk) if awk else ([shutil.which('awk')] if tracker and shutil.which('awk') else None)
    if command:
        bin_dir = root.parent / 'bin'
        bin_dir.mkdir(exist_ok=True)
        wrapper = bin_dir / 'awk'
        variant = Path(command[0]).name if awk else 'system'
        invocation = ('printf "%s\\n" ' + shlex.quote(variant) + ' >> "$TACKLE_AWK_INVOCATIONS"\n') if tracker else ''
        wrapper.write_text('#!/bin/sh\n' + invocation + 'exec ' + ' '.join(shlex.quote(part) for part in command) + ' "$@"\n')
        wrapper.chmod(0o755)
        env['PATH'] = str(bin_dir) + os.pathsep + env['PATH']
    child = run_lint_row(root, number, slug=SLUG, source=ROW_SOURCE.read_bytes(), env=env, timeout=30)
    record = dict(child_exit=child.returncode, timeout=False, launch_error=None,
                  signal=(-child.returncode if child.returncode < 0 else None),
                  inputs_stable=True, artifacts_present=True)
    return NAMESPACE['lint_verdict'](number, record, child.stdout, child.stderr), child


def seal_command():
    guide = (INSTALL / 'references/guides/verify.md').read_text()
    after = guide.split('<a id="seal-integrity-command"></a>', 1)[1]
    block = re.search(r'```sh\n(.*?)\n[ ]*```', after, re.S)[1]
    return '\n'.join(line[3:] if line.startswith('   ') else line for line in block.split('\n'))


class LintRowTests(unittest.TestCase):
    def workspace(self, name, base=None):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-lint-rows-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        root.mkdir()
        materialize(root, name, base)
        return root

    def test_clean_fixtures_pass_every_row(self):
        for awk_name, awk in awk_variants():
            for fixture, base in PASSES:
                root = self.workspace(fixture, base)
                for number in range(1, 22):
                    with self.subTest(awk=awk_name, fixture=fixture, row=number):
                        verdict, child = run_row(number, root, awk)
                        self.assertEqual(verdict, 'PASS', (child.returncode, child.stdout[:400], child.stderr[:400]))

    def test_each_row_fails_on_its_planted_defect(self):
        for awk_name, awk in awk_variants():
            for fixture, base, number, expected, wanted in FAILS:
                with self.subTest(awk=awk_name, fixture=fixture, row=number):
                    root = self.workspace(fixture, base)
                    verdict, child = run_row(number, root, awk)
                    self.assertEqual(verdict, wanted, (child.returncode, child.stdout[:400], child.stderr[:400]))
                    self.assertIn(expected, child.stdout.decode())

    def test_every_row_has_a_planted_defect(self):
        published = published_row_ids()
        self.assertEqual(published, (1, 2, 3, 4, 5, 6, 7, 8, 9, 10,
                                     11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21))
        synthetic = ('| Check | Pass condition |\n|---|---|\n'
                     '| 1 · First | pass |\n| 2 · Second | pass |\n| 3 · Third | pass |\n')
        self.assertEqual(published_row_ids(synthetic), (1, 2, 3))
        invalid_specs = (
            'No check table\n',
            '| Check | Pass condition |\n|---|---|\n',
            synthetic.replace('| 2 · Second | pass |\n', ''),
            synthetic.replace('| 2 · Second | pass |', '| two · Second | pass |'),
            synthetic.replace('| 2 · Second | pass |', '| 1 · Second | pass |'),
        )
        for invalid in invalid_specs:
            with self.subTest(spec=invalid), self.assertRaises(ValueError):
                published_row_ids(invalid)
        self.assertEqual({number for _, _, number, _, _ in FAILS}, set(published))
        self.assertTrue(all(wanted == ('WARN' if number in WARN_ROWS else wanted) for _, _, number, _, wanted in FAILS))

    def test_template_faithful_brief_passes_row_2(self):
        root = self.workspace('pass-full')
        first = (root / 'docs/plans/demo/tasks/T-01.md').read_text().split('\n', 1)[0]
        self.assertTrue(first.startswith('<a id='), first)
        verdict, child = run_row(2, root, None)
        self.assertEqual(verdict, 'PASS', child.stdout)

    def test_spec_rows_have_two_cells_and_row_programs_are_pipe_free(self):
        for line in SPEC.read_text().splitlines():
            if re.match(r'^\| [0-9]+ ·', line):
                with self.subTest(row=line[2:5]):
                    cells = re.split(r'(?<!\\)\|', line)
                    self.assertEqual(len(cells), 4, 'GFM splits this row into %d cells' % (len(cells) - 2))
        for number, row in rows().items():
            with self.subTest(program=number):
                self.assertNotIn(b'|', row['command'])

    def test_status_rows_share_the_header_extractor(self):
        for number in (3, 7, 8, 10, 11, 12, 14):
            with self.subTest(row=number):
                self.assertIn(EXTRACTOR.encode(), rows()[number]['command'])

    def test_severity_list_classifies_every_row(self):
        line = next(l for l in SPEC.read_text().splitlines() if 'warn-severity' in l and 'blocks execution' in l)
        blocking = set()
        for low, high in re.findall(r'(\d+)(?:–(\d+))?', line.split('a failure in rows', 1)[1].split('blocks', 1)[0]):
            blocking.update(range(int(low), int(high or low) + 1))
        self.assertEqual(blocking, set(published_row_ids()) - WARN_ROWS)

    def test_seal_integrity_command(self):
        command = seal_command().replace('<slug>', SLUG)
        clean = subprocess.run(['sh', '-c', command], cwd=self.workspace('pass-full'), capture_output=True, timeout=30)
        self.assertEqual((clean.returncode, clean.stdout, clean.stderr), (0, b'', b''))
        for fixture, expected in (('fail-seal', b'seal drift: C01'),
                                  ('fail-seal-unresolved', b'unresolved clause source: C09'),
                                  ('fail-seal-malformed', b'malformed clause hash: C02')):
            with self.subTest(fixture=fixture):
                child = subprocess.run(['sh', '-c', command], cwd=self.workspace(fixture, base='pass-full'),
                                       capture_output=True, timeout=30)
                self.assertEqual(child.returncode, 1, child.stderr)
                self.assertIn(expected, child.stdout)
                self.assertEqual(child.stdout.count(b'\n'), 1, child.stdout)

    def test_ci_has_no_loop_that_only_continues(self):
        for line in (ROOT / '.github/workflows/ci.yml').read_text().splitlines():
            loop = re.search(r'\bfor [^;]+; do (.*); done', line)
            if loop:
                with self.subTest(line=line.strip()[:60]):
                    statements = [s.strip() for s in loop[1].split(';') if s.strip()]
                    self.assertFalse(all(s.endswith('continue') for s in statements))


if __name__ == '__main__':
    unittest.main()
