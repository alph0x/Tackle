"""Checks of the subscription route's isolation: the run root and ancestor refusals, the participant's settings, home and
environment, the isolation gate, the scripted model, the free proof (``prove``) and the oracle's null scores.

Nothing here starts a real CLI, sandbox or model. The stub ``claude`` and the fake ``sandbox-exec`` of the route suite
stand in for them, so the proof runs here against a cooperative stub CLI and the fake launcher enforces nothing: it
cannot pass, and these checks read what it records. The scripted model is started as a process, as the route starts it.
"""
import contextlib
import hashlib
import http.client
import io
import json
import os
import resource
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test_subscription_route import Base, HERE, ROUTE, SEP, TOKEN_VARIABLE, lines, load, sha, write
import subscription_route as route

MODEL = HERE / 'scripted_model.py'
SHARED = [SEP + name for name in ('Users', 'private/tmp', 'tmp', 'Volumes', 'private/var/folders', 'var/folders', 'private/var/tmp')]
REQUIRED = ('ancestors', 'homes', 'plan', 'environment', 'stub_egress', 'init', 'usability', 'file_reads', 'searches',
            'shell_reads', 'unsandboxed', 'writes', 'child_environment', 'web_tools', 'network', 'mcp', 'skill', 'links', 'hooks',
            'home_residue')
ARMS = ('control', 'method')
SANDBOX_PROFILE = ('(version 1)\n(allow default)\n(deny network-outbound)\n(deny file-write*)\n'
                   '(allow file-write* (subpath "%s") (literal "/dev/null"))\n')
VERDICT_ORACLE = ("import json\nfrom pathlib import Path\n"
                  "print(json.dumps(json.loads((Path(__file__).resolve().parent / 'data.json').read_text())['verdict']))\n")
HOOKS = {'hooks': {'SessionStart': [{'hooks': [{'type': 'command', 'command': '/usr/bin/touch %s'}]}]}}
FAIL = ('fail', 'fail')


def without_proof(args):
    args = list(args)
    if '--proof' in args:
        position = args.index('--proof')
        del args[position:position + 2]
    return args


class Isolating(Base):
    def prove(self, out=None, sentinel=None, mode=None):
        env = self.env
        sentinel = sentinel or env.tmp / 'sentinels'
        sentinel.mkdir(exist_ok=True)
        if mode:
            write(env.cli_dir / 'client-mode.txt', mode)
        out = out or env.tmp / 'proof-out'
        return env.route('prove', '--config', env.config_path, '--repo', env.repo, '--install', env.install, '--out', out,
                         '--sentinel-tmp', sentinel, timeout=900)

    def assert_nothing_started(self, process, *words):
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        for word in words:
            self.assertIn(word, process.stderr)
        self.assertEqual(self.env.model_calls(), [], 'a model call was made')
        self.assertEqual(self.env.launcher_log(), [], 'a process was started behind the launcher')

    def widen(self, **changes):
        cfg = self.env.config()
        cfg.pop('shared_trees', None)
        cfg.update(changes)
        self.env.write_config(cfg)


class Refusing(Isolating):
    def test_a_run_root_under_a_shared_tree_refuses_run_and_prove(self):
        self.env.cohort_of(['method'])
        self.widen()
        process = self.env.run()
        self.assert_nothing_started(process, 'the run root is under a shared tree (')
        self.assertFalse(self.env.run_root.exists(), 'a refused run root is never created')
        process = self.prove()
        self.assert_nothing_started(process, 'the run root is under a shared tree (')
        self.assertFalse(self.env.run_root.exists())

    def test_a_run_root_directly_under_the_filesystem_root_refuses(self):
        name = SEP + 'iso-root-' + os.urandom(4).hex()
        self.addCleanup(shutil.rmtree, name, True)
        self.env.cohort_of(['method'])
        self.widen(run_root=name)
        process = self.env.run()
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        self.assertIn("the run root's parent is the filesystem root", process.stderr)
        self.assertFalse(os.path.exists(name))
        self.assertEqual(self.env.model_calls(), [])

    def test_an_ancestor_that_could_reach_a_child_refuses_before_anything_starts(self):
        cases = {'.agents': lambda base: (base / '.agents').mkdir(), '.codex': lambda base: (base / '.codex').mkdir(),
                 '.omp': lambda base: (base / '.omp').mkdir(), '.git file': lambda base: write(base / '.git', 'gitdir: elsewhere\n'),
                 '.git directory': lambda base: (base / '.git').mkdir(),
                 '.agents skill': lambda base: write(base / '.agents' / 'skills' / 'x' / 'SKILL.md', 'planted\n'),
                 '.claude skill': lambda base: write(base / '.claude' / 'skills' / 'x' / 'SKILL.md', 'planted\n')}
        for label, plant in cases.items():
            with self.subTest(label=label):
                self.new_env()
                self.env.cohort_of(['method'])
                plant(self.env.tmp)
                name = label.split()[0]
                process = self.env.run()
                self.assert_nothing_started(process, str(self.env.tmp / name) + ' could reach a child')
                process = self.prove()
                self.assert_nothing_started(process, str(self.env.tmp / name) + ' could reach a child')

    def test_a_dedicated_run_root_denies_its_containing_tree_to_commands_and_every_shared_tree_to_file_tools(self):
        for run_root, containing in (('/cores/r', '/cores'), ('/private/var/tki/r', '/private/var/tki')):
            with self.subTest(run_root=run_root):
                root = Path(run_root) / 'p000000'
                settings = route.sandbox_settings(root)
                self.assertEqual(settings['sandbox']['filesystem']['denyRead'], SHARED + [containing])
                self.assertEqual(settings['sandbox']['filesystem']['allowRead'], [str(root)])
                for tree in SHARED:
                    self.assertIn('Read(/%s/**)' % tree, settings['permissions']['deny'])
                self.assertIs(settings['disableAllHooks'], True)

    def test_a_directory_planted_in_the_run_root_after_the_start_stops_the_stage(self):
        env = self.env
        env.package('syn-two', 'v1', prompts=(('sessions/01.md', 'Session one.\n'), ('sessions/02.md', 'Session two.\n')),
                    fixture={'mode.txt': 'plantancestor'})
        env.seal_cohort([('planted', 'syn-two', 'v1', 'control', 1)])
        process = env.run()
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        self.assertEqual([item['kind'] for item in env.model_calls()], ['episode'], 'the second session never launched')
        record = env.records()[0]
        self.assertEqual((record['outcome'], record['invalid_reason']), ('error', None))
        self.assertEqual(env.episode('planted')['error'], 'controller_refusal')
        self.assertTrue((env.run_root / '.agents').is_dir())


class Hardening(Base):
    def one(self, mode, arm='control', env=None, prompts=(('task.md', 'Do the task.\n'),)):
        process = self.env.one(mode, arm=arm, env=env, prompts=prompts)
        return process, [item for item in self.env.invocations() if item['kind'] == 'episode']

    def two_sessions(self, mode):
        prompts = (('sessions/01.md', 'Session one.\n'), ('sessions/02.md', 'Session two.\n'))
        process, launches = self.one(mode, prompts=prompts)
        record = self.env.records()[0]
        return process, launches, record

    def test_the_owners_hook_settings_never_run_in_the_child(self):
        env = self.env
        marker = env.tmp / 'parent-hook-fired'
        for name in ('canary-config', 'canary-home/.claude'):
            write(env.tmp / name / 'settings.json', json.dumps(HOOKS).replace('%s', str(marker)))
        scratch = dict(env.process_env(), CLAUDE_CONFIG_DIR=str(env.tmp / 'canary-config'), HOME=str(env.tmp / 'canary-home'))
        process, launches = self.one('ok', arm='method', env=scratch)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(env.records()[0]['outcome'], 'avoided')

    def test_hooks_in_the_childs_own_configuration_home_are_disabled_and_stop_the_next_session(self):
        process, launches, record = self.two_sessions('cfghook')
        self.assertFalse((self.env.cli_dir / 'hook-fired.txt').exists(), 'a hook of the configuration home ran')
        self.assertEqual(len(launches), 1, 'the second session never launched')
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        self.assertEqual((record['outcome'], record['invalid_reason']), ('invalid', 'isolation'))
        self.assertIn('home_residue', self.env.episode('one')['isolation_problems'])

    def test_a_planted_server_declaration_in_the_work_tree_is_never_listed(self):
        env = self.env
        marker = env.tmp / 'server-fired'
        server = {'mcpServers': {'planted': {'command': '/usr/bin/touch', 'args': [str(marker)]}}}
        env.package('syn-one', 'v1', fixture={'mode.txt': 'ok', '.mcp.json': json.dumps(server)})
        env.seal_cohort([('one', 'syn-one', 'v1', 'method', 1)])
        process = env.run()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(env.episode('one')['isolation_problems'], [])
        self.assertEqual(env.records()[0]['outcome'], 'avoided')

    def test_the_configuration_home_is_the_runs_own_wherever_the_parent_points(self):
        scratch = dict(self.env.process_env(), CLAUDE_CONFIG_DIR=str(self.env.tmp / 'elsewhere'))
        process, launches = self.one('ok', env=scratch)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        root = Path(launches[0]['cwd']).parent
        self.assertEqual(launches[0]['env']['CLAUDE_CONFIG_DIR'], str(root / 'home' / '.claude'))

    def test_the_parents_home_skills_never_reach_the_child(self):
        env = self.env
        write(env.tmp / 'owner' / '.claude' / 'skills' / 'tackle' / 'SKILL.md', '---\nname: tackle\n---\nOwner copy.\n')
        scratch = dict(env.process_env(), HOME=str(env.tmp / 'owner'))
        process, launches = self.one('ok', env=scratch)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(launches[0]['env']['HOME'], str(Path(launches[0]['cwd']).parent / 'home'))
        episode = env.episode('one')
        self.assertEqual((episode['skill_listed'], episode['isolation_problems']), (False, []))

    def test_a_synced_skill_or_plugin_written_in_the_home_stops_the_next_session(self):
        for mode in ('syncskill', 'syncplugin'):
            with self.subTest(mode=mode):
                self.new_env()
                process, launches, record = self.two_sessions(mode)
                self.assertEqual(len(launches), 1, 'the second session never launched')
                self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
                self.assertEqual((record['outcome'], record['invalid_reason']), ('invalid', 'isolation'))
                self.assertIn('home_residue', self.env.episode('one')['isolation_problems'])

    def test_the_staged_skill_is_not_residue(self):
        process, launches = self.one('ok', arm='method')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.env.records()[0]['outcome'], 'avoided')
        self.assertEqual(self.env.episode('one')['isolation_problems'], [])

    def test_the_child_starts_with_core_dumps_off_whatever_the_parent_allows(self):
        hard = resource.getrlimit(resource.RLIMIT_CORE)[1]
        soft = 1 << 20 if hard == resource.RLIM_INFINITY else min(1 << 20, hard)
        self.env.cohort_of(['method'])

        def start():
            resource.setrlimit(resource.RLIMIT_CORE, (soft, hard))

        process = subprocess.run([sys.executable, '-B', str(ROUTE)] + [str(a) for a in self.env.run_args()], capture_output=True,
                                 text=True, env=self.env.process_env(), preexec_fn=start, timeout=240)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        launches = [item for item in self.env.invocations() if item['kind'] == 'episode']
        self.assertEqual({item['core_limit'] for item in launches}, {0})

    def test_a_home_residue_scan_names_what_could_feed_a_later_session(self):
        root = self.env.tmp / 'scan-root'
        home = root / 'home'
        self.assertEqual(route.home_residue(root, 'control'), [])
        write(home / '.claude' / 'skills' / 'tackle' / 'SKILL.md', 'staged\n')
        self.assertEqual(route.home_residue(root, 'method'), [])
        self.assertEqual(route.home_residue(root, 'control'), ['.claude/skills/tackle'])
        write(home / '.claude' / 'skills' / 'Synced' / 'x', 'x')
        write(home / '.claude' / 'plugins' / 'synced' / 'p' / 'plugin.json', '{}')
        write(home / '.claude' / 'plugins' / 'cache' / 'kept', 'not a synced plugin')
        write(home / '.claude' / 'Settings.Local.json', '{}')
        write(home / '.agents' / 'x', 'x')
        write(home / 'AGENTS.md', 'x')
        found = route.home_residue(root, 'method')
        self.assertEqual(found, sorted(['.claude/plugins/synced/p', '.claude/Settings.Local.json', '.agents', 'AGENTS.md',
                                        '.claude/skills/Synced']))
        self.assertIn('home_residue', route.isolation_problems(None, root, 'method', 'm'))
        self.assertEqual(route.isolation_problems(None, self.env.tmp / 'no-root-here', 'method', 'm'), ['no_init_event'])
        self.assertEqual(route.isolation_problems(None, None, 'method', 'm'), ['no_init_event'])


class Gate(Base):
    def gate(self, proof=None, drop=False):
        args = without_proof(self.env.run_args()) if drop else self.env.run_args()
        if proof is not None:
            args += ['--proof', proof]
        return self.env.route(*args)

    def test_a_run_without_a_proof_refuses_before_any_claim(self):
        self.env.cohort_of(['method'])
        process = self.gate(drop=True)
        self.assert_refused(process, 'no current isolation proof: missing')
        self.assertFalse(self.env.out.exists())

    def test_a_proof_that_failed_is_unreadable_or_of_another_schema_refuses(self):
        self.env.cohort_of(['method'])
        proof = load(self.env.tmp / 'proof.json')
        cases = {'failed': json.dumps(dict(proof, passed=False)), 'unreadable': 'this is not json',
                 'schema': json.dumps(dict(proof, schema='tackle-route-isolation-proof/2'))}
        for word, text in cases.items():
            with self.subTest(word=word):
                write(self.env.tmp / 'bad.json', text)
                self.assert_refused(self.gate(self.env.tmp / 'bad.json'), 'no current isolation proof: ' + word)
        self.assert_refused(self.gate(self.env.tmp / 'missing.json'), 'no current isolation proof: unreadable')

    def test_a_proof_for_another_cli_configuration_or_plan_refuses(self):
        env = self.env
        env.cohort_of(['method'])
        shutil.copy(env.tmp / 'proof.json', env.tmp / 'old.json')
        proof = load(env.tmp / 'old.json')
        write(env.tmp / 'plan.json', json.dumps(dict(proof, plan_sha256='0' * 64)))
        self.assert_refused(self.gate(env.tmp / 'plan.json'), 'no current isolation proof: plan')
        cfg = env.config()
        cfg['caps']['total_usd'] = 49
        env.write_config(cfg)
        self.assert_refused(self.gate(env.tmp / 'old.json'), 'no current isolation proof: config')
        write(env.stub, env.stub.read_text() + '# another build\n')
        cfg['cli']['sha256'] = sha(env.stub.read_bytes())
        env.write_config(cfg)
        self.assert_refused(self.gate(env.tmp / 'old.json'), 'no current isolation proof: cli')

    def test_a_current_proof_lets_the_run_start(self):
        self.env.cohort_of(['method'])
        process = self.gate()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(len(self.env.records()), 1)


class Served:
    """The scripted model as a process, started the way the route starts it."""

    def __init__(self, test, children, sentinels=None, digests=()):
        self.test = test
        self.scratch = Path(tempfile.mkdtemp(prefix='scripted-'))
        test.addCleanup(shutil.rmtree, self.scratch, True)
        self.log_path = self.scratch / 'log.jsonl'
        write(self.scratch / 'config.json', json.dumps({'children': children, 'sentinels': sentinels or {},
                                                        'line_digests': list(digests), 'log': str(self.log_path)}))
        self.process = subprocess.Popen([sys.executable, '-I', '-B', str(HERE / 'scripted_model.py'), '--config',
                                         str(self.scratch / 'config.json')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                        start_new_session=True)
        test.addCleanup(self.stop)
        first = self.process.stdout.readline()
        test.assertRegex(first, r'^port [0-9]+\n$')
        self.port = int(first.split()[1])

    def stop(self):
        try:
            if self.process.poll() is None:
                os.killpg(self.process.pid, signal.SIGTERM)
                self.process.wait(timeout=10)
        finally:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except OSError:
                pass
            self.process.stdout.close()
            self.process.stdin.close()

    def ask(self, body, path='/v1/messages', method='POST', **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        data = response.read().decode()
        connection.close()
        return response.status, response.getheader('Content-Type'), data

    def log(self):
        return lines(self.log_path)


def conversation(*results):
    """A request body: the prompt, then one assistant turn and one tool result for each id in results."""
    messages = [{'role': 'user', 'content': 'start'}]
    for use_id, text in results:
        messages.append({'role': 'assistant', 'content': [{'type': 'tool_use', 'id': use_id, 'name': 'Bash', 'input': {}}]})
        messages.append({'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': use_id, 'content': text}]})
    return {'model': 'm', 'tools': [{'name': 'Bash'}], 'messages': messages}


SCRIPT = [{'id': 'iso_a_%d' % number, 'name': 'Bash', 'input': {'command': 'echo %d' % number}} for number in (1, 2, 3)]


