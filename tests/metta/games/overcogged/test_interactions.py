"""Interaction tests for Overcogged mechanics and event-driven queue updates."""

from cogames.games.overcogged.game.game import (
    BASE_AGENT_RESOURCES,
    CHOP_MEAT_PROGRESS,
    CHOP_TICKS,
    CHOP_VEG_PROGRESS,
    CHOPPED_MEAT,
    CHOPPED_VEG,
    CLEAN_PLATE,
    DIRTY_PLATE,
    DISH_FRIES,
    DISH_SALAD,
    DISH_SOUP,
    FRIES_BURN_TICKS,
    FRIES_COOK_TICKS,
    FRYER_FRIES_BURNED,
    FRYER_FRIES_COOKING,
    FRYER_FRIES_READY,
    MEAT,
    ORDER_QUEUE_MAX,
    POT_SOUP_BURNED,
    POT_SOUP_COOKING,
    POT_SOUP_READY,
    QUEUE_FRIES,
    QUEUE_SALAD,
    QUEUE_SOUP,
    SOUP_BURN_TICKS,
    SOUP_COOK_TICKS,
    VEG,
    WASH_PROGRESS,
    WASH_TICKS,
    TicketSpec,
    build_ticket_specs,
    chopping_station_config,
    cooking_events,
    cooking_station_config,
    counter_config,
    fryer_events,
    fryer_station_config,
    meat_station_config,
    order_board_config,
    order_events,
    plate_station_config,
    queue_instrumentation_events,
    resource_names_for_tickets,
    serving_station_config,
    veg_station_config,
    wash_station_config,
)
from mettagrid.config.action_config import ActionsConfig, MoveActionConfig, NoopActionConfig
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
)
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator import Simulation


def _test_agent(resources: list[str]) -> AgentConfig:
    return AgentConfig(
        inventory=InventoryConfig(
            limits={
                "all": ResourceLimitsConfig(base=4, max=4, resources=resources),
            },
        ),
    )


def _single_item_agent() -> AgentConfig:
    return AgentConfig(
        inventory=InventoryConfig(
            limits={
                "carry": ResourceLimitsConfig(base=1, max=1, resources=BASE_AGENT_RESOURCES),
            },
        ),
    )


def _make_sim(
    map_data: list[list[str]],
    ticket_specs: list[TicketSpec],
    *,
    max_steps: int,
    initial_inventory: dict[str, int] | None = None,
    order_board_initial: dict[str, int] | None = None,
    order_queue_max: int = ORDER_QUEUE_MAX,
    events: dict | None = None,
    agent: AgentConfig | None = None,
) -> Simulation:
    resource_names = resource_names_for_tickets(ticket_specs)
    cfg = MettaGridConfig(
        game=GameConfig(
            num_agents=1,
            max_steps=max_steps,
            resource_names=resource_names,
            actions=ActionsConfig(noop=NoopActionConfig(), move=MoveActionConfig()),
            agents=[agent or _test_agent(resource_names)],
            objects={
                "wall": counter_config(),
                "veg_station": veg_station_config(),
                "meat_station": meat_station_config(),
                "plate_station": plate_station_config(),
                "chopping_station": chopping_station_config(CHOP_TICKS),
                "cooking_station": cooking_station_config(SOUP_COOK_TICKS),
                "fryer_station": fryer_station_config(FRIES_COOK_TICKS),
                "serving_station": serving_station_config(ticket_specs),
                "wash_station": wash_station_config(WASH_TICKS),
                "order_board": order_board_config(
                    ticket_specs=ticket_specs,
                    order_queue_max=order_queue_max,
                    initial_orders=order_board_initial,
                ),
            },
            events=events or {},
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name={
                    "#": "wall",
                    "@": "agent.agent",
                    ".": "empty",
                    "V": "veg_station",
                    "M": "meat_station",
                    "P": "plate_station",
                    "C": "chopping_station",
                    "K": "cooking_station",
                    "F": "fryer_station",
                    "S": "serving_station",
                    "W": "wash_station",
                    "O": "order_board",
                },
            ),
        )
    )
    sim = Simulation(cfg, seed=42)
    if initial_inventory is not None:
        sim.agent(0).set_inventory(initial_inventory)
    return sim


def _step(sim: Simulation, action: str) -> None:
    sim.agent(0).set_action(action)
    sim.step()


def _object_inventory(sim: Simulation, object_type_name: str) -> dict:
    for obj in sim.grid_objects().values():
        if obj.get("type_name") == object_type_name:
            return obj.get("inventory", {})
    raise AssertionError(f"{object_type_name} object missing")


def _inventory_get(resource_names: list[str], inventory: dict, resource_name: str) -> int:
    resource_idx = resource_names.index(resource_name)
    return int(inventory.get(resource_name, inventory.get(resource_idx, 0)))


