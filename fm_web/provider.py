"""Loopback Chat Completions adapter for the native fm chat interface.

One server represents one conversation. Client transcripts are used only to
identify new conversations; old client evidence is never replayed to the model.
"""
from __future__ import annotations

import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import threading
import time
import uuid

from .core import Companion, Policy, UserError, clean
from .sessions import Sessions

def native_commands(text):
    return re.sub(r"(?<!\S)/(web|read|sources|block|ignore|unblock|blocked|retry|new|help)\b", r"\1:", text)


COMMANDS = {'web', 'read', 'sources', 'block', 'ignore', 'unblock', 'blocked', 'retry', 'new', 'help', 'sessions'}
PROVIDER_HELP = """fm-web provider • commands for native fm chat:
web: QUESTION — search and answer with sources
read: URL — read a page
sources: — show current evidence
block: DOMAIN|URL|NUMBER — persistently exclude a source
ignore: URL|NUMBER — exclude a page for this research
retry: — repeat research with exclusions
blocked: — list saved rules
unblock: DOMAIN|URL — remove a rule
new: — clear the provider conversation
sessions: — manage saved Apple chat sessions
help: — show these commands
Send ONE command per message; wait for the answer before sending the next.
Ordinary messages use Apple chat without web evidence. Use web: for each new web question.
"""


def message_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if not all(isinstance(p, dict) and p.get('type') == 'text' and isinstance(p.get('text'), str) for p in content):
            raise UserError('This provider accepts text only; images and tool calls are unsupported.')
        return '\n'.join(p['text'] for p in content)
    raise UserError('Message content must be text.')


class Conversation:
    def __init__(self, directory: Path, model=None, chat_backend=None):
        self.app = Companion(Policy(directory), model)
        self.directory = directory
        self.user_fingerprints = []
        self.lock = threading.Lock()
        self.chat_backend = chat_backend
        self.reset_user_count = 0
        self.sessions = Sessions()

    def respond(self, payload, on_delta=None):
        from .cli import dispatch
        messages = payload.get('messages')
        if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) for m in messages):
            raise UserError('A nonempty messages array is required.')
        if messages[-1].get('role') != 'user':
            raise UserError('The final message must be a user message.')
        users = [message_text(m.get('content')) for m in messages if m.get('role') == 'user']
        question = users[-1].strip()
        if not question:
            raise UserError('Use a nonempty message.')
        fingerprints = [hashlib.sha256(t.encode()).hexdigest() for t in users]
        with self.lock:
            # New native chat / changed transcript: discard the old session. Do
            # not import assistant messages, even when resuming a saved fm chat.
            if fingerprints[:-1] != self.user_fingerprints:
                self.app = Companion(Policy(self.directory), self.app.model)
                self.reset_user_count = 0
                self.sessions.pending = None
                # Resumed transcripts must not replay evidence from old research.
                for index, text in enumerate(users[:-1], 1):
                    if text.partition(':')[0].lower() in {'web', 'read', 'block', 'ignore', 'new', 'retry'}:
                        self.reset_user_count = index
            policy = Policy(self.directory)
            if policy.blocked != self.app.policy.blocked:
                self.app.invalidate()
                self.reset_user_count = len(users) - 1
            self.app.policy = policy
            self.user_fingerprints = fingerprints
            command, sep, argument = question.partition(':')
            is_command = bool(sep and command.lower() in COMMANDS)
            if sep and command.lower() in COMMANDS:
                command = command.lower()
                if command == 'help':
                    return PROVIDER_HELP
                question = '/' + command + ' ' + argument.strip()
                if command in {'web', 'read', 'block', 'ignore', 'new', 'retry'}:
                    self.reset_user_count = len(users)
            try:
                if is_command and command == 'sessions':
                    return self.sessions.handle(argument)
                if self.chat_backend is not None and not is_command:
                    kept = []
                    user_number = 0
                    command_turn = False
                    for message in messages:
                        if message.get('role') == 'user':
                            user_number += 1
                            text = message_text(message.get('content')).strip()
                            name, colon, _ = text.partition(':')
                            command_turn = bool(colon and name.lower() in COMMANDS)
                        if message.get('role') in ('system', 'developer') or (user_number > self.reset_user_count and not command_turn):
                            kept.append(message)
                    forwarded = dict(payload, messages=kept)
                    if on_delta is not None:
                        return clean(self.chat_backend.respond(forwarded, on_delta=on_delta))
                    return clean(self.chat_backend.respond(forwarded))
                return native_commands(clean(dispatch(self.app, question)))
            except (UserError, OSError, http.client.HTTPException) as exc:
                return 'fm-web: ' + native_commands(clean(str(exc)))


class ProviderServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, directory, port=0, model=None, chat_backend=None):
        self.token = secrets.token_urlsafe(32)
        self.conversation = Conversation(directory, model, chat_backend)
        super().__init__(('127.0.0.1', port), Handler)
        self.conversation.sessions.active_provider = self.base_url

    @property
    def base_url(self):
        return f'http://127.0.0.1:{self.server_port}/v1'


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass  # Do not log prompts, tokens, URLs or answers.

    def authorized(self):
        expected_host = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') != expected_host or self.headers.get('Origin'):
            self.json_reply(403, {'error': {'message': 'Only local non-browser clients are accepted.'}})
            return False
        if not hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + self.server.token):
            self.json_reply(401, {'error': {'message': 'Missing or invalid provider token.'}})
            return False
        return True

    def json_reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_GET(self):
        if not self.authorized():
            return
        if self.path in ('/v1/models', '/models'):
            self.json_reply(200, {'object': 'list', 'data': [
                {'id': 'fm-web', 'object': 'model', 'created': 0, 'owned_by': 'fm-web'}]})
        else:
            self.json_reply(404, {'error': {'message': 'Unknown endpoint.'}})

    def do_POST(self):
        if not self.authorized():
            return
        if self.path not in ('/v1/chat/completions', '/chat/completions'):
            self.json_reply(404, {'error': {'message': 'Unknown endpoint.'}})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1_000_000 or self.headers.get('Transfer-Encoding'):
                raise UserError('Request must have Content-Length between 1 and 1,000,000 bytes.')
            self.connection.settimeout(20)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise UserError('Expected a JSON object.')
            if payload.get('model', 'fm-web') != 'fm-web':
                raise UserError('Only the local system model is supported.')
            if payload.get('tools'):
                raise UserError('Client tool definitions are unsupported; use web: or read:.')
            if not isinstance(payload.get('stream', False), bool):
                raise UserError('stream must be a boolean.')
            if payload.get('stream'):
                self.stream_reply(payload)
            else:
                answer = self.server.conversation.respond(payload)
                self.json_reply(200, {'id': 'chatcmpl-' + uuid.uuid4().hex, 'object': 'chat.completion',
                    'created': int(time.time()), 'model': 'fm-web',
                    'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': answer}, 'finish_reason': 'stop'}]})
        except (ValueError, UserError) as exc:
            self.json_reply(400, {'error': {'message': clean(str(exc))}})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    def stream_reply(self, payload):
        output = queue.Queue()
        def generate():
            try:
                answer = self.server.conversation.respond(payload, on_delta=lambda text: output.put(('delta', text)))
                output.put(('done', answer))
            except Exception as exc:
                output.put(('error', 'fm-web: ' + (clean(str(exc)) if isinstance(exc, UserError) else 'Provider failed; try again.')))
        threading.Thread(target=generate, daemon=True).start()
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        identifier = 'chatcmpl-' + uuid.uuid4().hex
        created = int(time.time())
        def event(delta, finish=None):
            data = {'id': identifier, 'object': 'chat.completion.chunk', 'created': created,
                    'model': 'fm-web', 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
            self.wfile.write(('data: ' + json.dumps(data) + '\n\n').encode())
            self.wfile.flush()
        event({'role': 'assistant', 'content': ''})
        streamed = False
        while True:
            try:
                kind, answer = output.get(timeout=5)
                if kind == 'delta':
                    event({'content': clean(answer)})
                    streamed = True
                    continue
                if not streamed or kind == 'error':
                    event({'content': answer})
                break
            except queue.Empty:
                self.wfile.write(b': working\n\n')
                self.wfile.flush()
        # Ordinary chat streams Apple deltas; web research remains buffered.
        event({}, 'stop')
        self.wfile.write(b'data: [DONE]\n\n')
        self.wfile.flush()


def check_backend():
    binary = '/usr/bin/fm' if Path('/usr/bin/fm').is_file() else shutil.which('fm')
    if not binary:
        raise UserError("Apple's fm CLI was not found.")
    # A default external provider can cause recursion or send local evidence to
    # the cloud. Require the built-in default; never modify user configuration.
    result = subprocess.run([binary, 'config', 'get', 'default-model-provider'], capture_output=True, text=True, timeout=10)
    if result.returncode or result.stdout.strip() not in ('', '(none)'):
        raise UserError('A default model provider is configured (or could not be checked). Use the built-in fm provider before starting fm-web; do not set fm-web as the global default provider.')
    return binary


def run_provider(directory: Path, port=0, native=False, chat_args=()):
    binary = check_backend()
    from .backend import AppleBackend
    with AppleBackend() as backend, ProviderServer(directory, port, chat_backend=backend) as server:
        if native:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            print('Opening native fm chat with local web support. Type help: for commands.', flush=True)
            try:
                return subprocess.call([binary, 'chat', *chat_args, '--model', 'fm-web', '--model-provider', server.base_url,
                    '--model-provider-header', 'Authorization: Bearer ' + server.token])
            except KeyboardInterrupt:
                return 130
            finally:
                server.shutdown()
                worker.join()
        print('Local provider ready (one conversation per server). In another terminal run:\n', flush=True)
        print(f"fm chat --model fm-web --model-provider {server.base_url} --model-provider-header 'Authorization: Bearer {server.token}'", flush=True)
        print('\nKeep this terminal open. Type help: in fm chat. Ctrl-C stops the provider.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
