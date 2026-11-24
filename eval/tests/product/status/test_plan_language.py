"""A declared language, not the plan text, sets the plan view's language, and a bad declaration never produces a page.

Guarantee: for a Full plan, the shipped script takes the page language from the workspace `AGENTS.md`: the primary
subtag of its `View language:` line, else of its `Plan language:` line, else the inference from the plan text. A code
other than `en` or `es` builds an English page with one visible note and exit 0. A malformed declaration (empty,
not a code, a template placeholder, or a repeated key) prints `language declaration: <reason>` on stderr and exits 2
in the build, `--page` and `--initiative` modes, before any write. `--check` and `--page --check` never read the
lines. A line inside a comment or a fence, an indented line and a lowercase key are not declarations. A Focused plan
ignores the lines. An initiative follows the root workspace only.
Failure it catches: a reader that guesses from any `AGENTS.md` line, one that ignores comments and fences, one that
accepts a duplicate or malformed line, one that runs on a check path, one that needs `Plan language` before it reads
`View language`, a page-mode refusal that prefixes `usage: `, and a page that differs when nothing is declared.
Consumer: the plan view the coordinator rebuilds, the auxiliary pages built in page mode and the initiative view.
Every case runs the real script as a child process on a disposable workspace. Whether an agent asks the owner the
question is outside this oracle; the intake guide and template text is read by the templates-family test, and the
plan-view guide's closing section is read here as text.
"""
import html
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_initiative as initiative  # noqa: E402
import test_plan_view as base  # noqa: E402
from test_plan_view_currency import Fixture, call, script_in, snapshot, stale_names  # noqa: E402

METHOD = '# AGENTS\n\n**Methodology: Tackle 9.1.0**\n'
SPANISH_SENTENCE = ('El plan describe los pasos de la migración. Cada tarea tiene una verificación. '
                    'La configuración queda lista después de la revisión.')
