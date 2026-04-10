from __future__ import annotations

import os

import pytest

from metta.agent.policies.fabric import FabricPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.perf.popgym_param_match import (
    count_policy_architecture_params,
    find_param_matched_popgym_baseline,
    make_semantic_popgym_baseline,
)
from metta.perf.popgym_semantic_baseline import SemanticPopgymBaselineConfig, semantic_multiscale_periods
from metta.rl.external import inspect_external_env
from recipes.external import popgym

pytestmark = pytest.mark.skipif(
    os.environ.get("CI", "").lower() == "true",
    reason="Optional POPGym param-match regression in CI",
)


def test_semantic_multiscale_periods_respect_inner_steps() -> None:
    assert semantic_multiscale_periods(num_inner_steps=1, num_layers=3) == (1, 1, 1)
    assert semantic_multiscale_periods(num_inner_steps=2, num_layers=4) == (1, 1, 1, 2)
    assert semantic_multiscale_periods(num_inner_steps=8, num_layers=4) == (1, 2, 4, 8)


def test_find_param_matched_popgym_baseline_meets_fabric_budget() -> None:
    tool = popgym.train()
    env_info = inspect_external_env(tool.training_env.external)
    fabric_params = count_policy_architecture_params(env_info.policy_env_info, FabricPolicyConfig())
    match = find_param_matched_popgym_baseline(
        env_info.policy_env_info,
        target_total_params=fabric_params.total,
        baseline_kind="semantic_multiscale",
        num_inner_steps=2,
        output_dims=range(16, 129, 16),
        num_layers_options=(2, 3),
        actor_multipliers=(1, 2),
        critic_multipliers=(2, 4),
    )

    assert match.params.total >= fabric_params.total
    assert isinstance(match.architecture, SemanticPopgymBaselineConfig)
    assert match.baseline_kind == "semantic_multiscale"
    assert match.architecture.pass_state_during_training is True
    assert match.architecture.actor_hidden == match.actor_hidden
    assert match.architecture.critic_hidden == match.critic_hidden
    assert match.architecture.feature_extractor.output_dim == match.output_dim
    assert match.architecture.multiscale_stack_cfg.num_inner_steps == 2
    assert len(match.architecture.multiscale_stack_cfg.layers) == match.num_layers
    assert match.architecture.multiscale_stack_cfg.splits == ["policy"]


def test_find_param_matched_popgym_baseline_prefers_smallest_viable_candidate() -> None:
    tool = popgym.train()
    env_info = inspect_external_env(tool.training_env.external)
    target_total_params = 200_000
    match = find_param_matched_popgym_baseline(
        env_info.policy_env_info,
        target_total_params=target_total_params,
        baseline_kind="semantic_multiscale",
        num_inner_steps=2,
        output_dims=range(16, 129, 16),
        num_layers_options=(2, 3),
        actor_multipliers=(1, 2),
        critic_multipliers=(2, 4),
    )

    assert match.params.total >= target_total_params
    for num_layers in (2, 3):
        for output_dim in range(16, 129, 16):
            for actor_multiplier in (1, 2):
                for critic_multiplier in (2, 4):
                    actor_hidden = output_dim * actor_multiplier
                    critic_hidden = output_dim * critic_multiplier
                    if critic_hidden < actor_hidden:
                        continue
                    candidate = make_semantic_popgym_baseline(
                        output_dim,
                        actor_hidden=actor_hidden,
                        critic_hidden=critic_hidden,
                        num_layers=num_layers,
                        num_inner_steps=2,
                    )
                    candidate_params = count_policy_architecture_params(env_info.policy_env_info, candidate)
                    if candidate_params.total >= target_total_params:
                        assert candidate_params.total >= match.params.total


def test_find_param_matched_default_stack_baseline_is_the_default() -> None:
    tool = popgym.train()
    env_info = inspect_external_env(tool.training_env.external)
    target_total_params = 200_000
    match = find_param_matched_popgym_baseline(
        env_info.policy_env_info,
        target_total_params=target_total_params,
        num_layers_options=(1,),
        output_dims=range(16, 129, 16),
        actor_multipliers=(1, 2),
        critic_multipliers=(2, 4),
    )

    assert match.params.total >= target_total_params
    assert match.baseline_kind == "default_stack"
    assert match.num_layers == 1
    assert match.num_inner_steps == 1
    assert match.architecture.actor_hidden == match.actor_hidden
    assert match.architecture.critic_hidden == match.critic_hidden


def test_semantic_baseline_freezes_unused_trunk_norm_when_reading_split_output() -> None:
    tool = popgym.train(policy_architecture=popgym.FABRIC_MATCHED_SEMANTIC_BASELINE)
    env_info = inspect_external_env(tool.training_env.external)
    architecture = tool.policy_assets["learner0"].architecture

    assert isinstance(architecture, SemanticPopgymBaselineConfig)
    policy = architecture.make_policy(env_info.policy_env_info)
    policy.initialize_to_environment(env_info.policy_env_info, device="cpu")

    trunk_norm_params = {
        name: param.requires_grad
        for name, param in policy.named_parameters()
        if "multiscale.func.stack.stack.trunk_norm" in name
    }
    assert trunk_norm_params
    assert set(trunk_norm_params.values()) == {False}


def test_semantic_baseline_round_trips_through_policy_spec() -> None:
    cfg = make_semantic_popgym_baseline(
        48,
        actor_hidden=48,
        critic_hidden=96,
        num_layers=2,
        num_inner_steps=2,
    )

    reconstructed = PolicyArchitecture.from_spec(cfg.to_spec())

    assert isinstance(reconstructed, SemanticPopgymBaselineConfig)
    assert reconstructed.model_dump(mode="json") == cfg.model_dump(mode="json")
