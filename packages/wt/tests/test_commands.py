import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from softmaxwt.cli import app
from softmaxwt.profile import IsolationMode, read_profile
from typer.testing import CliRunner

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


def wt_run(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the wt CLI in a subprocess. Uses SHELL=/usr/bin/true so that
    os.execvp in raw-mode attach harmlessly replaces the child."""
    env = {**os.environ, "SHELL": "/usr/bin/true"}
    result = subprocess.run(
        ["wt", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )
    return result


def invoke(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a wt CLI command, assert success, return result."""
    result = wt_run(*args, cwd=cwd)
    if result.returncode != 0:
        raise AssertionError(f"exit code {result.returncode}\nstdout: {result.stdout}\nstderr: {result.stderr}")
    return result


class TestCreateRaw:
    def test_creates_worktree_and_profile(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        wt_path = git_repo / ".worktrees" / "foo"
        assert wt_path.exists()
        assert read_profile(wt_path) == IsolationMode.raw

    def test_creates_branch(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        result = subprocess.run(
            ["git", "branch", "--list", "wt/foo"],
            capture_output=True,
            text=True,
            cwd=git_repo,
        )
        assert "wt/foo" in result.stdout

    def test_prints_path(self, git_repo: Path):
        result = invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)
        assert "Worktree created at" in result.stdout
        assert ".worktrees/foo" in result.stdout

    def test_duplicate_name_fails(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)
        result = wt_run("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)
        assert result.returncode != 0
        assert "already exists" in result.stdout


class TestDestroy:
    def test_removes_worktree_and_branch(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)
        invoke("destroy", "foo", cwd=git_repo)

        assert not (git_repo / ".worktrees" / "foo").exists()

        branches = subprocess.run(
            ["git", "branch", "--list", "wt/foo"],
            capture_output=True,
            text=True,
            cwd=git_repo,
        )
        assert "wt/foo" not in branches.stdout

    def test_create_after_destroy_reuses_name(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)
        invoke("destroy", "foo", cwd=git_repo)
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        assert (git_repo / ".worktrees" / "foo").exists()

    def test_destroy_after_manual_rm(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        shutil.rmtree(git_repo / ".worktrees" / "foo")

        result = invoke("destroy", "foo", cwd=git_repo)
        assert "pruning" in result.stdout


class TestLs:
    @patch("softmaxwt.command.ls.list_devcontainers", return_value={})
    def test_empty(self, _mock: object, git_repo: Path):
        result = runner.invoke(app, ["ls"])
        assert "No worktrees found" in result.output

    @patch("softmaxwt.command.ls.list_devcontainers", return_value={})
    def test_shows_worktree(self, _mock: object, git_repo: Path):
        invoke("create", "bar", "-m", "raw", "-s", "shell", cwd=git_repo)
        result = runner.invoke(app, ["ls"])
        assert "bar" in result.output
        assert "raw" in result.output

    @patch("softmaxwt.command.ls.list_devcontainers", return_value={})
    def test_shows_removed(self, _mock: object, git_repo: Path):
        invoke("create", "bar", "-m", "raw", "-s", "shell", cwd=git_repo)

        shutil.rmtree(git_repo / ".worktrees" / "bar")

        result = runner.invoke(app, ["ls"])
        assert "bar" in result.output
        assert "REMOVED" in result.output