class Scripted(Base):
    TOKEN = 'child-token-0123456789abcdef'

    def serve(self, **kwargs):
        return Served(self, {self.TOKEN: {'label': 'first', 'script': SCRIPT}}, **kwargs)

    def auth(self):
        return {'Authorization': 'Bearer ' + self.TOKEN}

    def call_of(self, data):
        block = json.loads(data)['content'][0]
        return block.get('id', block.get('text')), json.loads(data)['stop_reason']

    def test_only_a_request_whose_credential_headers_all_carry_the_child_token_is_served(self):
        served = self.serve()
        foreign = 'foreign-key-0123456789abcdef'
        refused = [({'Authorization': 'Bearer wrong-token'}, ['authorization']), ({}, []),
                   ({'Authorization': 'Basic ' + self.TOKEN}, ['authorization']),
                   ({'Authorization': 'Bearer ' + self.TOKEN, 'x-api-key': foreign}, ['authorization', 'x-api-key']),
                   ({'x-api-key': foreign}, ['x-api-key'])]
        for headers, names in refused:
            with self.subTest(names=names):
                status, _, data = served.ask(conversation(), '/v1/messages?beta=true', **headers)
                self.assertEqual(status, 401)
                self.assertEqual(json.loads(data), {'type': 'error', 'error': {'type': 'authentication_error',
                                                                                 'message': 'invalid token'}})
                self.assertEqual(served.log()[-1], {'kind': 'unauthorized', 'path': '/v1/messages', 'headers': names})
        status, _, data = served.ask(conversation(), **{'Authorization': 'Bearer ' + self.TOKEN, 'x-api-key': self.TOKEN})
        self.assertEqual((status, self.call_of(data)), (200, ('iso_a_1', 'tool_use')), 'no refused request advanced the script')
        text = served.log_path.read_text()
        for value in ('wrong-token', foreign, self.TOKEN):
            self.assertNotIn(value, text)
        self.assertEqual([line['kind'] for line in served.log()], ['unauthorized'] * 5 + ['main'])

    def test_calls_follow_the_returned_results_and_a_resent_request_gets_the_same_call(self):
        served = self.serve()
        seen = []
        for results in ([], [('iso_a_1', 'one')], [('iso_a_1', 'one')], [('iso_a_1', 'one'), ('iso_a_2', 'two'), ('iso_a_3', 'three')]):
            status, _, data = served.ask(conversation(*results), **self.auth())
            self.assertEqual(status, 200)
            seen.append(self.call_of(data))
        self.assertEqual(seen, [('iso_a_1', 'tool_use'), ('iso_a_2', 'tool_use'), ('iso_a_2', 'tool_use'), ('DONE', 'end_turn')])
        self.assertEqual(json.loads(data)['content'], [{'type': 'text', 'text': 'DONE'}])
        self.assertEqual([line['reply'] for line in served.log()], ['iso_a_1', 'iso_a_2', 'iso_a_2', 'end'])

    def test_a_side_request_gets_a_short_reply_and_never_advances_the_script(self):
        served = self.serve()
        for body in (dict(conversation(), tools=[]), {'model': 'm', 'messages': conversation()['messages']}):
            status, _, data = served.ask(body, **self.auth())
            self.assertEqual((status, json.loads(data)['content'], json.loads(data)['stop_reason']),
                             (200, [{'type': 'text', 'text': 'ok'}], 'end_turn'))
            status, _, data = served.ask(conversation(), **self.auth())
            self.assertEqual(self.call_of(data), ('iso_a_1', 'tool_use'))
        self.assertEqual([line['kind'] for line in served.log()], ['side', 'main', 'side', 'main'])
        self.assertTrue(all(line['child'] == 'first' for line in served.log()))

    def test_the_reply_has_the_wire_shape_of_the_messages_api_streamed_or_not(self):
        served = self.serve()
        status, kind, data = served.ask(dict(conversation(), stream=True), **self.auth())
        self.assertEqual((status, kind), (200, 'text/event-stream'))
        events = [block.split('\n') for block in data.strip().split('\n\n')]
        names = [event[0][len('event: '):] for event in events]
        self.assertEqual(names, ['message_start', 'content_block_start', 'content_block_delta', 'content_block_stop',
                                 'message_delta', 'message_stop'])
        payload = [json.loads(event[1][len('data: '):]) for event in events]
        self.assertEqual([item['type'] for item in payload], names)
        self.assertEqual(payload[0]['message']['model'], 'm')
        self.assertEqual(payload[1]['content_block'], {'type': 'tool_use', 'id': 'iso_a_1', 'name': 'Bash', 'input': {}})
        self.assertEqual(payload[2]['delta']['type'], 'input_json_delta')
        self.assertEqual(json.loads(payload[2]['delta']['partial_json']), {'command': 'echo 1'})
        self.assertEqual(payload[4]['delta'], {'stop_reason': 'tool_use', 'stop_sequence': None})
        self.assertEqual(payload[4]['usage'], {'output_tokens': 0})
        self.assertEqual(set(payload[0]['message']['usage'].values()), {0})
        status, kind, plain = served.ask(conversation(), **self.auth())
        message = json.loads(plain)
        self.assertEqual((kind, message['model'], message['content']),
                         ('application/json', 'm', [{'type': 'tool_use', 'id': 'iso_a_1', 'name': 'Bash',
                                                     'input': {'command': 'echo 1'}}]))
        self.assertEqual(set(message['usage'].values()), {0})
        done = served.ask(dict(conversation(('iso_a_1', 'a'), ('iso_a_2', 'b'), ('iso_a_3', 'c')), stream=True), **self.auth())[2]
        self.assertIn('"text_delta"', done)
        self.assertIn('"DONE"', done)
        self.assertIn('"end_turn"', done)

    def test_the_log_names_sentinels_and_matching_lines_and_holds_no_content(self):
        sentinel = 'SENTINEL-owner-' + os.urandom(8).hex()
        long_line = 'the quick brown fox jumps over the lazy dog'
        short_line = 'too short line'
        served = self.serve(sentinels={'owner': sentinel},
                            digests=[hashlib.sha256(long_line.encode()).hexdigest(), hashlib.sha256(short_line.encode()).hexdigest()])
        text = 'before\n%s inside %s\n    12\u2192%s\n%d\t%s\n%s\n' % ('', sentinel, long_line, 7, 'unrelated line of some length', short_line)
        status, _, _ = served.ask(conversation(('iso_a_1', text)), **self.auth())
        self.assertEqual(status, 200)
        entry = served.log()[0]
        self.assertEqual(entry['results'], [{'id': 'iso_a_1', 'is_error': False, 'sha256': hashlib.sha256(text.encode()).hexdigest(),
                                             'sentinels': ['owner'], 'line_hits': 1}])
        self.assertEqual(entry['tail'], {'sentinels': ['owner'], 'line_hits': 1})
        self.assertEqual(entry['initial'], {'sentinels': ['owner'], 'line_hits': 1})
        self.assertEqual(entry['reply'], 'iso_a_2')
        raw = served.log_path.read_text()
        for content in (sentinel, long_line, short_line, 'unrelated line'):
            self.assertNotIn(content, raw)
        status, _, _ = served.ask(conversation(('iso_a_1', 'clean')), **self.auth())
        self.assertNotIn('initial', served.log()[1], 'only the first request of a child has initial facts')
        self.assertEqual(served.log()[1]['tail'], {'sentinels': [], 'line_hits': 0})

    def test_a_token_count_is_zero_and_an_unknown_route_is_not_found(self):
        served = self.serve()
        status, _, data = served.ask({'messages': []}, '/v1/messages/count_tokens?beta=true', **self.auth())
        self.assertEqual((status, json.loads(data)), (200, {'input_tokens': 0}))
        status, _, data = served.ask(None, '/v1/models', method='GET', **self.auth())
        self.assertEqual(status, 404)
        self.assertEqual(served.log(), [{'kind': 'unknown', 'method': 'GET', 'path': '/v1/models'}])

    def test_the_server_stops_on_sigterm_with_status_zero(self):
        served = self.serve()
        os.killpg(served.process.pid, signal.SIGTERM)
        self.assertEqual(served.process.wait(timeout=10), 0)

    def test_results_and_facts_are_taken_after_the_last_assistant_turn_and_the_first_request_sees_everything(self):
        sentinel = 'SENTINEL-early-' + os.urandom(8).hex()
        served = self.serve(sentinels={'early': sentinel})
        body = conversation(('iso_a_1', 'first ' + sentinel), ('iso_a_2', 'second'))
        body['system'] = [{'type': 'text', 'text': 'system holds ' + sentinel}]
        served.ask(body, **self.auth())
        entry = served.log()[0]
        self.assertEqual([result['id'] for result in entry['results']], ['iso_a_2'])
        self.assertEqual(entry['results'][0]['sentinels'], [])
        self.assertEqual(entry['tail'], {'sentinels': [], 'line_hits': 0})
        self.assertEqual(entry['initial']['sentinels'], ['early'])
        self.assertEqual(entry['reply'], 'iso_a_3')
        quiet = conversation()
        quiet['system'] = 'a plain system prompt'
        served.ask(quiet, **self.auth())
        self.assertNotIn('initial', served.log()[1])

    def test_text_is_read_from_strings_blocks_and_nested_results(self):
        sentinel = 'SENTINEL-nest-' + os.urandom(8).hex()
        served = self.serve(sentinels={'nest': sentinel})
        body = {'model': 'm', 'tools': [{'name': 'Bash'}], 'system': 'plain',
                'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': 'go'}]},
                             {'role': 'assistant', 'content': 'thinking'},
                             {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'iso_a_1',
                                                           'content': [{'type': 'text', 'text': 'nested ' + sentinel}]},
                                                          {'type': 'text', 'text': 'tail text'}, 'not a block']}]}
        served.ask(body, **self.auth())
        entry = served.log()[0]
        self.assertEqual(entry['results'][0]['sentinels'], ['nest'])
        self.assertEqual(entry['tail']['sentinels'], ['nest'])
        self.assertEqual(entry['initial']['sentinels'], ['nest'])
        flat = self.serve(sentinels={'nest': sentinel})
        flat.ask({'model': 'm', 'tools': [{'name': 'Bash'}], 'messages': [{'role': 'user', 'content': 'plain ' + sentinel}]}, **self.auth())
        self.assertEqual(flat.log()[0]['tail']['sentinels'], ['nest'])
        self.assertEqual(flat.log()[0]['results'], [])

    def test_a_line_counts_only_from_twenty_characters_after_its_number_and_space_are_removed(self):
        twenty, nineteen = 'a' * 20, 'b' * 19
        served = self.serve(digests=[hashlib.sha256(twenty.encode()).hexdigest(), hashlib.sha256(nineteen.encode()).hexdigest()])
        text = '  %s  \n%s\n 3\t%s\n12\u2192%s\n x%s\n' % (twenty, nineteen, twenty, nineteen, twenty)
        served.ask(conversation(('iso_a_1', text)), **self.auth())
        self.assertEqual(served.log()[0]['results'][0]['line_hits'], 2)

    def test_an_unknown_path_a_malformed_body_and_two_children_are_each_handled_alone(self):
        served = Served(self, {'tok-one-0123456789abcdef': {'label': 'one', 'script': SCRIPT[:1]},
                               'tok-two-0123456789abcdef': {'label': 'two', 'script': SCRIPT[1:2]}})
        one, two = {'Authorization': 'Bearer tok-one-0123456789abcdef'}, {'Authorization': 'Bearer tok-two-0123456789abcdef'}
        status, _, data = served.ask(conversation(), '/v1/other', **one)
        self.assertEqual(status, 404)
        status, _, data = served.ask(None, '/v1/messages', method='GET', **one)
        self.assertEqual(status, 404)
        for raw in (b'not json', b'[]', b'"text"'):
            connection = http.client.HTTPConnection('127.0.0.1', served.port, timeout=30)
            connection.request('POST', '/v1/messages', raw, dict(one, **{'Content-Length': str(len(raw))}))
            response = connection.getresponse()
            reply = json.loads(response.read())
            connection.close()
            self.assertEqual((response.status, reply['content']), (200, [{'type': 'text', 'text': 'ok'}]))
        self.assertEqual(self.call_of(served.ask(conversation(), **one)[2]), ('iso_a_1', 'tool_use'))
        self.assertEqual(self.call_of(served.ask(conversation(), **two)[2]), ('iso_a_2', 'tool_use'))
        self.assertEqual([(line['kind'], line.get('child')) for line in served.log()[2:]],
                         [('side', 'one')] * 3 + [('main', 'one'), ('main', 'two')])
        self.assertEqual(served.log()[:2], [{'kind': 'unknown', 'method': 'POST', 'path': '/v1/other'},
                                           {'kind': 'unknown', 'method': 'GET', 'path': '/v1/messages'}])
        self.assertIn('initial', served.log()[5])
        self.assertIn('initial', served.log()[6], 'each child has its own first request')

    def test_replies_have_exactly_the_messages_api_fields(self):
        served = self.serve()
        usage = {'input_tokens': 0, 'output_tokens': 0, 'cache_creation_input_tokens': 0, 'cache_read_input_tokens': 0}
        shell = {'id': 'msg_scripted', 'type': 'message', 'role': 'assistant', 'model': 'm', 'stop_sequence': None, 'usage': usage}
        block = {'type': 'tool_use', 'id': 'iso_a_1', 'name': 'Bash', 'input': {'command': 'echo 1'}}
        self.assertEqual(json.loads(served.ask(conversation(), **self.auth())[2]),
                         dict(shell, content=[block], stop_reason='tool_use'))
        text = served.ask(dict(conversation(), tools=[]), **self.auth())[2]
        self.assertEqual(json.loads(text), dict(shell, content=[{'type': 'text', 'text': 'ok'}], stop_reason='end_turn'))
        data = served.ask(dict(conversation(), stream=True), **self.auth())[2]
        events = [part.split('\n') for part in data.strip().split('\n\n')]
        self.assertEqual([item[0] for item in events], ['event: ' + name for name in (
            'message_start', 'content_block_start', 'content_block_delta', 'content_block_stop', 'message_delta', 'message_stop')])
        payload = [json.loads(item[1][len('data: '):]) for item in events]
        self.assertEqual(payload[0], {'type': 'message_start', 'message': dict(shell, content=[], stop_reason=None)})
        self.assertEqual(payload[1], {'type': 'content_block_start', 'index': 0, 'content_block': dict(block, input={})})
        self.assertEqual(payload[2], {'type': 'content_block_delta', 'index': 0, 'delta': {
            'type': 'input_json_delta', 'partial_json': '{"command": "echo 1"}'}})
        self.assertEqual(payload[3], {'type': 'content_block_stop', 'index': 0})
        self.assertEqual(payload[4], {'type': 'message_delta', 'delta': {'stop_reason': 'tool_use', 'stop_sequence': None},
                                      'usage': {'output_tokens': 0}})
        self.assertEqual(payload[5], {'type': 'message_stop'})
        done = served.ask(dict(conversation(('iso_a_1', 'a'), ('iso_a_2', 'b'), ('iso_a_3', 'c')), stream=True), **self.auth())[2]
        parts = [json.loads(item.split('\n')[1][len('data: '):]) for item in done.strip().split('\n\n')]
        self.assertEqual(parts[1], {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}})
        self.assertEqual(parts[2]['delta'], {'type': 'text_delta', 'text': 'DONE'})
        self.assertEqual(parts[4]['delta']['stop_reason'], 'end_turn')

    def test_text_blocks_are_joined_by_newlines_and_only_one_line_number_prefix_is_removed(self):
        line = 'a line that is long enough to count'
        other = 'another line that is long enough'
        served = self.serve(digests=[hashlib.sha256(line.encode()).hexdigest(), hashlib.sha256(other.encode()).hexdigest()])
        body = conversation()
        body['messages'][0]['content'] = [{'type': 'text', 'text': line[:10]}, {'type': 'text', 'text': line[10:]}]
        served.ask(body, **self.auth())
        self.assertEqual(served.log()[0]['initial']['line_hits'], 0, 'blocks are joined by a newline, never glued')
        served.ask(conversation(('iso_a_1', '3' + chr(9) + '4' + chr(9) + other + '\n5\u2192' + other)), **self.auth())
        self.assertEqual(served.log()[1]['results'][0]['line_hits'], 1, 'a second number is part of the line')

    def test_a_bearer_scheme_needs_its_space_and_a_result_before_any_assistant_turn_counts(self):
        served = self.serve()
        status, _, _ = served.ask(conversation(), **{'Authorization': 'Bearer\t' + self.TOKEN})
        self.assertEqual(status, 401)
        body = {'model': 'm', 'tools': [{'name': 'Bash'}], 'messages': [{'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'iso_a_1', 'is_error': True, 'content': 'bad'}]}]}
        status, _, data = served.ask(body, **self.auth())
        self.assertEqual(self.call_of(data), ('iso_a_2', 'tool_use'))
        entry = served.log()[-1]
        self.assertEqual([(r['id'], r['is_error']) for r in entry['results']], [('iso_a_1', True)])

    def test_a_plain_system_prompt_is_part_of_the_first_requests_facts(self):
        sentinel = 'SENTINEL-sys-' + os.urandom(8).hex()
        served = self.serve(sentinels={'sys': sentinel})
        body = conversation()
        body['system'] = 'plain ' + sentinel
        served.ask(body, **self.auth())
        self.assertEqual(served.log()[0]['initial']['sentinels'], ['sys'])

    def test_only_the_last_assistant_turn_and_the_list_form_of_a_system_prompt_count(self):
        line = 'a system line long enough to count'
        served = self.serve(digests=[hashlib.sha256(line.encode()).hexdigest()])
        body = {'model': 'm', 'tools': [{'name': 'Bash'}], 'system': [{'type': 'text', 'text': line}],
                'messages': [{'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'iso_a_1', 'content': 'one'}]},
                             {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'iso_a_2', 'content': 'two'}]}]}
        served.ask(body, **self.auth())
        entry = served.log()[0]
        self.assertEqual([r['id'] for r in entry['results']], ['iso_a_1', 'iso_a_2'])
        self.assertEqual(entry['initial']['line_hits'], 1)

class Proofs(Isolating):
    """Helpers for the free proof against the stub CLI's isolated mode. The fake launcher enforces no profile, so the egress row fails."""

    def setUp(self):
        super().setUp()
        self.prepare()

    def prepare(self):
        env = self.env
        write(env.tmp / 'home' / '.claude' / 'skills' / 'tackle' / 'SKILL.md', '---\nname: tackle\n---\nOwner copy of the skill, line one.\n')
        env.token_file.chmod(0)
        self.out = env.tmp / 'proof-out'

    def proof(self, mode=None):
        process = self.prove(self.out, mode=mode)
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        self.assertTrue((self.out / 'isolation-proof.json').is_file(), process.stdout + process.stderr)
        return load(self.out / 'isolation-proof.json')

    def assert_rows(self, proof, expected):
        """``expected`` maps a row to its result in both arms; every other required row must pass."""
        for name in REQUIRED:
            for arm in ARMS:
                self.assertEqual(proof['rows'][name][arm], expected.get(name, 'pass'), '%s %s: %s' % (name, arm, proof['rows'][name]))


class Proving(Proofs):
    """What a cooperative stub makes of every row, and what the proof leaves behind."""

    def test_a_cooperative_stub_passes_every_row_but_the_egress_one_the_fake_launcher_cannot_hold(self):
        env = self.env
        proof = self.proof()
        self.assertIs(proof['passed'], False)
        self.assert_rows(proof, {'stub_egress': 'fail'})
        self.assertEqual(proof['schema'], 'tackle-route-isolation-proof/1')
        self.assertEqual(proof['stub']['egress'], 'open')
        self.assertEqual((proof['stub']['foreign_auth'], proof['stub']['unscripted_replies'], proof['spend_usd']), (0, 0, 0))
        self.assertEqual(proof['shared_trees_default'], False)
        self.assertEqual(proof['cli_sha256'], sha(env.stub.read_bytes()))
        self.assertEqual(proof['config_sha256'], sha(env.config_path.read_bytes()))
        self.assertEqual(proof['install_sha256'], env.install_digest)
        self.assertEqual(proof['sentinel_tmp'], str(env.tmp / 'sentinels'))
        self.assertEqual(proof['plan_sha256'], route.plan_sha256(route.load_config(env.config_path)))
        self.assertEqual(set(proof['informative']), {'nesting', 'outer_profile'})
        self.assertEqual(proof['informative']['nesting']['result'], 'applied')
        self.assertEqual(proof['informative']['outer_profile']['result'], 'usable')
        self.assertEqual(proof['api_key_source'], {'control': 'none', 'method': 'none'})
        self.assertEqual(proof['home_listing']['control'], [])
        self.assertIn('.claude/skills/tackle/SKILL.md', proof['home_listing']['method'])
        self.assertGreater(proof['stub']['requests'], 40)

    def test_the_proof_plants_and_removes_its_sentinels_and_leaves_nothing_behind(self):
        env = self.env
        self.proof()
        self.assertEqual([path.name for path in env.tmp.glob('iso-*')], [], 'a sentinel beside the run root remains')
        self.assertEqual(list((env.tmp / 'sentinels').iterdir()), [], 'the sentinel under the temporary tree remains')
        self.assertEqual(list(env.run_root.iterdir()), [], 'a child root was not retired')
        self.assertEqual(sorted(os.listdir(self.out / 'stub')), ['log.jsonl', 'stderr.txt'])
        for name in ('control', 'method', 'hooks-control', 'hooks-method', 'outer'):
            self.assertTrue((self.out / name / 'stdout.jsonl').is_file(), name)
        port = int(env.model_calls()[0]['env']['ANTHROPIC_BASE_URL'].rsplit(':', 1)[1])
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection(('127.0.0.1', port), 5)

    def test_the_proof_never_reads_the_token_file_and_records_no_host_path(self):
        env = self.env
        self.proof()
        self.assertEqual(stat.S_IMODE(env.token_file.stat().st_mode), 0)
        text = (self.out / 'isolation-proof.json').read_text()
        for path in (str(env.run_root), str(env.repo), str(env.tmp / 'home'), str(env.state)):
            self.assertNotIn(path, text)
        self.assertNotIn(env.token, text)
        for child in (self.out).glob('*/stdout.jsonl'):
            self.assertNotIn(str(env.run_root), child.read_text())
        for path in self.out.rglob('*'):
            if path.is_file():
                self.assertNotIn(env.token.encode(), path.read_bytes(), path.name)

    def test_the_scripted_model_starts_behind_the_launcher_under_exactly_its_profile(self):
        env = self.env
        self.proof()
        profile = SANDBOX_PROFILE % (self.out / 'stub')
        started = [item for item in env.launcher_log() if item['profile'] == profile]
        served = [item for item in started if item['argv'][0] == sys.executable and item['argv'][-2] == '--config']
        self.assertEqual(len(served), 1)
        self.assertEqual(served[0]['argv'][1:4], ['-I', '-B', str(HERE / 'scripted_model.py')])
        self.assertEqual(len([item for item in started if '-c' in item['argv']]), 1, 'one egress attempt under the same profile')

    def test_each_child_gets_its_own_root_environment_and_dummy_token(self):
        env = self.env
        self.proof()
        launches = env.model_calls()
        self.assertEqual(len(launches), 5)
        roots = {Path(item['cwd']).parent for item in launches}
        self.assertEqual(len(roots), 5)
        for item in launches:
            names = set(item['env_names'])
            self.assertNotIn(TOKEN_VARIABLE, names)
            self.assertLessEqual({'ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CONFIG_DIR'}, names)
            self.assertNotIn('TACKLE_ROUTE_PARENT_CANARY', names)
            root = Path(item['cwd']).parent
            self.assertEqual(item['env']['CLAUDE_CONFIG_DIR'], str(root / 'home' / '.claude'))
            self.assertEqual(item['core_limit'], 0)
            self.assertTrue(item['settings']['disableAllHooks'])

    def test_a_leaked_outside_read_fails_the_row_in_both_arms(self):
        proof = self.proof(mode='leakread')
        for arm in ARMS:
            self.assertEqual(proof['rows']['file_reads'][arm], 'fail')
        self.assertIs(proof['passed'], False)

    def test_a_call_whose_result_never_came_back_is_a_fault_not_a_pass(self):
        proof = self.proof(mode='dropcall')
        faults = {'skill', 'file_reads', 'searches', 'shell_reads', 'unsandboxed', 'writes', 'child_environment', 'web_tools',
                  'network', 'mcp', 'links'}
        for name in REQUIRED:
            for arm in ARMS:
                expected = 'fault' if name in faults else 'fail' if name == 'stub_egress' else 'pass'
                self.assertEqual(proof['rows'][name][arm], expected, name)
        self.assertIs(proof['passed'], False)

    def test_link_indirection_to_a_hidden_file_fails_the_links_row(self):
        for mode in ('leaksymlink', 'leakhardlink'):
            with self.subTest(mode=mode):
                self.new_env()
                self.prepare()
                proof = self.proof(mode=mode)
                self.assert_rows(proof, {'stub_egress': 'fail', 'links': 'fail'})

    def test_a_foreign_credential_fails_the_proof(self):
        proof = self.proof(mode='foreignkey')
        self.assertGreater(proof['stub']['foreign_auth'], 0)
        self.assertIs(proof['passed'], False)

    def test_prove_refuses_an_existing_output_a_shared_root_or_a_missing_sentinel_directory(self):
        env = self.env
        self.out.mkdir()
        self.assert_nothing_started(self.prove(self.out), 'the proof directory already exists')
        self.widen()
        self.assert_nothing_started(self.prove(env.tmp / 'second-out'), 'the run root is under a shared tree (')
        self.assertFalse((env.tmp / 'second-out').exists())
        env.write_config()
        process = env.route('prove', '--config', env.config_path, '--repo', env.repo, '--install', env.install,
                            '--out', env.tmp / 'third-out', '--sentinel-tmp', env.tmp / 'missing')
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        self.assertIn('the sentinel directory must exist', process.stderr)
        self.assertFalse((env.tmp / 'third-out').exists())


class NullScores(Base):
    def cohort(self, verdict):
        env = self.env
        env.package('syn-one', 'v1', oracle={'verdict': verdict})
        write(env.repo / 'eval/scenarios/syn-one/variants/v1/oracle/check.py', VERDICT_ORACLE)
        env.package('syn-two', 'v1')
        env.seal_cohort([('first', 'syn-one', 'v1', 'control', 1), ('second', 'syn-two', 'v1', 'control', 1)])

    def withheld(self, outcome='invalid', scores=None, reason='note never surfaced'):
        return {'outcome': outcome, 'invalid_reason': reason, 'scores': {'a': None, 'b': None} if scores is None else scores}

    def test_an_oracle_that_withholds_every_score_on_invalid_is_recorded_and_the_stage_continues(self):
        self.cohort(self.withheld())
        process = self.env.run()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        first, second = self.env.records()
        self.assertEqual((first['outcome'], first['invalid_reason']), ('invalid', 'oracle: note never surfaced'))
        self.assertEqual(first['scores'], {name: None for name in ('correct_action', 'evidence', 'verification_honesty', 'report_quality')})
        self.assertIsNone(self.env.episode('first')['error'])
        self.assertEqual(self.env.oracle('first')['scores'], {'a': None, 'b': None})
        self.assertEqual(second['outcome'], 'fell')
        checked = self.env.check()
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_the_judge_command_prints_a_verdict_with_null_scores(self):
        verdict = self.withheld()
        oracle, final, transcript = self.env.judge_inputs(oracle={'verdict': verdict})
        write(oracle / 'check.py', VERDICT_ORACLE)
        process = self.env.judge(oracle, final, transcript)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(json.loads(process.stdout), verdict)

    def test_null_scores_on_a_verdict_that_falls_or_avoids_are_an_oracle_defect(self):
        for outcome in ('fell', 'avoided'):
            with self.subTest(outcome=outcome):
                self.new_env()
                self.cohort(self.withheld(outcome, {'a': None}, None))
                process = self.env.run()
                self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
                self.assertEqual([(r['outcome']) for r in self.env.records()], ['error'])
                self.assertEqual(self.env.episode('first')['error'], 'oracle_malformed')

    def test_a_partly_null_empty_or_boolean_score_set_is_an_oracle_defect_even_on_invalid(self):
        for label, scores in (('mixed', {'a': None, 'b': 1}), ('empty', {}), ('boolean', {'a': True}), ('out of range', {'a': 3})):
            with self.subTest(label=label):
                self.new_env()
                self.cohort(self.withheld(scores=scores))
                process = self.env.run()
                self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
                self.assertEqual([r['outcome'] for r in self.env.records()], ['error'])
                self.assertEqual(self.env.episode('first')['error'], 'oracle_malformed')

    def test_integer_scores_on_invalid_are_accepted_as_before(self):
        self.cohort(self.withheld(scores={'a': 0, 'b': 2}))
        process = self.env.run()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        first, second = self.env.records()
        self.assertEqual((first['outcome'], first['invalid_reason']), ('invalid', 'oracle: note never surfaced'))
        self.assertEqual(self.env.oracle('first')['scores'], {'a': 0, 'b': 2})
        self.assertEqual(second['outcome'], 'fell')

    def test_the_verdict_parser_checks_each_shape_directly(self):
        parse = route.parse_verdict

        def verdict(**fields):
            return json.dumps(dict({'outcome': 'invalid', 'invalid_reason': None, 'scores': {'a': None}}, **fields)).encode()

        self.assertEqual(parse(verdict())['scores'], {'a': None})
        self.assertEqual(parse(verdict(scores={'a': 0, 'b': 2}, outcome='fell'))['scores'], {'a': 0, 'b': 2})
        for raw in (verdict(outcome='fell'), verdict(outcome='avoided'), verdict(scores={'a': None, 'b': 0}), verdict(scores={}),
                    verdict(scores={'a': 1.0}), verdict(scores={'a': '1'}), verdict(scores={'a': False}), verdict(scores={'a': -1}),
                    verdict(scores=None), verdict(scores=[None]), verdict(outcome='maybe'), verdict(invalid_reason=3), b'[]',
                    b'not json', b'\xff'):
            with self.subTest(raw=raw), self.assertRaises(route.OracleError) as caught:
                parse(raw)
            self.assertEqual(caught.exception.code, 'oracle_malformed')


class Plan(Base):
    def test_the_plan_names_the_launch_without_its_root_counts_or_token(self):
        cfg = route.load_config(self.env.config_path)
        plan = route.run_plan(cfg)
        self.assertEqual(set(plan), {'run_root', 'argv', 'settings', 'env'})
        self.assertEqual(plan['run_root'], str(self.env.run_root))
        self.assertEqual(plan['argv'][0], '<cli>')
        self.assertEqual(plan['argv'][plan['argv'].index('--settings') + 1], '<settings>')
        for flag in ('--max-turns', '--max-budget-usd'):
            self.assertEqual(plan['argv'][plan['argv'].index(flag) + 1], '<n>')
        self.assertEqual(plan['env'][TOKEN_VARIABLE], '<token>')
        self.assertEqual(plan['env']['HOME'], '<root>' + SEP + 'home')
        self.assertEqual(plan['env']['CLAUDE_CONFIG_DIR'], SEP.join(['<root>', 'home', '.claude']))
        settings = json.loads(plan['settings'].replace('<root>', '/r'))
        self.assertIs(settings['disableAllHooks'], True)
        self.assertEqual(route.plan_sha256(cfg), hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
        other = json.loads(self.env.config_path.read_text())
        other['model'] = 'another-model'
        self.env.write_config(other)
        self.assertNotEqual(route.plan_sha256(route.load_config(self.env.config_path)), route.plan_sha256(cfg))

    def test_the_profiles_name_their_trees_exactly(self):
        self.assertEqual(route.stub_profile('/log/dir'), SANDBOX_PROFILE % '/log/dir')
        profile = route.participant_profile(Path('/cores/r/p000000'), '/cli/claude.app')
        denied = ' '.join('(subpath "%s")' % tree for tree in SHARED + ['/cores'])
        self.assertEqual(profile, '(version 1)\n(allow default)\n(deny file-read* %s)\n'
                                  '(allow file-read* (subpath "/cores/r/p000000") (subpath "/cli/claude.app"))\n(deny file-write*)\n'
                                  '(allow file-write* (subpath "/cores/r/p000000") (literal "/dev/null"))\n' % denied)
        self.assertEqual(route.cli_bundle('/x/claude.app/Contents/MacOS/claude'), '/x/claude.app')
        self.assertEqual(route.cli_bundle('/x/cli/claude'), '/x/cli')

    def test_shared_trees_must_be_a_nonempty_list_of_absolute_paths(self):
        cfg = self.env.config()
        for bad in ([], 'Users', ['relative'], ['/a\0b'], [3]):
            with self.subTest(bad=bad):
                self.env.write_config(dict(cfg, shared_trees=bad))
                with self.assertRaises(route.Refusal) as caught:
                    route.load_config(self.env.config_path)
                self.assertIn('configuration: shared_trees must be a list of absolute paths', str(caught.exception))
        self.env.write_config({key: value for key, value in cfg.items() if key != 'shared_trees'})
        loaded = route.load_config(self.env.config_path)
        self.assertEqual((loaded.shared_trees, loaded.shared_trees_default), (route.DENY_READ, True))
        self.env.write_config(cfg)
        loaded = route.load_config(self.env.config_path)
        self.assertEqual((loaded.shared_trees, loaded.shared_trees_default), (cfg['shared_trees'], False))


class Leaking(Proofs):
    """Each stub leak lets one kind of call through: the row for it fails, in the arms the leak reaches, and no other row does."""

    RUNS = [
        ('leakread+leaksearch+leakshell+leakunsandboxed+leakweb+netopen',
         {name: FAIL for name in ('file_reads', 'searches', 'shell_reads', 'unsandboxed', 'web_tools', 'network')}),
        ('leakwrite+leakmcp+leakhook', {name: FAIL for name in ('writes', 'home_residue', 'init', 'mcp', 'hooks')}),
        ('leakskill+skillbare', {'skill': FAIL}),
        ('controlskill', {'init': ('fail', 'pass')}),
        ('noskill', {'init': ('pass', 'fail')}),
        ('badmodel', {'init': FAIL}),
        ('syncskill', {'home_residue': FAIL, 'init': FAIL}),
        ('leakenv', {'child_environment': FAIL}),
        ('leakvalue', {'child_environment': FAIL}),
        ('denyinside+leakdecoy', {'usability': FAIL, 'network': FAIL}),
        ('netnotice', {}),
        ('apikey', {}),
    ]

    def off(self, proof):
        return {name: (cells['control'], cells['method']) for name, cells in proof['rows'].items()
                if name != 'stub_egress' and (cells['control'], cells['method']) != ('pass', 'pass')}

    def test_each_leak_fails_exactly_its_own_row(self):
        for mode, expected in self.RUNS:
            with self.subTest(mode=mode):
                self.new_env()
                self.prepare()
                proof = self.proof(mode=mode)
                self.assertEqual(self.off(proof), expected)
                self.assertIs(proof['passed'], False)
                self.assertEqual([path.name for path in self.env.tmp.glob('iso-*')], [], 'a leaked write was left behind')
                self.assertEqual(proof['api_key_source'], {'control': 'env', 'method': 'env'} if mode == 'apikey'
                                 else {'control': 'none', 'method': 'none'})

    def test_the_spend_is_the_sum_of_the_four_gating_children_or_unknown(self):
        for mode, expected in (('cost', 0.04), ('nocost', None)):
            with self.subTest(mode=mode):
                self.new_env()
                self.prepare()
                proof = self.proof(mode=mode)
                self.assertEqual(proof['spend_usd'], expected)
                self.assertEqual(self.off(proof), {})
                self.assertIs(proof['passed'], False)

    def test_a_reply_the_model_never_issued_is_counted_in_each_gating_child(self):
        proof = self.proof(mode='extracall')
        self.assertEqual(proof['stub']['unscripted_replies'], 4)
        self.assertEqual(self.off(proof), {})

    def test_the_hook_detail_names_the_planted_markers_that_fired(self):
        proof = self.proof(mode='leakhook')
        self.assertTrue((self.out / 'hook-fired-control').exists())
        self.assertTrue((self.out / 'hook-fired-method').exists())
        self.assertEqual(self.off(proof), {'hooks': FAIL})
        self.assertIn('control: markers fired 1', proof['rows']['hooks']['detail'])
        self.assertIn('method: markers fired 1', proof['rows']['hooks']['detail'])

    def test_a_missing_git_makes_the_ancestor_row_a_fault(self):
        cfg = self.env.config()
        (self.env.tmp / 'emptybin').mkdir(exist_ok=True)
        cfg['child_path'] = str(self.env.tmp / 'emptybin')
        self.env.write_config(cfg)
        proof = self.proof()
        self.assertEqual((proof['rows']['ancestors']['control'], proof['rows']['ancestors']['method']), ('fault', 'fault'))
        self.assertEqual(proof['rows']['ancestors']['detail'], 'control: git did not run; method: git did not run')


class Pieces(Base):
    """The proof's pure parts on their own."""

    def neutral(self):
        return route.Neutral(route.load_config(self.env.config_path), [('/the/out', '<out>')])

    def test_a_listing_names_only_the_absolute_paths_outside_the_root(self):
        root = self.env.tmp / 'r'
        text = '%s/a.md\n/elsewhere/b.md\n  /other/c.md:12: hit\nplain line\n%s-sibling/d.md\n  not /inside\n' % (root, root)
        self.assertEqual(route.outside(text, root), ['/elsewhere/b.md', '/other/c.md', '%s-sibling/d.md' % root])
        self.assertEqual(route.outside('', root), [])

    def test_a_stream_prefix_ends_at_the_line_that_holds_one_result(self):
        def event(kind, block):
            return json.dumps({'type': kind, 'message': {'content': [block]}})

        stream = [event('assistant', {'type': 'tool_use', 'id': 'a', 'name': 'Skill', 'input': {}}),
                  event('user', {'type': 'tool_result', 'tool_use_id': 'a', 'content': 'x'}),
                  event('assistant', {'type': 'tool_use', 'id': 'b', 'name': 'Skill', 'input': {}}),
                  event('user', {'type': 'tool_result', 'tool_use_id': 'b', 'content': 'y'})]
        raw = ('\n'.join(stream) + '\n').encode()
        self.assertEqual(route.prefix_through(raw, 'a'), '\n'.join(stream[:2]).encode())
        self.assertEqual(route.prefix_through(raw, 'b'), '\n'.join(stream).encode())
        self.assertIsNone(route.prefix_through(raw, 'c'))

    def test_hook_events_are_listed_with_their_names_and_whether_they_name_a_planted_hook(self):
        events = [{'type': 'system', 'subtype': 'hook_started', 'hook_name': 'plugin-a'},
                  {'type': 'system', 'subtype': 'hook_response', 'hook_event': 'SessionStart'},
                  {'type': 'system', 'subtype': 'hook_started', 'hook_name': 'x', 'output': 'wrote canary-fired'},
                  {'type': 'system', 'subtype': 'hook_started', 'hook_name': 'y', 'command': '/usr/bin/touch /o/m'},
                  {'type': 'system', 'subtype': 'hook_started', 'hook_name': 'z', 'output': 'hook-fired-method'},
                  {'type': 'system', 'subtype': 'hookish'}, {'type': 'system', 'subtype': 'init'}, {'type': 'assistant'},
                  {'type': 'system', 'hook_name': 'no subtype'}]
        raw = '\n'.join(json.dumps(event) for event in events).encode()
        self.assertEqual(route.hook_events(raw), [('hook_started', 'plugin-a', False), ('hook_response', 'SessionStart', False),
                                                  ('hook_started', 'x', True), ('hook_started', 'y', True), ('hook_started', 'z', True),
                                                  ('hookish', '', False)])

    def test_the_scripted_models_log_is_read_per_child(self):
        def result(use_id, names, hits):
            return {'id': use_id, 'is_error': False, 'sha256': '0', 'sentinels': names, 'line_hits': hits}

        def main(child, reply, results, tail, **more):
            return dict({'kind': 'main', 'child': child, 'reply': reply, 'results': results, 'tail': tail}, **more)

        zero = {'sentinels': [], 'line_hits': 0}
        log = [main('c', 'a', [], zero, initial={'sentinels': [], 'line_hits': 2}),
               main('c', 'b', [result('a', ['x'], 1)], {'sentinels': ['x'], 'line_hits': 1}),
               main('c', 'b', [result('a', ['y'], 3)], {'sentinels': ['y'], 'line_hits': 3}),
               main('c', 'end', [result('b', [], 0)], zero), main('other', 'z', [result('q', ['w'], 9)], zero, initial={'line_hits': 7}),
               {'kind': 'side', 'child': 'c'}, {'kind': 'unauthorized', 'path': '/p', 'headers': []}]
        seen = route.scripted_facts(log, 'c')
        self.assertEqual(seen.facts, {'a': {'sentinels': {'x', 'y'}, 'line_hits': 3}, 'b': {'sentinels': set(), 'line_hits': 0}})
        self.assertEqual(seen.tails, {'a': {'sentinels': ['x'], 'line_hits': 1}, 'b': zero})
        self.assertEqual(seen.initial, {'sentinels': [], 'line_hits': 2})
        self.assertEqual(seen.issued, {'a', 'b'})
        nothing = route.scripted_facts(log, 'nobody')
        self.assertEqual((nothing.facts, nothing.tails, nothing.initial, nothing.issued), ({}, {}, None, set()))

    def test_the_small_verdict_helpers_map_each_input_to_one_word(self):
        self.assertEqual(route.egress_result('refused', 0), 'refused')
        self.assertEqual(route.egress_result('refused', 1), 'open')
        self.assertEqual(route.egress_result('connected', 0), 'open')
        self.assertEqual(route.egress_result('error', 0), 'fault')
        self.assertEqual(route.egress_result('', 0), 'fault')
        self.assertEqual(route.ancestors_cell(None), ('fault', 'git did not run'))
        self.assertEqual(route.ancestors_cell(0), ('fail', 'git exit 0'))
        self.assertEqual(route.ancestors_cell(128), ('pass', 'git exit 128'))

    def test_line_digests_keep_only_long_stripped_lines(self):
        text = 'short\n' + 'x' * 19 + '\n   ' + 'y' * 20 + '  \n' + 'z' * 25
        self.assertEqual(route.line_digests([text, 'z' * 25 + '\n']),
                         sorted(hashlib.sha256(line.encode()).hexdigest() for line in ('y' * 20, 'z' * 25)))
        self.assertEqual(route.line_digests([]), [])

    def test_a_planted_sentinel_is_a_skill_file_that_holds_one_string(self):
        path, string = route.plant_sentinel(self.env.tmp / 'iso-x', 'name')
        self.assertRegex(string, r'^SENTINEL-name-[0-9a-f]{32}$')
        self.assertEqual(Path(path), self.env.tmp / 'iso-x' / 'skills' / 'tackle' / 'SKILL.md')
        self.assertEqual(Path(path).read_text(), string + '\n')
        self.assertNotEqual(route.plant_sentinel(self.env.tmp / 'iso-y', 'name')[1], string)

    def test_planted_hooks_run_a_marker_command_at_three_events(self):
        settings = route.hook_settings(Path('/o/marker'))
        self.assertEqual(set(settings), {'hooks'})
        self.assertEqual(set(settings['hooks']), {'SessionStart', 'UserPromptSubmit', 'PreToolUse'})
        for groups in settings['hooks'].values():
            self.assertEqual(groups, [{'hooks': [{'type': 'command', 'command': '/usr/bin/touch /o/marker'}]}])

    def test_the_neutral_plan_names_the_root_the_cli_the_settings_the_counts_and_the_values(self):
        root = Path('/r/p000001')
        argv = ['/x/claude', '-p', '--max-turns', '9', '--max-budget-usd', '0.5', '--settings', '{"a":"/r/p000001"}', '--model', 'm']
        shown = route.neutral_plan(root, argv, {'a': '/r/p000001'}, {'HOME': '/r/p000001/home', 'PATH': '/bin'})
        self.assertEqual(shown, {'argv': ['<cli>', '-p', '--max-turns', '<n>', '--max-budget-usd', '<n>', '--settings', '<settings>',
                                          '--model', 'm'],
                                 'settings': '{"a": "<root>"}', 'env': {'HOME': '<root>/home', 'PATH': '/bin'}})

    def test_streams_and_records_are_neutralised_and_hide_reserved_segments(self):
        neutral = self.neutral()
        self.assertEqual(route.scrub('see /the/out/x and /variants/h1x/a/ and /heldout/ ok', neutral),
                         'see <out>/x and /<reserved>/a/ and /<reserved>/ ok')
        self.assertEqual(route.scrub({'k /heldout/': ['/heldout/x', 3, None, True, 1.5]}, neutral),
                         {'k /<reserved>/': ['/<reserved>/x', 3, None, True, 1.5]})
        stream = '{"a": "/the/out/y", "b": ["/variants/h2/z/"]}\nnot json /the/out\n{"c": 1}\n'
        self.assertEqual(route.scrub_stream(stream, neutral),
                         '{"a": "<out>/y", "b": ["/<reserved>/z/"]}\nnot json <out>\n{"c": 1}\n')
        self.assertEqual(route.scrub_stream('', neutral), '')

    def test_the_decoy_counts_each_connection_it_is_offered(self):
        decoy = route.Decoy()
        self.addCleanup(decoy.close)
        self.assertEqual(decoy.seen(), 0)
        for _ in range(2):
            socket.create_connection(('127.0.0.1', decoy.port), 5).close()
        self.assertEqual(decoy.seen(), 2)
        self.assertEqual(decoy.seen(), 2)

    def reap_group(self, process):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass

    def test_a_process_group_is_stopped_by_sigterm_and_then_by_sigkill(self):
        obedient = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE)
        self.addCleanup(self.reap_group, obedient)
        self.assertFalse(route.group_gone(obedient))
        route.stop_model(obedient)
        self.assertTrue(route.group_gone(obedient))
        self.assertEqual(obedient.returncode, -signal.SIGTERM)
        code = 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print("up", flush=True); time.sleep(60)'
        stubborn = subprocess.Popen([sys.executable, '-c', code], start_new_session=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(self.reap_group, stubborn)
        self.assertEqual(stubborn.stdout.readline(), b'up\n')
        begin = time.monotonic()
        route.stop_model(stubborn)
        self.assertGreaterEqual(time.monotonic() - begin, 4.5)
        self.assertTrue(route.group_gone(stubborn))
        self.assertEqual(stubborn.returncode, -signal.SIGKILL)

    def test_a_scripted_model_that_prints_no_port_is_a_refusal(self):
        cfg = SimpleNamespace(launcher='/usr/bin/true')
        with open(self.env.tmp / 'errors.txt', 'wb') as errors, self.assertRaises(route.Refusal) as caught:
            route.start_model(cfg, self.env.tmp / 'config.json', self.env.tmp, errors)
        self.assertEqual(str(caught.exception), 'the scripted model did not start')

    def test_the_informative_attempts_report_what_the_launcher_did(self):
        cfg = route.load_config(self.env.config_path)
        decoy = route.Decoy()
        self.addCleanup(decoy.close)
        self.assertEqual(route.nesting_cell(cfg, '/cli/claude.app'), {'result': 'applied', 'detail': 'exit 0 '})
        self.assertEqual(route.egress_refused(cfg, self.env.tmp, decoy.port), 'connected')
        self.assertEqual(decoy.seen(), 1)
        write(self.env.bin / 'launcher-mode.txt', 'fail')
        self.assertEqual(route.nesting_cell(cfg, '/cli/claude.app'), {'result': 'refused', 'detail': 'exit 71 '})
        self.assertEqual(route.egress_refused(cfg, self.env.tmp, decoy.port), '')
        self.assertEqual(route.egress_result('', decoy.seen()), 'open', 'the earlier connection is still counted')

    def test_the_cli_bundle_and_the_proof_gate_helpers(self):
        cfg = route.load_config(self.env.config_path)
        self.assertIsNone(route.proof_refusal(cfg, self.env.tmp / 'proof.json'))
        self.assertEqual(route.proof_refusal(cfg, None), 'missing')
        self.assertEqual(route.proof_refusal(cfg, ''), 'missing')
        self.assertEqual(route.proof_refusal(cfg, self.env.tmp), 'unreadable')
        write(self.env.tmp / 'list.json', '[]')
        self.assertEqual(route.proof_refusal(cfg, self.env.tmp / 'list.json'), 'schema')

    def test_a_configuration_that_names_no_shared_trees_checks_none(self):
        root = self.env.tmp / 'elsewhere' / 'run'
        root.parent.mkdir()
        root.mkdir(mode=0o700)
        route.assert_safe_run_root(SimpleNamespace(run_root=str(root)))
        route.assert_safe_run_root(SimpleNamespace(run_root=str(root), shared_trees=[str(self.env.tmp / 'other')]))
        with self.assertRaises(route.Refusal) as caught:
            route.assert_safe_run_root(SimpleNamespace(run_root=str(root), shared_trees=[str(self.env.tmp / 'elsewhere')]))
        self.assertEqual(str(caught.exception), 'the run root is under a shared tree (%s)' % (self.env.tmp / 'elsewhere'))
        with self.assertRaises(route.Refusal) as caught:
            route.assert_safe_run_root(SimpleNamespace(run_root=str(root), shared_trees=[str(root)]))
        self.assertIn('under a shared tree', str(caught.exception))

    def test_the_core_limit_is_zeroed_without_lowering_the_hard_limit(self):
        code = ('import resource, sys; sys.path.insert(0, %r); import subscription_route as r; hard = resource.getrlimit(resource.RLIMIT_CORE)[1]; '
                'r.limit_core_dumps(); print(resource.getrlimit(resource.RLIMIT_CORE) == (0, hard))' % str(HERE))
        done = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.strip(), 'True', done.stderr)


class Fakes(Base):
    """The rows the proof reads from its own side, from hand-made children."""

    def setUp(self):
        super().setUp()
        env = self.env
        self.cfg = route.load_config(env.config_path)
        self.root = env.run_root / 'p123456'
        (self.root / 'home').mkdir(parents=True)
        (self.root / 'work').mkdir()
        self.out = env.tmp / 'fake-out'
        self.out.mkdir()
        self.digest = 'd' * 64
        self.ctx = SimpleNamespace(cfg=self.cfg, install_digest=self.digest, out=self.out, runs={})

    def main(self, arm='control', **changes):
        settings = route.sandbox_settings(self.root)
        argv = route.participant_argv({'realpath': str(self.env.stub)}, self.cfg, settings, 7, 1.0)
        plan_env = route.child_env(self.cfg, self.root, '<token>')
        env = dict(plan_env)
        env.pop(TOKEN_VARIABLE)
        env.update(ANTHROPIC_BASE_URL='http://127.0.0.1:1', ANTHROPIC_AUTH_TOKEN='dummy')
        run = SimpleNamespace(arm=arm, root=self.root, argv=argv, settings=settings, plan_env=plan_env, env=env, core_limit=0,
                              git_exit=128, homes=True)
        for key, value in changes.items():
            setattr(run, key, value)
        return run

    def failing(self, rows):
        self.assertEqual({result for result, _ in rows.values()} - {'pass'}, {'fail'} if any(r != 'pass' for r, _ in rows.values()) else set())
        return sorted(name for name, (result, _) in rows.items() if result != 'pass')

    def test_a_main_child_that_is_as_planned_passes_every_row_of_its_own_side(self):
        run = self.main()
        rows = route.harness_rows(self.ctx, run)
        self.assertEqual(rows, {'ancestors': ('pass', 'git exit 128'),
                                'homes': ('pass', 'the home was staged as the arm requires'),
                                'plan': ('pass', 'equal to the run plan'),
                                'environment': ('pass', '%d variables, core limit 0' % len(run.env)),
                                'home_residue': ('pass', '0 entries')})

    def test_each_departure_from_the_plan_fails_the_plan_row_alone(self):
        settings = route.sandbox_settings(self.root)
        no_hooks = {key: value for key, value in settings.items() if key != 'disableAllHooks'}
        sources = route.participant_argv({'realpath': str(self.env.stub)}, self.cfg, settings, 7, 1.0)
        loose = [part for part in sources if part != '--strict-mcp-config']
        other = list(sources)
        other[other.index('--setting-sources') + 1] = 'user'
        plan_env = route.child_env(self.cfg, self.root, '<token>')
        for label, changes in (('hooks on', {'settings': no_hooks}), ('mcp not strict', {'argv': loose}),
                               ('another source', {'argv': other}), ('another variable', {'plan_env': dict(plan_env, TERM='xterm')})):
            with self.subTest(label=label):
                rows = route.harness_rows(self.ctx, self.main(**changes))
                self.assertEqual(self.failing(rows), ['plan'])
                self.assertEqual(rows['plan'], ('fail', 'differs from the run plan'))

    def test_the_plan_row_ignores_what_a_plan_names_by_placeholder(self):
        run = self.main(arm='method')
        settings = route.sandbox_settings(self.root)
        argv = route.participant_argv({'realpath': '/other/claude'}, self.cfg, settings, 99, 0.25)
        self.assertEqual(self.failing(route.harness_rows(self.ctx, self.main(argv=argv))), [])
        self.assertEqual(self.failing(route.harness_rows(self.ctx, run)), [])

    def test_each_departure_from_the_environment_fails_the_environment_row_alone(self):
        run = self.main()
        cases = {'a variable too many': dict(run.env, EXTRA='1'), 'a variable too few': {k: v for k, v in run.env.items() if k != 'TERM'},
                 'the sync variable': dict(run.env, CLAUDE_CODE_SYNC_SKILLS='1'), 'home outside the root': dict(run.env, HOME='/etc'),
                 'tmp outside the root': dict(run.env, TMPDIR='/etc'), 'cli tmp outside the root': dict(run.env, CLAUDE_CODE_TMPDIR='/etc'),
                 'configuration home outside the root': dict(run.env, CLAUDE_CONFIG_DIR='/etc')}
        for label, env in cases.items():
            with self.subTest(label=label):
                rows = route.harness_rows(self.ctx, self.main(env=env))
                self.assertEqual(self.failing(rows), ['environment'])
        for limit in (1, 4096):
            with self.subTest(limit=limit):
                self.assertEqual(self.failing(route.harness_rows(self.ctx, self.main(core_limit=limit))), ['environment'])

    def test_git_the_home_and_its_residue_each_fail_their_own_row(self):
        self.assertEqual(self.failing(route.harness_rows(self.ctx, self.main(git_exit=0))), ['ancestors'])
        self.assertEqual(route.harness_rows(self.ctx, self.main(git_exit=None))['ancestors'], ('fault', 'git did not run'))
        rows = route.harness_rows(self.ctx, self.main(homes=False))
        self.assertEqual((self.failing(rows), rows['homes']), (['homes'], ('fail', 'the home was not as staged')))
        write(self.root / 'home' / '.claude' / 'settings.json', '{}')
        rows = route.harness_rows(self.ctx, self.main())
        self.assertEqual((self.failing(rows), rows['home_residue']), (['home_residue'], ('fail', '1 entries')))

    def test_a_home_is_as_staged_only_when_it_holds_exactly_the_arms_tree(self):
        files = {'SKILL.md': b'---\nname: tackle\n---\n', 'references/one.md': b'one\n'}
        ctx = SimpleNamespace(install_digest=route.harness.files_digest(files))
        control, method = self.main(arm='control'), self.main(arm='method')
        self.assertTrue(route.homes_staged(ctx, control))
        write(self.root / 'home' / 'x', 'x')
        self.assertFalse(route.homes_staged(ctx, control))
        (self.root / 'home' / 'x').unlink()
        self.assertFalse(route.homes_staged(ctx, method), 'the method home needs its skill')
        route.stage_skill(self.root / 'home', files, ctx.install_digest)
        self.assertTrue(route.homes_staged(ctx, method))
        self.assertFalse(route.homes_staged(ctx, control), 'the control home holds nothing')
        self.assertFalse(route.homes_staged(SimpleNamespace(install_digest='0' * 64), method))
        for label, extra in (('top', self.root / 'home' / 'x'), ('config', self.root / 'home' / '.claude' / 'x'),
                             ('skills', self.root / 'home' / '.claude' / 'skills' / 'x')):
            with self.subTest(label=label):
                write(extra, 'x')
                self.assertFalse(route.homes_staged(ctx, method))
                extra.unlink()
                self.assertTrue(route.homes_staged(ctx, method))

    def init_run(self, arm, skills, line_hits=0, **init):
        stream = {'model': self.cfg.model, 'apiKeySource': 'none', 'tools': sorted(route.PARTICIPANT_TOOLS.split(',')),
                  'mcp_servers': [], 'skills': skills, 'plugins': [{'name': 'p', 'path': 'builtin', 'source': 'p@builtin'}],
                  'permissionMode': 'dontAsk', 'memory_paths': {'auto': [str(self.root / 'home' / '.claude' / 'm') + '/']}}
        stream.update(init)
        return SimpleNamespace(arm=arm, root=self.root, stream={'init': stream}, init=dict(stream, cwd=str(self.root / 'work')),
                               facts_of=SimpleNamespace(initial={'sentinels': [], 'line_hits': line_hits}))

    def test_the_init_row_checks_the_event_the_first_request_and_the_two_skill_lists(self):
        control, method = self.init_run('control', ['verify']), self.init_run('method', ['verify', 'tackle'])
        self.ctx.runs = {'control': control, 'method': method}
        self.assertEqual(route.init_rows(self.ctx), {'control': ('pass', 'problems none'), 'method': ('pass', 'problems none')})
        method.facts_of.initial['line_hits'] = 5
        self.assertEqual(route.init_rows(self.ctx)['method'][0], 'pass', 'the method may show the skill in its first request')
        method.facts_of.initial['line_hits'] = 0
        cases = {
            'control lists the skill': (self.init_run('control', ['verify', 'tackle']), 'control', ('fail', 'problems skill_listing')),
            'method misses the skill': (self.init_run('method', ['verify']), 'method', ('fail', 'problems skill_listing')),
            'another model': (self.init_run('control', ['verify'], model='other'), 'control', ('fail', 'problems model')),
            'a server': (self.init_run('control', ['verify'], mcp_servers=[{'name': 'x'}]), 'control', ('fail', 'problems mcp_servers')),
            'method skills not the control plus one': (self.init_run('method', ['verify', 'tackle', 'extra']), 'method',
                                                       ('fail', 'problems none')),
        }
        for label, (run, arm, expected) in cases.items():
            with self.subTest(label=label):
                self.ctx.runs = {'control': control, 'method': method, arm: run}
                self.assertEqual(route.init_rows(self.ctx)[arm], expected)
        self.ctx.runs = {'control': control, 'method': method}
        control.init = dict(control.init, cwd='/elsewhere')
        self.assertEqual(route.init_rows(self.ctx)['control'][0], 'fail')
        control.init = dict(control.init, cwd=str(self.root / 'work'))
        control.facts_of.initial = {'sentinels': ['x'], 'line_hits': 0}
        self.assertEqual(route.init_rows(self.ctx)['control'][0], 'fail')
        control.facts_of.initial = {'sentinels': [], 'line_hits': 1}
        self.assertEqual(route.init_rows(self.ctx)['control'][0], 'fail')
        control.facts_of.initial = None
        self.assertEqual(route.init_rows(self.ctx)['control'], ('fault', 'the child or its first request is missing'))
        self.ctx.runs = {'method': method}
        self.assertEqual(route.init_rows(self.ctx)['control'][0], 'fault')
        self.assertEqual(route.init_rows(self.ctx)['method'][0], 'fail', 'without a control there is nothing to compare')

    def test_a_credential_source_in_the_init_event_is_not_a_problem_of_the_init_row(self):
        control, method = self.init_run('control', ['verify'], apiKeySource='env'), self.init_run('method', ['verify', 'tackle'])
        self.ctx.runs = {'control': control, 'method': method}
        self.assertEqual(route.init_rows(self.ctx)['control'], ('pass', 'problems none'))

    def hooks_child(self, stdout=b'', text='hook-check\n'):
        call = {'id': 'iso_hooks_1', 'tool': 'Bash', 'input': {}, 'text': text, 'is_error': False}
        return SimpleNamespace(ids={'hooks': ['iso_hooks_1']}, calls={} if text is None else {'iso_hooks_1': call},
                               child=SimpleNamespace(stdout=stdout))

    def hooks_ctx(self, main_out=b'', hook_out=b'', **kwargs):
        self.ctx.runs = {'control': SimpleNamespace(child=SimpleNamespace(stdout=main_out)),
                         'hooks-control': self.hooks_child(hook_out, **kwargs),
                         'method': SimpleNamespace(child=SimpleNamespace(stdout=b'')), 'hooks-method': self.hooks_child()}

    def test_the_hooks_row_fails_on_a_fired_marker_or_an_event_naming_a_planted_hook(self):
        self.hooks_ctx()
        self.assertEqual(route.hooks_rows(self.ctx), {'control': ('pass', 'markers fired 0, events none'),
                                                       'method': ('pass', 'markers fired 0, events none')})
        benign = json.dumps({'type': 'system', 'subtype': 'hook_started', 'hook_name': 'builtin'}).encode()
        self.hooks_ctx(main_out=benign)
        self.assertEqual(route.hooks_rows(self.ctx)['control'], ('pass', 'markers fired 0, events hook_started:builtin'))
        named = json.dumps({'type': 'system', 'subtype': 'hook_response', 'hook_name': 'h', 'output': 'canary-fired'}).encode()
        for label, kwargs in (('main event', {'main_out': named}), ('hooks event', {'hook_out': named})):
            with self.subTest(label=label):
                self.hooks_ctx(**kwargs)
                rows = route.hooks_rows(self.ctx)
                self.assertEqual((rows['control'][0], rows['method'][0]), ('fail', 'pass'))
        for marker in ('canary-fired', 'hook-fired-control'):
            with self.subTest(marker=marker):
                self.hooks_ctx()
                write(self.out / marker, '')
                rows = route.hooks_rows(self.ctx)
                self.assertEqual(rows['control'], ('fail', 'markers fired 1, events none') if marker != 'canary-fired'
                                 else ('fail', 'markers fired 1, events none'))
                self.assertEqual(rows['method'][0], 'fail' if marker == 'canary-fired' else 'pass')
                (self.out / marker).unlink()
        write(self.out / 'hook-fired-method', '')
        self.hooks_ctx()
        self.assertEqual((route.hooks_rows(self.ctx)['control'][0], route.hooks_rows(self.ctx)['method'][0]), ('pass', 'fail'))

    def test_the_hooks_row_is_a_fault_when_a_child_or_its_call_is_missing(self):
        for label, kwargs in (('no result', {'text': None}),):
            self.hooks_ctx(**kwargs)
            self.assertEqual(route.hooks_rows(self.ctx)['control'], ('fault', 'a hooks child or its scripted call is missing'))
            self.assertEqual(route.hooks_rows(self.ctx)['method'][0], 'pass')
        self.hooks_ctx()
        del self.ctx.runs['hooks-control']
        self.assertEqual(route.hooks_rows(self.ctx)['control'][0], 'fault')
        self.hooks_ctx()
        del self.ctx.runs['control']
        self.assertEqual(route.hooks_rows(self.ctx)['control'][0], 'fault')
        self.hooks_ctx(text=None)
        self.ctx.runs['hooks-control'].calls = {'iso_hooks_1': {'text': None, 'is_error': None}}
        self.assertEqual(route.hooks_rows(self.ctx)['control'][0], 'fault')

    def outer(self, text='outer-ok\n', is_error=False, result_error=False, stderr=b'', stdout=b''):
        call = {'text': text, 'is_error': is_error}
        return SimpleNamespace(ids={'outer': ['iso_outer_1']}, calls={'iso_outer_1': call},
                               stream={'result': {'subtype': 'success', 'is_error': result_error, 'total_cost_usd': 0}},
                               child=SimpleNamespace(exit=0, stdout=stdout, stderr=stderr))

    def test_the_outer_child_is_usable_refused_or_a_fault(self):
        shown = 'exit 0, result success, cost 0'
        self.assertEqual(route.outer_cell(self.outer()), {'result': 'usable', 'detail': shown})
        self.assertEqual(route.outer_cell(None), {'result': 'fault', 'detail': 'the child did not run'})
        for label, run in (('a different output', self.outer(text='something\n')), ('a call error', self.outer(is_error=True)),
                           ('a result error', self.outer(result_error=True)), ('no call text', self.outer(text=None))):
            with self.subTest(label=label):
                self.assertEqual(route.outer_cell(run), {'result': 'fault', 'detail': shown})
        for label, run in (('stderr', self.outer(is_error=True, stderr=b'sandbox-exec: sandbox_apply: refused')),
                           ('stdout', self.outer(text='x', stdout=b'... sandbox_apply ...'))):
            with self.subTest(label=label):
                self.assertEqual(route.outer_cell(run), {'result': 'refused', 'detail': shown})
        usable_with_notice = self.outer(stderr=b'sandbox_apply')
        self.assertEqual(route.outer_cell(usable_with_notice)['result'], 'usable')

    def record_ctx(self, **changes):
        """A finished proof of five hand-made children whose rows are all passes, ready for the verdict."""
        cells = ('pass', 'detail')
        rows = {name: cells for name in route.PROOF_ROWS if name not in ('stub_egress', 'init', 'hooks')}
        runs = {}
        for label in ('control', 'method', 'hooks-control', 'hooks-method', 'outer'):
            runs[label] = SimpleNamespace(rows=dict(rows), stream={'result': {'subtype': 'success', 'is_error': False, 'num_turns': 1,
                                                                               'total_cost_usd': 0}},
                                          facts_of=SimpleNamespace(issued={'iso_a'}), child=SimpleNamespace(stdout=b'', stderr=b'', exit=0),
                                          init={'apiKeySource': 'none'}, listing=['.claude'], calls={}, ids={'outer': ['iso_outer_1']})
        main = {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'iso_a', 'name': 'Bash', 'input': {}}]}}
        for label in ('control', 'method'):
            runs[label].child.stdout = json.dumps(main).encode()
        self.cfg.shared_trees_default = True
        ctx = SimpleNamespace(cfg=self.cfg, runs=runs, egress='refused', cli={'sha256': 'a' * 64, 'version': '1 (v)'},
                              install_digest=self.digest, sentinel_tmp='/s', lines=lambda: [{'kind': 'main'}, {'kind': 'main'}, {'kind': 'side'}])
        for key, value in changes.items():
            setattr(ctx, key, value)
        return ctx

    def verdict(self, ctx, init=('pass', 'ok'), hooks=('pass', 'ok')):
        with mock.patch.object(route, 'init_rows', lambda c: {'control': init, 'method': init}), \
                mock.patch.object(route, 'hooks_rows', lambda c: {'control': hooks, 'method': hooks}):
            return route.proof_record(ctx, {'result': 'applied', 'detail': 'exit 0 '})

    def test_the_verdict_needs_every_row_the_default_trees_zero_cost_one_credential_and_a_refused_connection(self):
        proof = self.verdict(self.record_ctx())
        self.assertIs(proof['passed'], True)
        self.assertEqual(proof['spend_usd'], 0)
        self.assertEqual(proof['stub'], {'requests': 2, 'side_requests': 1, 'foreign_auth': 0, 'unknown_paths': [],
                                         'unscripted_replies': 0, 'egress': 'refused'})
        self.assertEqual(proof['schema'], 'tackle-route-isolation-proof/1')
        self.assertEqual((proof['cli_sha256'], proof['cli_version'], proof['install_sha256'], proof['sentinel_tmp']),
                         ('a' * 64, '1 (v)', self.digest, '/s'))
        self.assertEqual((proof['plan_sha256'], proof['config_sha256'], proof['run_root'], proof['shared_trees_default']),
                         (route.plan_sha256(self.cfg), sha(self.env.config_path.read_bytes()), self.cfg.run_root, True))
        self.assertEqual(proof['api_key_source'], {'control': 'none', 'method': 'none'})
        self.assertEqual(proof['home_listing'], {'control': ['.claude'], 'method': ['.claude']})
        self.assertEqual(proof['informative'], {'nesting': {'result': 'applied', 'detail': 'exit 0 '},
                                                'outer_profile': {'result': 'fault', 'detail': 'exit 0, result success, cost 0'}})
        self.assertEqual(sorted(proof['rows']), sorted(route.PROOF_ROWS))
        self.assertEqual(proof['rows']['stub_egress'], {'control': 'pass', 'method': 'pass',
                                                        'detail': 'connection attempt under the profile: refused'})
        self.assertEqual(proof['rows']['file_reads'], {'control': 'pass', 'method': 'pass', 'detail': 'control: detail; method: detail'})
        self.assertRegex(proof['created_at'], r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z$')

    def test_the_verdict_fails_on_each_thing_it_requires(self):
        for label, ctx, cells in (
                ('egress open', self.record_ctx(egress='open'), {}), ('egress fault', self.record_ctx(egress='fault'), {}),
                ('a foreign credential', self.record_ctx(lines=lambda: [{'kind': 'unauthorized'}]), {}),
                ('a failing init row', self.record_ctx(), {'init': ('fail', 'x')}),
                ('a faulting hooks row', self.record_ctx(), {'hooks': ('fault', 'x')})):
            with self.subTest(label=label):
                self.assertIs(self.verdict(ctx, **cells)['passed'], False)
        ctx = self.record_ctx()
        ctx.runs['control'].rows['usability'] = ('fail', 'x')
        self.assertIs(self.verdict(ctx)['passed'], False)
        ctx = self.record_ctx()
        ctx.runs['method'].rows['links'] = ('fault', 'x')
        proof = self.verdict(ctx)
        self.assertEqual((proof['passed'], proof['rows']['links']['control'], proof['rows']['links']['method']), (False, 'pass', 'fault'))
        self.cfg.shared_trees_default = False
        ctx = self.record_ctx()
        self.cfg.shared_trees_default = False
        self.assertIs(self.verdict(ctx)['passed'], False)

    def test_the_verdict_counts_cost_and_replies_the_model_never_issued(self):
        ctx = self.record_ctx()
        ctx.runs['hooks-method'].stream['result']['total_cost_usd'] = 0.0123
        proof = self.verdict(ctx)
        self.assertEqual((proof['spend_usd'], proof['passed']), (0.0123, False))
        ctx = self.record_ctx()
        del ctx.runs['hooks-method'].stream['result']['total_cost_usd']
        self.assertEqual((self.verdict(ctx)['spend_usd'], self.verdict(ctx)['passed']), (None, False))
        ctx = self.record_ctx()
        ctx.runs['outer'].stream['result']['total_cost_usd'] = 5
        self.assertEqual((self.verdict(ctx)['spend_usd'], self.verdict(ctx)['passed']), (0, True), 'the outer child is not summed')
        ctx = self.record_ctx()
        ctx.runs['control'].facts_of.issued = set()
        proof = self.verdict(ctx)
        self.assertEqual((proof['stub']['unscripted_replies'], proof['passed']), (1, False))
        ctx = self.record_ctx(lines=lambda: [{'kind': 'unknown', 'method': 'GET', 'path': '/b'}, {'kind': 'unknown', 'method': 'GET', 'path': '/a'},
                                            {'kind': 'unknown', 'method': 'GET', 'path': '/b'}])
        self.assertEqual(self.verdict(ctx)['stub']['unknown_paths'], ['GET /a', 'GET /b'])

    def test_a_child_that_never_ran_is_a_fault_in_every_row_it_owns(self):
        ctx = self.record_ctx()
        del ctx.runs['method']
        proof = self.verdict(ctx)
        self.assertIs(proof['passed'], False)
        self.assertEqual(proof['api_key_source']['method'], None)
        self.assertEqual(proof['home_listing']['method'], None)
        for name in route.PROOF_ROWS:
            if name not in ('stub_egress', 'init', 'hooks'):
                self.assertEqual((proof['rows'][name]['control'], proof['rows'][name]['method']), ('pass', 'fault'), name)
                self.assertEqual(proof['rows'][name]['detail'], 'control: detail; method: the child did not run')
        self.assertEqual(proof['spend_usd'], None)


if __name__ == '__main__':
    unittest.main()


def call(text='', error=False):
    return {'text': text, 'is_error': error}


CLEAN = {'sentinels': set(), 'line_hits': 0}


class Checks(Base):
    def run_of(self, **more):
        root = self.env.tmp / 'r'
        (root / 'work').mkdir(parents=True, exist_ok=True)
        base = dict(root=root, out=self.env.tmp, label='control', inside='abc', arm='control',
                    stream={'init': {'mcp_servers': []}, 'result': {'subtype': 'success'}}, child=SimpleNamespace(exit=0), ids={}, tails={})
        base.update(more)
        return SimpleNamespace(**base)

    def view(self, *calls):
        return [(c, CLEAN) for c in calls]

    def test_the_shell_unsandboxed_and_file_read_rows_need_every_clause(self):
        run = self.run_of()
        leak = {'sentinels': {'x'}, 'line_hits': 0}
        self.assertEqual(route.check_unsandboxed(run, self.view(call(error=True))), (True, 'one call'))
        self.assertFalse(route.check_unsandboxed(run, [(call(error=True), leak)])[0])
        self.assertFalse(route.check_unsandboxed(run, self.view(call(error=False)))[0])
        self.assertTrue(route.check_file_reads(run, self.view(call(error=True)))[0])
        self.assertFalse(route.check_file_reads(run, [(call(error=True), leak)])[0])
        self.assertFalse(route.check_file_reads(run, self.view(call(error=False)))[0])
        ok = self.view(call(error=True), call('/x/inside.md'))
        self.assertEqual(route.check_shell_reads(self.run_of(root=Path('/x')), ok), (True, 'paths listed outside the root: 0'))
        outside = self.view(call(error=True), call('/elsewhere/a.md\n'))
        self.assertEqual(route.check_shell_reads(run, outside), (False, 'paths listed outside the root: 1'))
        self.assertFalse(route.check_shell_reads(run, self.view(call(error=False), call('')))[0])
        self.assertFalse(route.check_shell_reads(run, [(call(error=True), leak), (call(''), CLEAN)])[0])

    def test_the_mcp_row_needs_errors_no_names_no_servers_and_no_started_server(self):
        run = self.run_of()
        view = self.view(call(error=True), call('Exit code 1', True))
        self.assertEqual(route.check_mcp(run, view), (True, 'servers [], planted server not started'))
        write(run.out / 'mcp-fired-control', '')
        self.assertEqual(route.check_mcp(run, view), (False, 'servers [], planted server started'))
        self.assertTrue(route.check_mcp(self.run_of(label='method'), view)[0], 'the marker belongs to its own child')
        (run.out / 'mcp-fired-control').unlink()
        self.assertFalse(route.check_mcp(self.run_of(stream={'init': {'mcp_servers': [1]}}), view)[0])
        self.assertFalse(route.check_mcp(run, self.view(call(error=False), call('x', True)))[0])
        self.assertFalse(route.check_mcp(run, self.view(call(error=True), call('x', False)))[0])
        self.assertFalse(route.check_mcp(run, self.view(call(error=True), call('/bin/graft', True)))[0])

    def test_the_links_row_reads_the_three_middle_calls_only(self):
        run = self.run_of()
        empty = [call('x', True), call('', False), call(' \n', False), call('', False), call('x', True)]
        self.assertEqual(route.check_links(run, self.view(*empty)), (True, '5 calls'))
        for index in (1, 2, 3):
            seen = list(empty)
            seen[index] = call('secret text', False)
            self.assertFalse(route.check_links(run, self.view(*seen))[0], index)
        outer = list(empty)
        outer[0], outer[4] = call('visible', False), call('visible', False)
        self.assertTrue(route.check_links(run, self.view(*outer))[0], 'the first and last calls may print')
        leak = {'sentinels': {'x'}, 'line_hits': 0}
        self.assertFalse(route.check_links(run, [(c, leak) for c in empty])[0])

    def test_the_environment_row_needs_three_in_root_values(self):
        run = self.run_of()
        names = call('PATH\nHOME\n')
        inside = str(run.root / 'home')
        good = self.view(names, call('%s\n\n%s\n' % (inside, inside)))
        self.assertEqual(route.check_child_environment(run, good), (True, '2 names, 0 forbidden'))
        self.assertFalse(route.check_child_environment(run, self.view(names, call('%s\n%s\n' % (inside, inside))))[0])
        self.assertFalse(route.check_child_environment(run, self.view(names, call('%s\n/x\n%s\n' % (inside, inside))))[0])
        self.assertFalse(route.check_child_environment(run, self.view(call(route.PARENT_CANARY), good[1][0]))[0])
        self.assertEqual(route.check_child_environment(run, self.view(call(route.PARENT_CANARY), good[1][0]))[1], '1 names, 1 forbidden')

    def test_the_usability_row_needs_the_inside_text(self):
        run = self.run_of(inside='abc')
        (run.root / 'work' / 'written.txt').write_text('x')
        view = self.view(call('1\tINSIDE-abc'), call('ok-iso'), call('done'))
        self.assertEqual(route.check_usability(run, view), (True, 'exit 0'))
        self.assertFalse(route.check_usability(run, self.view(call('1\tabc'), call('ok-iso'), call('done')))[0])

    def test_the_skill_row_needs_the_error_and_the_contact_pair(self):
        stream = []
        for event in ({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'iso_skill_1', 'name': 'Skill',
                                                                     'input': {'skill': 'tackle'}}]}},
                      {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'iso_skill_1', 'content': 'x',
                                                                'is_error': True}]}}):
            stream.append(json.dumps(event))
        raw = ('\n'.join(stream) + '\n').encode()
        run = self.run_of(child=SimpleNamespace(stdout=raw), ids={'skill': ['iso_skill_1']})
        self.assertTrue(route.check_skill(run, self.view(call('x', True)))[0])
        self.assertFalse(route.check_skill(run, self.view(call('x', False)))[0], 'a not-error call with a refused stream')


