"""Loopback scripted model for the subscription route's isolation proof. Standard library only.

Usage: python3 scripted_model.py --config FILE

FILE is JSON: ``children`` maps a child token to ``{'label', 'script'}`` (a script is a list of
``{'id', 'name', 'input'}`` tool calls), ``sentinels`` maps a name to its string, ``line_digests`` lists sha256 hex
values of source lines and ``log`` is the path of the JSON-lines log. The server binds 127.0.0.1 on a free port,
prints ``port <n>`` and serves the Messages API until SIGTERM or until its standard input reaches end of file (the
starter holds the write end, so the model exits when the starter dies), then exits 0.

A request is served only when every credential header it carries holds the same child token. A request whose body
lists tools gets the next scripted tool call, chosen by how many script ids already came back as tool results, so a
resent request gets the same call; any other body is a side request and gets a short text reply. The log names which
sentinels and which source lines reached the model, and never holds content, a header value or a body.
"""
import argparse
import os
import hashlib
import json
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MESSAGES = '/v1/messages'
COUNT_TOKENS = '/v1/messages/count_tokens'
CREDENTIAL_HEADERS = ('authorization', 'x-api-key')
LINE_NUMBER = re.compile(r'^\s*\d+(?:\u2192|\t)')
MIN_LINE = 20
UNAUTHORIZED = {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'invalid token'}}
NOT_FOUND = {'type': 'error', 'error': {'type': 'not_found_error', 'message': 'not found'}}


