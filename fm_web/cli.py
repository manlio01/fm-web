from __future__ import annotations

import argparse
import http.client
import os
import re
from pathlib import Path
import sys

from .core import Companion, Policy, UserError, clean

HELP = """Commands:
  /web QUESTION       Search the web and answer with sources
  /read URL           Read a public HTML/text page and discuss it
  /sources            Show the evidence used for the latest answer
  /block DOMAIN|URL|N  Persistently block a domain, page, or source N's domain
  /ignore URL|N       Ignore a page for this research, including /retry
  /unblock DOMAIN|URL Remove an exact saved rule
  /blocked            List persistent rules
  /retry              Repeat the last research with current exclusions
  /new                Clear conversation and temporary exclusions
  /help               Show this help
  /quit               Exit
Ordinary messages discuss the current evidence; they do not trigger a search.
Blocking/ignoring clears previous answers and evidence; use /retry to regenerate.
"""


def dispatch(app: Companion, line: str) -> str:
    command, _, arg = line.strip().partition(" ")
    arg = arg.strip()
    if command in ("/web", "/read") and re.search(
        r"(?:^|\s)(?:(?:web|read|sources|block|ignore|unblock|blocked|retry|new|help):|/(?:web|read|sources|block|ignore|unblock|blocked|retry|new|help)(?=\s|$))", arg
    ):
        raise UserError("Send one command per message. Submit your web query first and wait for the answer; then send sources:, block: 1, or retry: in separate messages.")
    if command == "/help":
        return HELP
    if command == "/sources":
        return app.source_list()
    if command == "/blocked":
        return "\n".join(app.policy.blocked) or "No blocked sources."
    if command == "/new":
        app.invalidate()
        app.temporary.clear()
        app.last_query = ""
        return "New conversation. Persistent blocks remain active."
    if command in ("/block", "/ignore", "/unblock", "/web", "/read") and not arg:
        raise UserError(f"{command} needs an argument. See /help.")
    if command in ("/block", "/ignore"):
        item = app.block(arg, temporary=command == "/ignore")
        duration = "for this research" if command == "/ignore" else "persistently"
        return f"Excluded {item} {duration}. Previous evidence and answers cleared. Use /retry."
    if command == "/unblock":
        item = app.policy.change(arg, False)
        return f"Removed rule: {item}. Any broader domain block still applies."
    if command == "/retry":
        if not app.last_query:
            raise UserError("No research to repeat.")
        answer = app.research(app.last_query, retry=True, direct=app.last_kind == "read")
    elif command in ("/web", "/read"):
        answer = app.research(arg, direct=command == "/read")
    elif command.startswith("/"):
        raise UserError("Unknown command. Use /help.")
    else:
        answer = app.answer(line)
    parts = [answer]
    if app.sources:
        parts.append("Sources (retrieved evidence; citations are not a factual guarantee):\n" + app.source_list())
    if app.notices:
        parts.append("Retrieval notes:\n" + "\n".join(app.notices))
    return "\n\n".join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Web answers and source controls for Apple's local fm model.")
    parser.add_argument("--config-dir", type=Path, default=Path(os.environ.get("FM_WEB_CONFIG_DIR", "~/.config/fm-web")).expanduser(),
                        help="Source policy directory (default: ~/.config/fm-web)")
    subs = parser.add_subparsers(dest="command")
    subs.add_parser("chat", help="Start an interactive conversation")
    sessions = subs.add_parser('sessions', help="Delete saved Apple fm sessions")
    sessions.add_argument('action', choices=['delete-all'])
    sessions.add_argument('--yes', action='store_true', help='Permanently delete all saved sessions; default is preview only')
    for name, description in (("ask", "Search and answer"), ("read", "Read a URL"), ("block", "Persist a domain/page block"),
                              ("unblock", "Remove a saved rule")):
        p = subs.add_parser(name, help=description)
        p.add_argument("text", nargs="+")
    subs.add_parser("blocked", help="List saved rules")
    for name in ('serve', 'native'):
        p = subs.add_parser(name, help='Start the local provider' if name == 'serve' else 'Launch native fm chat with web support')
        p.add_argument('--port', type=int, default=0, help='Loopback port; default: automatically chosen')
    for name in ('install-wrapper', 'uninstall-wrapper'):
        p = subs.add_parser(name, help='Install/remove the opt-in fm command wrapper')
        p.add_argument('--bin-dir', type=Path, default=Path('~/.local/bin').expanduser())
    args = parser.parse_args(argv)
    try:
        if args.command == 'sessions':
            from .sessions import Sessions
            manager = Sessions()
            preview = manager.handle('delete all')
            if args.yes and manager.pending:
                print(manager.handle('confirm ' + manager.pending[0]))
            elif manager.pending:
                print(preview.split('\nTo confirm,')[0])
                print('Preview only. Close all fm chats, then run python3 -m fm_web sessions delete-all --yes to delete.')
            else:
                print(preview)
            return 0
        if args.command in ('install-wrapper', 'uninstall-wrapper'):
            from .wrapper import install, uninstall
            path = (install if args.command == 'install-wrapper' else uninstall)(args.bin_dir)
            print(f"{args.command}: {path}")
            if args.command == 'install-wrapper':
                print(f"Put {path.parent} before /usr/bin in PATH, then open a new terminal (or run rehash).")
            return 0
        if args.command in ('serve', 'native'):
            from .provider import run_provider
            if not 0 <= args.port <= 65535:
                raise UserError('Port must be between 0 and 65535.')
            return run_provider(args.config_dir, args.port, native=args.command == 'native')
        app = Companion(Policy(args.config_dir))
        if args.command and args.command != "chat":
            cmd = "web" if args.command == "ask" else args.command
            print(clean(dispatch(app, "/" + cmd + " " + " ".join(getattr(args, "text", [])))))
            return 0
        print("fm-web 0.3 • local Apple model + explicit web research\n" + HELP)
        print("Web queries go to Bing by default (DuckDuckGo/Brave are configurable). No chat history is saved.\n")
        while True:
            try:
                line = input("you> ").strip()
                if line in ("/quit", "/exit"):
                    break
                if not line:
                    continue
                if line.startswith(("/web ", "/read ", "/retry")):
                    print("Retrieving sources and asking the local model…", flush=True)
                print("\n" + clean(dispatch(app, line)) + "\n")
            except (UserError, OSError, http.client.HTTPException) as exc:
                print(f"Error: {clean(str(exc))}", file=sys.stderr)
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                break
        return 0
    except (UserError, OSError, http.client.HTTPException) as exc:
        print(f"Error: {clean(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
