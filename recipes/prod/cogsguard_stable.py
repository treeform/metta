"""Stable CogsGuard training checks built on the latest experiment recipe."""

from __future__ import annotations

import os

from devops.runners.acceptance_criterion import AcceptanceCriterion
from devops.stable.stable_check_groups import StableCheckGroup
from devops.stable.stable_tool_check_registry import stable_tool_check
from metta.rl.training.teacher import TeacherConfig
from metta.tools.train import TrainTool
from recipes.experiment import cogsguard

_CANONICAL_TOTAL_TIMESTEPS = 50_000_000_000
_STABLE_TOTAL_TIMESTEPS = 1_000_000_000
_STABLE_TIMEOUT_S = 18 * 60 * 60
_STABLE_ACCEPTANCE = [
    AcceptanceCriterion(metric="overview/sps", threshold=150_000),
    AcceptanceCriterion(metric="env_game/cogs/aligned.junction.held", threshold=1.0),
]
_SUBHO_PARITY_VARIANTS = ("no_clips", "objective_mine")


def train_teacher_baseline(total_timesteps: int = _CANONICAL_TOTAL_TIMESTEPS) -> TrainTool:
    """Canonical long teacher-supervised CogsGuard baseline."""
    tool = cogsguard.train(
        teacher=TeacherConfig(),
        variants=_SUBHO_PARITY_VARIANTS,
        layout="machina_1",
        num_agents=8,
    )
    tool.system.device = f"cuda:{os.environ.get('LOCAL_RANK', '0')}"
    tool.trainer.total_timesteps = total_timesteps
    return tool


@stable_tool_check(
    timeout_s=_STABLE_TIMEOUT_S,
    check_group=StableCheckGroup.INTERNAL_TRAINING_HEAVY,
    datadog_metric_category="training",
    remote_gpus=4,
    remote_nodes=1,
    acceptance=_STABLE_ACCEPTANCE,
)
def train_1b() -> TrainTool:
    """CogsGuard 8-cog teacher baseline - 1B timesteps."""
    return train_teacher_baseline(total_timesteps=_STABLE_TOTAL_TIMESTEPS)
