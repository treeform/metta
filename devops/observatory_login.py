#!/usr/bin/env -S uv run

import argparse
import sys

from metta.common.util.constants import (
    DEV_STATS_SERVER_URI,
    OBSERVATORY_AUTH_SERVER_URL,
    PROD_STATS_SERVER_URI,
)
from metta.setup.components.observatory_auth import do_interactive_login_for_observatory_token


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(description="Sign in to Observatory interactively.")
    parser.add_argument(
        "login_server",
        help=f"Authentication server URL (e.g., {OBSERVATORY_AUTH_SERVER_URL})",
    )
    parser.add_argument(
        "server_to_save_token_under",
        help=f"Server to store the token under (e.g. {PROD_STATS_SERVER_URI} or {DEV_STATS_SERVER_URI})",
    )
    parser.add_argument("--force", action="store_true", help="Get a new token even if one already exists")
    parser.add_argument("--no-browser", action="store_true", help="Skip opening browser automatically.")

    args = parser.parse_args()

    if do_interactive_login_for_observatory_token(
        login_server=args.login_server,
        observatory_server=args.server_to_save_token_under,
        force=args.force,
        no_browser=args.no_browser,
    ):
        print("Authentication successful!")
    else:
        print("Authentication failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()
