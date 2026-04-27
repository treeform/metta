from __future__ import annotations

from typing import Any, Callable

import torch
from glp.core.loss import Loss as PortableLoss
from glp.core.loss import LossConfig as PortableLossConfig
from glp.core.loss import LossScalars, LossStepResult, LossTrainInput, ReplayFieldSpec
from tensordict import TensorDict
from torchrl.data import Composite, UnboundedContinuous, UnboundedDiscrete

from metta.rl.loss.loss import Loss
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment

PortableCfgResolver = Callable[[PortableLossConfig, Loss, ComponentContext | None], PortableLossConfig]
PortableRuntimeAdapter = Callable[[ComponentContext], Any]
RolloutTensorSelector = Callable[[TensorDict, ComponentContext], TensorDict | None]
PolicyAdapter = Callable[[Any], Any]
TrainPhaseEndHook = Callable[[Loss, ComponentContext], None]

_LEGACY_TRAIN_RESERVED_KEYS = ("sampled_mb", "policy_td", "indices")


class PortableLossWrapper(Loss):
    """Generic metta wrapper that hosts a portable glp loss."""

    __slots__ = (
        "_portable_base_cfg",
        "_portable_cfg_resolver",
        "_portable_runtime_adapter",
        "_rollout_td_selector",
        "_policy_adapter",
        "_on_train_phase_end_hook",
        "_merge_shared_in_place",
    )

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: Any,
        *,
        portable_loss: PortableLoss,
        portable_base_cfg: PortableLossConfig,
        portable_cfg_resolver: PortableCfgResolver,
        portable_runtime_adapter: PortableRuntimeAdapter | None = None,
        rollout_td_selector: RolloutTensorSelector | None = None,
        policy_adapter: PolicyAdapter | None = None,
        on_train_phase_end_hook: TrainPhaseEndHook | None = None,
        merge_shared_in_place: bool = False,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self._portable_base_cfg = portable_base_cfg
        self._portable_cfg_resolver = portable_cfg_resolver
        self._portable_runtime_adapter = portable_runtime_adapter or (lambda context: context)
        self._rollout_td_selector = rollout_td_selector
        self._policy_adapter = policy_adapter or _default_policy_adapter
        self._on_train_phase_end_hook = on_train_phase_end_hook
        self._merge_shared_in_place = merge_shared_in_place
        self.attach_portable_loss(portable_loss)

    def get_experience_spec(self) -> Composite:
        spec = Composite()
        portable = self._sync_portable_loss()
        for field in portable.replay_field_specs():
            spec[field.key] = _to_torchrl_spec(field)
        return spec

    def policy_output_keys(self, policy_td: TensorDict | None = None) -> set[str]:
        portable = self._sync_portable_loss()
        keys = portable.required_policy_output_keys()
        if policy_td is not None and any(key not in policy_td for key in keys):
            return set()
        return keys

    def on_epoch_start(self, context: ComponentContext | None = None) -> None:
        ctx = self._require_context(context)
        self._sync_portable_loss().on_epoch_start(self._portable_runtime_adapter(ctx))

    def on_rollout_start(self, context: ComponentContext | None = None) -> None:
        ctx = self._require_context(context)
        on_rollout_start = getattr(self._sync_portable_loss(), "on_rollout_start", None)
        if on_rollout_start is not None:
            on_rollout_start(self._portable_runtime_adapter(ctx))

    def run_rollout_preprocess(self, td: TensorDict, context: ComponentContext) -> None:
        selected_td = (
            self._rollout_td_selector(td, context) if self._rollout_td_selector else self._primary_policy_td(td)
        )
        if selected_td is None:
            return
        self._sync_portable_loss().run_rollout_preprocess(selected_td, self._portable_runtime_adapter(context))

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        selected_td = (
            self._rollout_td_selector(td, context) if self._rollout_td_selector else self._primary_policy_td(td)
        )
        if selected_td is None:
            return
        self._sync_portable_loss().run_rollout_postprocess(selected_td, self._portable_runtime_adapter(context))

    def on_train_phase_end(self, context: ComponentContext | None = None) -> None:
        ctx = self._require_context(context)
        self._sync_portable_loss().on_train_phase_end(self._portable_runtime_adapter(ctx))
        if self._on_train_phase_end_hook is not None:
            self._on_train_phase_end_hook(self, ctx)

    def _portable_policy_value(self) -> Any:
        return self._policy_adapter(super()._portable_policy_value())

    def _sync_portable_loss(self, portable_loss: PortableLoss | None = None) -> PortableLoss:
        portable = super()._sync_portable_loss(portable_loss)
        portable.cfg = self._portable_cfg_resolver(
            base_cfg=self._portable_base_cfg,
            loss=self,
            context=self._context,
        )
        return portable

    def _build_train_input(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> LossTrainInput:
        _ = context
        indices = shared_loss_data["indices"] if "indices" in shared_loss_data.keys() else None
        shared_td = shared_loss_data.exclude(*_LEGACY_TRAIN_RESERVED_KEYS)
        return LossTrainInput(
            train_td=shared_loss_data["policy_td"],
            minibatch_td=shared_loss_data["sampled_mb"],
            shared_td=shared_td,
            scalars=LossScalars(
                epoch=int(getattr(context, "epoch", 0)),
                agent_step=int(getattr(context, "agent_step", 0)),
                mb_idx=mb_idx,
            ),
            indices=indices,
        )

    def _run_portable_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> LossStepResult:
        portable = self._sync_portable_loss()
        result = portable.run_train(
            self._build_train_input(shared_loss_data, context, mb_idx),
            self._portable_runtime_adapter(context),
        )
        if self._merge_shared_in_place:
            shared_loss_data.update(result.shared_td)
            merged_shared_td = shared_loss_data
        else:
            merged_shared_td = self._merge_portable_shared_td(shared_loss_data, result.shared_td)
        return LossStepResult(
            loss=result.loss,
            shared_td=merged_shared_td,
            metrics=result.metrics,
            stop_update_epoch=result.stop_update_epoch,
        )


def _to_torchrl_spec(field: ReplayFieldSpec):
    if field.kind == "continuous":
        return UnboundedContinuous(shape=torch.Size(field.shape), dtype=field.dtype)
    if field.kind == "discrete":
        return UnboundedDiscrete(shape=torch.Size(field.shape), dtype=field.dtype)
    raise RuntimeError(f"Unknown replay field kind '{field.kind}'")


def _default_policy_adapter(policy: Any) -> Any:
    return policy
