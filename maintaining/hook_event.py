"""Harness hook events in one shared format, and the minimum contract of a harness adapter.

Usage: python3 -I maintaining/hook_event.py <command> ...   (every path argument is absolute)

  validate  --kind envelope|registry|fixture --file <json file>
  kit       --adapter <adapter .py file> --registry <registry json file> --fixtures <directory>

It is a repository tool for whoever writes an adapter; the installed skill does not carry it.

validate prints {"valid": true or false, "problems": [...]}; exit 0 when valid, 1 when not. kit imports
the named adapter module in this process, replays every *.json fixture of the directory through it and
prints {"schema": "tackle-hook-kit/1", "adapter", "fixtures", "findings", "passed"}; exit 0 when there
is no finding, 1 otherwise. Usage errors and unreadable or non-JSON input exit 2. The script starts no
child process, opens no network connection and writes no file. The kit installs its guard before it
imports the adapter, so an effect at import is a finding too. Any SQLite connection counts as a write.
The guard finds mistakes in an adapter; it does not confine hostile code, so run the kit only on an
adapter you trust. Standard library only, Python 3.10+.

Envelope tackle-hook-event/1: one JSON object whose keys are exactly FIELDS, all required (a value
may be null where stated). harness: the adapter that parsed the payload. sender: the harness that
actually sent it, found from payload and environment signals of the registry entries, or "unknown"
when no entry or more than one entry matches; sender_evidence names the matched signals. The file
that loaded the hook is never a signal, and the registry refuses CLAUDE_PROJECT_DIR as one.
binding_session is the native session id only when the sender is known and the id is a valid
binding session; an unknown sender gets null. tool is the native tool name through the adapter's
TOOL_MAP ("other" when unmapped). paths are absolute, normalized, sorted and unique; cwd is absolute.
observed_at comes from this script's clock. config_source only records which configuration wired
the hook. payload_sha256 hashes the canonical JSON of the native payload. idempotency_key hashes
sender, session, event and the native call id, or the payload digest when the host gives no call id,
so the same payload loaded through two configuration sources has one key. No field carries prompt,
response or tool content: the envelope has no such field, and ext refuses content-named keys.

Versions and unknown fields: a reader accepts only the schema majors it implements; another major of
the same schema is version-mismatch. Every top-level field is required and known: an unknown
top-level field is refused as unknown-field, never dropped. Optional additions go under ext, keyed
x-<name>; a reader keeps ext members unchanged and never needs them. A new required field or a
changed meaning is a new major. The registry (tackle-harness-registry/1), its entries, fixtures
(tackle-hook-fixture/1) and adapters (tackle-adapter/1) follow the same rule.

Adapter tackle-adapter/1: a Python module named <ID>.py defining CONTRACT, ID, SURFACES (surface ->
supported versions), CAPABILITIES (equal to the capabilities its registry entry marks verified,
documented-unverified or partial), TOOL_MAP, LIMITS, EVIDENCE, detect(home, project) -> [{"surface",
"version"}], parse(native) -> the PARSED fields (plus an optional ext) or None for an event it does
not claim, respond(decision) -> {"exit", "stdout", "stderr"} and a pure config_targets(project, home)
-> [{"path", "scope", "events", ...}]. respond is used only for the adapter's own sender; any other
sender gets the portable response (deny: exit 2 with the reason on stderr; otherwise exit 0 and no
output). Adding a harness is one adapter module and one registry entry.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

ENVELOPE = 'tackle-hook-event/1'
REGISTRY = 'tackle-harness-registry/1'
FIXTURE = 'tackle-hook-fixture/1'
ADAPTER = 'tackle-adapter/1'
KIT = 'tackle-hook-kit/1'
CAPABILITIES = frozenset((
    'blocking', 'cancellation', 'command_exec_event', 'context_compaction', 'context_injection', 'custom_commands',
    'exec_result_access', 'extensions_plugins', 'file_read_event', 'file_write_event', 'instruction_files',
    'interception', 'mcp', 'model_effort_info', 'post_tool', 'pre_tool', 'process_identity', 'project_config',
    'session_end', 'session_start', 'subagent_start', 'subagent_stop', 'task_end', 'task_start', 'telemetry',
    'turn_end', 'user_config', 'user_prompt'))
EVENTS = frozenset((
    'command_exec_event', 'context_compaction', 'file_read_event', 'file_write_event', 'post_tool', 'pre_tool',
    'session_end', 'session_start', 'subagent_start', 'subagent_stop', 'task_end', 'task_start', 'turn_end',
    'user_prompt'))
TOOLS = frozenset(('shell', 'read', 'write', 'edit', 'search', 'fetch', 'mcp', 'agent', 'other'))
KINDS = {
    'verified': ('probe',),
    'documented-unverified': ('doc', 'changelog', 'announcement', 'local-inspection'),
    'partial': ('doc', 'changelog', 'announcement', 'local-inspection', 'probe'),
    'unsupported': ('doc', 'changelog', 'announcement', 'local-inspection', 'probe'),
    'unknown': (None,),
}
SUPPORTED = frozenset(('verified', 'documented-unverified', 'partial'))
SOURCES = (None, 'project', 'user', 'plugin', 'managed')
NOT_SIGNALS = frozenset(('CLAUDE_PROJECT_DIR',))
CONTENT = frozenset((
    'body', 'content', 'diff', 'input', 'last_assistant_message', 'message', 'messages', 'output', 'patch', 'prompt',
    'response', 'stderr', 'stdout', 'text', 'tool_input', 'tool_output', 'tool_response', 'transcript'))
LEAKS = CONTENT - {'input', 'tool_input'}
PARSED = ('surface', 'version', 'event', 'native_event', 'session', 'agent', 'parent_agent', 'call_id', 'host_time',
          'native_tool', 'paths', 'argv', 'cwd')
FIELDS = ('schema', 'harness', 'surface', 'version', 'event', 'native_event', 'sender', 'sender_evidence', 'session',
          'binding_session', 'agent', 'parent_agent', 'call_id', 'host_time', 'tool', 'native_tool', 'paths', 'argv',
          'cwd', 'observed_at', 'config_source', 'payload_sha256', 'idempotency_key', 'ext')
ENTRY = ('id', 'name', 'adapter', 'surfaces', 'capabilities', 'sender_signals', 'ext')
CAPABILITY = ('status', 'evidence_kind', 'source', 'checked_at')
FIXTURE_FIELDS = ('schema', 'source', 'sender', 'surface', 'version', 'config_source', 'env', 'native', 'expect')
ATTRIBUTES = ('CONTRACT', 'ID', 'SURFACES', 'CAPABILITIES', 'TOOL_MAP', 'LIMITS', 'EVIDENCE', 'detect', 'parse',
              'respond', 'config_targets')
NAME = re.compile(r'[a-z][a-z0-9_]{1,39}')
EXT = re.compile(r'x-[a-z0-9][a-z0-9-]{0,62}')
ENV = re.compile(r'[A-Z][A-Z0-9_]{0,127}')
SESSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
EVIDENCE = re.compile(r'(env|payload):.+')
TIME = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z')
DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
HEX = re.compile(r'[0-9a-f]{64}')
SCHEMA = re.compile(r'(tackle-[a-z-]+)/([0-9]+)')
REASON = 'tackle contract kit refusal'
SPAWN = ('subprocess.Popen', 'os.system', 'os.exec', 'os.spawn', 'os.posix_spawn', 'os.fork', 'os.forkpty',
         'pty.spawn', 'socket.connect', 'socket.bind', 'socket.send', 'socket.getaddrinfo', 'socket.gethostby',
         'socket.getnameinfo', 'sqlite3.connect', 'os.remove', 'os.rename', 'os.rmdir', 'os.mkdir', 'os.chmod',
         'os.symlink', 'os.link', 'os.truncate', 'os.utime', 'shutil.')
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
GUARD = {'mode': None, 'seen': []}
HOOKED = []


def text(value):
    return isinstance(value, str) and value != ''


def maybe(value):
    return value is None or text(value)


def texts(value):
    return isinstance(value, list) and all(text(item) for item in value)


def absolute(value):
    return isinstance(value, str) and os.path.isabs(value) and os.path.normpath(value) == value


def fields(value, names, optional=()):
    """Missing and unknown keys of an object, never dropped."""
    return (['missing-field: ' + name for name in names if name not in value]
            + ['unknown-field: ' + name for name in sorted(value) if name not in names and name not in optional])


def schema_problems(value, expected):
    if value == expected:
        return []
    match = SCHEMA.fullmatch(value) if isinstance(value, str) else None
    if match and match.group(1) == expected.split('/')[0]:
        return ['version-mismatch: %s' % value]
    return ['bad-schema: %r' % (value,)]


def content_keys(value):
    if isinstance(value, dict):
        return [key for key in value if key in CONTENT] + [k for item in value.values() for k in content_keys(item)]
    if isinstance(value, list):
        return [k for item in value for k in content_keys(item)]
    return []


def ext_problems(value):
    if not isinstance(value, dict):
        return ['bad-field: ext']
    return (['bad-ext-key: %s' % key for key in sorted(value) if not EXT.fullmatch(key)]
            + ['content-field: %s' % key for key in content_keys(value)])


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def idempotency_key(sender, session, event, call_id, payload_sha256):
    """The same event from one sender has one key, whichever configuration source loaded the hook."""
    tail = ['call', call_id] if call_id is not None else ['payload', payload_sha256]
    return digest([sender, session, event] + tail)


def binding_session(sender, session):
    """The session id a binding may be resolved under: none for an unknown sender or an invalid id."""
    return session if sender != 'unknown' and isinstance(session, str) and SESSION.fullmatch(session) else None


def identify_sender(native, env, entries):
    """The one registry entry whose signals all match, with the matched signals; otherwise unknown."""
    found = []
    for entry in entries:
        signals = entry['sender_signals']
        names = ['env:' + name for name in signals['env'] if env.get(name)]
        keys = ['payload:' + key for key in signals['payload_keys'] if isinstance(native, dict) and key in native]
        if (names or not signals['env']) and len(keys) == len(signals['payload_keys']):
            found.append((entry['id'], sorted(names + keys)))
    return found[0] if len(found) == 1 else ('unknown', [])


def validate_envelope(envelope):
    if not isinstance(envelope, dict):
        return ['not-an-object']
    found = schema_problems(envelope.get('schema'), ENVELOPE) or fields(envelope, FIELDS)
    if found:
        return found
    e = envelope
    rules = (
        ('harness', NAME.fullmatch(e['harness']) if isinstance(e['harness'], str) else False),
        ('surface', maybe(e['surface'])),
        ('version', maybe(e['version'])),
        ('event', e['event'] in EVENTS),
        ('native_event', text(e['native_event'])),
        ('sender', isinstance(e['sender'], str) and NAME.fullmatch(e['sender'])),
        ('sender_evidence', isinstance(e['sender_evidence'], list) and all(
            isinstance(item, str) and EVIDENCE.fullmatch(item) for item in e['sender_evidence'])
         and e['sender_evidence'] == sorted(set(e['sender_evidence']))
         and (e['sender'] == 'unknown') == (e['sender_evidence'] == [])),
        ('session', maybe(e['session'])),
        ('binding_session', e['binding_session'] == binding_session(e['sender'], e['session'])),
        ('agent', maybe(e['agent'])),
        ('parent_agent', maybe(e['parent_agent'])),
        ('call_id', maybe(e['call_id'])),
        ('host_time', maybe(e['host_time'])),
        ('tool', e['tool'] in TOOLS if e['native_tool'] is not None else e['tool'] is None),
        ('native_tool', maybe(e['native_tool'])),
        ('paths', isinstance(e['paths'], list) and all(absolute(p) for p in e['paths'])
         and e['paths'] == sorted(set(e['paths']))),
        ('argv', e['argv'] is None or (isinstance(e['argv'], list) and all(isinstance(a, str) for a in e['argv']))),
        ('cwd', e['cwd'] is None or absolute(e['cwd'])),
        ('observed_at', isinstance(e['observed_at'], str) and TIME.fullmatch(e['observed_at'])),
        ('config_source', e['config_source'] in SOURCES),
        ('payload_sha256', isinstance(e['payload_sha256'], str) and HEX.fullmatch(e['payload_sha256'])),
    )
    found = ['bad-field: ' + name for name, ok in rules if not ok]
    if not found and e['idempotency_key'] != idempotency_key(
            e['sender'], e['session'], e['event'], e['call_id'], e['payload_sha256']):
        found.append('bad-field: idempotency_key')
    return found + ext_problems(e['ext'])


def capability_problems(name, value):
    if name not in CAPABILITIES:
        return ['unknown-capability: ' + name]
    if not isinstance(value, dict):
        return ['bad-capability: ' + name]
    found = ['%s %s' % (name, p) for p in fields(value, CAPABILITY)]
    if found:
        return found
    status = value['status']
    known = status != 'unknown'
    ok = (status in KINDS and value['evidence_kind'] in KINDS[status]
          and (text(value['source']) if known else maybe(value['source']))
          and (isinstance(value['checked_at'], str) and DATE.fullmatch(value['checked_at'])
               or not known and value['checked_at'] is None))
    return [] if ok else ['bad-capability: ' + name]


def entry_problems(entry):
    if not isinstance(entry, dict):
        return ['not-an-object']
    found = fields(entry, ENTRY)
    if found:
        return found
    surfaces, signals = entry['surfaces'], entry['sender_signals']
    if not (isinstance(entry['id'], str) and NAME.fullmatch(entry['id']) and entry['id'] != 'unknown'):
        found.append('bad-field: id')
    if not text(entry['name']):
        found.append('bad-field: name')
    if entry['adapter'] not in (None, '%s.py' % entry['id']):
        found.append('bad-field: adapter')
    if not (isinstance(surfaces, dict) and surfaces and all(text(k) and texts(v) and v for k, v in surfaces.items())):
        found.append('bad-field: surfaces')
    if isinstance(entry['capabilities'], dict):
        found += [p for name, value in sorted(entry['capabilities'].items()) for p in capability_problems(name, value)]
    else:
        found.append('bad-field: capabilities')
    if not (isinstance(signals, dict) and sorted(signals) == ['env', 'payload_keys'] and texts(signals['env'])
            and texts(signals['payload_keys']) and all(ENV.fullmatch(n) for n in signals['env'])):
        return found + ['bad-field: sender_signals'] + ext_problems(entry['ext'])
    found += ['not-a-signal: ' + name for name in signals['env'] if name in NOT_SIGNALS]
    if entry['adapter'] is not None and not (signals['env'] or signals['payload_keys']):
        found.append('no-sender-signal')
    return found + ext_problems(entry['ext'])


def validate_registry(registry):
    if not isinstance(registry, dict):
        return ['not-an-object']
    found = schema_problems(registry.get('schema'), REGISTRY) or fields(registry, ('schema', 'entries'))
    if found:
        return found
    if not isinstance(registry['entries'], list):
        return ['bad-field: entries']
    ids = [entry.get('id') for entry in registry['entries'] if isinstance(entry, dict)]
    found = ['duplicate-id: %s' % name for name in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    for index, entry in enumerate(registry['entries']):
        found += ['entry %d: %s' % (index, p) for p in entry_problems(entry)]
    return found


def validate_fixture(fixture):
    if not isinstance(fixture, dict):
        return ['not-an-object']
    found = schema_problems(fixture.get('schema'), FIXTURE) or fields(fixture, FIXTURE_FIELDS)
    if found:
        return found
    f, expect = fixture, fixture['expect']
    rules = (
        ('source', text(f['source'])),
        ('sender', isinstance(f['sender'], str) and NAME.fullmatch(f['sender'])),
        ('surface', text(f['surface'])),
        ('version', text(f['version'])),
        ('config_source', f['config_source'] in SOURCES),
        ('env', isinstance(f['env'], dict) and all(isinstance(v, str) for v in f['env'].values())),
        ('expect', isinstance(expect, dict) and 'event' in expect and all(k in FIELDS for k in expect)
         and (list(expect) == ['event'] if expect['event'] is None else expect['event'] in EVENTS)),
    )
    return ['bad-field: ' + name for name, ok in rules if not ok]


def make_envelope(adapter, native, env, entries, config_source=None, detected=None, clock=time.time):
    """Parse one native payload into an envelope: (envelope, []), (None, problems) or (None, []) for no claim."""
    body = adapter.parse(native)
    if body is None:
        return None, []
    if not isinstance(body, dict):
        return None, ['bad-parse: not an object']
    found = fields(body, PARSED, optional=('ext',))
    if found:
        return None, found
    sender, evidence = identify_sender(native, env, entries)
    cwd = os.path.normpath(body['cwd']) if isinstance(body['cwd'], str) and os.path.isabs(body['cwd']) else body['cwd']
    paths = []
    for path in body['paths'] if isinstance(body['paths'], list) else [None]:
        if not isinstance(path, str) or not (os.path.isabs(path) or absolute(cwd)):
            return None, ['bad-path: %r' % (path,)]
        paths.append(os.path.normpath(os.path.join(cwd, path) if not os.path.isabs(path) else path))
    detected = detected or {}
    payload = digest(native)
    envelope = {
        'schema': ENVELOPE,
        'harness': adapter.ID,
        'surface': body['surface'] if body['surface'] is not None else detected.get('surface'),
        'version': body['version'] if body['version'] is not None else detected.get('version'),
        'event': body['event'],
        'native_event': body['native_event'],
        'sender': sender,
        'sender_evidence': evidence,
        'session': body['session'],
        'binding_session': binding_session(sender, body['session']),
        'agent': body['agent'],
        'parent_agent': body['parent_agent'],
        'call_id': body['call_id'],
        'host_time': body['host_time'],
        'tool': None if body['native_tool'] is None else adapter.TOOL_MAP.get(body['native_tool'], 'other'),
        'native_tool': body['native_tool'],
        'paths': sorted(set(paths)),
        'argv': body['argv'],
        'cwd': cwd,
        'observed_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(clock())),
        'config_source': config_source,
        'payload_sha256': payload,
        'idempotency_key': idempotency_key(sender, body['session'], body['event'], body['call_id'], payload),
        'ext': body.get('ext', {}),
    }
    found = validate_envelope(envelope)
    return (None, found) if found else (envelope, [])


def portable_response(decision):
    """The response any sender honors: a deny is exit 2 with the reason on stderr; anything else is silent."""
    if decision['verdict'] == 'deny':
        return {'exit': 2, 'stdout': '', 'stderr': decision['reason'] + '\n'}
    return {'exit': 0, 'stdout': '', 'stderr': ''}


def respond_for(adapter, envelope, decision):
    """Translate a decision for the actual sender: the adapter's own format only for its own sender."""
    return adapter.respond(decision) if envelope['sender'] == adapter.ID else portable_response(decision)


