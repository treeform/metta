import json
import subprocess
from dataclasses import dataclass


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
