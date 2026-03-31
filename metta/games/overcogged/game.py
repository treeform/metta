"""Game configuration for the Overcogged game.

Cooperative cog assembly: agents gather carbon, cook hearts in hubs,
align them, and deliver to a junction for reward.
"""

from __future__ import annotations

from typing import cast

from pydantic import Field

from cogames.core import CoGameMission
from metta.games.games import register
from metta.games.overcogged.map import overcogged_map
from mettagrid.config.action_config import ActionsConfig, MoveActionConfig, NoopActionConfig
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter import (
    actorHas,
    actorHasAnyOf,
    isNot,
    query,
    targetHas,
    targetHasAnyOf,
)
from mettagrid.config.game_value import stat as game_stat
from mettagrid.config.handler_config import Handler
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    GameConfig,
    GridObjectConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.mutation import (
    deposit,
    logActorAgentStat,
    updateActor,
    updateTarget,
    withdraw,
)
from mettagrid.config.obs_config import GlobalObsConfig, ObsConfig
from mettagrid.config.render_config import RenderAsset, RenderConfig, RenderHudConfig, RenderStatusBarConfig
from mettagrid.config.reward_config import reward
from mettagrid.config.tag import typeTag

COOK_TIME = 20

# Carry slot resources (shared limit of 1).
CARRY_RESOURCES = ["carbon", "heart"]

# Element resources (things that go into hubs). Variants may extend this.
ALL_ELEMENTS = ["carbon"]

# Gear slot resources (mutually exclusive, shared limit of 1).
GEAR_RESOURCES = ["miner", "scrambler"]

# Hub tracking resources.
INGREDIENTS_NEEDED = 3

# All resources used in the game.
RESOURCE_NAMES = ["carbon", "miner", "scrambler", "heart", "energy", "missing", "num_items"]


def _carbon_extractor() -> GridObjectConfig:
    """Infinite element dispenser. Gives 1 carbon if agent has miner gear and empty carry."""
    return GridObjectConfig(
        name="carbon_extractor",
        on_use_handlers={
            "pick_up": Handler(
                filters=[
                    actorHas({"miner": 1}),
                    isNot(actorHasAnyOf(CARRY_RESOURCES)),
                ],
                mutations=[updateActor({"carbon": 1, "num_items": 1})],
            ),
        },
    )


def _hub() -> GridObjectConfig:
    """Cooking station. Hub displays missing ingredients as a countdown.

    Hub starts with carbon=INGREDIENTS_NEEDED (displayed), missing=INGREDIENTS_NEEDED
    (for cook logic), and energy=COOK_TIME. Depositing carbon decrements both
    hub carbon and missing. Cook events use missing (ingredient-agnostic).

    FirstMatch handler order:
    1. pickup_heart: agent has scrambler + empty carry + hub has heart
    2. deposit_carbon: agent has carbon + hub still needs carbon
    """
    return GridObjectConfig(
        name="hub",
        inventory=InventoryConfig(
            limits={
                "ingredients": ResourceLimitsConfig(
                    base=INGREDIENTS_NEEDED,
                    max=INGREDIENTS_NEEDED,
                    resources=["carbon"],
                ),
                "progress": ResourceLimitsConfig(
                    base=65535,
                    max=65535,
                    resources=["energy", "missing"],
                ),
                "output": ResourceLimitsConfig(base=1, max=1, resources=["heart"]),
            },
            initial={
                "carbon": INGREDIENTS_NEEDED,
                "missing": INGREDIENTS_NEEDED,
                "energy": COOK_TIME,
            },
        ),
        on_use_handlers={
            "pickup_heart": Handler(
                filters=[
                    actorHas({"scrambler": 1}),
                    isNot(actorHasAnyOf(CARRY_RESOURCES)),
                    targetHas({"heart": 1}),
                ],
                mutations=[
                    updateActor({"heart": 1, "num_items": 1}),
                    updateTarget({"heart": -1}),
                ],
            ),
            "deposit_carbon": Handler(
                filters=[
                    actorHas({"carbon": 1}),
                    targetHas({"carbon": 1}),
                    isNot(targetHas({"heart": 1})),
                ],
                mutations=[
                    updateActor({"carbon": -1, "num_items": -1}),
                    updateTarget({"carbon": -1, "missing": -1}),
                ],
            ),
        },
    )


def _miner_station() -> GridObjectConfig:
    """Gives miner gear (swaps from scrambler). Cannot swap while carrying a heart."""
    return GridObjectConfig(
        name="miner_station",
        on_use_handlers={
            "swap_to_miner": Handler(
                filters=[isNot(actorHas({"miner": 1})), isNot(actorHas({"heart": 1}))],
                mutations=[updateActor({"scrambler": -1, "miner": 1})],
            ),
        },
    )


def _scrambler_station() -> GridObjectConfig:
    """Gives scrambler gear (swaps from miner)."""
    return GridObjectConfig(
        name="scrambler_station",
        on_use_handlers={
            "swap_to_scrambler": Handler(
                filters=[isNot(actorHas({"scrambler": 1}))],
                mutations=[updateActor({"miner": -1, "scrambler": 1})],
            ),
        },
    )


