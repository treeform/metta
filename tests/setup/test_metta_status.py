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
