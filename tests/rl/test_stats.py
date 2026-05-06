from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from metta.rl.stats import accumulate_rollout_stats, process_training_stats


def test_accumulate_rollout_stats_skips_non_numeric_info_values() -> None:
    stats: dict[str, list[float | int | bool]] = {}

    accumulate_rollout_stats(
        [
            {
                "card": np.asarray(["H", "A"]),
                "counts": np.asarray([1, 2, 3]),
                "episode_return": np.asarray(1.25),
                "agent": {"score": 2},
            }
        ],
        stats,
    )

    assert "card" not in stats
    assert "counts" not in stats
    assert stats["episode_return"] == [1.25]
    assert stats["agent/score"] == [2]


def test_process_training_stats_uses_accumulated_numeric_rollout_stats() -> None:
    stats: dict[str, list[float | int | bool]] = {}
    accumulate_rollout_stats(
        [
            {
                "card": "HA",
                "episode_return": 1.0,
                "agent": {"score": 1.0},
                "game": {"task_progress": 0.0},
            },
            {
                "card": "SK",
                "episode_return": 5.0,
                "agent": {"score": 3.0},
                "game": {"task_progress": 4.0},
            },
        ],
        stats,
    )

    processed = process_training_stats(
        raw_stats=stats,
        losses_stats={},
        experience=SimpleNamespace(stats=lambda: {"rewards": 0.5}),
    )

    assert "card" not in processed["mean_stats"]
    assert processed["environment_stats"]["environment/episode_return"] == 3.0
    assert processed["mean_stats"]["agent/score"] == 2.0
    assert processed["environment_stats"]["env_agent/score"] == 2.0
    assert processed["environment_stats"]["env_game/task_progress"] == 2.0
    assert processed["overview"]["reward"] == 0.5


def test_accumulate_rollout_stats_averages_embedded_per_agent_step_info() -> None:
    stats: dict[str, list[float | int | bool]] = {}

    accumulate_rollout_stats(
        [
            {
                "_per_agent_infos": {
                    "0": {"action.move.success": 1.0, "junction.aligned_by_agent": 2.0},
                    "1": {"action.move.success": 3.0, "junction.aligned_by_agent": 4.0},
                }
            }
        ],
        stats,
    )

    assert stats["agent/action.move.success"] == [2.0]
    assert stats["agent/junction.aligned_by_agent"] == [3.0]
