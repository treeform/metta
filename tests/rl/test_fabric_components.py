from __future__ import annotations

import gymnasium as gym
import numpy as np
import pytest
import torch
from cortex.fabric import FabricConfig, FabricFamilyConfig
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig
from tensordict import TensorDict

from metta.agent.components.fabric import FabricTD, FabricTDConfig, TokenToFabricPorts, TokenToFabricPortsConfig
from metta.agent.policies.fabric import FabricPolicyConfig
from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _small_fabric_config() -> FabricConfig:
    return FabricConfig(
        width=4,
        height=4,
        hidden_size=8,
        local_radius=1.5,
        patch_edges_per_cell=0,
        input_band_width=1,
        output_band_width=1,
        readout_pool="mean",
        default_k=1,
        k_max=2,
        cell_arrangement="x_bands",
        families={"slstm": FabricFamilyConfig(family_type="slstm")},
        cell_mix={"slstm": 1.0},
        seed=7,
    )


def _token_env_info(*, vibe_action_names: list[str] | None = None) -> PolicyEnvInterface:
    return PolicyEnvInterface(
        obs_features=[
            ObservationFeatureSpec(id=0, name="tag", normalization=1.0),
            ObservationFeatureSpec(id=1, name="inv:hp", normalization=100.0),
        ],
        tags=[],
        action_names=["noop", "move"],
        vibe_action_names=vibe_action_names or [],
        move_energy_cost=None,
        num_agents=2,
        observation_shape=(4, 3),
        egocentric_shape=(3, 3),
        observation_kind="token",
    )


def _box_env_info(*, vibe_action_names: list[str] | None = None) -> PolicyEnvInterface:
    return PolicyEnvInterface.from_spaces(
        observation_space=gym.spaces.Box(low=-1.0, high=1.0, shape=(4,), dtype=np.float32),
        action_space=gym.spaces.Discrete(3),
        num_agents=2,
        vibe_action_names=vibe_action_names,
    )


def test_token_to_fabric_ports_masks_tokens_and_uses_fixed_port_count() -> None:
    module = TokenToFabricPorts(
        TokenToFabricPortsConfig(
            in_key="token_features",
            out_key="fabric_ports",
            feat_dim=6,
            port_count=3,
            port_dim=8,
            num_heads=2,
            num_layers=2,
        )
    )

    base = torch.randn(2, 4, 6)
    masked_variant = base.clone()
    masked_variant[:, 2:] = masked_variant[:, 2:] + 1000.0
    obs_mask = torch.tensor(
        [
            [False, False, True, True],
            [False, True, True, True],
        ],
        dtype=torch.bool,
    )

    td_a = TensorDict({"token_features": base, "obs_mask": obs_mask}, batch_size=[2])
    td_b = TensorDict({"token_features": masked_variant, "obs_mask": obs_mask}, batch_size=[2])

    out_a = module(td_a)["fabric_ports"]
    out_b = module(td_b)["fabric_ports"]

    assert out_a.shape == (2, 3, 8)
    assert torch.isfinite(out_a).all()
    torch.testing.assert_close(out_a, out_b, rtol=0.0, atol=0.0)


# Flaky in CI: https://github.com/Metta-AI/metta/actions/runs/24162028215/job/70516881328
@pytest.mark.skip(reason="Flaky test")
def test_fabric_td_packed_sequence_matches_rollout_steps() -> None:
    config = FabricTDConfig(
        in_key="fabric_ports",
        out_key="core",
        fabric=_small_fabric_config(),
        out_features=8,
        pass_state_during_training=False,
    )
    component_seq = FabricTD(config)
    component_step = FabricTD(config)
    component_step.load_state_dict(component_seq.state_dict())

    batch = 2
    bptt = 4
    port_count = int(component_seq.port_count)
    total = batch * bptt
    port_seq = torch.randn(total, port_count, component_seq.hidden_size)
    td_seq = TensorDict(
        {
            "fabric_ports": port_seq,
            "dones": torch.zeros(total, dtype=torch.float32),
            "truncateds": torch.zeros(total, dtype=torch.float32),
            "agent_slot_ids": torch.tensor([[0], [0], [0], [0], [1], [1], [1], [1]], dtype=torch.long),
            "row_id": torch.tensor([0, 0, 0, 0, 1, 1, 1, 1], dtype=torch.long),
            "t_in_row": torch.tensor([0, 1, 2, 3, 0, 1, 2, 3], dtype=torch.long),
            "batch": torch.full((total,), batch, dtype=torch.long),
            "bptt": torch.full((total,), bptt, dtype=torch.long),
        },
        batch_size=[total],
    )

    out_seq = component_seq(td_seq.clone())["core"]

    port_seq_bt = port_seq.view(batch, bptt, port_count, component_seq.hidden_size)
    step_outputs = []
    for step_idx in range(bptt):
        td_step = TensorDict(
            {
                "fabric_ports": port_seq_bt[:, step_idx],
                "dones": torch.zeros(batch, dtype=torch.float32),
                "truncateds": torch.zeros(batch, dtype=torch.float32),
                "agent_slot_ids": torch.tensor([[0], [1]], dtype=torch.long),
                "row_id": torch.tensor([0, 1], dtype=torch.long),
                "t_in_row": torch.full((batch,), step_idx, dtype=torch.long),
                "batch": torch.full((batch,), batch, dtype=torch.long),
                "bptt": torch.ones(batch, dtype=torch.long),
            },
            batch_size=[batch],
        )
        step_outputs.append(component_step(td_step)["core"])

    out_step = torch.stack(step_outputs, dim=1).reshape(total, -1)
    torch.testing.assert_close(out_seq, out_step, rtol=0.0, atol=0.0)