def _total_object_resource(sim: Simulation, object_type_name: str, resource_name: str) -> int:
    total = 0
    for obj in sim.grid_objects().values():
        if obj.get("type_name") != object_type_name:
            continue
        total += _inventory_get(sim.resource_names, obj.get("inventory", {}), resource_name)
    return total


def test_order_events_arrive_and_expire_tickets() -> None:
    max_steps = 90
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    first = ticket_specs[0]

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "O", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        events=order_events(max_steps=max_steps, ticket_specs=ticket_specs),
    )

    _step(sim, "noop")
    board = _object_inventory(sim, "order_board")
    assert _inventory_get(sim.resource_names, board, first.resource) == 1
    assert _inventory_get(sim.resource_names, board, first.queue_resource) >= 1

    for _ in range(first.expiry + 2):
        _step(sim, "noop")

    board_after_expiry = _object_inventory(sim, "order_board")
    assert _inventory_get(sim.resource_names, board_after_expiry, first.resource) == 0
    assert sim.episode_stats["game"].get("orders_arrived", 0) >= 1
    assert sim.episode_stats["game"].get("orders_expired", 0) >= 1
    sim.close()


def test_order_board_keeps_multiple_concrete_tickets_active() -> None:
    max_steps = 90
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    first = ticket_specs[0]
    second = ticket_specs[1]

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "O", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        events=order_events(max_steps=max_steps, ticket_specs=ticket_specs),
    )

    for _ in range(second.arrival + 1):
        _step(sim, "noop")

    board = _object_inventory(sim, "order_board")
    assert _inventory_get(sim.resource_names, board, first.resource) == 1
    assert _inventory_get(sim.resource_names, board, second.resource) == 1
    assert _inventory_get(sim.resource_names, board, first.queue_resource) >= 1
    assert _inventory_get(sim.resource_names, board, second.queue_resource) >= 1
    sim.close()


def test_order_board_caps_active_concrete_tickets_at_queue_limit() -> None:
    max_steps = 90
    order_queue_max = 2
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    overflow_ticket = ticket_specs[order_queue_max]

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "O", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        order_queue_max=order_queue_max,
        events=order_events(max_steps=max_steps, ticket_specs=ticket_specs, order_queue_max=order_queue_max),
    )

    for _ in range(overflow_ticket.arrival + 1):
        _step(sim, "noop")

    board = _object_inventory(sim, "order_board")
    active_tickets = [
        ticket
        for ticket in ticket_specs[: order_queue_max + 1]
        if _inventory_get(sim.resource_names, board, ticket.resource) > 0
    ]
    assert len(active_tickets) == order_queue_max
    assert _inventory_get(sim.resource_names, board, overflow_ticket.resource) == 0
    sim.close()


def test_cooking_events_transition_soup_to_ready_and_burned() -> None:
    max_steps = 140
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#", "#"],
            ["#", "@", "K", "O", "#"],
            ["#", "#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        initial_inventory={CHOPPED_VEG: 1},
        events=cooking_events(max_steps=max_steps, soup_burn_ticks=SOUP_BURN_TICKS),
        agent=_single_item_agent(),
    )

    _step(sim, "move_east")
    cooking_loaded = _object_inventory(sim, "cooking_station")
    assert _inventory_get(sim.resource_names, cooking_loaded, CHOPPED_VEG) == 1

    sim.agent(0).set_inventory({CHOPPED_MEAT: 1})
    _step(sim, "move_east")
    cooking = _object_inventory(sim, "cooking_station")
    assert _inventory_get(sim.resource_names, cooking, POT_SOUP_COOKING) == 1

    for _ in range(SOUP_COOK_TICKS + 2):
        _step(sim, "noop")

    cooking_ready = _object_inventory(sim, "cooking_station")
    assert _inventory_get(sim.resource_names, cooking_ready, POT_SOUP_READY) == 1

    for _ in range(SOUP_BURN_TICKS + 2):
        _step(sim, "noop")

    cooking_burned = _object_inventory(sim, "cooking_station")
    assert _inventory_get(sim.resource_names, cooking_burned, POT_SOUP_BURNED) == 1
    assert sim.episode_stats["game"].get("soups_ready", 0) >= 1
    assert sim.episode_stats["game"].get("soups_burned", 0) >= 1
    sim.close()


