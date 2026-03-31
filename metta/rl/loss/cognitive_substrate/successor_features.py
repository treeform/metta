from __future__ import annotations

from typing import Any, Optional, cast

import torch
from cortex.cognitive_substrate import (
    compute_successor_intrinsic_bonus,
    compute_successor_reward_reconstruction_loss,
    update_prev_successor_state_,
)
from pydantic import Field, model_validator
from tensordict import TensorDict
from torch import Tensor
from torchrl.data import Composite, UnboundedContinuous

from metta.agent.policies.cognitive_substrate import (
    SUCCESSOR_H_KEY,
    SUCCESSOR_PHI_KEY,
    SUCCESSOR_PSI_KEY,
    SUCCESSOR_REWARD_PRED_KEY,
)
from metta.rl.diff_horde.cumulants import DiffHordeCumulantsConfig, TDKeyCumulantSpec
from metta.rl.loss.diff_horde import DiffHordeLoss, DiffHordeLossConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext


def _default_substrate_cumulants() -> DiffHordeCumulantsConfig:
    return DiffHordeCumulantsConfig.model_validate(
        [{"kind": "td_key", "name": "substrate_phi", "key": SUCCESSOR_PHI_KEY}]
    )


def _resolve_policy_for_cumulant_inference(policy_assets: PolicyAssetRegistry) -> Any:
    trainable_policy_names = [
        name for name, cfg in policy_assets.configs.items() if cfg.trainable and cfg.optimizer is not None
    ]
    if len(trainable_policy_names) == 1:
        return policy_assets.get(trainable_policy_names[0])
    if len(policy_assets.policies) == 1:
        return next(iter(policy_assets.policies.values()))
    raise RuntimeError(
        "CognitiveSubstrateSuccessorFeaturesLossConfig could not infer cumulant feature width from policy outputs: "
        f"expected exactly one trainable policy, got {trainable_policy_names or sorted(policy_assets.policies)}"
    )


class CognitiveSubstrateSuccessorFeaturesLossConfig(DiffHordeLossConfig):
    loss_coef: float = Field(default=1.0, ge=0)
    td_coef: float = Field(default=1.0, ge=0)
    reward_coef: float = Field(default=1.0, ge=0)

    intrinsic_enabled: bool = True
    beta_count: float = Field(default=0.01, ge=0)
    epsilon: float = Field(default=1e-4, gt=0)
    beta_delta: float = Field(default=0.001, ge=0)
    delta_clip: float = Field(default=1.0, gt=0)

    cumulants: DiffHordeCumulantsConfig = Field(default_factory=_default_substrate_cumulants)
    gamma: float | list[float] = 0.99
    lambda_: float | list[float] = 0.0
    beta: float = 0.0
    normalize_cumulants: bool = False
    cumulant_centering: str = "none"
    aux_module_name: str = "successor_box"
    psi_key: str = SUCCESSOR_PSI_KEY
    h_key: str = SUCCESSOR_H_KEY
    psi_all_actions_key: str | None = None
    h_all_actions_key: str | None = None
    target_log_prob_key: str = "act_log_prob"
    behavior_log_prob_key: str = "act_log_prob"

    @model_validator(mode="after")
    def _align_diff_horde_coefs(self) -> "CognitiveSubstrateSuccessorFeaturesLossConfig":
        self.vf_coef = float(self.td_coef)
        self.aux_coef = float(self.td_coef)
        return self

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: Any,
        device: torch.device,
        instance_name: str,
    ) -> "CognitiveSubstrateSuccessorFeaturesLoss":
        cfg = self.model_copy(deep=True)
        policy = _resolve_policy_for_cumulant_inference(policy_assets)
        unresolved_specs = [
            spec for spec in cfg.cumulants.specs if isinstance(spec, TDKeyCumulantSpec) and spec.size is None
        ]
        if unresolved_specs:
            cfg.cumulants.infer_td_key_sizes_from_policy(policy)
        return CognitiveSubstrateSuccessorFeaturesLoss(policy_assets, trainer_cfg, env, device, instance_name, cfg)


