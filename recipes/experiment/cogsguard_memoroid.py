from __future__ import annotations

import math
import os
from typing import Optional, Sequence

from cortex import RoutedAdapterConfig
from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policies.memoroid import MemoroidPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum import CurriculumConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_STEPS,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
    evaluate,
    make_curriculum,
    make_env,
    play,
    replay,
    simulations,
)
from recipes.experiment.cogsguard import train as base_train


def _apply_decision_gate(
    tool: tools.TrainTool,
    *,
    decision_gate_steps: int | None,
    stop_after_decision_gate: bool,
) -> None:
    if decision_gate_steps is None:
        return
    if decision_gate_steps <= 0:
        raise ValueError("decision_gate_steps must be > 0")

    world_size = max(1, int(os.environ.get("WORLD_SIZE", "1"))) if tool.trainer.scale_batches_by_world_size else 1
    steps_per_epoch = tool.trainer.batch_size * world_size
    gate_epoch_interval = max(1, math.ceil(decision_gate_steps / steps_per_epoch))

    if tool.evaluator.epoch_interval <= 0 or tool.evaluator.epoch_interval > gate_epoch_interval:
        tool.evaluator.epoch_interval = gate_epoch_interval
    if tool.checkpointer.epoch_interval <= 0 or tool.checkpointer.epoch_interval > gate_epoch_interval:
        tool.checkpointer.epoch_interval = gate_epoch_interval
    tool.wandb_aborter.epoch_interval = 1

    if stop_after_decision_gate:
        tool.trainer.total_timesteps = min(tool.trainer.total_timesteps, decision_gate_steps)


def _apply_memoroid_optimizer_defaults(tool: tools.TrainTool) -> None:
    # The base Cogsguard recipe uses adapter-sweep optimizer settings that train the default
    # Cortex stack well, but they over-regularize the lighter memoroid hybrid and stall early learning.
    tool.trainer.optimizer.weight_decay = 0.01
    tool.trainer.optimizer.momentum = 0.9
    tool.trainer.optimizer.eps = 5.0833278919526e-07
    tool.trainer.optimizer.warmup_steps = 1000
    # Preserve the original memoroid checkpoint cadence after cogsguard's base recipe
    # increased the default interval to 100 epochs.
    if tool.checkpointer.epoch_interval <= 0 or tool.checkpointer.epoch_interval > 30:
        tool.checkpointer.epoch_interval = 30


def train(
    *,
    policy_architecture: PolicyArchitecture | None = None,
    total_timesteps: int | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    teacher: TeacherConfig | dict[str, object] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    sweep_mode: bool = False,
    routed_adapter: RoutedAdapterConfig | dict[str, object] | None = None,
    decision_gate_steps: int | None = None,
    stop_after_decision_gate: bool = False,
) -> tools.TrainTool:
    if policy_architecture is None:
        policy_architecture = MemoroidPolicyConfig(
            actor_hidden=128,
            critic_hidden=256,
            feature_extractor=BoxCNNFeatureExtractorConfig(output_dim=64),
        )
    if isinstance(teacher, dict):
        teacher = TeacherConfig.model_validate(teacher)
    if event_profiles is not None:
        event_profiles = [
            profile if isinstance(profile, EventProfile) else EventProfile(**profile) for profile in event_profiles
        ]
    if isinstance(routed_adapter, dict):
        if routed_adapter.get("enabled") is False:
            routed_adapter = None
        else:
            routed_adapter = RoutedAdapterConfig.model_validate(routed_adapter)

    tool = base_train(
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=teacher,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
        sweep_mode=sweep_mode,
        routed_adapter=routed_adapter,
    )
    if total_timesteps is not None:
        tool.trainer.total_timesteps = total_timesteps
    _apply_memoroid_optimizer_defaults(tool)
    _apply_decision_gate(
        tool,
        decision_gate_steps=decision_gate_steps,
        stop_after_decision_gate=stop_after_decision_gate,
    )
    return tool


__all__ = [
    "make_env",
    "make_curriculum",
    "simulations",
    "play",
    "replay",
    "evaluate",
    "train",
]
