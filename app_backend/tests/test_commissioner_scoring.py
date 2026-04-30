from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Sequence, cast
from uuid import UUID, uuid4

import pytest
from sqlmodel import col, select

import metta.app_backend.database as database
from metta.app_backend.database import db_session
from metta.app_backend.models.episodes import Episode, EpisodePolicy, EpisodePolicyMetric
from metta.app_backend.models.job_request import JobRequest, JobStatus, JobType
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import Match, MatchPlayer, MatchStatus, Pool, PoolPlayer, Season
from metta.app_backend.tournament.commissioners.base import CommissionerBase, MembershipChangeRequest
from metta.app_backend.tournament.commissioners.teams.config import GameEnvGenerator, PolicyEvalStage
from metta.app_backend.tournament.referees.base import (
    MatchCounts,
    MatchRequest,
    RefereeBase,
    ScoredMatchData,
    get_freeplay_leaderboard_ranks_for_policy_ids,
)
from metta.app_backend.tournament.referees.bitworld import BitWorldSelfPlayReferee
from metta.app_backend.tournament.referees.four_score import FourScoreFreeplayReferee
from metta.app_backend.tournament.referees.leaderboard_rows import group_match_rows
from metta.app_backend.tournament.referees.role_win_rate import AmongThemRoleWinRateScorer
from metta.app_backend.tournament.referees.teams.policy_stage import MockPolicyStageReferee
from mettagrid import MettaGridConfig
from mettagrid.config.env_config import EnvConfig


class _TestCommissioner(CommissionerBase):
    season_name = "test-season"
    display_name = "Test Season"
    leaderboard_pool = "test-pool"
    referees: dict[str, object] = {"test-pool": object()}

    def get_new_submission_membership_changes(self, policy_version_id: UUID) -> list[MembershipChangeRequest]:
        return []

    async def get_membership_changes(self, pools: dict[str, Pool]) -> list[MembershipChangeRequest]:
        return []


class _TestReferee(RefereeBase):
    def make_env(self, seed: int) -> EnvConfig:
        raise NotImplementedError

    def get_matches_to_schedule(
        self,
        players: list[PoolPlayer],
        match_counts: MatchCounts,
        limit: int = 0,
    ) -> list[MatchRequest]:
        return []


class _ExecuteRowsResult:
    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self._rows = rows

    def all(self) -> list[SimpleNamespace]:
        return self._rows


class _RecordingLeaderboardSession:
    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self._rows = rows
        self.execute_count = 0
        self.queries: list[str] = []

    async def execute(self, query: object) -> _ExecuteRowsResult:
        self.execute_count += 1
        self.queries.append(str(query))
        return _ExecuteRowsResult(self._rows)


class _RecordingScorer:
    def __init__(self) -> None:
        self.scored_matches: list[ScoredMatchData] = []

    def compute_scores(
        self,
        policy_version_ids: Sequence[UUID],
        matches: Sequence[Any],
    ) -> dict[UUID, float]:
        self.scored_matches = [cast(ScoredMatchData, match) for match in matches]
        if not self.scored_matches:
            return {}
        first_match = self.scored_matches[0]
        return {policy_id: first_match.policy_scores[policy_id] for policy_id in policy_version_ids}


def _among_them_match(policy_scores: dict[UUID, float]) -> ScoredMatchData:
    policy_version_ids = list(policy_scores)
    return ScoredMatchData(
        match_id=uuid4(),
        policy_scores=policy_scores,
        assignments=list(range(len(policy_version_ids))),
        policy_version_ids=policy_version_ids,
        policy_agent_counts={policy_version_id: 1 for policy_version_id in policy_version_ids},
    )


