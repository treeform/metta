from __future__ import annotations

from pydantic import Field

from cogames.games.overcogged.variants import OVERCOOKED_INTERFACE_VARIANTS, OVERCOOKED_MECHANICS
from metta.rl.curriculum.task_generator import _auto_bind_config
from metta.rl.curriculum.tree_curriculum import (
    TreeTaskGenerator,
)


class OvercookedTreeTaskGenerator(TreeTaskGenerator):
    class Config(TreeTaskGenerator.Config):
        game: str = "overcogged"
        mechanics: list[str] = Field(default_factory=lambda: list(OVERCOOKED_MECHANICS))
        max_steps: int = Field(default=300, ge=1)
        interface_variants: list[str] | None = Field(default_factory=lambda: list(OVERCOOKED_INTERFACE_VARIANTS))


_auto_bind_config(OvercookedTreeTaskGenerator)
