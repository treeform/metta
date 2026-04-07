"""Launch content lock for Overcogged.

This module defines the canonical v1 launch envelope so content scope remains
explicit and auditable as the game evolves.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScoringTier:
    name: str
    min_stars: int
    description: str


@dataclass(frozen=True, slots=True)
class LaunchContentProfile:
    version: str
    recipes: tuple[str, ...]
    stations: tuple[str, ...]
    variants: tuple[str, ...]
    release_scenarios: tuple[str, ...]
    scoring_tiers: tuple[ScoringTier, ...]


LAUNCH_CONTENT_PROFILE_V1 = LaunchContentProfile(
    version="v1",
    recipes=("salad", "soup", "fries"),
    stations=(
        "veg_station",
        "meat_station",
        "plate_station",
        "chopping_station",
        "cooking_station",
        "fryer_station",
        "serving_station",
        "wash_station",
        "order_board",
    ),
    variants=(
        "tutorial",
        "easy",
        "hard",
        "rush_hour",
        "tight_hub",
        "layout_line",
        "layout_reverse",
        "layout_compact",
        "layout_tight_flow",
    ),
    release_scenarios=("default", "hard+tight_hub", "rush_hour+tight_hub"),
    scoring_tiers=(
        ScoringTier(name="none", min_stars=0, description="No medal"),
        ScoringTier(name="bronze", min_stars=1, description="Basic completion quality"),
        ScoringTier(name="silver", min_stars=2, description="Ship-quality baseline"),
        ScoringTier(name="gold", min_stars=3, description="High-quality service throughput"),
    ),
)
