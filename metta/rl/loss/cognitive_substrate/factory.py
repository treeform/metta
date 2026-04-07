from __future__ import annotations

from typing import TYPE_CHECKING

from metta.rl.loss.cognitive_substrate.predictive import CognitiveSubstratePredictiveLossConfig
from metta.rl.loss.cognitive_substrate.successor_features import CognitiveSubstrateSuccessorFeaturesLossConfig
from metta.rl.loss.losses import LossesConfig
from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig

if TYPE_CHECKING:
    from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig


def build_cognitive_substrate_losses(
    *,
    policy_architecture: "CognitiveSubstratePolicyConfig",
    predictive_loss_coef: float = 1.0,
    successor_loss_coef: float = 1.0,
    successor_td_coef: float = 1.0,
    successor_reward_coef: float = 1.0,
    successor_prediction_loss_coef: float = 0.0,
    intrinsic_beta_count: float = 0.01,
    intrinsic_beta_delta: float = 0.001,
    intrinsic_beta_successor_prediction: float = 0.0,
    intrinsic_delta_clip: float = 1.0,
    intrinsic_successor_prediction_clip: float = 1.0,
    gamma: float = 0.99,
) -> LossesConfig:
    loss_configs = {}

    if policy_architecture.enable_successor:
        loss_configs["cognitive_substrate_successor_features"] = CognitiveSubstrateSuccessorFeaturesLossConfig(
            loss_coef=successor_loss_coef,
            td_coef=successor_td_coef,
            reward_coef=successor_reward_coef,
            successor_prediction_coef=successor_prediction_loss_coef,
            intrinsic_enabled=policy_architecture.enable_intrinsic_reward,
            gamma=gamma,
            beta_count=intrinsic_beta_count,
            beta_delta=intrinsic_beta_delta,
            beta_successor_prediction=intrinsic_beta_successor_prediction,
            delta_clip=intrinsic_delta_clip,
            successor_prediction_clip=intrinsic_successor_prediction_clip,
        )

    loss_configs["ppo_critic"] = PPOCriticConfig()
    loss_configs["ppo_actor"] = PPOActorConfig()

    if policy_architecture.enable_predictive:
        loss_configs["cognitive_substrate_predictive"] = CognitiveSubstratePredictiveLossConfig(
            loss_coef=predictive_loss_coef
        )

    return LossesConfig(losses=loss_configs)


__all__ = ["build_cognitive_substrate_losses"]
