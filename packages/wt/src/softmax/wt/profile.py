import json
import shutil
from enum import Enum
from pathlib import Path

PROFILE_FILENAME = ".wtprofile.json"


class Mode(str, Enum):
    raw = "raw"
    nono = "nono"
    devcontainer = "devcontainer"


def write_profile(worktree_path: Path, mode: Mode) -> None:
    path = worktree_path / PROFILE_FILENAME
    path.write_text(json.dumps({"mode": mode.value}) + "\n")


def read_profile(worktree_path: Path) -> Mode:
    path = worktree_path / PROFILE_FILENAME
    data = json.loads(path.read_text())
    return Mode(data["mode"])


NONO_PROFILE = "metta-cc"


INSTALL_TIP = "Tip: run 'metta install nono' to install nono and the metta-cc profile."


def check_nono() -> str | None:
    """Return an error message if nono isn't usable, or None if ok."""
    if not shutil.which("nono"):
        return f"'nono' is not installed. {INSTALL_TIP}"
    profile_path = Path.home() / ".config" / "nono" / "profiles" / f"{NONO_PROFILE}.json"
    if not profile_path.exists():
        return f"nono profile not found: {profile_path}\n{INSTALL_TIP}"
    return None