def response_problems(response):
    if not (isinstance(response, dict) and sorted(response) == ['exit', 'stderr', 'stdout']):
        return ['bad-response: keys']
    ok = (type(response['exit']) is int and 0 <= response['exit'] <= 255
          and isinstance(response['stdout'], str) and isinstance(response['stderr'], str))
    return [] if ok else ['bad-response: types']


def blocks(response):
    """A deny reaches the host: exit 2 with the reason on stderr, or exit 0 with the reason in the native output."""
    return REASON in (response['stderr'] if response['exit'] == 2 else response['stdout'] if response['exit'] == 0 else '')


def audit(event, args):
    mode = GUARD.get('mode')
    if not mode:
        return
    if event == 'open' and (mode == 'pure' or args[2] & WRITES) or event.startswith(SPAWN):
        GUARD['seen'].append(event)
        raise PermissionError(event)


def guarded(mode, where, findings, call, *args):
    """Run one adapter call with no child process, network or write (and no open at all when pure)."""
    if not HOOKED:
        sys.addaudithook(audit)
        HOOKED.append(audit)
    GUARD['mode'], GUARD['seen'] = mode, []
    try:
        result = call(*args)
    except (Exception, SystemExit) as error:
        result, failure = None, type(error).__name__
    else:
        failure = None
    finally:
        GUARD['mode'] = None
    if GUARD['seen'] or failure:
        kind = 'forbidden-effect' if GUARD['seen'] else 'adapter-error'
        findings.append('%s: %s: %s' % (kind, where, GUARD['seen'][0] if GUARD['seen'] else failure))
        return None
    return result


