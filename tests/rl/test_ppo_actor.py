from types import SimpleNamespace

import pytest
import torch
from tensordict import TensorDict

from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.training.trajectory_isolation import TrajectoryIsolationSliceConfig


class _PolicyRegistry:
    def __init__(self, policy: torch.nn.Module) -> None:
        self._policy = policy

    def get(self, name: str) -> torch.nn.Module:
        _ = name
        return self._policy


class _ToyPolicy(torch.nn.Module):
    pass


class _Replay:
    def __init__(self) -> None:
        self.updates: list[tuple[torch.Tensor, TensorDict]] = []

    def update(self, indices: torch.Tensor, data: TensorDict) -> None:
        self.updates.append((indices.clone(), data.clone()))


def _make_context(registry: _PolicyRegistry) -> SimpleNamespace:
    return SimpleNamespace(
        epoch=0,
        agent_step=0,
        loss_run_gates={},
        current_slice_cfg=TrajectoryIsolationSliceConfig(
            name="student",
            env_ratio=1.0,
            policies=["learner0"],
            primary_policy="learner0",
        ),
        policy_assets=registry,
    )


def _make_loss(
    cfg: PPOActorConfig | None = None,
    *,
    instance_name: str = "ppo_actor",
) -> tuple[object, _Replay, SimpleNamespace]:
    registry = _PolicyRegistry(_ToyPolicy())
    loss = (cfg or PPOActorConfig()).create(
        registry,
        SimpleNamespace(),
        SimpleNamespace(),
        torch.device("cpu"),
        instance_name,
    )
    replay = _Replay()
    loss.attach_replay_buffer(replay)  # type: ignore[arg-type]
    context = _make_context(registry)
    loss.on_epoch_start(context)
    return loss, replay, context


def _make_shared_loss_data(
    *,
    log_prob_key: str = "act_log_prob",
    entropy_key: str = "entropy",
    old_logprob: torch.Tensor | None = None,
    new_logprob: torch.Tensor | None = None,
    entropy: torch.Tensor | None = None,
    prio_weights: torch.Tensor | None = None,
    advantages_pg: torch.Tensor | None = None,
    advantages: torch.Tensor | None = None,
    importance_sampling_ratio: torch.Tensor | None = None,
    extra_sampled: dict[str, torch.Tensor] | None = None,
    extra_policy: dict[str, torch.Tensor] | None = None,
) -> TensorDict:
    old_logprob = torch.zeros((1, 2), dtype=torch.float32) if old_logprob is None else old_logprob
    new_logprob = torch.zeros_like(old_logprob) if new_logprob is None else new_logprob
    entropy = torch.zeros_like(new_logprob) if entropy is None else entropy
    prio_weights = torch.ones_like(old_logprob) if prio_weights is None else prio_weights

    sampled = {log_prob_key: old_logprob}
    if extra_sampled is not None:
        sampled.update(extra_sampled)

    policy = {log_prob_key: new_logprob, entropy_key: entropy}
    if extra_policy is not None:
        policy.update(extra_policy)

    shared = {
        "sampled_mb": TensorDict(sampled, batch_size=list(old_logprob.shape)),
        "policy_td": TensorDict(policy, batch_size=list(new_logprob.shape)),
        "indices": torch.zeros((old_logprob.shape[0], 1), dtype=torch.long),
        "prio_weights": prio_weights,
    }
    if advantages_pg is not None:
        shared["advantages_pg"] = advantages_pg
    if advantages is not None:
        shared["advantages"] = advantages
    if importance_sampling_ratio is not None:
        shared["importance_sampling_ratio"] = importance_sampling_ratio
    return TensorDict(shared, batch_size=[])


def test_ppo_actor_prefers_advantages_pg_over_advantages() -> None:
    loss, _, context = _make_loss(PPOActorConfig(ent_coef=0.0, norm_adv=False))
    shared = _make_shared_loss_data(
        advantages_pg=torch.tensor([[1.0, 3.0]], dtype=torch.float32),
        advantages=torch.tensor([[50.0, 70.0]], dtype=torch.float32),
    )

    value, _, stop = loss.train(shared, context, mb_idx=0)

    assert stop is False
    assert value.item() == pytest.approx(-2.0)


def test_ppo_actor_falls_back_to_advantages_when_advantages_pg_is_missing() -> None:
    loss, _, context = _make_loss(PPOActorConfig(ent_coef=0.0, norm_adv=False))
    shared = _make_shared_loss_data(
        advantages=torch.tensor([[2.0, 6.0]], dtype=torch.float32),
    )

    value, _, stop = loss.train(shared, context, mb_idx=0)

    assert stop is False
    assert value.item() == pytest.approx(-4.0)