def test_among_them_role_win_rate_scorer_sums_crew_and_imposter_win_percentages() -> None:
    policies = [uuid4() for _ in range(5)]

    matches = [
        _among_them_match(
            {
                policies[0]: 101.0,
                policies[1]: 100.0,
                policies[2]: 100.0,
                policies[3]: 100.0,
                policies[4]: 10.0,
            }
        ),
        _among_them_match(
            {
                policies[0]: 110.0,
                policies[1]: 3.0,
                policies[2]: 2.0,
                policies[3]: 1.0,
                policies[4]: 0.0,
            }
        ),
        _among_them_match(
            {
                policies[0]: 3.0,
                policies[1]: 110.0,
                policies[2]: 2.0,
                policies[3]: 1.0,
                policies[4]: 0.0,
            }
        ),
    ]

    scores = AmongThemRoleWinRateScorer().compute_scores(policies, matches)

    # Laplace prior: (wins+1)/(games+2)
    # Policy 0: crew (1+1)/(2+2)=0.5, imposter (1+1)/(1+2)=2/3 => 50 + 66.667.
    assert scores[policies[0]] == pytest.approx(100 * (2 / 4 + 2 / 3))
    # Policy 4: crew (0+1)/(2+2)=0.25, imposter (0+1)/(1+2)=1/3 => 25 + 33.333.
    assert scores[policies[4]] == pytest.approx(100 * (1 / 4 + 1 / 3))


def test_group_match_rows_collects_joined_agent_counts() -> None:
    match_id = uuid4()
    policy_a = uuid4()
    policy_b = uuid4()
    rows = [
        SimpleNamespace(
            match_id=match_id,
            assignments=[0, 1, 1],
            policy_index=0,
            score=1.0,
            policy_version_id=policy_a,
            num_agents=1,
        ),
        SimpleNamespace(
            match_id=match_id,
            assignments=[0, 1, 1],
            policy_index=1,
            score=2.0,
            policy_version_id=policy_b,
            num_agents=2,
        ),
    ]

    grouped = group_match_rows(rows, include_num_agents=True)

    assert grouped[match_id].players == [(0, 1.0, policy_a), (1, 2.0, policy_b)]
    assert grouped[match_id].policy_agent_counts == {policy_a: 1, policy_b: 2}


@pytest.mark.asyncio
async def test_get_leaderboard_with_stats_joins_episode_policy_agent_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    match_id = uuid4()
    policy_a = uuid4()
    policy_b = uuid4()
    session = _RecordingLeaderboardSession(
        [
            SimpleNamespace(
                match_id=match_id,
                assignments=[0, 1, 1],
                policy_index=0,
                score=1.0,
                policy_version_id=policy_a,
                num_agents=1,
            ),
            SimpleNamespace(
                match_id=match_id,
                assignments=[0, 1, 1],
                policy_index=1,
                score=2.0,
                policy_version_id=policy_b,
                num_agents=2,
            ),
        ]
    )
    scorer = _RecordingScorer()
    referee = _TestReferee()
    referee.scorer = cast(Any, scorer)
    monkeypatch.setattr(database, "get_db", lambda: session)

    leaderboard = await referee.get_leaderboard_with_stats(uuid4())

    assert session.execute_count == 1
    assert "LEFT OUTER JOIN episode_policies" in session.queries[0]
    assert " IN (" not in session.queries[0].upper()
    assert len(scorer.scored_matches) == 1
    assert scorer.scored_matches[0].policy_agent_counts == {policy_a: 1, policy_b: 2}
    assert {row.policy_version_id for row in leaderboard} == {policy_a, policy_b}


