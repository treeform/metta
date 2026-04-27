from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import glp.ppo_critic.loss as ppo_critic_module
import pytest
import torch
from glp.core.loss import LossScalars, LossTrainInput
from glp.ppo.advantage import td_lambda_reverse_scan
from glp.ppo_critic import PPOCriticLoss, PPOCriticLossConfig
from tensordict import TensorDict


def _make_cfg(**overrides: Any) -> PPOCriticLossConfig:
    fields: dict[str, Any] = {
        "vf_clip_coef": 0.1,
        "vf_coef": 0.49657103419303894,
        "critic_update": "gtd_lambda",
        "aux_coef": 1.0,
        "beta": 1.0,
        "rho_clip": 1.0,
        "gamma": 1.0,
        "gae_lambda": 0.95,
        "vtrace_rho_clip": 1.0,
        "vtrace_c_clip": 1.0,
        "reward_centering_beta": 1e-3,
    }
    fields.update(overrides)
    return PPOCriticLossConfig(**fields)


class _PolicyRegistry:
    def __init__(self, policy: torch.nn.Module) -> None:
        self._policy = policy

    def get(self, name: str) -> torch.nn.Module:
        _ = name
        return self._policy


class _ToyPolicy(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.gtd_aux = torch.nn.Linear(3, 3)


class _Replay:
    def update(self, *_args, **_kwargs) -> None:
        return None


def _make_runtime(
    policy: torch.nn.Module,
    *,
    total_agents: int = 8,
    avg_reward: torch.Tensor | None = None,
) -> SimpleNamespace:
    if avg_reward is None:
        avg_reward = torch.full((total_agents,), torch.nan, dtype=torch.float32)
    return SimpleNamespace(
        epoch=0,
        agent_step=0,
        policy_assets=_PolicyRegistry(policy),
        total_agents=total_agents,
        avg_reward=avg_reward.clone(),
    )


def _make_step(
    *,
    train_td: TensorDict,
    minibatch_td: TensorDict,
    shared_td: TensorDict,
    indices: torch.Tensor | None,
) -> LossTrainInput:
    return LossTrainInput(
        train_td=train_td,
        minibatch_td=minibatch_td,
        shared_td=shared_td,
        scalars=LossScalars(epoch=0, agent_step=0, mb_idx=0),
        indices=indices,
    )


def _importance_sampled_delta_lambda(
    *,
    values: torch.Tensor,
    rewards: torch.Tensor,
    dones: torch.Tensor,
    truncateds: torch.Tensor | None = None,
    rho: torch.Tensor,
    gamma: float,
    gae_lambda: float,
    rho_clip: float,
) -> torch.Tensor:
    _, tt = values.shape
    delta_lambda = torch.zeros_like(values)
    if tt <= 1:
        return delta_lambda
    if truncateds is None:
        truncateds = torch.zeros_like(dones)
    terminal_next = torch.logical_or(dones[:, 1:] > 0.5, truncateds[:, 1:] > 0.5).to(dtype=values.dtype)
    mask_next = 1.0 - terminal_next
    delta = rewards[:, 1:] + gamma * mask_next * values[:, 1:] - values[:, :-1]
    rho = rho[:, :-1].clamp(max=rho_clip)
    delta_lambda[:, :-1] = td_lambda_reverse_scan(rho * delta, rho * mask_next, float(gamma * gae_lambda))
    return delta_lambda


def test_ppo_critic_state_restore_uses_internal_reward_baseline() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(), policy=policy)

    first_td = TensorDict(
        {
            "agent_slot_ids": torch.tensor([[0]], dtype=torch.long),
            "rewards": torch.tensor([2.0], dtype=torch.float32),
            "reward_baseline": torch.tensor([99.0], dtype=torch.float32),
        },
        batch_size=[1],
    )
    loss.run_rollout_postprocess(first_td, runtime)
    first_phi = float(loss.reward_phi_bar_agentF[0, 0].item())

    restored = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(), policy=policy)
    restored.load_state_dict(loss.state_dict())

    stale_runtime = _make_runtime(policy)
    stale_runtime.avg_reward[0] = 5.0
    second_td = TensorDict(
        {
            "agent_slot_ids": torch.tensor([[0]], dtype=torch.long),
            "rewards": torch.tensor([1.0], dtype=torch.float32),
            "reward_baseline": torch.tensor([0.0], dtype=torch.float32),
        },
        batch_size=[1],
    )
    restored.run_rollout_postprocess(second_td, stale_runtime)

    torch.testing.assert_close(
        second_td["reward_baseline"],
        torch.tensor([first_phi], dtype=torch.float32),
    )
    assert stale_runtime.avg_reward[0].item() != pytest.approx(5.0)


