from __future__ import annotations

from typing import Sequence

from pydantic import Field

from metta.games.diplomacy.variants import DIPLOMACY_INTERFACE_VARIANTS, diplomacy_mechanics
from metta.rl.curriculum.curriculum import CurriculumAlgorithmConfig, CurriculumConfig
from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig
from metta.rl.curriculum.tree_curriculum import (
    TreeNode,
    TreeTaskGenerator,
    build_tree_nodes,
    make_tree_curriculum,
)

_DIPLOMACY_MECHANICS = tuple(diplomacy_mechanics())

DiplomacyTreeNode = TreeNode


def build_diplomacy_tree_nodes(
    mechanics: Sequence[str] | None = None,
    *,
    max_combination_size: int | None = None,
) -> list[DiplomacyTreeNode]:
    selected_mechanics = mechanics if mechanics is not None else _DIPLOMACY_MECHANICS
    return build_tree_nodes(
        game="diplomacy",
        mechanics=selected_mechanics,
        max_combination_size=max_combination_size,
    )


class DiplomacyTreeTaskGenerator(TreeTaskGenerator):
    class Config(TreeTaskGenerator.Config):
        game: str = "diplomacy"
        num_agents: int = Field(default=24, ge=1)
        mechanics: list[str] = Field(default_factory=lambda: list(_DIPLOMACY_MECHANICS))
        max_steps: int = Field(default=400, ge=1)
        interface_variants: list[str] | None = Field(default_factory=lambda: list(DIPLOMACY_INTERFACE_VARIANTS))


def make_diplomacy_tree_curriculum(
    *,
    num_agents: int | None = None,
    max_steps: int | None = None,
    mechanics: Sequence[str] | None = None,
    max_combination_size: int | None = None,
    max_task_id: int = 1_000_000,
    num_active_tasks: int = 64,
    algorithm_config: CurriculumAlgorithmConfig | None = None,
) -> CurriculumConfig:
    defaults = DiplomacyTreeTaskGenerator.Config()
    return make_tree_curriculum(
        game="diplomacy",
        mechanics=mechanics if mechanics is not None else _DIPLOMACY_MECHANICS,
        num_agents=defaults.num_agents if num_agents is None else num_agents,
        max_steps=defaults.max_steps if max_steps is None else max_steps,
        interface_variants=DIPLOMACY_INTERFACE_VARIANTS,
        max_combination_size=max_combination_size,
        max_task_id=max_task_id,
        num_active_tasks=num_active_tasks,
        algorithm_config=algorithm_config or LearningProgressConfig.default(),
        task_generator_config_cls=DiplomacyTreeTaskGenerator.Config,
    )
