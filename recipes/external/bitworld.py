from __future__ import annotations

from cortex.cells import AxonCellConfig, sLSTMCellConfig
from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig, BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.external_envs.bitworld import (
    BITWORLD_AMONG_THEM_AGENT_COUNT,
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
DEFAULT_MINIBATCH_SIZE = DEFAULT_NUM_ENVS * BITWORLD_AMONG_THEM_AGENT_COUNT * DEFAULT_BPTT_HORIZON
DEFAULT_UPDATE_EPOCHS = 1
DEFAULT_FRAME_STACK = 1
DEFAULT_ACTION_REPEAT = 1
DEFAULT_OBSERVATION_MODE = "state"
DEFAULT_IMPOSTER_COUNT = 0
DEFAULT_BUTTON_CALLS = 0
DEFAULT_STATE_GRID = False


def _default_policy_architecture(observation_mode: str) -> PolicyArchitecture:
    if observation_mode == "state":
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
    episode_steps: int | None = None,
    frame_stack: int = DEFAULT_FRAME_STACK,
    action_repeat: int | None = DEFAULT_ACTION_REPEAT,
    observation_mode: str = DEFAULT_OBSERVATION_MODE,
    imposter_count: int | None = DEFAULT_IMPOSTER_COUNT,
    button_calls: int | None = DEFAULT_BUTTON_CALLS,
    state_grid: bool = DEFAULT_STATE_GRID,
    bptt_horizon: int = DEFAULT_BPTT_HORIZON,
    minibatch_size: int = DEFAULT_MINIBATCH_SIZE,
    update_epochs: int = DEFAULT_UPDATE_EPOCHS,
    learning_rate: float = 0.001,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
):
    env_kwargs = {
        "repo_path": bitworld_repo_path,
        "frame_stack": frame_stack,
        "action_repeat": action_repeat,
        "observation_mode": observation_mode,
        "imposter_count": imposter_count,
        "button_calls": button_calls,
        "state_grid": state_grid,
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
    policy_architecture = policy_architecture or _default_policy_architecture(observation_mode)

    total_agents = num_envs * BITWORLD_AMONG_THEM_AGENT_COUNT
    batch_size = total_agents * bptt_horizon
    trainer_cfg = TrainerConfig(
        total_timesteps=total_timesteps,
        batch_size=batch_size,
        minibatch_size=aligned_external_minibatch_size(
            batch_size=batch_size,
            requested_minibatch_size=minibatch_size,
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
    tool.trainer = tool.trainer.model_copy(
        update={
            "minibatch_size": aligned_external_minibatch_size(
                batch_size=tool.trainer.batch_size,
                requested_minibatch_size=minibatch_size,
                bptt_horizon=bptt_horizon,
            )
        }
    )
    return tool
