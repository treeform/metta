"""Tests for agent-level config transforms (RoleAssignment, RoleConditionalReward, AgentResourceLimits)."""

from __future__ import annotations

import random

import pytest

from metta.rl.curriculum.config_transform import (
    AgentResourceLimitsTransform,
    RoleAssignmentTransform,
    RoleConditionalRewardTransform,
)
from mettagrid.builder.envs import make_arena
from mettagrid.config.game_value import inv
from mettagrid.config.mettagrid_config import GridObjectConfig, MettaGridConfig, ResourceLimitsConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _make_8_agent_config() -> MettaGridConfig:
    """Create a minimal 8-agent MettaGridConfig with per-agent configs."""
    cfg = make_arena(num_agents=8)
    # Populate per-agent configs from the template if not already set.
    if not cfg.game.agents:
        cfg.game.agents = [cfg.game.agent.model_copy(deep=True) for _ in range(8)]
    return cfg


class TestRoleAssignmentTransform:
    def test_assigns_role_ids_in_range(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0, 0, 0]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 4))

        for i in range(4):
            assert result.game.agents[i].inventory.initial["role_id"] == 0

    def test_does_not_modify_agents_outside_range(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[1, 1, 1, 1]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(4, 8))

        # Agents 0-3 should not have role_id set
        for i in range(4):
            assert "role_id" not in result.game.agents[i].inventory.initial

    def test_adds_role_id_resource(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 2))

        assert "role_id" in result.game.resource_names

    def test_adds_role_id_observation(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 2))

        assert result.game.obs.global_obs.obs["inv:own:role_id"] == inv("agent.role_id")

    def test_role_id_observation_remains_compatible_with_policy_env_interface(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 2))
        pei = PolicyEnvInterface.from_mg_cfg(result)

        assert "inv:own:role_id" in result.game.obs.global_obs.obs
        assert any(feature.name == "inv:own:role_id" for feature in pei.obs_features)

    def test_disables_change_vibe(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 1))

        assert result.game.actions.change_vibe.enabled is False

    def test_sets_vibe_for_known_roles(self):
        cfg = _make_8_agent_config()
        # role_id=0 -> "miner", role_id=1 -> "aligner"
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 1]))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 2))

        vibe_names = result.game.vibe_names
        if "miner" in vibe_names:
            assert result.game.agents[0].vibe == vibe_names.index("miner")
        if "aligner" in vibe_names:
            assert result.game.agents[1].vibe == vibe_names.index("aligner")

    def test_mismatched_range_and_role_ids_raises(self):
        cfg = _make_8_agent_config()
        transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0]))
        rng = random.Random(42)

        with pytest.raises(ValueError, match="agent_range has 4 agents"):
            transform.apply(cfg, rng, agent_range=range(0, 4))

    def test_config_create_roundtrip(self):
        config = RoleAssignmentTransform.Config(role_ids=[0, 1, 2])
        transform = config.create()
        assert isinstance(transform, RoleAssignmentTransform)


class TestRoleConditionalRewardTransform:
    def test_applies_role_conditional_rewards(self):
        cfg = _make_8_agent_config()
        # First assign roles so role_conditional has something to key off
        role_transform = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0, 0, 0]))
        rng = random.Random(42)
        cfg = role_transform.apply(cfg, rng, agent_range=range(0, 4))

        reward_transform = RoleConditionalRewardTransform(RoleConditionalRewardTransform.Config())
        result = reward_transform.apply(cfg, rng, agent_range=range(0, 4))

        # role_conditional should have modified rewards for agents with role_id set
        # At minimum, the agents should have rewards populated by the variant
        assert result.game.agents[0].rewards  # miner role should have rewards

    def test_config_create_roundtrip(self):
        config = RoleConditionalRewardTransform.Config()
        transform = config.create()
        assert isinstance(transform, RoleConditionalRewardTransform)


