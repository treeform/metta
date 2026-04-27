from __future__ import annotations

from metta.agent.policies.bitworld import BitWorldPufferConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.external_envs.bitworld import (
    BITWORLD_AMONG_THEM_AGENT_COUNT,
    BITWORLD_FACTORY_PATH,
    DEFAULT_BITWORLD_REPO_PATH,
)
from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig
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

DEFAULT_NUM_ENVS = 64
DEFAULT_TOTAL_TIMESTEPS = 10_000_000
DEFAULT_BPTT_HORIZON = 32
DEFAULT_MINIBATCH_SIZE = 2_560
DEFAULT_UPDATE_EPOCHS = 1
DEFAULT_STATE_FRAME_STACK = 1
DEFAULT_PIXEL_FRAME_STACK = 4
DEFAULT_ACTION_REPEAT = 4
DEFAULT_OBSERVATION_MODE = "state"
PUFFERLIB_CLIP_COEF = 0.2
PUFFERLIB_VF_COEF = 2.0
PUFFERLIB_VF_CLIP_COEF = 0.2
PUFFERLIB_ENT_COEF = 0.01
PUFFERLIB_ADAM_BETA1 = 0.95
PUFFERLIB_ADAM_BETA2 = 0.999
PUFFERLIB_ADAM_EPS = 1e-12


def default_frame_stack_for_observation_mode(observation_mode: str) -> int:
    if observation_mode == "state":
        return DEFAULT_STATE_FRAME_STACK
    if observation_mode == "pixels":
        return DEFAULT_PIXEL_FRAME_STACK
    raise ValueError(f"unknown BitWorld observation_mode {observation_mode!r}")


def train(
    *,
    bitworld_repo_path: str | None = DEFAULT_BITWORLD_REPO_PATH,
    num_envs: int = DEFAULT_NUM_ENVS,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
    episode_steps: int | None = None,
    frame_stack: int | None = None,
    action_repeat: int | None = DEFAULT_ACTION_REPEAT,
    observation_mode: str = DEFAULT_OBSERVATION_MODE,
    players: int = BITWORLD_AMONG_THEM_AGENT_COUNT,
    bptt_horizon: int = DEFAULT_BPTT_HORIZON,
    minibatch_size: int | None = DEFAULT_MINIBATCH_SIZE,
    update_epochs: int = DEFAULT_UPDATE_EPOCHS,
    learning_rate: float = 0.001,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
):
    resolved_frame_stack = frame_stack
    if resolved_frame_stack is None:
        resolved_frame_stack = default_frame_stack_for_observation_mode(observation_mode)

    env_kwargs = {
        "repo_path": bitworld_repo_path,
        "frame_stack": resolved_frame_stack,
        "action_repeat": action_repeat,
        "observation_mode": observation_mode,
        "server_players": players,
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
    if policy_architecture is None:
        if observation_mode not in ("pixels", "state"):
            raise ValueError(f"unknown BitWorld observation_mode {observation_mode!r}")
        policy_architecture = BitWorldPufferConfig(hidden_size=256)

    total_agents = num_envs * players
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
    actor_loss = trainer_cfg.losses.losses["ppo_actor"]
    critic_loss = trainer_cfg.losses.losses["ppo_critic"]
    assert isinstance(actor_loss, PPOActorConfig)
    assert isinstance(critic_loss, PPOCriticConfig)
    actor_loss.clip_coef = PUFFERLIB_CLIP_COEF
    actor_loss.ent_coef = PUFFERLIB_ENT_COEF
    critic_loss.critic_update = "mse"
    critic_loss.vf_coef = PUFFERLIB_VF_COEF
    critic_loss.vf_clip_coef = PUFFERLIB_VF_CLIP_COEF
    trainer_cfg.optimizer.learning_rate = learning_rate
    trainer_cfg.optimizer.type = "adam"
    trainer_cfg.optimizer.beta1 = PUFFERLIB_ADAM_BETA1
    trainer_cfg.optimizer.beta2 = PUFFERLIB_ADAM_BETA2
    trainer_cfg.optimizer.eps = PUFFERLIB_ADAM_EPS
    trainer_cfg.optimizer.weight_decay = 0.0
    trainer_cfg.advantage.reward_centering.enabled = False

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
    tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled = False
    return tool
