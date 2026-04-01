from __future__ import annotations

from metta.rl.training.training_environment import _auto_num_workers


def test_auto_num_workers_uses_full_per_gpu_cpu_budget() -> None:
    workers = _auto_num_workers(
        cpu_count=192,
        num_gpus=8,
        forward_pass_minibatch_target_size=8192,
        num_agents=32,
    )

    assert workers == 16


def test_auto_num_workers_chooses_largest_divisor_under_budget() -> None:
    workers = _auto_num_workers(
        cpu_count=192,
        num_gpus=8,
        forward_pass_minibatch_target_size=1024,
        num_agents=32,
    )

    assert workers == 16
