from __future__ import annotations

import sys
from urllib.parse import urlparse

from cogames.auth import has_saved_token
from cogames.perform_login import do_interactive_login_for_token
from cogames.token_storage import TokenKind


def manual_observatory_login_command(*, login_server: str, observatory_server: str) -> str:
    return f"uv run python devops/observatory_login.py {login_server} {observatory_server}"


def do_interactive_login_for_observatory_token(
    *,
    login_server: str,
    observatory_server: str,
    force: bool = False,
    no_browser: bool = False,
) -> bool:
    if has_saved_token(token_kind=TokenKind.OBSERVATORY, server=observatory_server) and not force:
        print(f"Found existing token for {urlparse(login_server).hostname}")
        return True

    if not sys.stdin.isatty():
        print("Interactive login requires a TTY.")
        print("Run this command in an interactive terminal:")
        print()
        print(manual_observatory_login_command(login_server=login_server, observatory_server=observatory_server))
        return False

    try:
        do_interactive_login_for_token(
            login_server=login_server,
            server_to_save_token_under=observatory_server,
            token_kind=TokenKind.OBSERVATORY,
            agent_hint=None,
            open_browser=not no_browser,
        )
    except Exception as e:
        print(f"Error: {e}")
        print()
        print("Authentication failed. Try running the following command manually:")
        print()
        print(manual_observatory_login_command(login_server=login_server, observatory_server=observatory_server))
        return False

    return True
