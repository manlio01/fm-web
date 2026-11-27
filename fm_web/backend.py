"""Private connection to Apple's original CLI, never the PATH wrapper."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

from .core import UserError

APPLE_FM = '/usr/bin/fm'


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__('localhost', timeout=180)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class AppleBackend:
    def __enter__(self):
        # Short path stays within the Unix socket path limit on macOS.
        self.directory = tempfile.TemporaryDirectory(prefix='fmw-', dir='/tmp')
        self.socket_path = str(Path(self.directory.name) / 'model.sock')
        self.log = tempfile.TemporaryFile()
        self.process = subprocess.Popen([APPLE_FM, 'serve', '--socket', self.socket_path],
                                        stdout=self.log, stderr=self.log)
        try:
            for _ in range(100):
                if self.process.poll() is not None:
                    raise UserError('Apple fm serve could not start. Try /usr/bin/fm models.')
                if Path(self.socket_path).exists():
                    os.chmod(self.socket_path, 0o600)
                    return self
                time.sleep(0.1)
            raise UserError('Timed out starting the local Apple model server.')
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.log.close()
        self.directory.cleanup()

    def respond(self, payload, on_delta=None):
        # Preserve all conversation messages, instructions and generation options.
        # Select only Apple's built-in model; use SSE when a delta callback exists.
        request = dict(payload, model='system', stream=on_delta is not None)
        request.pop('stream_options', None)
        conn = UnixConnection(self.socket_path)
        try:
            conn.request('POST', '/v1/chat/completions', json.dumps(request), {'Content-Type': 'application/json'})
            response = conn.getresponse()
            if response.status == 200 and on_delta is not None:
                parts = []
                while True:
                    raw = response.readline()
                    if not raw:
                        break
                    line = raw.decode('utf-8').strip()
                    if not line:
                        continue
                    if not line.startswith('data:'):
                        continue
                    event = line[5:].strip()
                    if event == '[DONE]':
                        break
                    data = json.loads(event)
                    if 'error' in data:
                        raise UserError('Apple model: ' + str(data['error']))
                    for choice in data.get('choices', []):
                        text = choice.get('delta', {}).get('content')
                        if isinstance(text, str) and text:
                            parts.append(text)
                            on_delta(text)
                return ''.join(parts)
            data = json.loads(response.read())
            if response.status != 200:
                raise UserError('Apple model: ' + str(data.get('error', data)))
            return data['choices'][0]['message']['content']
        except (KeyError, TypeError, ValueError) as exc:
            raise UserError('Invalid response from the local Apple model server.') from exc
        finally:
            conn.close()
