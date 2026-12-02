import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from fm_web.sessions import Sessions
from fm_web.core import UserError
from fm_web.provider import Conversation
from fm_web.cli import main
from unittest.mock import Mock, patch


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.manager = Sessions(self.root, 'http://127.0.0.1:1234/v1')

    def save(self, name, provider='system'):
        path = self.root / (name + '.json')
        path.write_text(json.dumps(dict(modelProvider=provider, transcript={})))
        return path

    def confirm(self):
        return self.manager.handle('confirm ' + self.manager.pending[0])

    def test_others_preserves_active_and_copies_until_confirmation(self):
        active = self.save('current', self.manager.active_provider)
        copy = self.save('copy', self.manager.active_provider)
        other = self.save('old')
        self.manager.handle('delete others')
        self.assertTrue(other.exists())
        self.confirm()
        self.assertTrue(active.exists())
        self.assertTrue(copy.exists())
        self.assertFalse(other.exists())

    def test_all_can_delete_active_after_autosave(self):
        active = self.save('current', self.manager.active_provider)
        self.manager.handle('delete all')
        data = json.loads(active.read_text()); data['transcript']['changed'] = True
        active.write_text(json.dumps(data))
        self.assertIn('may save it again', self.confirm())
        self.assertFalse(active.exists())

    def test_changed_other_file_cancels_entire_batch(self):
        first = self.save('a'); last = self.save('z')
        self.manager.handle('delete all')
        last.write_text('{}')
        with self.assertRaises(UserError): self.confirm()
        self.assertTrue(first.exists())
        self.assertTrue(last.exists())

    def test_symlinks_unknown_files_and_new_files_are_not_deleted(self):
        original = self.save('old')
        link = self.root / 'link.json'; link.symlink_to(original)
        unknown = self.root / 'unknown.json'; unknown.write_text('{}')
        self.manager.handle('delete all')
        new = self.save('new')
        self.confirm()
        self.assertTrue(link.is_symlink())
        self.assertTrue(unknown.exists())
        self.assertTrue(new.exists())

    def test_wrong_token_and_cancel_do_not_delete(self):
        saved = self.save('old')
        self.manager.handle('delete all')
        with self.assertRaises(UserError): self.manager.handle('confirm wrong')
        self.assertTrue(saved.exists())
        self.manager.handle('delete all'); self.manager.handle('cancel')
        self.assertIsNone(self.manager.pending)
        self.assertTrue(saved.exists())

    def test_unknown_active_connection_refuses_others(self):
        self.manager.active_provider = None
        self.save('old')
        with self.assertRaises(UserError): self.manager.handle('delete others')

    def test_provider_routes_command_without_model_or_web(self):
        model, backend = Mock(), Mock()
        conversation = Conversation(self.root / 'config', model, backend)
        conversation.sessions = self.manager
        saved = self.save('old')
        messages = [dict(role='user', content='sessions: delete others')]
        preview = conversation.respond(dict(messages=messages))
        messages += [dict(role='assistant', content=preview),
                     dict(role='user', content='sessions: confirm ' + self.manager.pending[0])]
        self.assertIn('Deleted 1', conversation.respond(dict(messages=messages)))
        self.assertFalse(saved.exists())
        model.respond.assert_not_called(); backend.respond.assert_not_called()
        messages += [dict(role='assistant', content='Deleted 1'), dict(role='user', content='Hello')]
        backend.respond.return_value = 'Hello'
        conversation.respond(dict(messages=messages))
        self.assertEqual(backend.respond.call_args.args[0]['messages'], [messages[-1]])

    def test_cli_preview_then_explicit_deletion(self):
        saved = self.save('old')
        with patch('fm_web.sessions.Sessions', return_value=self.manager), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['sessions', 'delete-all']), 0)
            self.assertTrue(saved.exists())
            self.assertEqual(main(['sessions', 'delete-all', '--yes']), 0)
        self.assertFalse(saved.exists())

    def test_new_conversation_invalidates_confirmation(self):
        conversation = Conversation(self.root / 'config', Mock())
        conversation.sessions = self.manager
        saved = self.save('old')
        conversation.respond({'messages': [dict(role='user', content='sessions: delete all')]})
        token = self.manager.pending[0]
        result = conversation.respond({'messages': [dict(role='user', content='sessions: confirm ' + token)]})
        self.assertIn('No matching deletion preview', result)
        self.assertTrue(saved.exists())

    def test_native_system_sessions_without_provider_are_other_sessions(self):
        saved = self.root / 'native.json'
        saved.write_text(json.dumps(dict(modelName='system', transcript={})))
        self.manager.handle('delete others')
        self.confirm()
        self.assertFalse(saved.exists())

    def test_non_ascii_confirmation_is_rejected_without_deletion(self):
        saved = self.save('old')
        self.manager.handle('delete all')
        with self.assertRaises(UserError): self.manager.handle('confirm è')
        self.assertTrue(saved.exists())

    def test_symlinked_directory_is_rejected(self):
        real = self.root / 'real'; real.mkdir()
        link = self.root / 'linked'; link.symlink_to(real, target_is_directory=True)
        with self.assertRaises(UserError): Sessions(link).handle('delete all')

    def test_replaced_target_symlink_cancels_deletion(self):
        target = self.save('old'); protected = self.root / 'protected.txt'
        protected.write_text('keep')
        self.manager.handle('delete all')
        target.unlink(); target.symlink_to(protected)
        with self.assertRaises(UserError): self.confirm()
        self.assertEqual(protected.read_text(), 'keep')
