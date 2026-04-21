from abc import ABC, abstractmethod
from pathlib import Path
from typing import NoReturn

from softmaxwt.shells import ShellType


class IsolationBackend(ABC):
    """
    Base class for isolation backends.

    For now, all backends assume the worktree is a local git worktree.
    """

    @abstractmethod
    def create(self, root: Path, worktree_path: Path, name: str) -> None: ...

    @abstractmethod
    def attach(self, root: Path, worktree_path: Path, name: str, shell: ShellType) -> NoReturn: ...

    @abstractmethod
    def destroy(self, root: Path, worktree_path: Path, name: str) -> None: ...
