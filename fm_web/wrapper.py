"""Opt-in fm command wrapper. Apple's executable remains untouched."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import subprocess
import sys

from .backend import APPLE_FM
from .core import UserError

MARKER = '# fm-web managed wrapper v1'


def compatible_chat(args):
    """Conservatively wrap known text-chat options; pass others through unchanged."""
    if not args or args[0] != 'chat':
        return False
    value_flags = {'--instructions', '-i'}
    flags = {'--ax-screen-reader', '--no-ax-screen-reader'}
    index = 1
    while index < len(args):
        arg = args[index]
        if arg in value_flags:
            if index + 1 >= len(args):
                return False
            index += 2
        elif any(arg.startswith(f + '=') for f in value_flags):
            index += 1
        elif arg in flags:
            index += 1
        else:
            return False
    return True


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not Path(APPLE_FM).is_file():
        raise UserError("Apple's /usr/bin/fm was not found.")
    integrate = compatible_chat(args)
    if integrate:
        # Honor explicit user preferences, including PCC and external providers.
        for key, defaults in [('default-model-provider', ('', '(none)')), ('default-model', ('', '(none)', 'system'))]:
            result = subprocess.run([APPLE_FM, 'config', 'get', key], capture_output=True, text=True)
            if result.returncode or result.stdout.strip() not in defaults:
                integrate = False
                break
    if not integrate:
        if args and args[0] == 'chat' and not any(a in ('--help', '-h') for a in args):
            print('fm-web: using Apple directly for these options/settings; web commands are unavailable.', file=sys.stderr)
        os.execv(APPLE_FM, [APPLE_FM, *args])
        return 0
    from .provider import run_provider
    directory = Path(os.environ.get('FM_WEB_CONFIG_DIR', '~/.config/fm-web')).expanduser()
    try:
        return run_provider(directory, native=True, chat_args=args[1:])
    except (UserError, OSError) as exc:
        print('fm-web: ' + str(exc) + '\nUse /usr/bin/fm chat to bypass the integration.', file=sys.stderr)
        return 1


def install(bin_dir: Path):
    target = bin_dir.expanduser() / 'fm'
    if target.is_symlink() or target.exists():
        raise UserError(f'Refusing to overwrite {target}. Uninstall our wrapper first if updating it.')
    if not Path(APPLE_FM).is_file():
        raise UserError("This integration requires Apple's /usr/bin/fm.")
    # Pin both the interpreter and this installation. No PATH-based recursion.
    root = str(Path(__file__).resolve().parent.parent)
    script = ('#!/bin/sh\n' + MARKER + '\nexec ' + shlex.quote(sys.executable) + ' -c ' +
              shlex.quote('import sys; sys.path.insert(0, ' + repr(root) + '); from fm_web.wrapper import main; raise SystemExit(main())') + ' "$@"\n')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x') as f:
        f.write(script)
    target.chmod(0o755)
    return target


def uninstall(bin_dir: Path):
    target = bin_dir.expanduser() / 'fm'
    if target.is_symlink() or not target.is_file() or MARKER not in target.read_text():
        raise UserError(f'Refusing to remove {target}: not an fm-web managed wrapper.')
    target.unlink()
    return target


if __name__ == '__main__':
    raise SystemExit(main())
