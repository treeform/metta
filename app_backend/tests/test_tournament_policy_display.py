from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from metta.app_backend.database import db_session
from metta.app_backend.models.episodes import Episode, EpisodePolicy
from metta.app_backend.models.job_request import JobRequest, JobStatus, JobType
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import Match, MatchPlayer, MatchStatus, Pool, PoolPlayer, Season


async def _create_policy_version(session, *, user_id: str, name: str) -> PolicyVersion:
    policy = Policy(name=f"{name}-{uuid4().hex[:8]}", user_id=user_id)
    session.add(policy)
    await session.flush()

    policy_version = PolicyVersion(policy_id=policy.id, version=1)
    session.add(policy_version)
    await session.flush()
    return policy_version


async def _add_completed_match(session, *, pool_id, pool_player: PoolPlayer, user_id: str, score: float) -> None:
    episode = Episode(data_uri=f"s3://test/{uuid4()}.json")
    session.add(episode)
    await session.flush()

    job = JobRequest(
        job_type=JobType.episode,
        job={},
        user_id=user_id,
        status=JobStatus.completed,
        result={"episode_id": str(episode.id)},
    )
    session.add(job)
    await session.flush()

    match = Match(
        pool_id=pool_id,
        job_id=job.id,
        assignments=[0],
        status=MatchStatus.completed,
    )
    session.add(match)
    await session.flush()

    session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pool_player.policy_version_id, num_agents=1))
    session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player.id, policy_index=0, score=score))


async def _seed_freeplay_policy_display_case() -> dict[str, str]:
    now = datetime.now(UTC)

    async with db_session() as session:
        season = Season(name="test-season", canonical=True, public=True)
        session.add(season)
        await session.flush()

        competition = Pool(season_id=season.id, name="competition")
        session.add(competition)
        await session.flush()

        pv_best = await _create_policy_version(session, user_id="regular@example.com", name="best")
        pv_old = await _create_policy_version(session, user_id="regular@example.com", name="old")
        pv_latest = await _create_policy_version(session, user_id="regular@example.com", name="latest")
        pv_other = await _create_policy_version(session, user_id="other@example.com", name="other")

        pp_best = PoolPlayer(
            pool_id=competition.id,
            policy_version_id=pv_best.id,
            created_at=now - timedelta(days=3),
        )
        pp_old = PoolPlayer(
            pool_id=competition.id,
            policy_version_id=pv_old.id,
            created_at=now - timedelta(days=2),
        )
        pp_latest = PoolPlayer(
            pool_id=competition.id,
            policy_version_id=pv_latest.id,
            created_at=now - timedelta(days=1),
        )
        pp_other = PoolPlayer(
            pool_id=competition.id,
            policy_version_id=pv_other.id,
            created_at=now - timedelta(days=4),
        )
        session.add(pp_best)
        session.add(pp_old)
        session.add(pp_latest)
        session.add(pp_other)
        await session.flush()

        await _add_completed_match(
            session,
            pool_id=competition.id,
            pool_player=pp_best,
            user_id="regular@example.com",
            score=0.9,
        )
        await _add_completed_match(
            session,
            pool_id=competition.id,
            pool_player=pp_old,
            user_id="regular@example.com",
            score=0.4,
        )
        await _add_completed_match(
            session,
            pool_id=competition.id,
            pool_player=pp_latest,
            user_id="regular@example.com",
            score=0.2,
        )
        await _add_completed_match(
            session,
            pool_id=competition.id,
            pool_player=pp_other,
            user_id="other@example.com",
            score=0.8,
        )
        await session.commit()

    return {
        "best": str(pv_best.id),
        "old": str(pv_old.id),
        "latest": str(pv_latest.id),
        "other": str(pv_other.id),
    }


@pytest.mark.asyncio
async def test_freeplay_leaderboard_shows_only_latest_and_best_per_user(
    stats_repo: str,  # noqa: ARG001
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    policy_ids = await _seed_freeplay_policy_display_case()

    response = test_client.get("/tournament/seasons/test-season/leaderboard", headers=regular_headers)

    assert response.status_code == 200
    payload = response.json()
    assert [entry["policy"]["id"] for entry in payload] == [
        policy_ids["best"],
        policy_ids["other"],
        policy_ids["latest"],
    ]
    assert all(entry["policy"]["id"] != policy_ids["old"] for entry in payload)


@pytest.mark.asyncio
async def test_freeplay_policies_shows_only_latest_and_best_per_user(
    stats_repo: str,  # noqa: ARG001
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    policy_ids = await _seed_freeplay_policy_display_case()

    response = test_client.get("/tournament/seasons/test-season/policies", headers=regular_headers)

    assert response.status_code == 200
    payload = response.json()
    assert [entry["policy"]["id"] for entry in payload] == [
        policy_ids["latest"],
        policy_ids["best"],
        policy_ids["other"],
    ]
    assert all(entry["policy"]["id"] != policy_ids["old"] for entry in payload)
