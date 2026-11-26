"""Answer which tasks to re-verify when a file or an artifact changes, read-only.

Usage: python3 -I <skill>/scripts/change_impact.py --workspace DIR (--path FILE | --artifact NAME)

DIR is a workspace folder <repository>/docs/plans/<name>. The answer lists, per task of the board, the documented
relation to the change, the state (repeat, unchanged or por revisar), the check to repeat and the cited source. It
reads the board, the briefs the board names, the briefs of declared siblings and the bytes of FILE. It writes
nothing, starts no process and never opens a report, a history file or a record folder. The two readers it
imports, plan_view.py and decompose_check.py, are loaded by file path from this folder.
"""
import hashlib
import importlib.util
import os
import re
import stat
import sys
from pathlib import Path

USAGE = 'usage: change_impact.py --workspace DIR (--path FILE | --artifact NAME)'
RESERVED = re.compile(r'(?:eval/scenarios/[^/]+/variants/h[^/]*|docs/plans/[^/]+/heldout)(?:/|$)', re.IGNORECASE)
RESERVED_ANYWHERE = re.compile('(?:^|/)' + RESERVED.pattern, re.IGNORECASE)
FIELD = re.compile(r'\s*(?:-\s*)?\*\*([^*:]+)(?:\*\*\s*:|:\*\*)\s*(.*?)\s*')
LEDGER = re.compile(r'\s*[-*+]\s+\*\*(Consumes|Produces)\*\*:\s*(.*?)\s*')
ITEM = re.compile(r'\s+[-*+]\s+`([^`]+)`\s*(.*)')
CITE = re.compile(r'exists\s+`([A-Za-z0-9_/.-]+\.[a-z]+)(?:@([^ `@]+))?:([0-9]+)(?:-[0-9]+)? — "([^"]+)"`')
FROM = re.compile(r'from\s+(T-[0-9]+)(?:\s+\[([a-z0-9.-]+)\])?')
DIGEST = re.compile(r'`([^`]+)`\s+sha256\s+`([0-9a-f]{64})`')
SCHEMA = re.compile(r'^Schema: tackle-workspace/5[ \t]*$', re.M)
TOKEN = r'(?<![\w./-])%s(?![\w/-])(?!\.\w)'
OPEN = ('repeat', 'por revisar')
PV = None
DC = None


class Refusal(Exception):
    pass


