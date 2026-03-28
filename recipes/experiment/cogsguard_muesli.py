"""CogsGuard with a Muesli auxiliary loss."""

from __future__ import annotations

from typing import Any, Optional, Sequence

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policy import PolicyArchitecture
from metta.rl.loss.muesli import MuesliConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_predictive
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_STEPS,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
)

DEFAULT_MUESLI = MuesliConfig(
    use_retrace=True,
    prior_forward_minibatch_size=4096,
)


def train(
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
    muesli: MuesliConfig | dict[str, object] | None = None,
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
    **kwargs: Any,
) -> tools.TrainTool:
    resolved_muesli = DEFAULT_MUESLI if muesli is None else MuesliConfig.model_validate(muesli)
    return cogsguard_predictive.train(
        mode="muesli",
        policy_architecture=policy_architecture,
        teacher=teacher,
        muesli=resolved_muesli,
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
        **kwargs,
    )


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
) -> tools.EvaluateTool:
    return cogsguard_predictive.evaluate(policy_uris=policy_uris, variants=variants, layout=layout)


def play(
    policy_uri: str | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
) -> tools.PlayTool:
    return cogsguard_predictive.play(policy_uri=policy_uri, variants=variants, layout=layout)