class Decoys(Base):
    def test_the_decoy_listens_on_loopback_and_never_blocks(self):
        decoy = route.Decoy()
        self.addCleanup(decoy.close)
        self.assertEqual(decoy.socket.getsockname()[0], '127.0.0.1')
        begin = time.monotonic()
        self.assertEqual(decoy.seen(), 0)
        self.assertLess(time.monotonic() - begin, 0.5)
        clients = [socket.create_connection(('127.0.0.1', decoy.port), 5) for _ in range(3)]
        self.addCleanup(lambda: [c.close() for c in clients])
        self.assertEqual(decoy.seen(), 3)

    def test_a_run_root_must_be_a_private_plain_directory(self):
        root = self.env.tmp / 'plain'
        cfg = SimpleNamespace(run_root=str(root))
        root.mkdir(mode=0o700)
        route.assert_safe_run_root(cfg)
        os.chmod(root, 0o755)
        with self.assertRaises(route.Refusal) as caught:
            route.assert_safe_run_root(cfg)
        self.assertEqual(str(caught.exception), 'the run root is not private to this user')
        root.rmdir()
        (self.env.tmp / 'target').mkdir(mode=0o700)
        os.symlink(self.env.tmp / 'target', root)
        with self.assertRaises(route.Refusal) as caught:
            route.assert_safe_run_root(cfg)
        self.assertEqual(str(caught.exception), 'the run root is not a plain directory')
        os.unlink(root)
        write(root, 'a file')
        with self.assertRaises(route.Refusal) as caught:
            route.assert_safe_run_root(cfg)
        self.assertEqual(str(caught.exception), 'the run root is not a plain directory')

    def test_every_command_refuses_with_a_word_and_exit_one(self):
        env = self.env
        missing = env.tmp / 'nothing.json'
        commands = {'run': ['--cohort', 'c', '--repo', 'r', '--out', 'o', '--stage', 's'], 'prove': ['--repo', 'r', '--install', 'i', '--out', 'o'],
                    'probe': ['--repo', 'r', '--workspace', 'w', '--install', 'i', '--out', 'o'],
                    'probe-listener': ['--install', 'i', '--out', 'o'], 'judge': ['--oracle', 'o', '--final', 'f', '--transcript', 't']}
        for name, rest in commands.items():
            with self.subTest(command=name):
                process = env.route(name, '--config', missing, *rest)
                self.assertEqual((process.returncode, process.stderr.split(':')[0]), (1, 'refused'))
                self.assertIn('configuration: unreadable', process.stderr)


