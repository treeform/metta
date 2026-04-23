from __future__ import annotations

from types import SimpleNamespace

import pytest

from metta.rl.trainer import Trainer
from metta.rl.training import TrainerCallback


def test_trainer_runs_training_complete_after_clean_terminal_epoch() -> None:
    trainer = Trainer.__new__(Trainer)
    trainer._state = SimpleNamespace(agent_step=0)
    trainer._cfg = SimpleNamespace(total_timesteps=10)

    sync_calls: list[str] = []
    callback_log: list[TrainerCallback] = []

    def _invoke_callback(callback_type: TrainerCallback, infos=None) -> None:
        del infos
        callback_log.append(callback_type)

    def _run_epoch() -> None:
        trainer._state.agent_step = 10

    trainer._distributed_helper = SimpleNamespace(synchronize=lambda: sync_calls.append("sync"))
    trainer._invoke_callback = _invoke_callback
    trainer._train_epoch_callable = _run_epoch

    Trainer.train(trainer)

    assert callback_log == [
        TrainerCallback.TRAINING_COMPLETE,
    ]
    assert sync_calls == ["sync"]


def test_trainer_does_not_run_training_complete_when_terminal_epoch_end_crashes() -> None:
    trainer = Trainer.__new__(Trainer)
    trainer._state = SimpleNamespace(agent_step=0)
    trainer._cfg = SimpleNamespace(total_timesteps=10)

    sync_calls: list[str] = []
    callback_log: list[TrainerCallback] = []

    def _invoke_callback(callback_type: TrainerCallback, infos=None) -> None:
        del infos
        callback_log.append(callback_type)
        if callback_type == TrainerCallback.EPOCH_END:
            raise RuntimeError("scheduler blew up at epoch end")

    def _run_epoch() -> None:
        trainer._state.agent_step = 10
        _invoke_callback(TrainerCallback.EPOCH_END)

    trainer._distributed_helper = SimpleNamespace(synchronize=lambda: sync_calls.append("sync"))
    trainer._invoke_callback = _invoke_callback
    trainer._train_epoch_callable = _run_epoch

    with pytest.raises(RuntimeError, match="scheduler blew up at epoch end"):
        Trainer.train(trainer)

    assert callback_log == [
        TrainerCallback.EPOCH_END,
        TrainerCallback.FAILURE,
    ]
    assert sync_calls == []
