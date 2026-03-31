from __future__ import annotations

from typing import Any, Optional, cast

import torch
from cortex.cognitive_substrate import compute_predictive_objective
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor
from torchrl.data import Composite, UnboundedDiscrete

from metta.agent.policies.cognitive_substrate import (
    LATENT_KEY,
    PREDICTIVE_LATENTS_KEY,
    PREDICTIVE_OUTPUT_KEYS,
    PREDICTIVE_REWARDS_KEY,
    PREDICTIVE_VALUES_KEY,
    predictive_action_head_logits_key,
)
from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.training import ComponentContext


class CognitiveSubstratePredictiveLossConfig(LossConfig):
    loss_coef: float = Field(default=1.0, ge=0)
    latent_coef: float = Field(default=1.0, ge=0)
    reward_coef: float = Field(default=1.0, ge=0)
    value_coef: float = Field(default=1.0, ge=0)
    action_head_policy_coefs: list[float] = Field(default_factory=lambda: [1.0, 1.0])

    def create(
        self,
        policy_assets: Any,
        trainer_cfg: Any,
        env: Any,
        device: torch.device,
        instance_name: str,
    ) -> "CognitiveSubstratePredictiveLoss":
        return CognitiveSubstratePredictiveLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class CognitiveSubstratePredictiveLoss(Loss):
    cfg: CognitiveSubstratePredictiveLossConfig

    def get_experience_spec(self) -> Composite:
        spec = Composite(
            actions=UnboundedDiscrete(shape=torch.Size([]), dtype=torch.int32),
        )
        if self.env.policy_env_info.vibe_action_names:
            spec["vibe_actions"] = UnboundedDiscrete(shape=torch.Size([]), dtype=torch.int32)
        return spec

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        keys = set(PREDICTIVE_OUTPUT_KEYS)
        keys.update({"full_log_probs", "values"})
        keys.add(predictive_action_head_logits_key(0))
        if policy_td is not None and "vibe_full_log_probs" in policy_td:
            keys.add("vibe_full_log_probs")
        if policy_td is not None and predictive_action_head_logits_key(1) in policy_td:
            keys.add(predictive_action_head_logits_key(1))
        return keys

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        del context, mb_idx
        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        sampled_mb = cast(TensorDict, shared_loss_data["sampled_mb"])
        if "advantages" not in shared_loss_data:
            raise RuntimeError(
                "CognitiveSubstratePredictiveLoss requires advantages; ensure ppo_critic runs before it."
            )
        advantages = shared_loss_data["advantages"].to(dtype=torch.float32)

        extrinsic_rewards = (
            sampled_mb["extrinsic_rewards"] if "extrinsic_rewards" in sampled_mb else sampled_mb["rewards"]
        )
        pred_action_head_logits: list[Tensor] = [
            policy_td[predictive_action_head_logits_key(0)].to(dtype=torch.float32)
        ]
        target_action_head_log_probs: list[Tensor] = [policy_td["full_log_probs"].to(dtype=torch.float32).detach()]
        if predictive_action_head_logits_key(1) in policy_td and "vibe_full_log_probs" in policy_td:
            pred_action_head_logits.append(policy_td[predictive_action_head_logits_key(1)].to(dtype=torch.float32))
            target_action_head_log_probs.append(policy_td["vibe_full_log_probs"].to(dtype=torch.float32).detach())

        result = compute_predictive_objective(
            z_btF=policy_td[LATENT_KEY].to(dtype=torch.float32),
            pred_latents_btHF=policy_td[PREDICTIVE_LATENTS_KEY].to(dtype=torch.float32),
            pred_rewards_btH=policy_td[PREDICTIVE_REWARDS_KEY].to(dtype=torch.float32),
            pred_values_btH=policy_td[PREDICTIVE_VALUES_KEY].to(dtype=torch.float32),
            pred_action_head_logits_btHA=pred_action_head_logits,
            target_action_head_log_probs_btA=target_action_head_log_probs,
            extrinsic_rewards_bt=extrinsic_rewards.to(dtype=torch.float32),
            value_targets_bt=(sampled_mb["values"].to(dtype=torch.float32) + advantages).detach(),
            boundary_bt=torch.logical_or(sampled_mb["dones"] > 0.5, sampled_mb["truncateds"] > 0.5),
            latent_coef=float(self.cfg.latent_coef),
            reward_coef=float(self.cfg.reward_coef),
            value_coef=float(self.cfg.value_coef),
            action_head_policy_coefs=self.cfg.action_head_policy_coefs,
        )
        if result.active_horizons == 0:
            return self._zero(), shared_loss_data, False

        self.loss_tracker["predictive_total_loss"].append(float(result.total.item()))
        self.loss_tracker["predictive_latent_loss"].append(float(result.latent_loss.item()))
        self.loss_tracker["predictive_reward_loss"].append(float(result.reward_loss.item()))
        self.loss_tracker["predictive_value_loss"].append(float(result.value_loss.item()))
        for head_index, policy_loss in enumerate(result.action_head_policy_losses):
            if bool(policy_loss.abs().item() > 0):
                self.loss_tracker[f"predictive_action_head_policy_loss_{head_index}"].append(float(policy_loss.item()))

        return float(self.cfg.loss_coef) * result.total, shared_loss_data, False


__all__ = [
    "CognitiveSubstratePredictiveLoss",
    "CognitiveSubstratePredictiveLossConfig",
]