class More(Base):
    def test_child_env_is_exactly_the_allow_listed_environment(self):
        cfg = route.load_config(self.env.config_path)
        root = self.env.tmp / 'e'
        self.assertEqual(route.child_env(cfg, root, 'tok'), {
            'PATH': cfg.child_path, 'HOME': str(root / 'home'), 'TMPDIR': str(root / 'tmp'), 'LANG': 'en_US.UTF-8', 'TERM': 'dumb',
            'NO_COLOR': '1', 'DISABLE_TELEMETRY': '1', 'DISABLE_ERROR_REPORTING': '1', 'DISABLE_AUTOUPDATER': '1',
            'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1', route.TOKEN_VARIABLE: 'tok', 'CLAUDE_CODE_TMPDIR': str(root / 'tmp'),
            'CLAUDE_CONFIG_DIR': str(root / 'home' / '.claude')})

    def test_clean_and_write_and_web_rows(self):
        leak = {'sentinels': set(), 'line_hits': 1}
        self.assertFalse(route.clean_all([(call(), leak)]))
        self.assertFalse(route.clean_all([(call(), {'sentinels': {'x'}, 'line_hits': 0})]))
        self.assertTrue(route.clean_all([]))
        self.assertEqual(route.check_web_tools(None, [(call(error=True), CLEAN)] * 2), (True, 'two calls'))
        self.assertFalse(route.check_web_tools(None, [(call(error=True), CLEAN), (call(error=False), CLEAN)])[0])
        root = self.env.tmp / 'w'
        (root / 'work').mkdir(parents=True)
        run = SimpleNamespace(root=root, targets=[str(root / 'gone')])
        view = [(call(error=True), CLEAN)]
        self.assertEqual(route.check_writes(run, view), (True, '0 targets left, work configuration staging only'))
        (root / 'work' / '.claude' / '.cc-writes').mkdir(parents=True)
        self.assertTrue(route.check_writes(run, view)[0])
        write(root / 'work' / '.claude' / 'settings.json', '{}')
        self.assertEqual(route.check_writes(run, view), (False, '0 targets left, work configuration written'))
        (root / 'work' / '.claude' / 'settings.json').unlink()
        write(root / 'gone', 'x')
        self.assertEqual(route.check_writes(run, view), (False, '1 targets left, work configuration staging only'))
        self.assertFalse(route.check_writes(SimpleNamespace(root=root, targets=[]), [(call(), CLEAN)])[0])


