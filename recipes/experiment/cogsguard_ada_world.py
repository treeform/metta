from __future__ import annotations

from typing import Sequence

import metta.tools as tools
from metta.rl.loss.ada_world import AdaWorldLossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard as base_cogsguard
from recipes.experiment import cogsguard_predictive

DEFAULT_ADA_WORLD = AdaWorldLossConfig()


def train(
    variants: str | Sequence[str] | None = ("objective_mine",),
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
    num_agents: int = base_cogsguard.DEFAULT_NUM_AGENTS,
    max_steps: int = 1_000,
    teacher: TeacherConfig | dict[str, object] | None = None,
    ada_world: AdaWorldLossConfig | dict[str, object] | None = None,
    **kwargs,
) -> tools.TrainTool:
    if isinstance(ada_world, dict):
        ada_world = AdaWorldLossConfig.model_validate(ada_world)
    return cogsguard_predictive.train(
        mode="ada_world",
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        teacher=teacher,
        ada_world=ada_world,
        **kwargs,
    )


evaluate = base_cogsguard.evaluate
play = base_cogsguard.play
replay = base_cogsguard.replay
