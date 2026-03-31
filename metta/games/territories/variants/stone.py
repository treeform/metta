"""Stone variant: adds stone resource and finite stone deposits.

Stone serves dual purpose: weapon power when attacking and armor when defending.
Stone deposits are finite and non-renewable, creating scarcity pressure.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant
from mettagrid.config.handler_config import Handler, targetHas, withdraw
from mettagrid.config.mettagrid_config import (
    GridObjectConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
)
from mettagrid.config.render_config import RenderAsset, RenderHudConfig, RenderStatusBarConfig

# Original: STONE_PER_MINE=600 per deposit, 1 stone per mine action.
STONE_PER_DEPOSIT = 600
STONE_PER_MINE = 1
STONE_CARRY_LIMIT = 10
DEPOSIT_DENSITY = 0.004


class StoneVariant(CoGameMissionVariant):
    """Add stone resource and finite stone deposits. Stone = combat advantage."""

    name: str = "stone"
    description: str = "Stone deposits on map. Mine stone for combat advantage (weapon + armor)."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.resource_names = list(env.game.resource_names) + ["stone"]

        for agent in env.game.agents:
            agent.inventory.limits["stone"] = ResourceLimitsConfig(base=STONE_CARRY_LIMIT, resources=["stone"])

        env.game.objects["stone_deposit"] = GridObjectConfig(
            name="stone_deposit",
            map_name="mine",
            inventory=InventoryConfig(
                initial={"stone": STONE_PER_DEPOSIT},
                default_limit=STONE_PER_DEPOSIT,
            ),
            on_use_handlers={
                "mine": Handler(
                    filters=[targetHas({"stone": 1})],
                    mutations=[withdraw({"stone": STONE_PER_MINE})],
                ),
            },
        )

        env.game.render.assets["stone_deposit"] = [
            RenderAsset(asset="mine", resources={"stone": 1}),
            RenderAsset(asset="mine"),
        ]
        env.game.render.object_status["stone_deposit"] = {
            "stone": RenderStatusBarConfig(
                resource="stone", short_name="S", max=STONE_PER_DEPOSIT, divisions=10, rank=0
            ),
        }
        env.game.render.agent_huds["stone"] = RenderHudConfig(resource="stone", max=STONE_CARRY_LIMIT, rank=1)
        env.game.render.object_status["agent"]["stone"] = RenderStatusBarConfig(
            resource="stone",
            short_name="S",
            max=STONE_CARRY_LIMIT,
            rank=1,
        )

        instance = getattr(env.game.map_builder, "instance", None)
        if instance is not None:
            # Add stone deposits alongside any existing buildings (crops).
            if instance.building_names:
                instance.building_names.append("stone_deposit")
                total = instance.building_coverage + DEPOSIT_DENSITY
                crop_weight = instance.building_coverage / total
                stone_weight = DEPOSIT_DENSITY / total
                instance.building_weights = {n: crop_weight for n in instance.building_names if n != "stone_deposit"}
                instance.building_weights["stone_deposit"] = stone_weight
                instance.building_coverage = total
            else:
                instance.building_coverage = DEPOSIT_DENSITY
                instance.building_names = ["stone_deposit"]
                instance.building_weights = {"stone_deposit": 1.0}