MASK = (re.compile(r'<meta name="tackle-(?:input-digest|file-revision)"[^>]*>'),
        re.compile(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2} \S+'))
PLACEHOLDER = '{' + '{code}' + '}'
SKIP = {'en': 'Skip to content', 'es': 'Ir al contenido'}
FRAGMENT = '<h1>Options</h1>\n<p>Two options.</p>\n'
MALFORMED = {
    'empty value': ['Plan language:'],
    'a word, not a code': ['Plan language: español'],
    'a template placeholder': ['Plan language: ' + PLACEHOLDER],
    'one letter': ['Plan language: e'],
    'two plan lines': ['Plan language: es', 'Plan language: en'],
    'two view lines': ['View language: es', 'View language: en'],
    'empty view value': ['Plan language: es', 'View language:'],
    'bad view code': ['View language: españolish'],
}


def agents(*lines, head=METHOD):
    return head + ''.join(line + '\n' for line in lines)


def spanish_plan():
    plan = base.workspace_files()['plan.md']
    plan = plan.replace('# Action plan — demo', '# Plan de acción — demo')
    return plan.replace('The plan says what ships and how each need is checked.', SPANISH_SENTENCE)


def files_for(plan=None, agents_text=None):
    files = base.workspace_files()
    if plan is not None:
        files['plan.md'] = plan
    if agents_text is None:
        files.pop('AGENTS.md')
    else:
        files['AGENTS.md'] = agents_text
    return files


def focused_files(agents_text):
    return {'plan.md': base.lite_plan(), 'history.md': '# History\n', 'AGENTS.md': agents_text}


def built(tmp, name, files):
    fixture = Fixture(Path(tmp) / name, files)
    return fixture, fixture.build()


def lang_of(page):
    return re.search(r'<html lang="([^"]*)"', page).group(1)


def island_of(page):
    return json.loads(re.search(r'id="plan-view-data">(.*?)</script>', page, re.S).group(1))


def masked(page):
    for pattern in MASK:
        page = pattern.sub('', page)
    return page


def notes_of(page):
    return re.findall(r'<p class="lang-note" role="note">(.*?)</p>', page, re.S)


def inferred(plan):
    return base.load_script('plan_view_inference')['language'](plan)


def fragment_file(fixture):
    path = fixture.root / 'fragment.html'
    path.write_text(FRAGMENT, encoding='utf-8')
    return path


def page_args(fixture, fragment, output, check=False):
    return ['--template', fixture.template] + (['--check'] if check else []) + ['--page', fragment, fixture.ws, output]


def declaration_error(case, result):
    case.assertEqual(result.returncode, 2, result.stdout + result.stderr)
    case.assertTrue(result.stderr.startswith('language declaration:'), result.stderr)
    case.assertNotIn('usage:', result.stderr)


class DeclaredLanguageTests(unittest.TestCase):
    def test_a_plan_language_line_sets_the_page_language_over_english_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, page = built(tmp, 'es', files_for(agents_text=agents('Plan language: es')))
            self.assertEqual(lang_of(page), 'es')
            self.assertEqual(island_of(page)['language'], 'es')
            self.assertIn(SKIP['es'], page)
            self.assertNotIn(SKIP['en'], page)
            self.assertEqual(notes_of(page), [])

    def test_a_view_language_line_sets_the_page_apart_from_the_records_with_or_without_a_plan_line(self):
        for name, lines in (('both', ['Plan language: en', 'View language: es']), ('view only', ['View language: es'])):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                _, page = built(tmp, 'v', files_for(agents_text=agents(*lines)))
                self.assertEqual(lang_of(page), 'es')
                self.assertIn(SKIP['es'], page)
                self.assertIn('Third', page)

    def test_a_view_language_line_wins_over_the_plan_language_line_for_spanish_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, page = built(tmp, 'v', files_for(spanish_plan(), agents('Plan language: es', 'View language: en')))
            self.assertEqual(lang_of(page), 'en')
            self.assertIn(SKIP['en'], page)

    def test_a_declaration_beats_the_inference_from_the_plan_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(inferred(spanish_plan()), 'es')
            _, page = built(tmp, 'v', files_for(spanish_plan(), agents('Plan language: en')))
            self.assertEqual(lang_of(page), 'en')
            self.assertIn(SKIP['en'], page)

    def test_without_a_declaration_the_inference_decides_and_a_focused_plan_ignores_the_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, plan in (('english', None), ('spanish', spanish_plan())):
                expected = inferred(plan if plan else base.workspace_files()['plan.md'])
                for variant, text in (('no agents', None), ('methodology only', agents())):
                    with self.subTest(plan=name, agents=variant):
                        _, page = built(tmp, name + variant, files_for(plan, text))
                        self.assertEqual(lang_of(page), expected)
                        self.assertEqual(notes_of(page), [])
            self.assertEqual((inferred(spanish_plan()), inferred(base.workspace_files()['plan.md'])), ('es', 'en'))
            _, declared = built(tmp, 'focused declared', focused_files(agents('Plan language: es')))
            _, plain = built(tmp, 'focused plain', focused_files(agents()))
            self.assertEqual(lang_of(declared), 'en')
            self.assertEqual(masked(declared), masked(plain))

    def test_an_unsupported_code_builds_an_english_page_with_one_visible_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            for lines in (['Plan language: fr'], ['Plan language: es', 'View language: fr']):
                with self.subTest(lines):
                    _, page = built(tmp, 'v' + str(len(lines)), files_for(agents_text=agents(*lines)))
                    self.assertEqual(lang_of(page), 'en')
                    self.assertEqual(island_of(page)['language'], 'en')
                    self.assertIn(SKIP['en'], page)
                    notes = notes_of(page)
                    self.assertEqual(len(notes), 1, notes)
                    self.assertIn('fr', html.unescape(notes[0]))
                    self.assertIn('English', notes[0])

    def test_case_spacing_and_region_subtags_do_not_change_a_valid_code(self):
        for line in ('Plan language: ES', 'Plan language:   es  ', 'Plan language: es-AR', 'View language: es-419'):
            with self.subTest(line), tempfile.TemporaryDirectory() as tmp:
                _, page = built(tmp, 'v', files_for(agents_text=agents(line)))
                self.assertEqual(lang_of(page), 'es')
                self.assertIn(SKIP['es'], page)
                self.assertEqual(notes_of(page), [])

    def test_a_malformed_declaration_stops_the_build_before_any_write(self):
        for name, lines in MALFORMED.items():
            for prior in (True, False):
                with self.subTest(name, prior=prior), tempfile.TemporaryDirectory() as tmp:
                    fixture = Fixture(tmp, files_for(agents_text=agents()))
                    if prior:
                        fixture.build()
                    (fixture.ws / 'AGENTS.md').write_text(agents(*lines), encoding='utf-8')
                    script_in(fixture.root)
                    before = snapshot(tmp)
                    result = call(fixture.root, fixture.args())
                    declaration_error(self, result)
                    self.assertEqual(snapshot(tmp), before)
                    self.assertEqual(fixture.page.exists(), prior)

    def test_a_malformed_declaration_stops_page_mode_without_the_usage_prefix(self):
        for name, lines in MALFORMED.items():
            for prior in (True, False):
                with self.subTest(name, prior=prior), tempfile.TemporaryDirectory() as tmp:
                    fixture = Fixture(tmp, files_for(agents_text=agents()))
                    fixture.build()
                    fragment, output = fragment_file(fixture), fixture.ws / 'aux.html'
                    if prior:
                        done = call(fixture.root, page_args(fixture, fragment, output))
                        self.assertEqual(done.returncode, 0, done.stderr)
                    (fixture.ws / 'AGENTS.md').write_text(agents(*lines), encoding='utf-8')
                    before = snapshot(tmp)
                    result = call(fixture.root, page_args(fixture, fragment, output))
                    declaration_error(self, result)
                    self.assertEqual(snapshot(tmp), before)
                    self.assertEqual(output.exists(), prior)

    def test_a_malformed_root_declaration_stops_the_initiative_build_and_a_sibling_line_is_ignored(self):
        for name, lines in MALFORMED.items():
            for prior in (True, False):
                with self.subTest(name, prior=prior), tempfile.TemporaryDirectory() as tmp:
                    if prior:
                        done, _ = initiative.build(tmp)
                        self.assertEqual(done.returncode, 0, done.stderr)
                    initiative.make(tmp, {'alpha/AGENTS.md': root_agents(*lines)})

                    def outputs():
                        return {p.name: p.read_bytes() for p in Path(tmp).iterdir()
                                if p.is_file() and 'initiative-view' in p.name}
                    before = outputs()
                    result, out = initiative.run(tmp, initiative.plans_of(tmp) / 'alpha',
                                                 options=('--initiative',), output=Path(tmp) / initiative.PAGE)
                    declaration_error(self, result)
                    self.assertEqual(out.exists(), prior)
                    self.assertEqual(outputs(), before)
        with tempfile.TemporaryDirectory() as tmp:
            changes = {'beta/AGENTS.md': agents('Plan language: ' + PLACEHOLDER)}
            result, out = initiative.build(tmp, changes)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_lines_that_are_not_declarations_are_not_read(self):
        cases = {
            'one line comment': '<!-- Plan language: es -->\n',
            'multi line comment': '<!--\nPlan language: es\n-->\n',
            'fenced block': '```\nPlan language: es\n```\n',
            'four spaces': '    Plan language: es\n',
            'one space': ' Plan language: es\n',
            'lowercase key': 'plan language: es\n',
            'view line in a comment': '<!-- View language: es -->\n',
        }
        with tempfile.TemporaryDirectory() as tmp:
            _, plain = built(tmp, 'plain', files_for(agents_text=agents()))
            self.assertEqual(lang_of(plain), 'en')
            for name, text in cases.items():
                with self.subTest(name):
                    fixture, page = built(tmp, 'case ' + name, files_for(agents_text=METHOD + text))
                    self.assertEqual(masked(page), masked(plain))
                    self.assertEqual(notes_of(page), [])

    def test_a_comment_holding_both_keys_is_skipped_and_the_live_line_after_it_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = METHOD + '<!-- Plan language: fr, View language: fr -->\nPlan language: es\n'
            _, page = built(tmp, 'v', files_for(agents_text=text))
            self.assertEqual(lang_of(page), 'es')


def root_agents(*lines):
    """The initiative root's AGENTS.md: its sibling table, with the given lines directly under the methodology line."""
    head = initiative.AGENTS_HEAD
    text = initiative.declares(('api', 'beta'), ('gamma', 'gamma'))
    return text.replace(head, head + ''.join(line + '\n' for line in lines) + ('\n' if lines else ''), 1)


class CheckPathTests(unittest.TestCase):
    def test_the_check_names_a_changed_declaration_and_never_reads_or_writes_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, files_for(agents_text=agents('Plan language: es')))
            fixture.build()
            current = fixture.check()
            self.assertEqual((current.returncode, current.stdout.strip()), (0, 'view current'))
            (fixture.ws / 'AGENTS.md').write_text(agents('Plan language: en'), encoding='utf-8')
            stale = fixture.check()
            self.assertEqual(stale.returncode, 1)
            self.assertEqual(stale_names(stale.stdout), ['AGENTS.md'])
            fixture.build()
            again = fixture.check()
            self.assertEqual((again.returncode, again.stdout.strip()), (0, 'view current'))
            (fixture.ws / 'AGENTS.md').write_text(agents('Plan language: español'), encoding='utf-8')
            broken = fixture.check()
            self.assertEqual(broken.returncode, 1)
            self.assertEqual(stale_names(broken.stdout), ['AGENTS.md'])
            self.assertNotIn('language declaration', broken.stdout + broken.stderr)

    def test_page_mode_follows_the_same_choice_and_its_check_reads_no_declaration(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, files_for(agents_text=agents('Plan language: es')))
            fixture.build()
            fragment, output = fragment_file(fixture), fixture.ws / 'aux.html'
            done = call(fixture.root, page_args(fixture, fragment, output))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(lang_of(output.read_text(encoding='utf-8')), 'es')
            self.assertIn(SKIP['es'], output.read_text(encoding='utf-8'))
            (fixture.ws / 'AGENTS.md').write_text(agents('Plan language: es', 'View language: en'), encoding='utf-8')
            done = call(fixture.root, page_args(fixture, fragment, output))
            self.assertEqual(done.returncode, 0, done.stderr)
            page = output.read_text(encoding='utf-8')
            self.assertEqual(lang_of(page), 'en')
            self.assertIn(SKIP['en'], page)
            for text in (agents('Plan language: en'), agents('Plan language: español')):
                (fixture.ws / 'AGENTS.md').write_text(text, encoding='utf-8')
                before = snapshot(tmp)
                checked = call(fixture.root, page_args(fixture, fragment, output, check=True))
                self.assertEqual((checked.returncode, checked.stdout.strip()), (0, 'view current'), checked.stderr)
                self.assertNotIn('language declaration', checked.stdout + checked.stderr)
                self.assertEqual(snapshot(tmp), before)

    def test_page_mode_gives_english_with_a_note_for_an_unsupported_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(tmp, files_for(agents_text=agents('Plan language: fr')))
            fixture.build()
            output = fixture.ws / 'aux.html'
            done = call(fixture.root, page_args(fixture, fragment_file(fixture), output))
            self.assertEqual(done.returncode, 0, done.stderr)
            page = output.read_text(encoding='utf-8')
            self.assertEqual(lang_of(page), 'en')
            self.assertEqual(len(notes_of(page)), 1)


