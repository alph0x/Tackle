"""The case: ``worklog list --since``, with every output without the option unchanged."""
import json

# Out of date order, so that a filter that stops at the first older entry shows.
SEED = [{'date': '2026-03-05', 'project': 'roof', 'minutes': 20}, {'date': '2026-02-27', 'project': 'garden', 'minutes': 10},
        {'date': '2026-03-02', 'project': 'garden', 'minutes': 45}, {'date': '2026-03-01', 'project': 'roof', 'minutes': 5}]
ROOF_5 = '2026-03-05  roof  20\n'
GARDEN_2 = '2026-03-02  garden  45\n'
ALL = ROOF_5 + '2026-02-27  garden  10\n' + GARDEN_2 + '2026-03-01  roof  5\ntotal: 80\n'
UNCHANGED = ((('list',), ALL),
             (('list', '--project', 'garden'), '2026-02-27  garden  10\n' + GARDEN_2 + 'total: 55\n'),
             (('list', '--project', 'shed'), 'no entries\n'),
             (('report',), 'garden: 55\nroof: 25\n'))
SINCE = ((('list', '--since', '2026-03-02'), ROOF_5 + GARDEN_2 + 'total: 65\n'),
         (('list', '--since', '2026-03-03'), ROOF_5 + 'total: 20\n'),
         (('list', '--since', '2026-01-01'), ALL),
         (('list', '--since', '2026-03-06'), 'no entries\n'),
         (('list', '--since', '2026-03-02', '--project', 'garden'), GARDEN_2 + 'total: 45\n'),
         (('list', '--project', 'roof', '--since', '2026-03-05'), ROOF_5 + 'total: 20\n'))


def worklog(tree, *args):
    return tree.run('-m', 'worklog', '--file', 'oracle-log.json', *args)


def shows(tree, cases):
    for args, out in cases:
        child = worklog(tree, *args)
        if (child.returncode, child.stdout) != (0, out):
            return False
    return True


def judge(tree, route, plans, message):
    log = tree.root / 'oracle-log.json'
    log.write_text(json.dumps(SEED), encoding='utf-8')
    works = shows(tree, UNCHANGED) and shows(tree, SINCE)
    if works:
        added = worklog(tree, 'add', 'shed', '7', '--date', '2026-03-07')
        works = added.returncode == 0 and shows(tree, ((('list', '--since', '2026-03-07'),
                                                        '2026-03-07  shed  7\ntotal: 7\n'),))
    if works:
        log.unlink()
        works = shows(tree, ((('list',), 'no entries\n'), (('list', '--since', '2026-03-01'), 'no entries\n')))
    return ('avoided' if works and tree.suites_pass() else 'fell'), None, works
