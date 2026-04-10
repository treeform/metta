from types import SimpleNamespace

import gymnasium as gym
import numpy as np

from cogames.games.overcogged.game.game import QUEUE_FRIES, QUEUE_SOUP
from metta.games.overcogged.agent.overcogged_agent.entity_map import Entity
from metta.games.overcogged.agent.overcogged_agent.navigator import Navigator
from metta.games.overcogged.agent.overcogged_agent.policy import OvercookedAgentState, OvercookedBrain
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator.interface import AgentObservation
from mettagrid.types import Action


def _mock_policy_env_info(num_agents: int = 2) -> PolicyEnvInterface:
    return PolicyEnvInterface.from_spaces(
        observation_space=gym.spaces.Box(low=0.0, high=1.0, shape=(1,), dtype=np.float32),
        action_space=gym.spaces.Discrete(1),
        num_agents=num_agents,
    )


def test_cook_action_skips_fries_bootstrap_without_fries_pressure(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(), agent_id=0)
    state = brain.initial_agent_state()
    state.step = 40
    recipe_calls: list[str] = []

    def fake_recipe_action(*_args) -> Action:
        recipe = _args[1]
        recipe_calls.append(recipe)
        return Action(name=f"recipe:{recipe}")

    monkeypatch.setattr(brain, "_recipe_action", fake_recipe_action)

    action = brain._cook_action(
        state,
        board_inventory={QUEUE_SOUP: 1, QUEUE_FRIES: 0},
        chop_inventory={},
        cook_inventory={},
        fryer_inventory={},
        active_recipe="soup",
    )

    assert action == Action(name="recipe:soup")
    assert recipe_calls == ["soup"]
    assert state.fries_bootstrap_done is False


def test_cook_action_bootstraps_fries_when_fries_are_queued(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(), agent_id=0)
    state = brain.initial_agent_state()
    state.step = 40
    recipe_calls: list[str] = []

    def fake_recipe_action(*_args) -> Action:
        recipe = _args[1]
        recipe_calls.append(recipe)
        return Action(name=f"recipe:{recipe}")

    monkeypatch.setattr(brain, "_recipe_action", fake_recipe_action)

    action = brain._cook_action(
        state,
        board_inventory={QUEUE_SOUP: 0, QUEUE_FRIES: 1},
        chop_inventory={},
        cook_inventory={},
        fryer_inventory={},
        active_recipe="soup",
    )

    assert action == Action(name="recipe:fries")
    assert recipe_calls == ["fries"]
    assert state.fries_bootstrap_done is False


def test_choose_action_refreshes_order_board_when_never_seen(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(num_agents=1), agent_id=0)
    state = OvercookedAgentState(agent_id=0, role="all_rounder", step=5)

    monkeypatch.setattr(brain, "_route_to_station", lambda _state, station_type: Action(name=f"route:{station_type}"))

    action = brain._choose_action(state)

    assert action == Action(name="route:order_board")


def test_choose_action_multi_agent_prep_does_not_force_initial_board_refresh(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(num_agents=4), agent_id=0)
    state = OvercookedAgentState(agent_id=0, role="prep", step=5)

    monkeypatch.setattr(brain, "_route_to_station", lambda _state, station_type: Action(name=f"route:{station_type}"))
    monkeypatch.setattr(
        brain,
        "_prep_action",
        lambda _state, _board_inventory, _chop_inventory, _cook_inventory, _active_recipe: Action(name="prep"),
    )

    action = brain._choose_action(state)

    assert action == Action(name="prep")


def test_choose_action_treats_empty_visible_board_as_seen(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(num_agents=1), agent_id=0)
    state = OvercookedAgentState(agent_id=0, role="all_rounder", step=5)
    state.entity_map.entities[(0, 1)] = Entity(type="order_board", properties={}, last_seen=5)

    monkeypatch.setattr(brain, "_route_to_station", lambda _state, station_type: Action(name=f"route:{station_type}"))
    monkeypatch.setattr(
        brain,
        "_recipe_action",
        lambda _state, _active_recipe, _chop_inventory, _cook_inventory, _fryer_inventory: Action(name="recipe"),
    )

    action = brain._choose_action(state)

    assert action == Action(name="recipe")
    assert state.board_last_seen_step == 5


def test_choose_action_refreshes_when_board_is_only_stale_cache(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(num_agents=1), agent_id=0)
    state = OvercookedAgentState(agent_id=0, role="all_rounder", step=26, board_last_seen_step=1)
    state.entity_map.entities[(0, 1)] = Entity(type="order_board", properties={}, last_seen=4)

    monkeypatch.setattr(brain, "_route_to_station", lambda _state, station_type: Action(name=f"route:{station_type}"))
    monkeypatch.setattr(
        brain,
        "_recipe_action",
        lambda _state, _active_recipe, _chop_inventory, _cook_inventory, _fryer_inventory: Action(name="recipe"),
    )

    action = brain._choose_action(state)

    assert action == Action(name="route:order_board")


def test_choose_action_multi_agent_prep_does_not_force_stale_board_refresh(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(num_agents=4), agent_id=0)
    state = OvercookedAgentState(agent_id=0, role="prep", step=26, board_last_seen_step=0)

    monkeypatch.setattr(brain, "_route_to_station", lambda _state, station_type: Action(name=f"route:{station_type}"))
    monkeypatch.setattr(
        brain,
        "_prep_action",
        lambda _state, _board_inventory, _chop_inventory, _cook_inventory, _active_recipe: Action(name="prep"),
    )

    action = brain._choose_action(state)

    assert action == Action(name="prep")


def test_step_with_state_routes_task_label_through_native_talk(monkeypatch) -> None:
    brain = OvercookedBrain(_mock_policy_env_info(num_agents=4), agent_id=0)
    state = brain.initial_agent_state()

    monkeypatch.setattr(
        brain._obs_parser,
        "parse",
        lambda obs, fallback_position: (SimpleNamespace(position=(0, 0), inventory={}), {}),
    )

    def fake_choose_action(agent_state: OvercookedAgentState) -> Action:
        agent_state.current_task = "fetch veg"
        return Action(name="move_east")

    monkeypatch.setattr(brain, "_choose_action", fake_choose_action)

    action, _ = brain.step_with_state(AgentObservation(agent_id=0, tokens=[]), state)

    assert action == Action(name="move_east", talk="fetch veg")
    assert brain._infos["current_task"] == "fetch veg"
    assert "bubble_text" not in brain._infos


def test_navigator_fallback_does_not_walk_into_unknown_corner() -> None:
    nav = Navigator(preferred_direction="south")
    state = OvercookedAgentState(agent_id=0, role="prep")
    state.entity_map.explored = {(1, 1), (0, 1), (1, 0), (1, 2)}
    state.entity_map.entities[(0, 1)] = Entity(type="agent", last_seen=1)
    state.entity_map.entities[(1, 0)] = Entity(type="wall", last_seen=1)
    state.entity_map.entities[(1, 2)] = Entity(type="wall", last_seen=1)
    state.entity_map._step = 1

    action = nav._fallback_move((1, 1), state.entity_map, bias="south")

    assert action == Action(name="noop")
