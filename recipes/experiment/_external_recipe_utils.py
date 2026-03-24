from __future__ import annotations

from typing import Optional

import metta.tools as tools
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from metta.rl.training.batch import calculate_batch_sizes
from metta.rl.training.scheduler import SchedulerConfig
from metta.rl.training.teacher import TeacherConfig, apply_teacher_phase


def validate_teacher_for_external(teacher: TeacherConfig) -> TeacherConfig:
    if not teacher.enabled:
        return teacher
    if teacher.execution == "env_side":
        teacher = teacher.model_copy(update={"execution": "trainer_side"})
    return teacher


def _build_external_training_env_config(*, env_cfg: ExternalEnvironmentConfig) -> TrainingEnvironmentConfig:
    if env_cfg.api == "native_puffer":
        return TrainingEnvironmentConfig(
            source="external",
            curriculum=None,
            external=env_cfg,
            num_workers=1,
            async_factor=1,
            auto_workers=False,
            forward_pass_minibatch_target_size=1280,
        )
    return TrainingEnvironmentConfig(source="external", curriculum=None, external=env_cfg)


def _aligned_external_batch_sizes(
    *,
    env_cfg: ExternalEnvironmentConfig,
    training_env_cfg: TrainingEnvironmentConfig,
    trainer_cfg: TrainerConfig,
) -> tuple[int, int]:
    external_info = inspect_external_env(env_cfg)
    _target_batch_size, _batch_size, num_envs = calculate_batch_sizes(
        forward_pass_minibatch_target_size=training_env_cfg.forward_pass_minibatch_target_size,
        num_agents=external_info.num_agents,
        num_workers=training_env_cfg.num_workers,
        async_factor=training_env_cfg.async_factor,
    )
    batch_size = num_envs * external_info.num_agents * trainer_cfg.bptt_horizon
    minibatch_size = min(trainer_cfg.minibatch_size, batch_size)
    if minibatch_size % trainer_cfg.bptt_horizon != 0:
        minibatch_size = (minibatch_size // trainer_cfg.bptt_horizon) * trainer_cfg.bptt_horizon
    minibatch_size = max(trainer_cfg.bptt_horizon, minibatch_size)
    return batch_size, minibatch_size


def _align_native_external_train_tool(tool: tools.TrainTool) -> tools.TrainTool:
    if tool.training_env.external is None or tool.training_env.external.api != "native_puffer":
        return tool
    batch_size, minibatch_size = _aligned_external_batch_sizes(
        env_cfg=tool.training_env.external,
        training_env_cfg=tool.training_env,
        trainer_cfg=tool.trainer,
    )
    tool.trainer = tool.trainer.model_copy(update={"batch_size": batch_size, "minibatch_size": minibatch_size})
    return tool


def build_external_train_tool(
    *,
    env_cfg: ExternalEnvironmentConfig,
    trainer_cfg: TrainerConfig | None = None,
    evaluator_cfg: EvaluatorConfig | None = None,
    policy_architecture: PolicyArchitecture,
    teacher: Optional[TeacherConfig] = None,
) -> tools.TrainTool:
    trainer_cfg = trainer_cfg or TrainerConfig()
    evaluator_cfg = evaluator_cfg or EvaluatorConfig(
        epoch_interval=10,
        evaluate_local=True,
        skip_git_check=True,
        num_external_episodes=2,
    )
    training_env_cfg = _build_external_training_env_config(env_cfg=env_cfg)
    if env_cfg.api == "native_puffer":
        batch_size, minibatch_size = _aligned_external_batch_sizes(
            env_cfg=env_cfg,
            training_env_cfg=training_env_cfg,
            trainer_cfg=trainer_cfg,
        )
        trainer_cfg = trainer_cfg.model_copy(update={"batch_size": batch_size, "minibatch_size": minibatch_size})
    policy_assets = {"learner0": PolicyAssetConfig(architecture=policy_architecture)}
    tool = tools.TrainTool(
        trainer=trainer_cfg,
        training_env=training_env_cfg,
        evaluator=evaluator_cfg,
        policy_assets=policy_assets,
    )
    tool.stats_reporter.progress_metric = "overview/reward"

    if teacher is not None and teacher.enabled:
        teacher = validate_teacher_for_external(teacher)
        scheduler_run_gates = []
        scheduler_rules = []
        apply_teacher_phase(
            trainer_cfg=trainer_cfg,
            losses=trainer_cfg.losses,
            training_env_cfg=training_env_cfg,
            policy_assets=tool.policy_assets,
            scheduler_rules=scheduler_rules,
            scheduler_run_gates=scheduler_run_gates,
            teacher_cfg=teacher,
            trajectory_isolation=tool.trajectory_isolation,
        )
        tool.scheduler = SchedulerConfig(run_gates=scheduler_run_gates, rules=scheduler_rules)

    return _align_native_external_train_tool(tool)


def tune_external_train_tool(
    tool: tools.TrainTool,
    *,
    forward_pass_minibatch_target_size: int,
    async_factor: int = 1,
    gamma: float = 0.99,
) -> tools.TrainTool:
    tool.training_env.forward_pass_minibatch_target_size = forward_pass_minibatch_target_size
    if tool.training_env.external is not None and tool.training_env.external.api == "native_puffer":
        tool.training_env.async_factor = 1
    else:
        tool.training_env.async_factor = async_factor
    tool.trainer.advantage.gamma = gamma
    tool.trajectory_isolation.slices[0].advantage.gamma = gamma
    return _align_native_external_train_tool(tool)
