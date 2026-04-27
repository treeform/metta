from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Any, Mapping, Optional

import torch
from glp.core.loss import Loss as PortableLoss
from glp.core.loss import LossScalars, LossStepResult, LossTrainInput
from tensordict import TensorDict
from torch import Tensor
from torchrl.data import Composite

from metta.rl.training import ComponentContext, Experience, TrainingEnvironment
from mettagrid.base_config import Config

# Keep: heavy module + manages circular dependency (loss <-> trainer)
if TYPE_CHECKING:
    from metta.rl.policy_assets import PolicyAssetRegistry
    from metta.rl.trainer_config import TrainerConfig
    from metta.rl.training.trajectory_isolation import TrajectoryIsolationSliceConfig
else:
    # Avoid runtime import cycles while keeping annotations resolvable.
    PolicyAssetRegistry = Any  # type: ignore[assignment]


class LossConfig(Config):
    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: "TrainerConfig",
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "Loss":
        raise NotImplementedError("Subclasses must implement create method")


TrainResult = tuple[Tensor, TensorDict, bool] | LossStepResult
_PORTABLE_LOSS_STATE_KEY = "_portable_loss_state"
_LEGACY_TRAIN_RESERVED_KEYS = ("sampled_mb", "policy_td", "indices")


class Loss(PortableLoss):
    """Metta harness adapter over the portable loss contract."""

    __slots__ = (
        "policy_assets",
        "trainer_cfg",
        "env",
        "instance_name",
        "loss_tracker",
        "_portable_policy",
        "_portable_loss",
        "_zero_tensor",
        "_context",
    )

    policy_assets: PolicyAssetRegistry
    trainer_cfg: "TrainerConfig"
    env: TrainingEnvironment
    instance_name: str
    cfg: LossConfig
    replay: Experience | None
    loss_tracker: defaultdict[str, list[float]]
    _portable_policy: Any
    _portable_loss: PortableLoss | None
    _zero_tensor: Tensor
    _context: ComponentContext | None

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: "TrainerConfig",
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: LossConfig,
    ) -> None:
        policy = policy_assets if isinstance(policy_assets, torch.nn.Module) else None
        super().__init__(device=device, cfg=cfg, policy=policy)
        self.policy_assets = policy_assets
        self.trainer_cfg = trainer_cfg
        self.env = env
        self.instance_name = instance_name
        self.loss_tracker = defaultdict(list)
        self._portable_loss = None
        self._zero_tensor = torch.tensor(0.0, device=self.device, dtype=torch.float32)
        self._context = None
        self.register_state_attr("loss_tracker")

    def attach_context(self, context: ComponentContext) -> None:
        """Register the shared trainer context for this loss instance."""
        self._context = context

    def attach_portable_loss(self, portable_loss: PortableLoss) -> PortableLoss:
        """Bind a directly portable loss implementation behind the metta adapter."""
        self._portable_loss = portable_loss
        self._sync_portable_loss(portable_loss)
        return portable_loss

    def _require_context(self, context: ComponentContext | None = None) -> ComponentContext:
        if context is not None:
            self._context = context
            return context
        if self._context is None:
            raise RuntimeError("Loss has not been attached to a ComponentContext")
        return self._context

    def get_experience_spec(self) -> Composite:
        """Optional extension of the experience replay buffer spec required by this loss."""
        return Composite()

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        raise NotImplementedError("Losses must implement policy_output_keys")

    def env_info_missing_scalar_default(self) -> float | None:
        """Optional default used when requested scalar env_info keys are missing."""
        return None

    # --------- Control flow hooks; override in subclasses when custom behaviour is needed ---------

    def on_epoch_start(self, context: ComponentContext | None = None) -> None:
        """Called at the very beginning of a training epoch."""
        ctx = self._require_context(context)
        if self._portable_loss is not None:
            self._sync_portable_loss().on_epoch_start(ctx)

    def on_rollout_start(self, context: ComponentContext | None = None) -> None:
        """Called before starting a rollout phase."""
        self._ensure_context(context)

    def rollout_preprocess(self, td: TensorDict, context: ComponentContext | None = None) -> TensorDict:
        """Called at each timestep before forwarding the policy during rollout."""
        ctx = self._ensure_context(context)
        if not self._loss_gate_allows("rollout", ctx):
            return
        self.run_rollout_preprocess(td, ctx)

    def run_rollout_preprocess(self, td: TensorDict, context: ComponentContext) -> None:
        """Override in subclasses to implement rollout preprocess logic."""
        if self._portable_loss is not None:
            self._sync_portable_loss().run_rollout_preprocess(td, context)
        return

    def rollout_postprocess(self, td: TensorDict, context: ComponentContext | None = None) -> TensorDict:
        """Called at each timestep after forwarding the policy during rollout."""
        ctx = self._ensure_context(context)
        if not self._loss_gate_allows("rollout", ctx):
            return
        self.run_rollout_postprocess(td, ctx)

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        """Override in subclasses to implement rollout postprocess logic."""
        if self._portable_loss is not None:
            self._sync_portable_loss().run_rollout_postprocess(td, context)
        return

    def train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext | None,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        """Training step executed while scheduler allows it."""
        ctx = self._ensure_context(context)
        if not self._loss_gate_allows("train", ctx):
            return self._zero(), shared_loss_data, False
        if self._portable_loss is not None:
            return self._normalize_train_result(self._run_portable_train(shared_loss_data, ctx, mb_idx))
        return self._normalize_train_result(self.run_train(shared_loss_data, ctx, mb_idx))

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> TrainResult:
        """Override in subclasses to implement training logic."""
        return self._zero(), shared_loss_data, False

    def on_mb_end(self, context: ComponentContext | None, mb_idx: int) -> None:
        """Hook executed at the end of each minibatch."""
        self._ensure_context(context)

    def on_train_phase_end(self, context: ComponentContext | None = None) -> None:
        """Hook executed after the training phase completes."""
        ctx = self._ensure_context(context)
        if self._portable_loss is not None:
            self._sync_portable_loss().on_train_phase_end(ctx)

    def save_loss_states(self, context: ComponentContext | None = None) -> None:
        """Save loss states at the end of training (optional)."""
        self._ensure_context(context)

    # Scheduling helpers
    def _loss_gate_allows(self, phase: str, context: ComponentContext) -> bool:
        gates = getattr(context, "loss_run_gates", None)
        if not gates:
            return True
        entry = gates.get(self.instance_name) or gates.get(self.__class__.__name__.lower())
        if not entry:
            return True
        return bool(entry.get(phase, True))

    # End scheduling helpers

    # Utility helpers

    def stats(self) -> dict[str, float]:
        """Aggregate tracked statistics into mean values."""
        return {k: (sum(v) / len(v) if v else 0.0) for k, v in self.loss_tracker.items()}

    def zero_loss_tracker(self) -> None:
        """Zero all values in the loss tracker."""
        self.loss_tracker.clear()

    def state_dict(self) -> Any:
        state = super().state_dict()
        if self._portable_loss is not None:
            state[_PORTABLE_LOSS_STATE_KEY] = self._portable_loss.state_dict()
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        if self._portable_loss is None:
            return super().load_state_dict(state_dict, strict=strict)

        base_state = {key: value for key, value in state_dict.items() if key != _PORTABLE_LOSS_STATE_KEY}
        missing_keys, unexpected_keys = super().load_state_dict(base_state, strict=False)

        if _PORTABLE_LOSS_STATE_KEY in state_dict:
            portable_missing, portable_unexpected = self._sync_portable_loss().load_state_dict(
                state_dict[_PORTABLE_LOSS_STATE_KEY],
                strict=False,
            )
            missing_keys.extend(f"{_PORTABLE_LOSS_STATE_KEY}.{key}" for key in portable_missing)
            unexpected_keys.extend(f"{_PORTABLE_LOSS_STATE_KEY}.{key}" for key in portable_unexpected)
        else:
            missing_keys.append(_PORTABLE_LOSS_STATE_KEY)

        if strict and (missing_keys or unexpected_keys):
            missing_msg = f"Missing keys: {missing_keys}" if missing_keys else ""
            unexpected_msg = f"Unexpected keys: {unexpected_keys}" if unexpected_keys else ""
            separator = "; " if missing_msg and unexpected_msg else ""
            raise RuntimeError(f"Error loading loss state dict: {missing_msg}{separator}{unexpected_msg}")

        return missing_keys, unexpected_keys

    # Internal utilities -------------------------------------------------

    def _ensure_context(self, context: ComponentContext | None) -> ComponentContext:
        if context is not None:
            self._context = context
            return context
        if self._context is None:
            raise RuntimeError("Loss has not been attached to a ComponentContext")
        return self._context

    def _current_slice_cfg(self) -> "TrajectoryIsolationSliceConfig":
        return self._context.current_slice_cfg

    def _primary_policy(self) -> Any:
        slice_cfg = self._current_slice_cfg()
        return self._context.policy_assets.get(slice_cfg.primary_policy)

    def _primary_policy_name(self) -> str:
        return self._current_slice_cfg().primary_policy

    def _primary_policy_td(self, td: TensorDict, *, strict: bool = False) -> TensorDict | None:
        if self._context is None or self._context.current_slice_cfg is None:
            return td
        policy_name = self._primary_policy_name()
        policy_td = td.get(policy_name, None)
        if policy_td is None and strict:
            raise RuntimeError(
                f"Expected rollout TensorDict to contain primary policy key '{policy_name}', "
                f"but available keys were: {sorted(td.keys())}"
            )
        return policy_td

    @property
    def policy(self) -> Any:
        if self._context is None:
            return self._portable_policy
        if self._context.current_slice_cfg is None:
            if self._portable_policy is not None:
                return self._portable_policy
            raise RuntimeError("Loss policy is unavailable before the current trajectory slice is set")
        return self._primary_policy()

    @policy.setter
    def policy(self, value: Any) -> None:
        self._portable_policy = value

    def _training_env_id(self, context: ComponentContext, *, error: Optional[str] = None) -> slice:
        env_slice = context.training_env_id
        if env_slice is None:
            raise RuntimeError(error or "ComponentContext.training_env_id is missing in rollout.")
        return env_slice

    def _zero(self) -> Tensor:
        return self._zero_tensor

    def _portable_policy_value(self) -> Any:
        if self._context is None or self._context.current_slice_cfg is None:
            return self._portable_policy
        return self._primary_policy()

    def _sync_portable_loss(self, portable_loss: PortableLoss | None = None) -> PortableLoss:
        portable = self._portable_loss if portable_loss is None else portable_loss
        if portable is None:
            raise RuntimeError("Loss has no attached portable delegate")
        portable.policy = self._portable_policy_value()
        portable.replay = self.replay
        return portable

    def _build_train_input(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> LossTrainInput:
        indices = shared_loss_data["indices"] if "indices" in shared_loss_data.keys() else None
        shared_td = shared_loss_data.exclude(*_LEGACY_TRAIN_RESERVED_KEYS)
        return LossTrainInput(
            train_td=shared_loss_data["policy_td"],
            minibatch_td=shared_loss_data["sampled_mb"],
            shared_td=shared_td,
            scalars=LossScalars(epoch=context.epoch, agent_step=context.agent_step, mb_idx=mb_idx),
            indices=indices,
        )

    def _run_portable_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> LossStepResult:
        portable = self._sync_portable_loss()
        result = portable.run_train(self._build_train_input(shared_loss_data, context, mb_idx), context)
        return LossStepResult(
            loss=result.loss,
            shared_td=self._merge_portable_shared_td(shared_loss_data, result.shared_td),
            metrics=result.metrics,
            stop_update_epoch=result.stop_update_epoch,
        )

    def _merge_portable_shared_td(self, shared_loss_data: TensorDict, shared_td: TensorDict) -> TensorDict:
        merged = TensorDict({}, batch_size=shared_loss_data.batch_size, device=shared_loss_data.device)
        merged.update(shared_td)
        for key in _LEGACY_TRAIN_RESERVED_KEYS:
            if key in shared_loss_data.keys():
                merged[key] = shared_loss_data[key]
        return merged

    def _normalize_train_result(self, result: TrainResult) -> tuple[Tensor, TensorDict, bool]:
        if isinstance(result, LossStepResult):
            self._record_metrics(result.metrics)
            return result.loss, result.shared_td, result.stop_update_epoch
        return result

    def _record_metrics(self, metrics: Mapping[str, float]) -> None:
        for name, value in metrics.items():
            self.loss_tracker[name].append(float(value))

    def attach_replay_buffer(self, experience: Experience) -> None:
        """Attach the replay buffer to the loss."""
        self.replay = experience
        if self._portable_loss is not None:
            self._portable_loss.replay = experience

    # End utility helpers
