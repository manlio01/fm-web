"""Explicit, previewed removal of Apple's saved session files."""
from __future__ import annotations

import json
from pathlib import Path
import secrets
import stat

from .core import UserError, clean


class Sessions:
    def __init__(self, directory=None, active_provider=None):
        self.directory = directory if directory is not None else Path.home() / '.fm' / 'sessions'
        self.active_provider = active_provider
        self.pending = None

    def handle(self, argument):
        argument = argument.strip()
        if argument.startswith('confirm '):
            token = argument[len('confirm '):].strip()
            pending, self.pending = self.pending, None
            if not pending or not secrets.compare_digest(token.encode(), pending[0].encode()):
                raise UserError('No matching deletion preview. Run sessions: delete others or sessions: delete all again.')
            _, targets, mode = pending
            # Validate every target before removing any; changed files need a new preview.
            for path, signature in targets:
                if self.signature(path) != signature:
                    if mode == 'all' and self.is_active(path):
                        continue
                    raise UserError('Session files changed. Nothing deleted; request a new preview.')
            deleted = 0
            try:
                for path, _ in targets:
                    path.unlink()
                    deleted += 1
            except OSError as exc:
                raise UserError(f'Deleted {deleted} session files; deletion stopped: {exc}') from exc
            return f'Deleted {deleted} saved session files.' + self.warning(mode)
        self.pending = None
        if argument == 'cancel':
            return 'Session deletion cancelled. No files deleted.'
        if argument not in ('delete others', 'delete all'):
            return ('sessions: delete others — preview deletion except sessions from this connection\n'
                    'sessions: delete all — preview deletion of all saved sessions\n'
                    'sessions: confirm TOKEN — permanently delete the previewed files\n'
                    'sessions: cancel — discard a pending preview')
        mode = argument.split()[1]
        if mode == 'others' and not self.active_provider:
            raise UserError('Cannot identify this connection; no sessions deleted.')
        if self.directory.is_symlink():
            raise UserError('Refusing to operate on a symlinked sessions directory.')
        targets, kept, skipped = [], 0, 0
        for path in sorted(self.directory.glob('*.json')):
            signature = self.signature(path)
            if signature is None:
                skipped += 1
                continue
            try:
                data = json.loads(path.read_text())
                if not isinstance(data, dict) or not isinstance(data.get('transcript'), dict):
                    raise ValueError('Not a session')
            except (OSError, ValueError):
                skipped += 1
                continue
            if mode == 'others' and data.get('modelProvider') == self.active_provider:
                kept += 1
                continue
            # Unknown formats/providers cannot safely be classified as another chat.
            if (mode == 'others' and not isinstance(data.get('modelProvider'), str)
                    and not (data.get('modelProvider') is None and data.get('modelName') in ('system', 'pcc'))):
                skipped += 1
                continue
            targets.append((path, signature))
        if not targets:
            return f'No eligible saved sessions to delete. Preserved: {kept}; skipped: {skipped}.'
        token = secrets.token_hex(4)
        self.pending = (token, targets, mode)
        names = '\n'.join(clean(path.name) for path, _ in targets)
        return (f'Preview: permanently delete {len(targets)} saved session files. Preserved: {kept}; skipped: {skipped}.\n'
                + names + self.warning(mode) + f'\nTo confirm, send sessions: confirm {token}\nTo cancel, send sessions: cancel')

    def is_active(self, path):
        if not self.active_provider or self.signature(path) is None:
            return False
        try:
            data = json.loads(path.read_text())
            return (isinstance(data, dict) and isinstance(data.get('transcript'), dict)
                    and data.get('modelProvider') == self.active_provider)
        except (OSError, ValueError):
            return False

    def signature(self, path):
        if self.directory.is_symlink():
            raise UserError('Sessions directory changed; request cancelled.')
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode):
            return None
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    @staticmethod
    def warning(mode):
        return ('\nThe open chat stays in memory and Apple may save it again, including after this reply. '
                'Other open fm chats may also recreate their files.' if mode == 'all' else '')