def test_ppo_critic_reinitializes_mismatched_reward_baseline_shape() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy, total_agents=6, avg_reward=torch.arange(6, dtype=torch.float32))
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(), policy=policy)
    loss.reward_phi_bar_agentF = torch.zeros((8, 1), dtype=torch.float32)

    loss.on_rollout_start(runtime)

    torch.testing.assert_close(
        loss.reward_phi_bar_agentF,
        torch.arange(6, dtype=torch.float32).reshape(-1, 1),
    )


def test_ppo_critic_mse_returns_follow_advantages_pg() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(critic_update="mse"), policy=policy)
    loss.attach_replay_buffer(_Replay())  # type: ignore[arg-type]

    minibatch = TensorDict(
        {
            "values": torch.tensor([[1.0, 2.0, 3.0]], dtype=torch.float32),
        },
        batch_size=[1, 3],
    )
    train_td = TensorDict(
        {
            "values": torch.zeros((1, 3), dtype=torch.float32, requires_grad=True),
        },
        batch_size=[1, 3],
    )
    centered_advantages = torch.tensor([[0.5, 1.5, -0.5]], dtype=torch.float32)
    shared_td = TensorDict(
        {
            "advantages": torch.full((1, 3), 99.0, dtype=torch.float32),
            "advantages_pg": centered_advantages,
        },
        batch_size=[],
    )

    loss.run_train(
        _make_step(
            train_td=train_td,
            minibatch_td=minibatch,
            shared_td=shared_td,
            indices=torch.zeros((1, 3), dtype=torch.long),
        ),
        runtime,
    )

    torch.testing.assert_close(
        minibatch["returns"],
        minibatch["values"] + centered_advantages,
    )


def test_ppo_critic_mse_computes_advantages_with_current_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(critic_update="mse"), policy=policy)
    loss.attach_replay_buffer(_Replay())  # type: ignore[arg-type]

    captured: dict[str, object] = {}

    def fake_compute_advantage(
        values: torch.Tensor,
        rewards: torch.Tensor,
        dones: torch.Tensor,
        importance_sampling_ratio: torch.Tensor,
        advantages: torch.Tensor,
        gamma: float,
        gae_lambda: float,
        device: torch.device,
        vtrace_rho_clip: float = 1.0,
        vtrace_c_clip: float = 1.0,
    ) -> torch.Tensor:
        captured["values_shape"] = tuple(values.shape)
        captured["gamma"] = gamma
        captured["gae_lambda"] = gae_lambda
        captured["device"] = device
        captured["vtrace_rho_clip"] = vtrace_rho_clip
        captured["vtrace_c_clip"] = vtrace_c_clip
        torch.testing.assert_close(importance_sampling_ratio, torch.ones_like(values))
        return torch.full_like(values, 0.25)

    monkeypatch.setattr(ppo_critic_module, "compute_advantage", fake_compute_advantage)

    minibatch = TensorDict(
        {
            "values": torch.tensor([[1.0, 2.0, 3.0, 4.0]], dtype=torch.float32),
            "rewards": torch.tensor([[0.0, 1.0, 0.0, -1.0]], dtype=torch.float32),
            "reward_baseline": torch.zeros((1, 4), dtype=torch.float32),
            "dones": torch.zeros((1, 4), dtype=torch.float32),
            "truncateds": torch.zeros((1, 4), dtype=torch.float32),
        },
        batch_size=[1, 4],
    )
    train_td = TensorDict(
        {
            "values": torch.tensor([[0.5, 0.25, -0.5, 1.0]], dtype=torch.float32, requires_grad=True),
        },
        batch_size=[1, 4],
    )
    shared_td = TensorDict(
        {
            "advantages": torch.zeros((1, 4), dtype=torch.float32),
        },
        batch_size=[],
    )

    loss.run_train(
        _make_step(
            train_td=train_td,
            minibatch_td=minibatch,
            shared_td=shared_td,
            indices=torch.zeros((1, 1), dtype=torch.long),
        ),
        runtime,
    )

    assert captured == {
        "values_shape": (1, 4),
        "gamma": float(loss.cfg.gamma),
        "gae_lambda": float(loss.cfg.gae_lambda),
        "device": torch.device("cpu"),
        "vtrace_rho_clip": float(loss.cfg.vtrace_rho_clip),
        "vtrace_c_clip": float(loss.cfg.vtrace_c_clip),
    }
    torch.testing.assert_close(shared_td["advantages_pg"], torch.full((1, 4), 0.25, dtype=torch.float32))
    torch.testing.assert_close(minibatch["returns"], minibatch["values"] + shared_td["advantages_pg"])


