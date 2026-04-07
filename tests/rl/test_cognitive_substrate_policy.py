from __future__ import annotations

import pytest
import torch
import torch._dynamo
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig
from tensordict import TensorDict

from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env


def _make_metadata(*, batch_size: int, bptt_horizon: int, device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
    total = batch_size * bptt_horizon
    batch = torch.full((total,), batch_size, dtype=torch.long, device=device)
    bptt = torch.full((total,), bptt_horizon, dtype=torch.long, device=device)
    return batch, bptt


def _make_env_info():
    return inspect_external_env(ExternalEnvironmentConfig(api="gymnasium", env_id="CartPole-v1")).policy_env_info


def _make_policy() -> tuple[object, object]:
    env_info = _make_env_info()
    cfg = CognitiveSubstratePolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=64, hidden_features=[96]),
        pass_state_during_training=True,
        actor_hidden=128,
        critic_hidden=128,
        latent_dim=32,
        predictive_hidden=64,
        predictive_horizon=2,
        action_embed_dim=32,
        phi_dim=24,
        sf_hidden=64,
        substrate_num_layers=3,
        substrate_num_inner_steps=4,
        substrate_periods=[1, 2, 4],
        substrate_compile=False,
    )
    policy = cfg.make_policy(env_info)
    policy.initialize_to_environment(env_info, torch.device("cpu"))
    return policy, env_info


def _make_policy_from_config(cfg: CognitiveSubstratePolicyConfig) -> tuple[object, object]:
    env_info = _make_env_info()
    policy = cfg.make_policy(env_info)
    policy.initialize_to_environment(env_info, torch.device("cpu"))
    return policy, env_info


def test_cognitive_substrate_policy_forward_rollout_and_training() -> None:
    torch._dynamo.config.suppress_errors = True
    policy, env_info = _make_policy()

    device = torch.device("cpu")

    batch_size = 4
    rollout_tt = 1
    total = batch_size * rollout_tt
    batch, bptt = _make_metadata(batch_size=batch_size, bptt_horizon=rollout_tt, device=device)
    obs = torch.randn(total, *env_info.observation_shape, dtype=torch.float32, device=device)
    td = TensorDict(
        {
            "env_obs": obs,
            "dones": torch.zeros((total,), dtype=torch.float32, device=device),
            "truncateds": torch.zeros((total,), dtype=torch.float32, device=device),
            "agent_slot_ids": torch.arange(batch_size, dtype=torch.long, device=device).view(batch_size, 1),
            "row_id": torch.arange(total, dtype=torch.long, device=device),
            "t_in_row": torch.zeros((total,), dtype=torch.long, device=device),
            "batch": batch,
            "bptt": bptt,
        },
        batch_size=[total],
        device=device,
    )

    rollout_out = policy(td)
    assert rollout_out["cognitive_substrate_rl_state"].shape == (batch_size, 64)
    assert rollout_out["cognitive_substrate_pred_state"].shape == (batch_size, 64)
    assert rollout_out["cognitive_substrate_sf_state"].shape == (batch_size, 64)
    assert rollout_out["cognitive_substrate_z"].shape == (batch_size, 32)
    assert rollout_out["cognitive_substrate_phi"].shape == (batch_size, 24)
    assert rollout_out["cognitive_substrate_psi"].shape == (batch_size, 24)
    assert rollout_out["cognitive_substrate_h"].shape == (batch_size, 24)
    assert rollout_out["cognitive_substrate_pred_next_psi"].shape == (batch_size, 24)
    assert policy.successor_box is not None
    pred_next_psi = policy.successor_box.predict_next_psi(
        rollout_out["cognitive_substrate_sf_state"],
        [rollout_out["actions"]],
    )
    assert pred_next_psi.shape == (batch_size, 24)
    torch.testing.assert_close(rollout_out["cognitive_substrate_pred_next_psi"], pred_next_psi)
    assert rollout_out["logits"].shape == (batch_size, int(env_info.action_space.n))
    assert rollout_out["values"].shape == (batch_size,)
    assert rollout_out["h_values"].shape == (batch_size,)
    assert rollout_out["actions"].shape == (batch_size,)
    assert rollout_out["act_log_prob"].shape == (batch_size,)

    batch_size = 2
    train_tt = 3
    total = batch_size * train_tt
    batch, bptt = _make_metadata(batch_size=batch_size, bptt_horizon=train_tt, device=device)
    obs_train = torch.randn(total, *env_info.observation_shape, dtype=torch.float32, device=device)
    td_train = TensorDict(
        {
            "env_obs": obs_train,
            "dones": torch.zeros((total,), dtype=torch.float32, device=device),
            "truncateds": torch.zeros((total,), dtype=torch.float32, device=device),
            "agent_slot_ids": torch.zeros((total, 1), dtype=torch.long, device=device),
            "row_id": torch.arange(total, dtype=torch.long, device=device),
            "t_in_row": torch.zeros((total,), dtype=torch.long, device=device),
            "batch": batch,
            "bptt": bptt,
        },
        batch_size=[total],
        device=device,
    )
    actions = torch.zeros((total,), dtype=torch.long, device=device)
    train_out = policy(td_train, action=actions)

    assert train_out["logits"].shape == (total, int(env_info.action_space.n))
    assert train_out["values"].shape == (total,)
    assert train_out["h_values"].shape == (total,)
    assert train_out["act_log_prob"].shape == (total,)
    assert train_out["entropy"].shape == (total,)
    assert train_out["cognitive_substrate_pred_next_psi"].shape == (total, 24)
    assert train_out["cognitive_substrate_pred_latents"].shape == (total, 2, 32)
    assert train_out["cognitive_substrate_pred_rewards"].shape == (total, 2)
    assert train_out["cognitive_substrate_pred_values"].shape == (total, 2)
    assert train_out["cognitive_substrate_pred_action_head_logits_0"].shape == (total, 2, int(env_info.action_space.n))


