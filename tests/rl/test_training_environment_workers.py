from __future__ import annotations

import pytest

from metta.rl.training.training_environment import (
    TrainingEnvironmentConfig,
    VectorizedTrainingEnvironment,
    _auto_num_workers,
)


def test_auto_num_workers_uses_full_per_gpu_cpu_budget() -> None:
    workers = _auto_num_workers(
        cpu_count=192,
        num_gpus=8,
        forward_pass_minibatch_target_size=8192,
        num_agents=32,
    )

    assert workers == 24


def test_auto_num_workers_no_longer_requires_target_batch_divisibility() -> None:
    workers = _auto_num_workers(
        cpu_count=96,
        num_gpus=8,
        forward_pass_minibatch_target_size=16384,
        num_agents=8,
    )

    assert workers == 12


def test_auto_num_workers_h100_physical_core_budget_matches_runpod_expectation() -> None:
    workers = _auto_num_workers(
        cpu_count=104,
        num_gpus=1,
        forward_pass_minibatch_target_size=4096,
        num_agents=32,
    )

    assert workers == 104


def test_auto_num_workers_still_caps_at_effective_target_batch_size() -> None:
    workers = _auto_num_workers(
        cpu_count=832,
        num_gpus=8,
        forward_pass_minibatch_target_size=1024,
        num_agents=32,
    )

    assert workers == 32


def test_vectorized_training_environment_rejects_manual_worker_oversubscription(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("psutil.cpu_count", lambda logical=False: 12 if logical is False else 24)

    with pytest.raises(ValueError, match="training_env.num_workers exceeds the multiprocessing worker budget"):
        VectorizedTrainingEnvironment(
            TrainingEnvironmentConfig(
                vectorization="multiprocessing",
                auto_workers=False,
                num_workers=13,
            )
        )


def test_vectorized_training_environment_falls_back_to_logical_worker_budget_when_physical_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("psutil.cpu_count", lambda logical=False: None if logical is False else 24)
    monkeypatch.setattr("os.cpu_count", lambda: 24)

    with pytest.raises(ValueError, match="logical_cpu_cores=24"):
        VectorizedTrainingEnvironment(
            TrainingEnvironmentConfig(
                vectorization="multiprocessing",
                auto_workers=False,
                num_workers=25,
            )
        )
