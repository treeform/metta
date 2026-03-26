"""SurviveGoal — retreat to safety when HP is critical."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cogas_agents.policy.scripted_agent.slanky.goal import Goal
from cogas_agents.policy.scripted_agent.slanky.navigator import _manhattan
from mettagrid.simulator import Action

if TYPE_CHECKING:
    from cogas_agents.policy.scripted_agent.slanky.context import SlankyContext

# Game constants
JUNCTION_AOE_RANGE = 10
HP_SAFETY_MARGIN = (
    20  # Extra buffer for pathfinding overhead (walls add steps beyond manhattan)
)


class SurviveGoal(Goal):
    """Retreat to nearest safe zone when HP is low or too far from safety."""

    name = "Survive"

    def __init__(self, hp_threshold: int = 30, max_safe_distance: int = 999) -> None:
        self._hp_threshold = hp_threshold
        self._max_safe_distance = max_safe_distance

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        # If we're in a safe zone, we're fine
        if _is_in_safe_zone(ctx):
            return True
        # If HP is above threshold, we're fine
        safe_pos = _nearest_safe_zone(ctx)
        if safe_pos is None:
            return ctx.state.hp > 20  # No known safe zone, be conservative
        steps_to_safety = max(
            0, _manhattan(ctx.state.position, safe_pos) - JUNCTION_AOE_RANGE
        )
        # Hard distance cap: force retreat if too far from any safe zone.
        # Prevents death marches — agents die walking 40+ cells to safety.
        if steps_to_safety > self._max_safe_distance:
            return False
        # Extra margin when standing in enemy AoE — we're actively losing HP
        margin = HP_SAFETY_MARGIN + (10 if _is_in_enemy_aoe(ctx) else 0)
        # Hearts are expensive (28 resources each) — flee earlier when carrying them
        # to avoid wasting resources on gear loss. Moderate value to avoid being too cautious.
        margin += ctx.state.heart * 5
        hp_needed = steps_to_safety + margin
        # Apply HP threshold as floor — ensures retreat even when close to safety
        # if HP is critically low (e.g., threshold=40 means retreat at HP<40 minimum).
        hp_needed = max(hp_needed, self._hp_threshold)
        return ctx.state.hp > hp_needed

    def execute(self, ctx: SlankyContext) -> Action:
        safe_pos = _nearest_safe_zone(ctx)
        if safe_pos is None:
            return ctx.navigator.explore(ctx.state.position, ctx.map)
        if ctx.trace:
            ctx.trace.nav_target = safe_pos
        return ctx.navigator.get_action(
            ctx.state.position, safe_pos, ctx.map, reach_adjacent=True
        )


def _is_in_safe_zone(ctx: SlankyContext) -> bool:
    """Check if agent is within AOE of any team-aligned structure."""
    pos = ctx.state.position
    # Check hub
    hub_filter = ctx.team_property_filter()
    for apos, _ in ctx.map.find(type_contains="hub", property_filter=hub_filter):
        if _manhattan(pos, apos) <= JUNCTION_AOE_RANGE:
            return True
    # Check team-aligned junctions
    junctions = ctx.map.find(
        type_contains="junction", property_filter={"alignment": ctx.my_alignment}
    )
    for jpos, _ in junctions:
        if _manhattan(pos, jpos) <= JUNCTION_AOE_RANGE:
            return True
    return False


def _is_in_enemy_aoe(ctx: SlankyContext) -> bool:
    """Check if agent is within AOE of any enemy structure."""
    pos = ctx.state.position
    for jpos, _ in ctx.map.find(
        type_contains="junction", property_filter={"alignment": ctx.enemy_alignment}
    ):
        if _manhattan(pos, jpos) <= JUNCTION_AOE_RANGE:
            return True
    return False


def _nearest_safe_zone(ctx: SlankyContext) -> tuple[int, int] | None:
    """Find nearest team-aligned structure."""
    pos = ctx.state.position
    candidates: list[tuple[int, tuple[int, int]]] = []

    hub_filter = ctx.team_property_filter()
    for apos, _ in ctx.map.find(type_contains="hub", property_filter=hub_filter):
        candidates.append((_manhattan(pos, apos), apos))
    for jpos, _ in ctx.map.find(
        type_contains="junction", property_filter={"alignment": ctx.my_alignment}
    ):
        candidates.append((_manhattan(pos, jpos), jpos))

    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]
