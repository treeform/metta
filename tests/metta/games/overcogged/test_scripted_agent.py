"""Headless scripted-agent coverage tests for Overcogged."""

from cogames.games.overcogged.game.game import (
    CHOPPED_VEG,
    CLEAN_PLATE,
    DISH_SALAD,
    DISH_SOUP,
    FRYER_FRIES_READY,
    POT_SOUP_READY,
    QUEUE_FRIES,
    QUEUE_SALAD,
    QUEUE_SOUP,
    VEG,
)
from metta.games.games import GAMES, make_game
from metta.games.overcogged import audit
from metta.games.overcogged.agent.overcogged_agent.policy import (
    _active_recipe,
    _held_dish_recipe,
    _holding_servable_dish,
    _pending_orders,
    _should_prioritize_salad,
    _station_task_label,
    _visible_ticket_recipe,
)
from mettagrid.policy.loader import discover_and_register_policies
from mettagrid.runner.rollout import run_episode_local
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri


def _run_single_episode(
    policy_uri: str,
    *,
    seed: int,
    max_steps: int = 300,
    num_agents: int = 1,
    variants: list[str] | None = None,
):
    env = make_game("overcogged", num_agents=num_agents, max_steps=max_steps, variants=variants)
    policy_spec = policy_spec_from_uri(policy_uri, device="cpu")
    results, _ = run_episode_local(
        policy_specs=[policy_spec],
        assignments=[0] * num_agents,
        env=env,
        seed=seed,
        max_action_time_ms=10000,
    )
    return env, results


def _replay_object_type_name(obj: dict) -> str | None:
    type_name = obj.get("type_name")
    if isinstance(type_name, list) and type_name and isinstance(type_name[-1], list):
        return type_name[-1][1]
    if isinstance(type_name, str):
        return type_name
    return None


def _expand_inventory_series(series: object, *, steps: int) -> list[object]:
    if isinstance(series, int):
        return [[(series, 1)] for _ in range(steps)]
    if (
        isinstance(series, list)
        and series
        and all(
            isinstance(entry, (list, tuple))
            and len(entry) == 2
            and isinstance(entry[0], int)
            and isinstance(entry[1], int)
            for entry in series
        )
    ):
        return [series] * steps
    return audit._expand_replay_series(series, steps=steps, default=[])


def _expand_policy_infos_series(series: object, *, steps: int) -> list[dict[str, object]]:
    expanded = audit._expand_replay_series(series, steps=steps, default={})
    return [entry if isinstance(entry, dict) else {} for entry in expanded]


