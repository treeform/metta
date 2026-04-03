"""Tests for agent-level config transforms."""

from __future__ import annotations

import random

import pytest

from metta.rl.curriculum.config_transform import (
    AgentResourceLimitsTransform,
    RoleAssignmentTransform,
    RoleConditionalRewardTransform,
)
from mettagrid.builder.envs import make_arena
from mettagrid.config.mettagrid_config import GridObjectConfig, MettaGridConfig, ResourceLimitsConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _make_8_agent_config() -> MettaGridConfig:
    cfg = make_arena(num_agents=8)
    if not cfg.game.agents:
        cfg.game.agents = [cfg.game.agent.model_copy(deep=True) for _ in range(8)]
    if "miner" not in cfg.game.vibe_names:
        cfg.game.vibe_names = [*cfg.game.vibe_names, "miner", "aligner", "scrambler", "scout"]
    return cfg


class TestRoleAssignmentTransform:
    def test_assigns_role_vibes_to_selected_agents(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner"] * 4))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 2, 4, 6))
        miner_vibe = result.game.vibe_names.index("miner")

        for i in (0, 2, 4, 6):
            assert result.game.agents[i].vibe == miner_vibe

    def test_does_not_modify_agents_outside_selection(self) -> None:
        cfg = _make_8_agent_config()
        initial_vibes = [agent.vibe for agent in cfg.game.agents]
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["aligner"] * 4))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(1, 3, 5, 7))

        for i in (0, 2, 4, 6):
            assert result.game.agents[i].vibe == initial_vibes[i]

    def test_does_not_add_role_id_resource(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner", "aligner"]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 1))

        assert "role_id" not in result.game.resource_names

    def test_does_not_add_role_id_observation(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner", "aligner"]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 1))

        assert "inv:own:role_id" not in result.game.obs.global_obs.obs

    def test_role_assignment_keeps_policy_env_interface_free_of_role_id_features(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner", "aligner"]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 1))
        pei = PolicyEnvInterface.from_mg_cfg(result)

        assert "inv:own:role_id" not in result.game.obs.global_obs.obs
        assert all("role_id" not in feature.name for feature in pei.obs_features)

    def test_disables_change_vibe(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner"]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0,))

        assert result.game.actions.change_vibe.enabled is False

    def test_sets_vibe_for_known_roles(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner", "aligner"]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 1))

        assert result.game.agents[0].vibe == result.game.vibe_names.index("miner")
        assert result.game.agents[1].vibe == result.game.vibe_names.index("aligner")

    def test_missing_role_vibe_raises_clear_error(self) -> None:
        cfg = _make_8_agent_config()
        cfg.game.vibe_names = [name for name in cfg.game.vibe_names if name != "aligner"]
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner", "aligner"]))
        rng = random.Random(42)

        with pytest.raises(ValueError, match="Missing role vibe\\(s\\) in config.game.vibe_names"):
            transform.apply(cfg, rng, agent_indices=(0, 1))

    def test_mismatched_selection_and_role_names_raises(self) -> None:
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_names=["miner", "aligner"]))
        rng = random.Random(42)

        with pytest.raises(ValueError, match="agent_indices has 4 agents"):
            transform.apply(cfg, rng, agent_indices=(0, 1, 2, 3))

    def test_config_create_roundtrip(self) -> None:
        config = RoleAssignmentTransform.Config(role_names=["miner", "aligner"])
        transform = config.create()
        assert isinstance(transform, RoleAssignmentTransform)


class TestRoleConditionalRewardTransform:
    def test_applies_role_conditional_rewards(self) -> None:
        cfg = _make_8_agent_config()
        role_transform = RoleAssignmentTransform(
            RoleAssignmentTransform.Config(role_names=["miner", "miner", "miner", "miner"])
        )
        rng = random.Random(42)
        cfg = role_transform.apply(cfg, rng, agent_indices=(0, 2, 4, 6))

        reward_transform = RoleConditionalRewardTransform(RoleConditionalRewardTransform.Config())
        result = reward_transform.apply(cfg, rng, agent_indices=(0, 2, 4, 6))

        assert result.game.agents[0].rewards

    def test_config_create_roundtrip(self) -> None:
        config = RoleConditionalRewardTransform.Config()
        transform = config.create()
        assert isinstance(transform, RoleConditionalRewardTransform)


class TestAgentResourceLimitsTransform:
    def test_sets_resource_limits_in_range(self) -> None:
        cfg = _make_8_agent_config()
        for agent in cfg.game.agents:
            agent.inventory.limits["heart"] = ResourceLimitsConfig(resources=["heart"], base=0, max=100)

        transform = AgentResourceLimitsTransform(AgentResourceLimitsTransform.Config(resource_limits={"heart": 3}))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(1, 3, 5, 7))

        for i in (1, 3, 5, 7):
            assert result.game.agents[i].inventory.limits["heart"].max == 3

        for i in (0, 2, 4, 6):
            assert result.game.agents[i].inventory.limits["heart"].max == 100

    def test_creates_resource_limit_if_missing(self) -> None:
        cfg = _make_8_agent_config()
        transform = AgentResourceLimitsTransform(AgentResourceLimitsTransform.Config(resource_limits={"heart": 5}))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 2))

        for i in (0, 2):
            assert result.game.agents[i].inventory.limits["heart"].max == 5

    def test_applies_object_overrides(self) -> None:
        cfg = _make_8_agent_config()
        cfg.game.objects["cogs:hub"] = GridObjectConfig(name="hub")

        transform = AgentResourceLimitsTransform(
            AgentResourceLimitsTransform.Config(
                object_overrides={":hub": {"heart": 120}},
            )
        )
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_indices=(0, 2, 4, 6))

        assert result.game.objects["cogs:hub"].inventory.initial["heart"] == 120

    def test_config_create_roundtrip(self) -> None:
        config = AgentResourceLimitsTransform.Config(
            resource_limits={"heart": 3},
            object_overrides={":hub": {"heart": 120}},
        )
        transform = config.create()
        assert isinstance(transform, AgentResourceLimitsTransform)


