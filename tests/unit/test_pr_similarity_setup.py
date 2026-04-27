from __future__ import annotations

import json
from pathlib import Path


def test_repo_codex_settings_do_not_auto_register_pr_similarity() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    settings = json.loads((repo_root / ".codex/settings.local.json").read_text())

    assert "metta-pr-similarity" not in settings.get("mcpServers", {})
