"""Reproduction variant: egg/kid lifecycle with seasonal timing.

Eggs drop in fall, hatch in spring if the agent survives winter with food.
Kids are the ultimate fitness metric -- reproducing requires surviving the
harsh winter with enough food stockpiled.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.food import FoodVariant
from metta.games.territories.variants.seasons import (
    SEASON_LENGTH,
    STARVATION_CHECK_PERIOD,
    YEAR_LENGTH,
)
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter.filter import isNot
from mettagrid.config.game_value import InventoryValue
from mettagrid.config.handler_config import targetHas, updateTarget
from mettagrid.config.mettagrid_config import MettaGridConfig, ResourceLimitsConfig
from mettagrid.config.query import query
from mettagrid.config.render_config import RenderHudConfig, RenderStatusBarConfig
from mettagrid.config.reward_config import reward
from mettagrid.config.tag import typeTag


class ReproductionVariant(CoGameMissionVariant):
    """Seasonal egg lifecycle: fall drop, spring hatch, kid reward."""

    name: str = "reproduction"
    description: str = "Eggs in fall, kids in spring. Surviving winter with food = reproduction."

    def dependencies(self) -> Deps:
        return Deps(required=[FoodVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        for r in ("egg", "kid"):
            if r not in env.game.resource_names:
                env.game.resource_names = list(env.game.resource_names) + [r]

        max_steps = env.game.max_steps
        num_years = max_steps // YEAR_LENGTH
        kid_weight = 1.0 / max(1, num_years)

        for agent in env.game.agents:
            inv = agent.inventory
            inv.limits["egg"] = ResourceLimitsConfig(base=1, resources=["egg"])
            inv.limits["kid"] = ResourceLimitsConfig(base=100, resources=["kid"])
            agent.rewards["kids"] = reward(InventoryValue(item="kid"), weight=kid_weight)

        agent_query = query(typeTag("agent"))

        egg_drop_timesteps = [y * YEAR_LENGTH + SEASON_LENGTH for y in range(num_years)]
        egg_hatch_timesteps = [y * YEAR_LENGTH + 3 * SEASON_LENGTH for y in range(num_years)]

        env.game.events["egg_drop"] = EventConfig(
            name="egg_drop",
            target_query=agent_query,
            timesteps=egg_drop_timesteps,
            mutations=[updateTarget({"egg": 1})],
        )
        env.game.events["egg_hatch"] = EventConfig(
            name="egg_hatch",
            target_query=agent_query,
            timesteps=egg_hatch_timesteps,
            filters=[targetHas({"egg": 1})],
            mutations=[updateTarget({"egg": -1}), updateTarget({"kid": 1})],
        )
        env.game.events["starvation_check"] = EventConfig(
            name="starvation_check",
            target_query=agent_query,
            timesteps=periodic(start=0, period=STARVATION_CHECK_PERIOD, end=max_steps),
            filters=[targetHas({"egg": 1}), isNot(targetHas({"food": 1}))],
            mutations=[updateTarget({"egg": -1})],
        )

        env.game.render.agent_huds["egg"] = RenderHudConfig(resource="egg", max=1, rank=2)
        env.game.render.agent_huds["kid"] = RenderHudConfig(resource="kid", max=5, rank=3)
        env.game.render.object_status["agent"]["egg"] = RenderStatusBarConfig(
            resource="egg",
            short_name="EG",
            max=1,
            divisions=10,
            rank=2,
        )
        env.game.render.object_status["agent"]["kid"] = RenderStatusBarConfig(
            resource="kid",
            short_name="KD",
            max=5,
            divisions=10,
            rank=3,
        )
