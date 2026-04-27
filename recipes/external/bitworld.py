from __future__ import annotations

from cortex.cells import AxonCellConfig, sLSTMCellConfig
from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig, BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.external_envs.bitworld import (
    BITWORLD_FACTORY_PATH,
    DEFAULT_BITWORLD_REPO_PATH,
)
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig
from metta.rl.training.teacher import TeacherConfig
from mettagrid.bitworld import BITWORLD_ACTION_NAMES
from recipes.experiment._external_recipe_utils import (
    aligned_external_minibatch_size,
    build_external_train_tool,
    tune_external_train_tool,
)
from recipes.experiment.architectures import get_architecture

DEFAULT_NUM_ENVS = 512
DEFAULT_TOTAL_TIMESTEPS = 10_000_000_000
DEFAULT_BPTT_HORIZON = 32
DEFAULT_MINIBATCH_SIZE: int | None = None
DEFAULT_UPDATE_EPOCHS = 1


def _default_policy_architecture(observation_shape: tuple[int, ...]) -> PolicyArchitecture:
    if len(observation_shape) < 3:
        return DefaultPolicyConfig(
            feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[64], output_dim=64),
            actor_hidden=64,
            critic_hidden=128,
            cortex_num_layers=1,
            cortex_cells=[AxonCellConfig()],
        )
    return DefaultPolicyConfig(
        feature_extractor=BoxCNNFeatureExtractorConfig(hidden_dim=256, output_dim=128),
        actor_hidden=128,
        critic_hidden=256,
        cortex_num_layers=1,
        cortex_cells=[sLSTMCellConfig()],
    )


def train(
    *,
    bitworld_repo_path: str | None = DEFAULT_BITWORLD_REPO_PATH,
    num_envs: int = DEFAULT_NUM_ENVS,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
    bptt_horizon: int = DEFAULT_BPTT_HORIZON,
    minibatch_size: int | None = DEFAULT_MINIBATCH_SIZE,
    update_epochs: int = DEFAULT_UPDATE_EPOCHS,
    learning_rate: float = 0.001,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
):
    env_cfg = ExternalEnvironmentConfig(
        api="native_puffer",
        factory_path=BITWORLD_FACTORY_PATH,
        kwargs={"repo_path": bitworld_repo_path},
        action_names=BITWORLD_ACTION_NAMES,
    )
    env_info = inspect_external_env(env_cfg)
    if isinstance(policy_architecture, str):
        policy_architecture = get_architecture(policy_architecture)
    observation_shape = tuple(int(dim) for dim in env_info.single_observation_space.shape)
    policy_architecture = policy_architecture or _default_policy_architecture(observation_shape)

    total_agents = num_envs * env_info.num_agents
    batch_size = total_agents * bptt_horizon
    requested_minibatch_size = batch_size if minibatch_size is None else minibatch_size
    trainer_cfg = TrainerConfig(
        total_timesteps=total_timesteps,
        batch_size=batch_size,
        minibatch_size=aligned_external_minibatch_size(
            batch_size=batch_size,
            requested_minibatch_size=requested_minibatch_size,
            bptt_horizon=bptt_horizon,
        ),
        bptt_horizon=bptt_horizon,
        update_epochs=update_epochs,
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
    tool = tune_external_train_tool(
        tool,
        forward_pass_minibatch_target_size=max(2, total_agents),
        gamma=0.99,
    )
    tool.stats_reporter.progress_metric = "env_game/task_progress"
    tool.stats_reporter.progress_metric_label = "task_progress"
    tool.trainer = tool.trainer.model_copy(
        update={
            "minibatch_size": aligned_external_minibatch_size(
                batch_size=tool.trainer.batch_size,
                requested_minibatch_size=requested_minibatch_size,
                bptt_horizon=bptt_horizon,
            )
        }
    )
    return tool
