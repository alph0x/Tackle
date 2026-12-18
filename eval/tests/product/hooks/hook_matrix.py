"""The shared case matrix every harness adapter is tested against, and the real-integration probe record.

A helper of the hooks test family, not a shipped script. Standard library only. It imports the shipped
hook_event.py of the same checkout and uses only that module's fixed Python API (kit, make_envelope,
load_adapter, validate_registry, validate_fixture, CAPABILITIES, EVENTS and CONTENT); the field, version and
extension rules below repeat that module's rules with the same problem codes. Adapter code runs first inside
the kit's guard; an adapter the kit stopped on, or caught with a forbidden effect or an error, is not called
again, so the matrix starts no child process, opens no network connection and writes no file of its own.

Matrix tackle-hook-matrix/1 (matrix.json beside this file): exactly schema, groups, registry, adapters,
rows and pairs.
  groups: the harness groups, one per native configuration and event format.
  registry: the repository-relative registry file the adapters are checked against.
  adapters: one index entry per adapter, exactly id, module (repository-relative <id>.py), fixtures
    (the directory of its recorded payloads), probes (the directory of its probe records, or null) and
    group. Adding a harness adds an index entry, a fixture directory and its registry entry: never a
    test family.
  rows: the cases, exactly id, capability (the registry capability the row credits, or null for a
    row every adapter must pass), the columns event, binding, path_class, policy_row, expected_mode,
    harness_group and sender, and layers: one value for each of the six layers, core, contract,
    translation, configuration, real and continuity. A layer value names the check that establishes
    the row in that layer, "planned" for a layer whose check another change supplies, or null where the
    layer does not apply:
      contract "kit": the adapter passes the contract kit with no finding;
      translation "fixture": a recorded payload of the adapter, replayed without a kit finding, has the
        row's event, sender, binding and path class (or is an unclaimed event for "no-claim");
      configuration "targets": a target of the adapter's config_targets lists the row's event;
      real "probe": valid probe records of the adapter observed the row's capability on every surface
        and version of its registry entry; without them the layer is "unverified", never a failure and
        never a pass;
      core, configuration and continuity "planned": reported, never credited.
  pairs: the continuity pairs, exactly origin, successor, kind (representative or risky) and reason:
    every group is the origin of a representative pair and the successor of one, at least one pair is
    risky, and there are at most twice as many pairs as groups, never every combination.

Claim rule (assess): an adapter passes the rows of every capability it declares, plus every row whose
capability is null; a declared capability without a row fails; an undeclared capability gives no
credit and its rows are not run; a capability the registry marks unknown is never a pass. A declared
capability is "verified" only when its registry status is verified and the probes observed it,
"documented" when no layer failed and the real layer is unverified, and "fail" otherwise. The report,
tackle-hook-claims/1, holds schema, adapter, group, capabilities (every capability id: verified,
documented, fail, no-credit or unknown), rows (row id -> layer -> pass, fail, unverified or planned),
findings and passed. Each finding has one of the forms of FORMS, listed here in FORMS order:
  matrix: <problem>                    the matrix document is invalid (the only finding then)
  not-indexed: <adapter>               the matrix has no index entry for the adapter (the only finding then)
  kit: <kit finding>                   the contract kit found something
  probe: <file>: <problem>             a probe record is invalid
  probe-other-harness: <file>          a probe record names another harness
  probe-other-surface: <file>          a probe record names a surface or version the entry does not list
  shared-authorization: <file>         a probe record reuses an earlier record's authorization
  verified-without-probe: <capability> the registry marks a capability verified that no probe observed
  no-row: <capability>                 a declared capability has no row
  uncovered: <row>                     no recorded payload covers the row's translation cell
  no-target: <row>                     no configuration target lists the row's event
Findings come in this order: the kit's findings in the kit's order, the probe records by file name, the
capabilities by id, then the rows by id; the order of rows and keys in matrix.json carries no meaning.

Probe protocol (the real-integration layer). A probe is the only step that changes a registry capability
from documented-unverified to verified (promote). Each probe needs its own authorization, recorded in
authorization; installing a harness for a probe needs an owner decision, recorded in install, and the
harness is uninstalled afterwards. One probe runs per harness surface and version:
  1. Create a fresh isolated project and home, neither inside the other nor inside a real project or
     home, and run the harness with HOME set to that home and the project as its working directory.
  2. Wire a logging-only marker hook through the adapter's config_targets(project, home) for the events
     under test. The marker appends one line per call to a log inside the isolated project (the event
     name, the names of the set environment variables and the payload's top-level keys, never a value)
     and exits 0 with no output.
  3. Observe the three guard columns separately, each in its own run: preventive blocking (block: the
     marker answers the adapter's deny for creating a file inside the isolated project, and the probe
     records whether the file exists afterwards); behavior on failure (crash: the marker exits with an
     error; timeout: it sleeps past the configured timeout; invalid_output: it prints malformed output);
     and after-the-fact audit (audit: the log has a line for an operation after it ran). Each is blocks,
     continues or not-run (audit: recorded, not-recorded or not-run). Nothing is credited by inference.
  4. Write the record: observed maps each capability tried to yes or no (not-run otherwise); blocking is
     yes only with block blocks. Keep the marker's and the log's sha256 and the start and end times.
  5. Remove the isolated directories and uninstall a harness installed for the probe. The record goes
     to the adapter's probes directory.

Probe record tackle-hook-probe/1: exactly schema, harness, surface, version, authorization, install
(null, or exactly decision, version and uninstalled true), isolation (exactly project and home,
absolute, distinct and not nested), marker_sha256, started_at, ended_at (UTC, start not after end),
observed, guard (exactly block, crash, timeout, invalid_output and audit), log_sha256 and ext. A record
without its harness, surface or version is refused. Versions and unknown fields follow hook_event.py:
another major is version-mismatch, an unknown field is refused, never dropped.
"""
import copy
import importlib.util
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
SPEC = importlib.util.spec_from_file_location(
    'hook_event_for_matrix', os.path.join(ROOT, 'skills', 'tackle', 'scripts', 'hook_event.py'))
he = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(he)

MATRIX = 'tackle-hook-matrix/1'
PROBE = 'tackle-hook-probe/1'
CLAIMS = 'tackle-hook-claims/1'
LAYERS = ('core', 'contract', 'translation', 'configuration', 'real', 'continuity')
CHECKS = {'core': (None, 'planned'), 'contract': (None, 'kit'), 'translation': (None, 'fixture'),
          'configuration': (None, 'targets', 'planned'), 'real': (None, 'probe'), 'continuity': (None, 'planned')}
COLUMNS = ('event', 'binding', 'path_class', 'policy_row', 'expected_mode', 'harness_group', 'sender')
BINDINGS = ('any', 'session', 'no-session', 'bound', 'unbound')
PATH_CLASSES = ('any', 'none', 'project', 'outside', 'protected')
MODES = (None, 'block', 'advise', 'allow', 'no-claim')
SENDERS = ('native', 'foreign')
MATRIX_FIELDS = ('schema', 'groups', 'registry', 'adapters', 'rows', 'pairs')
INDEX_FIELDS = ('id', 'module', 'fixtures', 'probes', 'group')
ROW_FIELDS = ('id', 'capability') + COLUMNS + ('layers',)
PAIR_FIELDS = ('origin', 'successor', 'kind', 'reason')
PROBE_FIELDS = ('schema', 'harness', 'surface', 'version', 'authorization', 'install', 'isolation', 'marker_sha256',
                'started_at', 'ended_at', 'observed', 'guard', 'log_sha256', 'ext')
GUARD_VALUES = {'block': ('blocks', 'continues', 'not-run'), 'crash': ('blocks', 'continues', 'not-run'),
                'timeout': ('blocks', 'continues', 'not-run'), 'invalid_output': ('blocks', 'continues', 'not-run'),
                'audit': ('recorded', 'not-recorded', 'not-run')}
OBSERVED = ('yes', 'no', 'not-run')
FORMS = ('matrix', 'not-indexed', 'kit', 'probe-invalid', 'probe-other-harness', 'probe-other-surface',
         'shared-authorization', 'verified-without-probe', 'no-row', 'uncovered', 'no-target')
ROW_ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}')
KIT_PROJECT, KIT_HOME = '/tackle-kit/project', '/tackle-kit/home'
NAME = re.compile(r'[a-z][a-z0-9_]{1,39}')
HEX = re.compile(r'[0-9a-f]{64}')
TIME = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z')
EXT = re.compile(r'x-[a-z0-9][a-z0-9-]{0,62}')
SCHEMA = re.compile(r'(tackle-[a-z-]+)/([0-9]+)')
STOPS = ('adapter-import: ', 'missing-attribute: ', 'bad-attribute: ', 'version-mismatch: ', 'bad-schema: ',
         'unknown-capability: ', 'registry: ', 'no-entry', 'forbidden-effect: ', 'adapter-error: ')


