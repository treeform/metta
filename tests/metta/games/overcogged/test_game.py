import numpy as np
import pytest

from cogames.games.overcogged.game.game import (
    QUEUE_FRIES,
    QUEUE_SALAD,
    QUEUE_SOUP,
    STATIONS,
    build_ticket_specs,
    serving_station_config,
)
from metta.games.games import GAMES, make_game


def test_overcogged_mission_enables_local_position_tokens() -> None:
    env = make_game("overcogged", num_agents=2, max_steps=50)
    assert env.game.obs.global_obs.local_position is True


def test_overcogged_enables_native_talk_without_resend_cooldown() -> None:
    env = make_game("overcogged", num_agents=2, max_steps=50)
    assert env.game.talk.enabled is True
    assert env.game.talk.max_length == 140
    assert env.game.talk.cooldown_steps == 0


def test_overcogged_site_scales_hub_spawn_count_with_num_agents() -> None:
    env = make_game("overcogged", num_agents=24, max_steps=120)
    assert env.game.map_builder.instance.spawn_count == 24


def test_overcogged_hub_has_station_pipeline() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    assert env.game.map_builder.instance.stations == STATIONS


def test_overcogged_default_map_is_compact_kitchen_footprint() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    assert env.game.map_builder.width == 18
    assert env.game.map_builder.height == 14


def test_overcogged_default_map_keeps_outer_border_open() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    grid = env.game.map_builder.create().build().grid
    assert np.all(grid[0, :] != "wall")
    assert np.all(grid[:, 0] != "wall")
    assert np.all(grid[-1, :] != "wall")
    assert np.all(grid[:, -1] != "wall")


def test_overcogged_default_layout_uses_service_pass_kitchen() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    hub = env.game.map_builder.instance
    assert hub.layout == "service_pass_room"
    assert hub.station_offsets is None

    grid = env.game.map_builder.create().build().grid
    assert np.all(grid[0, :] == "empty")
    assert np.all(grid[:, 0] == "empty")
    assert np.all(grid[-1, :] == "empty")
    assert np.all(grid[:, -1] == "empty")
    assert grid[1, 1] == "empty"
    assert grid[1, -2] == "empty"
    assert grid[-2, 1] == "empty"
    assert grid[-2, -2] == "empty"

    assert grid[3, 4] == "veg_station"
    assert grid[3, 9] == "meat_station"
    assert grid[3, 14] == "fryer_station"

    assert grid[6, 6] == "chopping_station"
    assert grid[6, 11] == "cooking_station"

    assert grid[9, 16] == "wash_station"
    assert np.all(grid[4:11, 16] != "empty")

    assert grid[5, 2] == "order_board"
    assert np.all(grid[4:9, 2] != "empty")

    assert grid[11, 9] == "serving_station"
    assert grid[11, 13] == "plate_station"
    assert np.all(grid[11, 7:14] != "empty")

    # The room should still have real islands and side spines instead of one
    # open floor.
    assert np.all(grid[6, 6:8] != "empty")
    assert np.all(grid[6, 11:13] != "empty")


def test_overcogged_single_agent_default_layout_uses_classic_cramped_room() -> None:
    env = make_game("overcogged", num_agents=1, max_steps=120)
    hub = env.game.map_builder.instance
    assert hub.layout == "cramped_room"


def test_overcogged_wires_event_driven_ticket_queue() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    ticket_specs = build_ticket_specs(max_steps=120)

    for ticket in ticket_specs:
        arrival_name = f"ticket_arrival_{ticket.index:03d}_{ticket.recipe}"
        expiry_name = f"ticket_expiry_{ticket.index:03d}_{ticket.recipe}"
        assert arrival_name in env.game.events
        assert expiry_name in env.game.events

    assert "soup_finish_cook" in env.game.events
    assert "soup_burn" in env.game.events
    assert "fries_finish_cook" in env.game.events
    assert "fries_burn" in env.game.events
    assert "queue_pressure_tick" in env.game.events


def test_overcogged_includes_queue_and_ticket_resources() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    ticket_specs = build_ticket_specs(max_steps=120)

    assert QUEUE_SALAD in env.game.resource_names
    assert QUEUE_SOUP in env.game.resource_names
    assert QUEUE_FRIES in env.game.resource_names
    for ticket in ticket_specs:
        assert ticket.resource in env.game.resource_names


