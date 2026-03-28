import gymnasium as gym
import numpy as np

from metta.games.overcooked.agent.overcooked_agent.policy import OvercookedBrain
from metta.games.overcooked.game import QUEUE_FRIES, QUEUE_SOUP
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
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
