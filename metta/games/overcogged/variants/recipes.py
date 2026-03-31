"""Recipes variant: adds oxygen, germanium, silicon as alternative ingredients.

Each recipe samples INGREDIENTS_NEEDED elements with replacement, producing
per-element counts. E.g., {carbon: 2, oxygen: 1} means 2 carbon + 1 oxygen.
Depositing an element decrements both 'missing' and that element's count.
Each hub instance gets a unique tag and its own random recipe schedule.
"""

from __future__ import annotations

import random
from collections import Counter

from cogames.core import CoGameMissionVariant
from metta.games.overcogged.game import (
    CARRY_RESOURCES,
    COOK_TIME,
    INGREDIENTS_NEEDED,
    _hub_render_assets_missing,
)
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter import (
    actorHas,
    actorHasAnyOf,
    isNot,
    query,
    targetHas,
    targetHasAnyOf,
)
from mettagrid.config.handler_config import Handler
from mettagrid.config.mettagrid_config import (
    GridObjectConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
)
from mettagrid.config.mutation import (
    deposit,
    updateActor,
    updateTarget,
    withdraw,
)
from mettagrid.config.render_config import RenderAsset, RenderStatusBarConfig

EXTRA_CARRY = ["oxygen", "germanium", "silicon"]
ALL_CARRY = CARRY_RESOURCES + EXTRA_CARRY

# Recipe schedule: pre-generated random sequence of recipes per hub.
NUM_RECIPES = 20
RECIPE_DURATION = 50
RECIPE_RESOURCES = ["recipe_carbon", "recipe_oxygen", "recipe_germanium", "recipe_silicon"]

# Chars used for per-hub object types in the map (digits 0-9).
HUB_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _generate_recipe_schedule(seed: int = 42) -> list[Counter[str]]:
    """Pre-generate recipes. Each recipe = per-element counts.

    Samples INGREDIENTS_NEEDED elements with replacement.
    E.g., [carbon, carbon, oxygen] -> Counter({carbon: 2, oxygen: 1}).
    """
    rng = random.Random(seed)
    all_elements = ["carbon"] + EXTRA_CARRY
    recipes: list[Counter[str]] = []
    for _ in range(NUM_RECIPES):
        ingredients = [rng.choice(all_elements) for _ in range(INGREDIENTS_NEEDED)]
        recipes.append(Counter(ingredients))
    return recipes


def _recipe_counts(recipe: Counter[str]) -> dict[str, int]:
    """Convert a recipe to recipe resource counts (per-element needs)."""
    return {f"recipe_{e}": count for e, count in recipe.items()}


