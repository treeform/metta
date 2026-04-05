from __future__ import annotations

import metta.rl.curriculum as cc
import metta.tools as tools
from mettagrid.config.mettagrid_config import MettaGridConfig
from recipes.experiment import cogsguard


def _collect_training_env(tool: tools.TrainTool) -> MettaGridConfig:
    envs: list = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)
    assert envs
    return envs[0]


def _hub_heart_counts(env: MettaGridConfig) -> set[int]:
    return {obj.inventory.initial["heart"] for obj in env.game.objects.values() if obj.name == "hub"}


def test_aligner_entrypoint_uses_current_heart_and_hub_config_surface() -> None:
    tool = cogsguard.aligner()
    train_env = _collect_training_env(tool)
    eval_env = tool.evaluator.simulations[0].env

    for env in (train_env, eval_env):
        assert {agent.inventory.limits["heart"].base for agent in env.game.agents} == {3}
        assert _hub_heart_counts(env) == {120}


def test_scrambler_entrypoint_uses_current_hub_config_surface() -> None:
    tool = cogsguard.scrambler()
    train_env = _collect_training_env(tool)
    eval_env = tool.evaluator.simulations[0].env

    for env in (train_env, eval_env):
        assert _hub_heart_counts(env) == {255}
