from __future__ import annotations

from collections import OrderedDict
from typing import Iterator

from glp.core.loss import LossConfig


class LossRegistry:
    """Ordered collection of named loss configs.

    Mirrors ``LossesConfig`` from metta but without metta-specific dependencies.
    Losses execute in insertion order, which matters when they communicate via
    ``shared_loss_data``.
    """

    def __init__(self) -> None:
        self._entries: OrderedDict[str, LossConfig] = OrderedDict()

    def add(self, name: str, cfg: LossConfig) -> None:
        if name in self._entries:
            raise ValueError(f"Loss '{name}' already registered")
        self._entries[name] = cfg

    def replace(self, name: str, cfg: LossConfig) -> None:
        if name not in self._entries:
            raise KeyError(f"Loss '{name}' not found; cannot replace")
        self._entries[name] = cfg

    def remove(self, name: str) -> LossConfig:
        return self._entries.pop(name)

    def __getitem__(self, name: str) -> LossConfig:
        return self._entries[name]

    def __contains__(self, name: str) -> bool:
        return name in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[str]:
        return iter(self._entries)

    def items(self) -> Iterator[tuple[str, LossConfig]]:
        yield from self._entries.items()
