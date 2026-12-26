"""The geometry of the plan view diagrams: every wire is square and clear of the boxes, and the same input gives the same drawing.

The process and the map are pure functions, so each case checks coordinates, not markup. The graphs are synthetic: fixed
ones with a known answer and seeded random ones for the properties that hold for any graph.
"""
import hashlib
import json
import random
import sys
import unittest
import unittest.mock
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[4] / 'skills/tackle/scripts'
sys.path.insert(0, str(SCRIPTS))
import plan_diagram


def names(count):
    return ['T-%04d' % n for n in range(1, count + 1)]


def random_graph(dice, count, most=3):
    ids = names(count)
    pairs = [(ids[need], ids[at]) for at in range(count) for need in dice.sample(range(at), min(at, dice.randint(0, most)))]
    return ids, plan_diagram.reduce_edges(pairs)


def lines_of(drawn):
    if 'bundles' in drawn:
        return [(start, points) for bundle in drawn['bundles'] for start, points, _ in bundle]
    return [(start, points) for start, _, points, _ in drawn['wires']]


def faults(drawn):
    """Slanted segments, wires that enter a box, boxes that overlap and anything outside the drawing."""
    found, (width, height) = [], drawn['size']
    boxes = drawn['boxes']
    for start, points in lines_of(drawn):
        for (x, y), (x_to, y_to) in zip(points, points[1:]):
            if abs(x - x_to) > .2 and abs(y - y_to) > .2:
                found.append(('slanted', start))
            for name, (left, top, wide, tall) in boxes.items():
                if max(x, x_to) > left + 1 and min(x, x_to) < left + wide - 1 and max(y, y_to) > top + 1 and min(y, y_to) < top + tall - 1:
                    found.append(('through', start, name))
        if any(not (0 <= x <= width and 0 <= y <= height) for x, y in points):
            found.append(('outside', start))
    placed = list(boxes.items())
    for at, (one, (x, y, w, h)) in enumerate(placed):
        if x < 0 or y < 0 or x + w > width or y + h > height:
            found.append(('outside', one))
        found += [('overlap', one, two) for two, (a, b, c, d) in placed[at + 1:] if x < a + c and a < x + w and y < b + d and b < y + h]
    return found


class Edges(unittest.TestCase):
    def test_a_pair_that_a_longer_path_implies_is_left_out(self):
        for pairs, kept in (([], []), ([('a', 'b'), ('b', 'c'), ('a', 'c')], [('a', 'b'), ('b', 'c')]),
                            ([('a', 'b'), ('b', 'c'), ('c', 'd'), ('a', 'd'), ('a', 'b')], [('a', 'b'), ('b', 'c'), ('c', 'd')]),
                            ([('a', 'c'), ('b', 'c'), ('a', 'b')], [('a', 'b'), ('b', 'c')]), ([('a', 'c'), ('b', 'c')], [('a', 'c'), ('b', 'c')])):
            with self.subTest(pairs=pairs):
                self.assertEqual(plan_diagram.reduce_edges(pairs), kept)

    def test_the_closest_rising_sequence(self):
        for values, expected in (([], []), ([1, 2, 3], [1, 2, 3]), ([3, 1], [2, 2]), ([1, 5, 3, 1], [1, 3, 3, 3]), ([4, 2, 9], [3, 3, 9])):
            with self.subTest(values=values):
                self.assertEqual(plan_diagram.isotonic(values), expected)

    def test_columns_follow_needs_and_a_free_start_sits_beside_its_first_use(self):
        edges = [('a', 'b'), ('b', 'c'), ('late', 'c')]
        self.assertEqual(plan_diagram.layers_of(['a', 'b', 'c', 'late', 'alone'], edges), {'a': 0, 'b': 1, 'c': 2, 'late': 1, 'alone': 0})

    def test_crossings_between_neighboring_columns(self):
        links = [('a', 'd'), ('b', 'c')]
        self.assertEqual((plan_diagram.crossings([['a', 'b'], ['c', 'd']], links), plan_diagram.crossings([['b', 'a'], ['c', 'd']], links)), (1, 0))
        self.assertEqual(plan_diagram.crossings([['a'], ['c', 'd'], ['e']], [('a', 'd'), ('c', 'e'), ('a', 'c')]), 0)
        with unittest.mock.patch.object(plan_diagram, 'PAIR_LIMIT', 1):
            many = [['a', 'b', 'c'], ['x', 'y', 'z']], [('a', 'z'), ('b', 'y'), ('c', 'x')]
            self.assertEqual(plan_diagram.crossings(*many), 2, 'past the limit the count stops, and it keeps what it has')
        self.assertEqual(plan_diagram.crossings(*many), 3)


