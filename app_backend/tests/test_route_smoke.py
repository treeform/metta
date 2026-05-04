"""Smoke tests for public API endpoints.

Validates that query construction and relationship loading don't crash.
These catch SQLAlchemy loader chain errors (e.g. raiseload("*") misuse)
that only surface at request time.
"""

from typing import cast
from unittest.mock import ANY, AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.episodes import Episode, EpisodeJob, EpisodePolicy, EpisodeTag
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest, JobStatus, JobType
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import (
    Match,
    MatchPlayer,
    MatchStatus,
    MettagridEnvConfig,
    Pool,
    PoolPlayer,
    Season,
    Team,
    TeamPolicyVersion,
)
from metta.app_backend.models.user_settings import UserSettings
from metta.app_backend.test_support.client_adapter import get_fake_softmax_user, get_user_headers
from metta.app_backend.tournament.registry import SEASONS

_COMPAT_VERSIONS_TARGET = "metta.app_backend.routes.tournament_routes.list_available_episode_runner_compat_versions"


def _patch_compat_versions(*versions: str):
    return patch(_COMPAT_VERSIONS_TARGET, new=AsyncMock(return_value=list(versions)))


async def _seed_policy_membership_for_user(season_name: str, user_id: str = "test-user") -> None:
    async with db_session() as session:
        season = Season(name=season_name, version=1, canonical=True, public=True)
        session.add(season)
        await session.flush()
        pool = Pool(season_id=season.id, name="competition")
        session.add(pool)
        await session.flush()
        policy = Policy(name=f"{season_name}-policy-{uuid4().hex[:8]}", user_id=user_id)
        session.add(policy)
        await session.flush()
        policy_version = PolicyVersion(policy_id=policy.id, version=1)
        session.add(policy_version)
        await session.flush()
        session.add(PoolPlayer(pool_id=pool.id, policy_version_id=policy_version.id))
        await session.flush()


@pytest_asyncio.fixture
async def seed_season(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        season = Season(name="test-season", canonical=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="test-pool")
        session.add(pool)
        await session.flush()

        policy = Policy(name=f"smoke-policy-{uuid4().hex[:8]}", user_id="test-user")
        session.add(policy)
        await session.flush()

        pv = PolicyVersion(policy_id=policy.id, version=1)
        session.add(pv)
        await session.flush()

        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv.id)
        session.add(pool_player)
        await session.flush()

        job = JobRequest(
            job_type=JobType.episode,
            job={"assignments": [0]},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(uuid4())},
        )
        session.add(job)
        await session.flush()

        jpv = JobPolicyVersion(job_id=job.id, position=0, policy_version_id=pv.id)
        session.add(jpv)
        await session.flush()

        match = Match(pool_id=pool.id, job_id=job.id, assignments=[0], status=MatchStatus.completed)
        session.add(match)
        await session.flush()

        session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player.id, policy_index=0, score=1.0))

        episode = Episode(data_uri="s3://test/ep.json")
        session.add(episode)
        await session.flush()

        session.add(EpisodeTag(episode_id=episode.id, key="map", value="arena"))
        session.add(EpisodeJob(episode_id=episode.id, job_id=job.id))
        await session.flush()

        return {
            "season_name": season.name,
            "match_id": str(match.id),
            "episode_id": str(episode.id),
            "policy_version_id": str(pv.id),
        }


@pytest_asyncio.fixture
async def seed_public_season(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        season = Season(name="beta-cvc", canonical=True, public=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="test-pool")
        session.add(pool)
        await session.flush()

        policy = Policy(name=f"public-smoke-policy-{uuid4().hex[:8]}", user_id="test-user")
        session.add(policy)
        await session.flush()

        pv = PolicyVersion(policy_id=policy.id, version=1)
        session.add(pv)
        await session.flush()

        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv.id)
        session.add(pool_player)
        await session.flush()

        job = JobRequest(
            job_type=JobType.episode,
            job={"assignments": [0]},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(uuid4())},
        )
        session.add(job)
        await session.flush()

        jpv = JobPolicyVersion(job_id=job.id, position=0, policy_version_id=pv.id)
        session.add(jpv)
        await session.flush()

        match = Match(pool_id=pool.id, job_id=job.id, assignments=[0], status=MatchStatus.completed)
        session.add(match)
        await session.flush()

        session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player.id, policy_index=0, score=1.0))
        await session.flush()

        return {
            "season_name": season.name,
            "match_id": str(match.id),
            "policy_version_id": str(pv.id),
        }


@pytest_asyncio.fixture
async def seed_or_logic_season(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    """Fixture for testing OR logic in policy_version_ids filter.

    Creates a season with two separate policies, each having its own match.
    Used to verify that filtering by multiple policy_version_ids returns
    matches containing ANY of them (OR logic), not ALL of them (AND logic).
    """
    async with db_session() as session:
        # Use "test-season" because it's a registered season name (in beta_test.py commissioner)
        season = Season(name="test-season", canonical=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="test-pool")
        session.add(pool)
        await session.flush()

        # Create two separate policies
        policy_a = Policy(name=f"policy-a-{uuid4().hex[:8]}", user_id="test-user")
        policy_b = Policy(name=f"policy-b-{uuid4().hex[:8]}", user_id="test-user")
        session.add(policy_a)
        session.add(policy_b)
        await session.flush()

        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        session.add(pv_a)
        session.add(pv_b)
        await session.flush()

        pp_a = PoolPlayer(pool_id=pool.id, policy_version_id=pv_a.id)
        pp_b = PoolPlayer(pool_id=pool.id, policy_version_id=pv_b.id)
        session.add(pp_a)
        session.add(pp_b)
        await session.flush()

        # Create match containing ONLY policy A
        match_a = Match(pool_id=pool.id, assignments=[0], status=MatchStatus.completed)
        session.add(match_a)
        await session.flush()
        session.add(MatchPlayer(match_id=match_a.id, pool_player_id=pp_a.id, policy_index=0, score=1.0))

        # Create match containing ONLY policy B
        match_b = Match(pool_id=pool.id, assignments=[0], status=MatchStatus.completed)
        session.add(match_b)
        await session.flush()
        session.add(MatchPlayer(match_id=match_b.id, pool_player_id=pp_b.id, policy_index=0, score=2.0))
        await session.flush()

        return {
            "season_name": season.name,
            "pv_a_id": str(pv_a.id),
            "pv_b_id": str(pv_b.id),
            "match_a_id": str(match_a.id),
            "match_b_id": str(match_b.id),
        }


@pytest_asyncio.fixture
async def seed_teams_season(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        initial_fields = SEASONS["beta-teams-large"].get_initial_season_fields()
        season = Season(
            name="beta-teams-large",
            canonical=True,
            team_tournament_config=initial_fields["team_tournament_config"],
        )
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="stage-1")
        session.add(pool)
        await session.flush()

        policy = Policy(name=f"team-smoke-{uuid4().hex[:8]}", user_id="test-user")
        session.add(policy)
        await session.flush()

        pv = PolicyVersion(policy_id=policy.id, version=1)
        session.add(pv)
        await session.flush()

        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv.id)
        session.add(pool_player)
        await session.flush()

        team = Team(pool_id=pool.id)
        session.add(team)
        await session.flush()

        session.add(TeamPolicyVersion(team_id=team.id, policy_version_id=pv.id, position=0))
        await session.flush()

        return {
            "season_name": season.name,
            "season_id": str(season.id),
            "policy_version_id": str(pv.id),
            "team_id": str(team.id),
        }


