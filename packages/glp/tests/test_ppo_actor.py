from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import glp.ppo_actor.loss as ppo_actor_module
import pytest
import torch
from glp.core.loss import LossScalars, LossTrainInput
from glp.ppo_actor import PPOActorLoss, PPOActorLossConfig
from tensordict import TensorDict


class _Replay:
    def __init__(self) -> None:
        self.updates: list[tuple[torch.Tensor, TensorDict]] = []

    def update(self, indices: torch.Tensor, data: TensorDict) -> None:
        self.updates.append((indices.clone(), data.clone()))


def _make_runtime() -> SimpleNamespace:
    return SimpleNamespace(epoch=0, agent_step=0)


def _make_cfg(**overrides: Any) -> PPOActorLossConfig:
    fields: dict[str, Any] = {
        "clip_coef": 0.22017136216163635,
        "ent_coef": 0.01,
        "loss_coef": 1.0,
        "actor_name": "primary",
        "log_prob_key": "act_log_prob",
        "entropy_key": "entropy",
        "importance_sampling_ratio_key": "importance_sampling_ratio",
        "replay_ratio_key": "ratio",
        "extra_action_keys": [],
        "advantages_key": "advantages",
        "advantages_pg_key": "advantages_pg",
        "priority_weights_key": "prio_weights",
        "target_kl": None,
    }
    fields.update(overrides)
    return PPOActorLossConfig(**fields)


def _make_loss(
    cfg: PPOActorLossConfig | None = None,
) -> tuple[PPOActorLoss, _Replay, SimpleNamespace]:
    loss = PPOActorLoss(device=torch.device("cpu"), cfg=cfg or _make_cfg())
    replay = _Replay()
    loss.attach_replay_buffer(replay)  # type: ignore[arg-type]
    runtime = _make_runtime()
    loss.on_epoch_start(runtime)
    return loss, replay, runtime


def _make_step(
    *,
    mb_idx: int = 0,
    log_prob_key: str = "act_log_prob",
    entropy_key: str = "entropy",
    old_logprob: torch.Tensor | None = None,
    new_logprob: torch.Tensor | None = None,
    entropy: torch.Tensor | None = None,
    prio_weights: torch.Tensor | None = None,
    shared_entries: dict[str, torch.Tensor] | None = None,
    extra_minibatch: dict[str, torch.Tensor] | None = None,
    extra_train: dict[str, torch.Tensor] | None = None,
    indices: torch.Tensor | None = None,
) -> LossTrainInput:
    old_logprob = torch.zeros((1, 2), dtype=torch.float32) if old_logprob is None else old_logprob
    new_logprob = torch.zeros_like(old_logprob) if new_logprob is None else new_logprob
    entropy = torch.zeros_like(new_logprob) if entropy is None else entropy
    prio_weights = torch.ones_like(old_logprob) if prio_weights is None else prio_weights

    minibatch = {log_prob_key: old_logprob}
    if extra_minibatch is not None:
        minibatch.update(extra_minibatch)

    train = {log_prob_key: new_logprob, entropy_key: entropy}
    if extra_train is not None:
        train.update(extra_train)

    shared = {"prio_weights": prio_weights}
    if shared_entries is not None:
        shared.update(shared_entries)

    if indices is None:
        indices = torch.zeros((old_logprob.shape[0], 1), dtype=torch.long)

    return LossTrainInput(
        train_td=TensorDict(train, batch_size=list(new_logprob.shape)),
        minibatch_td=TensorDict(minibatch, batch_size=list(old_logprob.shape)),
        shared_td=TensorDict(shared, batch_size=[]),
        scalars=LossScalars(epoch=0, agent_step=0, mb_idx=mb_idx),
        indices=indices,
    )


