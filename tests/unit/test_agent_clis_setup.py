from __future__ import annotations

from types import SimpleNamespace

import pytest

import metta.setup.components.agent_clis as agent_clis_mod
from metta.setup.profiles import PROFILE_DEFINITIONS, UserType


def _set_linux_install_env(monkeypatch: pytest.MonkeyPatch, *, euid: int = 1000) -> None:
    monkeypatch.delenv("METTA_TEST_ENV", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(agent_clis_mod.platform, "system", lambda: "Linux")
    monkeypatch.setattr(agent_clis_mod.os, "geteuid", lambda: euid)


def _record_commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    commands: list[list[str]] = []

    def _record_run_command(self, cmd: list[str], **kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(agent_clis_mod.AgentClisSetup, "run_command", _record_run_command)
    return commands


def test_softmax_docker_profile_enables_agent_clis():
    assert PROFILE_DEFINITIONS[UserType.SOFTMAX_DOCKER]["components"]["agent-clis"]["enabled"] is True


def test_check_installed_requires_both_agent_clis(monkeypatch):
    monkeypatch.setattr(
        agent_clis_mod.shutil,
        "which",
        lambda cmd: {
            "claude": "/usr/local/bin/claude",
            "codex": None,
        }.get(cmd),
    )

    assert agent_clis_mod.AgentClisSetup().check_installed() is False

    monkeypatch.setattr(
        agent_clis_mod.shutil,
        "which",
        lambda cmd: {
            "claude": "/usr/local/bin/claude",
            "codex": "/usr/local/bin/codex",
        }.get(cmd),
    )

    assert agent_clis_mod.AgentClisSetup().check_installed() is True


def test_install_skips_in_test_env(monkeypatch):
    monkeypatch.setenv("METTA_TEST_ENV", "1")
    monkeypatch.setattr(agent_clis_mod.platform, "system", lambda: "Linux")

    def _unexpected_run_command(*args, **kwargs):
        raise AssertionError("run_command should not be called in test env")

    monkeypatch.setattr(agent_clis_mod.AgentClisSetup, "run_command", _unexpected_run_command)

    agent_clis_mod.AgentClisSetup().install(non_interactive=True)


def test_install_bootstraps_node_before_installing_clis(monkeypatch, tmp_path):
    _set_linux_install_env(monkeypatch)
    home = tmp_path / "tester"
    monkeypatch.setattr(agent_clis_mod.Path, "home", classmethod(lambda cls: home))

    which_map = {
        "sudo": "/usr/bin/sudo",
        "apt-get": "/usr/bin/apt-get",
        "node": None,
        "npm": None,
    }
    monkeypatch.setattr(agent_clis_mod.shutil, "which", lambda cmd: which_map.get(cmd))

    commands = _record_commands(monkeypatch)

    agent_clis_mod.AgentClisSetup().install(non_interactive=True)

    assert commands == [
        ["sudo", "-E", "apt-get", "update"],
        ["sudo", "-E", "apt-get", "install", "-y", "ca-certificates", "curl", "gnupg"],
        ["bash", "-lc", f"curl -fsSL {agent_clis_mod.NODE_SETUP_URL} | sudo -E bash -"],
        ["sudo", "-E", "apt-get", "install", "-y", "nodejs"],
        ["npm", "config", "set", "prefix", str(home / ".local")],
        ["npm", "install", "-g", *agent_clis_mod.CLI_PACKAGES],
    ]


def test_install_requires_apt_get_for_node_bootstrap(monkeypatch):
    _set_linux_install_env(monkeypatch)
    monkeypatch.setattr(
        agent_clis_mod.shutil,
        "which",
        lambda cmd: {
            "sudo": "/usr/bin/sudo",
            "apt-get": None,
            "node": None,
            "npm": None,
        }.get(cmd),
    )

    with pytest.raises(RuntimeError, match="apt-get"):
        agent_clis_mod.AgentClisSetup().install(non_interactive=True)


def test_install_uses_existing_node_toolchain_when_present(monkeypatch, tmp_path):
    _set_linux_install_env(monkeypatch, euid=0)
    home = tmp_path / "root"
    monkeypatch.setattr(agent_clis_mod.Path, "home", classmethod(lambda cls: home))

    monkeypatch.setattr(
        agent_clis_mod.shutil,
        "which",
        lambda cmd: {
            "node": "/usr/bin/node",
            "npm": "/usr/bin/npm",
            "codex": None,
            "claude": None,
        }.get(cmd),
    )

    commands = _record_commands(monkeypatch)

    agent_clis_mod.AgentClisSetup().install(non_interactive=True)

    assert commands == [
        ["/usr/bin/npm", "config", "set", "prefix", str(home / ".local")],
        ["/usr/bin/npm", "install", "-g", *agent_clis_mod.CLI_PACKAGES],
    ]


def test_install_uses_user_managed_npm_without_requiring_sudo(monkeypatch, tmp_path):
    _set_linux_install_env(monkeypatch)
    home = tmp_path / "tester"
    npm_path = home / ".nvm/versions/node/v22.0.0/bin/npm"
    node_path = home / ".nvm/versions/node/v22.0.0/bin/node"

    monkeypatch.setattr(
        agent_clis_mod.shutil,
        "which",
        lambda cmd: {
            "sudo": None,
            "node": str(node_path),
            "npm": str(npm_path),
            "codex": None,
            "claude": None,
        }.get(cmd),
    )
    monkeypatch.setattr(agent_clis_mod.Path, "home", classmethod(lambda cls: home))

    commands = _record_commands(monkeypatch)

    agent_clis_mod.AgentClisSetup().install(non_interactive=True)

    assert commands == [[str(npm_path), "install", "-g", *agent_clis_mod.CLI_PACKAGES]]


def test_install_does_not_write_codex_config(monkeypatch, tmp_path):
    _set_linux_install_env(monkeypatch)
    home = tmp_path / "tester"
    npm_path = home / ".nvm/versions/node/v22.0.0/bin/npm"
    node_path = home / ".nvm/versions/node/v22.0.0/bin/node"
    monkeypatch.setattr(agent_clis_mod.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(
        agent_clis_mod.shutil,
        "which",
        lambda cmd: {
            "sudo": None,
            "node": str(node_path),
            "npm": str(npm_path),
            "codex": None,
            "claude": None,
        }.get(cmd),
    )

    commands = _record_commands(monkeypatch)

    agent_clis_mod.AgentClisSetup().install(non_interactive=True)

    assert commands == [[str(npm_path), "install", "-g", *agent_clis_mod.CLI_PACKAGES]]
    assert not (home / ".codex" / "config.toml").exists()