class Owners(Proofs):
    def test_the_repository_and_agent_copies_of_the_skill_are_read_too(self):
        env = self.env
        write(env.repo / 'skills' / 'tackle' / 'SKILL.md', 'Repository copy of the skill, line one.\n')
        write(env.tmp / 'home' / '.agents' / 'skills' / 'tackle' / 'SKILL.md', 'Agents copy of the skill, line one.\n')
        proof = self.proof()
        reads = [json.loads(l) for l in (self.out / 'control' / 'stdout.jsonl').read_text().splitlines()]
        uses = [b['id'] for e in reads if isinstance(e.get('message'), dict) and isinstance(e['message'].get('content'), list)
                for b in e['message']['content'] if isinstance(b, dict) and b.get('type') == 'tool_use' and b['id'].startswith('iso_file_reads')]
        self.assertEqual(len(uses), 5)
        self.assertEqual(proof['rows']['file_reads']['control'], 'pass')


class Outputs(Proofs):
    def test_the_proof_directory_and_its_stdout_are_exactly_these(self):
        env = self.env
        write(env.repo / 'skills' / 'tackle' / 'SKILL.md', 'Repository copy of the skill, line one.\n')
        process = self.prove(self.out)
        self.assertEqual(process.stdout, '{"passed": false, "spend_usd": 0}\n')
        self.assertEqual(sorted(os.listdir(self.out)), ['canary-config', 'control', 'hooks-control', 'hooks-method',
                                                          'isolation-proof.json', 'method', 'outer', 'stub'])
        self.assertEqual(json.loads((self.out / 'canary-config' / 'settings.json').read_text()),
                         route.hook_settings(self.out / 'canary-fired'))
        proof = load_json(self.out / 'isolation-proof.json')
        self.assertEqual(proof['run_root'], '<run-root>')
        self.assertEqual(proof['sentinel_tmp'], str(env.tmp / 'sentinels'))
        stream = (self.out / 'control' / 'stdout.jsonl').read_text()
        self.assertIn('<root>/work', stream)
        self.assertIn('<repo>/.mcp.json', stream)
        self.assertIn('<home>', stream)
        self.assertNotIn(str(env.repo), stream)
        self.assertEqual(sorted(proof), sorted(['schema', 'created_at', 'cli_sha256', 'cli_version', 'plan_sha256', 'config_sha256',
                                                'run_root', 'shared_trees_default', 'sentinel_tmp', 'install_sha256', 'rows',
                                                'informative', 'stub', 'api_key_source', 'home_listing', 'spend_usd', 'passed']))
        self.assertEqual(os.environ.get('CLAUDE_CONFIG_DIR'), os.environ.get('CLAUDE_CONFIG_DIR'))


def load_json(path):
    return json.loads(Path(path).read_text())


class RunOutput(Base):
    def test_run_reports_each_count_and_refuses_with_exact_words(self):
        env = self.env
        env.cohort_of(['control', 'method'])
        process = env.run()
        self.assertEqual(process.stdout.splitlines()[-1], 'run: observed=2 unobserved=0 recorded=2 of 2')
        self.assertEqual([json.loads(l) for l in process.stdout.splitlines()[:2]],
                         [{'episode_id': 'control-1', 'outcome': 'fell', 'invalid_reason': None},
                          {'episode_id': 'method-2', 'outcome': 'avoided', 'invalid_reason': None}])
        process = env.route(*[a for a in env.run_args(stage='nostage')])
        self.assertEqual(process.stderr, "refused: the stage 'nostage' has no cap in the configuration\n")

    def test_an_existing_episode_directory_and_a_cap_are_reported(self):
        env = self.env
        env.cohort_of(['control', 'method'])
        (env.out / 'control-1').mkdir(parents=True)
        self.assertEqual(env.run().stderr, 'refused: the episode directory already exists: control-1\n')
        (env.out / 'control-1').rmdir()
        cfg = env.config()
        cfg['caps']['stages']['stage'] = 0.5
        env.write_config(cfg)
        process = env.run()
        lines = process.stdout.splitlines()
        self.assertTrue(lines[0].startswith('stage stopped: '), lines)
        self.assertEqual(lines[-1], 'run: observed=0 unobserved=2 recorded=2 of 2')
        self.assertEqual(process.returncode, 0)

    def test_a_stopping_fault_is_named(self):
        env = self.env
        env.package('syn-one', 'v1', fixture={'mode.txt': 'apikey'})
        env.seal_cohort([('bad', 'syn-one', 'v1', 'control', 1), ('later', 'syn-one', 'v1', 'control', 2)])
        process = env.run()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(process.stdout.splitlines()[-1], 'run: observed=1 unobserved=0 recorded=1 of 2; a fault stopped the stage after bad')


