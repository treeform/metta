from __future__ import annotations

from typing import Iterable, Sequence

import metta.rl.curriculum as cc
from metta.rl.curriculum.curriculum import CurriculumConfig
from mettagrid.config.mettagrid_config import MettaGridConfig

ROLE_CONDITIONAL_ROLE_NAMES = frozenset({"miner", "aligner", "scrambler", "scout"})


def modulo_role_assignments(*, num_agents: int, role_names: Sequence[str]) -> tuple[str, ...]:
    if not role_names:
        raise ValueError("role_names must be non-empty")
    return tuple(role_names[agent_index % len(role_names)] for agent_index in range(num_agents))


def role_assignments_from_slices(
    *,
    num_agents: int,
    slice_roles: Iterable[tuple[tuple[int, ...], str]],
) -> tuple[str, ...]:
    role_names_by_agent: list[str | None] = [None] * num_agents
    for agent_indices, role_name in slice_roles:
        if not role_name:
            raise ValueError("slice role names must be non-empty")
        for agent_index in agent_indices:
            if agent_index < 0 or agent_index >= num_agents:
                raise ValueError(f"Slice agent index {agent_index} is out of range for num_agents={num_agents}")
            existing_role_name = role_names_by_agent[agent_index]
            if existing_role_name is not None:
                raise ValueError(f"Agent {agent_index} is assigned multiple roles ({existing_role_name}, {role_name})")
            role_names_by_agent[agent_index] = role_name
    missing_agent_indices = [
        agent_index for agent_index, role_name in enumerate(role_names_by_agent) if role_name is None
    ]
    if missing_agent_indices:
        raise ValueError(f"Slice roles must cover all agents exactly, missing {missing_agent_indices}")
    return tuple(role_name for role_name in role_names_by_agent if role_name is not None)


def apply_fixed_role_vibes(env: MettaGridConfig, role_names_by_agent: Sequence[str]) -> None:
    if not env.game.agents:
        raise ValueError("role-conditioned recipes require env.game.agents (per-agent configs)")
    if len(env.game.agents) != len(role_names_by_agent):
        raise ValueError(
            f"Expected one role per agent, got {len(role_names_by_agent)} roles for {len(env.game.agents)} agents"
        )

    env.game.actions.change_vibe.enabled = False
    env.game.actions.change_vibe.vibes = []
    vibe_id_by_name = {name: idx for idx, name in enumerate(env.game.vibe_names)}
    missing_vibes = [role_name for role_name in set(role_names_by_agent) if role_name not in vibe_id_by_name]
    if missing_vibes:
        raise ValueError(
            f"Missing role vibe(s) in env.game.vibe_names: {missing_vibes}. "
            "Expected role names to be present as vibe names."
        )

    for agent_cfg, role_name in zip(env.game.agents, role_names_by_agent, strict=True):
        agent_cfg.vibe = vibe_id_by_name[role_name]


def apply_fixed_role_vibes_to_curriculum(curriculum: CurriculumConfig, role_names_by_agent: Sequence[str]) -> None:
    cc.visit_task_generator_mg_configs(
        curriculum.task_generator,
        lambda env: apply_fixed_role_vibes(env, role_names_by_agent),
    )
