"""One reversible task selection is shared by every reader of the generated plan view.

The shipped recipe writes a page for a small fixture; its own controller then runs on its own markup in a
minimal DOM (plan_view_dom.js). Selecting a task from the graph, the task list, an anchor or the public API
marks the same task in the graph, the list, the inspector and the title strip, traces its prerequisites and
dependents from the board's dependencies, and clears on a second selection or Escape. Filters, the theme
choice, diagram zoom and the optional live client are covered on the same page. No browser layout,
painting or native behavior is observed.
"""
import tempfile
import unittest

from plan_view_dom import run_scenario
from test_plan_view import BOARD_HEAD, req_id, run_recipe, task_id

STATES = {1: 'Complete', 2: 'In progress', 3: 'Draft', 4: 'Draft', 5: 'Draft'}
DEPENDS = {1: [], 2: [1], 3: [2], 4: [3], 5: [2]}
TITLES = {1: 'First step', 2: 'Second step', 3: 'Third step', 4: 'Fourth step', 5: 'Side branch'}


def fixture():
    rows = ''.join('| %s | %s | `tasks/%s.md` | %s | %s | v |\n' % (
        task_id(n), TITLES[n], task_id(n), ', '.join(task_id(d) for d in DEPENDS[n]) or 'none', STATES[n]) for n in sorted(STATES))
    files = {'plan.md': '# Plan — Selection\n\nThe plan has a short chain and one side branch.\n\n| Criterion | Required behavior |\n|---|---|\n| `%s` | one |\n' % req_id(1),
             'task-board.md': BOARD_HEAD + rows, 'AGENTS.md': '# AGENTS\n\n**Methodology: Tackle 9.1.0**\n'}
    for n in STATES:
        files['tasks/%s.md' % task_id(n)] = '# Task\n\n- **Traces to**: %s\n' % req_id(1)
    return files


def render(files=None, case='selection'):
    with tempfile.TemporaryDirectory() as tmp:
        result, out = run_recipe(tmp, files or fixture(), case)
        assert result.returncode == 0, result.stdout + result.stderr
        return out.read_text(encoding='utf-8')


HELPERS = r"""
const T = (n) => ['T', String(n).padStart(2, '0')].join('-');
const ids = (env, selector, attribute) => env.all(selector).map((n) => n.getAttribute(attribute || 'data-task')).sort();
const edges = (env, kind) => env.all('.flow-svg .edge.' + kind).map((e) => e.getAttribute('data-from') + '>' + e.getAttribute('data-to')).sort();
"""


