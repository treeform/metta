import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Worktree:
    path: Path
    branch: str
    head: str


def git_root() -> Path:
    """Return the main repo root, even when invoked from inside a worktree."""
    result = subprocess.run(
        ["git", "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
    )
    result.check_returncode()
    return Path(result.stdout.strip()).absolute().parent


def list_worktrees() -> list[Worktree]:
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
    )
    result.check_returncode()

    def _is_linked(path: Path) -> bool:
        """Main worktree has .git dir; linked worktrees have a .git file."""
        return not (path / ".git").is_dir()

    worktrees: list[Worktree] = []
    path: Path | None = None
    head: str | None = None
    branch: str | None = None
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            path = Path(line.removeprefix("worktree "))
        elif line.startswith("HEAD "):
            head = line.removeprefix("HEAD ")
        elif line.startswith("branch "):
            branch = line.removeprefix("branch refs/heads/")
        elif line == "":
            if path and head and branch and _is_linked(path):
                worktrees.append(Worktree(path=path, branch=branch, head=head))
            path = head = branch = None

    # Flush last entry (porcelain output may not end with blank line).
    if path and head and branch and _is_linked(path):
        worktrees.append(Worktree(path=path, branch=branch, head=head))

    return worktrees


def complete_worktree_name(incomplete: str) -> list[str]:
    return [wt.path.name for wt in list_worktrees() if wt.path.name.startswith(incomplete)]
