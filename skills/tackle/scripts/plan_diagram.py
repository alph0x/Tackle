"""Geometry of the two plan view diagrams: the process of a plan and the map of its architecture.

Pure functions over ids and pairs, in pixels, with no text, markup or file access. The same input gives the same
drawing: every order starts from the input order and the only random search has a fixed seed.
"""
import collections
import functools
import itertools
import math
import random

UNIT = 32
NODE_W = 160
ARROW = 7
SWEEPS = 24
PAIR_LIMIT = 40000


def reduce_edges(edges):
    """The pairs that no longer path already implies, sorted. The graph has no cycle."""
    after = collections.defaultdict(set)
    for start, end in edges:
        after[start].add(end)

    @functools.lru_cache(None)
    def reach(node):
        found = set(after.get(node, ()))
        for step in after.get(node, ()):
            found |= reach(step)
        return frozenset(found)

    return [(start, end) for start, end in sorted(set(edges))
            if not any(end in reach(step) for step in after[start] if step != end)]


def isotonic(values):
    """The non-decreasing sequence closest to values in squared distance."""
    blocks = []
    for value in values:
        blocks.append([value, 1])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            mean, size = blocks.pop()
            blocks[-1] = [(blocks[-1][0] * blocks[-1][1] + mean * size) / (blocks[-1][1] + size), blocks[-1][1] + size]
    return [mean for mean, size in blocks for _ in range(size)]


def layers_of(ids, edges):
    """The column of each node: one after its last need, and a node without needs right before its first use."""
    needs, uses = collections.defaultdict(list), collections.defaultdict(list)
    for start, end in edges:
        needs[end].append(start)
        uses[start].append(end)
    column = functools.lru_cache(None)(lambda node: max([column(need) + 1 for need in needs[node]] or [0]))
    found = {node: column(node) for node in ids}
    for node in ids:
        if not needs[node] and uses[node]:
            found[node] = min(found[use] for use in uses[node]) - 1
    return found


def crossings(order, links):
    """How many links cross between neighboring columns. Past PAIR_LIMIT pairs the count stops early."""
    total = spent = 0
    for left, right in zip(order, order[1:]):
        at, to = {node: k for k, node in enumerate(left)}, {node: k for k, node in enumerate(right)}
        pairs = [(at[start], to[end]) for start, end in links if start in at]
        for one, two in itertools.combinations(pairs, 2):
            total += (one[0] - two[0]) * (one[1] - two[1]) < 0
            spent += 1
            if spent > PAIR_LIMIT:
                return total
    return total


def process(nodes, edges, height=2.0, least=0):
    """The process of a plan as columns of equal boxes and square wires.

    `nodes` lists the ids in reading order, `edges` holds (needed, needing) pairs without cycles, `height` is the box
    height in units and `least` the least width in pixels. A wire that skips a column bends through a point of it.
    Returns boxes {id: (x, y, w, h)}, bundles [[(start, points, has_arrow)]], dots [(x, y)], the size and the crossings.
    The wires of one bundle share a trunk, so a painter draws the halos of a bundle before its lines."""
    wide, gap = NODE_W / UNIT, 1.0
    layer = layers_of(nodes, edges)
    count = max(layer.values()) + 1
    place, links, origin = dict(layer), [], {}
    for start, end in edges:
        last = start
        for column in range(layer[start] + 1, layer[end]):
            bend = (start, column)
            place[bend] = column
            if (last, bend) not in links:
                links.append((last, bend))
            last = bend
        if (last, end) not in links:
            links.append((last, end))
    for node in place:
        origin[node] = node[0] if isinstance(node, tuple) else node
    real = lambda node: not isinstance(node, tuple)
    tall = lambda node: height if real(node) else .5
    apart = lambda one, two: (tall(one) + tall(two)) / 2 + (gap if real(one) and real(two) else .5)
    before, after = collections.defaultdict(list), collections.defaultdict(list)
    for start, end in links:
        before[end].append(start)
        after[start].append(end)
    order = [[node for node in place if place[node] == column] for column in range(count)]
    best = crossings(order, links), [list(column) for column in order]
    for sweep in range(SWEEPS):
        near, ahead = (before, True) if sweep % 2 == 0 else (after, False)
        for column in range(1, count) if ahead else reversed(range(count - 1)):
            known = {node: k for k, node in enumerate(order[column - 1 if ahead else column + 1])}
            now = {node: k for k, node in enumerate(order[column])}
            order[column].sort(key=lambda node: sum(known[n] for n in near[node]) / len(near[node]) if near[node] else now[node])
        found = crossings(order, links)
        if found < best[0]:
            best = found, [list(column) for column in order]
    crossed, order = best
    y = _rows(order, before, after, apart, tall)
    x, trunks = [0.0], []
    for column in range(count - 1):
        group = collections.OrderedDict()
        for start, end in links:
            if place[start] == column:
                fans = len(after[start]) > 1 or len(before[end]) == 1
                key = (fans, start if fans else end)
                group.setdefault(key, []).append((start, end))
        trunks.append(group)
        bent = sum(any(y[start] != y[end] for start, end in pairs) for pairs in group.values())
        x.append(x[-1] + wide + max(1.25, (bent + 1) * .5))
    room = max(0, least / UNIT - x[-1] - wide)
    if count > 1:
        x = [at + room / (count - 1) * k for k, at in enumerate(x)]
    ports = _ports(trunks, y, real)
    bundles, dots = [], []
    for column, group in enumerate(trunks):
        left, span = x[column] + wide, x[column + 1] - x[column] - wide
        moves = {key: sum(abs(y[start] - ports[key, end]) for start, end in pairs) for key, pairs in group.items()}
        bent = sorted((key for key in group if moves[key]), key=lambda key: -sum(y[start] for start, _ in group[key]) / len(group[key]))
        for key in group:
            bundles.append([])
            turn = left + span * (bent.index(key) + 1) / (len(bent) + 1) if key in bent else None
            for start, end in group[key]:
                out, into = y[start], ports[key, end]
                points = [(left, out)] + ([] if out == into else [(turn, out), (turn, into)])
                points.append((x[column + 1] - (ARROW / UNIT if real(end) else 0), into))
                if not real(end):
                    points.append((x[column + 1] + wide, into))
                bundles[-1].append((origin[start], [_px(point) for point in points], real(end)))
            if turn is not None and key[0] and len(group[key]) > 1:
                dots.append(_px((turn, y[key[1]])))
    boxes = {node: _px((x[layer[node]], y[node] - height / 2)) + (NODE_W, round(height * UNIT)) for node in nodes}
    size = max(least, round((x[-1] + wide) * UNIT)), max((y[node] + tall(node) / 2) * UNIT for node in y) + UNIT // 2
    return dict(boxes=boxes, bundles=bundles, dots=dots, size=size, crossings=crossed)