def _chest() -> GridObjectConfig:
    """Item pass-through surface. Deposit/withdraw per carryable resource.

    FirstMatch: deposit if agent has item + chest empty,
    withdraw if agent empty + chest has item.
    """
    # Chests only hold elements (carbon), not hearts.
    element_resources = [r for r in CARRY_RESOURCES if r != "heart"]
    handlers: dict[str, Handler] = {}
    for resource in element_resources:
        handlers[f"deposit_{resource}"] = Handler(
            filters=[
                actorHas({"miner": 1}),
                actorHas({resource: 1}),
                isNot(targetHasAnyOf(element_resources)),
            ],
            mutations=[deposit({resource: 1}), updateActor({"num_items": -1})],
        )
    for resource in element_resources:
        handlers[f"withdraw_{resource}"] = Handler(
            filters=[
                actorHas({"miner": 1}),
                isNot(actorHasAnyOf(CARRY_RESOURCES)),
                targetHas({resource: 1}),
            ],
            mutations=[withdraw({resource: 1}), updateActor({"num_items": 1})],
        )

    return GridObjectConfig(
        name="chest",
        inventory=InventoryConfig(
            limits={
                "items": ResourceLimitsConfig(base=1, max=1, resources=element_resources),
            },
        ),
        on_use_handlers=handlers,
    )


def _junction() -> GridObjectConfig:
    """Delivery point. Agent delivers heart; junction glows for 1 tick then consumes it."""
    return GridObjectConfig(
        name="junction",
        inventory=InventoryConfig(
            limits={
                "served": ResourceLimitsConfig(base=1, max=1, resources=["heart"]),
            },
        ),
        on_use_handlers={
            "serve_heart": Handler(
                filters=[actorHas({"heart": 1}), isNot(targetHas({"heart": 1}))],
                mutations=[
                    updateActor({"heart": -1, "num_items": -1}),
                    updateTarget({"heart": 1}),
                    logActorAgentStat("delivery"),
                ],
            ),
        },
    )


def _game_events() -> dict[str, EventConfig]:
    """Periodic events: cooking ticks/completion and junction heart consumption.

    Cook model: hub starts with carbon=INGREDIENTS_NEEDED, missing=INGREDIENTS_NEEDED,
    energy=COOK_TIME. When missing reaches 0, energy decrements each tick. When
    energy reaches 0, heart is produced and hub resets.
    """
    return {
        "cook_tick": EventConfig(
            name="cook_tick",
            target_query=query(typeTag("hub")),
            timesteps=periodic(start=0, period=1),
            filters=[
                isNot(targetHas({"missing": 1})),
                targetHas({"energy": 1}),
                isNot(targetHas({"heart": 1})),
            ],
            mutations=[updateTarget({"energy": -1})],
            max_targets=None,
        ),
        "cook_complete": EventConfig(
            name="cook_complete",
            target_query=query(typeTag("hub")),
            timesteps=periodic(start=0, period=1),
            filters=[
                isNot(targetHas({"missing": 1})),
                isNot(targetHas({"energy": 1})),
                isNot(targetHas({"heart": 1})),
            ],
            mutations=[
                updateTarget(
                    {
                        "carbon": INGREDIENTS_NEEDED,
                        "missing": INGREDIENTS_NEEDED,
                        "energy": COOK_TIME,
                        "heart": 1,
                    }
                ),
            ],
            max_targets=None,
        ),
        "junction_consume": EventConfig(
            name="junction_consume",
            target_query=query(typeTag("junction")),
            timesteps=periodic(start=0, period=1),
            filters=[targetHas({"heart": 1})],
            mutations=[updateTarget({"heart": -1})],
            max_targets=None,
        ),
    }