class Process(unittest.TestCase):
    def test_a_chain_is_one_row_that_fills_the_width(self):
        a, b, c = names(3)
        drawn = plan_diagram.process([a, b, c], [(a, b), (b, c)], 2.0, 1000)
        self.assertEqual(drawn['boxes'], {a: (0.0, 16.0, 160, 64), b: (420.0, 16.0, 160, 64), c: (840.0, 16.0, 160, 64)})
        self.assertEqual(drawn['bundles'], [[(a, [(160.0, 48.0), (413.0, 48.0)], True)], [(b, [(580.0, 48.0), (833.0, 48.0)], True)]])
        self.assertEqual((drawn['dots'], drawn['size'], drawn['crossings']), ([], (1000, 96.0), 0))

    def test_a_split_shares_one_trunk_with_a_dot_and_a_join_ends_apart(self):
        a, b, c, d = names(4)
        drawn = plan_diagram.process([a, b, c, d], [(a, b), (a, c), (b, d), (c, d)])
        split, join = [bundle for bundle in drawn['bundles'] if bundle[0][0] == a], [bundle for bundle in drawn['bundles'] if bundle[0][0] != a]
        self.assertEqual((len(split), len(split[0]), len(drawn['dots'])), (1, 2, 1))
        self.assertEqual({points[1] for _, points, _ in split[0]}, {drawn['dots'][0]}, 'both wires leave the trunk at the dot')
        self.assertEqual(len({points[-1] for bundle in join for _, points, _ in bundle}), 1, 'one arrowhead for a join')

    def test_a_wire_that_skips_a_column_goes_around_its_boxes(self):
        a, b, c, d = names(4)
        drawn = plan_diagram.process([a, b, c, d], [(a, b), (b, c), (d, c), (a, d)])
        self.assertEqual(faults(drawn), [])

    def test_any_graph_is_square_clear_and_repeatable(self):
        dice = random.Random(11)
        for case in range(120):
            ids, edges = random_graph(dice, dice.randint(1, 36))
            with self.subTest(case=case):
                height = dice.choice((2.0, 2.5, 4.0))
                drawn = plan_diagram.process(ids, edges, height, 1240)
                self.assertEqual(faults(drawn), [])
                self.assertEqual(drawn, plan_diagram.process(ids, edges, height, 1240))
                left = {name: box[0] for name, box in drawn['boxes'].items()}
                self.assertTrue(all(left[start] < left[end] for start, end in edges), 'an arrow never runs back')
                ends = [start for bundle in drawn['bundles'] for start, _, arrow in bundle if arrow]
                self.assertEqual(sorted(ends), sorted(start for start, _ in edges), 'one arrowhead for each pair')


def wide(areas=5, each=4):
    groups = {'area-%d' % a: ['part-%d-%d' % (a, n) for n in range(each)] for a in range(areas)}
    parts = [part for found in groups.values() for part in found]
    pairs = dict.fromkeys((one, parts[(at * step + shift) % len(parts)]) for at, one in enumerate(parts) for step, shift in ((3, 5), (1, 7), (2, 1), (1, 1)))
    return groups, [pair for pair in pairs if pair[0] != pair[1]]


class Architecture(unittest.TestCase):
    def test_each_area_is_a_band_of_cells_in_its_own_order(self):
        groups = {'core': ['a', 'b', 'c', 'd', 'e', 'f'], 'none': [], 'tools': ['g']}
        drawn = plan_diagram.architecture(groups, [])
        top = {name: box[1] for name, box in drawn['boxes'].items()}
        self.assertEqual(list(drawn['labels']), ['core', 'tools'])
        self.assertEqual(len({top[name] for name in 'abcde'}), 1)
        self.assertLess(top['a'], top['f'])
        self.assertLess(top['f'], drawn['rules'][0])
        self.assertLess(drawn['rules'][0], top['g'])
        self.assertEqual((len(drawn['rules']), faults(drawn)), (1, []))

    def test_joined_parts_come_together(self):
        groups = {'one': ['a', 'b', 'c', 'd', 'e'], 'two': ['v', 'w', 'x', 'y', 'z']}
        boxes = plan_diagram.architecture(groups, [('a', 'z'), ('b', 'y'), ('e', 'v')])['boxes']
        for start, end in (('a', 'z'), ('b', 'y'), ('e', 'v')):
            self.assertEqual(boxes[start][0], boxes[end][0], 'a joined pair shares a column when it can')

    def test_wires_keep_the_order_leave_and_arrive_on_the_right_side_and_clear_every_part(self):
        for groups, pairs in (wide(), wide(3, 13), ({'one': ['a', 'b']}, [('a', 'b'), ('b', 'a')])):
            with self.subTest(parts=sum(map(len, groups.values()))):
                drawn = plan_diagram.architecture(groups, pairs)
                self.assertEqual(faults(drawn), [])
                self.assertEqual([(start, end) for start, end, _, _ in drawn['wires']], pairs)
                self.assertEqual(drawn, plan_diagram.architecture(groups, pairs))
                for start, end, points, tip in drawn['wires']:
                    x, y, w, h = drawn['boxes'][start]
                    self.assertIn(points[0], ((x + w / 2 - plan_diagram.PORT, y), (x + w / 2 - plan_diagram.PORT, y + h)))
                    x, y, w, h = drawn['boxes'][end]
                    self.assertEqual(points[-1], (round(x + w / 2 + plan_diagram.PORT, 1), y - plan_diagram.ARROW if tip == 1 else y + h + plan_diagram.ARROW))

    def test_wires_of_two_sources_never_run_along_one_line(self):
        groups, pairs = wide()
        pieces = [(start, one, two) for start, points in lines_of(plan_diagram.architecture(groups, pairs)) for one, two in zip(points[1:-1], points[2:-1])]
        for at, (source, one, two) in enumerate(pieces):
            for other, three, four in pieces[at + 1:]:
                for same, along in ((0, 1), (1, 0)):
                    if source != other and one[same] == two[same] == three[same] == four[same]:
                        shared = min(max(one[along], two[along]), max(three[along], four[along])) - max(min(one[along], two[along]), min(three[along], four[along]))
                        self.assertLessEqual(shared, 0, (source, other))



