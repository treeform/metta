from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from google_auth_oauthlib.flow import InstalledAppFlow

from scripts.google_doc_comments_common import DRIVE_READONLY_SCOPE, auth_paths, existing_token_scopes


def existing_scopes() -> List[str]:
    return existing_token_scopes(auth_paths().token_path)


def requested_scopes() -> List[str]:
    scopes = set(existing_scopes())
    scopes.add(DRIVE_READONLY_SCOPE)
    return sorted(scopes)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Authorize Google Drive comment access for Codex.")
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Open the browser automatically instead of printing the consent URL only.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    paths = auth_paths()
    secret_path = paths.client_secret_path
    if not secret_path.exists():
        raise FileNotFoundError(f"Missing OAuth client secret at {secret_path}")
    scopes = requested_scopes()
    flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), scopes=scopes)
    credentials = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        authorization_prompt_message="Open this URL in your browser to authorize Google Drive comment access:\n{url}\n",
        success_message="Google Drive comment access is authorized. You can close this tab.",
        open_browser=args.open_browser,
    )
    path = paths.token_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(credentials.to_json())
    print(f"Saved token to {path}")
    print(f"Granted scopes: {credentials.scopes}")


if __name__ == "__main__":
    main()
