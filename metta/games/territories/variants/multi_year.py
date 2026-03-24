"""Multi-year variants: extend episode length to multiple years."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant
from metta.games.territories.variants.seasons import YEAR_LENGTH
from mettagrid.config.mettagrid_config import MettaGridConfig


class MultiYear5Variant(CoGameMissionVariant):
    """Extend episode to 5 years."""

    name: str = "multi_year_5"
    description: str = "5-year episode (5000 steps)."

    def modify_mission(self, mission) -> None:
        mission.max_steps = 5 * YEAR_LENGTH

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.max_steps = 5 * YEAR_LENGTH


class MultiYear10Variant(CoGameMissionVariant):
    """Extend episode to 10 years."""

    name: str = "multi_year_10"
    description: str = "10-year episode (10000 steps)."

    def modify_mission(self, mission) -> None:
        mission.max_steps = 10 * YEAR_LENGTH

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.max_steps = 10 * YEAR_LENGTH
