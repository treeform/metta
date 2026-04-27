from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from tensordict import TensorDict
from torch import Tensor

__all__ = ["PolicyProvider", "ReplayBuffer", "TrainingContext"]


@runtime_checkable
class PolicyProvider(Protocol):
    """Minimal interface for looking up named policy assets."""

    def get(self, name: str) -> Any: ...


@runtime_checkable
class ReplayBuffer(Protocol):
    """Minimal interface for full-buffer replay reads and indexed updates."""

    buffer: TensorDict

    def update(self, indices: Tensor, data: TensorDict) -> None: ...


@runtime_checkable
class TrainingContext(Protocol):
    """Minimal trainer view portable losses may depend on.

    Portable losses intentionally avoid scheduler state such as
    ``loss_run_gates``. Richer harness contexts like Metta's
    ``ComponentContext`` still satisfy this protocol structurally.
    """

    epoch: int
    agent_step: int
    policy_assets: PolicyProvider
