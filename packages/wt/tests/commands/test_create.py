import subprocess
from pathlib import Path

from softmaxwt.test_support.helpers import invoke, wt_run


class TestCreateRaw:
    def test_creates_worktree(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        wt_path = git_repo / ".worktrees" / "foo"
        assert wt_path.exists()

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
