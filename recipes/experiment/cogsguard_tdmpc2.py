"""CogsGuard with a TD-MPC2-inspired latent world-model auxiliary loss."""

from __future__ import annotations

from typing import Optional, Sequence

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum import CurriculumConfig
from metta.rl.loss.self_distillation import SelfDistillationConfig
from metta.rl.loss.tdmpc2 import TDMPC2AuxConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_STEPS,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
)
from recipes.experiment.cogsguard import (
    evaluate as _cg_evaluate,
)
from recipes.experiment.cogsguard import (
    play as _cg_play,
)
from recipes.experiment.cogsguard_self_distill import train as _cg_train


def _attach_tdmpc2_aux_loss(tt: tools.TrainTool, teacher: TeacherConfig | None) -> None:
    if teacher is not None and teacher.enabled and teacher.mode.endswith(".sliced"):
        target_slice_names = {"ppo", "teacher_led", "student_led"}
    else:
        target_slice_names = {"default"}

    available_slice_names = [slice_cfg.name for slice_cfg in tt.trajectory_isolation.slices]
    attached = False
    for slice_cfg in tt.trajectory_isolation.slices:
        if slice_cfg.name not in target_slice_names or "ppo_critic" not in slice_cfg.losses:
            continue
        attached = True
        if "tdmpc2_aux" not in slice_cfg.losses:
            slice_cfg.losses.append("tdmpc2_aux")

    if attached:
        return

    raise ValueError(
        f"Cannot attach tdmpc2_aux to expected slices {sorted(target_slice_names)}. "
        f"Available slices: {available_slice_names}"
    )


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
) -> tools.TrainTool:
    tt = _cg_train(
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=teacher,
        self_distillation=self_distillation,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
    )
    tt.trainer.losses.add_loss(
        "tdmpc2_aux",
        TDMPC2AuxConfig(
            rollout_horizon=3,
            hidden_dims=[256, 256],
            learning_rate=3e-4,
            consistency_coef=1.0,
            reward_coef=0.25,
            value_coef=0.25,
            representation_coef=0.05,
        ),
    )
    _attach_tdmpc2_aux_loss(tt, teacher)
    tt.training_env.forward_pass_minibatch_target_size = min(tt.training_env.forward_pass_minibatch_target_size, 512)
    tt.trainer.batch_size = (
        tt.training_env.forward_pass_minibatch_target_size * tt.training_env.async_factor * tt.trainer.bptt_horizon
    )
    return tt


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> tools.EvaluateTool:
    return _cg_evaluate(policy_uris=policy_uris, variants=variants, layout=layout, max_steps=max_steps)


def play(
    policy_uri: Optional[str] = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    seed: int = 42,
) -> tools.PlayTool:
    return _cg_play(
        policy_uri=policy_uri,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        seed=seed,
    )