class InitiativeLanguageTests(unittest.TestCase):
    def test_the_initiative_follows_the_root_declaration_and_ignores_a_sibling_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            changes = {'alpha/AGENTS.md': root_agents('Plan language: es'),
                       'beta/AGENTS.md': initiative.AGENTS_HEAD + 'Plan language: en\n'}
            result, out = initiative.build(tmp, changes)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(lang_of(out.read_text(encoding='utf-8')), 'es')
        with tempfile.TemporaryDirectory() as tmp:
            changes = {'alpha/AGENTS.md': root_agents(),
                       'beta/AGENTS.md': initiative.AGENTS_HEAD + 'Plan language: es\n'}
            result, out = initiative.build(tmp, changes)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(lang_of(out.read_text(encoding='utf-8')), 'en')

    def test_the_initiative_check_names_the_root_agents_entry_when_its_declaration_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = initiative.scratch_script(tmp)
            stale = initiative.stale_after_edit(script, tmp, 'alpha/AGENTS.md', '\nPlan language: es\n')
            self.assertIn('alpha:AGENTS.md', stale)


class IdentifierTests(unittest.TestCase):
    def test_canonical_identifiers_stay_exact_on_the_translated_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, page = built(tmp, 'es', files_for(spanish_plan(), agents('Plan language: es')))
            self.assertEqual(lang_of(page), 'es')
            data = island_of(page)
            for number in (1, 2, 3):
                self.assertIn(base.task_id(number), [task['id'] for task in data['tasks']])
                self.assertIn(base.task_id(number), page)
            for number in (1, 2, 3, 4):
                self.assertIn(base.req_id(number), data['requirements'])
                self.assertIn(base.req_id(number), page)
            for number in (1, 2):
                self.assertIn(base.decision_id(number), data['decisions'])
                self.assertIn(base.decision_id(number), page)