def load(name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def parse(argv):
    values, index = {}, 0
    while index < len(argv):
        name = argv[index]
        if name not in ('--workspace', '--path', '--artifact'):
            raise Refusal('unknown argument ' + name)
        if name in values:
            raise Refusal('repeated option ' + name)
        if index + 1 >= len(argv) or not argv[index + 1]:
            raise Refusal('missing value for ' + name)
        values[name] = argv[index + 1]
        index += 2
    if '--workspace' not in values:
        raise Refusal('--workspace is required')
    if ('--path' in values) == ('--artifact' in values):
        raise Refusal('give exactly one of --path and --artifact')
    return values


def clean(raw, root):
    """The repository-relative POSIX form of a path, refused when it is unsafe or reserved; nothing is opened."""
    text = raw
    if text.startswith('/'):
        base = str(root) + '/'
        if not (text + '/').startswith(base):
            raise Refusal('path is outside the repository')
        text = text[len(base):]
    parts = [part for part in text.split('/') if part not in ('', '.')]
    if '..' in parts:
        raise Refusal('path has a .. segment')
    if not parts:
        raise Refusal('path names no file')
    relative = '/'.join(parts)
    if RESERVED.match(relative):
        raise Refusal('path is reserved')
    return relative


def read_bytes(root, relative):
    """The bytes of a regular file under the repository, or None when it is absent."""
    path = os.path.join(root, relative)
    try:
        mode = os.lstat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISLNK(mode):
        raise Refusal('path is a symbolic link')
    if stat.S_ISDIR(mode):
        raise Refusal('path is a directory')
    if not stat.S_ISREG(mode):
        raise Refusal('path is not a regular file')
    top = os.path.realpath(root) + os.sep
    real = os.path.realpath(path)
    if not real.startswith(top):
        raise Refusal('path leaves the repository')
    if RESERVED.match(real[len(top):]):
        raise Refusal('path is reserved')
    with open(path, 'rb') as handle:
        return handle.read()


def short(data):
    return 'absent' if data is None else 'sha256:' + hashlib.sha256(data).hexdigest()[:12]


def ground(data, number, fragment):
    """The two phases of the freshness check on one cited line: grounded, drifted:<line>, stale or ambiguous."""
    if data is None:
        return 'stale'
    lines = data.decode('utf-8', 'replace').split('\n')
    if 0 < number <= len(lines) and fragment in lines[number - 1]:
        return 'grounded'
    held = [n for n, text in enumerate(lines, 1) if fragment in text]
    if not held:
        return 'stale'
    return 'ambiguous' if len(held) > 1 else 'drifted:%d' % held[0]


def matches(path, entry):
    base = (entry[2:] if entry.startswith('./') else entry).rstrip('/')
    return bool(base) and (path == base or path.startswith(base + '/'))


def quoted(text):
    return '"%s"' % text.replace('"', "'")


def quote(value):
    return quoted(value) if re.search(r'[\s"]', value) else value


def facts(text):
    """The fields, ledger items and line numbers of one brief; raises ValueError for a field problem."""
    fields = DC.task_fields(text)
    scope = re.findall(r'`([^`]+)`', fields.get('Write scope', ''))
    found = dict(scope=scope, digests={p: 'sha256:' + h[:12] for p, h in DIGEST.findall(fields.get('Inputs', ''))},
                 lines={}, consumes=[], produces=[], has=set(), check=None)
    field, fence = None, False
    for number, line in enumerate(text.split('\n'), 1):
        named = FIELD.fullmatch(line)
        if named and named[1] in ('Write scope', 'Inputs'):
            found['lines'].setdefault(named[1], number)
        if line.lstrip().startswith('```'):
            fence = not fence
            continue
        if fence:
            continue
        if line.startswith('## Acceptance and recovery') and found['check'] is None:
            found['check'] = number
        ledger = LEDGER.fullmatch(line)
        if ledger:
            field, rest = ledger[1], ledger[2]
            found['has'].add(field)
            if field == 'Produces' and rest.count('`') >= 2 and rest.startswith('`'):
                found['produces'].append((rest.split('`')[1], number))
                field = None
            elif rest == 'none':
                field = None
            continue
        item = ITEM.fullmatch(line)
        if field and item:
            if field == 'Produces':
                found['produces'].append((item[1], number))
            else:
                found['consumes'].append((item[1], item[2].strip(), number))
        elif re.match(r'\s*[-*+]\s+\*\*', line) or line.startswith('#'):
            field = None
    if not found['has'] and not found['digests']:
        found['legacy'] = True
    return found


def refuse_reserved(text, what):
    """Refuse a path that holds a reserved folder anywhere in it; nothing has been opened yet."""
    if RESERVED_ANYWHERE.search(os.path.normpath(text).replace(os.sep, '/')):
        raise Refusal('%s path is reserved' % what)


def guard(path, what):
    """The one check every read passes first: the resolved path must hold no reserved folder."""
    refuse_reserved(os.path.realpath(path), what)


def read_brief(ws, cell, siblings):
    """(facts, None) for a readable brief, else (None, the reason it cannot be read)."""
    refuse_reserved(os.path.join(str(ws), cell), 'a board brief')
    path, _, outside = PV.resolve_brief(ws, cell, siblings)
    guard(path, 'a board brief')
    if outside:
        return None, 'the board brief cell %s leaves the workspace' % cell
    if not path.is_file():
        return None, 'the brief file %s is absent; check the Brief cell of the board' % cell
    try:
        return facts(path.read_bytes().decode('utf-8', 'replace')), None
    except ValueError as error:
        return None, str(error)


def origin(ctx, ident, slug):
    """(member, whether the producer's Write scope holds the path, its source line, the datum when it cannot say).

    The second item is None whenever the datum is set."""
    path = ctx['path']
    if slug is None:
        found = ctx['by_id'].get(ident)
        return None, bool(found and found['facts'] and any(matches(path, e) for e in found['facts']['scope'])), None, None
    member = '%s/%s' % (slug, ident)
    folder = ctx['siblings'].get(slug)
    if folder is None:
        return member, None, None, 'sibling %s is not declared in AGENTS.md under ## Sibling workspaces' % slug
    if slug not in ctx['boards']:
        guard(folder / 'task-board.md', 'a sibling task-board.md')
        ctx['boards'][slug] = PV.sibling_board(folder)
    rows = ctx['boards'][slug]
    if rows is None:
        return member, None, None, 'sibling %s has no tackle-workspace/5 task-board.md; check docs/plans/%s' % (slug, folder.name)
    row = next((r for r in rows if r['id'] == ident), None)
    if row is None:
        return member, None, None, 'task %s is not on the board of sibling %s; check its task-board.md' % (ident, slug)
    cell = '../%s/%s' % (folder.name, row['brief'])
    found, reason = read_brief(ctx['ws'], cell, ctx['siblings'])
    if found is None:
        return member, None, cell + ':1', reason
    hit = any(matches(path, entry) for entry in found['scope'])
    return member, hit, hit and '%s:%d' % (cell, found['lines']['Write scope']), None


def record(task, relation, state, artifact, reference, current, source, **extra):
    found = task['facts']
    check = '%s:%d' % (task['cell'], found['check']) if found and found['check'] else 'none'
    return dict(extra, id=task['id'], status=task['status'], relation=relation, state=state, artifact=artifact,
                reference=reference, current=current, check=check, source=source, ran=task['ran'])


def where(task, number):
    return '%s:%d' % (task['cell'], number)


def direct(task, ctx):
    """The task lines of relations 1 to 4 for a path change, or of the producer and consumer lines for an artifact."""
    found, name, current = task['facts'], ctx['artifact'], ctx['current']
    path, lines, out = ctx['path'], task['facts']['lines'], []
    if name is not None:
        for produced, number in found['produces']:
            if produced == name:
                out.append(record(task, 'writes', 'repeat', name, 'none', 'none', where(task, number)))
        for consumed, tail, number in found['consumes']:
            sent = FROM.fullmatch(tail)
            producer = ctx['by_id'].get(sent[1]) if sent and not sent[2] else None
            if consumed == name and producer and producer['facts'] and any(p == name for p, _ in producer['facts']['produces']):
                out.append(record(task, 'consumes-output', 'por revisar', name, 'none', 'none', where(task, number),
                                  datum='no revision is recorded for artifact %s; ask again with the path of its output' % name))
                break
        return out
    digest = found['digests'].get(path)
    if any(matches(path, entry) for entry in found['scope']):
        out.append(record(task, 'writes', 'unchanged' if digest == current else 'repeat', path,
                          digest or 'none', current, where(task, lines['Write scope'])))
    for consumed, tail, number in found['consumes']:
        sent = FROM.fullmatch(tail)
        if not sent:
            continue
        member, hit, source, datum = origin(ctx, sent[1], sent[2])
        if datum is None and not hit:
            continue
        extra = dict(member=member) if member else {}
        if datum is None and digest is None:
            datum = 'the Inputs of %s hold no sha256 of %s; record it there' % (task['id'], path)
        state = 'por revisar' if datum else ('unchanged' if digest == current else 'repeat')
        if datum:
            extra['datum'] = datum
        out.append(record(task, 'consumes-output', state, consumed, digest or 'none', current,
                          source or where(task, number), **extra))
        break
    for consumed, tail, number in found['consumes']:
        cited = CITE.fullmatch(tail)
        if not cited or cited[1] != path:
            continue
        if cited[2] is None:
            out.append(record(task, 'cites', 'por revisar', consumed, 'none', 'none', where(task, number),
                              datum='the citation carries no @<rev> pin; pin it in the brief'))
            break
        grounding = ground(ctx['data'], int(cited[3]), cited[4])
        out.append(record(task, 'cites', 'unchanged' if grounding == 'grounded' else 'repeat', consumed, cited[2],
                          'absent' if ctx['data'] is None else grounding, where(task, number), grounding=grounding))
        break
    if digest is not None and not any(r['relation'] == 'consumes-output' for r in out):
        out.append(record(task, 'digest', 'unchanged' if digest == current else 'repeat', path, digest, current,
                          where(task, lines['Inputs'])))
    return out


def render(found):
    parts = ['task', found['id'], 'status=' + quote(found['status']), 'relation=' + found['relation'],
             'state=' + quote(found['state']), 'artifact=' + quote(found['artifact']), 'reference=' + found['reference'],
             'current=' + found['current'], 'check=' + found['check'], 'source=' + quote(found['source'])]
    for key in ('member', 'via'):
        if key in found:
            parts.append('%s=%s' % (key, found[key]))
    if found['ran']:
        parts.append('ran=reports/%s-report.md' % found['id'])
    if 'grounding' in found:
        parts.append('grounding=' + found['grounding'])
    if found.get('legacy'):
        parts.append('legacy')
    if 'datum' in found:
        parts.append('datum=' + quoted(found['datum']))
    return ' '.join(parts)


def lite(plan, token, header):
    """The answer of a Focused (Lite) plan: the plan fields that name the token and the Validation line."""
    hits, validation, field = [], None, None
    for number, text in enumerate(plan.split('\n'), 1):
        bullet = re.match(r'- \**([^:*]+?)\**:', text)
        if bullet:
            field = bullet[1].strip()
            if field == 'Validation' and validation is None:
                validation = number
        elif not text.strip() or text.startswith('#'):
            field = None
        if field and re.search(TOKEN % re.escape(token), text):
            hits.append((number, field))
    out = [header, 'limit: Focused (Lite) keeps no task board, so no per-task answer exists']
    out += ['lite line=%d field=%s' % (number, quote(name)) for number, name in hits]
    if hits:
        out.append('lite state=repeat check=plan.md:%d' % validation if validation else 'lite state=repeat check=none')
    else:
        out.append('lite state="por revisar" check=none datum=' + quoted(
            'plan.md names no such path and Lite keeps no Consumes, Produces or digests; read the plan fields by hand'))
    out.append('summary repeat=%d unchanged=0 por-revisar=%d unaffected=0' % (1 if hits else 0, 0 if hits else 1))
    return '\n'.join(out) + '\n'


def reason(task, ctx, lines):
    """Why a task with no relation is unaffected."""
    consumed = {sent[1] for _, tail, _ in task['facts']['consumes'] for sent in [FROM.fullmatch(tail)]
                if sent and not sent[2]}
    if any(lines.get(dep) and dep not in consumed for dep in task['deps']):
        return 'order-only'
    if consumed and all(lines.get(dep) and all(r['state'] == 'unchanged' for r in lines[dep]) for dep in consumed):
        return 'upstream-unchanged'
    return 'no-declared-relation'


def named(tasks, path, artifact):
    """Whether any readable brief produces the artifact, or names the path by scope, digest or cited path."""
    briefs = [task['facts'] for task in tasks if task['facts'] is not None]
    if artifact is not None:
        return any(produced == artifact for found in briefs for produced, _ in found['produces'])
    cited = [CITE.fullmatch(tail) for found in briefs for _, tail, _ in found['consumes']]
    return (any(matches(path, entry) for found in briefs for entry in found['scope'])
            or any(path in found['digests'] for found in briefs)
            or any(cite and cite[1] == path for cite in cited))


def answer(argv):
    global PV, DC
    values = parse(argv)
    ws = Path(os.path.abspath(values['--workspace']))
    refuse_reserved(str(ws), 'the workspace')
    guard(ws, 'the workspace')
    if ws.parent.name != 'plans' or ws.parent.parent.name != 'docs' or not ws.is_dir():
        raise Refusal('the workspace must be a folder docs/plans/<name> of a repository')
    root = ws.parents[2]
    PV, DC = load('plan_view'), load('decompose_check')
    path, data, artifact = None, None, values.get('--artifact')
    token = artifact
    if artifact is None:
        path = clean(values['--path'], root)
        data = read_bytes(root, path)
        token = path
    target = ('path=%s current=%s' % (quote(path), short(data))) if path else 'artifact=' + quote(artifact)
    top = 'change-impact workspace=%s gate=' % quote(values['--workspace'])
    guard(ws / 'task-board.md', 'the task-board.md')
    if not (ws / 'task-board.md').is_file():
        guard(ws / 'plan.md', 'the plan.md')
        plan = PV.read(ws, 'plan.md')
        if plan.partition('\n')[0].rstrip() != 'Gate: Lite':
            raise Refusal('the workspace has no task-board.md and no Focused (Lite) plan')
        return lite(plan, token, top + 'lite ' + target)
    try:
        text, _, rows = PV.read_board(ws, [])
    except (OSError, ValueError):
        raise Refusal('the task board cannot be read')
    if not SCHEMA.search(text):
        raise Refusal('migrate first: the board is not tackle-workspace/5 (references/guides/migrate.md#forward-only)')
    guard(ws / 'AGENTS.md', 'the AGENTS.md')
    siblings = PV.read_siblings(ws)
    tasks = []
    for row in rows:
        found, datum = read_brief(ws, row['brief'], siblings)
        tasks.append(dict(id=row['id'], status=row['status'], cell=row['brief'], deps=row['deps'], facts=found,
                          datum=datum, ran=(ws / 'reports' / ('%s-report.md' % row['id'])).is_file()))
    ctx = dict(ws=ws, path=path, data=data, current=short(data), artifact=artifact, siblings=siblings, boards={},
               by_id={t['id']: t for t in tasks})
    lines = {}
    for task in tasks:
        if task['facts'] is None:
            lines[task['id']] = [record(task, 'unknown', 'por revisar', 'none', 'none', 'none', where(task, 1),
                                        datum=task['datum'])]
            continue
        lines[task['id']] = direct(task, ctx)
        if not lines[task['id']] and task['facts'].get('legacy'):
            lines[task['id']] = [record(task, 'unknown', 'por revisar', 'none', 'none', 'none', where(task, 1),
                                        legacy=True, datum='add Consumes and Produces, or an Inputs digest, to the brief')]
    if (artifact is not None or data is None) and not named(tasks, path, artifact):
        raise Refusal('no brief names %s' % (path or artifact))
    for _ in tasks:
        for task in tasks:
            if lines[task['id']] or task['facts'] is None:
                continue
            for consumed, tail, number in task['facts']['consumes']:
                sent = FROM.fullmatch(tail)
                if sent and not sent[2] and any(r['state'] in OPEN for r in lines.get(sent[1], [])):
                    lines[task['id']] = [record(task, 'candidate', 'por revisar', consumed, 'none', 'none',
                                                where(task, number), via=sent[1],
                                                datum='the revision of %s output is unknown until its check repeats; '
                                                      'ask again with the path of its output' % sent[1])]
                    break
    out, counts = [top + 'full ' + target], dict(repeat=0, unchanged=0, revisar=0, unaffected=0)
    for task in tasks:
        if not lines[task['id']]:
            out.append('unaffected %s reason=%s' % (task['id'], reason(task, ctx, lines)))
            counts['unaffected'] += 1
        for found in lines[task['id']]:
            out.append(render(found))
            counts[{'por revisar': 'revisar'}.get(found['state'], found['state'])] += 1
    out.append('summary repeat=%(repeat)d unchanged=%(unchanged)d por-revisar=%(revisar)d unaffected=%(unaffected)d' % counts)
    return '\n'.join(out) + '\n'


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if '--help' in argv or '-h' in argv:
        sys.stdout.write(USAGE + '\n')
        return 0
    try:
        text = answer(argv)
    except Refusal as error:
        sys.stderr.write('error: %s\n' % error)
        return 2
    except (OSError, ValueError) as error:
        sys.stderr.write('error: %s\n' % ' '.join(str(error).split()))
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