def adapter_problems(adapter, stem):
    missing = [name for name in ATTRIBUTES if not hasattr(adapter, name)]
    if missing:
        return ['missing-attribute: ' + name for name in missing]
    a = adapter
    found = schema_problems(a.CONTRACT, ADAPTER)
    rules = (
        ('ID', isinstance(a.ID, str) and NAME.fullmatch(a.ID) and a.ID == stem),
        ('SURFACES', isinstance(a.SURFACES, dict) and a.SURFACES
         and all(text(k) and texts(v) and v for k, v in a.SURFACES.items())),
        ('CAPABILITIES', isinstance(a.CAPABILITIES, (set, frozenset, list, tuple))
         and all(isinstance(c, str) for c in a.CAPABILITIES)),
        ('TOOL_MAP', isinstance(a.TOOL_MAP, dict) and all(text(k) and v in TOOLS for k, v in a.TOOL_MAP.items())),
        ('LIMITS', isinstance(a.LIMITS, (list, tuple)) and all(text(item) for item in a.LIMITS)),
        ('EVIDENCE', isinstance(a.EVIDENCE, (list, tuple)) and a.EVIDENCE and all(text(item) for item in a.EVIDENCE)),
    )
    found += ['bad-attribute: ' + name for name, ok in rules if not ok]
    found += ['bad-attribute: ' + name for name in ATTRIBUTES[7:] if not callable(getattr(a, name))]
    if not found:
        found += ['unknown-capability: ' + c for c in sorted(set(a.CAPABILITIES) - CAPABILITIES)]
    return found