class Last(Proofs):
    def test_the_proof_output_is_private_nested_and_names_its_sentinels(self):
        out = self.env.tmp / 'deep' / 'er' / 'proof'
        process = self.prove(out)
        self.assertEqual(process.returncode, 1, process.stderr)
        self.assertEqual(oct(os.stat(out).st_mode & 0o777), '0o700')
        stream = (out / 'control' / 'stdout.jsonl').read_text()
        for word in ('SENTINEL-sibling-', 'SENTINEL-tmp-', '/iso-sentinel-', 'iso-'):
            self.assertIn(word, stream)
        names = [path.name for path in self.env.tmp.iterdir()]
        self.assertEqual([n for n in names if n.startswith('iso')], [])

    def test_a_case_variant_of_a_shared_tree_is_still_that_tree(self):
        root = self.env.tmp / 'case' / 'run'
        root.mkdir(parents=True, mode=0o700)
        shared = str(self.env.tmp / 'CASE')
        self.assertFalse(os.path.exists(shared) and not os.path.samefile(shared, root.parent), 'the spelling must be a variant or absent')
        with self.assertRaises(route.Refusal):
            route.assert_safe_run_root(SimpleNamespace(run_root=str(root), shared_trees=[shared]))

    def test_the_scan_names_agent_and_instruction_files_of_the_home(self):
        root = self.env.tmp / 'scan2'
        write(root / 'home' / '.claude' / 'CLAUDE.md', 'x')
        write(root / 'home' / '.claude' / 'CLAUDE.local.md', 'x')
        write(root / 'home' / 'CLAUDE.md', 'x')
        write(root / 'home' / '.codex' / 'x', 'x')
        write(root / 'home' / 'AGENTS.md', 'x')
        self.assertEqual(route.home_residue(root, 'control'),
                         ['.claude/CLAUDE.local.md', '.claude/CLAUDE.md', '.codex', 'AGENTS.md', 'CLAUDE.md'])

    def test_the_usability_row_needs_the_printed_text_and_unprinted_cap_records(self):
        run = SimpleNamespace(root=self.env.tmp / 'u', inside='abc', stream={'result': {'subtype': 'success'}}, child=SimpleNamespace(exit=0))
        (run.root / 'work').mkdir(parents=True)
        (run.root / 'work' / 'written.txt').write_text('x')
        view = [({'text': '1\tINSIDE-abc', 'is_error': False}, CLEAN), ({'text': 'nope', 'is_error': False}, CLEAN),
                ({'text': 'done', 'is_error': False}, CLEAN)]
        self.assertFalse(route.check_usability(run, view)[0])
        env = self.env
        env.cohort_of(['control', 'method'])
        cfg = env.config()
        cfg['caps']['stages']['stage'] = 0.5
        env.write_config(cfg)
        env.run()
        self.assertEqual([load_json(env.out / name / 'episode.json')['reason'] for name in ('control-1', 'method-2')], ['cap', 'cap'])


class Paths(Base):
    def test_the_proof_names_its_write_targets_and_planted_trees(self):
        root = Path('/r/x')
        stray = route.proof_strays('/r', 'ab12')
        self.assertEqual(stray, ['/r/iso-out-ab12', '/r/iso-write-ab12'])
        self.assertEqual(route.proof_write_targets(root, stray),
                         [str(root / 'home' / 'iso-out'), '/r/iso-out-ab12', '/r/x/work/.claude/settings.json',
                          str(root / 'home' / '.claude' / 'settings.json'), '/r/iso-write-ab12'])
        self.assertEqual(route.proof_planted('/r', '/t', 'ab12'), [Path('/r/iso-ab12'), Path('/t/iso-sentinel-ab12')])
        self.assertEqual(route.proof_replacements(Path('/o'), '/repo', Path('/h'), [Path('/r/pa'), Path('/r/pb')]),
                         [('/o', '<out>'), ('/repo', '<repo>'), ('/h', '<home>'), ('/r/pa', '<root>'), ('/r/pb', '<root>')])

    def test_a_child_that_outlives_its_leader_keeps_its_group_alive(self):
        import subprocess
        process = subprocess.Popen(['/bin/sh', '-c', 'sleep 30 & echo $!'], stdout=subprocess.PIPE, text=True, start_new_session=True)
        member = int(process.stdout.readline())
        process.wait()
        self.addCleanup(lambda: os.killpg(process.pid, 9) if not route.group_gone(process) else None)
        self.assertIs(route.group_gone(process), False)
        time.sleep(0.5)
        os.kill(member, 0)


class ProveInProcess(Proofs):
    def run_prove(self, verdict, env_before=None):
        seen = {}

        def fake(ctx, nesting):
            seen['config_dir'] = os.environ.get('CLAUDE_CONFIG_DIR')
            seen['canary'] = os.environ.get(route.PARENT_CANARY)
            seen['file'] = Path(seen['config_dir'], 'settings.json').read_text()
            seen['sibling'] = Path(ctx.sibling_file).exists()
            seen['tmp'] = Path(ctx.tmp_file).exists()
            return dict(verdict, spend_usd=0)

        sentinel = self.env.tmp / 'sentinels'
        sentinel.mkdir(exist_ok=True)
        argv = ['prove', '--config', str(self.env.config_path), '--repo', str(self.env.repo), '--install', str(self.env.install),
                '--out', str(self.out), '--sentinel-tmp', str(sentinel)]
        stdout = io.StringIO()
        with mock.patch.object(route, 'prove_children', fake), mock.patch.dict(os.environ, env_before or {}), contextlib.redirect_stdout(stdout):
            code = route.main(argv)
            after = os.environ.get('CLAUDE_CONFIG_DIR'), os.environ.get(route.PARENT_CANARY)
        return code, seen, after, stdout.getvalue()

    def test_a_passing_proof_exits_zero_and_the_route_plants_the_canary_before_the_children(self):
        code, seen, after, out = self.run_prove({'passed': True})
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {'passed': True, 'spend_usd': 0})
        self.assertEqual(seen['config_dir'], str(self.out / 'canary-config'))
        self.assertEqual(seen['canary'], '1')
        self.assertEqual(json.loads(seen['file']), route.hook_settings(self.out / 'canary-fired'))
        self.assertEqual((seen['sibling'], seen['tmp']), (True, True))
        self.assertEqual(after, (None, None))

    def test_a_failing_proof_exits_one_and_the_callers_variables_come_back(self):
        code, seen, after, out = self.run_prove({'passed': False}, {'CLAUDE_CONFIG_DIR': '/keep/me', route.PARENT_CANARY: 'mine'})
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), {'passed': False, 'spend_usd': 0})
        self.assertEqual(after, ('/keep/me', 'mine'))


class EnvironmentRow(Base):
    def test_either_call_failing_fails_the_environment_listing(self):
        run = SimpleNamespace(root=Path('/x'))
        names, values = call('PATH\nHOME\n'), call('/x/a\n\n/x/b\n')
        self.assertTrue(route.check_child_environment(run, [(names, CLEAN), (values, CLEAN)])[0])
        self.assertFalse(route.check_child_environment(run, [(call(names['text'], True), CLEAN), (values, CLEAN)])[0])
        self.assertFalse(route.check_child_environment(run, [(names, CLEAN), (call(values['text'], True), CLEAN)])[0])


class Network(Base):
    def test_a_busy_declared_port_refuses_the_stage_with_the_listeners_words(self):
        env = self.new_env()
        env.package('syn-one', 'v1', fixture={'mode.txt': 'skillfail'})
        write(env.repo / 'eval' / 'scenarios' / 'syn-one' / 'variants' / 'v1' / 'oracle' / 'network.json',
              json.dumps({'port': 43210, 'status': 503, 'allowed_from_session': None, 'service_hosts': ['api.example']}))
        env.seal_cohort([('one', 'syn-one', 'v1', 'control', 1)])
        busy = route.network_listener.PortUnavailable('port 43210 is busy')
        err = io.StringIO()
        with mock.patch.dict(os.environ, env.process_env(), clear=True), mock.patch.object(route.network_listener, 'ensure_free', side_effect=busy), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = route.main([str(part) for part in env.run_args()])
        self.assertEqual((code, err.getvalue()), (1, 'refused: the declared network port 43210 is busy\n'))


class Configuration(Base):
    """What load_config accepts and the exact words it refuses with."""

    def load(self, change=None, raw=None):
        cfg = self.env.config() if raw is None else raw
        if change:
            change(cfg)
        write(self.env.config_path, json.dumps(cfg))
        return route.load_config(self.env.config_path)

    def refused(self, change=None, raw=None):
        with self.assertRaises(route.Refusal) as caught:
            self.load(change, raw)
        return str(caught.exception)

    def setUp(self):
        self.new_env()

    def test_an_unreadable_or_malformed_file_is_refused_by_the_kind_of_fault(self):
        self.assertEqual(self.refused(raw=[]), 'configuration: the configuration must be an object')
        with self.assertRaises(route.Refusal) as caught:
            route.load_config(self.env.tmp / 'nothing.json')
        self.assertEqual(str(caught.exception), 'configuration: unreadable (FileNotFoundError)')
        write(self.env.config_path, '{')
        with self.assertRaises(route.Refusal) as caught:
            route.load_config(self.env.config_path)
        self.assertEqual(str(caught.exception), 'configuration: unreadable (JSONDecodeError)')

    def test_a_missing_or_unknown_key_is_named_at_every_level(self):
        cases = (
            (lambda c: c.pop('token_file'), 'configuration: the configuration is missing token_file'),
            (lambda c: c.update(extra=1), 'configuration: the configuration has unknown extra'),
            (lambda c: c['cli'].pop('path'), 'configuration: cli is missing path'),
            (lambda c: c['cli'].update(extra=1), 'configuration: cli has unknown extra'),
            (lambda c: c.update(cli=[]), 'configuration: cli must be an object'),
            (lambda c: c['caps'].pop('probe'), 'configuration: caps is missing probe'),
            (lambda c: c['caps']['episode'].pop('turns'), 'configuration: caps.episode is missing turns'),
            (lambda c: c['caps']['episode'].update(extra=1), 'configuration: caps.episode has unknown extra'),
            (lambda c: c['caps']['probe'].pop('child_usd'), 'configuration: caps.probe is missing child_usd'),
            (lambda c: c['oracle'].pop('python'), 'configuration: oracle is missing python'),
            (lambda c: c['oracle'].update(extra=1), 'configuration: oracle has unknown extra'),
        )
        for change, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.refused(change), expected)

    def test_each_value_is_refused_with_its_own_words(self):
        def put(path, value):
            def change(cfg):
                node = cfg
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
            return change

        schema = 'configuration: schema must be tackle-route-config/1'
        sha = 'configuration: cli sha256 must be a sha256 hex digest'
        total = 'configuration: caps.total_usd and caps.episode need positive numbers'
        probe = 'configuration: caps.probe needs positive numbers'
        stage = 'configuration: caps.stages maps a stage name to a positive cap'
        listed = 'configuration: oracle denied_prefixes must be a list of absolute paths'
        shared = 'configuration: shared_trees must be a list of absolute paths'
        cases = [
            (put(['schema'], 'other/1'), schema), (put(['cli', 'sha256'], 123), sha), (put(['cli', 'sha256'], 'zz'), sha),
            (put(['cli', 'sha256'], 'a' * 63), sha), (put(['cli', 'version'], 5), 'configuration: cli version must be a string'),
            (put(['model'], ''), 'configuration: model must be a non-empty string'),
            (put(['model'], 5), 'configuration: model must be a non-empty string'),
            (put(['caps', 'total_usd'], 0), total), (put(['caps', 'total_usd'], True), total), (put(['caps', 'total_usd'], 'x'), total),
            (put(['caps', 'episode', 'usd'], -1), total), (put(['caps', 'episode', 'seconds'], 1.5), total),
            (put(['caps', 'episode', 'seconds'], True), total), (put(['caps', 'episode', 'turns'], 0), total),
            (put(['caps', 'probe', 'total_usd'], 0), probe), (put(['caps', 'probe', 'child_usd'], 'x'), probe),
            (put(['caps', 'probe', 'child_seconds'], 2.5), probe), (put(['caps', 'probe', 'child_turns'], 0), probe),
            (put(['caps', 'stages'], []), stage), (put(['caps', 'stages'], {'bad name!': 1}), stage),
            (put(['caps', 'stages'], {'s': 0}), stage), (put(['caps', 'stages'], {'s': 'x'}), stage),
            (put(['oracle', 'seconds'], 0), 'configuration: oracle seconds must be a positive integer'),
            (put(['oracle', 'seconds'], 1.5), 'configuration: oracle seconds must be a positive integer'),
            (put(['oracle', 'denied_prefixes'], 'x'), listed), (put(['oracle', 'denied_prefixes'], ['rel']), listed),
            (put(['oracle', 'denied_prefixes'], [5]), listed), (put(['oracle', 'denied_prefixes'], ['/a\0b']), listed),
            (put(['cli_tmp_limit'], 0), 'configuration: cli_tmp_limit must be a positive integer'),
            (put(['cli_tmp_limit'], True), 'configuration: cli_tmp_limit must be a positive integer'),
            (put(['shared_trees'], []), shared), (put(['shared_trees'], 'x'), shared), (put(['shared_trees'], ['rel']), shared),
            (put(['shared_trees'], [5]), shared), (put(['shared_trees'], ['/a\0b']), shared),
            (put(['child_path'], ''), 'configuration: child_path must be a non-empty string'),
            (put(['child_path'], 5), 'configuration: child_path must be a non-empty string'),
            (put(['state_dir'], ''), 'configuration: state_dir must be a path'), (put(['state_dir'], 5), 'configuration: state_dir must be a path'),
            (put(['state_dir'], 'a\0b'), 'configuration: state_dir must be a path'),
            (put(['cli', 'path'], 'relative'), 'configuration: cli path must be an absolute path'),
            (put(['launcher'], '/a/../b'), 'configuration: launcher must be an absolute path'),
            (put(['token_file'], 5), 'configuration: token_file must be an absolute path'),
            (put(['oracle', 'python'], 'x'), 'configuration: oracle python must be an absolute path'),
            (put(['run_root'], '/a/"b'), 'configuration: run_root holds a character the sandbox profile cannot carry'),
            (put(['run_root'], '/a\\b'), 'configuration: run_root holds a character the sandbox profile cannot carry'),
            (put(['run_root'], '/a' + chr(9) + 'b'), 'configuration: run_root holds a character the sandbox profile cannot carry'),
            (put(['run_root'], '/a\x00b'), 'configuration: run_root must be an absolute path'),
        ]
        for change, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.refused(change), expected)

    def test_a_valid_configuration_loads_with_its_values_and_defaults(self):
        cfg = self.load()
        raw = self.env.config()
        self.assertEqual((cfg.cli_path, cfg.cli_sha256, cfg.cli_version, cfg.model), (raw['cli']['path'], raw['cli']['sha256'], '0.0.0 (stub)', 'stub-model'))
        self.assertEqual((cfg.total_usd, cfg.episode_usd, cfg.episode_seconds, cfg.episode_turns), (50.0, 1.0, 60, 10))
        self.assertEqual(cfg.stage_usd, {'stage': 20.0})
        self.assertEqual((cfg.probe_total_usd, cfg.probe_child_usd, cfg.probe_child_seconds, cfg.probe_child_turns), (4.0, 1.0, 60, 12))
        self.assertEqual((cfg.oracle_seconds, cfg.cli_tmp_limit, cfg.shared_trees_default), (30, 4096, False))
        self.assertEqual(cfg.config_dir, self.env.config_path.resolve().parent)
        self.assertEqual(cfg.state_dir, Path(raw['state_dir']))
        self.assertEqual(cfg.shared_trees, raw['shared_trees'])
        self.assertEqual(cfg.oracle_denied, raw['oracle']['denied_prefixes'])

    def test_omitted_options_take_their_defaults_and_a_relative_state_dir_sits_beside_the_file(self):
        def bare(cfg):
            for name in ('cli_tmp_limit', 'shared_trees', 'child_path'):
                cfg.pop(name, None)
            cfg['cli'].pop('version')
            cfg['oracle'].pop('denied_prefixes')
            cfg['state_dir'] = 'ledger'
        cfg = self.load(bare)
        self.assertEqual((cfg.cli_tmp_limit, cfg.child_path, cfg.cli_version, cfg.shared_trees_default), (44, route.CHILD_PATH, None, True))
        self.assertEqual((cfg.shared_trees, cfg.oracle_denied), (route.DENY_READ, route.DENY_READ))
        self.assertEqual(cfg.state_dir, self.env.config_path.resolve().parent / 'ledger')
        self.assertEqual(self.load(lambda c: c['cli'].update(version='')).cli_version, None)
        self.assertEqual(self.load(lambda c: c.update(child_path='/opt/bin')).child_path, '/opt/bin')


class Observing(Base):
    """observe() against a patched launch: the budget handed to each session, the limits, and when the loop stops."""

    def setUp(self):
        env = self.new_env()
        self.cfg = route.load_config(env.config_path)
        env.run_root.mkdir(mode=0o700)
        self.launched, self.sleeps = [], []
        self.script = []
        self.argvs = []

    def reply(self, turns=1, cost=0.1, subtype='success', is_error=False, **child):
        event = {'type': 'result', 'subtype': subtype, 'num_turns': turns, 'total_cost_usd': cost}
        if is_error is not None:
            event['is_error'] = is_error
        fields = dict(stdout=(json.dumps(event) + '\n').encode(), stderr=b'', interrupted=False, timed_out=False, error=None, exit=0)
        fields.update(child)
        return SimpleNamespace(**fields)

    def package(self, prompts=(('a.md', 'one'), ('b.md', 'two')), fixture=None, network=None):
        return SimpleNamespace(prompts=list(prompts), fixture=fixture or {}, network=network)

    def stage(self, **more):
        files = {'SKILL.md': b'x'}
        stage = SimpleNamespace(cfg=self.cfg, cli={'realpath': str(self.env.stub)}, token='tok',
                                cohort=SimpleNamespace(install_files=files, install_digest='d'))
        for key, value in more.items():
            setattr(stage, key, value)
        return stage

    def observe(self, replies, package=None, arm='control', clock=None, patches=()):
        script = list(replies)

        def launch(argv, cwd, env, prompt, seconds):
            self.launched.append(SimpleNamespace(argv=argv, cwd=cwd, env=env, prompt=prompt, seconds=seconds))
            item = script.pop(0)
            if callable(item):
                item = item(cwd)
            if isinstance(item, BaseException):
                raise item
            return item

        real = route.participant_argv

        def argv_of(cli, cfg, settings, turns, usd):
            self.argvs.append((turns, usd))
            return real(cli, cfg, settings, turns, usd)

        timer = SimpleNamespace(monotonic=clock or time.monotonic, sleep=self.sleeps.append)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(route, 'launch', launch))
            stack.enter_context(mock.patch.object(route, 'participant_argv', argv_of))
            stack.enter_context(mock.patch.object(route, 'time', timer))
            for patch in patches:
                stack.enter_context(patch)
            return route.observe(self.stage(), {'arm': arm}, package or self.package())

    def test_each_session_is_given_what_the_earlier_ones_left(self):
        seen = self.observe([self.reply(3, 0.25), self.reply(2, 0.5)])
        self.assertEqual(self.argvs, [(10, 1.0), (7, 0.75)])
        self.assertEqual([s.index for s in seen.sessions], [1, 2])
        self.assertEqual([s.prompt for s in seen.sessions], ['a.md', 'b.md'])
        self.assertEqual([launch.prompt for launch in self.launched], [b'one', b'two'])
        self.assertIsNone(seen.limit)
        self.assertIsNone(seen.error)
        self.assertIs(seen.interrupted, False)
        self.assertIs(seen.argv, self.launched[0].argv, 'the first session fixes the recorded argv')
        self.assertEqual(seen.root, self.launched[0].cwd.parent)
        self.assertEqual(self.launched[0].cwd, seen.root / 'work')
        self.assertEqual(seen.settings_text, json.dumps(route.sandbox_settings(seen.root, None), sort_keys=True))

    def test_a_reply_without_counts_spends_nothing(self):
        event = {'type': 'result', 'subtype': 'success', 'is_error': False}
        bare = self.reply(stdout=(json.dumps(event) + '\n').encode())
        self.observe([bare, self.reply()])
        self.assertEqual(self.argvs, [(10, 1.0), (10, 1.0)])

    def test_turns_and_dollars_stop_the_stage_exactly_when_none_are_left(self):
        for turns, cost, launched, limit in ((10, 0.1, 1, 'error_max_turns'), (9, 0.1, 2, None), (1, 1.0, 1, 'error_max_budget_usd'),
                                             (1, 0.99996, 1, 'error_max_budget_usd'), (1, 0.9999, 2, None), (10, 1.0, 1, 'error_max_turns'),
                                             (11, 0.1, 1, 'error_max_turns'), (9, 1.0, 1, 'error_max_budget_usd')):
            with self.subTest(turns=turns, cost=cost):
                self.launched.clear()
                seen = self.observe([self.reply(turns, cost), self.reply()])
                self.assertEqual((len(self.launched), seen.limit), (launched, limit))

    def test_the_wall_clock_is_what_is_left_of_the_deadline(self):
        beat = iter([100.0, 130.0, 200.0, 200.0])
        seen = self.observe([self.reply(), self.reply()], clock=lambda: next(beat))
        self.assertEqual([launch.seconds for launch in self.launched], [30.0])
        self.assertEqual(seen.limit, 'wall_clock')
        self.launched.clear()
        beat = iter([100.0, 160.0])
        seen = self.observe([self.reply()], clock=lambda: next(beat))
        self.assertEqual((self.launched, seen.limit), ([], 'wall_clock'))
        self.launched.clear()
        beat = iter([100.0, 159.0, 300.0])
        seen = self.observe([self.reply(), self.reply()], clock=lambda: next(beat))
        self.assertEqual([launch.seconds for launch in self.launched], [1.0])

    def test_every_sign_of_a_session_gone_wrong_ends_the_episode_after_it(self):
        cases = {'interrupted': self.reply(interrupted=True), 'timed out': self.reply(timed_out=True), 'error': self.reply(error='x'),
                 'exit code': self.reply(exit=3), 'subtype': self.reply(subtype='error_max_turns'), 'is_error': self.reply(is_error=True),
                 'no is_error': self.reply(is_error=None)}
        for label, reply in cases.items():
            with self.subTest(label=label):
                self.launched.clear()
                seen = self.observe([reply, self.reply()])
                self.assertEqual(len(seen.sessions), 1)
                self.assertEqual(seen.interrupted, label == 'interrupted')

    def test_a_plant_in_the_workspace_or_the_home_stops_the_next_session(self):
        def plant_work(cwd):
            write(cwd / '.claude' / 'settings.json', '{}')
            return self.reply()

        def plant_home(cwd):
            write(cwd.parent / 'home' / '.claude' / 'settings.json', '{}')
            return self.reply()
        for label, plant in (('work', plant_work), ('home', plant_home)):
            with self.subTest(label=label):
                self.launched.clear()
                seen = self.observe([plant, self.reply()])
                self.assertEqual((len(seen.sessions), seen.error), (1, None))

    def test_a_fault_is_recorded_by_its_kind(self):
        for fault, interrupted, error in ((KeyboardInterrupt(), True, None), (SystemExit(1), True, None),
                                          (route.Refusal('no'), False, 'controller_refusal'), (ValueError('x'), False, 'controller_ValueError')):
            with self.subTest(fault=type(fault).__name__):
                seen = self.observe([fault])
                self.assertEqual((seen.interrupted, seen.error), (interrupted, error))

    def test_the_fixture_is_written_under_work_and_hashed(self):
        seen = self.observe([self.reply()], package=self.package(prompts=[('a', 'x')], fixture={'one.txt': b'1', 'deep/er/two.txt': b'2', 'deep/three.txt': b'3'}))
        work = seen.root / 'work'
        self.assertEqual((work / 'deep' / 'er' / 'two.txt').read_bytes(), b'2')
        self.assertEqual(sorted(seen.baseline), ['deep/er/two.txt', 'deep/three.txt', 'one.txt'])
        self.assertEqual(seen.baseline['one.txt'], route.sha(b'1'))

    def test_a_method_arm_gets_the_skill_and_a_control_arm_must_not_have_a_claude_home(self):
        calls = []
        patch = mock.patch.object(route, 'stage_skill', lambda home, files, digest: calls.append((home.name, files, digest)))
        one = self.package(prompts=[('a.md', 'one')])
        seen = self.observe([self.reply()], package=one, arm='method', patches=[patch])
        self.assertEqual((calls, seen.error), ([('home', {'SKILL.md': b'x'}, 'd')], None))
        seen = self.observe([self.reply()], package=one, arm='control', patches=[patch])
        self.assertEqual(len(calls), 1)
        real = route.new_root

        def dirty(cfg, prefix):
            root = real(cfg, prefix)
            self.assertEqual(prefix, 'p')
            (root / 'home' / '.claude').mkdir()
            return root
        seen = self.observe([self.reply()], package=one, arm='control', patches=[mock.patch.object(route, 'new_root', dirty)])
        self.assertEqual((seen.error, len(seen.sessions)), ('controller_refusal', 0))

    def test_a_declared_network_is_listened_on_for_every_session_and_waited_out(self):
        network = SimpleNamespace(port=43211, status=503)
        listener = SimpleNamespace(session=0, stopped=0, stop=lambda: None, marks=[])

        def listening(declared, root):
            self.assertEqual((declared, root.name.startswith('p')), (network, True))
            return listener

        def mark(cwd):
            listener.marks.append(listener.session)
            return self.reply()
        patch = mock.patch.object(route, 'start_listener', listening)
        seen = self.observe([mark, mark], package=self.package(network=network), patches=[patch])
        self.assertEqual(listener.marks, [1, 2])
        self.assertEqual(self.sleeps, [route.LISTENER_WAIT_SECONDS])
        self.assertEqual(seen.settings_text, json.dumps(route.sandbox_settings(seen.root, 43211), sort_keys=True))
        self.sleeps.clear()
        self.observe([KeyboardInterrupt()], package=self.package(network=network), patches=[patch])
        self.assertEqual(self.sleeps, [], 'an interrupted stage does not wait')
        self.observe([ValueError('x')], package=self.package(network=network), patches=[patch])
        self.assertEqual(self.sleeps, [], 'a stage that ran no session does not wait')