def test_scripted_overcogged_agent_completes_episode_with_mechanics_and_stats() -> None:
    info = GAMES["overcogged"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    env, results = _run_single_episode(info["policy_uri"], seed=7)

    assert results.steps == env.game.max_steps
    assert results.stats["game"].get("orders_arrived", 0) > 0
    assert results.stats["agent"][0].get("orders_served", 0) >= 1
    assert results.stats["agent"][0].get("veg.gained", 0) >= 1
    assert sum(results.rewards) > 0
    assert "orders_arrived" in results.time_averaged_game_stats


def test_scripted_overcogged_agent_outperforms_random_policy_on_served_orders() -> None:
    info = GAMES["overcogged"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    _, scripted = _run_single_episode(info["policy_uri"], seed=7)
    _, random_run = _run_single_episode("metta://policy/random", seed=7)

    scripted_served = scripted.stats["agent"][0].get("orders_served", 0)
    random_served = random_run.stats["agent"][0].get("orders_served", 0)
    assert scripted_served >= random_served


def test_scripted_overcogged_multi_agent_roles_serve_orders() -> None:
    info = GAMES["overcogged"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    env, results = _run_single_episode(
        info["policy_uri"],
        seed=9,
        max_steps=300,
        num_agents=3,
        variants=["layout_line"],
    )
    assert results.steps == env.game.max_steps
    total_served = sum(agent_stats.get("orders_served", 0) for agent_stats in results.stats["agent"])
    total_started = sum(
        agent_stats.get("soups_started", 0) + agent_stats.get("fries_started", 0)
        for agent_stats in results.stats["agent"]
    )
    assert total_served >= 2
    assert total_started >= 1


def test_scripted_overcogged_four_agents_outperform_random() -> None:
    info = GAMES["overcogged"]
    scripted = audit.run_audit(
        policy_uri=info["policy_uri"],
        variants=["layout_compact"],
        episodes=5,
        max_steps=220,
        num_agents=4,
        seed=13,
    )
    random_run = audit.run_audit(
        policy_uri="metta://policy/random",
        variants=["layout_compact"],
        episodes=5,
        max_steps=220,
        num_agents=4,
        seed=13,
    )

    assert scripted.avg_orders_served > random_run.avg_orders_served
    assert scripted.avg_reward_sum > random_run.avg_reward_sum


def test_scripted_overcogged_four_agent_default_does_not_stall_on_station_search() -> None:
    info = GAMES["overcogged"]

    for seed in (7, 8, 9):
        report = audit.run_detailed_episode(
            policy_uri=info["policy_uri"],
            seed=seed,
            max_steps=180,
            num_agents=4,
        )
        scout = next(agent for agent in report.agent_summaries if agent.agent_id == 3)
        longest_station_search = max(
            (segment.steps for segment in scout.task_segments if segment.task in {"find veg", "find order board"}),
            default=0,
        )

        assert longest_station_search < 40


def test_scripted_overcogged_hard_layout_touches_fries_mechanics() -> None:
    info = GAMES["overcogged"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    fries_touched_runs = 0
    soup_touched_runs = 0
    # These seeds reliably generate fryer interaction under hard+tight_hub while
    # still running the same pressure profile as production release gates.
    for seed in (7, 9, 10, 12, 15):
        _, scripted = _run_single_episode(
            info["policy_uri"],
            seed=seed,
            max_steps=300,
            num_agents=4,
            variants=["hard", "tight_hub"],
        )

        fries_served = sum(agent_stats.get("orders_served_fries", 0) for agent_stats in scripted.stats["agent"])
        fries_started = sum(agent_stats.get("fries_started", 0) for agent_stats in scripted.stats["agent"])
        soups_started = sum(agent_stats.get("soups_started", 0) for agent_stats in scripted.stats["agent"])
        assert scripted.stats["game"].get("orders_arrived_fries", 0) >= 1
        if fries_served + fries_started >= 1:
            fries_touched_runs += 1
        if soups_started >= 1:
            soup_touched_runs += 1

    # Hard+tight_hub should reliably exercise fryer mechanics in this seed set.
    assert fries_touched_runs >= 3
    assert soup_touched_runs >= 3


def test_scripted_policy_recipe_helpers_follow_ticket_then_queue_priority() -> None:
    assert _active_recipe({"ticket_003_fries": 1, "ticket_001_salad": 1, QUEUE_SOUP: 5}, "soup") == "salad"
    assert _active_recipe({QUEUE_SOUP: 1, QUEUE_FRIES: 2, QUEUE_SALAD: 0}, "salad") == "fries"
    assert _active_recipe({QUEUE_SOUP: 2, QUEUE_FRIES: 2, QUEUE_SALAD: 2}, "salad") == "soup"
    assert _active_recipe({}, "soup") == "soup"
    assert _visible_ticket_recipe({"ticket_003_fries": 1, "ticket_001_salad": 1, QUEUE_SOUP: 5}) == "salad"
    assert _visible_ticket_recipe({QUEUE_SOUP: 2, QUEUE_FRIES: 2}) is None


def test_scripted_policy_inventory_helpers_use_canonical_recipe_maps() -> None:
    assert _holding_servable_dish({DISH_SOUP: 1})
    assert _held_dish_recipe({DISH_SOUP: 1}) == "soup"
    assert not _holding_servable_dish({})
    assert _held_dish_recipe({}) is None
    assert _pending_orders({QUEUE_SALAD: 1, QUEUE_SOUP: 2, QUEUE_FRIES: 3}) == 6


def test_scripted_policy_salad_priority_tracks_front_ticket_pressure() -> None:
    assert _should_prioritize_salad("salad", {QUEUE_SALAD: 1, QUEUE_SOUP: 3})
    assert not _should_prioritize_salad("soup", {QUEUE_SALAD: 2, QUEUE_SOUP: 1})
    assert _should_prioritize_salad("fries", {QUEUE_SALAD: 1, QUEUE_SOUP: 0, QUEUE_FRIES: 0})


def test_scripted_policy_station_task_labels_match_gui_verbs() -> None:
    assert (
        _station_task_label(
            "order_board",
            inventory={},
            active_station_task=None,
            cook_inventory={},
            fryer_inventory={},
        )
        == "check orders"
    )
    assert (
        _station_task_label(
            "chopping_station",
            inventory={VEG: 1},
            active_station_task="chop_veg",
            cook_inventory={},
            fryer_inventory={},
        )
        == "chop veg"
    )
    assert (
        _station_task_label(
            "cooking_station",
            inventory={CLEAN_PLATE: 1},
            active_station_task=None,
            cook_inventory={POT_SOUP_READY: 1},
            fryer_inventory={},
        )
        == "plate soup"
    )
    assert (
        _station_task_label(
            "fryer_station",
            inventory={CHOPPED_VEG: 1},
            active_station_task=None,
            cook_inventory={},
            fryer_inventory={},
        )
        == "start fries"
    )
    assert (
        _station_task_label(
            "fryer_station",
            inventory={CLEAN_PLATE: 1},
            active_station_task=None,
            cook_inventory={},
            fryer_inventory={FRYER_FRIES_READY: 1},
        )
        == "plate fries"
    )


def test_scripted_policy_does_not_plate_salad_during_opening_soup_ticket() -> None:
    info = GAMES["overcogged"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    _, replay, _ = audit._run_episode_rollout(
        policy_uri=info["policy_uri"],
        variants=None,
        max_steps=40,
        num_agents=4,
        seed=7,
        capture_replay=True,
    )
    replay_data = replay.get_replay_data()
    steps = int(replay_data["max_steps"])
    item_names = replay_data["item_names"]
    board_object = next(obj for obj in replay_data["objects"] if _replay_object_type_name(obj) == "order_board")
    board_inventory = audit._expand_replay_series(board_object.get("inventory", []), steps=steps, default=[])
    agent_inventories = {
        obj["agent_id"]: _expand_inventory_series(obj.get("inventory", []), steps=steps)
        for obj in replay_data["objects"]
        if obj.get("agent_id") is not None
    }

    for step in range(min(20, steps)):
        board_dict = {item_names[item_id]: count for item_id, count in board_inventory[step]}
        active_tickets = sorted(
            resource for resource, count in board_dict.items() if resource.startswith("ticket_") and count > 0
        )
        if active_tickets != ["ticket_000_soup"]:
            continue
        for inventory_series in agent_inventories.values():
            inventory = {item_names[item_id]: count for item_id, count in inventory_series[step]}
            assert inventory.get(DISH_SALAD, 0) == 0


def test_scripted_policy_does_not_hold_soup_during_visible_salad_ticket() -> None:
    info = GAMES["overcogged"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    _, replay, _ = audit._run_episode_rollout(
        policy_uri=info["policy_uri"],
        variants=["hard", "tight_hub"],
        max_steps=160,
        num_agents=4,
        seed=7,
        capture_replay=True,
    )
    replay_data = replay.get_replay_data()
    steps = int(replay_data["max_steps"])
    item_names = replay_data["item_names"]
    board_object = next(obj for obj in replay_data["objects"] if _replay_object_type_name(obj) == "order_board")
    board_inventory = audit._expand_replay_series(board_object.get("inventory", []), steps=steps, default=[])
    agent_inventories = {
        obj["agent_id"]: _expand_inventory_series(obj.get("inventory", []), steps=steps)
        for obj in replay_data["objects"]
        if obj.get("agent_id") is not None
    }
    agent_policy_infos = {
        obj["agent_id"]: _expand_policy_infos_series(obj.get("policy_infos", []), steps=steps)
        for obj in replay_data["objects"]
        if obj.get("agent_id") is not None
    }

    saw_visible_salad = False
    visible_salad_streak = 0
    plate_soup_transition_agents: set[int] = set()
    for step in range(steps):
        board_dict = {item_names[item_id]: count for item_id, count in board_inventory[step]}
        if _visible_ticket_recipe(board_dict) != "salad":
            visible_salad_streak = 0
            plate_soup_transition_agents.clear()
            continue
        saw_visible_salad = True
        visible_salad_streak += 1
        if visible_salad_streak < 2:
            continue
        for agent_id, inventory_series in agent_inventories.items():
            inventory = {item_names[item_id]: count for item_id, count in inventory_series[step]}
            if inventory.get(DISH_SOUP, 0) == 0:
                plate_soup_transition_agents.discard(agent_id)
                continue
            policy_infos = agent_policy_infos[agent_id][step]
            current_task = policy_infos.get("current_task")
            if current_task == "plate soup":
                assert agent_id not in plate_soup_transition_agents, (
                    f"agent {agent_id} kept holding soup under visible salad pressure without transitioning to serve "
                    f"order at step {step}"
                )
                plate_soup_transition_agents.add(agent_id)
                continue
            plate_soup_transition_agents.discard(agent_id)
            assert current_task == "serve order"

    assert saw_visible_salad


def test_scripted_policy_keeps_soup_path_active_under_rush_pressure() -> None:
    info = GAMES["overcogged"]
    scripted, episodes = audit.run_audit_detailed(
        policy_uri=info["policy_uri"],
        seed=13,
        max_steps=300,
        episodes=5,
        num_agents=4,
        variants=["rush_hour", "tight_hub"],
    )
    random_run = audit.run_audit(
        policy_uri="metta://policy/random",
        seed=13,
        max_steps=300,
        episodes=5,
        num_agents=4,
        variants=["rush_hour", "tight_hub"],
    )

    assert scripted.avg_orders_served > random_run.avg_orders_served
    assert scripted.avg_soups_ready > random_run.avg_soups_ready
    assert all(episode.soups_started > 0 for episode in episodes)
