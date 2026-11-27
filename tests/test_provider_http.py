"""Loopback-only integration checks, no Apple model or internet required."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock

from fm_web.provider import ProviderServer


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        model = Mock()
        model.respond.return_value = 'Local answer.'
        self.server = ProviderServer(Path(self.tmp.name), model=model)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def send(self, path='/v1/chat/completions', body=None, headers=None, method='POST'):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            auth = {'Authorization': 'Bearer ' + self.server.token, 'Content-Type': 'application/json'}
            if headers:
                auth.update(headers)
            conn.request(method, path, json.dumps(body) if body is not None else None, auth)
            res = conn.getresponse()
            return res.status, res.read().decode()
        finally:
            conn.close()

    def test_nonstreaming_and_models(self):
        status, text = self.send('/v1/models', method='GET')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(text)['data'][0]['id'], 'fm-web')
        status, text = self.send(body={'model': 'fm-web', 'messages': [{'role': 'user', 'content': 'hello'}]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(text)['choices'][0]['message']['content'], 'Local answer.')

    def test_streaming_protocol_has_content_stop_and_done(self):
        status, text = self.send(body={'model': 'fm-web', 'stream': True, 'messages': [{'role': 'user', 'content': 'help:'}]})
        self.assertEqual(status, 200)
        events = [x[6:] for x in text.splitlines() if x.startswith('data: ')]
        self.assertEqual(events[-1], '[DONE]')
        self.assertEqual(json.loads(events[-2])['choices'][0]['finish_reason'], 'stop')
        self.assertIn('web:', json.loads(events[1])['choices'][0]['delta']['content'])

    def test_auth_host_and_origin(self):
        self.assertEqual(self.send('/v1/models', method='GET', headers={'Authorization': 'Bearer wrong'})[0], 401)
        self.assertEqual(self.send('/v1/models', method='GET', headers={'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.send('/v1/models', method='GET', headers={'Host': 'evil.example'})[0], 403)

    def test_unsupported_model_and_bad_messages(self):
        self.assertEqual(self.send(body={'model': 'system'})[0], 400)
        self.assertEqual(self.send(body={'model': 'fm-web', 'messages': []})[0], 400)
        self.assertEqual(self.send('/missing', body={})[0], 404)