VIEW_GUIDE = base.REPO / 'skills/tackle/references/guides/plan-view.md'
OLD_SENTENCE = 'The script picks Spanish only on clear Spanish evidence in the plan; any other plan gets English'


class ViewGuideTests(unittest.TestCase):
    def test_the_view_guide_ends_with_a_language_section_and_drops_the_inference_only_sentence(self):
        text = VIEW_GUIDE.read_text(encoding='utf-8')
        headings, fenced = [], False
        for index, line in enumerate(text.splitlines()):
            if line.strip().startswith('```'):
                fenced = not fenced
            elif not fenced and line.startswith('## '):
                headings.append((index, line.strip()))
        self.assertEqual(headings[-1][1], '## Language')
        body = ' '.join('\n'.join(text.splitlines()[headings[-1][0] + 1:]).split())
        for needle in ('`Plan language:`', '`View language:`', 'English page with a visible note', 'exit 2',
                       'language declaration:'):
            self.assertIn(needle, body)
        self.assertLess(body.index('View language'), body.index('Plan language'))
        self.assertNotIn(OLD_SENTENCE, ' '.join(text.split()))


class LabelParityTests(unittest.TestCase):
    def test_both_label_sets_hold_the_same_keys_and_the_fallback_label_names_its_code_slot(self):
        namespace = base.load_script('plan_view_labels')
        ui, export_ui = namespace['UI'], namespace['EXPORT_UI']
        self.assertEqual(set(ui), {'en', 'es'})
        self.assertEqual(set(export_ui), {'en', 'es'})
        self.assertEqual(set(ui['en']), set(ui['es']))
        self.assertEqual(set(export_ui['en']), set(export_ui['es']))
        for code in ('en', 'es'):
            self.assertIn('lang_fallback', ui[code])
            self.assertIn('{code}', ui[code]['lang_fallback'])


if __name__ == '__main__':
    unittest.main()
