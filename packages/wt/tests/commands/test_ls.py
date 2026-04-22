import shutil
from pathlib import Path
from unittest.mock import patch

from softmaxwt.cli import app
from softmaxwt.test_support.helpers import invoke
from typer.testing import CliRunner

runner = CliRunner()


def _no_sessions(*_args, **_kwargs):
    return []


class TestLs:
    @patch("softmaxwt.isolation.nono.NonoBackend.list_sessions", _no_sessions)
    @patch("softmaxwt.isolation.devcontainer.DevContainerBackend.list_sessions", _no_sessions)
    def test_empty(self, git_repo: Path):
        result = runner.invoke(app, ["ls"])
        assert "No worktrees found" in result.output

    @patch("softmaxwt.isolation.nono.NonoBackend.list_sessions", _no_sessions)
    @patch("softmaxwt.isolation.devcontainer.DevContainerBackend.list_sessions", _no_sessions)
    def test_shows_worktree(self, git_repo: Path):
        invoke("create", "bar", "-m", "raw", "-s", "shell", cwd=git_repo)
        result = runner.invoke(app, ["ls"])
        assert "bar" in result.output

    @patch("softmaxwt.isolation.nono.NonoBackend.list_sessions", _no_sessions)
    @patch("softmaxwt.isolation.devcontainer.DevContainerBackend.list_sessions", _no_sessions)
    def test_shows_removed(self, git_repo: Path):
        invoke("create", "bar", "-m", "raw", "-s", "shell", cwd=git_repo)

        shutil.rmtree(git_repo / ".worktrees" / "bar")

        result = runner.invoke(app, ["ls"])
        assert "bar" in result.output
        assert "REMOVED" in result.output
