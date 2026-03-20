from __future__ import annotations

from typing import Optional

from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool


def train(
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    trainer_cfg = TrainerConfig(total_timesteps=1_000_000)
    env_cfg = ExternalEnvironmentConfig(
        api="gymnasium",
        env_id="CartPole-v1",
        action_names=("left", "right"),
    )
    policy_architecture = policy_architecture or DefaultPolicyConfig(feature_extractor=BoxMLPFeatureExtractorConfig())
    return build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
