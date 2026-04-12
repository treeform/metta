from __future__ import annotations

import metta.rl.curriculum as cc
import metta.tools as tools
from metta.agent.policies.puffer_default import PufferDefaultConfig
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


def test_miner_entrypoint_accepts_semantic_variant_specs() -> None:
    tool = cogsguard.miner(variants='["no_objective","miner","no_clips",{"name":"heart","limit":9}]')
    train_env = _collect_training_env(tool)

    assert {agent.inventory.limits["heart"].base for agent in train_env.game.agents} == {9}
    assert tool.stats_reporter.progress_metric == "env_per_label_rewards/cogsguard_machina_1.basic.no_objective.miner"
    assert tool.stats_reporter.progress_metric_label == "no_objective.miner"


def test_role_entrypoints_accept_policy_architecture_spec_strings() -> None:
    spec = "metta.agent.policies.puffer_default.PufferDefaultConfig(hidden_size=64)"

    for factory_name in ("miner", "aligner", "scout", "scrambler"):
        tool = getattr(cogsguard, factory_name)(policy_architecture=spec)
        assert isinstance(tool.policy_assets["learner0"].architecture, PufferDefaultConfig)
        assert tool.policy_assets["learner0"].architecture.hidden_size == 64
