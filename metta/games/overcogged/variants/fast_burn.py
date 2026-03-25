"""Fast burn variant: halve the burn time."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.overcogged.variants.burn import BURN_TIME, BurnVariant
from mettagrid.config.filter import targetHas
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.config.mutation import updateTarget

FAST_BURN_TIME = BURN_TIME // 2


class FastBurnVariant(CoGameMissionVariant):
    """Halve the burn time threshold."""

    name: str = "fast_burn"
    description: str = f"Burn time reduced to {FAST_BURN_TIME} (half of default {BURN_TIME})."

    def dependencies(self) -> Deps:
        return Deps(required=[BurnVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        burn_complete = env.game.events["burn_complete"]
        burn_complete.filters = [targetHas({"laser": FAST_BURN_TIME})]
        burn_complete.mutations = [
            updateTarget({"heart": -1, "laser": -FAST_BURN_TIME, "decoder": 1}),
        ]
