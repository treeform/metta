from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

import torch
from cortex.cells import sLSTMCellConfig
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig
from pydantic import BaseModel, ConfigDict

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.perf.popgym_semantic_baseline import (
    SemanticPopgymBaselineConfig,
    make_semantic_multiscale_stack_config,
)
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


class PolicyParamCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    trainable: int


@dataclass(frozen=True)
class PopgymBaselineMatch:
    architecture: PolicyArchitecture
    baseline_kind: Literal["default_stack", "semantic_multiscale"]
    output_dim: int
    actor_hidden: int
    critic_hidden: int
    num_layers: int
    num_inner_steps: int
    params: PolicyParamCounts


def count_policy_architecture_params(
    policy_env_info: PolicyEnvInterface,
    architecture: PolicyArchitecture,
) -> PolicyParamCounts:
    policy = architecture.model_copy(deep=True).make_policy(policy_env_info)
    policy.initialize_to_environment(policy_env_info, torch.device("cpu"))
    return PolicyParamCounts(
        total=sum(param.numel() for param in policy.parameters()),
        trainable=sum(param.numel() for param in policy.parameters() if param.requires_grad),
    )


def make_scaled_popgym_baseline(
    output_dim: int,
    *,
    actor_hidden: int,
    critic_hidden: int,
) -> DefaultPolicyConfig:
    return DefaultPolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[], output_dim=output_dim),
        actor_hidden=actor_hidden,
        critic_hidden=critic_hidden,
        cortex_num_layers=1,
        cortex_cells=[sLSTMCellConfig()],
        pass_state_during_training=True,
    )


def make_semantic_popgym_baseline(
    output_dim: int,
    *,
    actor_hidden: int,
    critic_hidden: int,
    num_layers: int,
    num_inner_steps: int,
) -> SemanticPopgymBaselineConfig:
    return SemanticPopgymBaselineConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[], output_dim=output_dim),
        multiscale_stack_cfg=make_semantic_multiscale_stack_config(
            d_hidden=output_dim,
            num_inner_steps=num_inner_steps,
            num_layers=num_layers,
        ),
        actor_hidden=actor_hidden,
        critic_hidden=critic_hidden,
        pass_state_during_training=True,
    )


def find_param_matched_popgym_baseline(
    policy_env_info: PolicyEnvInterface,
    *,
    target_total_params: int,
    baseline_kind: Literal["default_stack", "semantic_multiscale"] = "default_stack",
    num_inner_steps: int = 1,
    output_dims: Iterable[int] = range(8, 257, 8),
    num_layers_options: Iterable[int] = (2, 3, 4),
    actor_multipliers: Iterable[int] = (1, 2, 4),
    critic_multipliers: Iterable[int] = (2, 4, 8),
) -> PopgymBaselineMatch:
    best_match: PopgymBaselineMatch | None = None
    layer_options = tuple(num_layers_options) if baseline_kind == "semantic_multiscale" else (1,)
    for num_layers in layer_options:
        for output_dim in output_dims:
            for actor_multiplier in actor_multipliers:
                actor_hidden = output_dim * actor_multiplier
                for critic_multiplier in critic_multipliers:
                    critic_hidden = output_dim * critic_multiplier
                    if critic_hidden < actor_hidden:
                        continue
                    if baseline_kind == "semantic_multiscale":
                        architecture = make_semantic_popgym_baseline(
                            output_dim,
                            actor_hidden=actor_hidden,
                            critic_hidden=critic_hidden,
                            num_layers=num_layers,
                            num_inner_steps=num_inner_steps,
                        )
                    else:
                        architecture = make_scaled_popgym_baseline(
                            output_dim,
                            actor_hidden=actor_hidden,
                            critic_hidden=critic_hidden,
                        )
                    params = count_policy_architecture_params(policy_env_info, architecture)
                    if params.total < target_total_params:
                        continue
                    match = PopgymBaselineMatch(
                        architecture=architecture,
                        baseline_kind=baseline_kind,
                        output_dim=output_dim,
                        actor_hidden=actor_hidden,
                        critic_hidden=critic_hidden,
                        num_layers=num_layers,
                        num_inner_steps=num_inner_steps if baseline_kind == "semantic_multiscale" else 1,
                        params=params,
                    )
                    if best_match is None or match.params.total < best_match.params.total:
                        best_match = match
    if best_match is None:
        raise ValueError(f"Could not find a POPGym baseline with at least {target_total_params} params")
    return best_match
