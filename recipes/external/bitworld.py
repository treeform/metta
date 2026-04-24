from __future__ import annotations

from typing import Optional

from cortex.cells import sLSTMCellConfig
from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.external_envs.bitworld import BITWORLD_ACTION_NAMES, BITWORLD_FACTORY_PATH, DEFAULT_BITWORLD_REPO_PATH
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool, tune_external_train_tool
from recipes.experiment.architectures import get_architecture

DEFAULT_NUM_ENVS = 8
DEFAULT_TOTAL_TIMESTEPS = 50_000
DEFAULT_BPTT_HORIZON = 64
DEFAULT_MINIBATCH_SIZE = 512


def _default_policy_architecture() -> PolicyArchitecture:
    return DefaultPolicyConfig(
        feature_extractor=BoxCNNFeatureExtractorConfig(hidden_dim=256, output_dim=128),
        actor_hidden=128,
        critic_hidden=256,
        cortex_num_layers=1,
        cortex_cells=[sLSTMCellConfig()],
    )


def train(
    env_name: str = "bubble_eats",
    *,
    bitworld_repo_path: str = DEFAULT_BITWORLD_REPO_PATH,
    num_envs: int = DEFAULT_NUM_ENVS,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
    episode_steps: int | None = None,
    frame_stack: int = 4,
    fps: float = 0.0,
    action_repeat: int | None = None,
    learning_rate: float = 0.001,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
):
    env_kwargs = {
        "env_name": env_name,
        "repo_path": bitworld_repo_path,
        "frame_stack": frame_stack,
        "fps": fps,
        "action_repeat": action_repeat,
    }
    if episode_steps is not None:
        env_kwargs["max_episode_steps"] = episode_steps

    env_cfg = ExternalEnvironmentConfig(
        api="native_puffer",
        factory_path=BITWORLD_FACTORY_PATH,
        kwargs=env_kwargs,
        action_names=BITWORLD_ACTION_NAMES,
    )
    if isinstance(policy_architecture, str):
        policy_architecture = get_architecture(policy_architecture)
    policy_architecture = policy_architecture or _default_policy_architecture()

    trainer_cfg = TrainerConfig(
        total_timesteps=total_timesteps,
        batch_size=num_envs * DEFAULT_BPTT_HORIZON,
        minibatch_size=min(DEFAULT_MINIBATCH_SIZE, num_envs * DEFAULT_BPTT_HORIZON),
        bptt_horizon=DEFAULT_BPTT_HORIZON,
        update_epochs=2,
    )
    trainer_cfg.optimizer.learning_rate = learning_rate

    tool = build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        evaluator_cfg=EvaluatorConfig(
            epoch_interval=10,
            evaluate_local=True,
            skip_git_check=True,
            num_external_episodes=4,
        ),
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
    return tune_external_train_tool(
        tool,
        forward_pass_minibatch_target_size=max(2, num_envs),
        gamma=0.99,
    )
