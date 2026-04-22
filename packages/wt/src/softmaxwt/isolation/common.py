from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import NoReturn

from softmaxwt.shells import ShellType


class IsolationMode(str, Enum):
    raw = "raw"
    nono = "nono"
    devcontainer = "devcontainer"


@dataclass
class IsolatedSession(ABC):
    status: str

    @abstractmethod
    def description(self) -> str: ...

    @abstractmethod
    def destroy(self) -> None: ...


class IsolationBackend(ABC):
    @abstractmethod
    def create(self, root: Path, worktree_path: Path, name: str) -> None: ...

    @abstractmethod
    def attach(self, root: Path, worktree_path: Path, name: str, shell: ShellType) -> NoReturn: ...

    @abstractmethod
    def list_sessions(self, worktree_path: Path) -> list[IsolatedSession]: ...
