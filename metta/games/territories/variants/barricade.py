"""Barricade variant: destructible walls with HP.

Original: WALL_HP_MAX=8, attacks reduce by 1, destroyed at 0.
Barricades are regular GridObjects with an 'hp' resource. Walking into
one withdraws 1 HP. When HP reaches 0 the barricade is removed from
the grid. The build handler spawns barricades instead of indestructible walls.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.building import BuildingVariant
from mettagrid.config.filter import HandlerTarget, ResourceFilter, TargetLocEmptyFilter, VibeFilter
from mettagrid.config.filter.vibe_filter import actorVibe
from mettagrid.config.handler_config import Handler, withdraw
from mettagrid.config.mettagrid_config import GridObjectConfig, InventoryConfig, MettaGridConfig
from mettagrid.config.mutation import ResourceDeltaMutation, SpawnObjectMutation
from mettagrid.config.render_config import RenderAsset, RenderStatusBarConfig

WALL_HP_MAX = 8


class BarricadeVariant(CoGameMissionVariant):
    """Destructible walls: 8 HP, each use removes 1 HP, destroyed at 0."""

    name: str = "barricade"
    description: str = "Destructible barricade walls with 8 HP. Removed when HP reaches 0."

    def dependencies(self) -> Deps:
        return Deps(required=[BuildingVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        if "wall_hp" not in env.game.resource_names:
            env.game.resource_names = list(env.game.resource_names) + ["wall_hp"]

        env.game.objects["barricade"] = GridObjectConfig(
            name="barricade",
            inventory=InventoryConfig(
                initial={"wall_hp": WALL_HP_MAX},
                default_limit=WALL_HP_MAX,
            ),
            on_use_handlers={
                "hit": Handler(
                    filters=[actorVibe("swords")],
                    mutations=[withdraw({"wall_hp": 1}, remove_when_empty=True)],
                ),
            },
        )

        env.game.render.assets["barricade"] = [
            RenderAsset(asset="generator", resources={"wall_hp": 1}),
            RenderAsset(asset="generator"),
        ]
        env.game.render.object_status["barricade"] = {
            "wall_hp": RenderStatusBarConfig(resource="wall_hp", short_name="HP", max=WALL_HP_MAX, divisions=8, rank=0),
        }

        # Replace the wall build handler with barricade build handler.
        # Find and update the existing build handler in the move chain.
        for i, h in enumerate(env.game.actions.move.handlers):
            if hasattr(h, "name") and h.name == "build_wall":
                env.game.actions.move.handlers[i] = Handler(
                    name="build_wall",
                    filters=[
                        VibeFilter(target=HandlerTarget.ACTOR, vibe="hammer"),
                        ResourceFilter(target=HandlerTarget.ACTOR, resources={"stone": 1}),
                        TargetLocEmptyFilter(),
                    ],
                    mutations=[
                        SpawnObjectMutation(object_type="barricade"),
                        ResourceDeltaMutation(target="actor", deltas={"stone": -1}),
                    ],
                )
                break
