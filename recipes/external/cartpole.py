from __future__ import annotations

from typing import Optional

from cortex.cells import sLSTMCellConfig
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool
from recipes.experiment.architectures import get_architecture


def train(
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
):
    trainer_cfg = TrainerConfig(
        total_timesteps=15_000_000,
        batch_size=81_920,
        minibatch_size=81_920,
        bptt_horizon=64,
        update_epochs=2,
    )
    trainer_cfg.optimizer.learning_rate = 0.001
    env_cfg = ExternalEnvironmentConfig(
        api="native_puffer",
        factory_path="external_envs.popgym.make_cartpole_puffer_env",
        action_names=("left", "right"),
    )
    if isinstance(policy_architecture, str):
        policy_architecture = get_architecture(policy_architecture)
    policy_architecture = policy_architecture or DefaultPolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[], output_dim=8),
        actor_hidden=8,
        critic_hidden=16,
        cortex_num_layers=1,
        cortex_cells=[sLSTMCellConfig()],
    )
    tool = build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
    tool.evaluator.num_external_episodes = 8
    return tool