@pytest.mark.asyncio
async def test_sync_match_scores_uses_episode_policy_num_agents(stats_repo: str) -> None:
    commissioner = _TestCommissioner(season_id=uuid4())

    episode_id = uuid4()

    async with db_session() as session:
        season = Season(name=commissioner.season_name, canonical=True)
        session.add(season)
        await session.flush()
        commissioner.season_id = season.id

        pool = Pool(season_id=season.id, name=commissioner.leaderboard_pool)
        session.add(pool)
        await session.flush()

        policy_a = Policy(name=f"policy-a-{uuid4()}", user_id="test-user")
        policy_b = Policy(name=f"policy-b-{uuid4()}", user_id="test-user")
        session.add(policy_a)
        session.add(policy_b)
        await session.flush()

        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        session.add(pv_a)
        session.add(pv_b)
        await session.flush()
        await session.refresh(pv_a, attribute_names=["internal_id"])
        await session.refresh(pv_b, attribute_names=["internal_id"])
        if pv_a.internal_id is None or pv_b.internal_id is None:
            raise RuntimeError("PolicyVersion internal_id not set after insert")

        pool_player_a = PoolPlayer(pool_id=pool.id, policy_version_id=pv_a.id)
        pool_player_b = PoolPlayer(pool_id=pool.id, policy_version_id=pv_b.id)
        session.add(pool_player_a)
        session.add(pool_player_b)
        await session.flush()

        job = JobRequest(
            job_type=JobType.episode,
            job={},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(episode_id)},
        )
        session.add(job)
        await session.flush()

        # assignments say there is only 1 agent for policy A, but episode_policies
        # will record 2. The score should use the recorded episode count.
        match = Match(
            pool_id=pool.id,
            job_id=job.id,
            assignments=[0, 1],
            status=MatchStatus.completed,
        )
        session.add(match)
        await session.flush()

        session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player_a.id, policy_index=0))
        session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player_b.id, policy_index=1))

        episode = Episode(
            id=episode_id,
            data_uri="s3://test/episode.json",
            replay_url=None,
            thumbnail_url=None,
            attributes={},
            eval_task_id=None,
        )
        session.add(episode)
        await session.flush()
        await session.refresh(episode, attribute_names=["internal_id"])
        if episode.internal_id is None:
            raise RuntimeError("Episode internal_id not set after insert")

        session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pv_a.id, num_agents=2))
        session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pv_b.id, num_agents=1))

        session.add(
            EpisodePolicyMetric(
                episode_internal_id=episode.internal_id,
                pv_internal_id=pv_a.internal_id,
                metric_name="reward",
                value=10.0,
            )
        )
        session.add(
            EpisodePolicyMetric(
                episode_internal_id=episode.internal_id,
                pv_internal_id=pv_b.internal_id,
                metric_name="reward",
                value=3.0,
            )
        )

    async with db_session():
        updated = await commissioner._sync_match_scores()
        assert updated

    async with db_session() as session:
        rows = (
            await session.execute(
                select(PoolPlayer.policy_version_id, MatchPlayer.score)
                .join(MatchPlayer, col(MatchPlayer.pool_player_id) == col(PoolPlayer.id))
                .where(MatchPlayer.match_id == match.id)
            )
        ).all()
        scores_by_pv = {row.policy_version_id: row.score for row in rows}

        # Policy A: total reward 10.0, episode_policies says 2 agents => 5.0.
        assert scores_by_pv[pv_a.id] == pytest.approx(5.0)
        # Policy B: total reward 3.0, 1 agent => 3.0.
        assert scores_by_pv[pv_b.id] == pytest.approx(3.0)