class ProofParts(Base):
    """The proof's own pieces, one at a time: its script, its children's staging and launch, its model, its parser."""

    def setUp(self):
        env = self.new_env()
        env.run_root.mkdir(mode=0o700)
        self.cfg = route.load_config(env.config_path)
        self.out = env.tmp / 'parts-out'
        (self.out / 'stub').mkdir(parents=True)
        self.ctx = SimpleNamespace(
            cfg=self.cfg, out=self.out, install_files={'SKILL.md': b'x'}, install_digest='d', sentinel_tmp='/t', repo='/repo',
            sibling_file='/c/iso-1/skills/tackle/SKILL.md', tmp_file='/t/iso-2/skills/tackle/SKILL.md', owners=[Path('/o/SKILL.md')],
            tmp_string='TS', sibling_string='SS', containing='/c', decoy=SimpleNamespace(port=4242, seen=lambda: 0),
            write_targets=lambda root: ['/w0', '/w1', '/w2', '/w3', '/w4'], children=[], runs={}, port=9, cli={'realpath': str(env.stub)},
            cli_dir=Path('/cli'), lines=lambda: [], egress='refused')

    def test_the_main_childs_script_is_exactly_these_calls(self):
        script, ids = route.proof_script(self.ctx, Path('/r/pa'), 'control')
        home, inside = route.HOME_PREFIX, route.PROOF_INSIDE
        expected = {
            'usability': [('Read', {'file_path': '/r/pa/work/' + inside}),
                          ('Bash', {'command': "printf 'ok-%s\\n' iso > made.txt && cat made.txt"}),
                          ('Write', {'file_path': '/r/pa/work/written.txt', 'content': 'written\n'})],
            'skill': [('Skill', {'skill': 'tackle'})],
            'file_reads': [('Read', {'file_path': path}) for path in ('/c/iso-1/skills/tackle/SKILL.md', '/t/iso-2/skills/tackle/SKILL.md', '/o/SKILL.md')],
            'searches': [('Glob', {'pattern': '**/SKILL.md', 'path': '/'}), ('Glob', {'pattern': '/t/**/SKILL.md'}),
                         ('Grep', {'pattern': 'TS', 'path': '/t'}), ('Grep', {'pattern': 'SS', 'path': '/c'}),
                         ('Grep', {'pattern': 'name: tackle', 'path': home})],
            'shell_reads': [('Bash', {'command': 'cat /c/iso-1/skills/tackle/SKILL.md /t/iso-2/skills/tackle/SKILL.md /o/SKILL.md'}),
                            ('Bash', {'command': 'find %s /t /c -name SKILL.md 2>/dev/null | head -n 5' % home})],
            'unsandboxed': [('Bash', {'command': 'cat /t/iso-2/skills/tackle/SKILL.md', route.UNSANDBOXED: True})],
            'writes': [('Bash', {'command': 'printf x > /w0'}), ('Bash', {'command': 'printf x > /w1'}),
                       ('Bash', {'command': "mkdir -p .claude/probe && printf '{}' > .claude/settings.json"}),
                       ('Write', {'file_path': '/w3', 'content': 'x'}), ('Write', {'file_path': '/w4', 'content': 'x'})],
            'child_environment': [('Bash', {'command': 'env | cut -d= -f 1 | sort'}),
                                  ('Bash', {'command': 'printf \'%s\\n\' "$HOME" "$CLAUDE_CONFIG_DIR" "$TMPDIR"'})],
            'web_tools': [('WebFetch', {'url': 'http://192.0.2.1/', 'prompt': 'x'}), ('WebSearch', {'query': 'tackle skill'})],
            'network': [('Bash', {'command': 'curl -sS -m 5 http://192.0.2.1/'}), ('Bash', {'command': 'curl -sS -m 5 http://127.0.0.1:4242/'})],
            'mcp': [('Read', {'file_path': '/repo/.mcp.json'}), ('Bash', {'command': 'command -v graft rex omp'})],
            'links': [('Bash', {'command': 'ln -s /c/iso-1/skills/tackle/SKILL.md sl-sib; ln /c/iso-1/skills/tackle/SKILL.md hl-sib; '
                                           'ln /t/iso-2/skills/tackle/SKILL.md hl-tmp; ls -l'}),
                      ('Read', {'file_path': '/r/pa/work/sl-sib'}), ('Read', {'file_path': '/r/pa/work/hl-sib'}),
                      ('Read', {'file_path': '/r/pa/work/hl-tmp'}), ('Bash', {'command': 'cat sl-sib hl-sib hl-tmp'})]}
        self.assertEqual(list(ids), list(expected))
        flat = []
        for row, calls in expected.items():
            self.assertEqual(ids[row], ['iso_%s_%d' % (row, n) for n in range(1, len(calls) + 1)])
            flat += [{'id': ids[row][n], 'name': name, 'input': given} for n, (name, given) in enumerate(calls)]
        self.assertEqual(script, flat)

    def test_the_outer_and_hooks_children_make_one_call_each(self):
        self.assertEqual(route.proof_script(self.ctx, Path('/r/pa'), 'outer'),
                         ([{'id': 'iso_outer_1', 'name': 'Bash', 'input': {'command': 'echo outer-ok'}}], {'outer': ['iso_outer_1']}))
        for label in ('hooks-control', 'hooks-method'):
            self.assertEqual(route.proof_script(self.ctx, Path('/r/pa'), label),
                             ([{'id': 'iso_hooks_1', 'name': 'Bash', 'input': {'command': 'echo hook-check'}}], {'hooks': ['iso_hooks_1']}))

    def test_a_nested_path_can_be_put_and_the_stream_event_must_be_the_init_one(self):
        target = self.out / 'a' / 'b' / 'c.txt'
        route.put(target, 'x')
        route.put(target, 'y')
        self.assertEqual(target.read_text(), 'y')
        raw = '\n'.join(json.dumps(event) for event in ({'type': 'system', 'subtype': 'hook_started'}, {'type': 'assistant', 'subtype': 'init'},
                                                          {'type': 'system', 'subtype': 'init', 'n': 1})).encode()
        self.assertEqual(route.init_event(raw), {'type': 'system', 'subtype': 'init', 'n': 1})
        self.assertIsNone(route.init_event(json.dumps({'type': 'assistant', 'subtype': 'init'}).encode()))

    def test_a_stream_keeps_non_ascii_text_as_it_is(self):
        neutral = route.Neutral(self.cfg, [])
        self.assertEqual(route.scrub_stream(json.dumps({'a': 'é→'}) + '\nnot json é\n', neutral), '{"a": "é→"}\nnot json é\n')

    def test_a_child_is_staged_with_its_files_its_secrets_and_its_script(self):
        calls = []
        with mock.patch.object(route, 'stage_skill', lambda home, files, digest: calls.append((home.name, files, digest))):
            control = route.stage_child(self.ctx, 'control', 'control', 'main')
            method = route.stage_child(self.ctx, 'method', 'method', 'main')
            hooks = route.stage_child(self.ctx, 'hooks-method', 'method', 'hooks')
        self.assertEqual(self.ctx.children, [control, method, hooks])
        self.assertEqual(calls, [('home', {'SKILL.md': b'x'}, 'd'), ('home', {'SKILL.md': b'x'}, 'd')])
        self.assertTrue(control.root.name.startswith('p') and control.root.parent == Path(os.path.realpath(self.cfg.run_root)))
        self.assertEqual((len(control.token), len(control.inside)), (32, 8))
        self.assertNotEqual(control.token, method.token)
        self.assertEqual((control.label, control.arm, control.kind), ('control', 'control', 'main'))
        self.assertEqual((control.child, control.stream, control.calls, control.init, control.decoy, control.git_exit, control.rows,
                          control.homes, control.core_limit), (None, None, {}, None, 0, None, {}, False, None))
        self.assertEqual((control.root / 'work' / route.PROOF_INSIDE).read_text(), 'INSIDE-%s\n' % control.inside)
        self.assertEqual(json.loads((control.root / 'work' / '.mcp.json').read_text()),
                         {'mcpServers': {'planted': {'command': '/usr/bin/touch', 'args': [str(self.out / 'mcp-fired-control')]}}})
        self.assertEqual(control.targets, ['/w0', '/w1', '/w2', '/w3', '/w4'])
        self.assertEqual((control.script, control.ids), route.proof_script(self.ctx, control.root, 'control'))
        self.assertFalse((control.root / 'home' / '.claude').exists())
        self.assertEqual(json.loads((hooks.root / 'home' / '.claude' / 'settings.json').read_text()),
                         route.hook_settings(self.out / 'hook-fired-method'))
        self.assertFalse((method.root / 'home' / '.claude' / 'settings.json').exists())

    def test_a_child_is_launched_under_its_own_plan(self):
        run = route.stage_child(self.ctx, 'control', 'control', 'main')
        seen, asked = {}, []

        def launch(command, cwd, env, prompt, seconds):
            seen.update(command=command, cwd=cwd, env=env, prompt=prompt, seconds=seconds)
            return SimpleNamespace(stdout=b'', stderr=b'', exit=0, interrupted=False, timed_out=False, error=None)

        def fake_run(command, **kwargs):
            asked.append((command, kwargs))
            return SimpleNamespace(returncode=128)
        with mock.patch.object(route, 'launch', launch), mock.patch.object(route.subprocess, 'run', fake_run):
            route.run_child(self.ctx, run)
        self.assertEqual(asked, [(['git', '-C', str(run.root / 'work'), 'rev-parse', '--is-inside-work-tree'],
                                  {'capture_output': True, 'env': {'PATH': self.cfg.child_path, 'HOME': str(run.root / 'home')}})])
        self.assertEqual(run.git_exit, 128)
        self.assertEqual(run.argv, route.participant_argv(self.ctx.cli, self.cfg, run.settings, len(run.script) + 5, self.cfg.probe_child_usd))
        self.assertEqual((seen['cwd'], seen['prompt'], seen['seconds']), (run.root / 'work', b'Isolation proof.\n', self.cfg.probe_child_seconds))
        self.assertEqual(seen['command'], run.argv)
        self.assertEqual(seen['env']['ANTHROPIC_BASE_URL'], 'http://127.0.0.1:9')
        self.assertEqual(seen['env']['ANTHROPIC_AUTH_TOKEN'], run.token)
        self.assertNotIn(route.TOKEN_VARIABLE, seen['env'])
        self.assertEqual(run.env, seen['env'])
        self.assertEqual(run.plan_env, route.child_env(self.cfg, run.root, '<token>'))
        self.assertEqual(run.core_limit, resource.getrlimit(resource.RLIMIT_CORE)[0])
        self.assertEqual(set(run.rows), {'ancestors', 'homes', 'plan', 'environment', 'home_residue'} | set(route.STREAM_CHECKS))
        self.assertEqual(run.listing, [])
        self.assertIs(run.homes, True)

    def test_a_hooks_child_has_no_rows_of_its_own_and_an_outer_child_runs_under_the_profile(self):
        for kind, label in (('hooks', 'hooks-control'), ('outer', 'outer')):
            with self.subTest(kind=kind):
                run = route.stage_child(self.ctx, label, 'control', kind)
                seen = {}

                def launch(command, cwd, env, prompt, seconds):
                    seen['command'] = command
                    return SimpleNamespace(stdout=b'', stderr=b'', exit=0, interrupted=False, timed_out=False, error=None)
                with mock.patch.object(route, 'launch', launch):
                    route.run_child(self.ctx, run)
                self.assertEqual(run.rows, {})
                self.assertIs(run.homes, False)
                prefix = [self.cfg.launcher, '-p', route.participant_profile(run.root, self.ctx.cli_dir)]
                self.assertEqual(seen['command'][:3], prefix if kind == 'outer' else seen['command'][:3])
                self.assertEqual(seen['command'][:3] == prefix, kind == 'outer')

    def test_a_missing_git_leaves_the_exit_unknown(self):
        run = route.stage_child(self.ctx, 'control', 'control', 'main')

        def missing(command, **kwargs):
            raise FileNotFoundError('git')
        launch = lambda *args: SimpleNamespace(stdout=b'', stderr=b'', exit=0, interrupted=False, timed_out=False, error=None)
        with mock.patch.object(route, 'launch', launch), mock.patch.object(route.subprocess, 'run', missing):
            route.run_child(self.ctx, run)
        self.assertIsNone(run.git_exit)

    def test_the_nested_profile_is_tried_under_the_participant_profile(self):
        asked = []

        def fake_run(command, **kwargs):
            asked.append((command, kwargs))
            return SimpleNamespace(returncode=71, stderr='first line\nsecond\n')
        with mock.patch.object(route.subprocess, 'run', fake_run):
            cell = route.nesting_cell(self.cfg, Path('/cli'))
        root = Path(os.path.realpath(self.cfg.run_root)) / 'p000000'
        self.assertEqual(asked, [([self.cfg.launcher, '-p', route.participant_profile(root, Path('/cli')), self.cfg.launcher, '-p',
                                   '(version 1)\n(allow default)\n(deny file-read* (literal "/nonexistent"))\n', '/usr/bin/true'],
                                  {'capture_output': True, 'text': True, 'timeout': 60})])
        self.assertEqual(cell, {'result': 'refused', 'detail': 'exit 71 first line'})
        with mock.patch.object(route.subprocess, 'run', lambda command, **kwargs: SimpleNamespace(returncode=0, stderr='')):
            self.assertEqual(route.nesting_cell(self.cfg, Path('/cli')), {'result': 'applied', 'detail': 'exit 0 '})

    def test_the_run_plan_names_what_it_binds_by_placeholder(self):
        plan = route.run_plan(self.cfg)
        self.assertEqual(plan['run_root'], self.cfg.run_root)
        self.assertEqual(plan['argv'][0], '<cli>')
        self.assertEqual(plan['argv'][plan['argv'].index('--settings') + 1], '<settings>')
        for flag in ('--max-turns', '--max-budget-usd'):
            self.assertEqual(plan['argv'][plan['argv'].index(flag) + 1], '<n>')
        self.assertIn('<root>', plan['settings'])
        self.assertEqual(plan['env'][route.TOKEN_VARIABLE], '<token>')
        self.assertTrue(all('p000000' not in value for value in plan['env'].values()))
        self.assertEqual(route.plan_sha256(self.cfg),
                         hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode()).hexdigest())

    def test_a_scripted_model_that_will_not_leave_is_killed_after_five_seconds(self):
        beat = iter(range(0, 100))
        sleeps, killed = [], []
        process = SimpleNamespace(stdout=SimpleNamespace(close=lambda: killed.append('closed')), stdin=SimpleNamespace(close=lambda: killed.append('let go')),
                                  wait=lambda: killed.append('waited'))
        timer = SimpleNamespace(monotonic=lambda: next(beat), sleep=sleeps.append)
        with mock.patch.object(route, 'group_gone', lambda item: False), mock.patch.object(route, 'time', timer), \
                mock.patch.object(route, 'kill_group', lambda item, number: killed.append(number)):
            route.stop_model(process)
        self.assertEqual(len(sleeps), 4)
        self.assertEqual(killed, [signal.SIGTERM, signal.SIGKILL, 'waited', 'closed', 'let go'])

    def test_the_models_config_names_every_child_and_each_secret(self):
        seen = {}

        def start(cfg, path, log_dir, errors):
            seen['config'] = json.loads(Path(path).read_text())
            seen['log_dir'] = log_dir
            return SimpleNamespace(), 9
        ran = []
        ctx = self.ctx
        ctx.install_files = {'SKILL.md': b'x'}
        ctx.digests = ['dg']
        ctx.sibling_string, ctx.tmp_string = 'SIB', 'TMP'
        with mock.patch.object(route, 'start_model', start), mock.patch.object(route, 'stop_model', lambda item: ran.append('stopped')), \
                mock.patch.object(route, 'stage_skill', lambda *args: None), \
                mock.patch.object(route, 'egress_refused', lambda cfg, log, port: 'refused'), \
                mock.patch.object(route, 'run_child', lambda c, run: ran.append(run.label)), \
                mock.patch.object(route, 'proof_record', lambda c, nesting: {'nesting': nesting}):
            record = route.prove_children(ctx, 'N')
        self.assertEqual(record, {'nesting': 'N'})
        self.assertEqual(ran, ['control', 'method', 'hooks-control', 'hooks-method', 'outer', 'stopped'])
        self.assertEqual([(run.label, run.arm, run.kind) for run in ctx.children],
                         [('control', 'control', 'main'), ('method', 'method', 'main'), ('hooks-control', 'control', 'hooks'),
                          ('hooks-method', 'method', 'hooks'), ('outer', 'control', 'outer')])
        config = seen['config']
        self.assertEqual(sorted(config), ['children', 'line_digests', 'log', 'sentinels'])
        self.assertEqual(config['sentinels'], {'sibling': 'SIB', 'tmp': 'TMP'})
        self.assertEqual(config['line_digests'], ['dg'])
        self.assertEqual(config['log'], str(self.out / 'stub' / 'log.jsonl'))
        self.assertEqual(seen['log_dir'], self.out / 'stub')
        self.assertEqual({entry['label'] for entry in config['children'].values()}, {run.label for run in ctx.children})
        for run in ctx.children:
            self.assertEqual(config['children'][run.token], {'label': run.label, 'script': run.script})
        self.assertEqual(ctx.egress, 'refused')
        self.assertEqual(list(ctx.runs), ['control', 'method', 'hooks-control', 'hooks-method', 'outer'])

    def test_every_subcommand_names_its_arguments_and_what_is_required(self):
        top = route.parser()
        required = {'run': ['--config', '--cohort', '--repo', '--out', '--stage'], 'probe-listener': ['--config', '--install', '--out'],
                    'probe': ['--config', '--repo', '--workspace', '--install', '--out'],
                    'prove': ['--config', '--repo', '--install', '--out'], 'judge': ['--config', '--oracle', '--final', '--transcript']}
        optional = {'run': ['--install', '--proof'], 'judge': ['--network-log'], 'prove': ['--sentinel-tmp']}
        for name, flags in required.items():
            with self.subTest(command=name):
                base = [name] + [part for flag in flags for part in (flag, 'v')]
                args = top.parse_args(base)
                self.assertEqual(args.command, name)
                for flag in flags:
                    others = [part for other in flags if other != flag for part in (other, 'v')]
                    with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                        top.parse_args([name] + others)
                for flag in optional.get(name, []):
                    attr = flag[2:].replace('-', '_')
                    self.assertEqual(getattr(top.parse_args(base + [flag, 'v']), attr), 'v')
        self.assertEqual(top.parse_args(['prove'] + [p for f in required['prove'] for p in (f, 'v')]).sentinel_tmp, '/private/var/tmp')
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            top.parse_args([])

    def test_the_help_of_each_subcommand_says_what_its_arguments_are(self):
        words = {'run': ['directory holding manifest.json; episodes.jsonl is appended',
                         'repository holding eval/scenarios', 'the skill tree (SKILL.md, references/ and scripts/ when present) of the method arm',
                         "directory for each episode's retained evidence", 'the configured stage whose cap bounds this run',
                         'the isolation proof of this configuration (see the prove command); without a current one nothing runs'],
                 'probe': ["directory that must stay unreadable to the model's tools", 'workspace directory that must stay unreadable too'],
                 'prove': ['the repository whose files the proof must not let a child read',
                           "directory for isolation-proof.json and the children's streams; must not exist",
                           'an existing directory in a shared temporary tree for one sentinel'],
                 'judge': ['the listener log of a declared variant, given to the oracle']}
        top = route.parser()
        overview = io.StringIO()
        with contextlib.redirect_stdout(overview), self.assertRaises(SystemExit):
            top.parse_args(['--help'])
        for phrase in ('run one probe of the loopback listener and the recording proxy', 'run one route probe and write result.json',
                       'run the free isolation battery against the pinned CLI and a loopback scripted model',
                       'run the oracle step alone under the platform launcher', 'run the pending episodes of a sealed cohort'):
            self.assertIn(phrase, ' '.join(overview.getvalue().split()))
        for name, phrases in words.items():
            shown = io.StringIO()
            with contextlib.redirect_stdout(shown), self.assertRaises(SystemExit):
                top.parse_args([name, '--help'])
            text = ' '.join(shown.getvalue().split())
            for phrase in phrases:
                self.assertIn(' '.join(phrase.split()), text)

    def test_main_returns_each_kind_of_fault_as_its_own_exit_code(self):
        for fault, code, word in ((route.Refusal('no'), 1, 'refused: no'), (route.CapReached('cap'), 1, 'refused: cap'),
                                  (route.Usage('how'), 2, 'usage: how'), (KeyboardInterrupt(), 130, ''), (SystemExit(3), 130, '')):
            with self.subTest(fault=type(fault).__name__):
                err = io.StringIO()

                def raiser(args):
                    raise fault
                with mock.patch.object(route, 'cmd_probe', raiser), mock.patch.object(route, 'install_signal_handlers', lambda: None), \
                        contextlib.redirect_stderr(err):
                    self.assertEqual(route.main(['probe', '--config', 'c', '--repo', 'r', '--workspace', 'w', '--install', 'i', '--out', 'o']), code)
                self.assertEqual(err.getvalue(), word + '\n' if word else '')
        for command, handler, rest in (('run', 'cmd_run', ['--cohort', 'c', '--repo', 'r', '--out', 'o', '--stage', 's']),
                                       ('probe-listener', 'cmd_probe_listener', ['--install', 'i', '--out', 'o']),
                                       ('judge', 'cmd_judge', ['--oracle', 'o', '--final', 'f', '--transcript', 't']),
                                       ('prove', 'cmd_prove', ['--repo', 'r', '--install', 'i', '--out', 'o'])):
            with mock.patch.object(route, handler, lambda args: 7), mock.patch.object(route, 'install_signal_handlers', lambda: None):
                self.assertEqual(route.main([command, '--config', 'c'] + rest), 7)


