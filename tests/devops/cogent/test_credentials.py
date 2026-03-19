from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_credentials_module():
    module_path = Path(__file__).resolve().parents[3] / "devops" / "cogent" / "credentials.py"
    cogent_dir = str(module_path.parent)
    if cogent_dir not in sys.path:
        sys.path.insert(0, cogent_dir)
    spec = importlib.util.spec_from_file_location("cogent_credentials", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_load_credentials_fetches_missing_keys_from_fresh_partial_cache(monkeypatch) -> None:
    credentials = _load_credentials_module()
    monkeypatch.setattr(credentials, "_cache", {})
    monkeypatch.setattr(credentials, "_cache_time", 0.0)

    monkeypatch.delenv("AGENT_GITHUB_APP_ID", raising=False)
    monkeypatch.delenv("ASANA_TOKEN", raising=False)

    fetched_secret_ids: list[str] = []
    secret_values = {
        "github/agent-app-id": "github-app-id",
        "asana/api-key": "asana-token",
    }

    def fake_fetch_secret(secret_id: str) -> str:
        fetched_secret_ids.append(secret_id)
        return secret_values.get(secret_id, "")

    monkeypatch.setattr(credentials, "_fetch_secret", fake_fetch_secret)

    credentials.load_credentials(["AGENT_GITHUB_APP_ID"])
    credentials.load_credentials(["ASANA_TOKEN"])

    assert "github/agent-app-id" in fetched_secret_ids
    assert "asana/api-key" in fetched_secret_ids
    assert credentials.os.environ["AGENT_GITHUB_APP_ID"] == "github-app-id"
    assert credentials.os.environ["ASANA_TOKEN"] == "asana-token"


def test_refresh_github_token_for_git_reports_failure(monkeypatch) -> None:
    credentials = _load_credentials_module()

    def raise_failure(*, force_refresh: bool = False) -> str:  # noqa: ARG001
        raise RuntimeError("token refresh down")

    monkeypatch.setattr(credentials, "ensure_github_token", raise_failure)

    messages: list[str] = []
    success = credentials.refresh_github_token_for_git(force_refresh=True, on_error=messages.append)

    assert success is False
    assert len(messages) == 1
    assert "token refresh down" in messages[0]