@pytest.mark.asyncio
async def test_leaderboard_weighting_uses_episode_policy_num_agents(stats_repo: str) -> None:
    referee = _TestReferee()

    episode_id_1 = uuid4()
    episode_id_2 = uuid4()

    async with db_session() as session:
        season = Season(name="leaderboard-season", canonical=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="leaderboard-pool")
        session.add(pool)
        await session.flush()

        policy_a = Policy(name=f"policy-a-{uuid4()}", user_id="test-user")
        policy_b = Policy(name=f"policy-b-{uuid4()}", user_id="test-user")
        session.add(policy_a)
        session.add(policy_b)
        await session.flush()

        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        session.add(pv_a)
        session.add(pv_b)
        await session.flush()
        await session.refresh(pv_a, attribute_names=["internal_id"])
        await session.refresh(pv_b, attribute_names=["internal_id"])
        if pv_a.internal_id is None or pv_b.internal_id is None:
            raise RuntimeError("PolicyVersion internal_id not set after insert")

        pool_player_a = PoolPlayer(pool_id=pool.id, policy_version_id=pv_a.id)
        pool_player_b = PoolPlayer(pool_id=pool.id, policy_version_id=pv_b.id)
        session.add(pool_player_a)
        session.add(pool_player_b)
        await session.flush()

        job = JobRequest(
            job_type=JobType.episode,
            job={},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(episode_id_1)},
        )
        session.add(job)
        await session.flush()

        # assignments say there is only 1 agent for policy A, but episode_policies
        # will record 2. Leaderboard weighting should use the recorded counts.
        match = Match(
            pool_id=pool.id,
            job_id=job.id,
            assignments=[0, 1],
            status=MatchStatus.completed,
        )
        session.add(match)
        await session.flush()

        # Per-agent scores are based on episode_policies counts:
        # Policy A total 9.0 over 2 agents => 4.5.
        session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player_a.id, policy_index=0, score=4.5))
        session.add(MatchPlayer(match_id=match.id, pool_player_id=pool_player_b.id, policy_index=1, score=3.0))

        episode = Episode(
            id=episode_id_1,
            data_uri="s3://test/episode.json",
            replay_url=None,
            thumbnail_url=None,
            attributes={},
            eval_task_id=None,
        )
        session.add(episode)
        await session.flush()
        await session.refresh(episode, attribute_names=["internal_id"])
        if episode.internal_id is None:
            raise RuntimeError("Episode internal_id not set after insert")

        session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pv_a.id, num_agents=2))
        session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=pv_b.id, num_agents=1))

        session.add(
            EpisodePolicyMetric(
                episode_internal_id=episode.internal_id,
                pv_internal_id=pv_a.internal_id,
                metric_name="reward",
                value=9.0,
            )
        )
        session.add(
            EpisodePolicyMetric(
                episode_internal_id=episode.internal_id,
                pv_internal_id=pv_b.internal_id,
                metric_name="reward",
                value=3.0,
            )
        )

        job_2 = JobRequest(
            job_type=JobType.episode,
            job={},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(episode_id_2)},
        )
        session.add(job_2)
        await session.flush()

        match_2 = Match(
            pool_id=pool.id,
            job_id=job_2.id,
            assignments=[0, 1, 1],
            status=MatchStatus.completed,
        )
        session.add(match_2)
        await session.flush()

        # Second match has consistent counts and a low score for policy A so
        # the agent-share weighting affects the overall average.
        session.add(MatchPlayer(match_id=match_2.id, pool_player_id=pool_player_a.id, policy_index=0, score=0.0))
        session.add(MatchPlayer(match_id=match_2.id, pool_player_id=pool_player_b.id, policy_index=1, score=0.0))

        episode_2 = Episode(
            id=episode_id_2,
            data_uri="s3://test/episode-2.json",
            replay_url=None,
            thumbnail_url=None,
            attributes={},
            eval_task_id=None,
        )
        session.add(episode_2)
        await session.flush()
        await session.refresh(episode_2, attribute_names=["internal_id"])
        if episode_2.internal_id is None:
            raise RuntimeError("Episode internal_id not set after insert")

        session.add(EpisodePolicy(episode_id=episode_2.id, policy_version_id=pv_a.id, num_agents=1))
        session.add(EpisodePolicy(episode_id=episode_2.id, policy_version_id=pv_b.id, num_agents=2))

        session.add(
            EpisodePolicyMetric(
                episode_internal_id=episode_2.internal_id,
                pv_internal_id=pv_a.internal_id,
                metric_name="reward",
                value=0.0,
            )
        )
        session.add(
            EpisodePolicyMetric(
                episode_internal_id=episode_2.internal_id,
                pv_internal_id=pv_b.internal_id,
                metric_name="reward",
                value=0.0,
            )
        )

    async with db_session():
        leaderboard = await referee.get_leaderboard(pool.id)
        leaderboard_with_stats = await referee.get_leaderboard_with_stats(pool.id)

    scores_by_pv = {pv_id: score for pv_id, score, _ in leaderboard}
    stddev_by_pv = {row.policy_version_id: row.score_stddev for row in leaderboard_with_stats}
    # Policy A weighted score:
    # (4.5 * 2/3 + 0.0 * 1/3) / (2/3 + 1/3) => 3.0.
    assert scores_by_pv[pv_a.id] == pytest.approx(3.0)
    # Weighted stddev for A around mean=3.0:
    # sqrt((2/3*(4.5-3)^2 + 1/3*(0-3)^2) / (2/3+1/3)) => sqrt(4.5) ≈ 2.1213
    assert stddev_by_pv[pv_a.id] == pytest.approx(2.1213203435596424)


