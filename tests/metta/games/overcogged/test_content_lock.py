"""Content-lock consistency tests for Overcogged launch scope."""

from cogames.games.overcogged.game.game import RECIPE_CYCLE, STATIONS
from cogames.games.overcogged.variants import VARIANTS
from metta.games.overcogged.content_lock import LAUNCH_CONTENT_PROFILE_V1
from metta.games.overcogged.shipping import get_release_scenarios


def test_content_lock_stations_match_game_station_pipeline() -> None:
    assert tuple(STATIONS) == LAUNCH_CONTENT_PROFILE_V1.stations


def test_content_lock_recipe_set_matches_recipe_cycle() -> None:
    assert set(RECIPE_CYCLE) == set(LAUNCH_CONTENT_PROFILE_V1.recipes)


def test_content_lock_variants_match_registered_variants() -> None:
    registered = {variant.name for variant in VARIANTS}
    assert set(LAUNCH_CONTENT_PROFILE_V1.variants) == registered


def test_content_lock_release_scenarios_match_shipping_suite() -> None:
    release_names = tuple(scenario.name for scenario in get_release_scenarios("default"))
    assert release_names == LAUNCH_CONTENT_PROFILE_V1.release_scenarios
