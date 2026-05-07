from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
import torch

from metta.rl.training.context_checkpointer import ContextCheckpointer


class _FakeCheckpointManager:
    def __init__(self, payload):
        self.payload = payload

    def load_trainer_state(self, _uri):
        return self.payload

    def load_policy_optimizer_state(self, _uri):
        return None


class _FakeDistributed:
    def is_master(self) -> bool:
        return True

    def broadcast_from_master(self, obj):
        return obj


class _FakeStopwatch:
    def __init__(self) -> None:
        self.loaded_state = None

    def load_state(self, state, *, resume_running: bool) -> None:
        self.loaded_state = (state, resume_running)

    def get_elapsed(self) -> float:
        return 12.5


class _FakeCurriculum:
    def __init__(self) -> None:
        self.loaded_state = None

    def load_state(self, state) -> None:
        self.loaded_state = state


class _FakeLoss:
    def __init__(self) -> None:
        self.loaded_state = None

    def load_state_dict(self, state_dict, *, strict: bool):
        self.loaded_state = (state_dict, strict)


def _make_context(*, total_agents: int, default_avg_reward: torch.Tensor):
    stopwatch = _FakeStopwatch()
    curriculum = _FakeCurriculum()
    context = SimpleNamespace(
        policy_assets=SimpleNamespace(
            configs={"learner0": SimpleNamespace(trainable=True, optimizer=object())},
            policies={"learner0": SimpleNamespace(optimizer=None)},
        ),
        latest_policy_uris={"learner0": "file://checkpoint"},
        experience=SimpleNamespace(total_agents=total_agents, device=torch.device("cpu")),
        trajectory_isolator=SimpleNamespace(reward_centering_initial_means=lambda: default_avg_reward.clone()),
        state=SimpleNamespace(
            avg_reward=None,
            stopwatch_state=None,
            curriculum_state=None,
            loss_states={},
        ),
        stopwatch=stopwatch,
        curriculum=curriculum,
        losses={},
        agent_step=0,
        epoch=0,
        timing_baseline={},
    )
    return context, stopwatch, curriculum


def test_context_checkpointer_restore_reinitializes_mismatched_avg_reward(caplog) -> None:
    default_avg_reward = torch.full((8160,), torch.nan, dtype=torch.float32)
    payload = {
        "epoch": 200,
        "agent_step": 1_677_721_600,
        "avg_reward": torch.arange(8192, dtype=torch.float32),
        "stopwatch_state": {"elapsed": 9.0},
        "curriculum_state": {"foo": "bar"},
    }
    context, stopwatch, curriculum = _make_context(total_agents=8160, default_avg_reward=default_avg_reward)
    checkpointer = ContextCheckpointer(
        checkpoint_manager=_FakeCheckpointManager(payload),
        distributed_helper=_FakeDistributed(),
    )

    with caplog.at_level(logging.WARNING):
        checkpointer.restore(context)

    assert torch.equal(torch.isnan(context.state.avg_reward), torch.isnan(default_avg_reward))
    assert context.epoch == 200
    assert context.agent_step == 1_677_721_600
    assert stopwatch.loaded_state == ({"elapsed": 9.0}, True)
    assert curriculum.loaded_state == {"foo": "bar"}
    assert context.timing_baseline == {"agent_step": 1_677_721_600, "wall_time": 12.5}
    assert "Reinitializing reward centering" in caplog.text


def test_context_checkpointer_restore_keeps_matching_avg_reward() -> None:
    avg_reward = torch.arange(8, dtype=torch.float32)
    payload = {
        "epoch": 7,
        "agent_step": 1234,
        "avg_reward": avg_reward.clone(),
    }
    context, _stopwatch, _curriculum = _make_context(
        total_agents=8,
        default_avg_reward=torch.full((8,), torch.nan, dtype=torch.float32),
    )
    checkpointer = ContextCheckpointer(
        checkpoint_manager=_FakeCheckpointManager(payload),
        distributed_helper=_FakeDistributed(),
    )

    checkpointer.restore(context)

    assert torch.equal(context.state.avg_reward, avg_reward)
    assert context.epoch == 7
    assert context.agent_step == 1234


