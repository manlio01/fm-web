import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fm_web.wrapper import compatible_chat, install, uninstall, main
from fm_web.core import UserError
from fm_web.provider import Conversation


class WrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.apple = self.path / 'apple-fm'
        self.apple.write_text('original')
        patcher = patch('fm_web.wrapper.APPLE_FM', str(self.apple))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_dispatch_keeps_unsupported_options_native(self):
        self.assertTrue(compatible_chat(['chat']))
        self.assertTrue(compatible_chat(['chat', '--instructions', 'Italian only', '--ax-screen-reader']))
        for args in [['models'], ['chat', '--model', 'pcc'], ['chat', '--resume', 'session'],
                     ['chat', '--continue'], ['chat', '--tool', 'ocr'], ['chat', '--help'],
                     ['chat', '--model-provider=https://example.com'], ['chat', '-i'], ['chat', '--future-flag']]:
            self.assertFalse(compatible_chat(args))

    def test_install_refuses_overwrite_uninstall_owns_only_its_file(self):
        target = install(self.path / 'bin')
        self.assertIn('fm_web.wrapper', target.read_text())
        self.assertIn('"$@"', target.read_text())
        with self.assertRaises(UserError):
            install(self.path / 'bin')
        uninstall(self.path / 'bin')
        target.write_text('someone else')
        with self.assertRaises(UserError):
            uninstall(self.path / 'bin')
        self.assertEqual(self.apple.read_text(), 'original')

    @patch('os.execv')
    def test_other_commands_forward_exact_arguments(self, execute):
        main(['respond', 'literal $(no-shell-execution)'])
        execute.assert_called_once_with(str(self.apple), [str(self.apple), 'respond', 'literal $(no-shell-execution)'])

    @patch('fm_web.provider.run_provider', return_value=0)
    @patch('subprocess.run')
    def test_supported_chat_preserves_instruction_arguments(self, run, provider):
        run.side_effect = [Mock(returncode=0, stdout='(none)'), Mock(returncode=0, stdout='system')]
        main(['chat', '-i', 'Rispondi in italiano'])
        self.assertEqual(provider.call_args.kwargs['chat_args'], ['-i', 'Rispondi in italiano'])

    @patch('os.execv')
    @patch('subprocess.run', return_value=Mock(returncode=0, stdout='external-provider'))
    def test_existing_provider_is_not_overridden(self, run, execute):
        main(['chat'])
        execute.assert_called_once()

    def test_ordinary_chat_forwards_all_messages_and_instructions(self):
        backend = Mock()
        backend.respond.return_value = 'Certo.'
        chat = Conversation(self.path, chat_backend=backend)
        messages = [{'role': 'system', 'content': 'Italian only'}, {'role': 'user', 'content': 'Remember apricot'},
                    {'role': 'assistant', 'content': 'OK'}, {'role': 'user', 'content': 'Which word?'}]
        payload = {'messages': messages, 'temperature': 0.2}
        self.assertEqual(chat.respond(payload), 'Certo.')
        self.assertEqual(backend.respond.call_args.args[0], payload)

    def test_block_drops_client_evidence_but_keeps_system_instructions(self):
        backend = Mock()
        backend.respond.return_value = 'No evidence.'
        chat = Conversation(self.path, chat_backend=backend)
        chat.respond({'messages': [{'role': 'user', 'content': 'block: bad.example'}]})
        chat.respond({'messages': [{'role': 'system', 'content': 'Italian only'},
            {'role': 'user', 'content': 'block: bad.example'}, {'role': 'assistant', 'content': 'SECRET OLD EVIDENCE'},
            {'role': 'user', 'content': 'What do you know?'}]})
        text = json.dumps(backend.respond.call_args.args[0])
        self.assertNotIn('SECRET', text)
        self.assertIn('Italian only', text)
        self.assertIn('What do you know?', text)

    def test_resumed_web_transcript_does_not_restore_old_evidence(self):
        backend = Mock()
        backend.respond.return_value = 'Fresh.'
        chat = Conversation(self.path, chat_backend=backend)
        chat.respond({'messages': [{'role': 'user', 'content': 'web: gas prices'},
            {'role': 'assistant', 'content': 'SECRET evidence'}, {'role': 'user', 'content': 'Continue'}]})
        self.assertNotIn('SECRET', json.dumps(backend.respond.call_args.args[0]))

    @patch('fm_web.core.search')
    def test_plain_message_after_web_always_uses_apple_without_evidence(self, search):
        backend = Mock()
        backend.respond.return_value = 'Normal answer.'
        chat = Conversation(self.path, chat_backend=backend)
        from fm_web.core import Source
        chat.app.sources = [Source('https://example.test', 'Example', 'SECRET_WEB', 'page', 'now')]
        chat.user_fingerprints = []
        response = chat.respond({'messages': [
            {'role': 'system', 'content': 'Italian only'},
            {'role': 'user', 'content': 'web: molecule'},
            {'role': 'assistant', 'content': 'SECRET_WEB answer'},
            {'role': 'user', 'content': 'sources:'},
            {'role': 'assistant', 'content': 'SECRET_WEB source list'},
            {'role': 'user', 'content': 'Tell me a joke'}]})
        self.assertEqual(response, 'Normal answer.')
        forwarded = backend.respond.call_args.args[0]
        self.assertEqual([m['content'] for m in forwarded['messages']], ['Italian only', 'Tell me a joke'])
        search.assert_not_called()

    def test_active_sources_do_not_select_research_model_for_plain_chat(self):
        backend = Mock()
        backend.respond.return_value = 'Apple response.'
        model = Mock()
        chat = Conversation(self.path, model=model, chat_backend=backend)
        chat.respond({'messages': [{'role': 'user', 'content': 'help:'}]})
        from fm_web.core import Source
        chat.app.sources = [Source('https://example.test', 'Example', 'PRIVATE_EVIDENCE', 'page', 'now')]
        chat.respond({'messages': [{'role': 'user', 'content': 'help:'}, {'role': 'assistant', 'content': 'Help'},
                                  {'role': 'user', 'content': 'Say hello'}]})
        backend.respond.assert_called_once()
        model.respond.assert_not_called()
        self.assertNotIn('PRIVATE_EVIDENCE', json.dumps(backend.respond.call_args.args[0]))
