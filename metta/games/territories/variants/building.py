"""Building variant: agents in hammer vibe leave walls behind when moving."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.combat import CombatVariant
from metta.games.territories.variants.stone import StoneVariant
from mettagrid.config.action_config import ChangeVibeActionConfig
from mettagrid.config.filter import HandlerTarget, ResourceFilter, TargetLocEmptyFilter, VibeFilter
from mettagrid.config.handler_config import Handler
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.config.mutation import ResourceDeltaMutation, SpawnObjectMutation
from mettagrid.config.vibes import Vibe

BUILD_STONE_COST = 1

BUILDING_VIBES = [
    Vibe("😐", "default", category="emotion"),
    Vibe("⚔️", "swords"),
    Vibe("🔨", "hammer"),
]


class BuildingVariant(CoGameMissionVariant):
    """Agents in hammer vibe leave walls behind when moving. Costs 1 stone."""

    name: str = "building"
    description: str = "Hammer vibe: move to build walls. Costs 1 stone per wall."

    def dependencies(self) -> Deps:
        return Deps(required=[StoneVariant, CombatVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        # Add build handler to move chain: hammer vibe + empty cell → spawn wall + consume stone
        build_handler = Handler(
            name="build_wall",
            filters=[
                VibeFilter(target=HandlerTarget.ACTOR, vibe="hammer"),
                ResourceFilter(target=HandlerTarget.ACTOR, resources={"stone": BUILD_STONE_COST}),
                TargetLocEmptyFilter(),
            ],
            mutations=[
                SpawnObjectMutation(object_type="wall"),
                ResourceDeltaMutation(target="actor", deltas={"stone": -BUILD_STONE_COST}),
            ],
        )
        # Insert before other handlers (priority)
        env.game.actions.move.handlers.insert(0, build_handler)

        # Merge building vibes with any existing vibes from combat variant.
        existing_vibes = {v.name for v in env.game.actions.change_vibe.vibes}
        merged = list(env.game.actions.change_vibe.vibes)
        for v in BUILDING_VIBES:
            if v.name not in existing_vibes:
                merged.append(v)
        env.game.actions.change_vibe = ChangeVibeActionConfig(vibes=merged)