def _hub_render_assets() -> list[RenderAsset]:
    """Hub sprites based on carbon countdown and energy (cooking progress).

    carbon counts DOWN from INGREDIENTS_NEEDED. energy counts DOWN from COOK_TIME.
    RenderAsset checks >= for each resource; first match wins.

    Order: heart done > empty (carbon=3) > 1 deposited (carbon=2) > 2 deposited
    (carbon=1) > cooking stages (energy thresholds) > fallback (energy=0, completing).
    """
    return [
        # Heart ready.
        RenderAsset(asset="hub.green.4", resources={"heart": 1}),
        # Still needs ingredients (carbon >= N means fewer deposited).
        RenderAsset(asset="hub", resources={"carbon": INGREDIENTS_NEEDED}),
        RenderAsset(asset="hub.red.1", resources={"carbon": INGREDIENTS_NEEDED - 1}),
        RenderAsset(asset="hub.red.2", resources={"carbon": INGREDIENTS_NEEDED - 2}),
        # Cooking: carbon=0, energy counting down from COOK_TIME.
        RenderAsset(asset="hub.red.3.green.1", resources={"energy": COOK_TIME * 2 // 3}),
        RenderAsset(asset="hub.red.2.green.2", resources={"energy": COOK_TIME // 3}),
        RenderAsset(asset="hub.red.1.green.3", resources={"energy": 1}),
        # Fallback: energy=0, cook_complete about to fire.
        RenderAsset(asset="hub.green.4"),
    ]


def _hub_render_assets_missing() -> list[RenderAsset]:
    """Hub sprites using ingredient-agnostic 'missing' resource.

    Used by recipes variant where multiple ingredient types exist.
    """
    return [
        RenderAsset(asset="hub.green.4", resources={"heart": 1}),
        RenderAsset(asset="hub", resources={"missing": INGREDIENTS_NEEDED}),
        RenderAsset(asset="hub.red.1", resources={"missing": INGREDIENTS_NEEDED - 1}),
        RenderAsset(asset="hub.red.2", resources={"missing": INGREDIENTS_NEEDED - 2}),
        RenderAsset(asset="hub.red.3.green.1", resources={"energy": COOK_TIME * 2 // 3}),
        RenderAsset(asset="hub.red.2.green.2", resources={"energy": COOK_TIME // 3}),
        RenderAsset(asset="hub.red.1.green.3", resources={"energy": 1}),
        RenderAsset(asset="hub.green.4"),
    ]


class OvercoggedGame(CoGameMission):
    max_steps: int = Field(default=400)

    @classmethod
    def create(cls, num_agents: int, max_steps: int) -> OvercoggedGame:
        return cls(
            name="overcogged",
            description="Cooperative cog assembly: gather, cook, align, deliver.",
            map_builder=overcogged_map(num_agents),
            num_cogs=num_agents,
            min_cogs=1,
            max_cogs=num_agents,
            max_steps=max_steps,
        )

    def make_base_env(self) -> MettaGridConfig:
        num_cogs = cast(int, self.num_cogs)
        game = GameConfig(
            map_builder=self.map_builder,
            max_steps=self.max_steps,
            num_agents=num_cogs,
            resource_names=RESOURCE_NAMES,
            obs=ObsConfig(
                global_obs=GlobalObsConfig(
                    local_position=True,
                    last_action_move=True,
                ),
            ),
            actions=ActionsConfig(
                move=MoveActionConfig(),
                noop=NoopActionConfig(),
            ),
            agents=[
                AgentConfig(
                    inventory=InventoryConfig(
                        limits={
                            "carry": ResourceLimitsConfig(
                                base=1,
                                max=1,
                                resources=CARRY_RESOURCES,
                            ),
                            "gear": ResourceLimitsConfig(
                                base=1,
                                max=1,
                                resources=GEAR_RESOURCES,
                            ),
                            "item_count": ResourceLimitsConfig(
                                base=1,
                                max=1,
                                resources=["num_items"],
                            ),
                        },
                        initial={"miner": 1},
                    ),
                    rewards={
                        "deliveries": reward(game_stat("delivery", delta=True), weight=1.0),
                    },
                )
                for _ in range(num_cogs)
            ],
            objects={
                "wall": WallConfig(name="wall"),
                "carbon_extractor": _carbon_extractor(),
                "hub": _hub(),
                "miner_station": _miner_station(),
                "scrambler_station": _scrambler_station(),
                "chest": _chest(),
                "junction": _junction(),
            },
            events=_game_events(),
            render=RenderConfig(
                hud1=RenderHudConfig(resource="num_items", short_name="I", max=1),
                hud2=RenderHudConfig(resource="num_items", short_name="I", max=1),
                assets={
                    "agent": [
                        RenderAsset(asset="aligner", resources={"heart": 1}),
                        RenderAsset(asset="scrambler", resources={"scrambler": 1}),
                        RenderAsset(asset="miner"),
                    ],
                    "hub": _hub_render_assets(),
                    "carbon_extractor": [RenderAsset(asset="carbon_extractor.working")],
                    "miner_station": [RenderAsset(asset="miner")],
                    "scrambler_station": [RenderAsset(asset="scrambler")],
                    "junction": [
                        RenderAsset(asset="junction.working", resources={"heart": 1}),
                        RenderAsset(asset="junction"),
                    ],
                    "chest": [
                        RenderAsset(asset="chest_carbon", resources={"carbon": 1}),
                        RenderAsset(asset="chest"),
                    ],
                },
                agent_huds={
                    "num_items": RenderHudConfig(resource="num_items", short_name="I", max=1, rank=0),
                },
                object_status={
                    "hub": {
                        "energy": RenderStatusBarConfig(
                            resource="energy",
                            short_name="E",
                            max=COOK_TIME,
                            divisions=COOK_TIME,
                            rank=0,
                        ),
                    },
                },
            ),
        )
        return MettaGridConfig(game=game)


register(
    "overcogged",
    OvercoggedGame,
    policy_uri="metta://policy/nlanky",
    policy_packages=[],
)
