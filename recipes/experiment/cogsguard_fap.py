from __future__ import annotations

from typing import Sequence

import metta.tools as tools
from metta.rl.loss.future_attribute_prediction import FutureAttributePredictionLossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard as base_cogsguard
from recipes.experiment import cogsguard_predictive

DEFAULT_FAP = FutureAttributePredictionLossConfig()


def train(
    variants: str | Sequence[str] | None = ("objective_mine",),
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
    num_agents: int = base_cogsguard.DEFAULT_NUM_AGENTS,
    max_steps: int = 1_000,
    teacher: TeacherConfig | dict[str, object] | None = None,
    fap: FutureAttributePredictionLossConfig | dict[str, object] | None = None,
    **kwargs,
) -> tools.TrainTool:
    if isinstance(fap, dict):
        fap = FutureAttributePredictionLossConfig.model_validate(fap)
    return cogsguard_predictive.train(
        mode="fap",
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        teacher=teacher,
        fap=fap,
        **kwargs,
    )


evaluate = base_cogsguard.evaluate
play = base_cogsguard.play
replay = base_cogsguard.replay