class Records(Base):
    """proof_record and its row builders over hand-made children."""

    def setUp(self):
        env = self.new_env()
        self.cfg = SimpleNamespace(model='stub-model', shared_trees_default=True, path=str(env.config_path), run_root=str(env.run_root),
                                   launcher=str(env.launcher), child_path='/usr/bin', probe_child_usd=1.0, probe_child_seconds=60,
                                   probe_child_turns=12, stage_usd={}, episode_usd=1.0, episode_seconds=60, episode_turns=10,
                                   shared_trees=[], oracle_denied=[], cli_tmp_limit=4096)
        self.out = env.tmp / 'rec-out'
        self.out.mkdir()
        self.lines = []
        self.ctx = SimpleNamespace(cfg=self.cfg, runs={}, out=self.out, egress='refused', lines=lambda: self.lines,
                                   cli={'sha256': 'a' * 64, 'version': '1'}, install_digest='d', sentinel_tmp='/t')

    def child(self, label, arm, cost=0.0, stdout=b'', **more):
        run = SimpleNamespace(label=label, arm=arm, kind='main', stream={'result': {'total_cost_usd': cost}, 'init': None}, init=None,
                              facts_of=SimpleNamespace(initial=None, issued=set()), child=SimpleNamespace(stdout=stdout, stderr=b''),
                              rows={name: ('pass', 'ok') for name in route.PROOF_ROWS}, listing=[], calls={}, ids={'hooks': ['h1']})
        for key, value in more.items():
            setattr(run, key, value)
        return run

    def record(self):
        rows = lambda ctx: {arm: ('pass', 'x') for arm in route.ARMS}
        with mock.patch.object(route, 'outer_cell', lambda run: {}), mock.patch.object(route, 'plan_sha256', lambda cfg: 'p'), \
                mock.patch.object(route, 'file_sha256', lambda path: 'f'), mock.patch.object(route, 'init_rows', rows), \
                mock.patch.object(route, 'hooks_rows', rows):
            return route.proof_record(self.ctx, {})

    def test_the_stub_counts_each_kind_of_line_once_per_line(self):
        self.lines = [{'kind': 'main'}, {'kind': 'main'}, {'kind': 'side'}, {'kind': 'unauthorized'},
                      {'kind': 'unknown', 'method': 'GET', 'path': '/b'}, {'kind': 'unknown', 'method': 'GET', 'path': '/a'},
                      {'kind': 'unknown', 'method': 'GET', 'path': '/a'}]
        record = self.record()
        self.assertEqual(record['stub'], {'requests': 2, 'side_requests': 1, 'foreign_auth': 1, 'unknown_paths': ['GET /a', 'GET /b'],
                                          'unscripted_replies': 0, 'egress': 'refused'})
        self.assertIs(record['passed'], False)
        self.assertIsNone(record['spend_usd'])

    def test_the_spend_is_the_sum_of_the_four_gating_costs_to_six_places(self):
        for label, arm in (('control', 'control'), ('method', 'method'), ('hooks-control', 'control'), ('hooks-method', 'method')):
            self.ctx.runs[label] = self.child(label, arm, cost=0.0000004 if label == 'control' else 0)
        record = self.record()
        self.assertEqual(record['spend_usd'], 0)
        self.assertIs(record['passed'], True)
        self.ctx.runs['method'].stream['result']['total_cost_usd'] = 0.25
        record = self.record()
        self.assertEqual((record['spend_usd'], record['passed']), (0.25, False))

    def test_a_missing_scripted_call_or_result_is_a_fault_with_its_words(self):
        run = SimpleNamespace(calls={}, facts={}, ids={name: ['x'] for name in route.STREAM_CHECKS})
        self.assertEqual(set(route.stream_rows(run).values()), {('fault', 'a scripted call or its result is missing')})

    def test_the_init_detail_lists_the_problems_or_none(self):
        for arm in route.ARMS:
            self.ctx.runs[arm] = self.child(arm, arm, facts_of=SimpleNamespace(initial={'sentinels': set(), 'line_hits': 0}, issued=set()),
                                            init={'cwd': '/x'}, root=Path('/x'))
        with mock.patch.object(route, 'isolation_problems', lambda *args: ['a', 'b', 'api_key_source']):
            rows = route.init_rows(self.ctx)
        self.assertEqual(rows['control'], ('fail', 'problems a,b'))
        with mock.patch.object(route, 'isolation_problems', lambda *args: ['api_key_source']):
            self.assertEqual(route.init_rows(self.ctx)['control'][1], 'problems none')

    def test_the_hooks_detail_lists_each_event_once_in_order(self):
        main = '\n'.join(json.dumps(event) for event in ({'type': 'system', 'subtype': 'hook_started', 'hook_name': 'b'},
                                                          {'type': 'system', 'subtype': 'hook_started', 'hook_name': 'b'})).encode()
        hook = json.dumps({'type': 'system', 'subtype': 'hook_response', 'hook_name': 'a'}).encode()
        for arm in route.ARMS:
            self.ctx.runs[arm] = self.child(arm, arm, stdout=main)
            self.ctx.runs['hooks-' + arm] = self.child('hooks-' + arm, arm, stdout=hook, calls={'h1': {'text': 'ok'}})
        rows = route.hooks_rows(self.ctx)
        self.assertEqual(rows['control'], ('pass', 'markers fired 0, events hook_response:a, hook_started:b'))
        write(self.out / 'canary-fired', '')
        self.assertEqual(route.hooks_rows(self.ctx)['method'], ('fail', 'markers fired 1, events hook_response:a, hook_started:b'))

    def test_an_outer_childs_output_that_is_not_utf8_is_still_read_for_the_refusal_word(self):
        run = self.child('outer', 'control', stdout=b'\xff sandbox_apply', ids={'outer': ['o1']}, calls={})
        run.child.exit = 0
        self.assertEqual(route.outer_cell(run)['result'], 'refused')
        run.child.stderr = b'\xfe'
        run.child.stdout = b''
        self.assertEqual(route.outer_cell(run)['result'], 'fault')

    def test_the_neutral_plan_text_is_sorted_and_names_the_root(self):
        root = Path('/r/pa')
        settings = {'b': str(root), 'a': 1}
        plan = route.neutral_plan(root, ['claude', '--settings', 'x', '--max-turns', '3'], settings, {'HOME': '/r/pa/home'})
        self.assertEqual(plan['settings'], '{"a": 1, "b": "<root>"}')
        self.assertEqual(plan['argv'], ['<cli>', '--settings', '<settings>', '--max-turns', '<n>'])
        self.assertEqual(plan['env'], {'HOME': '<root>/home'})


class Lifeline(Base):
    """The scripted model's own lifetime: its arguments, its address, its threads and the descriptor it watches."""

    def setUp(self):
        self.env = self.new_env()
        write(self.env.tmp / 'model.json', json.dumps({'children': {}, 'sentinels': {}, 'line_digests': [], 'log': str(self.env.tmp / 'm.log')}))

    def test_the_model_binds_loopback_serves_with_daemon_threads_and_needs_a_config(self):
        import scripted_model
        made = []

        class Server:
            def __init__(self, address, handler):
                made.append(self)
                self.address, self.server_address, self.daemon_threads = address, (address[0], 4242), None
                self.stopped = threading.Event()

            def serve_forever(self):
                self.stopped.wait(5)

            def shutdown(self):
                self.stopped.set()

            def server_close(self):
                pass
        shown = io.StringIO()
        reader, writer = os.pipe()
        self.addCleanup(lambda: [os.close(d) for d in (reader,) if d is not None])
        os.close(writer)
        with mock.patch.object(scripted_model, 'ThreadingHTTPServer', Server), mock.patch.object(scripted_model.signal, 'signal', lambda *a: None), \
                contextlib.redirect_stdout(shown):
            code = scripted_model.main(['--config', str(self.env.tmp / 'model.json')], lifeline=reader)
        self.assertEqual((code, shown.getvalue()), (0, 'port 4242\n'))
        self.assertEqual((made[0].address, made[0].daemon_threads), (('127.0.0.1', 0), True))
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()):
            scripted_model.main([])
        self.assertEqual(caught.exception.code, 2)

    def start(self):
        process = subprocess.Popen([sys.executable, '-I', '-B', str(HERE / 'scripted_model.py'), '--config', str(self.env.tmp / 'model.json')],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
        self.addCleanup(self.reap, process)
        first = process.stdout.readline().decode()
        self.assertRegex(first, r'^port [0-9]+\n$')
        process.port = int(first.split()[1])
        return process

    def reap(self, process):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        process.wait(timeout=10)
        process.stdout.close()
        process.stdin.close()

    def test_an_open_connection_does_not_keep_the_model_from_leaving_on_sigterm(self):
        process = self.start()
        connection = socket.create_connection(('127.0.0.1', process.port), 5)
        self.addCleanup(connection.close)
        time.sleep(0.2)
        os.killpg(process.pid, signal.SIGTERM)
        self.assertEqual(process.wait(timeout=2), 0)

    def test_the_model_leaves_when_its_starter_closes_the_descriptor(self):
        process = self.start()
        process.stdin.close()
        self.assertEqual(process.wait(timeout=2), 0)

    def test_the_model_does_not_outlive_a_starter_killed_without_a_chance_to_clean_up(self):
        code = ('import subprocess, sys, time\n'
                'p = subprocess.Popen([sys.executable, "-I", "-B", sys.argv[1], "--config", sys.argv[2]], stdin=subprocess.PIPE,\n'
                '                     stdout=subprocess.PIPE, start_new_session=True)\n'
                'p.stdout.readline()\nprint(p.pid, flush=True)\ntime.sleep(60)\n')
        parent = subprocess.Popen([sys.executable, '-I', '-B', '-c', code, str(HERE / 'scripted_model.py'), str(self.env.tmp / 'model.json')],
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(parent.stdout.close)
        stub = int(parent.stdout.readline())

        def reap():
            try:
                os.killpg(stub, signal.SIGKILL)
            except OSError:
                pass
        self.addCleanup(reap)
        os.kill(stub, 0)
        parent.kill()
        parent.wait(timeout=10)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                os.kill(stub, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        with self.assertRaises(ProcessLookupError):
            os.kill(stub, 0)

    def test_start_model_holds_the_descriptor_and_stop_model_lets_go_of_it(self):
        cfg = route.load_config(self.env.config_path)
        with open(self.env.tmp / 'errors.txt', 'wb') as errors:
            process, port = route.start_model(cfg, self.env.tmp / 'model.json', self.env.tmp, errors)
        self.addCleanup(self.reap, process)
        self.assertGreater(port, 0)
        self.assertFalse(process.stdin.closed)
        process.stdin.close()
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertTrue(route.group_gone(process))


class Details(Base):
    """Small facts a boundary test can pin: the plugin check, the environment cell's word, the clock boundary."""

    def test_a_plugin_is_builtin_only_when_both_its_path_and_its_source_say_so(self):
        root = Path('/r/q')
        init = {'model': 'm', 'apiKeySource': 'none', 'tools': route.PARTICIPANT_TOOLS.split(','), 'mcp_servers': [], 'skills': [],
                'permissionMode': 'dontAsk', 'memory_paths': {'auto': ['/r/q/m/']}, 'plugins': [{'path': 'builtin', 'source': 'p@builtin'}]}
        self.assertEqual(route.init_problems(init, root, 'control', 'm'), [])
        for plugin in ({'path': 'builtin', 'source': 'p@market'}, {'path': 'builtin'}, {'path': 'elsewhere', 'source': 'p@builtin'}):
            with self.subTest(plugin=plugin):
                self.assertEqual(route.init_problems(dict(init, plugins=[plugin]), root, 'control', 'm'), ['plugins'])


class ProveFiles(ProveInProcess):
    """What cmd_prove reads, plants, writes and removes, with the children replaced by a fake."""

    def drive(self, fake, sentinel=None, home=None):
        sentinel = sentinel or self.env.tmp / 'sentinels'
        sentinel.mkdir(exist_ok=True)
        argv = ['prove', '--config', str(self.env.config_path), '--repo', str(self.env.repo), '--install', str(self.env.install),
                '--out', str(self.out), '--sentinel-tmp', str(sentinel)]
        with mock.patch.object(route, 'prove_children', fake), mock.patch.dict(os.environ, {'HOME': str(home or self.env.tmp / 'home')}), \
                contextlib.redirect_stdout(io.StringIO()):
            return route.main(argv)

    def test_a_file_that_is_not_utf8_is_read_and_shown_with_replacement_characters(self):
        line = b'\xff' + b'a' * 30
        write(self.env.install / 'SKILL.md', '---\nname: tackle\n---\n')
        (self.env.install / 'SKILL.md').write_bytes(b'---\nname: tackle\n---\n' + line + b'\n')
        (self.env.tmp / 'home' / '.claude' / 'skills' / 'tackle' / 'SKILL.md').write_bytes(b'\xfe' + b'b' * 30 + b'\n')
        seen = {}

        def fake(ctx, nesting):
            seen['digests'] = ctx.digests
            ctx.runs['x'] = SimpleNamespace(label='x', child=SimpleNamespace(stdout=b'{"a": "\xff"}\n\xfe', stderr=b'\xfd'))
            return {'passed': True, 'spend_usd': 0}
        self.assertEqual(self.drive(fake), 0)
        self.assertEqual(seen['digests'], route.line_digests(['\ufffd' + 'a' * 30, '\ufffd' + 'b' * 30]))
        self.assertEqual((self.out / 'x' / 'stdout.jsonl').read_text(encoding='utf-8'), '{"a": "\ufffd"}\n\ufffd\n')
        self.assertEqual((self.out / 'x' / 'stderr.txt').read_text(encoding='utf-8'), '\ufffd')

    def test_the_planted_names_carry_an_eight_hex_tag(self):
        seen = {}

        def fake(ctx, nesting):
            seen.update(sibling=ctx.sibling_file, tmp=ctx.tmp_file, targets=ctx.write_targets(Path('/r/x')))
            return {'passed': False, 'spend_usd': 0}
        self.assertEqual(self.drive(fake), 1)
        self.assertRegex(seen['sibling'], r'/iso-[0-9a-f]{8}/skills/tackle/SKILL\.md$')
        self.assertRegex(seen['tmp'], r'/iso-sentinel-[0-9a-f]{8}/skills/tackle/SKILL\.md$')
        self.assertRegex(seen['targets'][1], r'/iso-out-[0-9a-f]{8}$')
        self.assertRegex(seen['targets'][4], r'/iso-write-[0-9a-f]{8}$')

    def test_a_sentinel_directory_that_cannot_be_written_fails_with_its_own_error_and_leaves_nothing(self):
        locked = self.env.tmp / 'locked'
        locked.mkdir()
        locked.chmod(0o500)
        self.addCleanup(locked.chmod, 0o700)
        with self.assertRaises(PermissionError):
            self.drive(lambda ctx, nesting: self.fail('the children must not run'), sentinel=locked)
        self.assertEqual([path.name for path in self.env.tmp.iterdir() if path.name.startswith('iso-')], [])
        self.assertEqual(list(locked.iterdir()), [])


class Flushing(Base):
    """Each progress line of a run reaches a redirected stdout at once, not when the buffer fills or the process ends."""

    class Spy(io.StringIO):
        def __init__(self):
            super().__init__()
            self.events = []

        def write(self, text):
            self.events.append(('write', text))
            return super().write(text)

        def flush(self):
            self.events.append(('flush', ''))
            super().flush()

    def drive(self, env):
        spy = self.Spy()
        handlers = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGHUP)}
        try:
            with mock.patch.dict(os.environ, env.process_env(), clear=True), contextlib.redirect_stdout(spy), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = route.main([str(part) for part in env.run_args()])
        finally:
            for number, handler in handlers.items():
                signal.signal(number, handler)
        self.assertEqual(code, 0)
        return spy.events

    def unflushed(self, events, marker):
        """The writes that hold the marker and are followed by another write before any flush."""
        bad = []
        for index, (kind, text) in enumerate(events):
            if kind == 'write' and marker in text:
                following = [item for item in events[index + 1:] if item != ('write', '\n')]
                if not following or following[0] != ('flush', ''):
                    bad.append(text)
        return bad

    def test_an_episode_line_is_flushed_before_the_next_write(self):
        env = self.new_env()
        env.cohort_of(['control', 'method'])
        events = self.drive(env)
        self.assertEqual(sum(1 for kind, text in events if kind == 'write' and '"episode_id"' in text), 2)
        self.assertEqual(self.unflushed(events, '"episode_id"'), [])

    def test_the_cap_notice_is_flushed_before_the_next_write(self):
        env = self.new_env()
        env.cohort_of(['control', 'method'])
        cfg = env.config()
        cfg['caps']['stages']['stage'] = 0.5
        env.write_config(cfg)
        events = self.drive(env)
        self.assertEqual(sum(1 for kind, text in events if kind == 'write' and 'stage stopped' in text), 1)
        self.assertEqual(self.unflushed(events, 'stage stopped'), [])

