from __future__ import annotations

from collections.abc import Callable

import pytest

from metta.sim.simulation_config import SimulationConfig
from recipes.experiment import arena, arena_with_sparse_rewards, cvc_arena, regret_examples
from recipes.experiment.abes import quantile
from recipes.experiment.abes.kickstart import checked, cortex_100m
from recipes.experiment.losses import schedulefree
from recipes.experiment.simple_architecture_search import basic as architecture_search_basic


@pytest.mark.parametrize(
    "build_simulations",
    [
        pytest.param(arena.simulations, id="arena"),
        pytest.param(arena_with_sparse_rewards.simulations, id="arena_with_sparse_rewards"),
        pytest.param(cvc_arena.simulations, id="cvc_arena"),
        pytest.param(quantile.simulations, id="quantile"),
        pytest.param(checked.simulations, id="checked"),
        pytest.param(cortex_100m.simulations, id="cortex_100m"),
        pytest.param(architecture_search_basic.simulations, id="simple_architecture_search.basic"),
        pytest.param(regret_examples.make_evals, id="regret_examples"),
        pytest.param(
            lambda: arena_with_sparse_rewards.evaluate_in_sweep("policy").simulations,
            id="arena_with_sparse_rewards.sweep",
        ),
        pytest.param(lambda: quantile.evaluate_in_sweep("policy").simulations, id="quantile.sweep"),
        pytest.param(lambda: checked.evaluate_in_sweep("policy").simulations, id="checked.sweep"),
        pytest.param(lambda: cortex_100m.evaluate_in_sweep("policy").simulations, id="cortex_100m.sweep"),
        pytest.param(lambda: schedulefree.evaluate_in_sweep("policy").simulations, id="schedulefree.sweep"),
        pytest.param(
            lambda: architecture_search_basic.evaluate_in_sweep("policy").simulations,
            id="simple_architecture_search.basic.sweep",
        ),
        pytest.param(lambda: cvc_arena.train().evaluator.simulations, id="cvc_arena.train"),
    ],
)
def test_arena_style_simulations_use_distinct_basic_and_combat_envs(
    build_simulations: Callable[[], list[SimulationConfig]],
) -> None:
    simulations = build_simulations()

    assert [simulation.name for simulation in simulations] == ["basic", "combat"]
    assert [simulation.env.game.actions.attack.consumed_resources["laser"] for simulation in simulations] == [100, 1]


def test_arena_simulations_do_not_mutate_input_env() -> None:
    env = arena.mettagrid()
    original_laser_cost = env.game.actions.attack.consumed_resources["laser"]

    arena.simulations(env=env)

    assert env.game.actions.attack.consumed_resources["laser"] == original_laser_cost