def test_fabric_td_rollout_done_step_does_not_carry_state_forward() -> None:
    component = FabricTD(
        FabricTDConfig(
            in_key="fabric_ports",
            out_key="core",
            fabric=_small_fabric_config(),
            out_features=8,
            pass_state_during_training=False,
        )
    )
    td_done = TensorDict(
        {
            "fabric_ports": torch.randn(1, component.port_count, component.hidden_size),
            "dones": torch.tensor([1.0]),
            "truncateds": torch.tensor([0.0]),
            "agent_slot_ids": torch.tensor([[0]], dtype=torch.long),
            "row_id": torch.tensor([0], dtype=torch.long),
            "t_in_row": torch.tensor([0], dtype=torch.long),
            "batch": torch.ones(1, dtype=torch.long),
            "bptt": torch.ones(1, dtype=torch.long),
        },
        batch_size=[1],
    )

    component(td_done)

    assert component._rollout_current_state is not None
    assert torch.equal(
        component._rollout_current_state["cells"],
        torch.zeros_like(component._rollout_current_state["cells"]),
    )


def test_fabric_policy_supports_box_obs_and_vibe_head() -> None:
    env_info = _box_env_info(vibe_action_names=["change_vibe_default", "change_vibe_focus"])
    policy = FabricPolicyConfig(
        fabric=_small_fabric_config(),
        box_feature_extractor=BoxMLPFeatureExtractorConfig(hidden_features=[16], output_dim=16),
        core_out=16,
        actor_hidden=16,
        critic_hidden=16,
    ).make_policy(env_info)
    policy.initialize_to_environment(env_info, torch.device("cpu"))

    batch = 2
    td = TensorDict(
        {
            "env_obs": torch.randn(batch, 4, dtype=torch.float32),
            "dones": torch.zeros(batch, dtype=torch.float32),
            "truncateds": torch.zeros(batch, dtype=torch.float32),
            "agent_slot_ids": torch.tensor([[0], [1]], dtype=torch.long),
            "row_id": torch.tensor([0, 1], dtype=torch.long),
            "t_in_row": torch.zeros(batch, dtype=torch.long),
            "batch": torch.full((batch,), batch, dtype=torch.long),
            "bptt": torch.ones(batch, dtype=torch.long),
        },
        batch_size=[batch],
    )

    out = policy(td)
    assert out["logits"].shape == (batch, 3)
    assert out["vibe_logits"].shape == (batch, 2)
    assert out["actions"].shape == (batch,)
    assert out["vibe_actions"].shape == (batch,)
    assert out["values"].shape == (batch,)


def test_fabric_policy_supports_token_observations() -> None:
    env_info = _token_env_info()
    policy = FabricPolicyConfig(
        fabric=_small_fabric_config(),
        core_out=16,
        actor_hidden=16,
        critic_hidden=16,
    ).make_policy(env_info)
    policy.initialize_to_environment(env_info, torch.device("cpu"))

    env_obs = torch.tensor(
        [
            [[0, 0, 1], [1, 1, 25], [255, 255, 255], [255, 255, 255]],
            [[0, 1, 10], [2, 0, 1], [3, 1, 5], [255, 255, 255]],
        ],
        dtype=torch.uint8,
    )
    batch = int(env_obs.shape[0])
    td = TensorDict(
        {
            "env_obs": env_obs,
            "dones": torch.zeros(batch, dtype=torch.float32),
            "truncateds": torch.zeros(batch, dtype=torch.float32),
            "agent_slot_ids": torch.tensor([[0], [1]], dtype=torch.long),
            "row_id": torch.tensor([0, 1], dtype=torch.long),
            "t_in_row": torch.zeros(batch, dtype=torch.long),
            "batch": torch.full((batch,), batch, dtype=torch.long),
            "bptt": torch.ones(batch, dtype=torch.long),
        },
        batch_size=[batch],
    )

    out = policy(td)
    assert out["logits"].shape == (batch, 2)
    assert out["actions"].shape == (batch,)
    assert out["values"].shape == (batch,)
