"""CogsGuard with an RLeXplore-style RND intrinsic reward bonus."""

from __future__ import annotations

from typing import Optional, Sequence

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum.curriculum import CurriculumConfig
from metta.rl.loss.rnd import RNDLossConfig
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


def train(
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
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
    """CogsGuard training with a latent-space RND exploration bonus."""

    tt = _cg_train(
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=teacher,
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
        "rlexplore_rnd",
        RNDLossConfig(
            embedding_key="core",
            reward_scale=0.05,
            predictor_lr=1e-3,
            target_dim=128,
            hidden_features=[256, 256],
        ),
    )
    for slice_cfg in tt.trajectory_isolation.slices:
        if "ppo_actor" not in slice_cfg.losses and "ppo_critic" not in slice_cfg.losses:
            continue
        if "rlexplore_rnd" not in slice_cfg.losses:
            slice_cfg.losses.append("rlexplore_rnd")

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
