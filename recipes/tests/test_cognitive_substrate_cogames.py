from __future__ import annotations

import metta.rl.curriculum as cc
from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from metta.agent.policies.default import DefaultPolicyConfig
from recipes.experiment import cognitive_substrate_cogames as recipe


def test_train_category_uses_all_category_missions() -> None:
    tool = recipe.train(category="exploration", total_timesteps=1234)
    mission_names = {sim.name for sim in tool.evaluator.simulations}

    assert mission_names == {
        "exploration_sparse_search_easy",
        "exploration_sparse_search_medium",
        "exploration_sparse_search_hard",
    }

    labels: list[str] = []
    cc.visit_task_generator_mg_configs(
        tool.training_env.curriculum.task_generator,
        lambda env: labels.append(env.label or ""),
    )
    assert len(labels) == 3


def test_train_defaults_to_small_default_policy_baseline() -> None:
    tool = recipe.train(mission_name="memory_mystery_path_easy", total_timesteps=4321)
    architecture = tool.policy_assets["learner0"].architecture

    assert isinstance(architecture, DefaultPolicyConfig)
    assert tool.trainer.total_timesteps == 4321
    assert tool.evaluator.simulations[0].name == "memory_mystery_path_easy"


def test_train_accepts_cognitive_substrate_short_name_and_adds_losses() -> None:
    tool = recipe.train(category="memory", policy_architecture="cognitive_substrate", total_timesteps=1111)
    architecture = tool.policy_assets["learner0"].architecture
    loss_names = set(tool.trainer.losses.losses)

    assert isinstance(architecture, CognitiveSubstratePolicyConfig)
    assert "ppo_actor" in loss_names
    assert "ppo_critic" in loss_names
    assert "cognitive_substrate_predictive" in loss_names
    assert "cognitive_substrate_successor_features" in loss_names


def test_benchmark_train_tools_expose_required_ablation_arms() -> None:
    tools_by_name = recipe.benchmark_train_tools(category="planning", total_timesteps=2222)

    assert set(tools_by_name) == {
        "default_policy",
        "cognitive_substrate",
        "no_intrinsic",
        "no_successor",
        "inner_steps_1",
    }

    default_arch = tools_by_name["default_policy"].policy_assets["learner0"].architecture
    full_arch = tools_by_name["cognitive_substrate"].policy_assets["learner0"].architecture
    no_intrinsic_arch = tools_by_name["no_intrinsic"].policy_assets["learner0"].architecture
    no_successor_arch = tools_by_name["no_successor"].policy_assets["learner0"].architecture
    inner_steps_arch = tools_by_name["inner_steps_1"].policy_assets["learner0"].architecture

    assert isinstance(default_arch, DefaultPolicyConfig)
    assert isinstance(full_arch, CognitiveSubstratePolicyConfig)
    assert isinstance(no_intrinsic_arch, CognitiveSubstratePolicyConfig)
    assert isinstance(no_successor_arch, CognitiveSubstratePolicyConfig)
    assert isinstance(inner_steps_arch, CognitiveSubstratePolicyConfig)

    assert no_intrinsic_arch.enable_intrinsic_reward is False
    assert no_successor_arch.enable_successor is False
    assert no_successor_arch.enable_intrinsic_reward is False
    assert no_successor_arch.enable_sf_coupling is False
    assert inner_steps_arch.substrate_num_inner_steps == 1
