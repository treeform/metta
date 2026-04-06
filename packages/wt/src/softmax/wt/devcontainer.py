import os
import sys
from pathlib import Path

from softmax.wt.docker import list_devcontainers

DEFAULT_CONFIG = ".devcontainer/minimal/devcontainer.json"


def _get_container(worktree_path: Path):
    """Get the DevContainer for a worktree, or exit with an error."""
    container = list_devcontainers().get(str(worktree_path))
    if not container:
        print(f"No devcontainer found for {worktree_path}")
        sys.exit(1)
    return container


def exec_shell(worktree_path: Path, config: str = DEFAULT_CONFIG) -> None:
    """Replace the current process with a bash shell inside the devcontainer."""
    container = _get_container(worktree_path)

    if not container.remote_workspace:
        print(f"Cannot determine remote workspace path for {worktree_path}")
        sys.exit(1)

    # Use docker exec directly — devcontainer exec has a bug where it resolves
    # the cwd from the workspace folder basename instead of the actual mount path,
    # which fails for worktrees nested under .worktrees/.
    os.execvp(
        "docker",
        [
            "docker",
            "exec",
            "-it",
            "-w",
            container.remote_workspace,
            container.container_id,
            "bash",
        ],
    )
    sys.exit(1)  # unreachable
