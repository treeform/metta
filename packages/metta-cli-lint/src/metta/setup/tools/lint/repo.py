import subprocess
from pathlib import Path


def get_repo_root() -> Path:
    """Get the repository root directory by looking for a .repo-root marker file."""
    current = Path.cwd().resolve()
    for parent in [current, *current.parents]:
        if (parent / ".repo-root").exists():
            return parent
    raise SystemExit("Repository root not found - no .repo-root file in current path or parent directories")


def get_staged_files() -> list[tuple[str, str]]:
    """Return (status, filename) for uncommitted files, via `git status --porcelain`."""
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return [(line[:2], line[3:]) for line in result.stdout.splitlines() if line.strip()]
