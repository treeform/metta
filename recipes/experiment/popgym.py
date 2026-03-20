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
    env_id: str = "popgym-CountRecallEasy-v0",
    *,
    antialias: bool = False,
    previous_action: bool = False,
    discrete_action: bool = False,
    count_recall_fix_action_space: bool = False,
    count_recall_error_clamp: float | None = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    trainer_cfg = TrainerConfig(total_timesteps=1_000_000)
    env_cfg = ExternalEnvironmentConfig(
        api="gymnasium",
        factory_path="metta.rl.public_envs.make_popgym_env",
        kwargs={
            "env_id": env_id,
            "antialias": antialias,
            "previous_action": previous_action,
            "discrete_action": discrete_action,
            "count_recall_fix_action_space": count_recall_fix_action_space,
            "count_recall_error_clamp": count_recall_error_clamp,
        },
        observation_adapter="flatten",
    )
    policy_architecture = policy_architecture or DefaultPolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(),
        pass_state_during_training=True,
    )
    return build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )


def count_recall(
    difficulty: str = "Easy",
    count_recall_fix_action_space: bool = False,
    count_recall_error_clamp: float | None = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    return train(
        env_id=f"popgym-CountRecall{difficulty}-v0",
        count_recall_fix_action_space=count_recall_fix_action_space,
        count_recall_error_clamp=count_recall_error_clamp,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )


def battleship(
    difficulty: str = "Easy",
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    return train(
        env_id=f"popgym-Battleship{difficulty}-v0",
        previous_action=True,
        discrete_action=True,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
