from __future__ import annotations

from collections.abc import Callable

from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.loss.cognitive_substrate import (
    CognitiveSubstrateActorConfig,
    CognitiveSubstrateCriticConfig,
    CognitiveSubstratePredictiveLossConfig,
    CognitiveSubstrateSuccessorFeaturesLossConfig,
)
from metta.rl.loss.losses import LossesConfig


def resolve_cognitive_substrate_architecture(
    policy_architecture: PolicyArchitecture | None,
    *,
    default_factory: Callable[[], CognitiveSubstratePolicyConfig],
    **updates: object,
) -> CognitiveSubstratePolicyConfig:
    architecture = policy_architecture or default_factory()
    if not isinstance(architecture, CognitiveSubstratePolicyConfig):
        raise TypeError(
            f"CognitiveSubstrate recipes expect a CognitiveSubstratePolicyConfig, got {type(architecture).__name__}"
        )
    if updates:
        architecture = architecture.model_copy(update=updates)
    return architecture


def build_cognitive_substrate_losses(
    *,
    policy_architecture: CognitiveSubstratePolicyConfig,
    predictive_loss_coef: float = 1.0,
    successor_loss_coef: float = 1.0,
    successor_td_coef: float = 1.0,
    successor_reward_coef: float = 1.0,
    intrinsic_beta_count: float = 0.01,
    intrinsic_beta_delta: float = 0.001,
    intrinsic_delta_clip: float = 1.0,
    gamma: float = 0.99,
) -> LossesConfig:
    losses: dict[str, object] = {}
    if policy_architecture.enable_successor:
        losses["cognitive_substrate_successor_features"] = CognitiveSubstrateSuccessorFeaturesLossConfig(
            loss_coef=successor_loss_coef,
            td_coef=successor_td_coef,
            reward_coef=successor_reward_coef,
            intrinsic_enabled=policy_architecture.enable_intrinsic_reward,
            gamma=gamma,
            beta_count=intrinsic_beta_count,
            beta_delta=intrinsic_beta_delta,
            delta_clip=intrinsic_delta_clip,
        )

    losses["ppo_critic"] = CognitiveSubstrateCriticConfig()
    losses["ppo_actor"] = CognitiveSubstrateActorConfig()

    if policy_architecture.enable_predictive:
        losses["cognitive_substrate_predictive"] = CognitiveSubstratePredictiveLossConfig(
            loss_coef=predictive_loss_coef
        )

    return LossesConfig(losses=losses)


__all__ = [
    "build_cognitive_substrate_losses",
    "resolve_cognitive_substrate_architecture",
]
