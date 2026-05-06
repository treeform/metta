from __future__ import annotations

from metta.agent.policies.bitworld import BitWorldPufferConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.external_envs.bitworld import (
    BITWORLD_FACTORY_PATH,
    DEFAULT_BITWORLD_CONFIG_PATH,
    DEFAULT_BITWORLD_REPO_PATH,
    load_bitworld_game_config,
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

DEFAULT_UPDATE_EPOCHS = 1
DEFAULT_NUM_ENVS = 8
DEFAULT_TOTAL_TIMESTEPS = 50_000
DEFAULT_EPISODE_STEPS = 512
DEFAULT_FRAME_STACK = 1
DEFAULT_ACTION_REPEAT = 1
DEFAULT_OBSERVATION_MODE = "sprite_player"
DEFAULT_BPTT_HORIZON = 64
DEFAULT_MINIBATCH_SIZE = 512
DEFAULT_LEARNING_RATE = 0.001
DEFAULT_HIDDEN_SIZE = 256
PUFFERLIB_CLIP_COEF = 0.2
PUFFERLIB_VF_COEF = 2.0
PUFFERLIB_VF_CLIP_COEF = 0.2
PUFFERLIB_ENT_COEF = 0.01
PUFFERLIB_ADAM_BETA1 = 0.95
PUFFERLIB_ADAM_BETA2 = 0.999
PUFFERLIB_ADAM_EPS = 1e-12


def train(
    *,
    bitworld_repo_path: str = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str = DEFAULT_BITWORLD_CONFIG_PATH,
    num_envs: int = DEFAULT_NUM_ENVS,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
    update_epochs: int = DEFAULT_UPDATE_EPOCHS,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
):
    game_config = load_bitworld_game_config(bitworld_repo_path, config_path)

    if isinstance(policy_architecture, str):
        policy_architecture = get_architecture(policy_architecture)
    if policy_architecture is None:
        policy_architecture = BitWorldPufferConfig(hidden_size=DEFAULT_HIDDEN_SIZE)

    env_kwargs = {
        "repo_path": bitworld_repo_path,
        "config_path": config_path,
        "max_episode_steps": DEFAULT_EPISODE_STEPS,
        "frame_stack": DEFAULT_FRAME_STACK,
        "action_repeat": DEFAULT_ACTION_REPEAT,
        "observation_mode": DEFAULT_OBSERVATION_MODE,
    }

    env_cfg = ExternalEnvironmentConfig(
        api="native_puffer",
        factory_path=BITWORLD_FACTORY_PATH,
        kwargs=env_kwargs,
        action_names=BITWORLD_ACTION_NAMES,
    )
    total_agents = num_envs * game_config.min_players
    batch_size = total_agents * DEFAULT_BPTT_HORIZON
    trainer_cfg = TrainerConfig(
        total_timesteps=total_timesteps,
        batch_size=batch_size,
        minibatch_size=aligned_external_minibatch_size(
            batch_size=batch_size,
            requested_minibatch_size=DEFAULT_MINIBATCH_SIZE,
            bptt_horizon=DEFAULT_BPTT_HORIZON,
        ),
        bptt_horizon=DEFAULT_BPTT_HORIZON,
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
    trainer_cfg.optimizer.learning_rate = DEFAULT_LEARNING_RATE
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


def pufferlib_train(
    *,
    bitworld_repo_path: str = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str = DEFAULT_BITWORLD_CONFIG_PATH,
    num_envs: int = DEFAULT_NUM_ENVS,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
    update_epochs: int = DEFAULT_UPDATE_EPOCHS,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: TeacherConfig | None = None,
):
    return train(
        bitworld_repo_path=bitworld_repo_path,
        config_path=config_path,
        num_envs=num_envs,
        total_timesteps=total_timesteps,
        update_epochs=update_epochs,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