@pytest_asyncio.fixture
async def seed_rollable_freeplay_season(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        season_name = "test-season"
        commissioner_cls = SEASONS[season_name]
        season = Season(name=season_name, canonical=True)
        session.add(season)
        await session.flush()

        entry_pool = Pool(season_id=season.id, name=commissioner_cls.entry_pool)
        session.add(entry_pool)
        await session.flush()

        policy = Policy(name=f"rollable-{uuid4().hex[:8]}", user_id="test-user")
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(policy_id=policy.id, version=1)
        session.add(policy_version)
        await session.flush()

        session.add(PoolPlayer(pool_id=entry_pool.id, policy_version_id=policy_version.id, retired=False))
        await session.flush()

        return {
            "season_name": season.name,
            "season_id": str(season.id),
            "policy_version_id": str(policy_version.id),
        }


@pytest_asyncio.fixture
async def seed_versioned_season_memberships(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        season_v1 = Season(name="beta", version=1, canonical=False, public=True)
        season_v2 = Season(name="beta", version=2, canonical=True, public=True)
        session.add(season_v1)
        session.add(season_v2)
        await session.flush()

        pool_v1 = Pool(season_id=season_v1.id, name="competition")
        pool_v2 = Pool(season_id=season_v2.id, name="competition")
        session.add(pool_v1)
        session.add(pool_v2)
        await session.flush()

        policy_v1 = Policy(name=f"versioned-v1-{uuid4().hex[:8]}", user_id="test-user")
        policy_v2 = Policy(name=f"versioned-v2-{uuid4().hex[:8]}", user_id="test-user")
        session.add(policy_v1)
        session.add(policy_v2)
        await session.flush()

        pv_v1 = PolicyVersion(policy_id=policy_v1.id, version=1)
        pv_v2 = PolicyVersion(policy_id=policy_v2.id, version=1)
        session.add(pv_v1)
        session.add(pv_v2)
        await session.flush()

        pp_v1 = PoolPlayer(pool_id=pool_v1.id, policy_version_id=pv_v1.id)
        pp_v2 = PoolPlayer(pool_id=pool_v2.id, policy_version_id=pv_v2.id)
        session.add(pp_v1)
        session.add(pp_v2)
        await session.flush()

        job_v1 = JobRequest(
            job_type=JobType.episode,
            job={"assignments": [0]},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(uuid4())},
        )
        job_v2 = JobRequest(
            job_type=JobType.episode,
            job={"assignments": [0]},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(uuid4())},
        )
        session.add(job_v1)
        session.add(job_v2)
        await session.flush()

        session.add(JobPolicyVersion(job_id=job_v1.id, position=0, policy_version_id=pv_v1.id))
        session.add(JobPolicyVersion(job_id=job_v2.id, position=0, policy_version_id=pv_v2.id))
        await session.flush()

        match_v1 = Match(pool_id=pool_v1.id, job_id=job_v1.id, assignments=[0], status=MatchStatus.completed)
        match_v2 = Match(pool_id=pool_v2.id, job_id=job_v2.id, assignments=[0], status=MatchStatus.completed)
        session.add(match_v1)
        session.add(match_v2)
        await session.flush()

        session.add(MatchPlayer(match_id=match_v1.id, pool_player_id=pp_v1.id, policy_index=0, score=1.0))
        session.add(MatchPlayer(match_id=match_v2.id, pool_player_id=pp_v2.id, policy_index=0, score=2.0))
        await session.flush()

        return {
            "season_name": "beta",
            "v1_policy_version_id": str(pv_v1.id),
            "v2_policy_version_id": str(pv_v2.id),
        }