class TestAgentResourceLimitsTransform:
    def test_sets_resource_limits_in_range(self):
        cfg = _make_8_agent_config()
        # Ensure agents have the "heart" resource limit
        for agent in cfg.game.agents:
            agent.inventory.limits["heart"] = ResourceLimitsConfig(resources=["heart"], base=0, max=100)

        transform = AgentResourceLimitsTransform(AgentResourceLimitsTransform.Config(resource_limits={"heart": 3}))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(4, 8))

        # Agents 4-7 should have heart limit = 3
        for i in range(4, 8):
            assert result.game.agents[i].inventory.limits["heart"].max == 3

        # Agents 0-3 should retain original limit
        for i in range(4):
            assert result.game.agents[i].inventory.limits["heart"].max == 100

    def test_creates_resource_limit_if_missing(self):
        cfg = _make_8_agent_config()
        transform = AgentResourceLimitsTransform(AgentResourceLimitsTransform.Config(resource_limits={"heart": 5}))
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 2))

        for i in range(2):
            assert result.game.agents[i].inventory.limits["heart"].max == 5

    def test_applies_object_overrides(self):
        cfg = _make_8_agent_config()
        # Add a hub object to the config
        cfg.game.objects["cogs:hub"] = GridObjectConfig(name="hub")

        transform = AgentResourceLimitsTransform(
            AgentResourceLimitsTransform.Config(
                object_overrides={":hub": {"heart": 120}},
            )
        )
        rng = random.Random(42)

        result = transform.apply(cfg, rng, agent_range=range(0, 4))

        assert result.game.objects["cogs:hub"].inventory.initial["heart"] == 120

    def test_config_create_roundtrip(self):
        config = AgentResourceLimitsTransform.Config(
            resource_limits={"heart": 3},
            object_overrides={":hub": {"heart": 120}},
        )
        transform = config.create()
        assert isinstance(transform, AgentResourceLimitsTransform)


class TestAgentTransformComposition:
    """Integration test: apply miner transforms to [0:4] and aligner transforms to [4:8]."""

    def test_full_miner_aligner_composition(self):
        cfg = _make_8_agent_config()
        rng = random.Random(42)

        # Miner slice: agents 0-3 get role_id=0, role_conditional rewards
        miner_role = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[0, 0, 0, 0]))
        cfg = miner_role.apply(cfg, rng, agent_range=range(0, 4))

        # Aligner slice: agents 4-7 get role_id=1, role_conditional rewards, resource limits
        aligner_role = RoleAssignmentTransform(RoleAssignmentTransform.Config(role_ids=[1, 1, 1, 1]))
        cfg = aligner_role.apply(cfg, rng, agent_range=range(4, 8))

        # Apply role_conditional rewards (operates on full config)
        reward_transform = RoleConditionalRewardTransform(RoleConditionalRewardTransform.Config())
        cfg = reward_transform.apply(cfg, rng, agent_range=range(0, 4))
        cfg = reward_transform.apply(cfg, rng, agent_range=range(4, 8))

        # Aligner resource limits (only agents 4-7)
        limits_transform = AgentResourceLimitsTransform(
            AgentResourceLimitsTransform.Config(
                resource_limits={"heart": 3},
                object_overrides={":hub": {"heart": 120}},
            )
        )
        cfg = limits_transform.apply(cfg, rng, agent_range=range(4, 8))

        # Verify miners (agents 0-3) have role_id=0
        for i in range(4):
            assert cfg.game.agents[i].inventory.initial["role_id"] == 0

        # Verify aligners (agents 4-7) have role_id=1
        for i in range(4, 8):
            assert cfg.game.agents[i].inventory.initial["role_id"] == 1

        # Verify role_id is in resource_names
        assert "role_id" in cfg.game.resource_names

        # Verify change_vibe is disabled
        assert cfg.game.actions.change_vibe.enabled is False

        # Verify aligner agents have heart limit = 3 if the limit was created
        for i in range(4, 8):
            assert cfg.game.agents[i].inventory.limits["heart"].max == 3

        # Verify miners don't have the heart limit override
        for i in range(4):
            if "heart" in cfg.game.agents[i].inventory.limits:
                assert cfg.game.agents[i].inventory.limits["heart"].max != 3
