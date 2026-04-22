import os
from pathlib import Path
from typing import NoReturn

from softmaxwt.isolation.common import IsolatedSession, IsolationBackend
from softmaxwt.shells import ShellType


class RawBackend(IsolationBackend):
    def create(self, root: Path, worktree_path: Path, name: str) -> None:
        pass

    def attach(self, root: Path, worktree_path: Path, name: str, shell: ShellType) -> NoReturn:
        os.chdir(worktree_path)
        command = [*shell.get_command()]
        os.execvp(command[0], command)

    def list_sessions(self, worktree_path: Path) -> list[IsolatedSession]:
        return []
