"""Auto-eat variant: splits food into carried food + satiation.

Matches the original territories model where agents carry food (from
harvesting) and automatically eat from it to maintain satiation.
Metabolism drains satiation; auto-eat restores it from carried food.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.food import FoodVariant
from metta.games.territories.variants.metabolism import METABOLISM_PERIOD, MetabolismVariant
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter.filter import isNot
from mettagrid.config.game_value import stat
from mettagrid.config.handler_config import Handler, actorHas, allOf, updateActor, updateTarget
from mettagrid.config.mettagrid_config import (
    MettaGridConfig,
    RenderHudConfig,
    RenderStatusBarConfig,
    ResourceLimitsConfig,
)
from mettagrid.config.mutation.stats_mutation import logActorAgentStat
from mettagrid.config.query import query
from mettagrid.config.reward_config import reward
from mettagrid.config.tag import typeTag

MAX_SATIATION = 100
INITIAL_SATIATION = 100
MAX_FOOD_CARRIED = 150


class AutoEatVariant(CoGameMissionVariant):
    """Add satiation resource. Auto-eat transfers carried food to satiation each tick."""

    name: str = "auto_eat"
    description: str = "Satiation drains from metabolism. Auto-eat restores it from carried food."

    def dependencies(self) -> Deps:
        return Deps(required=[FoodVariant, MetabolismVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.resource_names = list(env.game.resource_names) + ["satiation"]

        for agent in env.game.agents:
            # Satiation: what metabolism drains, what keeps you alive.
            agent.inventory.limits["satiation"] = ResourceLimitsConfig(base=MAX_SATIATION, resources=["satiation"])
            agent.inventory.initial["satiation"] = INITIAL_SATIATION

            # Increase food carrying capacity (separate from satiation).
            agent.inventory.limits["food"] = ResourceLimitsConfig(base=MAX_FOOD_CARRIED, resources=["food"])

            # Auto-eat: each tick, if satiation < max and food >= 1, eat.
            auto_eat_handler = Handler(
                name="auto_eat",
                filters=[actorHas({"food": 1}), isNot(actorHas({"satiation": MAX_SATIATION}))],
                mutations=[updateActor({"food": -1, "satiation": 1})],
            )
            agent.on_tick = allOf([agent.on_tick, auto_eat_handler])

            # Override fed reward to track satiation instead of food.
            track_food_handler = Handler(
                name="track_food",
                filters=[actorHas({"satiation": 1})],
                mutations=[logActorAgentStat("fed_ticks")],
            )
            agent.on_tick = allOf([agent.on_tick, track_food_handler])
            agent.rewards["food"] = reward(
                stat("fed_ticks"),
                weight=1.0 / env.game.max_steps,
            )

        # Override metabolism to drain satiation instead of food.
        max_steps = env.game.max_steps
        env.game.events["metabolism"] = EventConfig(
            name="metabolism",
            target_query=query(typeTag("agent")),
            timesteps=periodic(start=0, period=METABOLISM_PERIOD, end=max_steps),
            mutations=[updateTarget({"satiation": -1})],
        )

        # Render satiation.
        env.game.render.agent_huds["satiation"] = RenderHudConfig(resource="satiation", max=MAX_SATIATION, rank=0)
        env.game.render.object_status["agent"]["satiation"] = RenderStatusBarConfig(
            resource="satiation",
            short_name="SAT",
            max=MAX_SATIATION,
            rank=0,
        )