def _px(point):
    return tuple(round(value * UNIT, 1) for value in point)


def _rows(order, before, after, apart, tall):
    """The center row of each node: near its neighbors, in the column's order and never closer than apart allows."""
    y = {}
    for column in order:
        at = 0
        for k, node in enumerate(column):
            at += apart(column[k - 1], node) if k else 0
            y[node] = at
    most = max(y[column[-1]] for column in order)
    for column in order:
        shift = (most - y[column[-1]]) / 2
        for node in column:
            y[node] += shift
    for sweep in range(SWEEPS + 16):
        near, columns = (before, order[1:]) if sweep % 2 == 0 else (after, order[-2::-1])
        for column in columns:
            wanted = [sum(y[n] for n in near[node]) / len(near[node]) if near[node] else y[node] for node in column]
            offset = list(itertools.accumulate((apart(one, two) for one, two in zip(column, column[1:])), initial=0))
            for node, base, extra in zip(column, isotonic([want - extra for want, extra in zip(wanted, offset)]), offset):
                y[node] = base + extra
    top = min(at - tall(node) / 2 for node, at in y.items())
    for column in order:
        for k, node in enumerate(column):
            at = round((y[node] - top) * 2) / 2 + .5
            y[node] = max(at, math.ceil((y[column[k - 1]] + apart(column[k - 1], node)) * 2) / 2) if k else at
    return y


def _ports(trunks, y, real):
    """The row where each bundle enters a node: spread around its center in the order of the bundles' sources."""
    entries, ports = collections.defaultdict(list), {}
    for group in trunks:
        for key, pairs in group.items():
            for end in dict.fromkeys(end for _, end in pairs):
                entries[end].append((sum(y[start] for start, _ in pairs) / len(pairs), key))
    for end, found in entries.items():
        found.sort(key=lambda entry: entry[0])
        step = .5 if len(found) < 4 else 1.5 / len(found)
        for k, (_, key) in enumerate(found):
            ports[key, end] = y[end] + ((k - (len(found) - 1) / 2) * step if real(end) else 0)
    return ports


MAP_W, MAP_H, MAP_LABEL, MAP_COLUMNS = 158, 62, 140, 5
LANE = 7
CLEAR = 6  # what a wire keeps free on each side of its run, so two runs on one line never touch
PORT = 13
SEARCH_STEPS = 60000


