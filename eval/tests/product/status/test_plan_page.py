"""What the plan view page says and where: its index, its sections, its two diagrams and its records.

The functions of plan_page.py receive plain values and return markup, so each case calls them in this process. Every
text that comes from a workspace is hostile somewhere in these cases. All data is synthetic.
"""
import html
import json
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[4] / 'skills/tackle/scripts'
sys.path.insert(0, str(SCRIPTS))
import plan_page
from plan_view_dom import run_scenario

UI = plan_page.UI['en']
BAD = '<b onmouseover="x()">&'
SAFE = html.escape(BAD)


class Balance(HTMLParser):
    """The elements a fragment opens and never closes, or closes out of order."""

    def __init__(self, fragment):
        super().__init__()
        self.stack, self.wrong = [], []
        self.feed(fragment)
        self.wrong += self.stack

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if self.stack[-1:] == [tag]:
            self.stack.pop()
        else:
            self.wrong.append('/' + tag)


def plain(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


def entry(title, done=1, total=2, **facts):
    return dict(dict(title=title, done=done, total=total, finished=done == total > 0, href='../%s/v.html' % title, note='', relation='', current=False), **facts)


def card(ident, **facts):
    return dict(dict(id=ident, title='Do %s' % ident, kind='done', state='Complete', line='', changed='', limit='', needs=[], opens=[]), **facts)


class Texts(unittest.TestCase):
    def test_both_languages_say_the_same_things_with_the_same_slots(self):
        slots = lambda text: sorted(re.findall(r'\{\w+\}', text))
        english, spanish = plan_page.UI['en'], plan_page.UI['es']
        self.assertEqual(sorted(english), sorted(spanish))
        self.assertEqual({key: slots(text) for key, text in english.items()}, {key: slots(text) for key, text in spanish.items()})

    def test_a_count_of_one_has_its_own_words(self):
        self.assertEqual([plan_page.plural(UI, 'count_tasks', n) for n in (0, 1, 2)], ['0 tasks', '1 task', '2 tasks'])
        self.assertEqual(plan_page.plural(UI, 'show_all', 1), 'Show all 1 tasks')

    def test_a_share_is_full_only_when_everything_is_done(self):
        self.assertEqual([plan_page.share(*pair) for pair in ((0, 0), (0, 3), (1, 3), (299, 300), (3, 3))], [0, 0, 33, 99, 100])

    def test_no_text_closes_the_data(self):
        found = plan_page.data_island(['</script>&', 'é'])
        self.assertNotRegex(found, r'[<>&]')
        self.assertTrue(found.isascii())
        self.assertEqual(json.loads(found), ['</script>&', 'é'])


class Frame(unittest.TestCase):
    def rail(self, plan, parts, related=()):
        return plan_page.rail(plan, parts, list(related), [('journey', 'Journey'), ('waiting', BAD)], UI)

    def test_the_index_marks_one_page_and_keeps_every_other_link(self):
        parts = [entry('one', 2, 2), entry('two', current=True), entry('three', href=None, note='No view yet')]
        page = self.rail(entry('Plan'), parts)
        self.assertEqual(re.findall(r'<li class="current"><a href="#top" aria-current="page"><span><b>(.*?)</b>', page), ['two'])
        self.assertEqual(re.findall(r'<li><a href="([^"]*)"><span><b>(.*?)</b>', page), [('../Plan/v.html', 'Overview'), ('../one/v.html', 'one')])
        self.assertIn('<li><span class="plain"><span><b>three</b><small>No view yet</small></span>', page)
        self.assertEqual(page.count('class="full"'), 1, 'only a finished part has the check')
        self.assertIn('class="full"', self.rail(entry('Plan'), [entry('one', 5, 6, finished=True)]), 'a skipped task leaves nothing to do')
        self.assertEqual(re.findall(r'hidden">([^<]*)<', page), ['2 of 2 tasks done', '1 of 2 tasks done', '1 of 2 tasks done'])
        self.assertIn('<a href="#waiting">%s</a>' % SAFE, page)

    def test_every_entry_closes_what_it_opens_and_says_why_it_is_there(self):
        page = self.rail(entry('Plan'), [entry('one', href=None)], [entry('far', relation='feeds it', note='No view yet')])
        self.assertEqual(Balance(page).wrong, [])
        self.assertIn('<p class="rail-plan"><a href="../Plan/v.html">Plan</a><span>1 of 2 tasks done</span></p>', page)
        self.assertIn('<b>far</b><small>feeds it</small><small>No view yet</small>', page)
        self.assertIn('<p class="rail-plan"><a href="#top">Plan</a>', self.rail(entry('Plan', current=True), []))

    def test_a_plan_without_parts_shows_only_itself(self):
        page = self.rail(entry('Plan', current=True), [])
        self.assertEqual(plain(page), 'Plan 1 of 2 tasks done Overview On this page Journey ' + BAD)
        self.assertIn('Related plans', plain(self.rail(entry('Plan'), [], [entry(BAD, relation='api')])))
        self.assertNotIn(BAD, self.rail(entry(BAD), [entry(BAD)], [entry(BAD, relation=BAD, note=BAD)]))
        self.assertNotIn('tasks done', self.rail(entry('Plan', 0, 0), []))

    def test_the_path_ends_where_the_reader_is(self):
        for part, roadmap, expected in ((None, None, 'Plan'), (None, 'r.html', 'Roadmap / Plan'), (entry('two'), 'r.html', 'Roadmap / Plan / two'), (entry('two'), None, 'Plan / two')):
            with self.subTest(expected=expected):
                page = plan_page.path(entry('Plan'), part, roadmap, UI)
                self.assertEqual(plain(page), expected)
                self.assertEqual(re.findall(r'<b aria-current="page">(.*?)</b>', page), [expected.split(' / ')[-1]])
                self.assertEqual(re.findall(r'<a href="([^"]*)">', page), ([roadmap] if roadmap else []) + (['../Plan/v.html'] if part else []))

    def test_the_way_to_the_next_part_names_the_very_next_one_and_never_claims_the_end_too_soon(self):
        plan = entry('Plan')
        def way(*parts):
            page = plan_page.pager(plan, list(parts), UI)
            self.assertEqual(Balance(page).wrong, [])
            return re.findall(r'<(?:a href="([^"]*)"|div)><span>(.*?)</span><b>(.*?)</b>(?:<span>(.*?)</span>)?', page)
        here, gone = entry('here', current=True), entry('gone', href=None, note='No view yet')
        back = ('../Plan/v.html', 'Back to the plan', 'Overview', '')
        self.assertEqual(way(entry('one'), here, entry('two'), entry('three')), [('../one/v.html', 'Previous part', 'one', ''), ('../two/v.html', 'Next part', 'two', '')])
        self.assertEqual(way(here, entry('two')), [back, ('../two/v.html', 'Next part', 'two', '')])
        self.assertEqual(way(here, gone, entry('two')), [back, ('', 'Next part', 'gone', 'No view yet')])
        self.assertEqual(way(entry('one'), gone, here), [('', 'Previous part', 'gone', 'No view yet'), ('../Plan/v.html', 'You have seen every part. Back to', 'Overview', '')])
        self.assertEqual(way(here), [back])
        self.assertEqual(way(entry('one')), [])
        plan.update(href=None, note='No view yet')
        self.assertEqual(way(here), [('', 'Back to the plan', 'Overview', 'No view yet')])

    def test_the_cover_shows_progress_state_and_what_waits_on_the_owner(self):
        page = plan_page.hero(entry(BAD, 1, 3), BAD, [('done', BAD), ('you', 'b')], [('Now', BAD)], BAD, '<p>note</p>', UI)
        self.assertNotIn(BAD, page)
        self.assertEqual(plain(page), '{0} {0} note 1 of 3 tasks Now {0} You {0}'.format(BAD))
        self.assertEqual(re.findall(r'<i class="(k-\w+)"', page), ['k-done', 'k-you'])
        empty = plan_page.hero(entry('Plan', 0, 0), '', [], [], '', '', UI)
        self.assertEqual(plain(empty), 'Plan')
        for page in (plan_page.hero(entry('Plan', 0, 0), '', [('later', 'a')], [], '', '', UI), plan_page.hero(entry('Plan', 0, 2), '', [], [], '', '', UI)):
            self.assertRegex(page, 'class="cover-(figure|cells)"')
        self.assertEqual([re.search(r'data-long="(\w+)"', plan_page.hero(entry('x' * n), '', [], [], '', '', UI)).group(1) for n in (24, 25)], ['false', 'true'])
        self.assertEqual([re.search(r'data-many="(\w+)"', plan_page.hero(entry('x'), '', [('done', '')] * n, [], '', '', UI)).group(1) for n in (24, 25)], ['false', 'true'])

    def test_a_part_never_wears_the_cover(self):
        page = plan_page.part_head(entry(BAD, 1, 1), 2, 3, BAD, '<i>map</i>', '', UI)
        self.assertEqual(plain(page), 'Part 2 of 3 {0} {0} 1 of 1 task done map'.format(BAD))
        self.assertNotIn('class="hero"', page)
        self.assertNotIn('class="objective"', plan_page.part_head(entry('a'), 1, 1, '', '', '', UI))
        self.assertNotIn('part-progress', plan_page.part_head(entry('a', 0, 0), 1, 1, '', '', '', UI), 'a part without a board counts nothing')


class RoadmapReturn(unittest.TestCase):
    ACTIVE = '../../roadmap-view/index.html#version-1.0.0'

    def assert_links(self, *cases):
        """Run the shipped controller on the same page as if it were opened at each path."""
        template = (SCRIPTS.parent / 'references/plan-view.template.md').read_text(encoding='utf-8')
        scripts = re.findall(r'<script id="plan-view-(?:controller|freshness)">.*?</script>', template, re.S)
        page = '<html><body><div class="path">%s</div>%s</body></html>' % (
            plan_page.path(entry('Plan'), entry('two'), self.ACTIVE, UI), ''.join(scripts))
        result = run_scenario(page, '''
for (const [pathname, expected] of %s) {
  const view = load();
  view.location.pathname = pathname;
  vm.runInContext(view.scripts.controller, view.context);
  assert.deepStrictEqual(view.all('.path a').map((link) => link.getAttribute('href')), [expected, '../Plan/v.html'], pathname);
}
''' % json.dumps(cases))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_active_page_keeps_its_link(self):
        self.assert_links(('/repo/docs/plans/slug/plan-view.html', self.ACTIVE))

    def test_the_same_page_in_the_archive_goes_one_folder_further_up(self):
        self.assert_links(('/repo/docs/plans/.archive/slug/plan-view.html', '../' + self.ACTIVE))

    def test_a_repository_under_a_folder_named_archive_is_not_an_archived_page(self):
        self.assert_links(('/srv/.archive/repo/docs/plans/slug/plan-view.html', self.ACTIVE))


class Sections(unittest.TestCase):
    def test_every_section_has_the_place_the_index_links_to_and_closes_what_it_opens(self):
        pair = [dict(title='a', text='b', changed='c')]
        step = [dict(title='One', text='', state='blocked', tasks=['T-0001'])]
        tasks = {'T-%04d' % n: card('T-%04d' % n) for n in range(1, 9)}
        for ident, page in (('journey', plan_page.road([], {'T-0001': card('T-0001')}, UI)), ('journey', plan_page.road(step + step, tasks, UI)), ('overview', plan_page.outcomes(pair, UI)),
                            ('choices', plan_page.choices([dict(text='a', group='g')], 1, UI)), ('findings', plan_page.findings(pair, UI)), ('waiting', plan_page.still_open('', [('a', ['b'])], [('c', [])], [], '', UI)),
                            ('links', plan_page.connections([('a', 'b', 'c')], [], UI)), ('technical', plan_page.technical([('one', 'One', 1, '', '')], UI)),
                            ('graph', plan_page.process([node('a'), node('b')], [], UI)), ('architecture', plan_page.architecture(dict(areas=[], components={}, relations=[], whole=True, mismatch=''), UI)[0])):
            with self.subTest(section=ident):
                self.assertRegex(page, r'^<section class="sec[^"]*" id="%s">' % ident)
                self.assertEqual(Balance(page).wrong, [])

    def test_a_long_road_folds_its_finished_steps_even_when_all_are_finished(self):
        def shown(done, count):
            tasks = {'T-%04d' % n: card('T-%04d' % n) for n in range(count)}
            page = plan_page.road([dict(title='Step %d' % n, text='', state='done' if n < done else 'later', tasks=['T-%04d' % n]) for n in range(count)], tasks, UI)
            self.assertEqual(len(re.findall('id="task-', page)), count)
            return re.findall(r'<details class="step k-(\w+)".*?<h3>(.*?)</h3>', page)
        self.assertEqual(shown(13, 13), [('done', '13 steps complete')])
        self.assertEqual(shown(11, 13), [('done', '11 steps complete'), ('later', 'Step 11'), ('later', 'Step 12')])
        self.assertEqual([len(shown(*case)) for case in ((12, 12), (1, 13), (2, 13), (0, 13))], [12, 13, 12, 13])
        self.assertEqual(shown(1, 13)[0], ('done', 'Step 0'), 'one finished step keeps its own name')

    def test_the_step_where_the_plan_is_does_not_claim_that_work_started(self):
        page = plan_page.road([dict(title='One', text='', state='now', tasks=['T-0001']), dict(title='Two', text='', state='later', tasks=[])], {'T-0001': card('T-0001', kind='later', state='Draft')}, UI)
        self.assertEqual(re.findall(r'<span class="step-count">.*?<small>(.*?)</small>', page), ['Now', 'Not started'])

    def test_a_blocked_step_carries_the_same_warning_as_one_that_waits_on_the_owner(self):
        marks = [re.search(r'class="step-mark" aria-hidden="true">(.*?)<', plan_page.road([dict(title='One', text='', state=state, tasks=['T-0000']), dict(title='Two', text='', state='later', tasks=[])], {
            'T-0000': card('T-0000')}, UI)).group(1) for state in ('done', 'now', 'you', 'blocked', 'later')]
        self.assertEqual(marks, ['✓', '', '!', '!', ''])

    def test_a_card_says_what_changed_the_limit_and_both_directions(self):
        page = plan_page.task_card(card('T-0001', title=BAD, line=BAD, changed=BAD, limit=BAD, needs=[(BAD, '#a"')], opens=[('Far', None)], alias='demo:T-0001', href='part.html'), UI)
        self.assertNotIn(BAD, page)
        self.assertEqual(plain(page), '{0} Complete {0} What changed {0} Accepted limit {0} Needs {0} Leads to Far Open this part'.format(BAD))
        self.assertIn('id="task-T-0001" data-alias="demo:T-0001"', page)
        self.assertEqual(re.findall(r'<li>(.*?)</li>', page), ['<a href="#a&quot;">%s</a>' % SAFE, '<span>Far</span>'])
        bare = plan_page.task_card(card('T-0001', alias='T-0001'), UI)
        self.assertEqual((plain(bare), 'data-alias' in bare, '<dl>' in bare), ('Do T-0001 Complete', False, False))
        self.assertIn('<details class="task-facts"><summary>Needs and results</summary><dl>', plan_page.task_card(card('T-0001', limit='x'), UI, True))
        self.assertNotIn('<details', plan_page.task_card(card('T-0001'), UI, True))

    def test_every_task_has_one_place_and_the_ones_out_of_the_version_close_the_road(self):
        cards = {ident: card(ident) for ident in ('T-0001', 'T-0002', 'T-0003', 'T-0004')}
        steps = [dict(title='First', text=BAD, state='done', tasks=['T-0002']), dict(title='Second', text='', state='you', tasks=['T-0001', 'T-0003'])]
        page = plan_page.road(steps, cards, UI)
        self.assertEqual(re.findall(r'id="task-([^"]*)"', page), ['T-0002', 'T-0001', 'T-0003', 'T-0004'])
        self.assertEqual(re.findall(r'<details class="step k-(\w+)" id="(step-\d)"><summary><span[^>]*>(.*?)</span><h3>(.*?)</h3>.*?<span class="step-count">(.*?)<small>(.*?)</small>', page), [
            ('done', 'step-1', '✓', 'First', '1 task', 'Done'), ('you', 'step-2', '!', 'Second', '2 tasks', 'Waits on you'), ('skip', 'step-3', '', 'Not in this version', '1 task', 'Not in this version')])
        self.assertNotIn(BAD, page)

    def test_a_short_plan_shows_its_tasks_open_and_a_long_one_folds_them(self):
        step = lambda count: [dict(title='Tasks', text='', state='now', tasks=['T-%04d' % n for n in range(count)])]
        tasks = lambda count: {'T-%04d' % n: card('T-%04d' % n, limit='x') for n in range(count)}
        few, many = plan_page.road(step(6), tasks(6), UI), plan_page.road(step(7), tasks(7), UI)
        self.assertEqual((few.count('<details'), 'data-count="6"' in few), (0, True))
        self.assertEqual((many.count('class="task-facts"'), 'data-count="many"' in many), (7, True))
        self.assertEqual(plan_page.road([], {}, UI), '')
        for steps in ([], step(7)):
            page = plan_page.road(steps, tasks(7), UI)
            self.assertEqual((len(re.findall('id="task-', page)), 'class="step k-' in page, UI['out_step'] in page), (7, False, False), 'no task leaves the version because there is one step')
        self.assertEqual(re.findall(r'id="task-([^"]*)"', plan_page.road([], tasks(2), UI)), ['T-0000', 'T-0001'])

    def test_decisions_keep_their_reason_and_their_group(self):
        items = [dict(text=BAD, why=BAD, group='Safety'), dict(text='Two', why='', group='Speed'), dict(text='Three', why='', group='Safety')]
        page = plan_page.choices(items, 9, UI)
        self.assertNotIn(BAD, page)
        self.assertEqual(plain(page).split('Safety', 1)[1], ' {0} {0} Three Speed Two See all 9 decisions'.format(BAD))
        self.assertIn('data-flat="false"', page)
        flat = plan_page.choices([dict(text='One')], 0, UI)
        self.assertEqual(('data-flat="true"' in flat, 'See all' in flat, '<h3>' in flat), (True, False, False))
        self.assertEqual(plan_page.choices([], 9, UI), '')

    def test_one_recorded_decision_has_its_own_words(self):
        self.assertIn('>See the record of the decision<', plan_page.choices([dict(text='One')], 1, UI))

    def test_findings_outcomes_and_connections(self):
        page = plan_page.findings([dict(title=BAD, text=BAD, changed=BAD), dict(title='b', text='c', changed='')], UI)
        self.assertEqual((page.count(SAFE), page.count('<b>What changed</b>'), BAD in page), (3, 1, False))
        self.assertEqual((plan_page.findings([], UI), plan_page.outcomes([], UI)), ('', ''))
        self.assertIn('<li><h3>%s</h3><p>%s</p></li>' % (SAFE, SAFE), plan_page.outcomes([dict(title=BAD, text=BAD)], UI))
        links = plan_page.connections([(BAD, BAD, 'a.html#t')], [('Out', 'Next', None)], UI)
        self.assertEqual(re.findall(r'<li>(.*?)</li>', links), ['<a href="a.html#t">%s</a><p>%s</p>' % (SAFE, SAFE), '<span>Out</span><p>Next</p>'])
        self.assertEqual(plain(plan_page.connections([], [], UI)).split('ready. ')[1], 'Receives Nothing from another plan. Delivers Nothing to another plan.')

    def test_what_waits_on_the_owner_comes_first_or_says_nothing(self):
        page = plan_page.still_open('Here we are.', [(BAD, [BAD, 'b'])], [('Left', [])], [('Limit', ['c'])], '<p>old</p>', UI)
        self.assertEqual(plain(page), 'What stays open Here we are. old Waits on you {0} {0} b Left to do Left Risks and limits Limit c'.format(BAD))
        self.assertIn('<section class="for-you">', page)
        quiet = plan_page.still_open('', [], [], [], '', UI)
        self.assertEqual((plain(quiet), 'for-you' in quiet), ('What stays open Waits on you Nothing waits on you.', False))

    def test_the_records_stay_whole_without_a_script(self):
        page = plan_page.technical([('one', BAD, 2, 'note', '<p>first</p>'), ('two', 'Two', 0, '', '<p>second</p>')], UI)
        self.assertEqual(re.findall(r'data-records="(\w+)" aria-pressed="(\w+)"', page), [('one', 'true'), ('two', 'false')])
        self.assertEqual(re.findall(r'<section class="records" id="records-(\w+)">', page), ['one', 'two'])
        self.assertEqual(re.findall(r'<p class="note">(.*?)</p>', page), ['note'])
        self.assertNotIn(BAD, page)
        self.assertEqual(plan_page.record('a"b', BAD, BAD, BAD, '<p>x</p>'),
                         '<details class="record" id="a&quot;b"><summary><code>{0}</code><b>{0}</b><span>{0}</span></summary><div><p>x</p></div></details>'.format(SAFE))


def node(ident, kind='done', **facts):
    return dict(dict(id=ident, title='Do %s' % ident, kind=kind, note=kind), **facts)


class Process(unittest.TestCase):
    def test_a_box_says_its_state_and_opens_its_task_or_its_plan(self):
        page, _ = plan_page.draw_process([node('a', go='task-a', title=BAD), node('b', 'later', href='b.html', share=40), node('c', 'outside')], [('a', 'b')], 'Name')
        self.assertNotIn(BAD, page)
        self.assertEqual(re.findall(r'<(a|g) class="(node [^"]*)"([^>]*)>', page), [
            ('g', 'node k-done', ' data-go="task-a" tabindex="0" role="button" aria-label="%s · done"' % SAFE),
            ('a', 'node k-later', ' href="b.html" aria-label="Do b · later"'), ('g', 'node k-outside', ' role="img" aria-label="Do c · outside"')])
        self.assertEqual(re.findall(r'<rect class="bar-done"[^>]*width="([^"]*)"', page), ['64'])

    def test_an_arrow_is_solid_only_when_its_start_is_finished(self):
        for start, line in ((node('a'), 'met'), (node('a', 'now'), 'open'), (node('a', 'outside'), 'open'), (node('a', 'outside', met=True), 'met')):
            with self.subTest(start=start):
                page, _ = plan_page.draw_process([start, node('b')], [('a', 'b')], '')
                self.assertEqual(re.findall(r'<path class="(met|open)"', page), [line])

    def test_a_long_title_makes_every_box_taller(self):
        height = lambda title: plan_page.draw_process([node('a', title=title), node('b')], [('a', 'b')], '')[1]['boxes']['b'][3]
        self.assertEqual([height(text) for text in ('Short', 'Two lines of words here', 'word ' * 16)], [64, 64, 128])

    def test_boxes_without_arrows_fill_rows_under_the_drawing(self):
        _, drawn = plan_page.draw_process([node(name) for name in 'abcdefgh'] + [node('x'), node('y')], [('x', 'y')], '')
        rows = {}
        for name in 'abcdefgh':
            rows.setdefault(drawn['boxes'][name][1], []).append(drawn['boxes'][name][0])
        self.assertEqual([len(row) for row in rows.values()], [5, 3])
        self.assertGreater(min(rows), drawn['boxes']['x'][1] + 64)
        self.assertGreaterEqual(drawn['size'][1], max(rows) + 64)

    def test_a_large_process_opens_short_and_keeps_the_whole_one(self):
        nodes = [node('a')] + [node('n%02d' % n, 'later', go='task-n%02d' % n) for n in range(14)]
        page = plan_page.process(nodes, [('a', 'n%02d' % n) for n in range(14)], UI)
        brief, whole = page.split('data-whole')
        self.assertEqual((brief.count('class="node'), whole.count('class="node')), (2, 15))
        self.assertIn('14 tasks', plain(brief))
        self.assertIn('data-other="Show the summary" hidden>Show all 15 tasks</button>', page)
        self.assertNotIn('data-whole', plan_page.process(nodes[:14], [], UI))
        self.assertEqual(plan_page.process([], [], UI), '')
        self.assertEqual(re.findall(r'<i class="k-(\w+)"', page), ['done', 'later'])

    def test_the_short_process_stacks_open_tasks_behind_the_last_finished_one(self):
        nodes = [node('a'), node('b'), node('c', 'later'), node('d', 'later'), node('e', 'skip'), node('f', 'skip'), node('g', 'later'), node('p', 'later', share=0)]
        shown, edges = plan_page.short_process(nodes, [('a', 'b'), ('b', 'c'), ('c', 'd'), ('a', 'd'), ('b', 'e'), ('e', 'f'), ('b', 'p')], UI)
        titles = {item['id']: item['title'] for item in shown}
        self.assertEqual([titles[item['id']] for item in shown], ['Do a', 'Do b', 'Do p', '2 tasks', '2 tasks out of this version', 'Do g'])
        self.assertEqual(sorted((titles[start], titles[end]) for start, end in edges), [('Do a', 'Do b'), ('Do b', '2 tasks'), ('Do b', '2 tasks out of this version'), ('Do b', 'Do p')])

    def test_the_short_process_reads_from_the_start_and_opens_what_stands_alone(self):
        chain = [node('d', 'later'), node('c', 'later'), node('b'), node('a')]
        shown, _ = plan_page.short_process(chain, [('a', 'b'), ('b', 'c'), ('c', 'd')], UI)
        self.assertEqual([item['title'] for item in shown], ['Do b', 'Do a', '2 tasks'])
        alone, _ = plan_page.short_process([node('a', go='task-a'), node('b', 'later', go='task-b')], [('a', 'b')], UI)
        self.assertEqual([(item['go'], item.get('stack', False)) for item in alone], [('task-a', False), ('task-b', False)])
        pair, _ = plan_page.short_process([node('a'), node('b', 'later'), node('c', 'later')], [('a', 'b'), ('b', 'c')], UI)
        self.assertEqual([item.get('stack', False) for item in pair], [False, True])
        two, arrows = plan_page.short_process([node('z'), node('a'), node('b'), node('c', 'later')], [('a', 'b'), ('b', 'c'), ('z', 'c')], UI)
        self.assertEqual(arrows, [('a', 'b'), ('b', two[-1]['id'])], 'an open task waits behind the finished one that comes last')
        done = plan_page.process([node('n%02d' % n) for n in range(15)], [], UI)
        self.assertEqual((done.count('class="node'), 'data-whole' in done), (15, False), 'nothing to summarize, so no second drawing')

    def test_the_legend_names_each_state_it_shows_and_the_share_of_a_part(self):
        every = ('done', 'now', 'you', 'blocked', 'later', 'skip', 'outside')
        page = plan_page.process([node(kind, kind) for kind in reversed(every)], [], UI)
        self.assertEqual(re.findall(r'<li><i class="k-(\w+)"[^>]*></i>(.*?)</li>', page), [(kind, UI['k_' + kind]) for kind in every])
        self.assertNotIn(UI['process_parts'], page)
        part = plan_page.process([node('a', share=0), node('b')], [], UI)
        self.assertIn('<li><i class="k-share" aria-hidden="true"></i>%s</li></ul>' % UI['k_share'], part)
        self.assertIn('%s %s</p>' % (UI['process_lede'], UI['process_parts']), part)

    def test_the_minimap_marks_one_box_and_says_no_name(self):
        page = plan_page.minimap([node('a', title='Secret'), node('b')], [('a', 'b')], 'b', 'v.html#graph', UI)
        self.assertEqual((page.count('<rect'), page.count('class="here"'), 'Secret' in page), (2, 1, False))
        self.assertTrue(page.startswith('<a class="minimap" href="v.html#graph">'))
        self.assertTrue(plan_page.minimap([node('a')], [], 'a', None, UI).startswith('<div class="minimap">'))


PROCESS_OF = ([node('a', go='task-a', title='First step of a long title that takes several lines'), node('b', 'now', share=40, stack=True), node('c', 'outside', href='c.html', met=True),
               node('d', 'later'), node('e', 'blocked'), node('f', 'skip')], [('a', 'b'), ('a', 'd'), ('b', 'e'), ('c', 'e')], 'Name')
LOOSE_OF = ([node('n%d' % n) for n in range(7)], [], 'Name')


def part(title, state='same', added=False, **facts):
    return dict(dict(area='core', title=title, before='Was.', after='Is.', state=state, added=added, tasks=[], sources=[], stale=False), **facts)



MAP_OF = dict(areas=[('one', 'First area'), ('two', 'Second area')], whole=True, mismatch='', relations=[('a', 'b', 'calls', False, False), ('c', 'b', 'reads', True, False), ('b', 'd', '', True, True)], components={
    'a': part('Alpha', area='one'), 'b': part('Beta', 'change', area='two'), 'c': part('Gamma', 'new', True, area='one'), 'd': part('Delta', 'wait', True, area='two')})


class Architecture(unittest.TestCase):
    def model(self, **facts):
        parts = {'a': part(BAD), 'b': part('Beta', 'change'), 'c': part('Gamma', 'new', True), 'd': part('Delta', 'wait', True)}
        return dict(dict(areas=[('core', BAD), ('none', 'Empty')], components=parts, relations=[('a', 'b', BAD, False, False), ('c', 'b', 'reads', True, False), ('d', 'a', '', True, True)], whole=True, mismatch=''), **facts)

    def test_the_map_tells_new_changed_pending_and_same_apart(self):
        page, data = plan_page.architecture(self.model(), UI)
        self.assertNotIn(BAD, page)
        self.assertEqual(re.findall(r'<g class="component (c-\w+(?: is-added)?)" id="component-(\w)"', page), [('c-same', 'a'), ('c-change', 'b'), ('c-new is-added', 'c'), ('c-wait is-added', 'd')])
        self.assertEqual(re.findall(r'<g class="wire([^"]*)" data-from="(\w)" data-to="(\w)"', page), [('', 'a', 'b'), (' is-new', 'c', 'b'), (' is-new is-wait', 'd', 'a')])
        self.assertEqual(data['counts'], ['2 components, 1 connection', '4 components, 3 connections'])
        self.assertEqual(re.findall(r'<li><h4><a href="#component-(\w)">', page), ['c', 'b', 'd'], 'new first, then changed, then pending')
        self.assertEqual(re.findall(r'<li><i class="c-([\w-]+)"', page), ['new', 'change', 'wait', 'same', 'link', 'link-wait'])
        self.assertNotIn('Empty', page)
        self.assertEqual(sorted(data['words']), sorted(key for key in UI if key.startswith('c_')))
        backwards, _ = plan_page.architecture(self.model(components=dict(reversed(self.model()['components'].items())), relations=[]), UI)
        self.assertEqual(re.findall(r'<li><h4><a href="#component-(\w)">', backwards), ['c', 'b', 'd'])
        self.assertEqual(json.loads(plan_page.data_island(data))['components']['a']['title'], BAD)

    def test_a_change_with_work_left_never_reads_as_done(self):
        parts = {'a': part('Alpha', 'partly'), 'b': part('Beta', 'partly', True), 'c': part('Gamma')}
        page, _ = plan_page.architecture(self.model(components=parts, relations=[('a', 'c', '', True, True), ('b', 'c', '', True, False)]), UI)
        self.assertEqual(re.findall(r'<li><i class="c-([\w-]+)"', page), ['partly', 'same', 'link', 'link-wait'])
        self.assertEqual(re.findall(r'<g class="wire([^"]*)"', page), [' is-new is-wait', ' is-new'])
        self.assertEqual(re.findall(r'<td>([^<]*)</td>', page), ['Alpha', 'New connection, not done', 'Gamma', 'Beta', '', 'Gamma'], 'the table says it in words')
        self.assertEqual(re.findall(r'<span class="c-partly">(.*?)</span>', page), ['Partly done'] * 2)

    def test_the_legend_tells_a_new_connection_from_one_with_work_left(self):
        for relations, expected in (([('a', 'b', 'calls', False, False)], []), ([('a', 'b', 'calls', True, False)], ['link']), ([('a', 'b', 'calls', True, True)], ['link-wait']), ([('a', 'b', 'calls', False, True)], [])):
            with self.subTest(relations=relations):
                page, _ = plan_page.architecture(self.model(components={'a': part('Alpha'), 'b': part('Beta')}, relations=relations), UI)
                self.assertEqual(re.findall(r'<li><i class="c-(link[\w-]*)"', page), expected)
        self.assertIn('<td>calls · New connection, not done</td>', page)

    def test_the_counts_and_the_legend_follow_what_the_map_holds(self):
        parts = {'a': part('Alpha', 'new', True), 'b': part('Beta', 'new', True), 'c': part('Gamma', 'new', True), 'd': part('Delta', 'new')}
        page, data = plan_page.architecture(self.model(components=parts, relations=[]), UI)
        self.assertEqual(data['counts'], ['1 component, 0 connections', '4 components, 0 connections'])
        self.assertEqual(re.findall(r'<li><i class="c-(\w+)"', page), ['new'])

    def test_a_map_without_changes_offers_no_second_picture(self):
        page, _ = plan_page.architecture(self.model(components={'a': part('Alpha')}, relations=[]), UI)
        self.assertIn('This plan changes nothing in the map.', page)
        for absent in ('data-when', 'class="map-changes"', 'class="map-all"', 'c-link'):
            self.assertNotIn(absent, page)

    def test_notes_name_an_old_map_and_sources_that_are_gone(self):
        parts = {'a': part('Alpha', stale=True), 'b': part('Beta', stale=True), 'c': part('Gamma')}
        page, _ = plan_page.architecture(self.model(components=parts, relations=[], mismatch='Old map.'), UI)
        self.assertEqual(re.findall(r'<p class="note">(.*?)</p>', page)[:2], ['Old map.', 'These components name files that are gone: Alpha, Beta.'])
        scoped, _ = plan_page.architecture(self.model(whole=False), UI)
        self.assertIn('with its neighbors', scoped)



# The accepted markup of the small drawings above. A change here is a change of what readers see: look at the page first.
PROCESS = (
    '<svg class="process" viewBox="0 0 1240 512" style="min-width:918px" role="group" aria-label="Name">'
    '<defs><marker id="arrow" viewBox="0 0 10 10" refX="3" refY="5" markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto">'
    '<path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs><g class="wires" aria-hidden="true"><path class="halo" d="M 700 64L 890 64L 890 128L 1073 128"/>'
    '<path class="halo" d="M 700 192L 890 192L 890 128L 1073 128"/><path class="open" d="M 700 64L 890 64L 890 128L 1073 128"/>'
    '<path class="met" d="M 700 192L 890 192L 890 128L 1073 128"/><path class="halo" d="M 160 192L 350 192L 350 64L 533 64"/>'
    '<path class="halo" d="M 160 192L 350 192L 350 320L 533 320"/><path class="met" d="M 160 192L 350 192L 350 64L 533 64"/>'
    '<path class="met" d="M 160 192L 350 192L 350 320L 533 320"/><circle cx="350" cy="192" r="5"/></g>'
    '<g class="node k-done" data-go="task-a" tabindex="0" role="button" aria-label="First step of a long title that takes several lines · done">'
    '<rect class="box" x="0" y="144" width="160" height="96"/>'
    '<foreignObject x="0" y="144" width="160" height="96"><p>First step of a long title that takes several lines</p></foreignObject></g>'
    '<g class="node k-now stack" role="img" aria-label="Do b · now"><rect class="box" x="540" y="16" width="160" height="96"/>'
    '<rect class="bar-all" x="540" y="106" width="160" height="6"/><rect class="bar-done" x="540" y="106" width="64" height="6"/>'
    '<foreignObject x="540" y="16" width="160" height="90"><p>Do b</p></foreignObject></g>'
    '<a class="node k-outside" href="c.html" aria-label="Do c · outside"><rect class="box" x="540" y="144" width="160" height="96"/>'
    '<foreignObject x="540" y="144" width="160" height="96"><p>Do c</p></foreignObject></a><g class="node k-later" role="img" aria-label="Do d · later">'
    '<rect class="box" x="540" y="272" width="160" height="96"/><foreignObject x="540" y="272" width="160" height="96"><p>Do d</p></foreignObject></g>'
    '<g class="node k-blocked" role="img" aria-label="Do e · blocked"><rect class="box" x="1080" y="80" width="160" height="96"/>'
    '<foreignObject x="1080" y="80" width="160" height="96"><p>Do e</p></foreignObject></g><g class="node k-skip" role="img" aria-label="Do f · skip">'
    '<rect class="box" x="0" y="400" width="160" height="96"/><foreignObject x="0" y="400" width="160" height="96"><p>Do f</p></foreignObject></g></svg>')
LOOSE = (
    '<svg class="process" viewBox="0 0 1240 192" style="min-width:918px" role="group" aria-label="Name">'
    '<defs><marker id="arrow" viewBox="0 0 10 10" refX="3" refY="5" markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto">'
    '<path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs><g class="wires" aria-hidden="true"></g><g class="node k-done" role="img" aria-label="Do n0 · done">'
    '<rect class="box" x="0" y="16" width="160" height="64"/><foreignObject x="0" y="16" width="160" height="64"><p>Do n0</p></foreignObject></g>'
    '<g class="node k-done" role="img" aria-label="Do n1 · done"><rect class="box" x="224" y="16" width="160" height="64"/>'
    '<foreignObject x="224" y="16" width="160" height="64"><p>Do n1</p></foreignObject></g><g class="node k-done" role="img" aria-label="Do n2 · done">'
    '<rect class="box" x="448" y="16" width="160" height="64"/><foreignObject x="448" y="16" width="160" height="64"><p>Do n2</p></foreignObject></g>'
    '<g class="node k-done" role="img" aria-label="Do n3 · done"><rect class="box" x="672" y="16" width="160" height="64"/>'
    '<foreignObject x="672" y="16" width="160" height="64"><p>Do n3</p></foreignObject></g><g class="node k-done" role="img" aria-label="Do n4 · done">'
    '<rect class="box" x="896" y="16" width="160" height="64"/><foreignObject x="896" y="16" width="160" height="64"><p>Do n4</p></foreignObject></g>'
    '<g class="node k-done" role="img" aria-label="Do n5 · done"><rect class="box" x="0" y="112" width="160" height="64"/>'
    '<foreignObject x="0" y="112" width="160" height="64"><p>Do n5</p></foreignObject></g><g class="node k-done" role="img" aria-label="Do n6 · done">'
    '<rect class="box" x="224" y="112" width="160" height="64"/><foreignObject x="224" y="112" width="160" height="64"><p>Do n6</p></foreignObject></g>'
    '</svg>')
MINIMAP = (
    '<div class="minimap"><svg viewBox="-3 -3 1246 518" aria-hidden="true"><path d="M 160 192L 350 192L 350 64L 533 64"/>'
    '<path d="M 160 192L 350 192L 350 320L 533 320"/><path d="M 700 64L 890 64L 890 128L 1073 128"/><path d="M 700 192L 890 192L 890 128L 1073 128"/>'
    '<rect x="0" y="144" width="160" height="96"/><rect class="here" x="540" y="16" width="160" height="96"/>'
    '<rect x="540" y="144" width="160" height="96"/><rect x="540" y="272" width="160" height="96"/><rect x="1080" y="80" width="160" height="96"/>'
    '<rect x="0" y="400" width="160" height="96"/></svg><span>Where this part sits in the plan</span></div>')
MAP = (
    '<svg viewBox="0 0 1056 227" role="group" aria-label="Before and after"><path class="rule" d="M 0 124 H 1056"/>'
    '<foreignObject x="0" y="30" width="132" height="60"><p class="area">First area</p></foreignObject>'
    '<foreignObject x="0" y="136" width="132" height="60"><p class="area">Second area</p></foreignObject>'
    '<g class="wire" data-from="a" data-to="b" aria-hidden="true"><path d="M 582 92L 582 105.5L 786 105.5L 786 129"/>'
    '<path class="tip" d="M 786 135l-4.5 -8h9z"/></g><g class="wire is-new" data-from="c" data-to="b" aria-hidden="true">'
    '<path d="M 760 92L 760 112.5L 786 112.5L 786 129"/><path class="tip" d="M 786 135l-4.5 -8h9z"/></g>'
    '<g class="wire is-new is-wait" data-from="b" data-to="d" aria-hidden="true"><path d="M 760 198L 760 211.5L 964 211.5L 964 205"/>'
    '<path class="tip" d="M 964 199l-4.5 8h9z"/></g>'
    '<g class="component c-same" id="component-a" data-component="a" tabindex="0" role="button" aria-pressed="false" aria-label="Alpha. Unchanged">'
    '<rect x="516" y="30" width="158" height="62"/><foreignObject x="516" y="30" width="158" height="62"><p>Alpha</p></foreignObject></g>'
    '<g class="component c-change" id="component-b" data-component="b" tabindex="0" role="button" aria-pressed="false" aria-label="Beta. Changed">'
    '<rect x="694" y="136" width="158" height="62"/><foreignObject x="694" y="136" width="158" height="62"><p>Beta</p></foreignObject></g>'
    '<g class="component c-new is-added" id="component-c" data-component="c" tabindex="0" role="button" aria-pressed="false" aria-label="Gamma. New">'
    '<rect x="694" y="30" width="158" height="62"/><foreignObject x="694" y="30" width="158" height="62"><p>Gamma</p></foreignObject></g>'
    '<g class="component c-wait is-added" id="component-d" data-component="d" tabindex="0" role="button" aria-pressed="false" aria-label="Delta. Planned, not done">'
    '<rect x="872" y="136" width="158" height="62"/><foreignObject x="872" y="136" width="158" height="62"><p>Delta</p></foreignObject></g></svg>')


class Drawings(unittest.TestCase):
    maxDiff = None

    def test_the_small_drawings_stay_as_they_were_accepted(self):
        spaced = lambda drawn: re.sub(r'([ML])(?=\d)', r'\1 ', drawn)
        self.assertEqual(spaced(plan_page.draw_process(*PROCESS_OF)[0]), PROCESS)
        self.assertEqual(spaced(plan_page.draw_process(*LOOSE_OF)[0]), LOOSE)
        self.assertEqual(spaced(plan_page.minimap(*PROCESS_OF[:2], 'b', None, UI)), MINIMAP)
        self.assertEqual(spaced(re.search(r'<svg.*</svg>', plan_page.architecture(MAP_OF, UI)[0], re.S).group(0)), MAP)

    def test_a_wire_that_passes_a_column_bends_without_an_arrowhead_of_its_own(self):
        edges = [('a', 'b'), ('b', 'c'), ('c', 'd'), ('p', 'q'), ('p', 'd')]
        page, _ = plan_page.draw_process([node(name) for name in 'abcdpq'], edges, '')
        wires = re.findall(r'<path class="met( bend)?"', page)
        self.assertEqual((wires.count(''), wires.count(' bend') > 0), (len(edges), True))

    def test_a_title_takes_one_more_line_after_sixteen_characters(self):
        heights = [plan_page.box_height([text]) for text in ('', 'x' * 48, ' '.join(['x' * 15] * 3), ' '.join(['x' * 16] * 3), ' '.join(['x' * 16] * 4), 'x' * 112, 'a b ' * 17)]
        self.assertEqual(heights, [2.0, 2.5, 2.5, 2.5, 3.0, 4.5, 3.5])


if __name__ == '__main__':
    unittest.main()
