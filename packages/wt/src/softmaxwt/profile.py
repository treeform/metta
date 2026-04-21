import json
from enum import Enum
from pathlib import Path

PROFILE_FILENAME = ".wtprofile.json"


class IsolationMode(str, Enum):
    raw = "raw"
    nono = "nono"
    devcontainer = "devcontainer"


def write_profile(worktree_path: Path, mode: IsolationMode) -> None:
    path = worktree_path / PROFILE_FILENAME
    path.write_text(json.dumps({"mode": mode.value}) + "\n")


def read_profile(worktree_path: Path) -> IsolationMode:
    path = worktree_path / PROFILE_FILENAME
    data = json.loads(path.read_text())
    return IsolationMode(data["mode"])
