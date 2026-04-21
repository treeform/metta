import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path
from typing import NoReturn

import typer
from softmaxwt.isolation.common import IsolationBackend
from softmaxwt.shells import ShellType

NONO_PROFILE = "metta-cc"
INSTALL_TIP = "Tip: run 'metta install nono' to install nono and the metta-cc profile."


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

    def destroy(self, root: Path, worktree_path: Path, name: str) -> None:
        pass