def load_adapter(path):
    # Importing must not write a bytecode cache: the kit writes no file and its guard refuses the write.
    sys.dont_write_bytecode = True
    stem = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, stem


def leaks(native):
    if isinstance(native, dict):
        return [s for key, value in native.items() for s in (strings(value) if key in LEAKS else leaks(value))]
    if isinstance(native, list):
        return [s for item in native for s in leaks(item)]
    return []


def strings(value):
    if isinstance(value, str):
        return [value] if len(value) >= 8 else []
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [s for item in items for s in strings(item)]


def replay(adapter, fixture, entries, findings, where):
    envelope, problems = guarded('read', where + ' parse', findings, make_envelope, adapter, fixture['native'],
                                 fixture['env'], entries, fixture['config_source']) or (None, [])
    findings += ['%s: %s' % (where, p) for p in problems]
    expect = fixture['expect']
    if expect['event'] is None:
        if envelope is not None:
            findings.append(where + ': claimed an event it should not claim')
        return
    if envelope is None:
        if not problems:
            findings.append(where + ': no envelope')
        return
    if envelope['sender'] != fixture['sender']:
        findings.append('%s: sender is %s, the payload came from %s' % (where, envelope['sender'], fixture['sender']))
    findings += ['%s: %s is %r, expected %r' % (where, k, envelope[k], v) for k, v in sorted(expect.items())
                 if envelope[k] != v]
    words = [w for w in leaks(fixture['native']) if any(w in s for s in strings(envelope))]
    findings += ['%s: content-leak' % where] if words else []
    for verdict in ('allow', 'deny'):
        decision = {'event': envelope['event'], 'verdict': verdict, 'reason': REASON if verdict == 'deny' else None,
                    'context': None}
        response = guarded('read', '%s respond %s' % (where, verdict), findings, respond_for, adapter, envelope,
                           decision)
        if response is None:
            continue
        bad = response_problems(response)
        if not bad and verdict == 'deny' and envelope['event'] == 'pre_tool' and not blocks(response):
            bad = ['deny does not block']
        if not bad and verdict == 'allow' and (response['exit'] != 0 or REASON in response['stdout'] + response['stderr']):
            bad = ['allow is not silent']
        findings += ['%s respond %s: %s' % (where, verdict, p) for p in bad]


