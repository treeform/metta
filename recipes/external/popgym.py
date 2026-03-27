from __future__ import annotations

from typing import Optional

from cortex.cells import sLSTMCellConfig
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.fabric import FabricPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.perf.popgym_param_match import (
    count_policy_architecture_params,
    find_param_matched_popgym_baseline,
)
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment._external_recipe_utils import build_external_train_tool
from recipes.experiment.architectures import get_architecture

PPO_TOTAL_TIMESTEPS = 15_000_000
PPO_FORWARD_PASS_MINIBATCH_TARGET_SIZE = 1280
PPO_BPTT_HORIZON = 64
PPO_MINIBATCH_SIZE = 81_920
PPO_UPDATE_EPOCHS = 2
PPO_BATCH_SIZE = 81_920
FABRIC_MATCHED_SEMANTIC_BASELINE = "fabric_matched_semantic_baseline"


def _is_count_recall_env(env_id: str) -> bool:
    return env_id.startswith("popgym-CountRecall")


def _is_cartpole_env(env_id: str) -> bool:
    return "cartpole" in env_id.lower()


def _is_position_only_cartpole_env(env_id: str) -> bool:
    return env_id.startswith("popgym-PositionOnlyCartPole")


def _is_noisy_position_only_cartpole_env(env_id: str) -> bool:
    return env_id.startswith("popgym-NoisyPositionOnlyCartPole")


def _is_repeat_previous_env(env_id: str) -> bool:
    return env_id.startswith("popgym-RepeatPrevious")


def _is_repeat_first_env(env_id: str) -> bool:
    return env_id.startswith("popgym-RepeatFirst")


def _resolve_policy_architecture(
    policy_architecture: PolicyArchitecture | str | None,
    *,
    env_cfg: ExternalEnvironmentConfig,
) -> PolicyArchitecture | None:
    if not isinstance(policy_architecture, str):
        return policy_architecture
    if policy_architecture != FABRIC_MATCHED_SEMANTIC_BASELINE:
        return get_architecture(policy_architecture)

    env_info = inspect_external_env(env_cfg)
    fabric_architecture = FabricPolicyConfig()
    fabric_params = count_policy_architecture_params(env_info.policy_env_info, fabric_architecture)
    return find_param_matched_popgym_baseline(
        env_info.policy_env_info,
        target_total_params=fabric_params.total,
        baseline_kind="semantic_multiscale",
        num_inner_steps=int(fabric_architecture.fabric.default_k),
    ).architecture


def train(
    env_id: str = "popgym-VelocityOnlyCartpoleEasy-v0",
    *,
    antialias: bool = False,
    previous_action: bool = False,
    discrete_action: bool = False,
    count_recall_fix_action_space: bool | None = None,
    count_recall_error_clamp: float | None = None,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
):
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

    trainer_cfg = TrainerConfig(
        total_timesteps=PPO_TOTAL_TIMESTEPS,
        batch_size=PPO_BATCH_SIZE,
        minibatch_size=PPO_MINIBATCH_SIZE,
        bptt_horizon=PPO_BPTT_HORIZON,
        update_epochs=PPO_UPDATE_EPOCHS,
    )
    trainer_cfg.optimizer.learning_rate = 0.001
    env_cfg = ExternalEnvironmentConfig(
        api="native_puffer",
        factory_path="external_envs.popgym.make_popgym_puffer_env",
        kwargs={
            "env_id": env_id,
            "antialias": antialias,
            "previous_action": previous_action,
            "discrete_action": discrete_action,
            "count_recall_fix_action_space": count_recall_fix_action_space,
            "count_recall_error_clamp": count_recall_error_clamp,
        },
    )
    policy_architecture = _resolve_policy_architecture(policy_architecture, env_cfg=env_cfg)
    policy_architecture = policy_architecture or DefaultPolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[], output_dim=8),
        actor_hidden=8,
        critic_hidden=16,
        cortex_num_layers=1,
        cortex_cells=[sLSTMCellConfig()],
        pass_state_during_training=True,
    )
    tool = build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
    if _is_cartpole_env(env_id):
        tool.evaluator.num_external_episodes = 8
        return tool
    return tool


def count_recall(
    difficulty: str = "Easy",
    count_recall_fix_action_space: bool | None = None,
    count_recall_error_clamp: float | None = None,
    policy_architecture: PolicyArchitecture | str | None = None,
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
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
):
    return train(
        env_id=f"popgym-Battleship{difficulty}-v0",
        previous_action=True,
        discrete_action=True,
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
