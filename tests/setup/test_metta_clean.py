from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from metta.setup import metta_cli
from metta.setup.metta_cli import app
from metta.setup.tools import clean as clean_tool

pytestmark = pytest.mark.setup

runner = CliRunner(mix_stderr=False)


def _make_dir(path: Path) -> None:
    path.mkdir(parents=True)
    (path / "marker.txt").write_text("x")


def test_cmd_clean_deep_removes_large_ignored_dirs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _make_dir(tmp_path / "build" / "tmp")
    _make_dir(tmp_path / "packages" / "mettagrid" / ".bazel_output" / "install")
    _make_dir(tmp_path / ".venv" / "bin")
    _make_dir(tmp_path / "web" / "softmax.com" / ".next" / "cache")
    _make_dir(tmp_path / "dashboard" / "node_modules" / "left-pad")
    _make_dir(tmp_path / "agent" / "__pycache__")
    _make_dir(tmp_path / "agent" / "src" / "metta_agent.egg-info")
    _make_dir(tmp_path / "scratch" / "keepme")

    monkeypatch.setattr(clean_tool, "get_repo_root", lambda: tmp_path)

    clean_tool.cmd_clean()

    assert not (tmp_path / "build").exists()
    assert not (tmp_path / "packages" / "mettagrid" / ".bazel_output").exists()
    assert (tmp_path / ".venv").exists()
    assert (tmp_path / "web" / "softmax.com" / ".next").exists()
    assert (tmp_path / "dashboard" / "node_modules").exists()
    assert (tmp_path / "agent" / "__pycache__").exists()
    assert (tmp_path / "agent" / "src" / "metta_agent.egg-info").exists()

    clean_tool.cmd_clean(deep=True)

    assert not (tmp_path / ".venv").exists()
    assert not (tmp_path / "web" / "softmax.com" / ".next").exists()
    assert not (tmp_path / "dashboard" / "node_modules").exists()
    assert not (tmp_path / "agent" / "__pycache__").exists()
    assert not (tmp_path / "agent" / "src" / "metta_agent.egg-info").exists()
    assert (tmp_path / "scratch" / "keepme").exists()


def test_clean_cli_passes_deep_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, bool]] = []

    def fake_cmd_clean(*, force: bool, deep: bool) -> None:
        calls.append({"force": force, "deep": deep})

    monkeypatch.setattr(metta_cli, "cmd_clean", fake_cmd_clean)

    result = runner.invoke(app, ["clean", "--force", "--deep"])

    assert result.exit_code == 0
    assert calls == [{"force": True, "deep": True}]