@pytest.mark.asyncio
async def test_bitworld_among_them_leaderboard_uses_role_win_rate_score(stats_repo: str) -> None:
    referee = BitWorldSelfPlayReferee()
    pool_id: UUID
    policy_ids: list[UUID]

    async with db_session() as session:
        season = Season(name=f"among-them-score-{uuid4()}", canonical=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="freeplay")
        session.add(pool)
        await session.flush()

        policies = [Policy(name=f"policy-{i}-{uuid4()}", user_id="test-user") for i in range(5)]
        session.add_all(policies)
        await session.flush()

        policy_versions = [PolicyVersion(policy_id=policy.id, version=1) for policy in policies]
        session.add_all(policy_versions)
        await session.flush()
        policy_ids = [policy_version.id for policy_version in policy_versions]

        pool_players = [
            PoolPlayer(pool_id=pool.id, policy_version_id=policy_version.id) for policy_version in policy_versions
        ]
        session.add_all(pool_players)
        await session.flush()

        async def add_scored_match(scores: list[float]) -> None:
            episode_id = uuid4()
            session.add(
                Episode(
                    id=episode_id,
                    data_uri=f"s3://test/{episode_id}.json",
                    replay_url=None,
                    thumbnail_url=None,
                    attributes={},
                    eval_task_id=None,
                )
            )
            job = JobRequest(
                job_type=JobType.episode,
                job={},
                user_id="test-user",
                status=JobStatus.completed,
                result={"episode_id": str(episode_id)},
            )
            session.add(job)
            await session.flush()
            match = Match(
                pool_id=pool.id,
                job_id=job.id,
                assignments=list(range(5)),
                status=MatchStatus.completed,
            )
            session.add(match)
            await session.flush()
            for policy_index, (pool_player, score) in enumerate(zip(pool_players, scores, strict=True)):
                session.add(
                    MatchPlayer(
                        match_id=match.id,
                        pool_player_id=pool_player.id,
                        policy_index=policy_index,
                        score=score,
                    )
                )
                session.add(
                    EpisodePolicy(
                        episode_id=episode_id,
                        policy_version_id=pool_player.policy_version_id,
                        num_agents=1,
                    )
                )

        await add_scored_match([101.0, 100.0, 100.0, 100.0, 10.0])
        await add_scored_match([110.0, 3.0, 2.0, 1.0, 0.0])
        await add_scored_match([3.0, 110.0, 2.0, 1.0, 0.0])
        pool_id = pool.id
        await session.commit()

    async with db_session() as session:
        leaderboard = await referee.get_leaderboard(pool_id)
        leaderboard_with_stats = await referee.get_leaderboard_with_stats(pool_id)
        optimized = await get_freeplay_leaderboard_ranks_for_policy_ids(
            session,
            leaderboard_pool_ids=[pool_id],
            target_policy_version_ids={policy_ids[0], policy_ids[4]},
            role_win_rate_pool_ids={pool_id},
        )

    scores_by_policy = {policy_version_id: score for policy_version_id, score, _ in leaderboard}
    stddevs_by_policy = {row.policy_version_id: row.score_stddev for row in leaderboard_with_stats}
    assert scores_by_policy[policy_ids[0]] == pytest.approx(100 * (2 / 4 + 2 / 3))
    assert scores_by_policy[policy_ids[4]] == pytest.approx(100 * (1 / 4 + 1 / 3))
    assert stddevs_by_policy[policy_ids[0]] is None
    assert optimized[pool_id][policy_ids[0]].score == pytest.approx(100 * (2 / 4 + 2 / 3))
    assert optimized[pool_id][policy_ids[4]].score == pytest.approx(100 * (1 / 4 + 1 / 3))
    assert optimized[pool_id][policy_ids[0]].match_count == 3