def test_ppo_critic_td_lambda_offpolicy_applies_rho_and_materializes_returns() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    cfg = _make_cfg(rho_clip=1.0)
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=cfg, policy=policy)
    loss.attach_replay_buffer(_Replay())  # type: ignore[arg-type]

    b, t = 1, 4
    minibatch = TensorDict(
        {
            "values": torch.zeros((b, t), dtype=torch.float32),
            "rewards": torch.ones((b, t), dtype=torch.float32),
            "reward_baseline": torch.zeros((b, t), dtype=torch.float32),
            "dones": torch.zeros((b, t), dtype=torch.float32),
            "truncateds": torch.zeros((b, t), dtype=torch.float32),
        },
        batch_size=[b, t],
    )
    train_td = TensorDict(
        {
            "values": torch.tensor([[0.25, 0.5, -0.25, 1.0]], dtype=torch.float32, requires_grad=True),
            "h_values": torch.zeros((b, t), dtype=torch.float32, requires_grad=True),
        },
        batch_size=[b, t],
    )
    importance_sampling_ratio = torch.full((b, t), 0.5, dtype=torch.float32)
    shared_td = TensorDict(
        {
            "importance_sampling_ratio": importance_sampling_ratio,
        },
        batch_size=[],
    )
    expected_delta_lambda = _importance_sampled_delta_lambda(
        values=train_td["values"].reshape((b, t)),
        rewards=minibatch["rewards"],
        dones=minibatch["dones"],
        truncateds=minibatch["truncateds"],
        rho=importance_sampling_ratio,
        gamma=float(cfg.gamma),
        gae_lambda=float(cfg.gae_lambda),
        rho_clip=float(cfg.rho_clip),
    )

    result = loss.run_train(
        _make_step(
            train_td=train_td,
            minibatch_td=minibatch,
            shared_td=shared_td,
            indices=torch.zeros((b, 2), dtype=torch.long),
        ),
        runtime,
    )

    torch.testing.assert_close(result.shared_td["advantages_pg"], expected_delta_lambda)
    torch.testing.assert_close(
        minibatch["returns"],
        train_td["values"].detach().reshape((b, t)) + expected_delta_lambda,
    )


def test_ppo_critic_gtd_lambda_treats_truncateds_as_episode_boundaries() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    cfg = _make_cfg(rho_clip=1.0)
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=cfg, policy=policy)
    loss.attach_replay_buffer(_Replay())  # type: ignore[arg-type]

    minibatch = TensorDict(
        {
            "values": torch.zeros((1, 4), dtype=torch.float32),
            "rewards": torch.tensor([[0.0, 10.0, 1.0, 1.0]], dtype=torch.float32),
            "reward_baseline": torch.zeros((1, 4), dtype=torch.float32),
            "dones": torch.zeros((1, 4), dtype=torch.float32),
            "truncateds": torch.tensor([[0.0, 1.0, 0.0, 0.0]], dtype=torch.float32),
        },
        batch_size=[1, 4],
    )
    train_td = TensorDict(
        {
            "values": torch.tensor([[0.0, 2.0, 3.0, 4.0]], dtype=torch.float32, requires_grad=True),
            "h_values": torch.zeros((1, 4), dtype=torch.float32, requires_grad=True),
        },
        batch_size=[1, 4],
    )
    shared_td = TensorDict(
        {
            "importance_sampling_ratio": torch.ones((1, 4), dtype=torch.float32),
        },
        batch_size=[],
    )

    result = loss.run_train(
        _make_step(
            train_td=train_td,
            minibatch_td=minibatch,
            shared_td=shared_td,
            indices=torch.zeros((1, 2), dtype=torch.long),
        ),
        runtime,
    )

    expected_delta_lambda = _importance_sampled_delta_lambda(
        values=train_td["values"].reshape((1, 4)),
        rewards=minibatch["rewards"],
        dones=minibatch["dones"],
        truncateds=minibatch["truncateds"],
        rho=torch.ones((1, 4), dtype=torch.float32),
        gamma=float(cfg.gamma),
        gae_lambda=float(cfg.gae_lambda),
        rho_clip=float(cfg.rho_clip),
    )
    torch.testing.assert_close(result.shared_td["advantages_pg"], expected_delta_lambda)
    assert result.shared_td["advantages_pg"][0, 0].item() == pytest.approx(10.0)