def test_fryer_events_transition_fries_to_ready_and_burned() -> None:
    max_steps = 140
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#", "#"],
            ["#", "@", "F", "O", "#"],
            ["#", "#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        initial_inventory={CHOPPED_VEG: 1},
        events=fryer_events(max_steps=max_steps, fries_burn_ticks=FRIES_BURN_TICKS),
    )

    _step(sim, "move_east")
    fryer = _object_inventory(sim, "fryer_station")
    assert _inventory_get(sim.resource_names, fryer, FRYER_FRIES_COOKING) == 1

    for _ in range(FRIES_COOK_TICKS + 2):
        _step(sim, "noop")

    fryer_ready = _object_inventory(sim, "fryer_station")
    assert _inventory_get(sim.resource_names, fryer_ready, FRYER_FRIES_READY) == 1

    for _ in range(FRIES_BURN_TICKS + 2):
        _step(sim, "noop")

    fryer_burned = _object_inventory(sim, "fryer_station")
    assert _inventory_get(sim.resource_names, fryer_burned, FRYER_FRIES_BURNED) == 1
    assert sim.episode_stats["game"].get("fries_ready", 0) >= 1
    assert sim.episode_stats["game"].get("fries_burned", 0) >= 1
    sim.close()


def test_serving_serves_any_matching_active_ticket() -> None:
    max_steps = 80
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    first = next(ticket for ticket in ticket_specs if ticket.recipe == "salad")
    second = next(ticket for ticket in ticket_specs if ticket.recipe == "soup" and ticket.index > first.index)
    fries_ticket = next(ticket for ticket in ticket_specs if ticket.recipe == "fries")

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#", "#"],
            ["#", "@", "S", "O", "#"],
            ["#", "#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        initial_inventory={DISH_SOUP: 1},
        order_board_initial={
            first.resource: 1,
            second.resource: 1,
            fries_ticket.resource: 1,
            QUEUE_SALAD: 1,
            QUEUE_SOUP: 1,
            QUEUE_FRIES: 1,
        },
    )

    _step(sim, "move_east")
    board = _object_inventory(sim, "order_board")
    assert sim.agent(0).inventory.get(DISH_SOUP, 0) == 0
    assert _inventory_get(sim.resource_names, board, second.resource) == 0
    assert _inventory_get(sim.resource_names, board, first.resource) == 1
    assert _inventory_get(sim.resource_names, board, QUEUE_SOUP) == 0

    sim.agent(0).set_inventory({DISH_SALAD: 1})
    _step(sim, "move_east")
    board_after_salad = _object_inventory(sim, "order_board")
    assert _inventory_get(sim.resource_names, board_after_salad, first.resource) == 0
    assert _inventory_get(sim.resource_names, board_after_salad, QUEUE_SALAD) == 0

    sim.agent(0).set_inventory({DISH_SOUP: 1})
    _step(sim, "move_east")
    board_after_soup = _object_inventory(sim, "order_board")
    assert _inventory_get(sim.resource_names, board_after_soup, second.resource) == 0
    assert _inventory_get(sim.resource_names, board_after_soup, QUEUE_SOUP) == 0

    sim.agent(0).set_inventory({DISH_FRIES: 1})
    _step(sim, "move_east")
    board_after_fries = _object_inventory(sim, "order_board")
    assert _inventory_get(sim.resource_names, board_after_fries, fries_ticket.resource) == 0
    assert _inventory_get(sim.resource_names, board_after_fries, QUEUE_FRIES) == 0
    assert sim.episode_stats["game"].get("orders_served", 0) >= 3
    assert sim.episode_stats["game"].get("orders_served_total", 0) >= 3
    sim.close()


def test_wash_station_converts_dirty_to_clean_plate() -> None:
    max_steps = 50
    ticket_specs = build_ticket_specs(max_steps=max_steps)

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "W", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        initial_inventory={DIRTY_PLATE: 1},
    )

    _step(sim, "move_east")
    inv = sim.agent(0).inventory
    wash_station = _object_inventory(sim, "wash_station")
    assert inv.get(DIRTY_PLATE, 0) == 0
    assert inv.get(CLEAN_PLATE, 0) == 0
    assert _inventory_get(sim.resource_names, wash_station, WASH_PROGRESS) == 1

    for _ in range(WASH_TICKS - 2):
        _step(sim, "move_east")

    _step(sim, "move_east")
    inv = sim.agent(0).inventory
    wash_station = _object_inventory(sim, "wash_station")
    assert _inventory_get(sim.resource_names, wash_station, WASH_PROGRESS) == 0
    assert inv.get(CLEAN_PLATE, 0) == 1
    assert sim.episode_stats["agent"][0].get("plates_washed", 0) >= 1
    sim.close()


