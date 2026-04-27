from dataclasses import dataclass
from typing import Any

import torch
from glp.ppo_critic import PPOCriticLoss as PortablePPOCriticLoss
from glp.ppo_critic import PPOCriticLossConfig as PortablePPOCriticLossConfig
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor
from typing_extensions import Literal

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.loss.portable_config_resolver import resolve_portable_cfg
from metta.rl.loss.portable_wrapper import PortableLossWrapper
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment


class PPOCriticConfig(LossConfig):
    vf_clip_coef: float = Field(default=0.1, ge=0)
    vf_coef: float = Field(default=0.49657103419303894, ge=0)
    # Value loss clipping toggle
    clip_vloss: bool = True
    critic_update: Literal["mse", "gtd_lambda"] = "gtd_lambda"
    aux_coef: float = Field(default=1.0, ge=0)
    beta: float = Field(default=1.0, ge=0)
    rho_clip: float = Field(default=1.0, gt=0)
    values_key: str = "values"
    h_values_key: str = "h_values"
    rewards_key: str = "rewards"
    reward_baseline_key: str = "reward_baseline"
    dones_key: str = "dones"
    truncateds_key: str = "truncateds"
    advantages_key: str = "advantages"
    advantages_pg_key: str = "advantages_pg"
    returns_key: str = "returns"
    importance_sampling_ratio_key: str = "importance_sampling_ratio"
    teacher_mask_key: str = "teacher_mask"
    agent_slot_ids_key: str = "agent_slot_ids"

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> PortableLossWrapper:
        _ = trainer_cfg
        portable_cfg = PortablePPOCriticLossConfig(
            vf_clip_coef=self.vf_clip_coef,
            vf_coef=self.vf_coef,
            clip_vloss=self.clip_vloss,
            critic_update=self.critic_update,
            aux_coef=self.aux_coef,
            beta=self.beta,
            rho_clip=self.rho_clip,
            gamma=1.0,
            gae_lambda=0.95,
            vtrace_rho_clip=1.0,
            vtrace_c_clip=1.0,
            reward_centering_enabled=True,
            reward_centering_beta=1e-3,
            values_key=self.values_key,
            h_values_key=self.h_values_key,
            rewards_key=self.rewards_key,
            reward_baseline_key=self.reward_baseline_key,
            dones_key=self.dones_key,
            truncateds_key=self.truncateds_key,
            advantages_key=self.advantages_key,
            advantages_pg_key=self.advantages_pg_key,
            returns_key=self.returns_key,
            importance_sampling_ratio_key=self.importance_sampling_ratio_key,
            teacher_mask_key=self.teacher_mask_key,
            agent_slot_ids_key=self.agent_slot_ids_key,
        )
        return PortableLossWrapper(
            policy_assets,
            trainer_cfg,
            env,
            device,
            instance_name,
            self,
            portable_loss=PortablePPOCriticLoss(device=device, cfg=portable_cfg),
            portable_base_cfg=portable_cfg,
            portable_cfg_resolver=resolve_portable_cfg,
            portable_runtime_adapter=_portable_runtime,
            rollout_td_selector=_critic_rollout_td,
            on_train_phase_end_hook=_record_explained_variance,
            merge_shared_in_place=True,
        )


@dataclass(slots=True)
class _PortablePPOCriticRuntime:
    context: ComponentContext

    @property
    def epoch(self) -> int:
        return self.context.epoch

    @property
    def agent_step(self) -> int:
        return self.context.agent_step

    @property
    def policy_assets(self) -> Any:
        return self.context.policy_assets

    @property
    def total_agents(self) -> int:
        return int(self.context.experience.total_agents)

    @property
    def avg_reward(self) -> Tensor:
        return self.context.state.avg_reward

    @avg_reward.setter
    def avg_reward(self, value: Tensor) -> None:
        self.context.state.avg_reward = value


def _portable_runtime(context: ComponentContext) -> _PortablePPOCriticRuntime:
    return _PortablePPOCriticRuntime(context=context)


def _critic_rollout_td(td: TensorDict, context: ComponentContext) -> TensorDict | None:
    if context.current_slice_cfg is None:
        return td
    return td.get(context.current_slice_cfg.primary_policy, None)


def _record_explained_variance(loss: Loss, context: ComponentContext) -> None:
    _ = context
    assert loss.replay is not None
    with torch.no_grad():
        values: Tensor = loss.replay.buffer["values"]
        adv_full: Tensor = loss.replay.buffer["advantages_full"]
        y_pred = values.flatten()
        y_true = adv_full.flatten() + values.flatten()
        var_y = y_true.var()
        ev = (1 - (y_true - y_pred).var() / var_y).item() if var_y > 0 else 0.0
        loss.loss_tracker["explained_variance"].append(float(ev))