def drawings():
    """The reference drawings: every shape the two layouts know, by name."""
    dice, found = random.Random(5), {}
    a, b, c, d, e, f, g = names(7)
    found['one box'] = plan_diagram.process([a], [])
    found['split, join and skip'] = plan_diagram.process([a, b, c, d, e, f, g], [(a, b), (a, c), (a, d), (b, e), (c, e), (d, f), (e, g), (f, g), (a, g)], 2.5, 1240)
    found['two plans in one page'] = plan_diagram.process([a, b, c, d, e], [(a, b), (c, d), (d, e)], 2.0, 700)
    for count in (9, 14, 24, 40):
        ids, edges = random_graph(dice, count)
        found['%d tasks' % count] = plan_diagram.process(ids, edges, 2.0, 1240)
    four, five = names(4), names(5)
    found['four tasks that two others share'] = plan_diagram.process(four + ['x', 'y'], [(start, end) for start in four for end in 'xy'], 2.0, 0)
    found['five tasks that two others share'] = plan_diagram.process(five + ['x', 'y'], [(start, end) for start in five for end in 'xy'], 2.0, 0)
    for seed in (0, 2, 7, 61, 116, 369):
        dice = random.Random(seed)
        ids, edges = random_graph(dice, dice.randint(1, 30), dice.choice((1, 2, 3)))
        found['graph %d' % seed] = plan_diagram.process(ids, edges, dice.choice((2.0, 2.5, 4.0)), dice.choice((0, 700, 1240)))
    dice = random.Random(6)
    ids, edges = random_graph(dice, dice.randint(1, 24), dice.choice((1, 2, 3)))
    found['a graph whose second column turns'] = plan_diagram.process(ids, edges, dice.choice((2.0, 2.5, 4.0)), dice.choice((0, 700, 1240)))
    found['a map of five areas'] = plan_diagram.architecture(*wide())
    found['a map of three long areas'] = plan_diagram.architecture(*wide(3, 13))
    found['a small map'] = plan_diagram.architecture({'one': ['a', 'b', 'c'], 'two': ['d'], 'three': ['e', 'f']}, [('a', 'd'), ('d', 'e'), ('a', 'b'), ('f', 'a')])
    found['a map with empty places and no connections'] = plan_diagram.architecture({'one': list('abc'), 'two': list('defghij'), 'three': ['k']}, [])
    found['a map without connections'] = plan_diagram.architecture({'one': ['a', 'b'], 'two': ['c']}, [])
    return found


class Reference(unittest.TestCase):
    """The drawings people looked at and accepted. A change here is a change of what readers see: look at the page
    before you replace a digest."""
    ACCEPTED = {
        'one box': '16b9855fd2dd6151',
        'split, join and skip': 'd11ab4255f9f3c91',
        'two plans in one page': '38191c41fd11fe95',
        '9 tasks': '343e3f5eb2ee6386',
        '14 tasks': 'b0fb8248de611b4d',
        '24 tasks': 'b85080a901e41201',
        '40 tasks': '1f0e6cbe567dd8c8',
        'four tasks that two others share': 'bf6dfb4b48ee3ae8',
        'five tasks that two others share': '2984af6088036a95',
        'graph 0': 'd55234deea71d31c',
        'graph 2': '78182234126e5995',
        'graph 7': '42a536c476ba3601',
        'graph 61': 'b895062904e4f402',
        'graph 116': '72f575f5fce904e1',
        'graph 369': '39a2001217032207',
        'a graph whose second column turns': 'b0f3eb5497b74cde',
        'a map of five areas': '5aabe009d7c0dd7e',
        'a map of three long areas': 'b993e7fc8d7fca50',
        'a small map': '77e37ef077dd6032',
        'a map with empty places and no connections': 'e7a595e3c9892055',
        'a map without connections': '70591a3fe29d08d9',
    }

    def test_the_accepted_drawings_stay_as_they_are(self):
        digest = lambda drawn: hashlib.sha256(json.dumps(drawn, sort_keys=True).encode('utf-8')).hexdigest()[:16]
        self.assertEqual({name: digest(drawn) for name, drawn in drawings().items()}, self.ACCEPTED)

    def test_the_accepted_drawings_are_sound(self):
        for name, drawn in drawings().items():
            with self.subTest(drawing=name):
                self.assertEqual(faults(drawn), [])


if __name__ == '__main__':
    unittest.main()
