"""Reference adapter for the contract kit's tests: Codex CLI command hooks, three events.

A test fixture, not a shipped adapter. Its payload fixtures follow the hook input schemas embedded in
the installed Codex CLI 0.173.0 (pre-tool-use, stop and session-start command inputs), read without
running the binary.
"""
import json
import os
import shlex

CONTRACT = 'tackle-adapter/1'
ID = 'codex'
SURFACES = {'cli': ['0.173.0']}
CAPABILITIES = frozenset(('pre_tool', 'turn_end', 'session_start'))
TOOL_MAP = {'Bash': 'shell', 'apply_patch': 'edit', 'Read': 'read', 'WebSearch': 'fetch'}
LIMITS = ('Hosted tools such as web search reach no pre-tool hook.',
          'A hook error, timeout or invalid output lets the operation continue unless the handler blocks on failure.')
EVIDENCE = ('https://developers.openai.com/codex/hooks',
            'Codex CLI 0.173.0 embedded hook input and output schemas (local inspection)')
NATIVE = {'PreToolUse': 'pre_tool', 'Stop': 'turn_end', 'SessionStart': 'session_start'}


def detect(home, project):
    return [{'surface': 'cli', 'version': None}] if os.path.isfile(os.path.join(home, '.codex', 'config.toml')) else []


def parse(native):
    event = NATIVE.get(native.get('hook_event_name')) if isinstance(native, dict) else None
    if event is None:
        return None
    tool_input = native.get('tool_input') if isinstance(native.get('tool_input'), dict) else {}
    command = tool_input.get('command')
    return {
        'surface': None,
        'version': None,
        'event': event,
        'native_event': native['hook_event_name'],
        'session': native.get('session_id'),
        'agent': native.get('agent_id'),
        'parent_agent': None,
        'call_id': native.get('tool_use_id') or native.get('turn_id'),
        'host_time': None,
        'native_tool': native.get('tool_name'),
        'paths': [tool_input[key] for key in ('file_path', 'path') if isinstance(tool_input.get(key), str)],
        'argv': shlex.split(command) if isinstance(command, str) else None,
        'cwd': native.get('cwd'),
    }


def respond(decision):
    if decision['verdict'] == 'deny' and decision['event'] == 'pre_tool':
        output = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                         'permissionDecisionReason': decision['reason']}}
        return {'exit': 0, 'stdout': json.dumps(output), 'stderr': ''}
    if decision['verdict'] == 'deny':
        return {'exit': 2, 'stdout': '', 'stderr': decision['reason'] + '\n'}
    return {'exit': 0, 'stdout': '', 'stderr': ''}


def config_targets(project, home):
    events = sorted(CAPABILITIES)
    return [{'path': os.path.join(project, '.codex', 'hooks.json'), 'scope': 'project', 'events': events},
            {'path': os.path.join(home, '.codex', 'hooks.json'), 'scope': 'user', 'events': events}]
