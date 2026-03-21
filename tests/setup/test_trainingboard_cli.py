from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from metta.setup import metta_cli
from metta.setup.metta_cli import app

pytestmark = pytest.mark.setup

runner = CliRunner(mix_stderr=False)


def _invoke_trainingboard(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
) -> tuple[object, list[dict[str, object]]]:
    calls: list[dict[str, object]] = []

    def fake_run(cmd, cwd, check):
        calls.append({"cmd": cmd, "cwd": cwd, "check": check})
        return None

    monkeypatch.setattr(metta_cli, "get_repo_root", lambda: tmp_path)
    monkeypatch.setattr(metta_cli.subprocess, "run", fake_run)
    return runner.invoke(app, argv), calls


@pytest.mark.parametrize(
    ("argv", "expected_args"),
    [
        (["trainingboard"], ["serve"]),
        (["trainingboard", "--host", "0.0.0.0"], ["serve", "--host", "0.0.0.0"]),
        (["trainingboard", "ingest-asana", "--project-gid", "123"], ["ingest-asana", "--project-gid", "123"]),
    ],
)
def test_trainingboard_command_routes_expected_args(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    expected_args: list[str],
) -> None:
    result, calls = _invoke_trainingboard(monkeypatch, tmp_path, argv)

    assert result.exit_code == 0
    assert calls == [
        {
            "cmd": [
                "uv",
                "run",
                "--project",
                str(tmp_path / "trainboard"),
                "trainingboard",
                *expected_args,
            ],
            "cwd": tmp_path,
            "check": False,
        }
    ]


def test_tool_command_runs_tool_from_repo_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[dict[str, object]] = []
    tool_path = tmp_path / "tools" / "demo.py"
    tool_path.parent.mkdir()
    tool_path.write_text("#!/usr/bin/env python3\n")

    def fake_run(cmd: list[str], cwd: Path, check: bool) -> None:
        calls.append({"cmd": cmd, "cwd": cwd, "check": check})

    monkeypatch.setattr(metta_cli, "get_repo_root", lambda: tmp_path)
    monkeypatch.setattr(metta_cli.subprocess, "run", fake_run)

    result = runner.invoke(app, ["tool", "demo", "--flag", "value"])

    assert result.exit_code == 0
    assert calls == [{"cmd": [str(tool_path), "--flag", "value"], "cwd": tmp_path, "check": True}]