def test_overcogged_serving_station_allows_recipe_ticket_serves_without_fifo_gate() -> None:
    ticket_specs = build_ticket_specs(max_steps=120)
    fries_ticket = next(ticket for ticket in ticket_specs if ticket.recipe == "fries")
    station = serving_station_config(ticket_specs)
    handler_name = f"serve_ticket_{fries_ticket.index:03d}_{fries_ticket.recipe}"
    handler = next(h for h in station.on_use_handler.handlers if h.name == handler_name)
    # dish check + ticket active check; no older-ticket gate.
    assert len(handler.filters) == 2


def test_overcogged_registers_scripted_policy_defaults() -> None:
    info = GAMES["overcogged"]
    assert info["policy_uri"] == "metta://policy/overcogged_agent"
    assert info["policy_packages"] == ["metta.games.overcogged.agent.overcogged_agent"]


def test_build_ticket_specs_excludes_terminal_step_arrivals() -> None:
    ticket_specs = build_ticket_specs(max_steps=36, interarrival=18)

    assert [ticket.arrival for ticket in ticket_specs] == [0, 18]
    assert all(ticket.arrival < 36 for ticket in ticket_specs)


def test_overcogged_easy_variant_relaxes_ticket_pressure() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=["easy"])
    assert env.game.map_builder.instance.randomize_spawn_positions is False

    arrivals = [name for name in env.game.events if name.startswith("ticket_arrival_")]
    # Easy should generate fewer tickets than default due to larger interarrival.
    assert len(arrivals) < len(build_ticket_specs(max_steps=120))


def test_overcogged_tutorial_variant_sets_onboarding_layout() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=["tutorial"])
    hub = env.game.map_builder.instance
    assert hub.hub_width == 23
    assert hub.hub_height == 23
    assert env.game.map_builder.width == 23
    assert env.game.map_builder.height == 23
    assert hub.randomize_spawn_positions is False

    arrivals = [name for name in env.game.events if name.startswith("ticket_arrival_")]
    assert len(arrivals) < len(build_ticket_specs(max_steps=120))
    assert arrivals
    assert all(name.endswith("_salad") for name in arrivals)
    assert "soup_finish_cook" not in env.game.events
    assert "soup_burn" not in env.game.events
    assert "fries_finish_cook" not in env.game.events
    assert env.game.objects["wash_station"].on_use_handler is None


def test_overcogged_tight_hub_variant_uses_tight_layout() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=["tight_hub"])
    hub = env.game.map_builder.instance
    assert hub.layout == "tight"
    assert hub.randomize_spawn_positions is False
    assert hub.station_offsets is None


def test_overcogged_tight_hub_builds_for_four_agents() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=["tight_hub"])
    grid = env.game.map_builder.create().build().grid
    for station_name in STATIONS:
        assert (grid == station_name).sum() == 1
    assert np.count_nonzero(np.char.startswith(grid.astype(str), "agent")) == 4


def test_overcogged_layout_reverse_variant_reorders_stations() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=["layout_reverse"])
    stations = env.game.map_builder.instance.stations
    assert stations[0] == "order_board"
    assert stations[-1] == "veg_station"


def test_overcogged_layout_compact_variant_changes_hub_size() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=["layout_compact"])
    hub = env.game.map_builder.instance
    assert hub.hub_width == 19
    assert hub.hub_height == 19
    assert env.game.map_builder.width == 19
    assert env.game.map_builder.height == 19
    assert hub.randomize_spawn_positions is False


@pytest.mark.parametrize(
    ("variant_name", "expected_width", "expected_height"),
    [
        ("layout_line", 23, 23),
        ("layout_tight_flow", 19, 19),
    ],
)
def test_overcogged_layout_variants_expand_outer_map_with_hub(
    variant_name: str, expected_width: int, expected_height: int
) -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120, variants=[variant_name])
    assert env.game.map_builder.width == expected_width
    assert env.game.map_builder.height == expected_height


def test_overcogged_render_config_uses_canonical_asset_defaults() -> None:
    env = make_game("overcogged", num_agents=4, max_steps=120)
    render = env.game.render

    veg_rule = render.assets["veg_station"][0]
    assert veg_rule.asset == "overcooked_veg_station"

    cooking_rules = render.assets["cooking_station"]
    assert [rule.asset for rule in cooking_rules] == [
        "overcooked_cooking_burned",
        "overcooked_cooking_ready",
        "overcooked_cooking_station",
        "overcooked_cooking_station",
    ]
    assert "wall" not in render.assets


def test_overcogged_unknown_variant_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown variant"):
        make_game("overcogged", num_agents=4, max_steps=120, variants=["not_a_variant"])
