from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

import metta.setup.components.codex_plugins as codex_plugins_mod
from metta.setup.profiles import PROFILE_DEFINITIONS, UserType


def test_softmax_profiles_enable_codex_plugins() -> None:
    assert PROFILE_DEFINITIONS[UserType.SOFTMAX]["components"]["codex-plugins"]["enabled"] is True
    assert PROFILE_DEFINITIONS[UserType.SOFTMAX_CONTRACTOR]["components"]["codex-plugins"]["enabled"] is True
    assert PROFILE_DEFINITIONS[UserType.SOFTMAX_DOCKER]["components"]["codex-plugins"]["enabled"] is True


def test_check_installed_accepts_stale_shared_status(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    checkout = tmp_path / "softmax-plugins"
    (checkout / ".git").mkdir(parents=True)
    script = checkout / "scripts" / "codex_marketplace.py"
    script.parent.mkdir()
    script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")

    monkeypatch.delenv("METTA_TEST_ENV", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(
        codex_plugins_mod.CodexPluginsSetup,
        "get_setting",
        lambda self, key, default: str(checkout) if key == "checkout_path" else default,
    )
    monkeypatch.setattr(
        codex_plugins_mod.CodexPluginsSetup,
        "_shared_status",
        lambda self, _checkout: codex_plugins_mod.CodexMarketplaceStatus(
            installed=True,
            state="STALE",
            detail="local HEAD differs from origin/main",
            current="main@abc123",
            expected="origin/main@def456",
            can_update=True,
            plugins=["pr-workflow"],
            marketplace_path="/tmp/marketplace.json",
        ),
    )

    assert codex_plugins_mod.CodexPluginsSetup().check_installed() is True


def test_install_clones_missing_checkout_then_repairs(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    checkout = tmp_path / "softmax-plugins"
    commands: list[list[str]] = []

    def fake_run_command(self, cmd: list[str], **_kwargs):
        commands.append(cmd)
        if cmd[:2] == ["git", "clone"]:
            (checkout / ".git").mkdir(parents=True)
            script = checkout / "scripts" / "codex_marketplace.py"
            script.parent.mkdir()
            script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.delenv("METTA_TEST_ENV", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(
        codex_plugins_mod.CodexPluginsSetup,
        "get_setting",
        lambda self, key, default: str(checkout) if key == "checkout_path" else default,
    )
    monkeypatch.setattr(codex_plugins_mod.CodexPluginsSetup, "run_command", fake_run_command)

    codex_plugins_mod.CodexPluginsSetup().install(non_interactive=True)

    assert commands == [
        ["git", "clone", codex_plugins_mod.SOFTMAX_PLUGINS_REPO, str(checkout)],
        [sys.executable, str(checkout / "scripts" / "codex_marketplace.py"), "install"],
    ]


def test_install_force_updates_existing_checkout(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    checkout = tmp_path / "softmax-plugins"
    (checkout / ".git").mkdir(parents=True)
    script = checkout / "scripts" / "codex_marketplace.py"
    script.parent.mkdir()
    script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")

    commands: list[list[str]] = []

    def fake_run_command(self, cmd: list[str], **_kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.delenv("METTA_TEST_ENV", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(
        codex_plugins_mod.CodexPluginsSetup,
        "get_setting",
        lambda self, key, default: str(checkout) if key == "checkout_path" else default,
    )
    monkeypatch.setattr(codex_plugins_mod.CodexPluginsSetup, "run_command", fake_run_command)

    codex_plugins_mod.CodexPluginsSetup().install(non_interactive=True, force=True)

    assert commands == [[sys.executable, str(script), "update"]]
