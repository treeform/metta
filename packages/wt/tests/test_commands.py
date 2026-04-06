import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from softmax.wt.cli import app
from softmax.wt.profile import Mode, read_profile

runner = CliRunner()


@pytest.fixture()
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a bare-bones git repo and cd into it."""
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def invoke(*args: str):
    """Run a wt CLI command, assert success, return result."""
    result = runner.invoke(app, list(args))
    if result.exit_code != 0:
        raise AssertionError(f"exit code {result.exit_code}\n{result.output}")
    return result


class TestCreateRaw:
    def test_creates_worktree_and_profile(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw")

        wt_path = git_repo / ".worktrees" / "foo"
        assert wt_path.exists()
        assert read_profile(wt_path) == Mode.raw

    def test_creates_branch(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw")

        result = subprocess.run(
            ["git", "branch", "--list", "wt/foo"],
            capture_output=True,
            text=True,
            cwd=git_repo,
        )
        assert "wt/foo" in result.stdout

    def test_prints_path(self, git_repo: Path):
        result = invoke("create", "foo", "-m", "raw")
        assert "Ready at" in result.output
        assert ".worktrees/foo" in result.output

    def test_duplicate_name_fails(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw")
        result = runner.invoke(app, ["create", "foo", "-m", "raw"])
        assert result.exit_code != 0
        assert "already exists" in result.output


class TestDestroy:
    def test_removes_worktree_and_branch(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw")
        invoke("destroy", "foo")

        assert not (git_repo / ".worktrees" / "foo").exists()

        branches = subprocess.run(
            ["git", "branch", "--list", "wt/foo"],
            capture_output=True,
            text=True,
            cwd=git_repo,
        )
        assert "wt/foo" not in branches.stdout

    def test_create_after_destroy_reuses_name(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw")
        invoke("destroy", "foo")
        invoke("create", "foo", "-m", "raw")

        assert (git_repo / ".worktrees" / "foo").exists()

    def test_destroy_after_manual_rm(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw")

        shutil.rmtree(git_repo / ".worktrees" / "foo")

        result = invoke("destroy", "foo")
        assert "pruning" in result.output


class TestLs:
    @patch("softmax.wt.command.ls.list_devcontainers", return_value={})
    def test_empty(self, _mock: object, git_repo: Path):
        result = invoke("ls")
        assert "No worktrees found" in result.output

    @patch("softmax.wt.command.ls.list_devcontainers", return_value={})
    def test_shows_worktree(self, _mock: object, git_repo: Path):
        invoke("create", "bar", "-m", "raw")
        result = invoke("ls")
        assert "bar" in result.output
        assert "raw" in result.output

    @patch("softmax.wt.command.ls.list_devcontainers", return_value={})
    def test_shows_removed(self, _mock: object, git_repo: Path):
        invoke("create", "bar", "-m", "raw")

        shutil.rmtree(git_repo / ".worktrees" / "bar")

        result = invoke("ls")
        assert "bar" in result.output
        assert "REMOVED" in result.output
