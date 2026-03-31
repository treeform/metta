from __future__ import annotations

from typing import Literal, Optional

from cortex.cells import AGaLiTeCellConfig, AxonCellConfig
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.loss.cognitive_substrate import build_cognitive_substrate_losses
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool
from recipes.external import popgym as external_popgym

PolicyPreset = Literal["auto", "default", "tiny", "cartpole"]


def _is_popgym_env(env_id: str) -> bool:
    return env_id.startswith("popgym-")


def _is_cartpole_env(env_id: str) -> bool:
    return env_id == "CartPole-v1"


def _is_count_recall_env(env_id: str) -> bool:
    return env_id.startswith("popgym-CountRecall")


def _is_position_only_cartpole_env(env_id: str) -> bool:
    return env_id.startswith("popgym-PositionOnlyCartPole")


def _is_noisy_position_only_cartpole_env(env_id: str) -> bool:
    return env_id.startswith("popgym-NoisyPositionOnlyCartPole")


def _is_repeat_previous_env(env_id: str) -> bool:
    return env_id.startswith("popgym-RepeatPrevious")


def _is_repeat_first_env(env_id: str) -> bool:
    return env_id.startswith("popgym-RepeatFirst")


def _resolve_popgym_wrappers(
    env_id: str,
    *,
    antialias: bool,
    previous_action: bool,
    discrete_action: bool,
    count_recall_fix_action_space: bool | None,
    count_recall_error_clamp: float | None,
) -> dict[str, object]:
    if _is_repeat_previous_env(env_id):
        antialias = True
        previous_action = True
    elif _is_position_only_cartpole_env(env_id) or _is_noisy_position_only_cartpole_env(env_id):
        previous_action = True
    elif _is_repeat_first_env(env_id):
        antialias = True

    if _is_count_recall_env(env_id):
        if count_recall_fix_action_space is None:
            count_recall_fix_action_space = True
        if count_recall_error_clamp is None:
            count_recall_error_clamp = 4.0
    elif count_recall_fix_action_space is None:
        count_recall_fix_action_space = False

    if env_id.startswith("popgym-Battleship"):
        previous_action = True
        discrete_action = True
    if env_id.startswith("popgym-MineSweeper"):
        discrete_action = True

    return {
        "env_id": env_id,
        "antialias": antialias,
        "previous_action": previous_action,
        "discrete_action": discrete_action,
        "count_recall_fix_action_space": count_recall_fix_action_space,
        "count_recall_error_clamp": count_recall_error_clamp,
    }


def _default_popgym_policy_config(policy_preset: Literal["default", "tiny"]) -> CognitiveSubstratePolicyConfig:
    if policy_preset == "default":
        return CognitiveSubstratePolicyConfig(
            feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=16, hidden_features=[]),
            pass_state_during_training=True,
            actor_hidden=32,
            critic_hidden=32,
            latent_dim=16,
            predictive_hidden=32,
            predictive_horizon=3,
            action_embed_dim=8,
            phi_dim=16,
            sf_hidden=32,
            substrate_num_layers=2,
            substrate_num_inner_steps=2,
            substrate_periods=[1, 2],
            substrate_split_start_layer=1,
            substrate_cells=[AGaLiTeCellConfig(), AxonCellConfig()],
            substrate_compile=False,
        )
    if policy_preset == "tiny":
        return CognitiveSubstratePolicyConfig(
            feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=8, hidden_features=[]),
            pass_state_during_training=True,
            actor_hidden=16,
            critic_hidden=16,
            latent_dim=8,
            predictive_hidden=16,
            predictive_horizon=3,
            action_embed_dim=4,
            phi_dim=8,
            sf_hidden=16,
            substrate_num_layers=2,
            substrate_num_inner_steps=2,
            substrate_periods=[1, 2],
            substrate_split_start_layer=1,
            substrate_cells=[AGaLiTeCellConfig(), AxonCellConfig()],
            substrate_compile=False,
        )
    raise ValueError(f"Unsupported POPGym CognitiveSubstrate preset: {policy_preset}")


def _default_cartpole_policy_config() -> CognitiveSubstratePolicyConfig:
    return CognitiveSubstratePolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=64, hidden_features=[128]),
        pass_state_during_training=True,
        actor_hidden=128,
        critic_hidden=128,
        latent_dim=64,
        predictive_hidden=128,
        predictive_horizon=3,
        action_embed_dim=64,
        phi_dim=64,
        sf_hidden=128,
        substrate_num_layers=3,
        substrate_num_inner_steps=4,
        substrate_periods=[1, 2, 4],
        substrate_split_start_layer=1,
        substrate_compile=False,
    )


