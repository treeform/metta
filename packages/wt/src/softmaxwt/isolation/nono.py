import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import NoReturn

import typer
from softmaxwt.isolation.common import IsolatedSession, IsolationBackend
from softmaxwt.shells import ShellType

NONO_PROFILE = "metta-cc"
INSTALL_TIP = "Tip: run 'metta install nono' to install nono and the metta-cc profile."


@dataclass
class NonoSession(IsolatedSession):
    session_id: str
    name: str
    command: list[str]

    def description(self) -> str:
        cmd = " ".join(self.command)
        return f"nono: {cmd} ({self.status})"

    def destroy(self) -> None:
        if self.status == "running":
            subprocess.run(["nono", "stop", self.session_id], check=True)


@lru_cache(maxsize=1)
def check_nono() -> str | None:
    """Return an error message if nono isn't usable, or None if ok."""
    if not shutil.which("nono"):
        return f"'nono' is not installed. {INSTALL_TIP}"
    profile_path = Path.home() / ".config" / "nono" / "profiles" / f"{NONO_PROFILE}.json"
    if not profile_path.exists():
        return f"nono profile not found: {profile_path}\n{INSTALL_TIP}"
    return None


def enforce_nono() -> None:
    err = check_nono()
    if err:
        sys.exit(err)


def _nono_base_args(root: Path, name: str) -> list[str]:
    """Common nono flags for worktree sandboxing."""
    return [
        "-p",
        NONO_PROFILE,
        "--allow-cwd",
        "--allow",
        str(root / ".git"),
        "--allow",
        str(root / ".turbo/cache"),
        "--read",
        str(root / "devops/git-hooks"),
        "--name",
        name,
    ]


def _list_nono_sessions() -> list[dict]:
    """Run `nono ps --json` and return parsed JSON, or [] on failure."""
    if not shutil.which("nono"):
        return []
    result = subprocess.run(
        ["nono", "ps", "--json"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    return json.loads(result.stdout)


class NonoBackend(IsolationBackend):
    def create(self, root: Path, worktree_path: Path, name: str) -> None:
        pass

    def attach(self, root: Path, worktree_path: Path, name: str, shell: ShellType) -> NoReturn:
        """chdir into the worktree and exec `nono shell` or `nono run` (does not return)."""
        enforce_nono()
        os.chdir(worktree_path)

        typer.echo("Starting nono session...")
        if shell == ShellType.shell:
            os.execvp("nono", ["nono", "shell", *_nono_base_args(root, name)])
        else:
            os.execvp("nono", ["nono", "run", *_nono_base_args(root, name), "--", *shell.get_command()])

    def list_sessions(self, worktree_path: Path) -> list[NonoSession]:
        workdir = str(worktree_path)
        return [
            NonoSession(
                status=entry["status"],
                session_id=entry["session_id"],
                name=entry.get("name", ""),
                command=entry.get("command", []),
            )
            for entry in _list_nono_sessions()
            if entry.get("workdir") == workdir
        ]
