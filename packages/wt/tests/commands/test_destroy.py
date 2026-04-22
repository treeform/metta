import shutil
import subprocess
from pathlib import Path

from softmaxwt.test_support.helpers import invoke, wt_run


class TestDestroy:
    def test_removes_worktree_and_branch(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)
        invoke("destroy", "foo", "-y", cwd=git_repo)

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
        invoke("destroy", "foo", "-y", cwd=git_repo)
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        assert (git_repo / ".worktrees" / "foo").exists()

    def test_destroy_after_manual_rm(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        shutil.rmtree(git_repo / ".worktrees" / "foo")

        result = invoke("destroy", "foo", "-y", cwd=git_repo)
        assert "pruning" in result.stdout

    def test_destroy_without_yes_aborts_on_no(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        result = wt_run("destroy", "foo", cwd=git_repo, stdin="no\n")
        assert result.returncode != 0

        assert (git_repo / ".worktrees" / "foo").exists()
