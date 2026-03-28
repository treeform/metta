"""CogsGuard with EMA self-distillation regularization."""

from __future__ import annotations

from typing import Optional, Sequence

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum import CurriculumConfig
from metta.rl.loss.self_distillation import SelfDistillationConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_STEPS,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
)
from recipes.experiment.cogsguard import evaluate as _cg_evaluate
from recipes.experiment.cogsguard import play as _cg_play
from recipes.experiment.cogsguard import train as _cg_train

DEFAULT_SELF_DISTILLATION = SelfDistillationConfig(
    ema_decay=0.999,
    action_loss_coef=0.1,
    value_loss_coef=0.05,
    temperature=2.0,
)


def _attach_loss_to_teacher_slices(*, tt: tools.TrainTool, teacher: TeacherConfig | None, loss_name: str) -> None:
    if teacher is not None and teacher.enabled and teacher.mode.endswith(".sliced"):
        target_slice_names = {"ppo", "teacher_led", "student_led"}
    else:
        target_slice_names = {"default"}

    matching_slices = [
        slice_cfg for slice_cfg in tt.trajectory_isolation.slices if slice_cfg.name in target_slice_names
    ]
    if not matching_slices:
        raise ValueError(
            f"Cannot attach {loss_name} to expected slices {sorted(target_slice_names)}. "
            f"Available slices: {[slice_cfg.name for slice_cfg in tt.trajectory_isolation.slices]}"
        )

    for target_slice in matching_slices:
        if loss_name not in target_slice.losses:
            target_slice.losses.append(loss_name)


def train(
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
    self_distillation: SelfDistillationConfig | dict[str, object] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    sweep_mode: bool = True,
) -> tools.TrainTool:
    resolved_teacher = teacher
    resolved_self_distillation = (
        self_distillation
        if isinstance(self_distillation, SelfDistillationConfig)
        else SelfDistillationConfig.model_validate(self_distillation or DEFAULT_SELF_DISTILLATION)
    )
    tt = _cg_train(
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=resolved_teacher,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
        sweep_mode=sweep_mode,
    )
    tt.trainer.losses.add_loss("self_distillation", resolved_self_distillation)
    _attach_loss_to_teacher_slices(tt=tt, teacher=resolved_teacher, loss_name="self_distillation")
    return tt


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
) -> tools.EvaluateTool:
    return _cg_evaluate(policy_uris=policy_uris, variants=variants, layout=layout)


def play(
    policy_uri: Optional[str] = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
) -> tools.PlayTool:
    return _cg_play(policy_uri=policy_uri, variants=variants, layout=layout)