@pytest.mark.asyncio
async def test_leaderboard_uses_assignments_when_episode_counts_missing(stats_repo: str) -> None:
    referee = MockPolicyStageReferee(
        stage=PolicyEvalStage(policies_per_team=1, matches_per_combo=1),
        game=GameEnvGenerator(num_agents=8),
    )
    pool_id: UUID
    pv_a_id: UUID
    pv_b_id: UUID

    async with db_session() as session:
        season = Season(name=f"leaderboard-no-episode-{uuid4()}", canonical=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="leaderboard-pool")
        session.add(pool)
        await session.flush()

        policy_a = Policy(name=f"policy-a-{uuid4()}", user_id="test-user")
        policy_b = Policy(name=f"policy-b-{uuid4()}", user_id="test-user")
        session.add(policy_a)
        session.add(policy_b)
        await session.flush()

        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        session.add(pv_a)
        session.add(pv_b)
        await session.flush()
        pv_a_id = pv_a.id
        pv_b_id = pv_b.id

        pool_player_a = PoolPlayer(pool_id=pool.id, policy_version_id=pv_a.id)
        pool_player_b = PoolPlayer(pool_id=pool.id, policy_version_id=pv_b.id)
        session.add(pool_player_a)
        session.add(pool_player_b)
        await session.flush()

        # No job_id / episode_id here: this matches mock tournament matches.
        match_1 = Match(
            pool_id=pool.id,
            assignments=[0, 0, 0, 1],
            status=MatchStatus.completed,
        )
        session.add(match_1)
        await session.flush()
        session.add(MatchPlayer(match_id=match_1.id, pool_player_id=pool_player_a.id, policy_index=0, score=1.0))
        session.add(MatchPlayer(match_id=match_1.id, pool_player_id=pool_player_b.id, policy_index=1, score=0.0))

        match_2 = Match(
            pool_id=pool.id,
            assignments=[0, 1, 1, 1],
            status=MatchStatus.completed,
        )
        session.add(match_2)
        await session.flush()
        session.add(MatchPlayer(match_id=match_2.id, pool_player_id=pool_player_a.id, policy_index=0, score=0.0))
        session.add(MatchPlayer(match_id=match_2.id, pool_player_id=pool_player_b.id, policy_index=1, score=0.5))
        pool_id = pool.id

    async with db_session():
        leaderboard = await referee.get_leaderboard(pool_id)

    scores_by_pv = {pv_id: score for pv_id, score, _ in leaderboard}
    matches_by_pv = {pv_id: match_count for pv_id, _, match_count in leaderboard}

    # Policy A: 1.0 * (3/4) + 0.0 * (1/4) = 0.75
    assert scores_by_pv[pv_a_id] == pytest.approx(0.75)
    # Policy B: 0.0 * (1/4) + 0.5 * (3/4) = 0.375
    assert scores_by_pv[pv_b_id] == pytest.approx(0.375)
    assert matches_by_pv[pv_a_id] == 2
    assert matches_by_pv[pv_b_id] == 2


