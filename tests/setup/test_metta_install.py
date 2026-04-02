from __future__ import annotations

from typer.testing import CliRunner

from metta.setup import metta_cli
from metta.setup.metta_cli import app

runner = CliRunner(mix_stderr=False)


class _SavedSettings:
    def exists(self) -> bool:
        return True


class _InstallOnceModule:
    name = "codex-plugins"
    description = "Global Codex softmax-plugins marketplace"
    install_once = True

    def check_installed(self) -> bool:
        return True

    def install(self, *args, **kwargs) -> None:
        raise AssertionError("install() should not run without --force for an already-installed component")


def test_install_specific_component_is_not_force_install_without_flag(monkeypatch) -> None:
    monkeypatch.setattr(metta_cli, "cmd_clean", lambda *args, **kwargs: None)
    monkeypatch.setattr(metta_cli, "get_saved_settings", lambda: _SavedSettings())
    monkeypatch.setattr(metta_cli, "_get_selected_modules", lambda *args, **kwargs: [_InstallOnceModule()])

    result = runner.invoke(
        app,
        ["install", "codex-plugins", "--no-clean", "--non-interactive", "--no-check-status"],
    )

    assert result.exit_code == 0