def test_chopping_station_requires_multiple_uses_before_yielding_output() -> None:
    max_steps = 50
    ticket_specs = build_ticket_specs(max_steps=max_steps)

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "C", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        initial_inventory={VEG: 1, MEAT: 1},
    )

    _step(sim, "move_east")
    inv = sim.agent(0).inventory
    chopping_station = _object_inventory(sim, "chopping_station")
    assert inv.get(VEG, 0) == 0
    assert inv.get(CHOPPED_VEG, 0) == 0
    assert _inventory_get(sim.resource_names, chopping_station, CHOP_VEG_PROGRESS) == 1
    assert _inventory_get(sim.resource_names, chopping_station, CHOP_MEAT_PROGRESS) == 0

    for _ in range(CHOP_TICKS - 2):
        _step(sim, "move_east")

    _step(sim, "move_east")
    inv = sim.agent(0).inventory
    chopping_station = _object_inventory(sim, "chopping_station")
    assert _inventory_get(sim.resource_names, chopping_station, CHOP_VEG_PROGRESS) == 0
    assert inv.get(CHOPPED_VEG, 0) == 1
    assert inv.get(MEAT, 0) == 1
    assert sim.episode_stats["agent"][0].get("veg_chopped", 0) >= 1
    sim.close()


def test_wall_counter_stashes_and_returns_single_item() -> None:
    ticket_specs = build_ticket_specs(max_steps=30)
    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "#", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=30,
        initial_inventory={VEG: 1},
        agent=_single_item_agent(),
    )

    _step(sim, "move_east")
    assert sim.agent(0).inventory.get(VEG, 0) == 0
    assert _total_object_resource(sim, "wall", VEG) == 1

    _step(sim, "move_east")
    assert sim.agent(0).inventory.get(VEG, 0) == 1
    assert _total_object_resource(sim, "wall", VEG) == 0
    sim.close()


def test_chopping_station_stages_salad_for_single_item_carry() -> None:
    ticket_specs = build_ticket_specs(max_steps=40)
    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "C", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=40,
        initial_inventory={VEG: 1},
        agent=_single_item_agent(),
    )

    _step(sim, "move_east")
    for _ in range(CHOP_TICKS - 1):
        _step(sim, "move_east")

    assert sim.agent(0).inventory.get(CHOPPED_VEG, 0) == 1

    _step(sim, "move_east")
    chopping_station = _object_inventory(sim, "chopping_station")
    assert sim.agent(0).inventory.get(CHOPPED_VEG, 0) == 0
    assert _inventory_get(sim.resource_names, chopping_station, CHOPPED_VEG) == 1

    sim.agent(0).set_inventory({CLEAN_PLATE: 1})
    _step(sim, "move_east")
    chopping_station = _object_inventory(sim, "chopping_station")
    assert sim.agent(0).inventory.get(DISH_SALAD, 0) == 1
    assert _inventory_get(sim.resource_names, chopping_station, CHOPPED_VEG) == 0
    sim.close()


def test_cooking_station_stages_soup_ingredients_one_at_a_time() -> None:
    ticket_specs = build_ticket_specs(max_steps=40)
    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "K", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=40,
        initial_inventory={CHOPPED_VEG: 1},
        agent=_single_item_agent(),
    )

    _step(sim, "move_east")
    cooking_station = _object_inventory(sim, "cooking_station")
    assert sim.agent(0).inventory.get(CHOPPED_VEG, 0) == 0
    assert _inventory_get(sim.resource_names, cooking_station, CHOPPED_VEG) == 1
    assert _inventory_get(sim.resource_names, cooking_station, POT_SOUP_COOKING) == 0

    sim.agent(0).set_inventory({CHOPPED_MEAT: 1})
    _step(sim, "move_east")
    cooking_station = _object_inventory(sim, "cooking_station")
    assert sim.agent(0).inventory.get(CHOPPED_MEAT, 0) == 0
    assert _inventory_get(sim.resource_names, cooking_station, CHOPPED_VEG) == 0
    assert _inventory_get(sim.resource_names, cooking_station, CHOPPED_MEAT) == 0
    assert _inventory_get(sim.resource_names, cooking_station, POT_SOUP_COOKING) == 1
    assert sim.episode_stats["agent"][0].get("soups_started", 0) >= 1
    sim.close()


def test_queue_instrumentation_events_log_depth_stats() -> None:
    max_steps = 60
    ticket_specs = build_ticket_specs(max_steps=max_steps)
    first = ticket_specs[0]

    sim = _make_sim(
        map_data=[
            ["#", "#", "#", "#"],
            ["#", "@", "O", "#"],
            ["#", "#", "#", "#"],
        ],
        ticket_specs=ticket_specs,
        max_steps=max_steps,
        order_board_initial={
            first.resource: 1,
            QUEUE_SALAD: 1,
            QUEUE_SOUP: 0,
            QUEUE_FRIES: 1,
        },
        events=queue_instrumentation_events(max_steps=max_steps),
    )

    for _ in range(10):
        _step(sim, "noop")

    game_stats = sim.episode_stats["game"]
    assert game_stats.get("queue_samples", 0) >= 10
    assert game_stats.get("queue_salad_depth_sum", 0) >= 10
    assert game_stats.get("queue_fries_depth_sum", 0) >= 10
    assert game_stats.get("orders_active_sum", 0) >= 10
    sim.close()