class PlanSelectionTests(unittest.TestCase):
    page = None

    @classmethod
    def setUpClass(cls):
        cls.page = render()

    def scenario(self, code, page=None):
        result = run_scenario(page or self.page, HELPERS + code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, 'OK', result.stderr)

    def test_a_graph_selection_reaches_every_reader_and_traces_the_board_dependencies(self):
        self.scenario(r"""
const env = load();
const node = env.one('.flow-svg .node[data-task="' + T(3) + '"]');
node.click();
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(3));
assert.ok(env.one('#task-' + T(3)).classList.contains('selected'));
assert.ok(env.one('.tb-cell[data-task="' + T(3) + '"]').classList.contains('on'));
assert.ok(env.one('.flow-svg').classList.contains('tracing'));
assert.deepStrictEqual(ids(env, '.flow-svg .node.sel'), [T(3)]);
assert.deepStrictEqual(ids(env, '.flow-svg .node.up'), [T(1), T(2)]);
assert.deepStrictEqual(ids(env, '.flow-svg .node.down'), [T(4)]);
assert.deepStrictEqual(edges(env, 'up'), [T(1) + '>' + T(2), T(2) + '>' + T(3)]);
assert.deepStrictEqual(edges(env, 'down'), [T(3) + '>' + T(4)]);
assert.deepStrictEqual(env.all('.task.related').map((c) => c.id).sort(), ['task-' + T(1), 'task-' + T(2), 'task-' + T(4)]);
const body = env.one('#flow-inspector .inspector-body');
assert.ok(!body.hidden && env.one('#flow-inspector .inspector-empty').hidden);
assert.ok(body.textContent.includes('Third step'));
assert.ok(body.textContent.includes('Second step'), 'the inspector lists what the task needs');
assert.ok(!body.textContent.includes(T(3)), 'the inspector shows no task code');
assert.ok(body.querySelector('a[href="#task-' + T(3) + '"]') || body.querySelectorAll('a').length, 'the inspector links back to the task list');
assert.ok(!env.one('#clear-trace').hidden);
node.click();
assert.strictEqual(env.root.getAttribute('data-selected-task'), null);
assert.strictEqual(env.all('.task.selected, .task.related, .tb-cell.on, .flow-svg .node.sel, .flow-svg .node.up, .flow-svg .edge.up').length, 0);
assert.ok(!env.one('.flow-svg').classList.contains('tracing'));
assert.ok(env.one('#flow-inspector .inspector-body').hidden && !env.one('#flow-inspector .inspector-empty').hidden);
assert.ok(env.one('#clear-trace').hidden);
node.key('Enter');
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(3), 'a focused node answers Enter');
env.one('#clear-trace').click();
assert.strictEqual(env.root.getAttribute('data-selected-task'), null);
""")

    def test_the_task_list_opens_details_traces_one_direction_and_escape_clears(self):
        self.scenario(r"""
const env = load();
const head = env.one('#task-' + T(2) + ' .task-head');
head.click();
assert.ok(env.one('#task-' + T(2)).classList.contains('open'));
assert.strictEqual(head.getAttribute('aria-expanded'), 'true');
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(2));
env.one('#task-' + T(2) + ' [data-trace="down"]').click();
assert.deepStrictEqual(ids(env, '.flow-svg .node.down'), [T(3), T(4), T(5)]);
assert.deepStrictEqual(ids(env, '.flow-svg .node.up'), []);
env.one('#task-' + T(2) + ' [data-trace="up"]').click();
assert.deepStrictEqual(ids(env, '.flow-svg .node.up'), [T(1)]);
assert.deepStrictEqual(ids(env, '.flow-svg .node.down'), []);
env.one('#task-' + T(4)).key('Escape');
assert.strictEqual(env.root.getAttribute('data-selected-task'), null);
head.click();
assert.ok(!env.one('#task-' + T(2)).classList.contains('open'));
""")

    def test_anchors_and_the_public_api_select_a_task_and_undo_a_filter_that_hides_it(self):
        self.scenario(r"""
let env = load({ hash: '#task-' + T(4) });
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(4));
assert.ok(env.one('#task-' + T(4)).classList.contains('open'));
env = load();
const complete = env.all('[data-filter]').find((b) => b.getAttribute('data-filter') === 'Complete');
complete.click();
assert.strictEqual(complete.getAttribute('aria-pressed'), 'true');
assert.deepStrictEqual(env.all('.task').filter((c) => !c.hidden).map((c) => c.id), ['task-' + T(1)]);
assert.deepStrictEqual(ids(env, '.flow-svg .node.filtered'), [T(2), T(3), T(4), T(5)]);
assert.ok(env.one('.empty-filter').hidden);
env.location.hash = '#task-' + T(4) + '';
env.window.fire('hashchange');
assert.strictEqual(env.one('[data-filter="all"]').getAttribute('aria-pressed'), 'true');
assert.ok(!env.one('#task-' + T(4)).hidden);
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(4));
env.window.TacklePlanView.select(T(5), 'both');
env.window.TacklePlanView.select(T(5), 'both');
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(5), 'the restore API keeps an existing selection');
env.window.fire('resize');
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(5), 'a resize keeps the selection');
""")

    def test_the_theme_choice_toggles_persists_and_survives_blocked_storage(self):
        self.scenario(r"""
let env = load();
env.one('#theme').click();
assert.strictEqual(env.root.getAttribute('data-theme'), 'dark');
assert.strictEqual(env.store['tackle-plan-view-theme'], 'dark');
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

    def test_diagrams_start_readable_fit_on_request_and_follow_resizes_until_the_reader_zooms(self):
        self.scenario(r"""
const svg0 = load().one('.flow-svg');
const natural = Number(svg0.getAttribute('width'));
assert.ok(natural > 300);
const env = load({ sizes: [['.gscroll', natural / 2]] });
const svg = env.one('.flow-svg');
const level = env.one('#graph .zoom-level');
const scaleOf = () => Number(svg.getAttribute('width')) / natural;
assert.ok(Math.abs(scaleOf() - 0.91) < 0.01, 'a wide picture keeps the graph canvas readable minimum scale: ' + scaleOf());
assert.strictEqual(level.textContent, '91%');
env.one('#graph [data-zoom="fit"]').click();
assert.ok(Math.abs(scaleOf() - (natural / 2 - 2) / natural) < 0.01, 'fit shows the whole width');
env.one('#graph [data-zoom="in"]').click();
const zoomed = scaleOf();
env.one('.gscroll').clientWidth = natural * 3;
env.window.fire('resize');
assert.ok(Math.abs(scaleOf() - zoomed) < 0.001, 'a chosen zoom survives a resize');
const fresh = load({ sizes: [['.gscroll', natural * 3]] });
assert.strictEqual(Number(fresh.one('.flow-svg').getAttribute('width')), natural, 'a roomy panel shows the natural size');
fresh.one('.gscroll').clientWidth = natural * 0.95;
fresh.window.fire('resize');
assert.ok(Math.abs(Number(fresh.one('.flow-svg').getAttribute('width')) / natural - (natural * 0.95 - 2) / natural) < 0.01);
""")

    def test_the_graph_keeps_one_tab_stop_that_arrow_keys_move_and_fit_uses_the_tighter_dimension(self):
        self.scenario(r"""
const env = load();
const nodes = env.all('.flow-svg .node');
const at = (n) => { const box = n.querySelector('.node-box'); return { x: Number(box.getAttribute('x')), y: Number(box.getAttribute('y')) }; };
const stops = () => nodes.filter((n) => n.getAttribute('tabindex') === '0').map((n) => n.getAttribute('data-task'));
const active = () => env.document.activeElement.getAttribute('data-task');
const press = (key) => env.document.activeElement.key(key);
assert.deepStrictEqual(stops(), [T(1)], 'the first task is the only stop');
env.one('.flow-svg .node[data-task="' + T(1) + '"]').focus();
assert.strictEqual(press('ArrowLeft').defaultPrevented, false, 'nothing lies left of the first column');
press('ArrowRight');
assert.strictEqual(active(), T(2));
assert.deepStrictEqual(stops(), [T(2)], 'the stop moves with the focus');
press('End');
assert.strictEqual(active(), nodes[nodes.length - 1].getAttribute('data-task'));
press('Home');
assert.strictEqual(active(), T(1));
const columns = {};
nodes.forEach((n) => { (columns[at(n).x] = columns[at(n).x] || []).push(n); });
const pair = Object.keys(columns).map((x) => columns[x]).filter((col) => col.length > 1)[0].sort((a, b) => at(a).y - at(b).y);
pair[0].focus();
press('ArrowDown');
assert.strictEqual(active(), pair[1].getAttribute('data-task'), 'down reaches the next box of the column');
press('ArrowUp');
assert.strictEqual(active(), pair[0].getAttribute('data-task'));
const natural = Number(load().one('.flow-svg').getAttribute('width'));
const wide = load({ sizes: [['.gscroll', natural * 3]] });
const svg = wide.one('.flow-svg');
const high = Number(svg.getAttribute('height'));
wide.one('.gscroll').clientHeight = high / 2;
wide.one('#graph [data-zoom="fit"]').click();
assert.ok(Math.abs(Number(svg.getAttribute('width')) / natural - (high / 2 - 2) / high) < 0.01, 'fit keeps the whole height in view');
""")

    def test_the_graph_marks_the_critical_path_and_draws_a_large_fan_in_as_one_labelled_connector(self):
        deps = {6: [1, 2, 3, 4, 5], 10: [7, 8, 9]}
        files = fixture()
        files['task-board.md'] = BOARD_HEAD + ''.join('| %s | Step %d | `tasks/%s.md` | %s | Draft | v |\n' % (
            task_id(n), n, task_id(n), ', '.join(task_id(d) for d in deps.get(n, [])) or 'none') for n in range(1, 11))
        files.update({'tasks/%s.md' % task_id(n): '# Task\n\n- **Traces to**: %s\n' % req_id(1) for n in range(1, 11)})
        self.scenario(r"""
const env = load();
assert.deepStrictEqual(ids(env, '.flow-svg .node[data-critical]'), [T(2), T(3), T(4)]);
assert.deepStrictEqual(env.all('.flow-svg .edge[data-critical]').map((e) => e.getAttribute('data-from') + '>' + e.getAttribute('data-to')).sort(),
  [T(2) + '>' + T(3), T(3) + '>' + T(4)]);
""")
        self.scenario(r"""
const env = load();
const into = (n) => env.all('.flow-svg .edge[data-to="' + T(n) + '"]');
assert.strictEqual(into(6).length, 1, 'one connector for the fan-in');
const bundle = into(6)[0];
assert.strictEqual(bundle.getAttribute('data-from'), [1, 2, 3, 4, 5].map(T).join(' '));
assert.strictEqual(bundle.getAttribute('data-count'), '5');
assert.ok(bundle.classList.contains('bundle') && bundle.classList.contains('open') && !bundle.classList.contains('met'));
assert.strictEqual(bundle.getAttribute('data-critical'), 'true', 'the tie goes to the earlier end');
assert.strictEqual((bundle.getAttribute('d').match(/ H/g) || []).length, 5, 'one tick per source');
assert.ok(/^M[\d.]+ [\d.]+ V[\d.]+ M/.test(bundle.getAttribute('d')), 'the path starts with the spine');
const label = env.all('.flow-svg .bundle-label');
assert.deepStrictEqual(label.map((l) => l.textContent), ['5 tasks']);
assert.deepStrictEqual(into(10).map((e) => e.getAttribute('data-from')), [7, 8, 9].map(T));
env.one('.flow-svg .node[data-task="' + T(6) + '"]').click();
assert.ok(bundle.classList.contains('up'), 'tracing a task lights the bundle that feeds it');
""", render(files, 'fan-in'))

    def test_the_client_names_the_snapshot_and_opens_no_transport_even_on_a_loopback_address(self):
        self.scenario(r"""
const file = load({ extra: ['client'] });
assert.ok(/^Snapshot generated: \d{4}-\d{2}-\d{2}/.test(file.one('#plan-freshness').textContent), 'file mode names the snapshot');
const env = load();
const freshness = env.one('#plan-freshness');
const meta = env.document.createElement('meta');
meta.setAttribute('name', 'tackle-live-revision');
meta.setAttribute('content', 'revision-a');
env.document.documentElement.querySelector('head').appendChild(meta);
env.location.protocol = 'http:';
env.location.hostname = '127.0.0.1';
env.location.href = 'http://127.0.0.1:8787/';
let fetches = 0, reloads = 0, polls = 0;
env.location.reload = () => { reloads += 1; };
env.window.fetch = () => { fetches += 1; return Promise.resolve({ ok: true, headers: { get: () => '1' } }); };
env.window.setInterval = () => { polls += 1; };
vm.runInContext(env.scripts.client, env.context);
await settle();
assert.ok(/^Snapshot generated: \d{4}-\d{2}-\d{2}/.test(freshness.textContent), 'a loopback page still names its snapshot');
assert.strictEqual(fetches, 0, 'the client never fetches');
assert.strictEqual(polls, 0, 'the client starts no poll');
assert.strictEqual(reloads, 0, 'the client never reloads');
""")

    def test_a_requirement_selects_and_clears_like_a_task_and_marks_the_tasks_that_cover_it(self):
        self.scenario(r"""
const R = (n) => ['R', String(n).padStart(2, '0')].join('');
const env = load();
const card = env.one('#requirement-' + R(1));
const toggle = card.querySelector('.req-toggle');
toggle.click();
assert.ok(card.classList.contains('selected'));
assert.strictEqual(toggle.getAttribute('aria-pressed'), 'true');
assert.strictEqual(env.root.getAttribute('data-selected-requirement'), R(1));
assert.deepStrictEqual(ids(env, '.flow-svg .node.covering'), [T(1), T(2), T(3), T(4), T(5)]);
assert.deepStrictEqual(env.all('.task.covering').map((c) => c.id).sort(), [1, 2, 3, 4, 5].map((n) => 'task-' + T(n)));
assert.ok(env.one('.flow-svg').classList.contains('tracing'));
assert.ok(!env.one('#clear-trace').hidden);
const inspector = env.one('#flow-inspector .inspector-body');
assert.ok(!inspector.hidden && inspector.textContent.includes(R(1)), 'the inspector names the selected requirement');
toggle.click();
assert.ok(!card.classList.contains('selected'), 'a second selection clears the requirement');
assert.ok(env.one('#flow-inspector .inspector-body').hidden);
assert.strictEqual(toggle.getAttribute('aria-pressed'), 'false');
assert.strictEqual(env.all('.node.covering, .task.covering, .requirement-card.selected').length, 0);
card.querySelector('.req-purpose').click();
assert.ok(card.classList.contains('selected'), 'the card body selects too');
env.one('.flow-svg .node[data-task="' + T(2) + '"]').click();
assert.ok(!card.classList.contains('selected'), 'a task selection replaces the requirement selection');
assert.strictEqual(env.root.getAttribute('data-selected-task'), T(2));
const anchored = load({ hash: '#requirement-' + R(1) });
const linked = anchored.one('#requirement-' + R(1));
assert.ok(linked.classList.contains('selected'), 'an anchor selects the requirement on load');
assert.ok(anchored.one('.technical-fold').hasAttribute('open'), 'the anchor opens the folded part that holds it');
linked.key('Escape');
assert.ok(!linked.classList.contains('selected'));
assert.strictEqual(anchored.location.hash, '', 'clearing the requirement clears its anchor');
assert.ok(!env.one('.technical-fold').hasAttribute('open'), 'the technical part starts folded');
assert.ok(load({ hash: '#technical' }).one('.technical-fold').hasAttribute('open'), 'its own anchor opens it');
""")

    def test_pinch_and_ctrl_wheel_zoom_around_the_pointer_and_the_header_stacks_instead_of_clipping(self):
        self.scenario(r"""
const env = load({ sizes: [['.gscroll', 600]] });
const canvas = env.one('.gscroll');
const svg = env.one('.flow-svg');
const natural = Number(load().one('.flow-svg').getAttribute('width'));
const before = Number(svg.getAttribute('width')) / natural;
canvas.scrollLeft = 120;
canvas.scrollTop = 40;
const px = 300, py = 200;
const anchor = [(canvas.scrollLeft + px) / before, (canvas.scrollTop + py) / before];
const event = canvas.dispatch('wheel', { ctrlKey: true, deltaY: -40, clientX: px, clientY: py });
assert.ok(event.defaultPrevented, 'a pinch never zooms the whole page');
const after = Number(svg.getAttribute('width')) / natural;
assert.ok(after > before * 1.3, 'a pinch out zooms in: ' + before + ' -> ' + after);
assert.ok(Math.abs((canvas.scrollLeft + px) / after - anchor[0]) < 1.5 && Math.abs((canvas.scrollTop + py) / after - anchor[1]) < 1.5,
  'the point under the pointer stays in place');
const plain = canvas.dispatch('wheel', { deltaY: 30, clientX: px, clientY: py });
assert.ok(!plain.defaultPrevented, 'a two-finger scroll stays a native pan');
canvas.dispatch('gesturestart', { scale: 1 });
canvas.dispatch('gesturechange', { scale: 0.5, clientX: px, clientY: py });
assert.ok(Number(svg.getAttribute('width')) / natural < after * 0.6, 'a Safari pinch in zooms out');
const header = env.one('.topbar'), nav = env.one('.nav');
nav.scrollWidth = 900;
nav.clientWidth = 500;
env.window.fire('resize');
assert.ok(header.classList.contains('stacked'), 'an index that does not fit takes its own row');
nav.scrollWidth = 400;
env.window.fire('resize');
assert.ok(!header.classList.contains('stacked'), 'an index that fits stays on one row');
""")


if __name__ == '__main__':
    unittest.main()
