"""Crops variant: adds harvestable crop objects. Anyone can harvest (no gear required)."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.food import FoodVariant
from mettagrid.config.filter.filter import isNot
from mettagrid.config.handler_config import Handler, firstMatch, targetHas, withdraw
from mettagrid.config.mettagrid_config import GridObjectConfig, InventoryConfig, MettaGridConfig
from mettagrid.config.render_config import RenderAsset, RenderStatusBarConfig

INITIAL_CROP_FOOD = 1
MAX_CROP_FOOD = 100
CROP_DENSITY = 0.016


class CropsVariant(CoGameMissionVariant):
    """Add crop objects scattered on the map. Any agent can harvest for food."""

    name: str = "crops"
    description: str = "Crop objects scatter the map. Any agent can harvest for food."

    def dependencies(self) -> Deps:
        return Deps(required=[FoodVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.objects["crop"] = GridObjectConfig(
            name="crop",
            inventory=InventoryConfig(initial={"food": INITIAL_CROP_FOOD}, default_limit=MAX_CROP_FOOD),
            on_use_handler=firstMatch(
                [
                    Handler(
                        name="harvest_last",
                        filters=[isNot(targetHas({"food": 2}))],
                        mutations=[withdraw({"food": 100})],
                    ),
                    Handler(
                        name="harvest",
                        filters=[],
                        mutations=[withdraw({"food": 100})],
                    ),
                ]
            ),
        )

        env.game.render.assets["crop"] = [
            RenderAsset(asset="junction.working", resources={"food": 1}),
            RenderAsset(asset="junction"),
        ]
        env.game.render.object_status["crop"] = {
            "food": RenderStatusBarConfig(resource="food", short_name="F", max=50, divisions=10, rank=0),
        }

        instance = getattr(env.game.map_builder, "instance", None)
        if instance is not None:
            instance.building_coverage = CROP_DENSITY
            instance.building_names = ["crop"]
            instance.building_weights = {"crop": 1.0}
            if instance.hub is not None:
                instance.hub.hub_object = "crop"
                instance.hub.corner_bundle = "custom"
                instance.hub.corner_objects = ["crop", "crop", "crop", "crop"]
                instance.hub.cross_bundle = "custom"
                instance.hub.cross_objects = ["crop", "crop", "crop", "crop"]
