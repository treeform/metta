from __future__ import annotations

from typing import Optional

import metta.tools as tools
from metta.agent.policy import PolicyArchitecture
from metta.rl.external import ExternalEnvironmentConfig
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from metta.rl.training.scheduler import SchedulerConfig
from metta.rl.training.teacher import TeacherConfig, apply_teacher_phase


def validate_teacher_for_external(teacher: TeacherConfig) -> TeacherConfig:
    if not teacher.enabled:
        return teacher
    if teacher.execution == "env_side":
        teacher = teacher.model_copy(update={"execution": "trainer_side"})
    return teacher


def _build_external_training_env_config(*, env_cfg: ExternalEnvironmentConfig) -> TrainingEnvironmentConfig:
    return TrainingEnvironmentConfig(source="external", external=env_cfg)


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

    return tool