def _default_policy_config(env_id: str, policy_preset: PolicyPreset) -> CognitiveSubstratePolicyConfig:
    if _is_cartpole_env(env_id):
        if policy_preset not in ("auto", "cartpole"):
            raise ValueError("CartPole CognitiveSubstrate recipe only supports policy_preset='auto' or 'cartpole'")
        return _default_cartpole_policy_config()

    if not _is_popgym_env(env_id):
        raise ValueError(f"Unsupported CognitiveSubstrate env_id {env_id!r}")

    if policy_preset == "auto":
        policy_preset = "default"
    if policy_preset not in ("default", "tiny"):
        raise ValueError("POPGym CognitiveSubstrate recipe only supports policy_preset='auto', 'default', or 'tiny'")
    return _default_popgym_policy_config(policy_preset)


def _trainer_config(
    *,
    env_id: str,
    policy_architecture: CognitiveSubstratePolicyConfig,
    predictive_loss_coef: float,
    successor_loss_coef: float,
    successor_td_coef: float,
    successor_reward_coef: float,
) -> TrainerConfig:
    losses = build_cognitive_substrate_losses(
        policy_architecture=policy_architecture,
        predictive_loss_coef=predictive_loss_coef,
        successor_loss_coef=successor_loss_coef,
        successor_td_coef=successor_td_coef,
        successor_reward_coef=successor_reward_coef,
        intrinsic_beta_count=0.01,
        intrinsic_beta_delta=0.001,
        intrinsic_delta_clip=1.0,
        gamma=0.99,
    )
    if _is_popgym_env(env_id):
        trainer_cfg = TrainerConfig(
            total_timesteps=external_popgym.PPO_TOTAL_TIMESTEPS,
            batch_size=external_popgym.PPO_BATCH_SIZE,
            minibatch_size=external_popgym.PPO_MINIBATCH_SIZE,
            bptt_horizon=external_popgym.PPO_BPTT_HORIZON,
            update_epochs=external_popgym.PPO_UPDATE_EPOCHS,
            losses=losses,
        )
        trainer_cfg.optimizer.learning_rate = 0.001
        return trainer_cfg
    if _is_cartpole_env(env_id):
        return TrainerConfig(total_timesteps=1_000_000, losses=losses)
    raise ValueError(f"Unsupported CognitiveSubstrate env_id {env_id!r}")


def train(
    env_id: str = "popgym-VelocityOnlyCartpoleEasy-v0",
    *,
    policy_preset: PolicyPreset = "auto",
    antialias: bool = False,
    previous_action: bool = False,
    discrete_action: bool = False,
    count_recall_fix_action_space: bool | None = None,
    count_recall_error_clamp: float | None = None,
    enable_predictive: bool | None = None,
    enable_successor: bool | None = None,
    enable_intrinsic_reward: bool | None = None,
    enable_sf_coupling: bool | None = None,
    predictive_loss_coef: float = 1.0,
    successor_loss_coef: float = 1.0,
    successor_td_coef: float = 1.0,
    successor_reward_coef: float = 1.0,
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
):
    architecture_updates: dict[str, object] = {}
    if enable_predictive is not None:
        architecture_updates["enable_predictive"] = enable_predictive
    if enable_successor is not None:
        architecture_updates["enable_successor"] = enable_successor
    if enable_intrinsic_reward is not None:
        architecture_updates["enable_intrinsic_reward"] = enable_intrinsic_reward
    if enable_sf_coupling is not None:
        architecture_updates["enable_sf_coupling"] = enable_sf_coupling

    architecture = policy_architecture or _default_policy_config(env_id, policy_preset)
    if not isinstance(architecture, CognitiveSubstratePolicyConfig):
        raise TypeError(
            f"CognitiveSubstrate recipes expect a CognitiveSubstratePolicyConfig, got {type(architecture).__name__}"
        )
    if architecture_updates:
        architecture = architecture.model_copy(update=architecture_updates)
    trainer_cfg = _trainer_config(
        env_id=env_id,
        policy_architecture=architecture,
        predictive_loss_coef=predictive_loss_coef,
        successor_loss_coef=successor_loss_coef,
        successor_td_coef=successor_td_coef,
        successor_reward_coef=successor_reward_coef,
    )

    if _is_popgym_env(env_id):
        env_cfg = ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path="external_envs.popgym.make_popgym_puffer_env",
            kwargs=_resolve_popgym_wrappers(
                env_id,
                antialias=antialias,
                previous_action=previous_action,
                discrete_action=discrete_action,
                count_recall_fix_action_space=count_recall_fix_action_space,
                count_recall_error_clamp=count_recall_error_clamp,
            ),
        )
    elif _is_cartpole_env(env_id):
        env_cfg = ExternalEnvironmentConfig(
            api="gymnasium",
            env_id="CartPole-v1",
            action_names=("left", "right"),
        )
    else:
        raise ValueError(f"Unsupported CognitiveSubstrate env_id {env_id!r}")

    tool = build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=architecture,
        teacher=teacher,
    )
    if "cartpole" in env_id.lower():
        tool.evaluator.num_external_episodes = 8
    return tool


__all__ = ["train"]
