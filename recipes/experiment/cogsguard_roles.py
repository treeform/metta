from __future__ import annotations

from typing import Iterable, Sequence

import metta.rl.curriculum as cc
from metta.rl.curriculum.curriculum import CurriculumConfig
from mettagrid.config.mettagrid_config import MettaGridConfig


def role_agent_indices(*, num_agents: int, role_names: Sequence[str]) -> tuple[tuple[int, ...], ...]:
    if not role_names:
        raise ValueError("role_names must be non-empty")
    return tuple(
        tuple(agent_index for agent_index in range(num_agents) if agent_index % len(role_names) == role_index)
        for role_index, _role_name in enumerate(role_names)
    )


def validate_role_agent_groups(
    *,
    num_agents: int,
    role_names: Sequence[str],
    agent_groups: Iterable[tuple[int, ...]],
) -> None:
    expected_agent_groups = set(role_agent_indices(num_agents=num_agents, role_names=role_names))
    configured_agent_groups = set(agent_groups)
    if configured_agent_groups != expected_agent_groups:
        raise ValueError(
            "Slice agent_indices must match the role groups implied by agent_id modulo role count. "
            f"expected={sorted(expected_agent_groups)} got={sorted(configured_agent_groups)}"
        )


def apply_fixed_role_vibes(env: MettaGridConfig, role_names: Sequence[str]) -> None:
    if not env.game.agents:
        raise ValueError("role-conditioned recipes require env.game.agents (per-agent configs)")
    if not role_names:
        raise ValueError("role_names must be non-empty")

    env.game.actions.change_vibe.enabled = False
    vibe_id_by_name = {name: idx for idx, name in enumerate(env.game.vibe_names)}
    missing_vibes = [role_name for role_name in role_names if role_name not in vibe_id_by_name]
    if missing_vibes:
        raise ValueError(
            f"Missing role vibe(s) in env.game.vibe_names: {missing_vibes}. "
            "Expected role names to be present as vibe names."
        )

    for agent_index, agent_cfg in enumerate(env.game.agents):
        role_name = role_names[agent_index % len(role_names)]
        agent_cfg.vibe = vibe_id_by_name[role_name]


def apply_fixed_role_vibes_to_curriculum(curriculum: CurriculumConfig, role_names: Sequence[str]) -> None:
    cc.visit_task_generator_mg_configs(curriculum.task_generator, lambda env: apply_fixed_role_vibes(env, role_names))