def test_cognitive_substrate_policy_respects_detached_sf_mode() -> None:
    policy, env_info = _make_policy()
    policy.config.enable_sf_coupling = False

    batch_size = 2
    train_tt = 2
    device = torch.device("cpu")
    total = batch_size * train_tt
    batch, bptt = _make_metadata(batch_size=batch_size, bptt_horizon=train_tt, device=device)
    obs = torch.randn(total, *env_info.observation_shape, dtype=torch.float32, device=device)
    td = TensorDict(
        {
            "env_obs": obs,
            "dones": torch.zeros((total,), dtype=torch.float32, device=device),
            "truncateds": torch.zeros((total,), dtype=torch.float32, device=device),
            "agent_slot_ids": torch.zeros((total, 1), dtype=torch.long, device=device),
            "row_id": torch.arange(total, dtype=torch.long, device=device),
            "t_in_row": torch.zeros((total,), dtype=torch.long, device=device),
            "batch": batch,
            "bptt": bptt,
        },
        batch_size=[total],
        device=device,
    )

    out = policy(td, action=torch.zeros((total,), dtype=torch.long, device=device))
    assert out["cognitive_substrate_phi"].shape[-1] == 24
    assert out["cognitive_substrate_psi"].shape[-1] == 24


def test_cognitive_substrate_policy_rl_only_toggle_skips_predictive_and_successor_outputs() -> None:
    cfg = CognitiveSubstratePolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=32, hidden_features=[]),
        enable_predictive=False,
        enable_successor=False,
        enable_intrinsic_reward=False,
        substrate_num_layers=2,
        substrate_num_inner_steps=2,
        substrate_periods=[1, 2],
        substrate_compile=False,
    )
    policy, env_info = _make_policy_from_config(cfg)
    assert policy.predictive_box is None
    assert policy.successor_box is None

    device = torch.device("cpu")
    batch_size = 3
    total = batch_size
    batch, bptt = _make_metadata(batch_size=batch_size, bptt_horizon=1, device=device)
    td = TensorDict(
        {
            "env_obs": torch.randn(total, *env_info.observation_shape, dtype=torch.float32, device=device),
            "dones": torch.zeros((total,), dtype=torch.float32, device=device),
            "truncateds": torch.zeros((total,), dtype=torch.float32, device=device),
            "agent_slot_ids": torch.arange(batch_size, dtype=torch.long, device=device).view(batch_size, 1),
            "row_id": torch.arange(total, dtype=torch.long, device=device),
            "t_in_row": torch.zeros((total,), dtype=torch.long, device=device),
            "batch": batch,
            "bptt": bptt,
        },
        batch_size=[total],
        device=device,
    )

    out = policy(td)
    assert "cognitive_substrate_z" not in out
    assert "cognitive_substrate_phi" not in out
    assert "cognitive_substrate_psi" not in out
    assert "cognitive_substrate_pred_latents" not in out
    assert out["logits"].shape == (batch_size, int(env_info.action_space.n))


def test_cognitive_substrate_policy_predictive_only_toggle_skips_successor_outputs() -> None:
    cfg = CognitiveSubstratePolicyConfig(
        feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=32, hidden_features=[]),
        enable_predictive=True,
        enable_successor=False,
        enable_intrinsic_reward=False,
        predictive_horizon=2,
        substrate_num_layers=2,
        substrate_num_inner_steps=2,
        substrate_periods=[1, 2],
        substrate_compile=False,
    )
    policy, env_info = _make_policy_from_config(cfg)
    assert policy.predictive_box is not None
    assert policy.successor_box is None

    device = torch.device("cpu")
    batch_size = 2
    time_steps = 2
    total = batch_size * time_steps
    batch, bptt = _make_metadata(batch_size=batch_size, bptt_horizon=time_steps, device=device)
    td = TensorDict(
        {
            "env_obs": torch.randn(total, *env_info.observation_shape, dtype=torch.float32, device=device),
            "dones": torch.zeros((total,), dtype=torch.float32, device=device),
            "truncateds": torch.zeros((total,), dtype=torch.float32, device=device),
            "agent_slot_ids": torch.zeros((total, 1), dtype=torch.long, device=device),
            "row_id": torch.arange(total, dtype=torch.long, device=device),
            "t_in_row": torch.zeros((total,), dtype=torch.long, device=device),
            "batch": batch,
            "bptt": bptt,
        },
        batch_size=[total],
        device=device,
    )

    out = policy(td, action=torch.zeros((total,), dtype=torch.long, device=device))
    assert "cognitive_substrate_z" in out
    assert "cognitive_substrate_pred_latents" in out
    assert "cognitive_substrate_phi" not in out
    assert "cognitive_substrate_psi" not in out


def test_cognitive_substrate_policy_config_validates_high_level_toggles() -> None:
    with pytest.raises(ValueError, match="enable_successor=True requires enable_predictive=True"):
        CognitiveSubstratePolicyConfig(enable_predictive=False, enable_successor=True)

    with pytest.raises(ValueError, match="enable_intrinsic_reward=True requires enable_successor=True"):
        CognitiveSubstratePolicyConfig(enable_successor=False, enable_intrinsic_reward=True)

    with pytest.raises(ValueError, match="enable_sf_coupling=True requires enable_successor=True"):
        CognitiveSubstratePolicyConfig(enable_successor=False, enable_intrinsic_reward=False, enable_sf_coupling=True)
