#!/usr/bin/env python3
"""Fetch secrets from AWS Secrets Manager at runtime.

Replaces the old pattern of sourcing ~/.config/metta/credentials.sh.
Secrets live only in Secrets Manager and transiently in process memory.

The instance's IAM role (cogent-role) grants secretsmanager:GetSecretValue.
"""

import json
import os
import subprocess
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone

import jwt

REGION = "us-east-1"

# env-var name → Secrets Manager secret ID (matches cogent-boot.sh)
# Claude auth is handled by Bedrock via the instance IAM role — no API key needed.
SECRET_IDS: dict[str, str] = {
    "OPENAI_API_KEY": "openai/agent-api-key",
    "WANDB_API_KEY": "wandb/api-key",
    "DISCORD_WEBHOOK_URL": "discord/agent-webhook-url",
    "AGENT_GITHUB_APP_ID": "github/agent-app-id",
    "AGENT_GITHUB_APP_PRIVATE_KEY": "github/agent-app-private-key",
    "ASANA_TOKEN": "asana/api-key",
    "ASANA_WORKSPACE_GID": "asana/workspace-gid",
    "ASANA_AGENT_USER_GID": "asana/agent-user-gid",
    "ASANA_RUNNING_TAG_GID": "asana/running-tag-gid",
    "SKYPILOT_API_TOKEN": "skypilot/api-token",
    "GOOGLE_TRAINBOARD_DOCS_SERVICE_ACCOUNT_JSON": "google/trainboard-docs-service-account-json",
    "GOOGLE_TRAINBOARD_DOC_ID": "google/trainboard-doc-id",
    "TOURNAMENT_REPORT_DOC_ID": "google/tournament-report-doc-id",
    "GOOGLE_CREDENTIALS_JSON": "google/tournament-report-service-account-json",
}

_cache: dict[str, str] = {}
_cache_time: float = 0
_CACHE_TTL_S = 300

_GITHUB_APP_CREDENTIAL_KEYS = ["AGENT_GITHUB_APP_ID", "AGENT_GITHUB_APP_PRIVATE_KEY"]
_TOKEN_REFRESH_SKEW_SECONDS = 120
_cached_github_token: str | None = None
_cached_github_token_expiry_epoch: float = 0.0


def _fetch_secret(secret_id: str) -> str:
    result = subprocess.run(
        [
            "aws",
            "secretsmanager",
            "get-secret-value",
            "--secret-id",
            secret_id,
            "--query",
            "SecretString",
            "--output",
            "text",
            "--region",
            REGION,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def load_credentials(keys: list[str] | None = None):
    """Fetch secrets from Secrets Manager and set as env vars.

    Args:
        keys: Subset of SECRET_IDS keys to load. None means all.
    """
    global _cache, _cache_time  # noqa: PLW0603
    now = time.monotonic()

    targets = keys or list(SECRET_IDS)
    cache_is_fresh = bool(_cache) and (now - _cache_time) < _CACHE_TTL_S

    if cache_is_fresh:
        missing_targets = [key for key in targets if key not in _cache]
        if not missing_targets:
            for key in targets:
                value = _cache.get(key, "")
                if value:
                    os.environ[key] = value
            return
    else:
        _cache = {}

    new_cache: dict[str, str] = dict(_cache)
    for env_key in targets:
        if env_key in new_cache:
            os.environ[env_key] = new_cache[env_key]
            continue
        secret_id = SECRET_IDS.get(env_key)
        if not secret_id:
            continue
        value = _fetch_secret(secret_id)
        if value:
            os.environ[env_key] = value
            new_cache[env_key] = value

    _cache = new_cache
    _cache_time = now


def _parse_expires_at(expires_at: str) -> float:
    dt = datetime.strptime(expires_at, "%Y-%m-%dT%H:%M:%SZ")
    return dt.replace(tzinfo=timezone.utc).timestamp()


def _request_installation_token(app_id: str, private_key: str) -> tuple[str, float]:
    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + 600, "iss": app_id}
    encoded = jwt.encode(payload, private_key, algorithm="RS256")

    req = urllib.request.Request(
        "https://api.github.com/app/installations",
        headers={"Authorization": f"Bearer {encoded}", "Accept": "application/vnd.github+json"},
    )
    installations = json.loads(urllib.request.urlopen(req).read())
    if not installations:
        raise RuntimeError("GitHub App has no installations")

    install_id = installations[0]["id"]
    req = urllib.request.Request(
        f"https://api.github.com/app/installations/{install_id}/access_tokens",
        method="POST",
        headers={"Authorization": f"Bearer {encoded}", "Accept": "application/vnd.github+json"},
    )
    response = json.loads(urllib.request.urlopen(req).read())
    token = response["token"]
    expires_at = response.get("expires_at")
    if not expires_at:
        return token, float(now + 55 * 60)
    return token, _parse_expires_at(expires_at)


def ensure_github_token(*, force_refresh: bool = False) -> str:
    """Ensure GITHUB_TOKEN is present and fresh for git credential helper use."""
    global _cached_github_token, _cached_github_token_expiry_epoch  # noqa: PLW0603

    now = time.time()
    if (
        not force_refresh
        and _cached_github_token is not None
        and now < (_cached_github_token_expiry_epoch - _TOKEN_REFRESH_SKEW_SECONDS)
    ):
        os.environ["GITHUB_TOKEN"] = _cached_github_token
        return _cached_github_token

    load_credentials(_GITHUB_APP_CREDENTIAL_KEYS)
    app_id = os.environ["AGENT_GITHUB_APP_ID"]
    private_key = os.environ["AGENT_GITHUB_APP_PRIVATE_KEY"]
    token, expiry_epoch = _request_installation_token(app_id, private_key)

    _cached_github_token = token
    _cached_github_token_expiry_epoch = expiry_epoch
    os.environ["GITHUB_TOKEN"] = token
    return token


def refresh_github_token_for_git(*, force_refresh: bool = False, on_error: Callable[[str], None] | None = None) -> bool:
    """Best-effort token refresh for non-critical push paths."""
    try:
        ensure_github_token(force_refresh=force_refresh)
        return True
    except Exception as exc:
        if on_error is not None:
            on_error(f"github-auth: token refresh failed: {exc}")
        return False


if __name__ == "__main__":
    import sys

    if "--export" in sys.argv:
        load_credentials()
        for key in SECRET_IDS:
            val = os.environ.get(key, "")
            if val:
                print(f"export {key}={val!r}")
    else:
        print("Usage: credentials.py --export")
        print("  Prints shell export statements for all secrets.")
        sys.exit(1)
