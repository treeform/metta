"""Storage variant: agents plant food caches by moving in package vibe.

Original: PACKAGE_FOOD drops food on current tile, PICKUP retrieves.
We use the build system: package vibe + move = place a cache object.
Walking into an existing cache in package vibe deposits food;
any other vibe withdraws food.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.building import BuildingVariant
from mettagrid.config.action_config import ChangeVibeActionConfig
from mettagrid.config.filter import HandlerTarget, TargetLocEmptyFilter, VibeFilter
from mettagrid.config.filter.filter import isNot
from mettagrid.config.filter.vibe_filter import actorVibe
from mettagrid.config.handler_config import Handler, actorHas, deposit, firstMatch, targetHas, withdraw
from mettagrid.config.mettagrid_config import GridObjectConfig, InventoryConfig, MettaGridConfig
from mettagrid.config.mutation import SpawnObjectMutation
from mettagrid.config.render_config import RenderAsset, RenderStatusBarConfig
from mettagrid.config.vibes import Vibe

MAX_CACHE_FOOD = 150
DEPOSIT_AMOUNT = 10
WITHDRAW_AMOUNT = 10


class StorageVariant(CoGameMissionVariant):
    """Plant food caches with package vibe. Walk into cache to deposit/withdraw."""

    name: str = "storage"
    description: str = "Package vibe + move = plant cache. Walk into cache to deposit/withdraw."

    def dependencies(self) -> Deps:
        return Deps(required=[BuildingVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.objects["cache"] = GridObjectConfig(
            name="cache",
            inventory=InventoryConfig(
                initial={"food": 0},
                default_limit=MAX_CACHE_FOOD,
            ),
            on_use_handler=firstMatch(
                [
                    # Package vibe = deposit food.
                    Handler(
                        name="deposit",
                        filters=[actorVibe("package"), actorHas({"food": DEPOSIT_AMOUNT})],
                        mutations=[deposit({"food": DEPOSIT_AMOUNT})],
                    ),
                    # Any other vibe = withdraw food.
                    Handler(
                        name="withdraw",
                        filters=[isNot(actorVibe("package")), targetHas({"food": 1})],
                        mutations=[withdraw({"food": WITHDRAW_AMOUNT})],
                    ),
                ]
            ),
        )

        env.game.render.assets["cache"] = [
            RenderAsset(asset="chest", resources={"food": 1}),
            RenderAsset(asset="chest"),
        ]
        env.game.render.object_status["cache"] = {
            "food": RenderStatusBarConfig(resource="food", short_name="F", max=MAX_CACHE_FOOD, divisions=10, rank=0),
        }

        # Add cache-spawn handler to move chain: package vibe + empty cell → spawn cache
        cache_handler = Handler(
            name="build_cache",
            filters=[
                VibeFilter(target=HandlerTarget.ACTOR, vibe="package"),
                TargetLocEmptyFilter(),
            ],
            mutations=[SpawnObjectMutation(object_type="cache")],
        )
        env.game.actions.move.handlers.insert(0, cache_handler)

        # Add package vibe to change_vibe if not already present.
        existing_vibes = {v.name for v in env.game.actions.change_vibe.vibes}
        if "package" not in existing_vibes:
            merged = list(env.game.actions.change_vibe.vibes) + [Vibe("📦", "package")]
            env.game.actions.change_vibe = ChangeVibeActionConfig(vibes=merged)
