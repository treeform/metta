from __future__ import annotations

from typing import Iterable, Sequence

import metta.rl.curriculum as cc
from cogames.games.cogs_vs_clips.game.roles import ROLE_NAMES, assign_role_vibes, validate_role_name
from cogames.games.cogs_vs_clips.train.cvc_curriculum import normalize_variant_names
from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants
from metta.rl.curriculum.curriculum import CurriculumConfig
from mettagrid.config.mettagrid_config import MettaGridConfig

ROLE_CONDITIONAL_ROLE_NAMES = frozenset(ROLE_NAMES)


def modulo_role_assignments(*, num_agents: int, role_names: Sequence[str]) -> tuple[str, ...]:
    if not role_names:
        raise ValueError("role_names must be non-empty")
    validated_role_names = tuple(validate_role_name(role_name) for role_name in role_names)
    return tuple(validated_role_names[agent_index % len(validated_role_names)] for agent_index in range(num_agents))


def role_assignments_from_slices(
    *,
    num_agents: int,
    slice_roles: Iterable[tuple[tuple[int, ...], str]],
) -> tuple[str, ...]:
    role_names_by_agent: list[str | None] = [None] * num_agents
    for agent_indices, role_name in slice_roles:
        validated_role_name = validate_role_name(role_name)
        for agent_index in agent_indices:
            if agent_index < 0 or agent_index >= num_agents:
                raise ValueError(f"Slice agent index {agent_index} is out of range for num_agents={num_agents}")
            existing_role_name = role_names_by_agent[agent_index]
            if existing_role_name is not None:
                raise ValueError(
                    f"Agent {agent_index} is assigned multiple roles ({existing_role_name}, {validated_role_name})"
                )
            role_names_by_agent[agent_index] = validated_role_name
    missing_agent_indices = [
        agent_index for agent_index, role_name in enumerate(role_names_by_agent) if role_name is None
    ]
    if missing_agent_indices:
        raise ValueError(f"Slice roles must cover all agents exactly, missing {missing_agent_indices}")
    return tuple(role_name for role_name in role_names_by_agent if role_name is not None)


def normalize_role_surface_variants(variants: str | Sequence[str] | None) -> list[object]:
    normalized_variants = [variant for variant in normalize_variant_names(variants) if variant != "role_conditional"]
    if not any(variant == "no_vibes" for variant in normalized_variants):
        normalized_variants.append("no_vibes")
    return normalized_variants


def apply_role_surface(
    env: MettaGridConfig,
    role_names_by_agent: Sequence[str],
) -> None:
    if not env.game.agents:
        raise ValueError("role-conditioned recipes require env.game.agents (per-agent configs)")
    if len(env.game.agents) != len(role_names_by_agent):
        raise ValueError(
            f"Expected one role per agent, got {len(role_names_by_agent)} roles for {len(env.game.agents)} agents"
        )

    assign_role_vibes(env, role_names_by_agent)
    env.game.actions.change_vibe.enabled = False
    env.game.actions.change_vibe.vibes = []
    apply_reward_variants(env, variants=["role_conditional"])


def apply_role_surface_to_curriculum(
    curriculum: CurriculumConfig,
    role_names_by_agent: Sequence[str],
) -> None:
    cc.visit_task_generator_mg_configs(
        curriculum.task_generator,
        lambda env: apply_role_surface(env, role_names_by_agent),
    )