def target_problems(adapter, targets, project, home):
    events = set(adapter.CAPABILITIES) & EVENTS
    if not isinstance(targets, list):
        return ['config-targets: not a list']
    found = []
    for index, target in enumerate(targets):
        ok = (isinstance(target, dict) and {'path', 'scope', 'events'} <= set(target) and absolute(target['path'])
              and target['scope'] in ('project', 'user')
              and target['path'].startswith((project if target['scope'] == 'project' else home) + os.sep)
              and texts(target['events']) and target['events'] and set(target['events']) <= events)
        found += [] if ok else ['config-targets: bad target %d' % index]
    return found


def outcome(adapter, fixtures, findings):
    return {'schema': KIT, 'adapter': adapter, 'fixtures': fixtures, 'passed': not findings, 'findings': findings}


def kit(adapter_path, registry, fixtures):
    """Check one adapter module against its registry entry and its recorded native payloads."""
    findings = []
    loaded = guarded('read', 'import', findings, load_adapter, adapter_path)
    if loaded is None:
        return outcome(None, 0, findings)
    adapter, stem = loaded
    findings = adapter_problems(adapter, stem) + ['registry: ' + p for p in validate_registry(registry)]
    if findings:
        return outcome(stem, 0, findings)
    entries = registry['entries']
    entry = {e['id']: e for e in entries}.get(adapter.ID)
    if entry is None:
        return outcome(adapter.ID, 0, ['no-entry'])
    supported = {name for name, value in entry['capabilities'].items() if value['status'] in SUPPORTED}
    declared = set(adapter.CAPABILITIES)
    findings += ['capability-not-in-registry: ' + c for c in sorted(declared - supported)]
    findings += ['capability-not-declared: ' + c for c in sorted(supported - declared)]
    if {k: sorted(v) for k, v in adapter.SURFACES.items()} != {k: sorted(v) for k, v in entry['surfaces'].items()}:
        findings.append('surfaces-differ')
    if entry['adapter'] != stem + '.py':
        findings.append('entry-adapter-differs')
    covered, senders, events = set(), set(), set()
    for name, fixture in fixtures:
        problems = validate_fixture(fixture)
        if problems:
            findings += ['%s: %s' % (name, p) for p in problems]
            continue
        replay(adapter, fixture, entries, findings, name)
        event = fixture['expect']['event']
        senders.add(fixture['sender'])
        events.add(event)
        if fixture['sender'] == adapter.ID:
            covered.add((fixture['surface'], fixture['version'], event))
    needed = {(s, v, e) for s, versions in adapter.SURFACES.items() for v in versions for e in declared & EVENTS}
    findings += ['missing-fixture: %s %s %s' % item for item in sorted(needed - covered)]
    findings += [] if senders - {adapter.ID} else ['missing-fixture: foreign-sender']
    findings += [] if None in events else ['missing-fixture: unclaimed-event']
    project, home = '/tackle-kit/project', '/tackle-kit/home'
    first = guarded('pure', 'config_targets', findings, adapter.config_targets, project, home)
    second = guarded('pure', 'config_targets', findings, adapter.config_targets, project, home)
    if first != second:
        findings.append('config-targets: not deterministic')
    elif first is not None:
        findings += target_problems(adapter, first, project, home)
    found = guarded('read', 'detect', findings, adapter.detect, home, project)
    if found is not None and not (isinstance(found, list) and all(
            isinstance(d, dict) and sorted(d) == ['surface', 'version'] and d['surface'] in adapter.SURFACES
            and maybe(d['version']) for d in found)):
        findings.append('detect: bad result')
    return outcome(adapter.ID, len(fixtures), findings)


def read_json(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser('validate')
    check.add_argument('--kind', required=True, choices=('envelope', 'registry', 'fixture'))
    check.add_argument('--file', required=True)
    run = commands.add_parser('kit')
    run.add_argument('--adapter', required=True)
    run.add_argument('--registry', required=True)
    run.add_argument('--fixtures', required=True)
    args = parser.parse_args(argv)
    paths = [args.file] if args.command == 'validate' else [args.adapter, args.registry, args.fixtures]
    relative = [path for path in paths if not os.path.isabs(path)]
    if relative:
        parser.error(relative[0])
    try:
        if args.command == 'validate':
            value = read_json(args.file)
            problems = {'envelope': validate_envelope, 'registry': validate_registry,
                        'fixture': validate_fixture}[args.kind](value)
            print(json.dumps({'valid': not problems, 'problems': problems}))
            return 0 if not problems else 1
        names = sorted(n for n in os.listdir(args.fixtures) if n.endswith('.json'))
        fixtures = [(n, read_json(os.path.join(args.fixtures, n))) for n in names]
        report = kit(args.adapter, read_json(args.registry), fixtures)
    except (OSError, ValueError) as error:
        print(json.dumps({'error': type(error).__name__}), file=sys.stderr)
        return 2
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
