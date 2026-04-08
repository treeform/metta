from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from vibeservatory.backend.dashboard_backend.policy_dashboard.episode_builder import build_profile_episodes


def test_build_profile_episodes_batches_opponent_policy_lookups(monkeypatch) -> None:
    policy_version_id = uuid4()
    opponent_a = uuid4()
    opponent_b = uuid4()
    batch_calls: list[list[object]] = []

    async def fake_get_policy_versions(**kwargs):
        batch_calls.append(list(kwargs["policy_version_ids"]))
        return (
            [
                SimpleNamespace(
                    id=opponent_a,
                    version=3,
                    policy=SimpleNamespace(name="alpha"),
                ),
                SimpleNamespace(
                    id=opponent_b,
                    version=7,
                    policy=SimpleNamespace(name="beta"),
                ),
            ],
            2,
        )

    async def fail_single_lookup(*_args, **_kwargs):
        raise AssertionError("single opponent lookups should not be used")

    monkeypatch.setattr(
        "vibeservatory.backend.dashboard_backend.policy_dashboard.episode_builder.policy_queries.get_policy_versions",
        fake_get_policy_versions,
    )
    monkeypatch.setattr(
        "vibeservatory.backend.dashboard_backend.policy_dashboard.episode_builder.policy_queries.get_policy_version_with_name",
        fail_single_lookup,
    )

    raw_episodes = [
        SimpleNamespace(
            id=uuid4(),
            job_id=None,
            avg_rewards={policy_version_id: 1.0, opponent_a: -1.0},
            tags={},
            attributes={},
            replay_url=None,
            thumbnail_url=None,
            created_at=datetime.now(UTC),
        ),
        SimpleNamespace(
            id=uuid4(),
            job_id=None,
            avg_rewards={policy_version_id: 2.0, opponent_b: -2.0},
            tags={},
            attributes={},
            replay_url=None,
            thumbnail_url=None,
            created_at=datetime.now(UTC),
        ),
    ]

    profile_episodes = asyncio.run(
        build_profile_episodes(
            raw_episodes=raw_episodes,
            policy_version_id=policy_version_id,
            policy_version_id_str=str(policy_version_id),
            policy_jobs=[],
            opponent_cache={},
        )
    )

    assert [episode.opponent_name for episode in profile_episodes] == ["alpha", "beta"]
    assert [episode.opponent_version for episode in profile_episodes] == [3, 7]
    assert len(batch_calls) == 1
    assert set(batch_calls[0]) == {opponent_a, opponent_b}