def test_ppo_actor_empty_minibatch_returns_zero_loss() -> None:
    loss, replay, runtime = _make_loss()
    step = _make_step(
        old_logprob=torch.zeros((0, 2), dtype=torch.float32),
        new_logprob=torch.zeros((0, 2), dtype=torch.float32),
        entropy=torch.zeros((0, 2), dtype=torch.float32),
        shared_entries={"advantages": torch.zeros((0, 2), dtype=torch.float32)},
        indices=torch.zeros((0, 1), dtype=torch.long),
    )

    result = loss.run_train(step, runtime)

    assert result.loss.item() == pytest.approx(0.0)
    assert result.stop_update_epoch is False
    assert replay.updates == []


def test_ppo_actor_uses_provided_ratio_path_without_recomputing() -> None:
    loss, replay, runtime = _make_loss(_make_cfg(ent_coef=0.0, norm_adv=False))
    old_logprob = torch.zeros((1, 2), dtype=torch.float32)
    new_logprob = torch.full((1, 2), 0.25, dtype=torch.float32)
    provided_ratio = torch.full((1, 2), 1.5, dtype=torch.float32)
    step = _make_step(
        old_logprob=old_logprob,
        new_logprob=new_logprob,
        shared_entries={
            "advantages": torch.ones((1, 2), dtype=torch.float32),
            "importance_sampling_ratio": provided_ratio,
        },
    )

    result = loss.run_train(step, runtime)

    torch.testing.assert_close(replay.updates[0][1]["ratio"], provided_ratio)
    assert result.metrics["importance"] == pytest.approx(1.5)
    assert result.metrics["approx_kl"] == pytest.approx(
        float(((provided_ratio - 1) - (new_logprob - old_logprob)).mean())
    )


def test_ppo_actor_recomputes_ratio_when_ratio_key_is_disabled() -> None:
    loss, replay, runtime = _make_loss(
        _make_cfg(
            actor_name="vibe",
            log_prob_key="vibe_act_log_prob",
            entropy_key="vibe_entropy",
            importance_sampling_ratio_key=None,
            replay_ratio_key="vibe_ratio",
            ent_coef=0.0,
            norm_adv=False,
        )
    )
    step = _make_step(
        log_prob_key="vibe_act_log_prob",
        entropy_key="vibe_entropy",
        old_logprob=torch.zeros((1, 2), dtype=torch.float32),
        new_logprob=torch.full((1, 2), 0.2, dtype=torch.float32),
        shared_entries={"advantages": torch.ones((1, 2), dtype=torch.float32)},
    )

    result = loss.run_train(step, runtime)

    expected_ratio = torch.exp(torch.full((1, 2), 0.2, dtype=torch.float32))
    torch.testing.assert_close(replay.updates[0][1]["vibe_ratio"], expected_ratio)
    assert result.metrics["importance"] == pytest.approx(float(expected_ratio.mean().item()))


def test_ppo_actor_prefers_advantages_pg_over_advantages() -> None:
    loss, _, runtime = _make_loss(_make_cfg(ent_coef=0.0, norm_adv=False))
    step = _make_step(
        shared_entries={
            "advantages_pg": torch.tensor([[1.0, 3.0]], dtype=torch.float32),
            "advantages": torch.tensor([[20.0, 40.0]], dtype=torch.float32),
        }
    )

    result = loss.run_train(step, runtime)

    assert result.loss.item() == pytest.approx(-2.0)


def test_ppo_actor_falls_back_to_advantages_when_advantages_pg_is_missing() -> None:
    loss, _, runtime = _make_loss(_make_cfg(ent_coef=0.0, norm_adv=False))
    step = _make_step(
        shared_entries={
            "advantages": torch.tensor([[2.0, 6.0]], dtype=torch.float32),
        }
    )

    result = loss.run_train(step, runtime)

    assert result.loss.item() == pytest.approx(-4.0)


def test_ppo_actor_errors_when_advantages_are_missing() -> None:
    loss, _, runtime = _make_loss(_make_cfg(ent_coef=0.0, norm_adv=False))
    step = _make_step()

    with pytest.raises(RuntimeError, match="PPOActor expected advantages"):
        loss.run_train(step, runtime)


