"""What the plan view does when a reader arrives, searches, opens the map or comes back.

The page's own controller runs on a page that the shipped command built, in the minimal DOM of plan_view_dom.js. The DOM
has no layout, so sizes, scrolling and painting are outside these checks. All data is synthetic.
"""
import json
import re
import tempfile
import unittest

from plan_view_dom import run_scenario
from test_architecture_map import base_map, delta_of, run_view
from test_plan_view import decision_id, req_id, run_recipe, scale_files, scale_page, task_id, workspace_files

FIRST, SECOND, THIRD = task_id(1), task_id(2), task_id(3)


class Behavior(unittest.TestCase):
    def run_on(self, page, code):
        result = run_scenario(page, code)
        self.assertEqual((result.returncode, result.stdout), (0, 'OK'), result.stdout + result.stderr)


class ReadersPath(Behavior):
    @classmethod
    def setUpClass(cls):
        files = workspace_files()
        files['view/summary.json'] = json.dumps({'tasks': {THIRD: 'It writes the <b>glossary</b>.'}})
        with tempfile.TemporaryDirectory() as tmp:
            result, out = run_recipe(tmp, files, 'reader')
            assert result.returncode == 0, result.stdout + result.stderr
            cls.page = out.read_text(encoding='utf-8')

    def scenario(self, code):
        self.run_on(self.page, 'const name = (n) => %s[n - 1], task = (n) => "task-" + name(n);\nconst found = (env) => env.all(".found").map((item) => item.id);\n' % json.dumps([FIRST, SECOND, THIRD]) + code)

    def test_a_link_opens_its_step_marks_one_item_and_lets_go(self):
        self.scenario(r"""
let env = load({ hash: '#' + task(3) });
assert.deepStrictEqual(found(env), [task(3)]);
assert.deepStrictEqual(env.all('details.step').map((step) => step.open), [false, false, true], 'only its own step opens');
env.location.hash = '#' + task(1);
env.window.fire('hashchange');
assert.deepStrictEqual(found(env), [task(1)]);
assert.deepStrictEqual(env.all('details.step').map((step) => step.open), [true, false, true], 'an open step stays open');
env.root.key('Escape');
assert.deepStrictEqual([found(env), env.location.hash], [[], '']);
env.location.hash = '#' + task(2);
env.window.fire('hashchange');
env.one('h1').dispatch('pointerdown');
assert.deepStrictEqual([found(env), env.location.hash], [[], ''], 'a press anywhere lets go');
env = load({ hash: '#waiting' });
assert.deepStrictEqual(found(env), [], 'a whole section takes no mark');
for (const hash of ['#top', '#absent', '#%zz']) { assert.deepStrictEqual(found(load({ hash })), [], hash); }
""")

    def test_a_box_of_the_process_opens_its_task_with_the_pointer_and_the_keyboard(self):
        self.scenario(r"""
for (const act of [(box) => box.click(), (box) => box.key('Enter'), (box) => box.key(' ')]) {
  const env = load();
  act(env.one('.process [data-go="' + task(2) + '"]'));
  assert.deepStrictEqual(found(env), [task(2)]);
  assert.ok(env.document.getElementById(task(2)).closest('details').open);
}
const env = load();
env.one('.process [data-go]').key('Tab');
assert.deepStrictEqual(found(env), []);
assert.strictEqual(env.window.TacklePlanView.select(name(3)), true);
assert.deepStrictEqual(found(env), [task(3)]);
assert.strictEqual(env.window.TacklePlanView.select('absent'), false);
assert.deepStrictEqual(found(env), [task(3)], 'an unknown task changes nothing');
env.window.TacklePlanView.clear();
assert.deepStrictEqual(found(env), []);
""")

    def test_a_link_to_a_record_opens_the_technical_part_on_its_tab(self):
        self.scenario(r"""
const env = load({ hash: '#requirement-%s' });
const shown = () => env.all('.records').filter((block) => block.classList.contains('on')).map((block) => block.id);
const pressed = () => env.all('[data-records][aria-pressed="true"]').map((button) => button.getAttribute('data-records'));
assert.ok(env.one('.technical-fold').open && env.document.getElementById('requirement-%s').open);
assert.deepStrictEqual([shown(), pressed()], [['records-requirements'], ['requirements']]);
env.location.hash = '#decision-record-%s';
env.window.fire('hashchange');
assert.deepStrictEqual([shown(), pressed()], [['records-decisions'], ['decisions']]);
env.one('[data-records="tasks"]').click();
assert.deepStrictEqual([shown(), pressed()], [['records-tasks'], ['tasks']]);
assert.deepStrictEqual(load().all('.records.on').map((block) => block.id), ['records-requirements'], 'the first tab opens');
""" % (req_id(2), req_id(2), decision_id(2)))

    def test_search_finds_words_in_any_order_with_or_without_accents(self):
        self.scenario(r"""
const env = load(), input = env.one('#plan-search'), hits = env.one('.hits');
const type = (text) => { input.value = text; input.dispatch('input'); return hits.querySelectorAll('a').map((link) => link.getAttribute('href')); };
assert.deepStrictEqual(type('THIRD'), ['#' + task(3)]);
assert.deepStrictEqual(type('glossary third'), ['#' + task(3)], 'the text of a card counts too');
assert.strictEqual(hits.querySelectorAll('b').length, 1, 'the text of the plan is never markup');
assert.deepStrictEqual(type('écope'), type('scope').length ? type('ecope') : []);
assert.deepStrictEqual(type('nothing like this'), []);
assert.ok(!hits.hidden && hits.querySelector('p').textContent.length > 0, 'an empty result says so');
type('  ');
assert.ok(hits.hidden);
type('r');
const links = hits.querySelectorAll('a');
assert.ok(links.length > 1);
const marked = () => hits.querySelectorAll('a').findIndex((link) => link.classList.contains('on'));
input.key('ArrowDown'); assert.strictEqual(marked(), 0);
input.key('ArrowDown'); assert.strictEqual(marked(), 1);
input.key('ArrowUp'); input.key('ArrowUp'); assert.strictEqual(marked(), links.length - 1);
let followed = null;
links.forEach((link, at) => link.addEventListener('click', () => { followed = at; }));
input.key('Enter');
assert.strictEqual(followed, links.length - 1);
assert.ok(hits.hidden, 'the list closes after a choice');
type('third'); input.key('Escape');
assert.deepStrictEqual([hits.hidden, input.value], [true, '']);
type('third'); env.one('h1').dispatch('pointerdown');
assert.ok(hits.hidden);
env.root.key('/');
assert.strictEqual(env.document.activeElement, input);
""")

    def test_a_result_that_is_already_the_address_still_takes_the_reader_there(self):
        self.scenario(r"""
const env = load({ hash: '#' + task(3) }), input = env.one('#plan-search');
env.all('.found').forEach((item) => item.classList.remove('found'));
input.value = 'third'; input.dispatch('input');
env.one('.hits a').click();
assert.deepStrictEqual(found(env), [task(3)]);
""")

    def test_the_page_remembers_what_was_open_and_a_link_wins_over_the_old_place(self):
        self.scenario(r"""
let env = load();
env.document.getElementById('step-3').open = true;
env.one('.technical-fold').open = true;
env.one('[data-records="tasks"]').click();
env.window.pageYOffset = 640;
env.window.fire('pagehide');
const saved = env.store;
env = load({ store: saved });
assert.deepStrictEqual(env.all('details.step').map((step) => step.open), [false, false, true]);
assert.ok(env.one('.technical-fold').open && env.one('#records-tasks').classList.contains('on'));
assert.strictEqual(env.window.scrolled, 640);
env = load({ store: saved, hash: '#' + task(1) });
assert.strictEqual(env.window.scrolled, undefined);
assert.deepStrictEqual(found(env), [task(1)]);
for (const text of ['{', '[]', '{"open":["absent"],"tab":"absent"}']) {
  env = load({ store: { 'tackle-plan-view:/plan-view.html': text } });
  assert.ok(env.one('#records-requirements').classList.contains('on'), text);
}
""")

    def test_the_index_opens_as_a_menu_and_closes_with_escape_or_a_choice(self):
        self.scenario(r"""
const env = load(), menu = env.one('.menu'), rail = env.one('.rail');
const state = () => [rail.classList.contains('open'), menu.getAttribute('aria-expanded')];
menu.click(); assert.deepStrictEqual(state(), [true, 'true']);
menu.click(); assert.deepStrictEqual(state(), [false, 'false']);
menu.click(); env.root.key('Escape');
assert.deepStrictEqual(state(), [false, 'false']);
assert.strictEqual(env.document.activeElement, menu);
menu.click(); rail.querySelector('.rail-here a').click();
assert.deepStrictEqual(state(), [false, 'false']);
assert.strictEqual(env.all('.rail-here a[aria-current="true"]').length, 1);
""")

    def test_the_theme_choice_toggles_persists_and_survives_blocked_storage(self):
        self.scenario(r"""
let env = load();
env.one('#theme').click();
assert.deepStrictEqual([env.root.getAttribute('data-theme'), env.store['tackle-plan-view-theme']], ['dark', 'dark']);
env.one('#theme').click();
assert.strictEqual(env.root.getAttribute('data-theme'), 'light');
env = load({ media: { '(prefers-color-scheme: dark)': true } });
env.one('#theme').click();
assert.strictEqual(env.root.getAttribute('data-theme'), 'light', 'the first toggle leaves the system dark theme');
env = load({ storage: 'throws' });
env.one('#theme').click();
assert.strictEqual(env.root.getAttribute('data-theme'), 'dark');
assert.ok(env.root.classList.contains('js') && !env.root.classList.contains('no-js'));
""")

    def test_the_client_names_the_snapshot_and_opens_no_transport_even_on_a_loopback_address(self):
        self.scenario(r"""
const env = load();
let calls = 0;
env.location.protocol = 'http:';
env.location.hostname = '127.0.0.1';
env.location.reload = () => { calls += 1; };
env.window.fetch = () => { calls += 1; return Promise.resolve({}); };
env.window.setInterval = () => { calls += 1; };
vm.runInContext(env.scripts.client, env.context);
await settle();
assert.ok(/^Snapshot generated: \d{4}-\d{2}-\d{2}/.test(env.one('#plan-freshness').textContent));
assert.strictEqual(calls, 0, 'it never fetches, polls or reloads');
""")

    def test_only_a_running_script_hides_content(self):
        css = re.search(r'<style>(.*?)</style>', self.page, re.S).group(1)
        self.assertRegex(self.page, r'<html lang="en" class="no-js">')
        for rule in ('.js .records:not(.on){display:none}', '.no-js .technical-body nav{display:none}', '.no-js .bar .find{display:none}'):
            self.assertIn(rule, css)
        self.assertEqual([rule for rule in re.findall(r'^[^\n{}]*(?:\.records|\.step-body|\[data-whole\])[^\n{}]*\{display:none\}', css, re.M) if not rule.startswith('.js ')], [])


