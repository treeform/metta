from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import metta.setup.components.pr_similarity as pr_similarity_mod


def test_repo_codex_settings_do_not_auto_register_pr_similarity() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    settings = json.loads((repo_root / ".codex/settings.local.json").read_text())

    assert "metta-pr-similarity" not in settings.get("mcpServers", {})


def test_codex_cleanup_migration_removes_existing_entries_once(monkeypatch) -> None:
    monkeypatch.setattr(pr_similarity_mod.shutil, "which", lambda cmd: {"codex": "/usr/bin/codex"}.get(cmd))

    settings: dict[str, object] = {}
    commands: list[tuple[list[str], dict[str, object]]] = []

    def _record_run_command(self, cmd: list[str], **kwargs):
        commands.append((cmd, kwargs))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(
        pr_similarity_mod.PrSimilaritySetup,
        "get_setting",
        lambda self, key, default: settings.get(key, default),
    )
    monkeypatch.setattr(
        pr_similarity_mod.PrSimilaritySetup,
        "set_setting",
        lambda self, key, value: settings.__setitem__(key, value),
    )
    monkeypatch.setattr(pr_similarity_mod.PrSimilaritySetup, "run_command", _record_run_command)

    setup = pr_similarity_mod.PrSimilaritySetup()
    setup._run_codex_cleanup_migration()

    assert [cmd for cmd, _kwargs in commands] == [
        ["/usr/bin/codex", "mcp", "remove", "metta-pr-similarity"],
        ["/usr/bin/codex", "mcp", "remove", "metta-pr-similarity-mcp"],
    ]
    assert all(kwargs["check"] is False for _cmd, kwargs in commands)
    assert all(kwargs["capture_output"] is False for _cmd, kwargs in commands)
    assert settings["codex_cleanup_migrated"] is True

    commands.clear()
    setup._run_codex_cleanup_migration()

    assert commands == []