@pytest.mark.parametrize("missing_key", ["epoch", "agent_step"])
def test_context_checkpointer_restore_requires_progress_keys(missing_key: str) -> None:
    payload = {
        "epoch": 7,
        "agent_step": 1234,
        "avg_reward": torch.arange(8, dtype=torch.float32),
    }
    del payload[missing_key]
    context, _stopwatch, _curriculum = _make_context(
        total_agents=8,
        default_avg_reward=torch.full((8,), torch.nan, dtype=torch.float32),
    )
    checkpointer = ContextCheckpointer(
        checkpoint_manager=_FakeCheckpointManager(payload),
        distributed_helper=_FakeDistributed(),
    )

    with pytest.raises(KeyError):
        checkpointer.restore(context)


def test_context_checkpointer_restore_requires_loss_states_for_registered_losses() -> None:
    payload = {
        "epoch": 7,
        "agent_step": 1234,
        "avg_reward": torch.arange(8, dtype=torch.float32),
    }
    context, _stopwatch, _curriculum = _make_context(
        total_agents=8,
        default_avg_reward=torch.full((8,), torch.nan, dtype=torch.float32),
    )
    context.losses = {"diff_horde": _FakeLoss()}
    checkpointer = ContextCheckpointer(
        checkpoint_manager=_FakeCheckpointManager(payload),
        distributed_helper=_FakeDistributed(),
    )

    with pytest.raises(KeyError):
        checkpointer.restore(context)


def test_context_checkpointer_restore_requires_each_registered_loss_state() -> None:
    payload = {
        "epoch": 7,
        "agent_step": 1234,
        "avg_reward": torch.arange(8, dtype=torch.float32),
        "loss_states": {},
    }
    context, _stopwatch, _curriculum = _make_context(
        total_agents=8,
        default_avg_reward=torch.full((8,), torch.nan, dtype=torch.float32),
    )
    context.losses = {"diff_horde": _FakeLoss()}
    checkpointer = ContextCheckpointer(
        checkpoint_manager=_FakeCheckpointManager(payload),
        distributed_helper=_FakeDistributed(),
    )

    with pytest.raises(KeyError):
        checkpointer.restore(context)


def test_context_checkpointer_restore_drops_geometry_dependent_loss_state(caplog) -> None:
    avg_reward = torch.arange(6, dtype=torch.float32)
    loss = _FakeLoss()
    payload = {
        "epoch": 7,
        "agent_step": 1234,
        "avg_reward": avg_reward.clone(),
        "loss_states": {
            "diff_horde": {
                "phi_bar_agentF": torch.zeros((8, 3), dtype=torch.float32),
                "prev_psi_agentF": torch.zeros((8, 3), dtype=torch.float32),
                "cumulant_mean_F": torch.ones((3,), dtype=torch.float32),
            }
        },
    }
    context, _stopwatch, _curriculum = _make_context(
        total_agents=6,
        default_avg_reward=torch.full((6,), torch.nan, dtype=torch.float32),
    )
    context.losses = {"diff_horde": loss}
    checkpointer = ContextCheckpointer(
        checkpoint_manager=_FakeCheckpointManager(payload),
        distributed_helper=_FakeDistributed(),
    )

    with caplog.at_level(logging.WARNING):
        checkpointer.restore(context)

    loaded_state, strict = loss.loaded_state
    assert strict is False
    assert set(loaded_state) == {"cumulant_mean_F"}
    torch.testing.assert_close(loaded_state["cumulant_mean_F"], torch.ones((3,), dtype=torch.float32))
    assert (
        "Skipping restored per-agent loss state for diff_horde keys ['phi_bar_agentF', 'prev_psi_agentF']"
        in caplog.text
    )
