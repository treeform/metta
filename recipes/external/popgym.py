from __future__ import annotations

from typing import Optional

from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.fabric import FabricPolicyConfig
from metta.agent.policies.puffer_lstm import PufferLSTMConfig
from metta.agent.policy import PolicyArchitecture
from metta.perf.popgym_param_match import (
    count_policy_architecture_params,
    find_param_matched_popgym_baseline,
)
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig, ExternalEvaluator, TrainerComponent
from metta.rl.training.teacher import TeacherConfig
from metta.rl.wandb import POLICY_EVALUATOR_EPOCH_METRIC
from recipes.experiment._external_recipe_utils import build_external_train_tool
from recipes.experiment.architectures import get_architecture

PPO_TOTAL_TIMESTEPS = 15_000_000
PPO_FORWARD_PASS_MINIBATCH_TARGET_SIZE = 1280
PPO_BPTT_HORIZON = 64
PPO_MINIBATCH_SIZE = 81_920
PPO_UPDATE_EPOCHS = 2
PPO_BATCH_SIZE = 81_920
POPGYM_END_ONLY_EPOCH_INTERVAL = 1_000_000
FABRIC_MATCHED_SEMANTIC_BASELINE = "fabric_matched_semantic_baseline"


class _PopgymFinalExternalEval(TrainerComponent):
    def __init__(self) -> None:
        super().__init__(epoch_interval=0)
        self._master_only = True

    def on_training_complete(self) -> None:
        evaluator = getattr(self.context, "evaluator", None)
        if not isinstance(evaluator, ExternalEvaluator):
            return

        epoch = int(self.context.epoch)
        latest_payload = evaluator.get_latest_payload()
        if latest_payload is not None and int(latest_payload.get(POLICY_EVALUATOR_EPOCH_METRIC, -1)) == epoch:
            return

        previous_interval = evaluator._config.epoch_interval
        previous_epoch = evaluator._prev_epoch_for_evaluation
        try:
            evaluator._config.epoch_interval = 1
            evaluator._prev_epoch_for_evaluation = None
            evaluator.on_epoch_end(epoch)
        finally:
            evaluator._config.epoch_interval = previous_interval
            evaluator._prev_epoch_for_evaluation = previous_epoch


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
    if policy_architecture is None:
        env_info = inspect_external_env(env_cfg)
        puffer_architecture = PufferLSTMConfig(
            hidden_size=128,
            num_layers=1,
            feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[], output_dim=128),
        )
        puffer_params = count_policy_architecture_params(env_info.policy_env_info, puffer_architecture)
        return find_param_matched_popgym_baseline(
            env_info.policy_env_info,
            target_total_params=puffer_params.total,
            baseline_kind="default_stack",
            num_inner_steps=1,
        ).architecture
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


def _uses_popgym_stack_defaults(policy_architecture: PolicyArchitecture | None) -> bool:
    return policy_architecture is None or not isinstance(policy_architecture, FabricPolicyConfig)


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

    trainer_cfg = TrainerConfig(
        total_timesteps=PPO_TOTAL_TIMESTEPS,
        batch_size=PPO_BATCH_SIZE,
        minibatch_size=PPO_MINIBATCH_SIZE,
        bptt_horizon=PPO_BPTT_HORIZON,
        update_epochs=PPO_UPDATE_EPOCHS,
    )
    trainer_cfg.scale_batches_by_world_size = True
    trainer_cfg.optimizer.learning_rate = 0.001
    if _uses_popgym_stack_defaults(policy_architecture):
        trainer_cfg.optimizer.type = "adam"
        trainer_cfg.optimizer.weight_decay = 0.0
        trainer_cfg.advantage.gamma = 0.995
        trainer_cfg.advantage.reward_centering.enabled = False
    assert policy_architecture is not None
    tool = build_external_train_tool(
        env_cfg=env_cfg,
        trainer_cfg=trainer_cfg,
        evaluator_cfg=EvaluatorConfig(
            epoch_interval=POPGYM_END_ONLY_EPOCH_INTERVAL,
            evaluate_local=True,
            skip_git_check=True,
            num_external_episodes=8,
        ),
        policy_architecture=policy_architecture,
        teacher=teacher,
    )
    if _uses_popgym_stack_defaults(policy_architecture):
        tool.trainer.advantage.gamma = trainer_cfg.advantage.gamma
        tool.trajectory_isolation.slices[0].advantage.gamma = trainer_cfg.advantage.gamma
        tool.trainer.advantage.reward_centering.enabled = trainer_cfg.advantage.reward_centering.enabled
        tool.trajectory_isolation.slices[
            0
        ].advantage.reward_centering.enabled = trainer_cfg.advantage.reward_centering.enabled
    tool.checkpointer.epoch_interval = POPGYM_END_ONLY_EPOCH_INTERVAL
    tool.extra_components.append(_PopgymFinalExternalEval())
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
