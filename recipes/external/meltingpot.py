from __future__ import annotations

from typing import Optional

from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig, BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool


def train(
    substrate_name: str = "prisoners_dilemma_in_the_matrix__arena",
    observation_adapter: str = "flatten",
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    trainer_cfg = TrainerConfig(
        total_timesteps=5_000_000,
        batch_size=512,
        minibatch_size=512,
        bptt_horizon=16,
        update_epochs=1,
    )
    env_cfg = ExternalEnvironmentConfig(
        api="pettingzoo_parallel",
        factory_path="metta.rl.public_envs.make_meltingpot_parallel_env",
        kwargs={"substrate_name": substrate_name},
        observation_adapter=observation_adapter,
    )
    if policy_architecture is None:
        if observation_adapter == "stack_dict":
            policy_architecture = DefaultPolicyConfig(feature_extractor=BoxCNNFeatureExtractorConfig())
        else:
            policy_architecture = DefaultPolicyConfig(feature_extractor=BoxMLPFeatureExtractorConfig())
    return build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
