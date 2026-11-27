import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fm_web.core import Policy, Source, UserError
from fm_web.provider import Conversation, message_text, check_backend, native_commands


def request(*texts, stream=False):
    return {'model': 'system', 'stream': stream,
            'messages': [{'role': 'user', 'content': t} for t in texts]}


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.model = Mock()
        self.model.respond.return_value = 'A local answer.'
        self.chat = Conversation(self.path, self.model)

    def test_colon_commands_are_not_sent_to_model(self):
        self.assertIn('web:', self.chat.respond(request('help:')))
        self.assertIn('persistently', self.chat.respond(request('help:', 'block: example.com')))
        self.assertEqual(Policy(self.path).blocked, ['example.com'])
        self.model.respond.assert_not_called()

    def test_continuation_uses_server_history(self):
        self.chat.respond(request('Remember the word apricot.'))
        self.chat.respond(request('Remember the word apricot.', 'What word?'))
        payload = json.loads(self.model.respond.call_args.args[0])
        self.assertEqual(payload['recent_conversation'][0][0], 'Remember the word apricot.')

    def test_block_clears_history_even_when_client_resends_it(self):
        self.chat.respond(request('Initial question'))
        self.chat.app.sources = [Source('https://bad.test/page', 'Bad', 'SECRET_EVIDENCE', 'page excerpt', 'today')]
        self.chat.respond(request('Initial question', 'block: 1'))
        payload = request('Initial question', 'block: 1', 'What do you know?')
        payload['messages'].insert(1, {'role': 'assistant', 'content': 'SECRET_EVIDENCE from bad.test'})
        self.chat.respond(payload)
        model_input = self.model.respond.call_args.args[0]
        self.assertNotIn('SECRET_EVIDENCE', model_input)
        self.assertNotIn('Initial question', model_input)
        self.assertEqual(Policy(self.path).blocked, ['bad.test'])

    def test_new_native_chat_discards_previous_session(self):
        self.chat.respond(request('old secret'))
        self.chat.respond(request('fresh question'))
        self.assertEqual(json.loads(self.model.respond.call_args.args[0])['recent_conversation'], [])

    def test_external_policy_change_invalidates_evidence(self):
        self.chat.respond(request('old question'))
        self.chat.app.sources = [Source('https://bad.test', 'Bad', 'SECRET', 'page', 'today')]
        Policy(self.path).change('bad.test', True)
        self.chat.respond(request('old question', 'new question'))
        self.assertNotIn('SECRET', self.model.respond.call_args.args[0])

    def test_text_parts_supported_images_rejected(self):
        self.assertEqual(message_text([{'type': 'text', 'text': 'hello'}]), 'hello')
        with self.assertRaises(UserError):
            message_text([{'type': 'image_url', 'image_url': {'url': 'file:///secret'}}])

    def test_invalid_messages_rejected(self):
        for payload in ({}, {'messages': []}, {'messages': ['oops']}, {'messages': [{'role': 'assistant', 'content': 'x'}]}):
            with self.assertRaises(UserError):
                self.chat.respond(payload)

    def test_backend_guard_prevents_global_provider_recursion(self):
        with patch('shutil.which', return_value='/usr/bin/fm'), patch('subprocess.run') as run:
            run.return_value = Mock(returncode=0, stdout='http://127.0.0.1:8766/v1')
            with self.assertRaises(UserError):
                check_backend()
            run.return_value.stdout = '(none)\n'
            self.assertEqual(check_backend(), '/usr/bin/fm')

    @patch('fm_web.cli.dispatch', return_value='Search answer [1]')
    def test_web_prefix_routes_to_research(self, dispatch):
        self.assertEqual(self.chat.respond(request('web: gas prices')), 'Search answer [1]')
        self.assertEqual(dispatch.call_args.args[1], '/web gas prices')

    @patch('fm_web.core.search')
    def test_pasted_command_sequence_rejected_before_search(self, search):
        for text in ('web: "bombola" "GPL" "10 kg" prezzo sources: block: 1 retry:',
                     'web: gas prices\nsources:\nblock: 1\nretry:'):
            response = self.chat.respond(request(text))
            self.assertIn('one command per message', response)
        search.assert_not_called()
        self.assertEqual(Policy(self.path).blocked, [])

    def test_native_command_hints_preserve_source_urls(self):
        self.assertEqual(native_commands('Try /read URL or /blocked. https://example.com/read'),
                         'Try read: URL or blocked:. https://example.com/read')
