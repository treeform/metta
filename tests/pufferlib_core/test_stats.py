from __future__ import annotations

import pufferlib
from pufferlib.stats import environment_stat_key, environment_stats_from_rollout_stats


def test_environment_stat_key_matches_metta_namespace() -> None:
    assert environment_stat_key("game/task_progress") == "env_game/task_progress"
    assert environment_stat_key("agent/score") == "env_agent/score"
    assert environment_stat_key("episode_return") == "environment/episode_return"
    assert pufferlib.environment_stat_key("game/task_progress") == "env_game/task_progress"


def test_environment_stats_from_rollout_stats_maps_namespaced_and_flat_keys() -> None:
    assert environment_stats_from_rollout_stats(
        {
            "game/task_progress": 2.0,
            "episode/return": 1.0,
            "episode_return": 3.0,
        }
    ) == {
        "env_game/task_progress": 2.0,
        "env_episode/return": 1.0,
        "environment/episode_return": 3.0,
    }
