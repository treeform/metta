from __future__ import annotations

import pytest
from typer.testing import CliRunner

from metta.setup import metta_cli
from metta.setup.components.base import SetupModuleStatus
from metta.setup.metta_cli import app

pytestmark = pytest.mark.setup

runner = CliRunner(mix_stderr=False)


class _DummyModule:
    name = "observatory-key"
    can_remediate_connected_status_with_install = True

    def get_status(self) -> SetupModuleStatus:
        return SetupModuleStatus(
            installed=True,
            connected_as="yatharth@softmax.com",
            expected="@softmax.com",
        )

    def status_matches_expected(self, status: SetupModuleStatus) -> bool:
        return (
            status.expected is not None and status.connected_as is not None and status.expected in status.connected_as
        )

    def can_remediate_status_with_install(self, status: SetupModuleStatus) -> bool:
        return not status.installed or (
            status.expected is not None
            and not self.status_matches_expected(status)
            and self.can_remediate_connected_status_with_install
        )


class _DummyStateModule:
    name = "codex-plugins"

    def get_status(self) -> SetupModuleStatus:
        return SetupModuleStatus(
            installed=True,
            connected_as="main@abc123",
            expected="origin/main@def456",
            state="STALE",
            detail="local HEAD differs from origin/main",
        )

    def status_matches_expected(self, status: SetupModuleStatus) -> bool:
        return (
            status.expected is not None and status.connected_as is not None and status.expected in status.connected_as
        )

    def can_remediate_status_with_install(self, status: SetupModuleStatus) -> bool:
        return status.state == "STALE"


def test_status_does_not_prompt_force_install_for_expected_email_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(metta_cli, "_get_selected_modules", lambda *args, **kwargs: [_DummyModule()])
    monkeypatch.setattr(
        metta_cli,
        "auto_policy_storage_decision",
        lambda: type(
            "Decision",
            (),
            {
                "using_remote": False,
                "base_prefix": None,
                "reason": "aws_not_enabled",
            },
        )(),
    )
    monkeypatch.setattr(
        metta_cli.typer,
        "confirm",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("should not prompt for force install")),
    )

    result = runner.invoke(app, ["status", "--components", "observatory-key"])

    assert result.exit_code == 0
    assert "observatory-key" in result.stdout
    assert "OK" in result.stdout
    assert "Force install" not in result.stdout


def test_status_renders_custom_component_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(metta_cli, "_get_selected_modules", lambda *args, **kwargs: [_DummyStateModule()])
    monkeypatch.setattr(
        metta_cli,
        "auto_policy_storage_decision",
        lambda: type(
            "Decision",
            (),
            {
                "using_remote": False,
                "base_prefix": None,
                "reason": "aws_not_enabled",
            },
        )(),
    )

    result = runner.invoke(app, ["status", "--components", "codex-plugins"])

    assert result.exit_code == 0
    assert "codex-plugins" in result.stdout
    assert "STALE" in result.stdout
    assert "local HEAD" in result.stdout
    assert "origin/main" in result.stdout
