"""Standalone configuration for Fictitious Co-Play (FCP).

Separates FCP concerns (target_policy, pool_sources, feedback_metric)
from CurriculumEnvConfig which drives env-level task selection.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from metta.rl.curriculum.curriculum import Curriculum, CurriculumComponentConfig, CurriculumEnvConfig
from metta.rl.curriculum.pool_source import PoolSource
from metta.rl.curriculum.task_generator import PolicyPoolGenerator


class FictitiousCoplayConfig(CurriculumComponentConfig):
    """Config for fictitious co-play: swaps a frozen policy from a checkpoint pool."""

    target_policy: str = Field(description="Name of the frozen policy asset to swap weights into")
    pool_sources: list[PoolSource] = Field(default_factory=list, description="PoolSource configs for checkpoint URIs")
    task_generator: PolicyPoolGenerator.Config = Field(
        default_factory=PolicyPoolGenerator.Config, description="PolicyPoolGenerator config"
    )

    def get_trainer_components(self) -> list[Any]:
        from metta.rl.curriculum.curriculum_component import PolicyPoolComponent  # noqa: PLC0415

        curriculum_config = CurriculumEnvConfig(task_generator=self.task_generator)
        curriculum = Curriculum(curriculum_config)
        return [
            PolicyPoolComponent(
                curriculum=curriculum,
                feedback_metric=self.feedback_metric,
                target_policy_name=self.target_policy,
                sources=self.pool_sources,
            )
        ]