def architecture(groups, relations, columns=MAP_COLUMNS):
    """The map of a project: one band of cells for each area and square wires in the gutters between them.

    `groups` maps each area to its component ids and `relations` lists (from, to) pairs. A component keeps its cell in
    every picture of the same map, so a picture without the new ones differs only by what is missing.
    Returns boxes {id: (x, y, w, h)}, wires [(from, to, points, tip)] in the order of relations, where tip is 1 for an
    arrow that points down and -1 for one that points up, labels {area: y}, rules [y] and the size."""
    cell, rows, bands = _cells(groups, relations, columns)
    routes, uprights, gutters = [], collections.defaultdict(dict), range(columns + 1)
    for start, end in relations:
        (row, col), (row_to, col_to) = cell[start], cell[end]
        out, into, down = (row, row_to + 1, False) if row_to < row else (row + 1, max(row + 1, row_to), True)
        gutter = None
        if out != into:
            gutter = min(gutters, key=lambda k: abs(k - col - .5) + abs(k - col_to - .5) + (.3 if k in (0, columns) else 0))
            low, high = sorted((out, into))
            known = uprights[gutter].get(start, (low, high))
            uprights[gutter][start] = min(known[0], low), max(known[1], high)
        routes.append((start, end, out, into, gutter, down, row_to <= row))
    lanes = {gutter: _lanes(spans) for gutter, spans in uprights.items()}
    left, gutter_at, at = [], {}, MAP_LABEL
    for gutter in gutters:
        used = len(set(lanes.get(gutter, {}).values()))
        width = max(20, 2 * LANE + LANE * used)
        gutter_at[gutter] = at + (width - LANE * max(used - 1, 0)) / 2
        at += width
        if gutter < columns:
            left.append(at)
            at += MAP_W
    size_w = at + 6
    middle = lambda ident: left[cell[ident][1]] + MAP_W / 2
    upright = lambda gutter, ident: gutter_at[gutter] + LANE * lanes[gutter][ident]
    levels = collections.defaultdict(dict)
    for start, end, out, into, gutter, _, _ in routes:
        for level, stops in ((out, (middle(start) - PORT, middle(end) + PORT if gutter is None else upright(gutter, start))),
                             (into, (middle(end) + PORT, middle(start) - PORT if gutter is None else upright(gutter, start)))):
            low, high = levels[level].get(start, (math.inf, -math.inf))
            levels[level][start] = min(low, *stops), max(high, *stops)
    shelves = {level: _lanes({key: (low - CLEAR, high + CLEAR) for key, (low, high) in spans.items()}) for level, spans in levels.items()}
    top, level_at, rules, at = [], {}, [], 6
    starts = {first for first in bands.values()} - {0}
    for level in range(rows + 1):
        used = len(set(shelves.get(level, {}).values()))
        depth = max(24, 22 + LANE * used)
        level_at[level] = at + (depth - LANE * max(used - 1, 0)) / 2 - 1
        at += depth
        if level in starts:
            rules.append(at - 4)
            at += 8
        if level < rows:
            top.append(at)
            at += MAP_H
    shelf = lambda level, ident: level_at[level] + LANE * shelves[level][ident]
    wires = []
    for start, end, out, into, gutter, down, up in routes:
        x, x_to = middle(start) - PORT, middle(end) + PORT
        points = [(x, top[cell[start][0]] + (MAP_H if down else 0)), (x, shelf(out, start))]
        if gutter is not None:
            points += [(upright(gutter, start), shelf(out, start)), (upright(gutter, start), shelf(into, start))]
        points += [(x_to, shelf(into, start)), (x_to, top[cell[end][0]] + (MAP_H + ARROW if up else -ARROW))]
        wires.append((start, end, points, -1 if up else 1))
    boxes = {ident: (left[col], top[row], MAP_W, MAP_H) for ident, (row, col) in cell.items()}
    return dict(boxes=boxes, wires=wires, labels={area: top[first] + 18 for area, first in bands.items()}, rules=rules, size=(size_w, at))


def _cells(groups, relations, columns):
    """A cell for each component: areas are stacked and a seeded search inside each one shortens the wires."""
    cell, slots, kept, bands, row = {}, {}, {}, {}, 0
    for area, ids in groups.items():
        if not ids:
            continue
        bands[area], deep = row, math.ceil(len(ids) / columns)
        slots[area] = [(row + r, c) for r in range(deep) for c in range(columns)]
        kept[area] = list(ids) + [None] * (len(slots[area]) - len(ids))
        cell.update((ident, slot) for ident, slot in zip(ids, slots[area]))
        row += deep
    near = collections.defaultdict(list)
    for start, end in relations:
        near[start].append(end)
        near[end].append(start)

    def length(ids):
        # whole tenths: the sum of floats differs between Python versions
        return sum(abs(cell[one][0] - cell[two][0]) * 15 + abs(cell[one][1] - cell[two][1]) * 10 + (8 if cell[one][0] == cell[two][0] else 0)
                   for one in ids if one for two in near[one])

    dice, heat, areas = random.Random(7), 40.0, list(kept)

    def swap(area, one, two):
        ids = kept[area]
        ids[one], ids[two] = ids[two], ids[one]
        for at in (one, two):
            if ids[at]:
                cell[ids[at]] = slots[area][at]

    for _ in range(SEARCH_STEPS if relations else 0):
        area = dice.choice(areas)
        one, two = dice.sample(range(len(kept[area])), 2)
        pair = kept[area][one], kept[area][two]
        if pair == (None, None):
            continue
        old = length(pair)
        swap(area, one, two)
        gain = old - length(pair)
        if gain < 0 and dice.random() > math.exp(gain / heat):
            swap(area, one, two)
        heat = max(.5, heat * .9998)
    return cell, row, bands


def _lanes(spans):
    """A lane number for each span: the wires of one source share a lane, and two that overlap never do."""
    ends, found = [], {}
    for key, (low, high) in sorted(spans.items(), key=lambda item: (item[1], str(item[0]))):
        lane = next((k for k, end in enumerate(ends) if end < low), len(ends))
        ends[lane:lane + 1] = [high]
        found[key] = lane
    return found