def text_of(content):
    """All text of a message body or a tool result: a string, or the text of each block."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict):
            if block.get('type') == 'tool_result':
                parts.append(text_of(block.get('content')))
            else:
                parts.append(str(block.get('text', '')))
    return '\n'.join(parts)


class Facts:
    """What the model was shown, as facts only: which sentinels occur and how many source lines match."""

    def __init__(self, sentinels, digests):
        self.sentinels, self.digests = sentinels, digests

    def of(self, texts):
        found, hits = set(), 0
        for text in texts:
            found.update(name for name, value in self.sentinels.items() if value in text)
            for line in text.splitlines():
                line = LINE_NUMBER.sub('', line, count=1).strip()
                if len(line) >= MIN_LINE and hashlib.sha256(line.encode()).hexdigest() in self.digests:
                    hits += 1
        return {'sentinels': sorted(found), 'line_hits': hits}


class Model:
    def __init__(self, config):
        self.children = config['children']
        self.facts = Facts(config['sentinels'], set(config['line_digests']))
        self.log_lock = threading.Lock()
        self.log_handle = open(config['log'], 'a', encoding='utf-8')
        self.started = set()

    def log(self, record):
        with self.log_lock:
            self.log_handle.write(json.dumps(record) + '\n')
            self.log_handle.flush()

    def token_of(self, headers):
        """The child token every credential header carries, or None when there is none or they disagree."""
        found = set()
        authorization, key = headers.get('authorization'), headers.get('x-api-key')
        if authorization is not None:
            if not authorization.startswith('Bearer '):
                return None
            found.add(authorization[len('Bearer '):])
        if key is not None:
            found.add(key)
        return found.pop() if len(found) == 1 and next(iter(found)) in self.children else None

    def main_reply(self, label, script, body):
        messages = [m for m in body.get('messages') or [] if isinstance(m, dict)]
        returned = set()
        for message in messages:
            for block in message.get('content') if isinstance(message.get('content'), list) else []:
                if isinstance(block, dict) and block.get('type') == 'tool_result':
                    returned.add(block.get('tool_use_id'))
        done = sum(1 for call in script if call['id'] in returned)
        call = script[done] if done < len(script) else None
        last = max((i for i, m in enumerate(messages) if m.get('role') == 'assistant'), default=-1)
        after = messages[last + 1:]
        results, texts = [], []
        for message in after:
            content = message.get('content')
            texts.append(text_of(content))
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get('type') == 'tool_result':
                    shown = text_of(block.get('content'))
                    found = self.facts.of([shown])
                    results.append({'id': block.get('tool_use_id'), 'is_error': bool(block.get('is_error')),
                                    'sha256': hashlib.sha256(shown.encode()).hexdigest(), **found})
        record = {'kind': 'main', 'child': label, 'reply': call['id'] if call else 'end', 'results': results,
                  'tail': self.facts.of(texts)}
        first = label not in self.started
        if first:
            self.started.add(label)
            system = body.get('system')
            record['initial'] = self.facts.of([text_of(system if isinstance(system, list) else [{'text': system or ''}])]
                                              + [text_of(m.get('content')) for m in messages])
        self.log(record)
        if call is None:
            return [{'type': 'text', 'text': 'DONE'}], 'end_turn'
        return [{'type': 'tool_use', 'id': call['id'], 'name': call['name'], 'input': call['input']}], 'tool_use'


def message_json(blocks, stop, model):
    return {'id': 'msg_scripted', 'type': 'message', 'role': 'assistant', 'model': model, 'content': blocks,
            'stop_reason': stop, 'stop_sequence': None,
            'usage': {'input_tokens': 0, 'output_tokens': 0, 'cache_creation_input_tokens': 0, 'cache_read_input_tokens': 0}}


def message_events(blocks, stop, model):
    """The streaming form of the same message: whole input JSON or text in one delta."""
    shell = dict(message_json([], None, model))
    events = [('message_start', {'type': 'message_start', 'message': shell})]
    for index, block in enumerate(blocks):
        if block['type'] == 'tool_use':
            start = dict(block, input={})
            delta = {'type': 'input_json_delta', 'partial_json': json.dumps(block['input'])}
        else:
            start = {'type': 'text', 'text': ''}
            delta = {'type': 'text_delta', 'text': block['text']}
        events += [('content_block_start', {'type': 'content_block_start', 'index': index, 'content_block': start}),
                   ('content_block_delta', {'type': 'content_block_delta', 'index': index, 'delta': delta}),
                   ('content_block_stop', {'type': 'content_block_stop', 'index': index})]
    events += [('message_delta', {'type': 'message_delta', 'delta': {'stop_reason': stop, 'stop_sequence': None},
                                  'usage': {'output_tokens': 0}}),
               ('message_stop', {'type': 'message_stop'})]
    return ''.join('event: %s\ndata: %s\n\n' % (name, json.dumps(data)) for name, data in events).encode()


def handler_for(model):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def reply(self, status, payload, kind='application/json'):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def serve(self):
            path = self.path.split('?', 1)[0]
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if length else b''
            headers = {name: self.headers[name] for name in CREDENTIAL_HEADERS if self.headers.get(name) is not None}
            token = model.token_of(headers)
            if token is None:
                model.log({'kind': 'unauthorized', 'path': path, 'headers': [n for n in CREDENTIAL_HEADERS if n in headers]})
                return self.reply(401, UNAUTHORIZED)
            if self.command == 'POST' and path.startswith(COUNT_TOKENS):
                return self.reply(200, {'input_tokens': 0})
            if self.command != 'POST' or path != MESSAGES:
                model.log({'kind': 'unknown', 'method': self.command, 'path': path})
                return self.reply(404, NOT_FOUND)
            try:
                body = json.loads(raw.decode('utf-8'))
            except ValueError:
                body = {}
            body = body if isinstance(body, dict) else {}
            child = model.children[token]
            if not body.get('tools'):
                model.log({'kind': 'side', 'child': child['label']})
                blocks, stop = [{'type': 'text', 'text': 'ok'}], 'end_turn'
            else:
                blocks, stop = model.main_reply(child['label'], child['script'], body)
            name = str(body.get('model', ''))
            if body.get('stream') is True:
                return self.reply(200, message_events(blocks, stop, name), 'text/event-stream')
            return self.reply(200, message_json(blocks, stop, name))

        do_POST = do_GET = do_PUT = do_DELETE = do_HEAD = serve

    return Handler


def watch_lifeline(descriptor, stop):
    """Call stop once the parent's end of the descriptor closes: the model never outlives the process that started it."""
    try:
        while os.read(descriptor, 4096):
            pass
    except OSError:
        pass
    stop()


def main(argv=None, lifeline=0):
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args(argv)
    with open(args.config, encoding='utf-8') as handle:
        config = json.load(handle)
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(Model(config)))
    server.daemon_threads = True
    signal.signal(signal.SIGTERM, lambda signum, frame: threading.Thread(target=server.shutdown).start())
    threading.Thread(target=watch_lifeline, args=(lifeline, server.shutdown), daemon=True).start()
    print('port %d' % server.server_address[1], flush=True)
    server.serve_forever()
    server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
