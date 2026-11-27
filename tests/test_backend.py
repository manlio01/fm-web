import io
import json
import unittest
from unittest.mock import Mock, patch
from fm_web.backend import AppleBackend


class BackendTests(unittest.TestCase):
    @patch('fm_web.backend.UnixConnection')
    def test_forwarded_payload_and_streamed_text(self, connection):
        original = {'model': 'fm-web', 'messages': [{'role': 'system', 'content': 'Italian'},
                    {'role': 'user', 'content': 'Hello'}], 'temperature': 0.2, 'stream': True}
        stream = io.BytesIO(b'data: {"choices":[{"delta":{"content":"Ciao "}}]}\n\n'
                            b'data: {"choices":[{"delta":{"content":"mondo"}}]}\n\n'
                            b'data: [DONE]\n\n')
        stream.status = 200
        connection.return_value.getresponse.return_value = stream
        backend = AppleBackend()
        backend.socket_path = '/tmp/test.sock'
        pieces = []
        self.assertEqual(backend.respond(original, on_delta=pieces.append), 'Ciao mondo')
        self.assertEqual(pieces, ['Ciao ', 'mondo'])
        sent = json.loads(connection.return_value.request.call_args.args[2])
        self.assertEqual(sent['messages'], original['messages'])
        self.assertEqual(sent['model'], 'system')
        self.assertTrue(sent['stream'])
        self.assertEqual(sent['temperature'], 0.2)
        self.assertEqual(original['model'], 'fm-web')
        connection.return_value.close.assert_called_once()
