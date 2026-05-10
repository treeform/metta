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

    def test_destroy_with_unwritable_files(self, git_repo: Path):
        """Simulate bazel leaving read-only files that cause git worktree remove to fail."""
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        wt_path = git_repo / ".worktrees" / "foo"
        bazel_dir = wt_path / "bazel-out" / "some-target"
        bazel_dir.mkdir(parents=True)
        locked_file = bazel_dir / "locked.o"
        locked_file.write_text("data")
        locked_file.chmod(0o000)
        bazel_dir.chmod(0o500)

        invoke("destroy", "foo", "-y", cwd=git_repo)

        assert not wt_path.exists()

    def test_squash_merged_branch_shows_no_unmerged_warning(self, git_repo: Path):
        """A branch whose content is squash-merged into main should not warn about unmerged commits."""
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        wt_path = git_repo / ".worktrees" / "foo"
        # Make a commit on the worktree branch
        (wt_path / "newfile.txt").write_text("hello")
        subprocess.run(["git", "add", "newfile.txt"], cwd=wt_path, check=True)
        subprocess.run(["git", "commit", "-m", "add newfile"], cwd=wt_path, check=True)

        # Simulate squash-merge onto main: apply the same content as a new commit
        subprocess.run(["git", "checkout", "main"], cwd=git_repo, check=True)
        (git_repo / "newfile.txt").write_text("hello")
        subprocess.run(["git", "add", "newfile.txt"], cwd=git_repo, check=True)
        subprocess.run(["git", "commit", "-m", "squash: add newfile"], cwd=git_repo, check=True)

        # Destroy without -y to see the warnings, then confirm
        result = wt_run("destroy", "foo", cwd=git_repo, stdin="yes\n")
        assert result.returncode == 0
        assert "not merged" not in result.stdout

    def test_destroy_without_yes_aborts_on_no(self, git_repo: Path):
        invoke("create", "foo", "-m", "raw", "-s", "shell", cwd=git_repo)

        result = wt_run("destroy", "foo", cwd=git_repo, stdin="no\n")
        assert result.returncode != 0

        assert (git_repo / ".worktrees" / "foo").exists()