class CognitiveSubstrateSuccessorFeaturesLoss(DiffHordeLoss):
    cfg: CognitiveSubstrateSuccessorFeaturesLossConfig

    __slots__ = ("prev_psi_agentF",)

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: Any,
        device: torch.device,
        instance_name: str,
        cfg: CognitiveSubstrateSuccessorFeaturesLossConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.prev_psi_agentF = torch.empty((0, self._num_cumulants), dtype=torch.float32, device=self.device)
        self.register_state_attr("prev_psi_agentF")

    def get_experience_spec(self) -> Composite:
        spec = super().get_experience_spec()
        scalar_f32 = UnboundedContinuous(shape=torch.Size([]), dtype=torch.float32)
        spec["rewards"] = scalar_f32
        spec["extrinsic_rewards"] = scalar_f32
        spec["intrinsic_rewards"] = scalar_f32
        return spec

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        keys = super().policy_output_keys(policy_td)
        keys.add(SUCCESSOR_REWARD_PRED_KEY)
        return keys

    def on_rollout_start(self, context: ComponentContext | None = None) -> None:
        super().on_rollout_start(context)
        ctx = self._ensure_context(context)
        self._ensure_prev_psi(total_agents=int(ctx.experience.total_agents))

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        super().run_rollout_postprocess(td, context)
        student_td = td.get(self._primary_policy_name(), None)
        if student_td is None:
            return

        psi_bf = student_td[SUCCESSOR_PSI_KEY].to(device=self.device, dtype=torch.float32).detach()
        agent_ids = student_td["agent_slot_ids"].squeeze(-1).to(device=self.device, dtype=torch.long)
        self._ensure_prev_psi(total_agents=int(context.experience.total_agents))

        prev_psi_bf = self.prev_psi_agentF[agent_ids]
        prev_valid_b = ~torch.isnan(prev_psi_bf).any(dim=-1)
        intrinsic_result = compute_successor_intrinsic_bonus(
            psi_bf=psi_bf,
            prev_psi_bf=torch.nan_to_num(prev_psi_bf),
            prev_valid_b=prev_valid_b,
            beta_count=float(self.cfg.beta_count) if self.cfg.intrinsic_enabled else 0.0,
            epsilon=float(self.cfg.epsilon),
            beta_delta=float(self.cfg.beta_delta) if self.cfg.intrinsic_enabled else 0.0,
            delta_clip=float(self.cfg.delta_clip),
        )

        rewards = student_td["rewards"].to(dtype=torch.float32)
        if "extrinsic_rewards" not in student_td:
            student_td["extrinsic_rewards"] = rewards.detach().clone()
        student_td["intrinsic_rewards"] = intrinsic_result.intrinsic_b.detach().to(
            device=rewards.device, dtype=rewards.dtype
        )
        student_td["rewards"] = rewards + intrinsic_result.intrinsic_b.to(device=rewards.device, dtype=rewards.dtype)

        boundary_b = torch.logical_or(student_td["dones"] > 0.5, student_td["truncateds"] > 0.5).to(device=self.device)
        update_prev_successor_state_(
            prev_psi_agentF=self.prev_psi_agentF,
            agent_ids_b=agent_ids,
            psi_bf=psi_bf,
            boundary_b=boundary_b,
        )
        self.loss_tracker["successor_intrinsic_reward_mean"].append(float(intrinsic_result.intrinsic_b.mean().item()))

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        td_loss, shared_loss_data, skip_backward = super().run_train(shared_loss_data, context, mb_idx)
        if skip_backward:
            return td_loss, shared_loss_data, skip_backward

        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        sampled_mb = cast(TensorDict, shared_loss_data["sampled_mb"])
        extrinsic_rewards = (
            sampled_mb["extrinsic_rewards"] if "extrinsic_rewards" in sampled_mb else sampled_mb["rewards"]
        )
        reward_result = compute_successor_reward_reconstruction_loss(
            reward_pred_bt=policy_td[SUCCESSOR_REWARD_PRED_KEY].to(dtype=torch.float32),
            extrinsic_rewards_bt=extrinsic_rewards.to(dtype=torch.float32),
        )

        total = td_loss + float(self.cfg.reward_coef) * reward_result.loss
        self.loss_tracker["successor_reward_loss"].append(float(reward_result.loss.item()))
        self.loss_tracker["successor_total_loss"].append(float(total.item()))
        return float(self.cfg.loss_coef) * total, shared_loss_data, False

    def _ensure_prev_psi(self, *, total_agents: int) -> None:
        expected = (total_agents, self._num_cumulants)
        if self.prev_psi_agentF.shape == expected and self.prev_psi_agentF.device == self.device:
            return
        if self.prev_psi_agentF.numel() == 0:
            self.prev_psi_agentF = torch.full(expected, torch.nan, device=self.device, dtype=torch.float32)
            return
        if self.prev_psi_agentF.shape != expected:
            raise RuntimeError(
                "CognitiveSubstrateSuccessorFeaturesLoss intrinsic-state shape mismatch: "
                f"expected {expected}, got {tuple(self.prev_psi_agentF.shape)}"
            )
        self.prev_psi_agentF = self.prev_psi_agentF.to(device=self.device, dtype=torch.float32)


__all__ = [
    "CognitiveSubstrateSuccessorFeaturesLoss",
    "CognitiveSubstrateSuccessorFeaturesLossConfig",
]
