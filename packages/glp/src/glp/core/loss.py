from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Any, Literal, Mapping

import torch
import torch.nn as nn
from pydantic import BaseModel
from tensordict import TensorDict
from torch import Tensor

from glp.core.protocols import ReplayBuffer, TrainingContext

__all__ = [
    "Loss",
    "LossConfig",
    "LossScalars",
    "LossStepResult",
    "LossTrainInput",
    "ReplayFieldSpec",
]


class LossConfig(BaseModel):
    """Base configuration for a loss function.

    Uses ``pydantic.BaseModel`` directly so that glp stays independent of
    mettagrid.  Metta's adapter bridges this with ``mettagrid.base_config.Config``
    via multiple inheritance.
    """

    model_config = {"extra": "forbid"}


@dataclass(frozen=True, slots=True)
class LossScalars:
    """Scalar runtime values for a single training step."""

    epoch: int
    agent_step: int
    mb_idx: int


@dataclass(slots=True)
class LossTrainInput:
    """Structured inputs for a single loss training step."""

    train_td: TensorDict
    minibatch_td: TensorDict
    shared_td: TensorDict
    scalars: LossScalars
    indices: Tensor | None = None


@dataclass(slots=True)
class LossStepResult:
    """Structured output from a single loss training step."""

    loss: Tensor
    shared_td: TensorDict
    metrics: dict[str, float] = field(default_factory=dict)
    stop_update_epoch: bool = False


@dataclass(frozen=True, slots=True)
class ReplayFieldSpec:
    """Declarative replay field requirement exposed by portable losses."""

    key: str
    kind: Literal["continuous", "discrete"]
    dtype: torch.dtype
    shape: tuple[int, ...] = ()


@dataclass(slots=True)
class Loss(ABC):
    """Portable loss contract without harness orchestration.

    Concrete losses may keep algorithmic state locally, but the harness owns
    scheduling, metric aggregation, and checkpoint orchestration.
    """

    device: torch.device
    cfg: LossConfig
    policy: nn.Module | None = None
    replay: ReplayBuffer | None = None

    _state_attrs: set[str] = field(default_factory=set, init=False, repr=False)

    @abstractmethod
    def run_train(
        self,
        step: LossTrainInput,
        context: TrainingContext,
    ) -> LossStepResult:
        """Run one minibatch update and return the structured step result."""

    def run_rollout_preprocess(self, td: TensorDict, context: TrainingContext) -> None:
        return

    def run_rollout_postprocess(self, td: TensorDict, context: TrainingContext) -> None:
        return

    def on_epoch_start(self, context: TrainingContext | None = None) -> None:
        return

    def on_train_phase_end(self, context: TrainingContext | None = None) -> None:
        return

    def replay_field_specs(self) -> tuple[ReplayFieldSpec, ...]:
        return ()

    def required_policy_output_keys(self) -> set[str]:
        return set()

    def attach_replay_buffer(self, replay: ReplayBuffer) -> None:
        self.replay = replay

    # ------------------------------------------------------------------
    # State dict (mirrors torch.nn.Module semantics)
    # ------------------------------------------------------------------

    def register_state_attr(self, *names: str) -> None:
        for name in names:
            if not hasattr(self, name):
                raise AttributeError(f"Loss has no attribute '{name}' to register for state tracking")
            self._state_attrs.add(name)

    def state_dict(self) -> OrderedDict[str, Any]:
        state: OrderedDict[str, Any] = OrderedDict()
        for name in sorted(self._state_attrs):
            value = getattr(self, name)
            state[name] = self._clone_state_value(value)
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        missing_keys: list[str] = [name for name in self._state_attrs if name not in state_dict]
        unexpected_keys: list[str] = [name for name in state_dict if name not in self._state_attrs]

        for name in self._state_attrs - set(missing_keys):
            self._restore_state_value(name, state_dict[name])

        if strict and (missing_keys or unexpected_keys):
            missing_msg = f"Missing keys: {missing_keys}" if missing_keys else ""
            unexpected_msg = f"Unexpected keys: {unexpected_keys}" if unexpected_keys else ""
            separator = "; " if missing_msg and unexpected_msg else ""
            raise RuntimeError(f"Error loading loss state dict: {missing_msg}{separator}{unexpected_msg}")

        return missing_keys, unexpected_keys

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _clone_state_value(self, value: Any) -> Any:
        if isinstance(value, Tensor):
            return value.detach().clone().cpu()
        if isinstance(value, defaultdict):
            return {k: copy.deepcopy(v) for k, v in value.items()}
        if isinstance(value, Mapping):
            return {k: self._clone_state_value(v) for k, v in value.items()}
        if hasattr(value, "clone") and callable(value.clone):
            return value.clone()
        return copy.deepcopy(value)

    def _restore_state_value(self, name: str, stored_value: Any) -> None:
        current = getattr(self, name, None)

        if isinstance(current, Tensor):
            tensor = stored_value if isinstance(stored_value, Tensor) else torch.as_tensor(stored_value)
            setattr(self, name, tensor.to(device=current.device, dtype=current.dtype))
            return

        if isinstance(current, defaultdict):
            rebuilt = defaultdict(current.default_factory)
            for key, value in (stored_value or {}).items():
                rebuilt[key] = copy.deepcopy(value)
            setattr(self, name, rebuilt)
            return

        if isinstance(current, dict):
            setattr(self, name, {k: copy.deepcopy(v) for k, v in (stored_value or {}).items()})
            return

        if isinstance(stored_value, Tensor):
            setattr(self, name, stored_value.to(device=self.device))
            return

        setattr(self, name, copy.deepcopy(stored_value))