@pytest.mark.asyncio
async def test_four_score_sync_match_scores_mix_real_team_rewards_by_assignment(stats_repo: str) -> None:
    commissioner = _TestCommissioner(season_id=uuid4())
    referee = FourScoreFreeplayReferee()
    assignments = referee.match_configurations[0]
    episode_id = uuid4()

    env = referee.make_env(seed=42)
    assert isinstance(env, MettaGridConfig)
    game_map = env.game.map_builder.create().build_for_num_agents(env.game.num_agents)
    team_slots: dict[int, list[int]] = {team_id: [] for team_id in range(4)}
    agent_idx = 0

    for row in game_map.grid.tolist():
        for cell in row:
            if not isinstance(cell, str) or not cell.startswith("agent"):
                continue
            assert cell.startswith("agent.team_"), cell
            team_id = int(cell.rsplit("_", 1)[1])
            team_slots[team_id].append(agent_idx)
            agent_idx += 1

    team_reward_per_agent = {0: 8.0, 1: 4.0, 2: 2.0, 3: 0.0}
    reward_totals_by_policy_index = {policy_index: 0.0 for policy_index in range(4)}
    agent_counts_by_policy_index = {policy_index: 0 for policy_index in range(4)}
    for team_id, slots in team_slots.items():
        for slot in slots:
            policy_index = assignments[slot]
            reward_totals_by_policy_index[policy_index] += team_reward_per_agent[team_id]
            agent_counts_by_policy_index[policy_index] += 1

    async with db_session() as session:
        season = Season(name=f"four-score-season-{uuid4()}", canonical=True)
        session.add(season)
        await session.flush()
        commissioner.season_id = season.id

        pool = Pool(season_id=season.id, name=commissioner.leaderboard_pool)
        session.add(pool)
        await session.flush()

        policy_versions: list[PolicyVersion] = []
        pool_players: list[PoolPlayer] = []
        for i in range(4):
            policy = Policy(name=f"four-score-policy-{i}-{uuid4()}", user_id="test-user")
            session.add(policy)
            await session.flush()

            pv = PolicyVersion(policy_id=policy.id, version=1)
            session.add(pv)
            await session.flush()
            await session.refresh(pv, attribute_names=["internal_id"])
            if pv.internal_id is None:
                raise RuntimeError("PolicyVersion internal_id not set after insert")

            pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv.id)
            session.add(pool_player)
            await session.flush()

            policy_versions.append(pv)
            pool_players.append(pool_player)

        job = JobRequest(
            job_type=JobType.episode,
            job={},
            user_id="test-user",
            status=JobStatus.completed,
            result={"episode_id": str(episode_id)},
        )
        session.add(job)
        await session.flush()

        match = Match(
            pool_id=pool.id,
            job_id=job.id,
            assignments=assignments,
            status=MatchStatus.completed,
        )
        session.add(match)
        await session.flush()

        for policy_index, pool_player in enumerate(pool_players):
            session.add(
                MatchPlayer(
                    match_id=match.id,
                    pool_player_id=pool_player.id,
                    policy_index=policy_index,
                )
            )

        episode = Episode(
            id=episode_id,
            data_uri="s3://test/four-score-episode.json",
            replay_url=None,
            thumbnail_url=None,
            attributes={},
            eval_task_id=None,
        )
        session.add(episode)
        await session.flush()
        await session.refresh(episode, attribute_names=["internal_id"])
        if episode.internal_id is None:
            raise RuntimeError("Episode internal_id not set after insert")
        episode_internal_id = episode.internal_id

        for policy_index, pv in enumerate(policy_versions):
            pv_internal_id = pv.internal_id
            if pv_internal_id is None:
                raise RuntimeError("PolicyVersion internal_id not set after insert")
            session.add(
                EpisodePolicy(
                    episode_id=episode.id,
                    policy_version_id=pv.id,
                    num_agents=agent_counts_by_policy_index[policy_index],
                )
            )
            session.add(
                EpisodePolicyMetric(
                    episode_internal_id=episode_internal_id,
                    pv_internal_id=pv_internal_id,
                    metric_name="reward",
                    value=reward_totals_by_policy_index[policy_index],
                )
            )

    async with db_session():
        updated = await commissioner._sync_match_scores()
        assert updated

    async with db_session() as session:
        rows = (
            await session.execute(
                select(MatchPlayer.policy_index, MatchPlayer.score).where(MatchPlayer.match_id == match.id)
            )
        ).all()

    scores_by_policy_index = {row.policy_index: row.score for row in rows}
    for policy_index in range(4):
        expected = reward_totals_by_policy_index[policy_index] / agent_counts_by_policy_index[policy_index]
        assert scores_by_policy_index[policy_index] == pytest.approx(expected)
