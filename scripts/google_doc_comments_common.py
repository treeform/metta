from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"


@dataclass(frozen=True)
class AuthPaths:
    client_secret_path: Path
    token_path: Path


def auth_dir() -> Path:
    return Path(os.environ.get("GDOCS_AUTH_DIR", "~/.config/gdocs")).expanduser().resolve()


def auth_paths() -> AuthPaths:
    current_auth_dir = auth_dir()
    client_secret_override = os.environ.get("GDOCS_CLIENT_SECRET_PATH")
    token_override = os.environ.get("GDOCS_TOKEN_PATH")
    client_secret_path = (
        Path(client_secret_override).expanduser().resolve()
        if client_secret_override
        else current_auth_dir / "client_secret.json"
    )
    token_path = Path(token_override).expanduser().resolve() if token_override else current_auth_dir / "token.json"
    return AuthPaths(client_secret_path=client_secret_path, token_path=token_path)


def existing_token_scopes(token_path: Path) -> list[str]:
    if not token_path.exists():
        return []
    payload = json.loads(token_path.read_text())
    scopes = payload.get("scopes", [])
    return sorted({str(scope) for scope in scopes})