def test_ppo_actor_normalizes_advantages_before_applying_priority_weights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loss, _, runtime = _make_loss(_make_cfg(ent_coef=0.0, norm_adv=True))
    captured: dict[str, object] = {}

    def fake_normalize(advantages: torch.Tensor, norm_adv: bool = True) -> torch.Tensor:
        captured["advantages"] = advantages.clone()
        captured["norm_adv"] = norm_adv
        return advantages + 1.0

    monkeypatch.setattr(ppo_actor_module, "normalize_advantage_distributed", fake_normalize)
    step = _make_step(
        prio_weights=torch.tensor([[2.0, 3.0]], dtype=torch.float32),
        shared_entries={"advantages": torch.tensor([[1.0, 2.0]], dtype=torch.float32)},
    )

    result = loss.run_train(step, runtime)

    assert captured["norm_adv"] is True
    torch.testing.assert_close(captured["advantages"], torch.tensor([[1.0, 2.0]], dtype=torch.float32))
    assert result.loss.item() == pytest.approx(-6.5)


def test_ppo_actor_target_kl_stop_uses_prior_minibatches_and_resets_each_epoch() -> None:
    loss, _, runtime = _make_loss(_make_cfg(ent_coef=0.0, norm_adv=False, target_kl=0.1))
    first = _make_step(
        mb_idx=0,
        old_logprob=torch.zeros((1, 2), dtype=torch.float32),
        new_logprob=torch.ones((1, 2), dtype=torch.float32),
        shared_entries={"advantages": torch.ones((1, 2), dtype=torch.float32)},
    )
    second = _make_step(
        mb_idx=1,
        old_logprob=torch.zeros((1, 2), dtype=torch.float32),
        new_logprob=torch.ones((1, 2), dtype=torch.float32),
        shared_entries={"advantages": torch.ones((1, 2), dtype=torch.float32)},
    )

    first_result = loss.run_train(first, runtime)
    second_result = loss.run_train(second, runtime)
    loss.on_epoch_start(runtime)
    third_result = loss.run_train(second, runtime)

    assert first_result.stop_update_epoch is False
    assert second_result.stop_update_epoch is True
    assert third_result.stop_update_epoch is False


def test_ppo_actor_declares_replay_and_policy_dependencies() -> None:
    cfg = _make_cfg(
        log_prob_key="act_log_prob",
        entropy_key="entropy",
        extra_action_keys=["vibe_actions"],
    )
    loss = PPOActorLoss(device=torch.device("cpu"), cfg=cfg)

    replay_specs = {spec.key: spec for spec in loss.replay_field_specs()}
    assert set(replay_specs) == {"act_log_prob", "vibe_actions"}
    assert replay_specs["act_log_prob"].kind == "continuous"
    assert replay_specs["vibe_actions"].kind == "discrete"
    assert loss.required_policy_output_keys() == {"act_log_prob", "entropy"}


def test_ppo_actor_uses_configurable_shared_keys() -> None:
    loss, replay, runtime = _make_loss(
        _make_cfg(
            advantages_key="critic_advantages",
            advantages_pg_key="critic_advantages_pg",
            priority_weights_key="priority",
            ent_coef=0.0,
            norm_adv=False,
        )
    )
    step = _make_step(
        prio_weights=torch.tensor([[2.0, 3.0]], dtype=torch.float32),
        shared_entries={
            "critic_advantages": torch.tensor([[1.0, 2.0]], dtype=torch.float32),
            "priority": torch.tensor([[2.0, 3.0]], dtype=torch.float32),
        },
    )

    result = loss.run_train(step, runtime)

    torch.testing.assert_close(replay.updates[0][1]["ratio"], torch.ones((1, 2), dtype=torch.float32))
    assert result.loss.item() == pytest.approx(-4.0)