def text(value):
    return isinstance(value, str) and value != ''


def maybe(value):
    return value is None or text(value)


def absolute(value):
    return isinstance(value, str) and os.path.isabs(value) and os.path.normpath(value) == value


def fields(value, names):
    """Missing and unknown keys of an object; an unknown key is refused, never dropped."""
    return (['missing-field: ' + name for name in names if name not in value]
            + ['unknown-field: ' + name for name in sorted(value) if name not in names])


def schema_problems(value, expected):
    if value == expected:
        return []
    match = SCHEMA.fullmatch(value) if isinstance(value, str) else None
    if match and match.group(1) == expected.split('/')[0]:
        return ['version-mismatch: %s' % value]
    return ['bad-schema: %r' % (value,)]


def content_keys(value):
    if isinstance(value, dict):
        return [key for key in value if key in he.CONTENT] + [k for item in value.values() for k in content_keys(item)]
    if isinstance(value, list):
        return [k for item in value for k in content_keys(item)]
    return []


def ext_problems(value):
    if not isinstance(value, dict):
        return ['bad-field: ext']
    return (['bad-ext-key: %s' % key for key in sorted(value) if not EXT.fullmatch(key)]
            + ['content-field: %s' % key for key in content_keys(value)])


def relative(value):
    return (isinstance(value, str) and value != '' and not os.path.isabs(value)
            and os.path.normpath(value) == value and not value.startswith('..'))


def prefixed(prefix, problems):
    return ['%s: %s' % (prefix, p) for p in problems]


def row_problems(row, groups):
    if not isinstance(row, dict):
        return ['not-an-object']
    found = fields(row, ROW_FIELDS)
    if found:
        return found
    layers = row['layers']
    rules = (
        ('id', isinstance(row['id'], str) and ROW_ID.fullmatch(row['id'])),
        ('capability', row['capability'] is None or row['capability'] in he.CAPABILITIES),
        ('event', row['event'] is None or row['event'] in he.EVENTS),
        ('binding', row['binding'] in BINDINGS),
        ('path_class', row['path_class'] in PATH_CLASSES),
        ('policy_row', maybe(row['policy_row'])),
        ('expected_mode', row['expected_mode'] in MODES),
        ('harness_group', row['harness_group'] == 'any' or row['harness_group'] in groups),
        ('sender', row['sender'] in SENDERS),
    )
    found = ['bad-field: ' + name for name, ok in rules if not ok]
    if not isinstance(layers, dict):
        return found + ['bad-field: layers']
    found += prefixed('layers', fields(layers, LAYERS))
    if found:
        return found
    found += ['bad-layer: ' + name for name in LAYERS if layers[name] not in CHECKS[name]]
    if all(layers[name] is None for name in LAYERS):
        found.append('no-layer')
    unclaimed = row['expected_mode'] == 'no-claim'
    cells = (
        ('event', row['capability'] not in he.EVENTS or row['event'] == row['capability']),
        ('expected_mode', not unclaimed or (row['event'] is None and row['capability'] is None
                                            and row['sender'] == 'native')),
        ('translation', layers['translation'] is None or (
            row['binding'] in BINDINGS[:3] and row['path_class'] in PATH_CLASSES[:4]
            and (row['event'] is not None or unclaimed))),
        ('configuration', layers['configuration'] != 'targets' or row['event'] is not None),
        ('real', layers['real'] is None or row['capability'] is not None),
        ('policy_row', row['policy_row'] is None or layers['core'] is not None),
    )
    return found + ['bad-cell: ' + name for name, ok in cells if not ok]


def pair_problems(pairs, groups):
    if not isinstance(pairs, list):
        return ['bad-field: pairs']
    found, seen = [], set()
    for index, pair in enumerate(pairs):
        problems = fields(pair, PAIR_FIELDS) if isinstance(pair, dict) else ['not-an-object']
        if not problems and not (pair['origin'] in groups and pair['successor'] in groups
                                 and pair['origin'] != pair['successor']
                                 and pair['kind'] in ('representative', 'risky') and text(pair['reason'])):
            problems = ['bad-pair']
        if problems:
            found += prefixed('pair %d' % index, problems)
            continue
        key = (pair['origin'], pair['successor'])
        if key in seen:
            found.append('duplicate-pair: %s %s' % key)
        seen.add(key)
    valid = [p for p in pairs if isinstance(p, dict) and p.get('kind') == 'representative']
    for group in groups:
        for role in ('origin', 'successor'):
            if not any(p.get(role) == group for p in valid):
                found.append('pair-uncovered: %s %s' % (group, role))
    if not any(isinstance(p, dict) and p.get('kind') == 'risky' for p in pairs):
        found.append('no-risky-pair')
    if len(pairs) > 2 * len(groups):
        found.append('too-many-pairs')
    return found