def test_ppo_critic_teacher_rho_clip_metric_remains_intact() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    cfg = _make_cfg(rho_clip=1.5)
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=cfg, policy=policy)
    loss.attach_replay_buffer(_Replay())  # type: ignore[arg-type]

    b, t = 2, 4
    minibatch = TensorDict(
        {
            "values": torch.zeros((b, t), dtype=torch.float32),
            "rewards": torch.zeros((b, t), dtype=torch.float32),
            "reward_baseline": torch.zeros((b, t), dtype=torch.float32),
            "dones": torch.zeros((b, t), dtype=torch.float32),
            "truncateds": torch.zeros((b, t), dtype=torch.float32),
            "teacher_mask": torch.tensor([[1, 1, 1, 1], [0, 0, 0, 0]], dtype=torch.bool),
        },
        batch_size=[b, t],
    )
    train_td = TensorDict(
        {
            "values": torch.zeros((b, t), dtype=torch.float32, requires_grad=True),
            "h_values": torch.zeros((b, t), dtype=torch.float32, requires_grad=True),
        },
        batch_size=[b, t],
    )
    shared_td = TensorDict(
        {
            "advantages_pg": torch.zeros((b, t), dtype=torch.float32),
            "importance_sampling_ratio": torch.tensor(
                [[1.69, 1.69, 1.69, 1.69], [1.0, 1.0, 1.0, 1.0]],
                dtype=torch.float32,
            ),
        },
        batch_size=[],
    )

    result = loss.run_train(
        _make_step(
            train_td=train_td,
            minibatch_td=minibatch,
            shared_td=shared_td,
            indices=torch.zeros((b, 2), dtype=torch.long),
        ),
        runtime,
    )

    assert result.metrics["teacher_td_lambda_rho_clipfrac"] == 1.0


def test_ppo_critic_uses_configurable_tensordict_keys() -> None:
    policy = _ToyPolicy()
    runtime = _make_runtime(policy)
    cfg = _make_cfg(
        critic_update="mse",
        values_key="critic_values",
        rewards_key="critic_rewards",
        reward_baseline_key="critic_reward_baseline",
        dones_key="critic_dones",
        truncateds_key="critic_truncateds",
        advantages_key="critic_advantages",
        advantages_pg_key="critic_advantages_pg",
        returns_key="critic_returns",
    )
    loss = PPOCriticLoss(device=torch.device("cpu"), cfg=cfg, policy=policy)
    loss.attach_replay_buffer(_Replay())  # type: ignore[arg-type]

    minibatch = TensorDict(
        {
            cfg.values_key: torch.tensor([[1.0, 2.0, 3.0]], dtype=torch.float32),
            cfg.rewards_key: torch.tensor([[0.0, 1.0, 0.0]], dtype=torch.float32),
            cfg.reward_baseline_key: torch.zeros((1, 3), dtype=torch.float32),
            cfg.dones_key: torch.zeros((1, 3), dtype=torch.float32),
            cfg.truncateds_key: torch.zeros((1, 3), dtype=torch.float32),
        },
        batch_size=[1, 3],
    )
    train_td = TensorDict(
        {
            cfg.values_key: torch.zeros((1, 3), dtype=torch.float32, requires_grad=True),
        },
        batch_size=[1, 3],
    )
    shared_td = TensorDict(
        {
            cfg.advantages_key: torch.tensor([[0.5, 1.5, -0.5]], dtype=torch.float32),
        },
        batch_size=[],
    )

    loss.run_train(
        _make_step(
            train_td=train_td,
            minibatch_td=minibatch,
            shared_td=shared_td,
            indices=torch.zeros((1, 3), dtype=torch.long),
        ),
        runtime,
    )

    torch.testing.assert_close(
        minibatch[cfg.returns_key],
        minibatch[cfg.values_key] + shared_td[cfg.advantages_pg_key],
    )


def test_ppo_critic_declares_replay_and_policy_dependencies() -> None:
    mse_loss = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(critic_update="mse"))
    gtd_loss = PPOCriticLoss(device=torch.device("cpu"), cfg=_make_cfg(critic_update="gtd_lambda"))

    replay_specs = {spec.key: spec for spec in mse_loss.replay_field_specs()}
    assert set(replay_specs) == {"actions", "values", "rewards", "dones", "truncateds"}
    assert replay_specs["actions"].kind == "discrete"
    assert replay_specs["values"].kind == "continuous"
    assert mse_loss.required_policy_output_keys() == {"values"}
    assert gtd_loss.required_policy_output_keys() == {"values", "h_values"}
