"""Seasons variant: seasonal food drops that replenish crop objects.

Original: all soil tiles grow crops during summer via exp(K*days), reaching
~150 food at max growth. Winter has no growth. We approximate with periodic
drops to ALL crop objects -- more food in summer, almost none in winter.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.crops import CropsVariant
from mettagrid.config.event_config import EventConfig
from mettagrid.config.handler_config import updateTarget
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.config.query import query
from mettagrid.config.tag import typeTag

# Season constants (exported for other variants and tests).
SEASON_LENGTH = 250
YEAR_LENGTH = 1000
FOOD_DRAIN_PERIOD = 10
STARVATION_CHECK_PERIOD = 5

# Food per crop per drop. 3x more per crop since density is 10% (was 30%).
# Summer: 5 drops × 60 = 300 food per crop (fewer crops, richer patches).
SEASON_FOOD_PER_CROP: dict[str, int] = {
    "summer": 60,
    "fall": 15,
    "winter": 0,
    "spring": 30,
}
DROPS_PER_SEASON = 5
MAP_WIDTH = 88
MAP_HEIGHT = 88


def _drop_timesteps(season_offset: int, num_years: int) -> list[int]:
    """5 evenly-spaced food drop timesteps within a season, across all years."""
    interval = SEASON_LENGTH // DROPS_PER_SEASON
    timesteps: list[int] = []
    for year in range(num_years):
        base = year * YEAR_LENGTH + season_offset
        timesteps.extend(base + i * interval for i in range(DROPS_PER_SEASON))
    return timesteps


class SeasonsVariant(CoGameMissionVariant):
    """Seasonal food drops to ALL crops. Heavy summer, harsh winter."""

    name: str = "seasons"
    description: str = "Seasonal food drops to all crops (summer=20, winter=0 per crop per drop)."

    def dependencies(self) -> Deps:
        return Deps(required=[CropsVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        max_steps = env.game.max_steps
        num_years = max_steps // YEAR_LENGTH
        crop_query = query(typeTag("crop"))

        for season_name, offset in [
            ("summer", 0),
            ("fall", SEASON_LENGTH),
            ("winter", 2 * SEASON_LENGTH),
            ("spring", 3 * SEASON_LENGTH),
        ]:
            food_per_crop = SEASON_FOOD_PER_CROP[season_name]
            if food_per_crop <= 0:
                continue  # No drops in this season.

            timesteps = _drop_timesteps(offset, num_years)
            env.game.events[f"{season_name}_food_drop"] = EventConfig(
                name=f"{season_name}_food_drop",
                target_query=crop_query,
                timesteps=timesteps,
                mutations=[updateTarget({"food": food_per_crop})],
                # No max_targets: ALL crops get food each drop (like original
                # where all soil tiles grow during summer).
            )