def validate_matrix(matrix):
    """Problems of a matrix document, empty when valid."""
    if not isinstance(matrix, dict):
        return ['not-an-object']
    found = schema_problems(matrix.get('schema'), MATRIX) or fields(matrix, MATRIX_FIELDS)
    if found:
        return found
    groups = matrix['groups']
    if not (isinstance(groups, list) and groups and all(isinstance(g, str) and NAME.fullmatch(g) for g in groups)
            and len(set(groups)) == len(groups)):
        found.append('bad-field: groups')
        groups = []
    if not relative(matrix['registry']):
        found.append('bad-field: registry')
    adapters = matrix['adapters'] if isinstance(matrix['adapters'], list) else []
    if not isinstance(matrix['adapters'], list):
        found.append('bad-field: adapters')
    for index, item in enumerate(adapters):
        problems = fields(item, INDEX_FIELDS) if isinstance(item, dict) else ['not-an-object']
        if not problems and not (isinstance(item['id'], str) and NAME.fullmatch(item['id'])
                                 and relative(item['module']) and os.path.basename(item['module']) == item['id'] + '.py'
                                 and relative(item['fixtures']) and (item['probes'] is None or relative(item['probes']))
                                 and item['group'] in groups):
            problems = ['bad-entry']
        found += prefixed('adapter %d' % index, problems)
    ids = [a.get('id') for a in adapters if isinstance(a, dict)]
    found += ['duplicate-id: %s' % i for i in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    rows = matrix['rows'] if isinstance(matrix['rows'], list) else []
    if not isinstance(matrix['rows'], list):
        found.append('bad-field: rows')
    for index, row in enumerate(rows):
        name = row.get('id') if isinstance(row, dict) and isinstance(row.get('id'), str) else str(index)
        found += prefixed('row ' + name, row_problems(row, groups))
    ids = [r.get('id') for r in rows if isinstance(r, dict)]
    found += ['duplicate-id: %s' % i for i in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    covered = {r.get('capability') for r in rows if isinstance(r, dict)}
    found += ['uncovered-capability: ' + c for c in sorted(he.CAPABILITIES - covered)]
    return found + pair_problems(matrix['pairs'], groups)


def validate_probe(probe):
    """Problems of a probe record, empty when valid."""
    if not isinstance(probe, dict):
        return ['not-an-object']
    found = schema_problems(probe.get('schema'), PROBE) or fields(probe, PROBE_FIELDS)
    if found:
        return found
    p, install, isolation, observed, guard = (probe, probe['install'], probe['isolation'], probe['observed'],
                                              probe['guard'])
    places = sorted(v for v in isolation.values() if isinstance(v, str)) if isinstance(isolation, dict) else []
    rules = (
        ('harness', isinstance(p['harness'], str) and NAME.fullmatch(p['harness']) and p['harness'] != 'unknown'),
        ('surface', text(p['surface'])),
        ('version', text(p['version'])),
        ('authorization', text(p['authorization'])),
        ('install', install is None or (isinstance(install, dict)
                                        and sorted(install) == ['decision', 'uninstalled', 'version']
                                        and text(install['decision']) and text(install['version'])
                                        and install['uninstalled'] is True)),
        ('isolation', isinstance(isolation, dict) and sorted(isolation) == ['home', 'project']
         and len(places) == 2 and all(absolute(v) and v != os.sep for v in places)
         and places[0] != places[1] and not places[1].startswith(places[0] + os.sep)),
        ('marker_sha256', isinstance(p['marker_sha256'], str) and HEX.fullmatch(p['marker_sha256'])),
        ('started_at', isinstance(p['started_at'], str) and TIME.fullmatch(p['started_at'])),
        ('ended_at', isinstance(p['ended_at'], str) and TIME.fullmatch(p['ended_at'])
         and isinstance(p['started_at'], str) and p['started_at'] <= p['ended_at']),
        ('guard', isinstance(guard, dict) and sorted(guard) == sorted(GUARD_VALUES)
         and all(guard[k] in v for k, v in GUARD_VALUES.items())),
        ('observed', isinstance(observed, dict) and observed and all(
            k in he.CAPABILITIES and v in OBSERVED for k, v in observed.items())
         and (observed.get('blocking') != 'yes' or isinstance(guard, dict) and guard.get('block') == 'blocks')),
        ('log_sha256', isinstance(p['log_sha256'], str) and HEX.fullmatch(p['log_sha256'])),
    )
    return ['bad-field: ' + name for name, ok in rules if not ok] + ext_problems(p['ext'])


def usable_probes(entry, probes, findings):
    """The probe records that count for one registry entry, with a finding for every other one."""
    usable, authorizations = [], set()
    for name, probe in sorted(probes, key=lambda item: item[0]):
        problems = validate_probe(probe)
        if problems:
            findings += prefixed('probe: ' + name, problems)
        elif probe['harness'] != entry['id']:
            findings.append('probe-other-harness: ' + name)
        elif probe['version'] not in entry['surfaces'].get(probe['surface'], ()):
            findings.append('probe-other-surface: ' + name)
        elif probe['authorization'] in authorizations:
            findings.append('shared-authorization: ' + name)
        else:
            authorizations.add(probe['authorization'])
            usable.append((name, probe))
    return usable


def observed_everywhere(entry, usable):
    """Capability -> the probe files that observed it, for capabilities observed on every surface and version."""
    needed = {(s, v) for s, versions in entry['surfaces'].items() for v in versions}
    seen = {}
    for name, probe in usable:
        for capability, value in probe['observed'].items():
            if value == 'yes':
                seen.setdefault(capability, {})[(probe['surface'], probe['version'])] = name
    return {c: sorted(set(where.values())) for c, where in seen.items() if set(where) >= needed}


def promote(registry, probes):
    """Apply probe records: (new registry, problems). Only an observed documented-unverified capability changes."""
    result, problems = copy.deepcopy(registry), []
    entries = {e['id']: e for e in result['entries']}
    by_harness = {}
    for name, probe in probes:
        harness = probe.get('harness') if isinstance(probe, dict) else None
        if harness in entries:
            by_harness.setdefault(harness, []).append((name, probe))
        elif not validate_probe(probe):
            problems.append('probe-other-harness: ' + name)
        else:
            problems += prefixed('probe: ' + name, validate_probe(probe))
    for harness, records in sorted(by_harness.items()):
        entry = entries[harness]
        usable = usable_probes(entry, records, problems)
        ended = {name: probe['ended_at'][:10] for name, probe in usable}
        for capability, names in sorted(observed_everywhere(entry, usable).items()):
            status = entry['capabilities'].get(capability, {'status': 'unknown'})['status']
            if status == 'documented-unverified':
                entry['capabilities'][capability] = {
                    'status': 'verified', 'evidence_kind': 'probe', 'source': 'probe ' + ', '.join(names),
                    'checked_at': max(ended[n] for n in names)}
            elif status != 'verified':
                problems.append('probe-status: %s %s is %s' % (harness, capability, status))
    return result, problems


def path_class(envelope):
    if not envelope['paths']:
        return 'none'
    cwd = envelope['cwd']
    inside = cwd is not None and all(p == cwd or p.startswith(cwd.rstrip(os.sep) + os.sep) for p in envelope['paths'])
    return 'project' if inside else 'outside'


def cells(adapter, entries, fixtures, kit_findings):
    """The translation cell of every fixture the kit replayed without a finding."""
    found = []
    for name, fixture in fixtures:
        if any(f.startswith((name + ':', name + ' ')) or ': %s ' % name in f for f in kit_findings):
            continue
        sender = 'native' if fixture['sender'] == adapter.ID else 'foreign'
        if fixture['expect']['event'] is None:
            found.append({'event': None, 'sender': sender, 'binding': 'no-session', 'path_class': 'none',
                          'mode': 'no-claim'})
            continue
        envelope = he.make_envelope(adapter, fixture['native'], fixture['env'], entries, fixture['config_source'])[0]
        if envelope is not None:
            found.append({'event': envelope['event'], 'sender': sender, 'path_class': path_class(envelope),
                          'binding': 'session' if envelope['binding_session'] else 'no-session', 'mode': None})
    return found


def matches(row, cell):
    return (row['event'] == cell['event'] and row['sender'] == cell['sender']
            and row['binding'] in ('any', cell['binding']) and row['path_class'] in ('any', cell['path_class'])
            and (row['expected_mode'] == 'no-claim') == (cell['mode'] == 'no-claim'))


def report(adapter, group, capabilities, rows, findings):
    return {'schema': CLAIMS, 'adapter': adapter, 'group': group, 'capabilities': capabilities, 'rows': rows,
            'findings': findings, 'passed': not findings}


def assess(matrix, adapter_id, adapter_path, registry, fixtures, probes):
    """Apply the claim rule to one adapter: its kit result, its rows and its probe records."""
    problems = validate_matrix(matrix)
    if problems:
        return report(adapter_id, None, {}, {}, prefixed('matrix', problems))
    index = {a['id']: a for a in matrix['adapters']}.get(adapter_id)
    if index is None:
        return report(adapter_id, None, {}, {}, ['not-indexed: ' + adapter_id])
    kit = he.kit(adapter_path, registry, fixtures)
    findings = prefixed('kit', kit['findings'])
    if any(f.startswith(STOPS) for f in kit['findings']):
        return report(adapter_id, index['group'], {}, {}, findings)
    adapter = he.load_adapter(adapter_path)[0]
    entry = {e['id']: e for e in registry['entries']}[adapter.ID]
    usable = usable_probes(entry, probes, findings)
    probed = observed_everywhere(entry, usable)
    status = {c: entry['capabilities'].get(c, {'status': 'unknown'})['status'] for c in sorted(he.CAPABILITIES)}
    findings += ['verified-without-probe: ' + c for c, s in status.items() if s == 'verified' and c not in probed]
    declared = set(adapter.CAPABILITIES)
    seen = cells(adapter, registry['entries'], [(n, f) for n, f in fixtures if not he.validate_fixture(f)],
                 kit['findings'])
    targets = adapter.config_targets(KIT_PROJECT, KIT_HOME)
    events = {e for t in targets if isinstance(t, dict) and isinstance(t.get('events'), list)
              for e in t['events']} if isinstance(targets, list) else set()
    applicable = sorted((r for r in matrix['rows'] if r['harness_group'] in ('any', index['group'])),
                        key=lambda r: r['id'])
    rows, failed = {}, set()
    for capability in sorted(declared):
        if not any(r['capability'] == capability for r in applicable):
            findings.append('no-row: ' + capability)
            failed.add(capability)
    for row in applicable:
        if row['capability'] is not None and row['capability'] not in declared:
            continue
        result = {}
        for layer in LAYERS:
            check = row['layers'][layer]
            if check is None:
                continue
            if check == 'planned':
                result[layer] = 'planned'
            elif check == 'kit':
                result[layer] = 'fail' if kit['findings'] else 'pass'
            elif check == 'fixture':
                result[layer] = 'pass' if any(matches(row, c) for c in seen) else 'fail'
                findings += [] if result[layer] == 'pass' else ['uncovered: ' + row['id']]
            elif check == 'targets':
                result[layer] = 'pass' if row['event'] in events else 'fail'
                findings += [] if result[layer] == 'pass' else ['no-target: ' + row['id']]
            else:
                result[layer] = 'pass' if row['capability'] in probed else 'unverified'
        rows[row['id']] = result
        if 'fail' in result.values():
            failed.add(row['capability'])
    capabilities = {}
    for capability, state in status.items():
        if capability not in declared:
            capabilities[capability] = 'unknown' if state == 'unknown' else 'no-credit'
        elif capability in failed or None in failed or kit['findings'] or state == 'unknown':
            capabilities[capability] = 'fail'
        elif state == 'verified' and capability in probed:
            capabilities[capability] = 'verified'
        else:
            capabilities[capability] = 'documented'
    return report(adapter_id, index['group'], capabilities, rows, findings)


def read_json(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def json_files(directory):
    if directory is None or not os.path.isdir(directory):
        return []
    return [(n, read_json(os.path.join(directory, n))) for n in sorted(os.listdir(directory)) if n.endswith('.json')]


def claims(adapter_id, root=ROOT, matrix=None):
    """Assess one indexed adapter from the files the matrix names, relative to root."""
    matrix = read_json(os.path.join(root, 'eval', 'tests', 'product', 'hooks', 'matrix.json')) if matrix is None else matrix
    if validate_matrix(matrix):
        return assess(matrix, adapter_id, None, None, [], [])
    index = {a['id']: a for a in matrix['adapters']}.get(adapter_id)
    if index is None:
        return assess(matrix, adapter_id, None, None, [], [])
    registry = read_json(os.path.join(root, matrix['registry']))
    probes = os.path.join(root, index['probes']) if index['probes'] is not None else None
    return assess(matrix, adapter_id, os.path.join(root, index['module']), registry,
                  json_files(os.path.join(root, index['fixtures'])), json_files(probes))
