"""Cogsguard training with a learning-progress curriculum.

Equivalent to the cogsguard recipe but using LearningProgressConfig
instead of DiscreteRandom for task selection.
"""

from __future__ import annotations

from typing import Optional, Sequence

import metta.rl.curriculum as cc
import metta.tools as tools
import recipes.experiment.cogsguard as cg
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.rl.curriculum.curriculum import CurriculumConfig
from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig
from mettagrid.config.mettagrid_config import MettaGridConfig


def make_curriculum(
    env: Optional[MettaGridConfig] = None,
    variants: str | Sequence[str] | None = None,
    layout: cg._CogsGuardLayout = cg.DEFAULT_LAYOUT,
    num_agents: int = cg.DEFAULT_NUM_AGENTS,
    max_steps: int = cg.DEFAULT_MAX_STEPS,
    include_eval_missions: bool = cg.DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = cg.DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
) -> CurriculumConfig:
    return cg.make_curriculum(
        env=env,
        algorithm_config=LearningProgressConfig.default(),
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


def train(
    curriculum: Optional[CurriculumConfig] = None,
    variants: str | Sequence[str] | None = None,
    layout: cg._CogsGuardLayout = cg.DEFAULT_LAYOUT,
    num_agents: int = cg.DEFAULT_NUM_AGENTS,
    max_steps: int = cg.DEFAULT_MAX_STEPS,
    include_eval_missions: bool = cg.DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = cg.DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
) -> tools.TrainTool:
    curriculum = curriculum or make_curriculum(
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
    return cg.train(curriculum=curriculum, variants=variants, layout=layout, num_agents=num_agents, max_steps=max_steps)


def evaluate(policy_uris: list[str] | str) -> tools.EvaluateTool:
    if isinstance(policy_uris, str):
        policy_uris = [policy_uris]
    return tools.EvaluateTool(simulations=cg.simulations(), policy_uris=policy_uris)
