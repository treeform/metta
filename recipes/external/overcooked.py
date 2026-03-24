from __future__ import annotations

from typing import Optional

from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.public_envs import OVERCOOKED_ACTION_NAMES
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool


def train(
    layout_name: str = "cramped_room",
    reward_mode: str = "combined",
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    trainer_cfg = TrainerConfig(total_timesteps=5_000_000)
    env_cfg = ExternalEnvironmentConfig(
        api="pettingzoo_parallel",
        factory_path="metta.rl.public_envs.make_overcooked_parallel_env",
        kwargs={"layout_name": layout_name, "reward_mode": reward_mode},
        action_names=OVERCOOKED_ACTION_NAMES,
    )
    policy_architecture = policy_architecture or DefaultPolicyConfig(feature_extractor=BoxCNNFeatureExtractorConfig())
    return build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
