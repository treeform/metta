"""Metabolism variant: agents lose 1 food every 2 ticks.

Original: -5 satiation per tick. We drain 1 per 2 ticks to approximate.
When auto_eat is also active, it overrides this to drain satiation instead.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.food import FoodVariant
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.handler_config import updateTarget
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.config.query import query
from mettagrid.config.tag import typeTag

METABOLISM_PERIOD = 2


class MetabolismVariant(CoGameMissionVariant):
    """Drain 1 food every 2 ticks (metabolism). Auto-eat overrides to drain satiation."""

    name: str = "metabolism"
    description: str = "Drain 1 food every 2 ticks (metabolism)."

    def dependencies(self) -> Deps:
        return Deps(required=[FoodVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        max_steps = env.game.max_steps
        env.game.events["metabolism"] = EventConfig(
            name="metabolism",
            target_query=query(typeTag("agent")),
            timesteps=periodic(start=0, period=METABOLISM_PERIOD, end=max_steps),
            mutations=[updateTarget({"food": -1})],
        )
