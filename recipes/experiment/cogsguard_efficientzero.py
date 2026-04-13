from __future__ import annotations

from typing import Any, Sequence

import metta.tools as tools
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard as base_cogsguard
from recipes.experiment import cogsguard_future_latent

DEFAULT_EFFICIENTZERO_CONSISTENCY_COEF = 0.1
DEFAULT_EFFICIENTZERO_CONSISTENCY_DECAY = 0.9
DEFAULT_EFFICIENTZERO_CONSISTENCY_HORIZON = 4
DEFAULT_EFFICIENTZERO_CONSISTENCY_HIDDEN = 128


def train(
    variants: str | Sequence[str] | None = ("objective_mine",),
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
    num_agents: int = base_cogsguard.DEFAULT_NUM_AGENTS,
    max_steps: int = 1_000,
    teacher: TeacherConfig | dict[str, object] | None = None,
    efficientzero_consistency_coef: float = DEFAULT_EFFICIENTZERO_CONSISTENCY_COEF,
    efficientzero_consistency_decay: float = DEFAULT_EFFICIENTZERO_CONSISTENCY_DECAY,
    efficientzero_consistency_horizon: int = DEFAULT_EFFICIENTZERO_CONSISTENCY_HORIZON,
    efficientzero_consistency_hidden: int = DEFAULT_EFFICIENTZERO_CONSISTENCY_HIDDEN,
    **kwargs: Any,
) -> tools.TrainTool:
    return cogsguard_future_latent.train(
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        teacher=teacher,
        future_latent_coef=efficientzero_consistency_coef,
        future_latent_decay=efficientzero_consistency_decay,
        future_latent_horizon=efficientzero_consistency_horizon,
        future_latent_hidden=efficientzero_consistency_hidden,
        **kwargs,
    )


evaluate = base_cogsguard.evaluate
play = base_cogsguard.play
replay = base_cogsguard.replay
