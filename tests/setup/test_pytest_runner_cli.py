from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from metta.setup.tools.test_runner import test_python

pytestmark = pytest.mark.setup

runner = CliRunner(mix_stderr=False)


def _invoke_pytest_runner(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
) -> tuple[object, list[list[str]]]:
    commands: list[list[str]] = []

    def fake_run_command(args: list[str], env: dict[str, str] | None = None) -> int:
        assert env is None
        commands.append(args)
        return 0

    monkeypatch.setattr(test_python, "_run_command", fake_run_command)
    monkeypatch.setattr(
        test_python,
        "_resolve_package_targets",
        lambda include, exclude: [test_python.Package(name="tests", target=Path("tests"))],
    )
    monkeypatch.setattr(test_python, "_collect_package_targets", lambda packages: ["tests"])

    return runner.invoke(test_python.app, argv), commands


def test_changed_mode_runs_testmon_without_xdist(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_parallelism_detection() -> str:
        raise AssertionError("changed mode should not detect xdist parallelism")

    monkeypatch.setattr(test_python, "_detect_pytest_parallelism", fail_parallelism_detection)

    result, commands = _invoke_pytest_runner(monkeypatch, ["--changed"])

    assert result.exit_code == 0
    assert commands == [["uv", "run", "pytest", "--benchmark-disable", "--testmon", "-n", "0", "tests"]]


def test_default_mode_keeps_xdist_parallelism(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(test_python, "_detect_pytest_parallelism", lambda: "4")

    result, commands = _invoke_pytest_runner(monkeypatch, [])

    assert result.exit_code == 0
    assert commands == [["uv", "run", "pytest", "--benchmark-disable", "-n", "4", "tests"]]