@pytest_asyncio.fixture
async def seed_home_summary_data(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        season_beta_v1 = Season(name="beta", version=1, canonical=False, public=True)
        season_beta_v3 = Season(name="beta", version=3, canonical=True, public=True)
        season_test_v1 = Season(name="test-season", version=1, canonical=True, public=False)
        session.add(season_beta_v1)
        session.add(season_beta_v3)
        session.add(season_test_v1)
        await session.flush()

        for season in (season_beta_v1, season_beta_v3, season_test_v1):
            session.add(Pool(season_id=season.id, name="qualifying"))
            session.add(Pool(season_id=season.id, name="competition"))
        await session.flush()

        beta_v1_competition = (
            await session.execute(select(Pool).where(Pool.season_id == season_beta_v1.id, Pool.name == "competition"))
        ).scalar_one()
        beta_v3_competition = (
            await session.execute(select(Pool).where(Pool.season_id == season_beta_v3.id, Pool.name == "competition"))
        ).scalar_one()
        test_v1_competition = (
            await session.execute(select(Pool).where(Pool.season_id == season_test_v1.id, Pool.name == "competition"))
        ).scalar_one()

        policy_alpha = Policy(name="alpha", user_id="test-user")
        policy_beta = Policy(name="beta", user_id="test-user")
        policy_gamma = Policy(name="gamma", user_id="test-user")
        session.add(policy_alpha)
        session.add(policy_beta)
        session.add(policy_gamma)
        await session.flush()

        pv_alpha_old = PolicyVersion(policy_id=policy_alpha.id, version=1)
        pv_alpha_new = PolicyVersion(policy_id=policy_alpha.id, version=2)
        pv_beta = PolicyVersion(policy_id=policy_beta.id, version=1)
        pv_gamma = PolicyVersion(policy_id=policy_gamma.id, version=1)
        session.add(pv_alpha_old)
        session.add(pv_alpha_new)
        session.add(pv_beta)
        session.add(pv_gamma)
        await session.flush()

        pp_alpha_old = PoolPlayer(pool_id=beta_v1_competition.id, policy_version_id=pv_alpha_old.id)
        pp_alpha_new = PoolPlayer(pool_id=beta_v3_competition.id, policy_version_id=pv_alpha_new.id)
        pp_beta = PoolPlayer(pool_id=beta_v3_competition.id, policy_version_id=pv_beta.id)
        pp_gamma = PoolPlayer(pool_id=test_v1_competition.id, policy_version_id=pv_gamma.id)
        session.add(pp_alpha_old)
        session.add(pp_alpha_new)
        session.add(pp_beta)
        session.add(pp_gamma)
        await session.flush()

        for pool_id, pool_player, score in (
            (beta_v1_competition.id, pp_alpha_old, 10.0),
            (beta_v3_competition.id, pp_alpha_new, 20.0),
            (beta_v3_competition.id, pp_beta, 5.0),
            (test_v1_competition.id, pp_gamma, 30.0),
        ):
            episode = Episode(data_uri=f"s3://test/{uuid4()}.json")
            session.add(episode)
            await session.flush()
            job = JobRequest(
                job_type=JobType.episode,
                job={"assignments": [0]},
                user_id="test-user",
                status=JobStatus.completed,
                result={"episode_id": str(episode.id)},
            )
            session.add(job)
            await session.flush()
            session.add(JobPolicyVersion(job_id=job.id, position=0, policy_version_id=pool_player.policy_version_id))
            session.add(
                EpisodePolicy(
                    episode_id=episode.id,
                    policy_version_id=pool_player.policy_version_id,
                    num_agents=1,
                )
            )
            await session.flush()
            match = Match(pool_id=pool_id, job_id=job.id, assignments=[0], status=MatchStatus.completed)
            session.add(match)
            await session.flush()
            session.add(
                MatchPlayer(
                    match_id=match.id,
                    pool_player_id=pool_player.id,
                    policy_index=0,
                    score=score,
                )
            )
            await session.flush()

        return {
            "alpha_new_version_id": str(pv_alpha_new.id),
            "beta_version_id": str(pv_beta.id),
            "gamma_version_id": str(pv_gamma.id),
        }


@pytest_asyncio.fixture
async def seed_partial_freeplay_scores_data(stats_repo: str) -> dict:  # type: ignore[unused-arg]
    async with db_session() as session:
        season = Season(name="beta", version=3, canonical=True, public=True)
        session.add(season)
        await session.flush()

        competition_pool = Pool(season_id=season.id, name="competition")
        session.add(competition_pool)
        await session.flush()

        policy_alpha = Policy(name="alpha", user_id="test-user")
        policy_beta = Policy(name="beta-rival", user_id="other-user")
        session.add(policy_alpha)
        session.add(policy_beta)
        await session.flush()

        pv_alpha = PolicyVersion(policy_id=policy_alpha.id, version=1)
        pv_beta = PolicyVersion(policy_id=policy_beta.id, version=1)
        session.add(pv_alpha)
        session.add(pv_beta)
        await session.flush()

        pp_alpha = PoolPlayer(pool_id=competition_pool.id, policy_version_id=pv_alpha.id)
        pp_beta = PoolPlayer(pool_id=competition_pool.id, policy_version_id=pv_beta.id)
        session.add(pp_alpha)
        session.add(pp_beta)
        await session.flush()

        async def create_match(*, alpha_score: float, beta_score: float | None, episode_suffix: str):
            episode = Episode(data_uri=f"s3://test/{episode_suffix}.json")
            session.add(episode)
            await session.flush()

            job = JobRequest(
                job_type=JobType.episode,
                job={"assignments": [0, 1]},
                user_id="test-user",
                status=JobStatus.completed,
                result={"episode_id": str(episode.id)},
            )
            session.add(job)
            await session.flush()

            session.add(JobPolicyVersion(job_id=job.id, position=0, policy_version_id=pv_alpha.id))
            session.add(JobPolicyVersion(job_id=job.id, position=1, policy_version_id=pv_beta.id))
            session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pv_alpha.id, num_agents=1))
            session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pv_beta.id, num_agents=1))
            await session.flush()

            match = Match(pool_id=competition_pool.id, job_id=job.id, assignments=[0, 1], status=MatchStatus.completed)
            session.add(match)
            await session.flush()

            session.add(MatchPlayer(match_id=match.id, pool_player_id=pp_alpha.id, policy_index=0, score=alpha_score))
            session.add(MatchPlayer(match_id=match.id, pool_player_id=pp_beta.id, policy_index=1, score=beta_score))
            await session.flush()

        await create_match(alpha_score=10.0, beta_score=0.0, episode_suffix="complete")
        await create_match(alpha_score=100.0, beta_score=None, episode_suffix="partial")

        return {
            "policy_version_id": str(pv_alpha.id),
        }