class LargeProcess(Behavior):
    def test_the_whole_process_opens_on_request_and_folds_again(self):
        result, page = scale_page(scale_files([(n, 'Step %d' % n, [n - 1] if n > 1 else [], 'Draft') for n in range(1, 21)]), 'whole')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.run_on(page, r"""
const env = load(), button = env.one('.swap'), block = env.one('.two-sheets');
const state = () => [block.classList.contains('whole'), button.textContent];
assert.ok(!button.hidden);
assert.deepStrictEqual(state(), [false, 'Show all 20 tasks']);
button.click(); assert.deepStrictEqual(state(), [true, 'Show the summary']);
button.click(); assert.deepStrictEqual(state(), [false, 'Show all 20 tasks']);
assert.strictEqual(block.querySelector('[data-whole]').querySelectorAll('.node').length, 20);
""")


class ArchitectureMap(Behavior):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            result, cls.page, _ = run_view(tmp, 'map', delta_of(), base_map())
        assert result.returncode == 0, result.stdout + result.stderr

    def scenario(self, code, **options):
        self.run_on(self.page, r"""
const env = load(%s), map = env.one('.map'), card = env.one('.map-card');
const at = (name) => env.document.getElementById('component-' + name);
const marked = (kind) => env.all('.component').filter((node) => node.classList.contains(kind)).map((node) => node.getAttribute('data-component')).sort();
const lit = () => env.all('.wire').filter((wire) => wire.classList.contains('on')).map((wire) => wire.getAttribute('data-from') + '>' + wire.getAttribute('data-to')).sort();
const empty = () => [marked('on'), marked('near'), lit(), card.classList.contains('full'), env.one('.map-sheet svg').classList.contains('picked')];
const nothing = [[], [], [], false, false];
""" % json.dumps(options) + code)

    def test_a_press_shows_one_part_with_its_neighbors_and_there_are_five_ways_out(self):
        self.scenario(r"""
const ways = [() => env.one('h1').dispatch('pointerdown'), () => at('store').click(), () => card.querySelector('.clear').click(), () => env.root.key('Escape'), () => env.one('.map-sheet svg').click()];
for (const out of ways) {
  at('store').click();
  assert.deepStrictEqual([marked('on'), marked('near'), lit()], [['store'], ['intake', 'report'], ['intake>store', 'store>report']]);
  assert.strictEqual(at('store').getAttribute('aria-pressed'), 'true');
  assert.strictEqual(card.querySelector('h3').textContent, 'Store');
  out();
  assert.deepStrictEqual(empty(), nothing);
  assert.strictEqual(env.all('.component[aria-pressed="true"]').length, 0);
}
at('store').key('Enter'); assert.deepStrictEqual(marked('on'), ['store']);
at('store').key(' '); assert.deepStrictEqual(empty(), nothing);
""")

    def test_the_card_tells_before_after_and_connections_and_walks_to_a_neighbor(self):
        self.scenario(r"""
at('store').click();
const fields = () => card.querySelectorAll('dt').map((name) => name.textContent);
assert.strictEqual(fields().length, 4);
assert.ok(card.textContent.includes('Keeps records, faster.'));
assert.ok(!card.textContent.includes('·'), 'no loose separator');
const next = card.querySelector('[data-pick="intake"]');
next.click();
assert.deepStrictEqual(marked('on'), ['intake']);
assert.strictEqual(fields().length, 3, 'a part that stays the same has one description');
env.one('[data-when="before"]').click();
at('store').click();
assert.strictEqual(fields().length, 3);
assert.ok(!card.textContent.includes('Keeps records, faster.'), 'before the plan nothing changed yet');
""")

    def test_before_and_after_keep_a_part_that_exists_in_both(self):
        self.scenario(r"""
const count = () => env.one('.map-count').textContent, after = count();
assert.ok(!env.one('.switch').hidden);
at('viewer').click();
assert.deepStrictEqual(marked('near'), ['intake']);
env.one('[data-when="before"]').click();
assert.ok(map.classList.contains('before'));
assert.notStrictEqual(count(), after);
assert.deepStrictEqual(empty(), nothing, 'a new part does not exist before');
at('intake').click();
assert.deepStrictEqual(marked('near'), ['store']);
env.one('[data-when="after"]').click();
assert.deepStrictEqual([marked('on'), marked('near'), count()], [['intake'], ['store', 'viewer'], after]);
assert.deepStrictEqual(env.all('[data-when][aria-pressed="true"]').map((button) => button.getAttribute('data-when')), ['after']);
""")

    def test_the_same_link_picks_the_part_again_after_it_was_let_go(self):
        self.scenario(r"""
const visit = (name) => { env.location.hash = '#component-' + name; env.window.fire('hashchange'); };
visit('store');
assert.deepStrictEqual([marked('on'), env.location.hash], [['store'], '#component-store']);
env.one('[data-when="before"]').click();
assert.deepStrictEqual(marked('on'), ['store']);
env.root.key('Escape');
assert.deepStrictEqual([marked('on'), env.location.hash], [[], '']);
visit('store');
at('intake').click();
assert.deepStrictEqual([marked('on'), env.location.hash], [['intake'], ''], 'the address never names another part');
visit('viewer');
env.one('[data-when="before"]').click();
assert.deepStrictEqual([marked('on'), env.location.hash], [[], ''], 'a part that did not exist before leaves no address behind');
visit('viewer');
assert.deepStrictEqual([marked('on'), map.classList.contains('before')], [['viewer'], false]);
visit('store');
env.one('[data-when="before"]').click();
env.one('.map-changes a[href="#component-store"]').click();
assert.deepStrictEqual([marked('on'), map.classList.contains('before')], [['store'], false], 'the same link from the keyboard goes back to after');
env.location.hash = '#waiting';
env.root.key('Escape');
assert.strictEqual(env.location.hash, '#waiting', 'an address of something else stays');
""")

    def test_a_link_to_a_part_picks_it(self):
        self.scenario(r"""
assert.deepStrictEqual([marked('on'), env.all('.found').length], [['lint'], 0]);
env.one('[data-when="before"]').click();
env.location.hash = '#component-viewer';
env.window.fire('hashchange');
assert.deepStrictEqual([marked('on'), map.classList.contains('before')], [['viewer'], false]);
env.location.hash = '#component-absent';
env.window.fire('hashchange');
assert.deepStrictEqual(marked('on'), ['viewer']);
""", hash='#component-lint')


if __name__ == '__main__':
    unittest.main()