def test_ppo_actor_errors_when_no_advantages_are_available() -> None:
    loss, _, context = _make_loss(PPOActorConfig(ent_coef=0.0, norm_adv=False))
    shared = _make_shared_loss_data()

    with pytest.raises(RuntimeError, match="PPOActor expected advantages"):
        loss.train(shared, context, mb_idx=0)


def test_ppo_actor_writes_ratio_back_under_configured_replay_key() -> None:
    loss, replay, context = _make_loss(
        PPOActorConfig(
            ent_coef=0.0,
            norm_adv=False,
            importance_sampling_ratio_key=None,
            replay_ratio_key="vibe_ratio",
        ),
        instance_name="ppo_vibe_actor",
    )
    shared = _make_shared_loss_data(
        old_logprob=torch.tensor([[0.0, 0.1]], dtype=torch.float32),
        new_logprob=torch.tensor([[0.2, 0.3]], dtype=torch.float32),
        advantages=torch.tensor([[1.0, 1.0]], dtype=torch.float32),
    )

    loss.train(shared, context, mb_idx=0)

    assert len(replay.updates) == 1
    _, update_td = replay.updates[0]
    assert "ratio" not in update_td.keys()
    torch.testing.assert_close(
        update_td["vibe_ratio"],
        torch.exp(torch.tensor([[0.2, 0.2]], dtype=torch.float32)),
    )


def test_ppo_actor_uses_combined_ratio_while_vibe_actor_recomputes_its_own_ratio() -> None:
    primary_loss, primary_replay, context = _make_loss(PPOActorConfig(ent_coef=0.0, norm_adv=False))
    vibe_loss, vibe_replay, _ = _make_loss(
        PPOActorConfig(
            actor_name="vibe",
            log_prob_key="vibe_act_log_prob",
            entropy_key="vibe_entropy",
            importance_sampling_ratio_key=None,
            replay_ratio_key="vibe_ratio",
            ent_coef=0.0,
            norm_adv=False,
        ),
        instance_name="ppo_vibe_actor",
    )

    act_old = torch.zeros((1, 2), dtype=torch.float32)
    act_new = torch.full((1, 2), 0.4, dtype=torch.float32)
    vibe_old = torch.zeros((1, 2), dtype=torch.float32)
    vibe_new = torch.full((1, 2), 0.2, dtype=torch.float32)
    combined_ratio = torch.exp((act_new - act_old) + (vibe_new - vibe_old))
    vibe_ratio = torch.exp(vibe_new - vibe_old)
    shared = _make_shared_loss_data(
        old_logprob=act_old,
        new_logprob=act_new,
        advantages=torch.ones((1, 2), dtype=torch.float32),
        importance_sampling_ratio=combined_ratio,
        extra_sampled={"vibe_act_log_prob": vibe_old},
        extra_policy={
            "vibe_act_log_prob": vibe_new,
            "vibe_entropy": torch.zeros((1, 2), dtype=torch.float32),
        },
    )

    primary_loss.train(shared, context, mb_idx=0)
    vibe_loss.train(shared, context, mb_idx=0)

    torch.testing.assert_close(primary_replay.updates[0][1]["ratio"], combined_ratio)
    torch.testing.assert_close(vibe_replay.updates[0][1]["vibe_ratio"], vibe_ratio)
    assert primary_loss.loss_tracker["importance"][-1] == pytest.approx(float(combined_ratio.mean().item()))
    assert vibe_loss.loss_tracker["importance"][-1] == pytest.approx(float(vibe_ratio.mean().item()))


def test_ppo_actor_target_kl_stops_after_prior_minibatches_but_still_records_current_metrics() -> None:
    loss, _, context = _make_loss(
        PPOActorConfig(
            ent_coef=0.0,
            norm_adv=False,
            target_kl=0.1,
        )
    )
    shared = _make_shared_loss_data(
        old_logprob=torch.zeros((1, 2), dtype=torch.float32),
        new_logprob=torch.ones((1, 2), dtype=torch.float32),
        advantages=torch.ones((1, 2), dtype=torch.float32),
    )

    first_value, _, first_stop = loss.train(shared, context, mb_idx=0)
    second_value, _, second_stop = loss.train(shared, context, mb_idx=1)

    assert first_stop is False
    assert first_value.item() != 0.0
    assert second_stop is True
    assert second_value.item() != 0.0
    assert len(loss.loss_tracker["approx_kl"]) == 2


def test_ppo_actor_wrapper_records_expected_metric_names() -> None:
    loss, _, context = _make_loss(PPOActorConfig(ent_coef=0.0, norm_adv=False))
    shared = _make_shared_loss_data(
        advantages=torch.ones((1, 2), dtype=torch.float32),
    )

    loss.train(shared, context, mb_idx=0)

    assert set(loss.loss_tracker) == {
        "policy_loss",
        "entropy",
        "approx_kl",
        "clipfrac",
        "importance",
        "current_logprobs",
    }