class RecipesVariant(CoGameMissionVariant):
    """Add oxygen, germanium, silicon as alternative ingredients.

    Each hub instance gets a unique tag and its own recipe schedule.
    Recipes define which elements are accepted; hub tracks 'missing' as total.
    """

    name: str = "recipes"
    description: str = "Adds alternative ingredients (oxygen, germanium, silicon) and per-hub random recipe schedules."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        all_elements = ["carbon"] + EXTRA_CARRY
        env.game.resource_names = list(env.game.resource_names) + EXTRA_CARRY + RECIPE_RESOURCES

        # Extend agent carry limits to include new resources.
        for agent in env.game.agents:
            carry = agent.inventory.limits["carry"]
            carry.resources = list(carry.resources) + EXTRA_CARRY

        # -- extractor objects for new ingredients (require miner gear) --
        for element in EXTRA_CARRY:
            env.game.objects[f"{element}_extractor"] = GridObjectConfig(
                name=f"{element}_extractor",
                on_use_handlers={
                    "pick_up": Handler(
                        filters=[actorHas({"miner": 1}), isNot(actorHasAnyOf(ALL_CARRY))],
                        mutations=[updateActor({element: 1, "num_items": 1})],
                    ),
                },
            )

        # -- build shared hub handlers --
        # Deposits check per-element count and missing. Decrements both.
        hub_handlers: dict[str, Handler] = {}
        hub_handlers["pickup_heart"] = Handler(
            filters=[
                actorHas({"scrambler": 1}),
                isNot(actorHasAnyOf(ALL_CARRY)),
                targetHas({"heart": 1}),
            ],
            mutations=[
                updateActor({"heart": 1, "num_items": 1}),
                updateTarget({"heart": -1}),
            ],
        )
        for element in all_elements:
            hub_handlers[f"deposit_{element}"] = Handler(
                filters=[
                    actorHas({element: 1}),
                    targetHas({f"recipe_{element}": 1}),
                    targetHas({"missing": 1}),
                    isNot(targetHas({"heart": 1})),
                ],
                mutations=[
                    updateActor({element: -1, "num_items": -1}),
                    updateTarget({"missing": -1, f"recipe_{element}": -1}),
                ],
            )

        # -- split hubs into per-instance objects with unique tags --
        hub_base = env.game.objects["hub"]
        map_builder = env.game.map_builder

        hub_positions: list[tuple[int, int]] = []
        for r, row in enumerate(map_builder.map_data):
            for c, cell in enumerate(row):
                if cell == "P":
                    hub_positions.append((r, c))
        num_hubs = len(hub_positions)

        schedules = [_generate_recipe_schedule(seed=42 + i) for i in range(num_hubs)]

        hub_tags = [f"hub_{i}" for i in range(num_hubs)]
        env.game.tags = list(env.game.tags) + hub_tags

        # Create per-hub configs. name="hub" for typeTag matching.
        # Hub inventory: no per-ingredient counts, just missing + energy + heart + recipe flags.
        del env.game.objects["hub"]
        for i, (r, c) in enumerate(hub_positions):
            hub_char = HUB_CHARS[i]
            map_builder.map_data[r][c] = hub_char
            map_builder.char_to_map_name[hub_char] = f"hub_{i}"

            first_recipe = schedules[i][0]
            hub_i = hub_base.model_copy(deep=True)
            hub_i.name = "hub"
            hub_i.map_name = f"hub_{i}"
            hub_i.tags = [hub_tags[i]]
            hub_i.on_use_handlers = hub_handlers
            # Remove per-ingredient limits; hub tracks missing + per-element recipe counts.
            hub_i.inventory.limits.pop("ingredients", None)
            hub_i.inventory.limits["recipes"] = ResourceLimitsConfig(
                base=INGREDIENTS_NEEDED * len(RECIPE_RESOURCES),
                max=INGREDIENTS_NEEDED * len(RECIPE_RESOURCES),
                resources=RECIPE_RESOURCES,
            )
            hub_i.inventory.initial.pop("carbon", None)
            hub_i.inventory.initial.update(_recipe_counts(first_recipe))

            env.game.objects[f"hub_{i}"] = hub_i

        # -- replace cook_complete with per-hub, per-recipe-step versions --
        # cook_tick stays unchanged (shared, uses typeTag("hub")).
        # Each hub gets one cook_complete event per recipe step that restores
        # that step's specific element counts along with missing/energy/heart.
        del env.game.events["cook_complete"]
        for hub_idx in range(num_hubs):
            schedule = schedules[hub_idx]
            for step in range(len(schedule)):
                recipe = schedule[step]
                start_t = step * RECIPE_DURATION
                end_t = (step + 1) * RECIPE_DURATION if step + 1 < len(schedule) else None
                timesteps = periodic(start=0, period=1)
                if end_t is not None:
                    timesteps = [t for t in range(start_t, end_t)]
                else:
                    timesteps = periodic(start=start_t, period=1)

                env.game.events[f"cook_complete_hub{hub_idx}_r{step}"] = EventConfig(
                    name=f"cook_complete_hub{hub_idx}_r{step}",
                    target_query=query(hub_tags[hub_idx]),
                    timesteps=timesteps,
                    filters=[
                        isNot(targetHas({"missing": 1})),
                        isNot(targetHas({"energy": 1})),
                        isNot(targetHas({"heart": 1})),
                    ],
                    mutations=[
                        updateTarget(
                            {
                                "missing": INGREDIENTS_NEEDED,
                                "energy": COOK_TIME,
                                "heart": 1,
                                **_recipe_counts(recipe),
                            }
                        ),
                    ],
                    max_targets=None,
                )

        # -- per-hub recipe rotation events (target by unique hub tag) --
        # Clear all recipe counts (subtract max possible), reset missing/energy,
        # then set new recipe counts. This handles partially-consumed recipes.
        for hub_idx in range(num_hubs):
            schedule = schedules[hub_idx]
            for step in range(1, len(schedule)):
                prev_recipe = schedule[step - 1]
                next_recipe = schedule[step]
                if prev_recipe == next_recipe:
                    continue

                # First mutation: clear everything to 0.
                clear = {
                    "missing": -INGREDIENTS_NEEDED,
                    "energy": -65535,
                    **{r: -INGREDIENTS_NEEDED for r in RECIPE_RESOURCES},
                }
                # Second mutation: set new recipe counts + missing + energy.
                restore = {
                    "missing": INGREDIENTS_NEEDED,
                    "energy": COOK_TIME,
                    **_recipe_counts(next_recipe),
                }

                env.game.events[f"recipe_hub{hub_idx}_step{step}"] = EventConfig(
                    name=f"recipe_hub{hub_idx}_step{step}",
                    target_query=query(hub_tags[hub_idx]),
                    timesteps=[step * RECIPE_DURATION],
                    mutations=[
                        updateTarget(clear),
                        updateTarget(restore),
                    ],
                    max_targets=None,
                )

        # -- hub render: use missing-based display --
        env.game.render.assets["hub"] = _hub_render_assets_missing()
        env.game.render.object_status["hub"] = {
            "energy": RenderStatusBarConfig(
                resource="energy",
                short_name="E",
                max=COOK_TIME,
                divisions=COOK_TIME,
                rank=0,
            ),
        }

        # -- chest: add deposit/withdraw for new element resources --
        chest = env.game.objects["chest"]
        chest.inventory.limits["items"].resources = all_elements
        for resource in EXTRA_CARRY:
            chest.on_use_handlers[f"deposit_{resource}"] = Handler(
                filters=[
                    actorHas({"miner": 1}),
                    actorHas({resource: 1}),
                    isNot(targetHasAnyOf(all_elements)),
                ],
                mutations=[deposit({resource: 1}), updateActor({"num_items": -1})],
            )
        for resource in EXTRA_CARRY:
            chest.on_use_handlers[f"withdraw_{resource}"] = Handler(
                filters=[
                    actorHas({"miner": 1}),
                    isNot(actorHasAnyOf(ALL_CARRY)),
                    targetHas({resource: 1}),
                ],
                mutations=[withdraw({resource: 1}), updateActor({"num_items": 1})],
            )

        # -- render: new extractors --
        env.game.render.assets["oxygen_extractor"] = [
            RenderAsset(asset="oxygen_extractor.working"),
        ]
        env.game.render.assets["germanium_extractor"] = [
            RenderAsset(asset="germanium_extractor.working"),
        ]
        env.game.render.assets["silicon_extractor"] = [
            RenderAsset(asset="silicon_extractor.working"),
        ]

        # -- render: chest shows content type --
        env.game.render.assets["chest"] = [
            RenderAsset(asset="chest_carbon", resources={"carbon": 1}),
            RenderAsset(asset="chest_oxygen", resources={"oxygen": 1}),
            RenderAsset(asset="chest_germanium", resources={"germanium": 1}),
            RenderAsset(asset="chest_silicon", resources={"silicon": 1}),
            RenderAsset(asset="chest"),
        ]

        # -- map: add extractor char mappings and place some --
        map_builder.char_to_map_name["O"] = "oxygen_extractor"
        map_builder.char_to_map_name["G"] = "germanium_extractor"
        map_builder.char_to_map_name["L"] = "silicon_extractor"
        extractor_chars = ["O", "G", "L"]
        extractor_idx = 0
        for r, row in enumerate(map_builder.map_data):
            for c, cell in enumerate(row):
                if cell == "I" and extractor_idx < len(extractor_chars):
                    map_builder.map_data[r][c] = extractor_chars[extractor_idx]
                    extractor_idx += 1