class TestAgentTransformComposition:
    def test_full_miner_aligner_composition(self) -> None:
        cfg = _make_8_agent_config()
        rng = random.Random(42)

        miner_role = RoleAssignmentTransform(
            RoleAssignmentTransform.Config(role_names=["miner", "miner", "miner", "miner"])
        )
        cfg = miner_role.apply(cfg, rng, agent_indices=(0, 2, 4, 6))

        aligner_role = RoleAssignmentTransform(
            RoleAssignmentTransform.Config(role_names=["aligner", "aligner", "aligner", "aligner"])
        )
        cfg = aligner_role.apply(cfg, rng, agent_indices=(1, 3, 5, 7))

        reward_transform = RoleConditionalRewardTransform(RoleConditionalRewardTransform.Config())
        cfg = reward_transform.apply(cfg, rng, agent_indices=(0, 2, 4, 6))
        cfg = reward_transform.apply(cfg, rng, agent_indices=(1, 3, 5, 7))

        limits_transform = AgentResourceLimitsTransform(
            AgentResourceLimitsTransform.Config(
                resource_limits={"heart": 3},
                object_overrides={":hub": {"heart": 120}},
            )
        )
        cfg = limits_transform.apply(cfg, rng, agent_indices=(1, 3, 5, 7))

        miner_vibe = cfg.game.vibe_names.index("miner")
        aligner_vibe = cfg.game.vibe_names.index("aligner")
        for i in (0, 2, 4, 6):
            assert cfg.game.agents[i].vibe == miner_vibe
        for i in (1, 3, 5, 7):
            assert cfg.game.agents[i].vibe == aligner_vibe

        assert "role_id" not in cfg.game.resource_names
        assert cfg.game.actions.change_vibe.enabled is False

        for i in (1, 3, 5, 7):
            assert cfg.game.agents[i].inventory.limits["heart"].max == 3

        for i in (0, 2, 4, 6):
            if "heart" in cfg.game.agents[i].inventory.limits:
                assert cfg.game.agents[i].inventory.limits["heart"].max != 3
