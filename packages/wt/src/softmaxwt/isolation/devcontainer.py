import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

import typer
from softmaxwt.isolation.common import IsolationBackend
from softmaxwt.shells import ShellType

DEFAULT_CONFIG = ".devcontainer/minimal/devcontainer.json"


@dataclass
class DevContainer:
    container_id: str
    status: str  # e.g. "running", "exited"
    remote_workspace: str | None = None  # mount destination for the worktree


def list_devcontainers() -> dict[str, DevContainer]:
    """Return a mapping from local_folder path to DevContainer info."""
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            "label=devcontainer.local_folder",
            "--format",
            "{{json .}}",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return {}

    containers: dict[str, DevContainer] = {}
    for line in result.stdout.strip().splitlines():
        data = json.loads(line)
        local_folder = None
        for label in data.get("Labels", "").split(","):
            if label.startswith("devcontainer.local_folder="):
                local_folder = label.removeprefix("devcontainer.local_folder=")
                break
        if not local_folder:
            continue

        # Get the remote workspace path from docker inspect.
        remote_workspace = _inspect_remote_workspace(data["ID"], local_folder)

        status_str = data.get("State", data.get("Status", "unknown"))
        containers[local_folder] = DevContainer(
            container_id=data["ID"],
            status=status_str,
            remote_workspace=remote_workspace,
        )
    return containers


def _inspect_remote_workspace(container_id: str, local_folder: str) -> str | None:
    """Find the mount destination for the worktree's local_folder."""
    result = subprocess.run(
        ["docker", "inspect", container_id, "--format", "{{json .Mounts}}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    for mount in json.loads(result.stdout):
        if mount.get("Source") == local_folder:
            return mount["Destination"]
    return None


def _get_container(worktree_path: Path):
    """Get the DevContainer for a worktree, or exit with an error."""
    container = list_devcontainers().get(str(worktree_path))
    if not container:
        print(f"No devcontainer found for {worktree_path}")
        sys.exit(1)
    return container


class DevContainerBackend(IsolationBackend):
    def create(self, root: Path, worktree_path: Path, name: str) -> None:
        config_path = str(worktree_path / DEFAULT_CONFIG)
        typer.echo(f"Starting devcontainer (config: {config_path})")
        result = subprocess.run(
            [
                "devcontainer",
                "up",
                "--workspace-folder",
                str(worktree_path),
                "--config",
                config_path,
                "--mount-git-worktree-common-dir",
            ],
        )
        if result.returncode != 0:
            typer.echo("devcontainer up failed")
            raise typer.Exit(1)

    def attach(self, root: Path, worktree_path: Path, name: str, shell: ShellType) -> NoReturn:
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
                *shell.get_command(),
            ],
        )

    def destroy(self, root: Path, worktree_path: Path, name: str) -> None:
        container = list_devcontainers().get(str(worktree_path))
        if container:
            typer.echo(f"Removing container {container.container_id[:12]}...")
            subprocess.run(
                ["docker", "rm", "-f", container.container_id],
                check=True,
            )
        else:
            typer.echo(f"No container found for {worktree_path}")