class TestTournamentRouteSmoke:
    def test_list_seasons(self, test_client: TestClient, softmax_headers: dict):
        r = test_client.get("/tournament/seasons", headers=softmax_headers)
        assert r.status_code == 200
        seasons = r.json()
        assert isinstance(seasons, list)
        if seasons:
            assert seasons[0]["display_name"]
            assert isinstance(seasons[0]["summary"], str)
            assert "pools" in seasons[0]
            assert isinstance(seasons[0]["pools"], list)
            assert "entry_pool" in seasons[0]
            assert "leaderboard_pool" in seasons[0]
            assert seasons[0]["tournament_type"] in {"freeplay", "team"}
            assert seasons[0]["status"] in {"not_started", "in_progress", "complete"}
            assert "entrant_count" not in seasons[0]

    @pytest.mark.asyncio
    async def test_hidden_season_is_excluded_from_list_but_available_directly(
        self,
        test_client: TestClient,
        regular_headers: dict,
        softmax_headers: dict,
    ):
        async with db_session() as session:
            hidden_season = Season(name="beta", canonical=True, public=True, hidden=True)
            visible_season = Season(name="beta-cvc", canonical=True, public=True)
            session.add(hidden_season)
            session.add(visible_season)
            await session.flush()

        regular_response = test_client.get("/tournament/seasons", headers=regular_headers)
        assert regular_response.status_code == 200
        assert {season["name"] for season in regular_response.json()} == {"beta-cvc"}

        softmax_response = test_client.get("/tournament/seasons", headers=softmax_headers)
        assert softmax_response.status_code == 200
        assert {season["name"] for season in softmax_response.json()} == {"beta-cvc"}

        direct_response = test_client.get("/tournament/seasons/beta", headers=regular_headers)
        assert direct_response.status_code == 200
        assert direct_response.json()["name"] == "beta"
        assert direct_response.json()["public"] is True

    @pytest.mark.asyncio
    async def test_unregistered_season_is_excluded_from_list_and_unavailable_directly(
        self,
        test_client: TestClient,
        softmax_headers: dict,
    ):
        async with db_session() as session:
            removed_season = Season(name="removed-season", canonical=True, public=True)
            visible_season = Season(name="beta-cvc", canonical=True, public=True)
            session.add(removed_season)
            session.add(visible_season)
            await session.flush()

        list_response = test_client.get("/tournament/seasons", headers=softmax_headers)
        assert list_response.status_code == 200
        assert {season["name"] for season in list_response.json()} == {"beta-cvc"}

        direct_response = test_client.get("/tournament/seasons/removed-season", headers=softmax_headers)
        assert direct_response.status_code == 404

    @pytest.mark.asyncio
    async def test_among_them_season_is_registered_and_available_directly(
        self,
        test_client: TestClient,
        softmax_headers: dict,
    ):
        async with db_session() as session:
            season = Season(name="among-them", canonical=True, public=False, compat_version="0.26")
            session.add(season)
            await session.flush()

        direct_response = test_client.get("/tournament/seasons/among-them", headers=softmax_headers)
        assert direct_response.status_code == 200
        body = direct_response.json()
        assert body["name"] == "among-them"
        assert body["display_name"] == "Among Them"
        assert body["entry_pool"] == "competition"
        assert body["leaderboard_pool"] == "competition"
        assert body["compat_version"] == "0.26"
        assert body["public"] is False
        assert [pool["name"] for pool in body["pools"]] == ["competition"]

    @pytest.mark.asyncio
    async def test_list_available_compat_versions(self, test_client: TestClient):
        with _patch_compat_versions("0.6", "0.5"):
            response = test_client.get("/tournament/compat-versions")

        assert response.status_code == 200
        assert response.json() == ["0.6", "0.5"]

    @pytest.mark.asyncio
    async def test_get_season(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get(f"/tournament/seasons/{seed_season['season_name']}", headers=softmax_headers)
        assert r.status_code == 200
        season = r.json()
        assert season["display_name"]
        assert isinstance(season["summary"], str)
        assert season["status"] in {"not_started", "in_progress", "complete"}
        assert season["started_at"] is None or isinstance(season["started_at"], str)
        assert isinstance(season["entrant_count"], int)
        assert isinstance(season["active_entrant_count"], int)
        assert isinstance(season["match_count"], int)
        assert isinstance(season["stage_count"], int)
        assert "pools" in season
        assert "config_id" in season["pools"][0]

    @pytest.mark.asyncio
    async def test_get_season_includes_pool_config_id(self, test_client: TestClient, softmax_headers: dict):
        async with db_session() as session:
            season = Season(name="test-season", canonical=True)
            env_config = MettagridEnvConfig(config_hash="hash", config={"game": {"map_builder": {"seed": 0}}})
            session.add(season)
            session.add(env_config)
            await session.flush()

            session.add(Pool(season_id=season.id, name="qualifying", env_config_id=env_config.id))
            await session.flush()

        r = test_client.get("/tournament/seasons/test-season", headers=softmax_headers)
        assert r.status_code == 200
        pools = {pool["name"]: pool for pool in r.json()["pools"]}
        assert pools["qualifying"]["config_id"] == str(env_config.id)

    @pytest.mark.asyncio
    async def test_get_matches(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get(f"/tournament/seasons/{seed_season['season_name']}/matches", headers=softmax_headers)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    @pytest.mark.asyncio
    async def test_get_match(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get(f"/tournament/matches/{seed_season['match_id']}", headers=softmax_headers)
        assert r.status_code == 200

    @pytest.mark.asyncio
    async def test_get_leaderboard(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get(
            f"/tournament/seasons/{seed_season['season_name']}/leaderboard",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            assert "score_stddev" in data[0]

    @pytest.mark.asyncio
    async def test_top_performing_policies_by_season_uses_latest_submitted_season_version(
        self, test_client: TestClient, seed_versioned_season_memberships: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        response = test_client.get("/tournament/top-performing-policies-by-season", headers=owner_headers)

        assert response.status_code == 200
        assert response.json() == [
            {
                "best_rank": None,
                "canonical": True,
                "latest_submission": ANY,
                "policies": [
                    {
                        "entered_at": ANY,
                        "policy_id": ANY,
                        "policy_name": ANY,
                        "policy_version": 1,
                        "policy_version_id": seed_versioned_season_memberships["v2_policy_version_id"],
                        "rank": None,
                        "score": None,
                    }
                ],
                "season_display_name": "Beta",
                "season_name": "beta",
                "season_ref": "beta:v2",
                "season_version": 2,
                "total_policy_count": 1,
            },
        ]

    @pytest.mark.asyncio
    async def test_top_performing_policies_by_season_does_not_rebuild_full_leaderboards(
        self, test_client: TestClient, seed_versioned_season_memberships: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )

        with patch(
            "metta.app_backend.routes.tournament_routes._build_policy_leaderboard",
            side_effect=AssertionError("full leaderboard rebuild should not be used"),
        ):
            response = test_client.get("/tournament/top-performing-policies-by-season", headers=owner_headers)

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_season_ref_routes_target_specific_version(
        self, test_client: TestClient, seed_versioned_season_memberships: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )

        canonical_policies = test_client.get(
            f"/tournament/seasons/{seed_versioned_season_memberships['season_name']}/policies?mine=true",
            headers=owner_headers,
        )
        assert canonical_policies.status_code == 200
        assert [row["policy"]["id"] for row in canonical_policies.json()] == [
            seed_versioned_season_memberships["v2_policy_version_id"]
        ]

        historical_policies = test_client.get(
            f"/tournament/seasons/{seed_versioned_season_memberships['season_name']}:v1/policies?mine=true",
            headers=owner_headers,
        )
        assert historical_policies.status_code == 200
        assert [row["policy"]["id"] for row in historical_policies.json()] == [
            seed_versioned_season_memberships["v1_policy_version_id"]
        ]

        canonical_leaderboard = test_client.get(
            f"/tournament/seasons/{seed_versioned_season_memberships['season_name']}/leaderboard",
            headers=owner_headers,
        )
        assert canonical_leaderboard.status_code == 200
        assert isinstance(canonical_leaderboard.json(), list)

        historical_leaderboard = test_client.get(
            f"/tournament/seasons/{seed_versioned_season_memberships['season_name']}:v1/leaderboard",
            headers=owner_headers,
        )
        assert historical_leaderboard.status_code == 200
        assert isinstance(historical_leaderboard.json(), list)

    @pytest.mark.asyncio
    async def test_get_my_home_summary(self, test_client: TestClient, seed_home_summary_data: dict):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        response = test_client.get("/tournament/my-home-summary", headers=owner_headers)

        assert response.status_code == 200
        payload = response.json()
        assert payload["owned_policy_count"] == 3
        assert payload["has_submission"] is True
        assert payload["best_policy"] == {
            "policy_id": payload["best_policy"]["policy_id"],
            "policy_version_id": seed_home_summary_data["alpha_new_version_id"],
            "policy_name": "alpha",
            "policy_version": 2,
            "rank": 1,
            "score": 20.0,
            "season_name": "beta",
            "season_ref": "beta:v3",
            "season_version": 3,
            "season_display_name": "Beta",
            "canonical": True,
        }
        assert payload["latest_uploaded_policy"] == {
            "policy_id": payload["latest_uploaded_policy"]["policy_id"],
            "policy_version_id": seed_home_summary_data["gamma_version_id"],
            "policy_name": "gamma",
            "policy_version": 1,
            "created_at": payload["latest_uploaded_policy"]["created_at"],
        }
        assert payload["current_season_name"] == "beta"
        assert payload["recent_current_season_entries"] == [
            {
                "policy_id": payload["recent_current_season_entries"][0]["policy_id"],
                "policy_version_id": seed_home_summary_data["beta_version_id"],
                "policy_name": "beta",
                "policy_version": 1,
                "entered_at": payload["recent_current_season_entries"][0]["entered_at"],
            },
            {
                "policy_id": payload["recent_current_season_entries"][1]["policy_id"],
                "policy_version_id": seed_home_summary_data["alpha_new_version_id"],
                "policy_name": "alpha",
                "policy_version": 2,
                "entered_at": payload["recent_current_season_entries"][1]["entered_at"],
            },
        ]

    @pytest.mark.asyncio
    async def test_get_my_home_summary_does_not_rebuild_full_leaderboards(
        self, test_client: TestClient, seed_home_summary_data: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )

        with patch(
            "metta.app_backend.routes.tournament_routes._build_policy_leaderboard",
            side_effect=AssertionError("full leaderboard rebuild should not be used"),
        ):
            response = test_client.get("/tournament/my-home-summary", headers=owner_headers)

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_top_performing_policies_by_season_ignores_partially_scored_matches(
        self, test_client: TestClient, seed_partial_freeplay_scores_data: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )

        response = test_client.get("/tournament/top-performing-policies-by-season", headers=owner_headers)

        assert response.status_code == 200
        payload = response.json()
        assert payload[0]["best_rank"] == 1
        assert payload[0]["policies"] == [
            {
                "entered_at": payload[0]["policies"][0]["entered_at"],
                "policy_id": payload[0]["policies"][0]["policy_id"],
                "policy_name": "alpha",
                "policy_version": 1,
                "policy_version_id": seed_partial_freeplay_scores_data["policy_version_id"],
                "rank": 1,
                "score": 10.0,
            }
        ]

    @pytest.mark.asyncio
    async def test_get_my_home_summary_ignores_partially_scored_matches(
        self, test_client: TestClient, seed_partial_freeplay_scores_data: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )

        response = test_client.get("/tournament/my-home-summary", headers=owner_headers)

        assert response.status_code == 200
        payload = response.json()
        assert payload["best_policy"] == {
            "policy_id": payload["best_policy"]["policy_id"],
            "policy_version_id": seed_partial_freeplay_scores_data["policy_version_id"],
            "policy_name": "alpha",
            "policy_version": 1,
            "rank": 1,
            "score": 10.0,
            "season_name": "beta",
            "season_ref": "beta:v3",
            "season_version": 3,
            "season_display_name": "Beta",
            "canonical": True,
        }

    @pytest.mark.asyncio
    async def test_top_performing_policies_by_season_excludes_test_commissioner(
        self, test_client: TestClient, seed_versioned_season_memberships: dict
    ):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=True)
        )

        async with db_session() as session:
            season = Season(name="test-season", version=1, canonical=True, public=False)
            session.add(season)
            await session.flush()
            pool = Pool(season_id=season.id, name="competition")
            session.add(pool)
            await session.flush()
            policy = Policy(name=f"hidden-test-{uuid4().hex[:8]}", user_id="test-user")
            session.add(policy)
            await session.flush()
            policy_version = PolicyVersion(policy_id=policy.id, version=1)
            session.add(policy_version)
            await session.flush()
            pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=policy_version.id)
            session.add(pool_player)
            await session.flush()

        response = test_client.get("/tournament/top-performing-policies-by-season", headers=owner_headers)

        assert response.status_code == 200
        assert [season["season_name"] for season in response.json()] == ["beta"]

    @pytest.mark.asyncio
    async def test_top_performing_policies_by_season_excludes_unregistered_seasons(self, test_client: TestClient):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        season_name = f"removed-season-{uuid4().hex[:8]}"
        assert season_name not in SEASONS

        await _seed_policy_membership_for_user(season_name)

        response = test_client.get("/tournament/top-performing-policies-by-season", headers=owner_headers)

        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.asyncio
    async def test_get_my_home_summary_excludes_unregistered_seasons(self, test_client: TestClient):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        season_name = f"removed-season-{uuid4().hex[:8]}"
        assert season_name not in SEASONS

        await _seed_policy_membership_for_user(season_name)

        response = test_client.get("/tournament/my-home-summary", headers=owner_headers)

        assert response.status_code == 200
        payload = response.json()
        assert payload["has_submission"] is False
        assert payload["best_policy"] is None

    @pytest.mark.asyncio
    async def test_get_my_home_summary_excludes_test_commissioner(self, test_client: TestClient):
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=True)
        )

        async with db_session() as session:
            beta_season = Season(name="beta", version=1, canonical=True, public=True)
            test_season = Season(name="test-season", version=1, canonical=True, public=False)
            session.add(beta_season)
            session.add(test_season)
            await session.flush()

            beta_pool = Pool(season_id=beta_season.id, name="competition")
            test_pool = Pool(season_id=test_season.id, name="competition")
            session.add(beta_pool)
            session.add(test_pool)
            await session.flush()

            beta_policy = Policy(name=f"beta-home-{uuid4().hex[:8]}", user_id="test-user")
            test_policy = Policy(name=f"test-home-{uuid4().hex[:8]}", user_id="test-user")
            session.add(beta_policy)
            session.add(test_policy)
            await session.flush()

            beta_version = PolicyVersion(policy_id=beta_policy.id, version=1)
            test_version = PolicyVersion(policy_id=test_policy.id, version=1)
            session.add(beta_version)
            session.add(test_version)
            await session.flush()

            beta_pool_player = PoolPlayer(pool_id=beta_pool.id, policy_version_id=beta_version.id)
            test_pool_player = PoolPlayer(pool_id=test_pool.id, policy_version_id=test_version.id)
            session.add(beta_pool_player)
            session.add(test_pool_player)
            await session.flush()

            async def create_scored_match(pool_id: UUID, pool_player_id: UUID, policy_version_id: UUID, score: float):
                episode = Episode(data_uri=f"s3://test/{uuid4()}.json")
                session.add(episode)
                await session.flush()
                job = JobRequest(
                    job_type=JobType.episode,
                    job={"assignments": [0]},
                    user_id="test-user",
                    status=JobStatus.completed,
                    result={"episode_id": str(episode.id)},
                )
                session.add(job)
                await session.flush()
                session.add(JobPolicyVersion(job_id=job.id, position=0, policy_version_id=policy_version_id))
                session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=policy_version_id, num_agents=1))
                await session.flush()
                match = Match(pool_id=pool_id, job_id=job.id, assignments=[0], status=MatchStatus.completed)
                session.add(match)
                await session.flush()
                session.add(
                    MatchPlayer(
                        match_id=match.id,
                        pool_player_id=pool_player_id,
                        policy_index=0,
                        score=score,
                    )
                )
                await session.flush()

            await create_scored_match(beta_pool.id, beta_pool_player.id, beta_version.id, 10.0)
            await create_scored_match(test_pool.id, test_pool_player.id, test_version.id, 999.0)

        response = test_client.get("/tournament/my-home-summary", headers=owner_headers)

        assert response.status_code == 200
        assert response.json()["best_policy"]["season_name"] == "beta"
        assert response.json()["has_submission"] is True

    @pytest.mark.asyncio
    async def test_get_matches_policy_version_ids_uses_or_logic(
        self, test_client: TestClient, softmax_headers: dict, seed_or_logic_season: dict
    ):
        """Verify that filtering by multiple policy_version_ids uses OR logic.

        When a user has multiple policy versions (e.g. v1, v2, v3), the matches
        endpoint should return matches containing ANY of those versions, not
        matches containing ALL of them (which would typically be zero).
        """
        # Query for matches containing EITHER policy A OR policy B
        # With OR logic: should return 2 matches
        # With AND logic (bug): would return 0 matches
        r = test_client.get(
            f"/tournament/seasons/{seed_or_logic_season['season_name']}/matches"
            f"?policy_version_ids={seed_or_logic_season['pv_a_id']}"
            f"&policy_version_ids={seed_or_logic_season['pv_b_id']}",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 2, "policy_version_ids filter should use OR logic, returning matches with ANY policy"

        # Verify we got both matches
        match_ids = {m["id"] for m in data}
        assert seed_or_logic_season["match_a_id"] in match_ids
        assert seed_or_logic_season["match_b_id"] in match_ids

    @pytest.mark.asyncio
    async def test_roll_freeplay_season(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        with _patch_compat_versions("0.6"):
            response = test_client.post(
                f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/roll",
                json={"compat_version": "0.6"},
                headers=softmax_headers,
            )
        assert response.status_code == 200
        payload = response.json()
        assert payload["name"] == seed_rollable_freeplay_season["season_name"]
        assert payload["version"] == 2
        assert payload["canonical"] is True
        assert payload["tournament_type"] == "freeplay"
        assert payload["compat_version"] == "0.6"

        versions_response = test_client.get(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_name']}/versions",
            headers=softmax_headers,
        )
        assert versions_response.status_code == 200
        versions = versions_response.json()
        assert len(versions) == 2
        assert versions[0]["version"] == 2
        assert versions[0]["canonical"] is True
        assert versions[1]["version"] == 1
        assert versions[1]["canonical"] is False

    @pytest.mark.asyncio
    async def test_roll_team_season(self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict):
        with _patch_compat_versions("0.6"):
            response = test_client.post(
                f"/tournament/seasons/{seed_teams_season['season_id']}/roll",
                json={"compat_version": "0.6"},
                headers=softmax_headers,
            )
        assert response.status_code == 200
        payload = response.json()
        assert payload["name"] == seed_teams_season["season_name"]
        assert payload["version"] == 2
        assert payload["canonical"] is True
        assert payload["tournament_type"] == "team"
        assert payload["compat_version"] == "0.6"

    @pytest.mark.asyncio
    async def test_roll_freeplay_requires_compat_version(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        response = test_client.post(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/roll",
            json={"compat_version": "   "},
            headers=softmax_headers,
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "compat_version is required"

    @pytest.mark.asyncio
    async def test_roll_freeplay_requires_authentication(
        self, test_client: TestClient, seed_rollable_freeplay_season: dict
    ):
        response = test_client.post(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/roll",
            json={"compat_version": "0.6"},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Failed to authenticate"

    @pytest.mark.asyncio
    async def test_roll_freeplay_requires_softmax_membership(
        self, test_client: TestClient, regular_headers: dict, seed_rollable_freeplay_season: dict
    ):
        response = test_client.post(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/roll",
            json={"compat_version": "0.6"},
            headers=regular_headers,
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "User is not a softmax team member"

    @pytest.mark.asyncio
    async def test_roll_freeplay_by_season_id(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        with _patch_compat_versions("0.6"):
            response = test_client.post(
                f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/roll",
                json={"compat_version": "0.6"},
                headers=softmax_headers,
            )
        assert response.status_code == 200
        payload = response.json()
        assert payload["name"] == seed_rollable_freeplay_season["season_name"]
        assert payload["version"] == 2

    @pytest.mark.asyncio
    async def test_roll_freeplay_rejects_unavailable_compat_version(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        with _patch_compat_versions("0.5"):
            response = test_client.post(
                f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/roll",
                json={"compat_version": "0.6"},
                headers=softmax_headers,
            )
        assert response.status_code == 400
        assert response.json()["detail"].startswith("compat_version 0.6 is not available in")

    @pytest.mark.asyncio
    async def test_update_current_season_compat_version(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        with _patch_compat_versions("0.7", "0.6"):
            response = test_client.post(
                f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}"
                "/update-current-season-compat-version",
                json={"compat_version": "0.7"},
                headers=softmax_headers,
            )
        assert response.status_code == 200
        payload = response.json()
        assert payload["name"] == seed_rollable_freeplay_season["season_name"]
        assert payload["version"] == 1
        assert payload["canonical"] is True
        assert payload["compat_version"] == "0.7"

    @pytest.mark.asyncio
    async def test_update_current_season_compat_version_requires_value(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        response = test_client.post(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/update-current-season-compat-version",
            json={"compat_version": "   "},
            headers=softmax_headers,
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "compat_version is required"

    @pytest.mark.asyncio
    async def test_update_current_season_compat_version_rejects_unavailable(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        with _patch_compat_versions("0.6"):
            response = test_client.post(
                f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}"
                "/update-current-season-compat-version",
                json={"compat_version": "0.7"},
                headers=softmax_headers,
            )
        assert response.status_code == 400
        assert response.json()["detail"].startswith("compat_version 0.7 is not available in")

    @pytest.mark.asyncio
    async def test_get_current_season_visibility_requires_admin(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        response = test_client.get(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/current-season-visibility",
            headers=softmax_headers,
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "User is not a softmax admin"

    @pytest.mark.asyncio
    async def test_update_current_season_visibility(
        self, test_client: TestClient, softmax_headers: dict, seed_rollable_freeplay_season: dict
    ):
        async with db_session() as session:
            session.add(UserSettings(user_id=get_fake_softmax_user().id, admin=True))
            await session.flush()

        response = test_client.post(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/update-current-season-visibility",
            json={"public": False, "hidden": True},
            headers=softmax_headers,
        )
        assert response.status_code == 200
        assert response.json() == {"public": False, "hidden": True}

        visibility_response = test_client.get(
            f"/tournament/seasons/{seed_rollable_freeplay_season['season_id']}/current-season-visibility",
            headers=softmax_headers,
        )
        assert visibility_response.status_code == 200
        assert visibility_response.json() == {"public": False, "hidden": True}

    @pytest.mark.asyncio
    async def test_list_match_policy_logs_owner(self, test_client: TestClient, seed_public_season: dict):
        """Policy owner can list their policy logs in a match."""
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        files = ["policy_agent_0.txt"]
        with patch("boto3.client") as mock_boto:
            mock_s3 = MagicMock()
            mock_s3.list_objects_v2.return_value = {"Contents": [{"Key": f"jobs/xxx/{f}"} for f in files]}
            mock_boto.return_value = mock_s3

            r = test_client.get(
                f"/tournament/matches/{seed_public_season['match_id']}/{seed_public_season['policy_version_id']}/policy-logs",
                headers=owner_headers,
            )

        assert r.status_code == 200
        assert r.json() == files

    @pytest.mark.asyncio
    async def test_get_match_policy_log_owner(self, test_client: TestClient, seed_public_season: dict):
        """Policy owner can get a specific agent's policy log."""
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        with patch("boto3.client") as mock_boto:
            mock_s3 = MagicMock()
            mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: b"test log content")}
            mock_boto.return_value = mock_s3

            r = test_client.get(
                f"/tournament/matches/{seed_public_season['match_id']}/{seed_public_season['policy_version_id']}/policy-logs/0",
                headers=owner_headers,
            )

        assert r.status_code == 200
        assert r.text == "test log content"

    @pytest.mark.asyncio
    async def test_get_match_error_info_artifact_owner(self, test_client: TestClient, seed_public_season: dict):
        """Policy owner can get structured runner error info for a failed match."""
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        with patch("boto3.client") as mock_boto:
            mock_s3 = MagicMock()
            mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: b'{"error_type":"policy_error"}')}
            mock_boto.return_value = mock_s3

            r = test_client.get(
                f"/tournament/matches/{seed_public_season['match_id']}/{seed_public_season['policy_version_id']}/artifacts/error-info",
                headers=owner_headers,
            )

        assert r.status_code == 200
        assert r.json() == {"error_type": "policy_error"}

    @pytest.mark.asyncio
    async def test_match_policy_logs_forbidden_for_non_owner(
        self, test_client: TestClient, regular_headers: dict, seed_public_season: dict
    ):
        """Non-owner gets 403 when accessing another user's policy logs."""
        r = test_client.get(
            f"/tournament/matches/{seed_public_season['match_id']}/{seed_public_season['policy_version_id']}/policy-logs",
            headers=regular_headers,
        )
        assert r.status_code == 403

    @pytest.mark.asyncio
    async def test_match_policy_logs_forbidden_for_softmax_non_owner(
        self, test_client: TestClient, softmax_headers: dict, seed_public_season: dict
    ):
        """Softmax team members get 403 when accessing another user's policy logs."""
        r = test_client.get(
            f"/tournament/matches/{seed_public_season['match_id']}/{seed_public_season['policy_version_id']}/policy-logs",
            headers=softmax_headers,
        )
        assert r.status_code == 403

    @pytest.mark.asyncio
    async def test_get_match_policy_log_wrong_agent_forbidden(self, test_client: TestClient, seed_public_season: dict):
        """Requesting a log for an agent that doesn't run the specified policy returns 403."""
        owner_headers = get_user_headers(
            AuthContext(id="test-user", email="test@example.com", is_softmax_team_member=False)
        )
        r = test_client.get(
            f"/tournament/matches/{seed_public_season['match_id']}/{seed_public_season['policy_version_id']}/policy-logs/99",
            headers=owner_headers,
        )
        assert r.status_code == 403


class TestEpisodeRouteSmoke:
    @pytest.mark.asyncio
    async def test_get_episode(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get(f"/episodes/{seed_season['episode_id']}", headers=softmax_headers)
        assert r.status_code == 200

    @pytest.mark.asyncio
    async def test_list_episodes(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get("/episodes", headers=softmax_headers)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    @pytest.mark.asyncio
    async def test_list_episodes_by_policy(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get(f"/episodes?policy_version_id={seed_season['policy_version_id']}", headers=softmax_headers)
        assert r.status_code == 200

    @pytest.mark.asyncio
    async def test_list_episodes_by_tag(self, test_client: TestClient, softmax_headers: dict, seed_season: dict):
        r = test_client.get("/episodes?tags=map:arena", headers=softmax_headers)
        assert r.status_code == 200


class TestTeamRouteSmoke:
    @pytest.mark.asyncio
    async def test_get_teams(self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/teams",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["cogs"][0]["policy"] is not None
        assert "matches" in data[0]

    @pytest.mark.asyncio
    async def test_get_teams_filter_by_policy(
        self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict
    ):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/teams"
            f"?policy_version_id={seed_teams_season['policy_version_id']}",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        assert len(r.json()) >= 1

    @pytest.mark.asyncio
    async def test_get_team_leaderboard_by_type(
        self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict
    ):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/leaderboard/team/stage-1",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_get_score_policies_leaderboard_by_type(
        self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict
    ):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/leaderboard/score-policies/policy-scores-1",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            assert "team_ranks" in data[0]
            assert isinstance(data[0]["team_ranks"], list)

    @pytest.mark.asyncio
    async def test_get_score_policies_leaderboard(
        self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict
    ):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/score-policies-leaderboard",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    @pytest.mark.asyncio
    async def test_get_stages(self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/stages",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_get_progress(self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict):
        r = test_client.get(
            f"/tournament/seasons/{seed_teams_season['season_name']}/progress",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        data = r.json()
        assert "phase" in data

    @pytest.mark.asyncio
    async def test_start_season(self, test_client: TestClient, softmax_headers: dict, seed_teams_season: dict):
        r = test_client.post(
            f"/tournament/seasons/{seed_teams_season['season_name']}/start",
            headers=softmax_headers,
        )
        assert r.status_code == 200
        assert r.json()["started"] is True


class TestMcpEndpoint:
    def test_mcp_endpoint_mounted(self, test_client: TestClient):
        """Verify the /mcp endpoint is mounted by fastapi-mcp.

        A bare GET without MCP headers returns 406 (Not Acceptable) because
        the StreamableHTTP transport expects proper MCP protocol negotiation.
        404 would mean the route isn't mounted at all.
        """
        r = test_client.get("/mcp")
        assert r.status_code != 404

    def test_mcp_post_returns_session(self, test_client: TestClient):
        """Verify MCP responds to a proper initialize request."""
        r = test_client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0.1"},
                },
            },
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert r.status_code == 200

    def test_mcp_excludes_internal_routes(self, test_client: TestClient):
        with test_client as client:
            initialize = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "test", "version": "0.1"},
                    },
                },
                headers={"Accept": "application/json, text/event-stream"},
            )
            assert initialize.status_code == 200

            tools_response = client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                headers={
                    "Accept": "application/json, text/event-stream",
                    "mcp-session-id": initialize.headers["mcp-session-id"],
                },
            )
            assert tools_response.status_code == 200
            tool_names = {tool["name"] for tool in tools_response.json()["result"]["tools"]}
            app = cast(FastAPI, client.app)
            public_operation_ids = {
                operation["operationId"]
                for path_item in app.openapi()["paths"].values()
                for method, operation in path_item.items()
                if method in {"get", "post", "put", "patch", "delete"}
            }

        leaked = tool_names - public_operation_ids
        missing = public_operation_ids - tool_names
        assert not leaked, f"Non-public routes leaked into MCP: {sorted(leaked)}"
        assert not missing, f"Public routes missing from MCP: {sorted(missing)}"
