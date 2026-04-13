from __future__ import annotations

import pytest

from recipes.experiment import (
    cogsguard as base_cogsguard,
)
from recipes.experiment import (
    cogsguard_ada_world,
    cogsguard_efficientzero,
    cogsguard_fap,
    cogsguard_muesli,
    cogsguard_predictive,
    cogsguard_vic_rec_core,
)

_CANONICAL_ENTRYPOINT_MODULES = (
    cogsguard_predictive,
    cogsguard_ada_world,
    cogsguard_vic_rec_core,
    cogsguard_fap,
    cogsguard_muesli,
    cogsguard_efficientzero,
)


@pytest.mark.parametrize("module", _CANONICAL_ENTRYPOINT_MODULES)
def test_predictive_cogsguard_reuses_canonical_runtime_entrypoints(module) -> None:
    assert module.evaluate is base_cogsguard.evaluate
    assert module.play is base_cogsguard.play
    assert module.replay is base_cogsguard.replay


@pytest.mark.parametrize("module", _CANONICAL_ENTRYPOINT_MODULES)
def test_predictive_cogsguard_evaluate_honors_max_steps(module) -> None:
    tool = module.evaluate(max_steps=321)

    assert tool.simulations[0].env.game.max_steps == 321


@pytest.mark.parametrize("module", _CANONICAL_ENTRYPOINT_MODULES)
def test_predictive_cogsguard_play_honors_max_steps(module) -> None:
    tool = module.play(max_steps=322)

    assert tool.sim.env.game.max_steps == 322


@pytest.mark.parametrize("module", _CANONICAL_ENTRYPOINT_MODULES)
def test_predictive_cogsguard_replay_honors_max_steps(module) -> None:
    tool = module.replay(max_steps=323)

    assert tool.sim.env.game.max_steps == 323


@pytest.mark.parametrize(
    ("module", "loss_name", "default_attr", "mutated_field", "mutated_value"),
    [
        (cogsguard_ada_world, "ada_world", "DEFAULT_ADA_WORLD", "loss_coef", 123.0),
        (cogsguard_vic_rec_core, "vic_rec_core", "DEFAULT_VIC_REC_CORE", "loss_coef", 456.0),
        (cogsguard_fap, "future_attr_pred", "DEFAULT_FAP", "loss_coef", 654.0),
        (cogsguard_muesli, "muesli", "DEFAULT_MUESLI", "prior_forward_minibatch_size", 789),
    ],
)
def test_predictive_cogsguard_wrappers_use_fresh_default_loss_configs(
    module,
    loss_name: str,
    default_attr: str,
    mutated_field: str,
    mutated_value: float | int,
) -> None:
    first = module.train().trainer.losses[loss_name]
    setattr(first, mutated_field, mutated_value)
    second = module.train().trainer.losses[loss_name]
    default_cfg = getattr(module, default_attr)

    assert second is not first
    assert getattr(second, mutated_field) == getattr(default_cfg, mutated_field)
