from __future__ import annotations

from typing import Sequence

from pydantic import Field

from metta.games.overcooked.variants import OVERCOOKED_INTERFACE_VARIANTS, overcooked_mechanics
from metta.rl.curriculum.curriculum import CurriculumAlgorithmConfig, CurriculumConfig
from metta.rl.curriculum.task_generator import _auto_bind_config
from metta.rl.curriculum.tree_curriculum import (
    MechanicsTreeDefinition,
    TreeNode,
    TreeTaskGenerator,
    build_tree_nodes,
    make_tree_curriculum_from_definition,
)

_OVERCOOKED_MECHANICS = tuple(overcooked_mechanics())

OVERCOOKED_MECHANICS_TREE = MechanicsTreeDefinition(
    game="overcooked",
    mechanics=_OVERCOOKED_MECHANICS,
    interface_variants=OVERCOOKED_INTERFACE_VARIANTS,
    max_steps=300,
)

OvercookedTreeNode = TreeNode


def build_overcooked_tree_nodes(
    mechanics: Sequence[str] | None = None,
    *,
    max_combination_size: int | None = None,
) -> list[OvercookedTreeNode]:
    selected_mechanics = mechanics if mechanics is not None else OVERCOOKED_MECHANICS_TREE.mechanics
    return build_tree_nodes(
        game=OVERCOOKED_MECHANICS_TREE.game,
        mechanics=selected_mechanics,
        max_combination_size=max_combination_size,
    )


class OvercookedTreeTaskGenerator(TreeTaskGenerator):
    class Config(TreeTaskGenerator.Config):
        game: str = "overcooked"
        mechanics: list[str] = Field(default_factory=lambda: list(_OVERCOOKED_MECHANICS))
        max_steps: int = Field(default=300, ge=1)
        interface_variants: list[str] | None = Field(default_factory=lambda: list(OVERCOOKED_INTERFACE_VARIANTS))


_auto_bind_config(OvercookedTreeTaskGenerator)


def make_overcooked_tree_curriculum(
    *,
    num_agents: int = 8,
    max_steps: int = 300,
    mechanics: Sequence[str] | None = None,
    max_combination_size: int | None = None,
    max_task_id: int = 1_000_000,
    num_active_tasks: int = 64,
    algorithm_config: CurriculumAlgorithmConfig | None = None,
) -> CurriculumConfig:
    return make_tree_curriculum_from_definition(
        OVERCOOKED_MECHANICS_TREE,
        num_agents=num_agents,
        max_steps=max_steps,
        mechanics=mechanics,
        max_combination_size=max_combination_size,
        max_task_id=max_task_id,
        num_active_tasks=num_active_tasks,
        algorithm_config=algorithm_config,
        task_generator_config_cls=OvercookedTreeTaskGenerator.Config,
    )
