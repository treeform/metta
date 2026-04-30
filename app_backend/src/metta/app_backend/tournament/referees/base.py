import math
from abc import ABC, abstractmethod
from collections import defaultdict
from typing import NamedTuple
from uuid import UUID

from metta_alo.scoring import Scorer, WeightedScorer
from pydantic import BaseModel, Field
from sqlalchemy import Uuid, cast, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

# pyright: reportArgumentType=false, reportCallIssue=false
from metta.app_backend.models.episodes import EpisodePolicy
from metta.app_backend.models.job_request import JobRequest
from metta.app_backend.models.tournament import Match, MatchPlayer, MatchStatus, PoolPlayer
from metta.app_backend.tournament.referees.envs import GameEnvGenerator
from metta.app_backend.tournament.referees.leaderboard_rows import group_match_rows
from metta.app_backend.tournament.referees.role_win_rate import (
    AmongThemRoleWinRateScorer,
    build_scored_matches_from_rows,
)
from mettagrid.config.env_config import EnvConfig

# -- Match counts --


class MatchCountEntry(NamedTuple):
    completed: int
    failed: int
    in_progress: int

    @classmethod
    def zero(cls) -> "MatchCountEntry":
        return cls(completed=0, failed=0, in_progress=0)


MatchCountKey = tuple[tuple[UUID, ...], tuple[int, ...]]
MatchCounts = dict[MatchCountKey, MatchCountEntry]


class EpisodeTags(BaseModel):
    match_type: str
    team_size: int | None = None
    team_id: UUID | None = None
    game: str | None = None
    assignments: str | None = None


class MatchRequest(BaseModel):
    pool_player_ids: list[UUID]
    assignments: list[int]
    map_seed: int
    episode_tags: EpisodeTags
    seed: int
    team_id: UUID | None = None


class ScoredMatchData(BaseModel):
    match_id: UUID
    policy_scores: dict[UUID, float]
    assignments: list[int]
    policy_version_ids: list[UUID]
    policy_agent_counts: dict[UUID, int]
    episode_tags: EpisodeTags | None = None


class LeaderboardStatsRow(BaseModel):
    policy_version_id: UUID
    score: float
    match_count: int
    score_stddev: float | None = None
    score_percentiles: dict[int, float] = Field(default_factory=dict)


class PolicyRankRow(BaseModel):
    rank: int
    score: float
    match_count: int


def compute_weighted_score_stddev(
    policy_scores: dict[UUID, float],
    scored_matches: list[ScoredMatchData],
) -> dict[UUID, float | None]:
    weighted_sq_error_sums: dict[UUID, float] = defaultdict(float)
    weight_totals: dict[UUID, float] = defaultdict(float)

    for match in scored_matches:
        total_agents = sum(match.policy_agent_counts.values())
        if total_agents <= 0:
            continue

        for policy_version_id, score in match.policy_scores.items():
            if policy_version_id not in policy_scores:
                continue
            agent_count = match.policy_agent_counts.get(policy_version_id, 0)
            if agent_count <= 0:
                continue
            weight = agent_count / total_agents
            error = score - policy_scores[policy_version_id]
            weighted_sq_error_sums[policy_version_id] += error * error * weight
            weight_totals[policy_version_id] += weight

    stddev_by_policy: dict[UUID, float | None] = {}
    for policy_version_id in policy_scores:
        total_weight = weight_totals.get(policy_version_id, 0.0)
        if total_weight <= 0:
            stddev_by_policy[policy_version_id] = None
            continue
        variance = weighted_sq_error_sums.get(policy_version_id, 0.0) / total_weight
        stddev_by_policy[policy_version_id] = math.sqrt(max(variance, 0.0))

    return stddev_by_policy


def _weighted_percentile(
    values_with_weights: list[tuple[float, float]],
    percentile: float,
) -> float | None:
    if not values_with_weights:
        return None

    sorted_values = sorted(values_with_weights, key=lambda item: item[0])
    total_weight = sum(max(weight, 0.0) for _, weight in sorted_values)
    if total_weight <= 0:
        return None

    clamped = min(max(percentile, 0.0), 100.0)
    threshold = (clamped / 100.0) * total_weight
    cumulative = 0.0
    for value, weight in sorted_values:
        cumulative += max(weight, 0.0)
        if cumulative >= threshold:
            return value
    return sorted_values[-1][0]


def compute_weighted_score_percentiles(
    policy_scores: dict[UUID, float],
    scored_matches: list[ScoredMatchData],
    *,
    percentiles: tuple[float, ...] = tuple(float(p) for p in range(5, 100, 5)),
) -> dict[UUID, dict[int, float | None]]:
    weighted_scores: dict[UUID, list[tuple[float, float]]] = defaultdict(list)

    for match in scored_matches:
        total_agents = sum(match.policy_agent_counts.values())
        if total_agents <= 0:
            continue

        for policy_version_id, score in match.policy_scores.items():
            if policy_version_id not in policy_scores:
                continue
            agent_count = match.policy_agent_counts.get(policy_version_id, 0)
            if agent_count <= 0:
                continue
            weight = agent_count / total_agents
            weighted_scores[policy_version_id].append((score, weight))

    percentiles_by_policy: dict[UUID, dict[int, float | None]] = {}
    for policy_version_id in policy_scores:
        values = weighted_scores.get(policy_version_id, [])
        n = len(values)
        if n < len(percentiles):
            if n > 1:
                indices = [round(i * (len(percentiles) - 1) / (n - 1)) for i in range(n)]
            else:
                indices = [len(percentiles) // 2]
            capped = tuple(percentiles[i] for i in indices)
        else:
            capped = percentiles
        percentiles_by_policy[policy_version_id] = {int(p): _weighted_percentile(values, p) for p in capped}
    return percentiles_by_policy


class RefereeBase(ABC):
    description: str = ""
    env_name: str = ""
    num_agents: int | None = None
    game: GameEnvGenerator | None = None
    game_engine: str = "mettagrid"
    scorer: Scorer = WeightedScorer()

    @abstractmethod
    def make_env(self, seed: int) -> EnvConfig:
        pass

    @abstractmethod
    def get_matches_to_schedule(
        self,
        players: list[PoolPlayer],
        match_counts: MatchCounts,
        limit: int = 0,
    ) -> list[MatchRequest]:
        pass

    async def get_leaderboard(self, pool_id: UUID) -> list[tuple[UUID, float, int]]:
        """Returns list of (policy_version_id, score, match_count) sorted by score descending."""
        return [
            (row.policy_version_id, row.score, row.match_count)
            for row in await self.get_leaderboard_with_stats(pool_id)
        ]

    def compute_leaderboard_score_stats(
        self,
        all_policy_ids: set[UUID],
        scored_matches: list[ScoredMatchData],
    ) -> tuple[dict[UUID, float], dict[UUID, float | None], dict[UUID, dict[int, float | None]]]:
        scores = self.scorer.compute_scores(list(all_policy_ids), scored_matches)
        return (
            scores,
            compute_weighted_score_stddev(scores, scored_matches),
            compute_weighted_score_percentiles(scores, scored_matches),
        )

    async def get_leaderboard_with_stats(self, pool_id: UUID) -> list[LeaderboardStatsRow]:
        """Returns rows with mean score, match count, and score stddev.

        This is the canonical freeplay leaderboard semantics implementation.
        If you change the filtering or scoring logic here, you must also update
        the optimized copy in
        get_freeplay_leaderboard_ranks_for_policy_ids,
        which are used by:
        - get_top_performing_policies_by_season
        - get_my_home_summary
        """
        from metta.app_backend.database import get_db  # noqa: PLC0415

        session = get_db()

        # Single flat query replaces 4 separate ORM queries (match + 3 selectinloads).
        # Uses the composite index idx_matches_pool_status on (pool_id, status).
        rows = (
            await session.execute(
                select(
                    col(Match.id).label("match_id"),
                    Match.assignments,
                    MatchPlayer.policy_index,
                    MatchPlayer.score,
                    PoolPlayer.policy_version_id,
                    EpisodePolicy.num_agents,
                )
                .select_from(Match)
                .join(Match.job)
                .join(Match.players)
                .join(MatchPlayer.pool_player)
                .outerjoin(
                    EpisodePolicy,
                    (EpisodePolicy.episode_id == cast(JobRequest.episode_id, Uuid))
                    & (EpisodePolicy.policy_version_id == PoolPlayer.policy_version_id),
                )
                .where(Match.pool_id == pool_id)
                .where(Match.status == MatchStatus.completed)
                .where(JobRequest.episode_id.is_not(None))
            )
        ).all()

        if not rows:
            return []

        match_data = group_match_rows(rows, include_num_agents=True)

        # Build scored matches
        all_policy_ids: set[UUID] = set()
        match_counts: dict[UUID, int] = {}
        scored_matches: list[ScoredMatchData] = []

        for mid, md in match_data.items():
            if not md.players or any(score is None for _, score, _ in md.players):
                continue

            if not md.policy_agent_counts:
                continue

            policy_scores: dict[UUID, float] = {}
            policy_version_ids: list[UUID] = []
            for policy_index, score, pv_id in sorted(md.players, key=lambda x: x[0]):
                policy_scores[pv_id] = score
                if policy_index >= len(policy_version_ids):
                    policy_version_ids.append(pv_id)
                all_policy_ids.add(pv_id)
                match_counts[pv_id] = match_counts.get(pv_id, 0) + 1

            scored_matches.append(
                ScoredMatchData(
                    match_id=mid,
                    policy_scores=policy_scores,
                    assignments=md.assignments,
                    policy_version_ids=policy_version_ids,
                    policy_agent_counts=md.policy_agent_counts,
                )
            )

        if not scored_matches:
            return []

        scores, score_stddevs, score_percentiles = self.compute_leaderboard_score_stats(
            all_policy_ids,
            scored_matches,
        )
        results = [
            LeaderboardStatsRow(
                policy_version_id=policy_version_id,
                score=score,
                match_count=match_counts.get(policy_version_id, 0),
                score_stddev=score_stddevs.get(policy_version_id),
                score_percentiles={
                    k: v for k, v in score_percentiles.get(policy_version_id, {}).items() if v is not None
                },
            )
            for policy_version_id, score in scores.items()
        ]
        return sorted(results, key=lambda row: row.score, reverse=True)


async def get_freeplay_leaderboard_ranks_for_policy_ids(
    session: AsyncSession,
    *,
    leaderboard_pool_ids: list[UUID],
    target_policy_version_ids: set[UUID],
    role_win_rate_pool_ids: set[UUID] | None = None,
) -> dict[UUID, dict[UUID, PolicyRankRow]]:
    """Optimized variant of RefereeBase.get_leaderboard_with_stats.

    This is used by user-scoped summary endpoints that need canonical freeplay
    leaderboard ranks for a small set of policy ids without rebuilding an
    entire season leaderboard. If RefereeBase.get_leaderboard_with_stats
    changes, update this function in lockstep.
    """
    if not leaderboard_pool_ids or not target_policy_version_ids:
        return {}

    role_win_rate_pool_ids = (role_win_rate_pool_ids or set()).intersection(leaderboard_pool_ids)
    standard_pool_ids = [pool_id for pool_id in leaderboard_pool_ids if pool_id not in role_win_rate_pool_ids]
    results: dict[UUID, dict[UUID, PolicyRankRow]] = {}

    if role_win_rate_pool_ids:
        role_eligible_matches = (
            select(col(Match.id).label("match_id"))
            .select_from(Match)
            .join(Match.job)
            .join(Match.players)
            .where(col(Match.pool_id).in_(role_win_rate_pool_ids))
            .where(Match.status == MatchStatus.completed)
            .where(JobRequest.episode_id.is_not(None))  # pyright: ignore[reportAttributeAccessIssue]
            .group_by(col(Match.id))
            .having(func.count().filter(col(MatchPlayer.score).is_(None)) == 0)
        ).subquery()

        role_rows = (
            await session.execute(
                select(
                    col(Match.pool_id).label("pool_id"),
                    col(Match.id).label("match_id"),
                    Match.assignments,
                    MatchPlayer.policy_index,
                    MatchPlayer.score,
                    PoolPlayer.policy_version_id,
                    EpisodePolicy.num_agents,
                )
                .select_from(Match)
                .join(role_eligible_matches, role_eligible_matches.c.match_id == col(Match.id))
                .join(Match.job)
                .join(Match.players)
                .join(MatchPlayer.pool_player)
                .join(
                    EpisodePolicy,
                    (EpisodePolicy.episode_id == cast(JobRequest.episode_id, Uuid))
                    & (EpisodePolicy.policy_version_id == PoolPlayer.policy_version_id),
                )
                .where(col(Match.pool_id).in_(role_win_rate_pool_ids))
                .where(Match.status == MatchStatus.completed)
                .where(JobRequest.episode_id.is_not(None))  # pyright: ignore[reportAttributeAccessIssue]
                .where(col(MatchPlayer.score).is_not(None))
                .where(col(EpisodePolicy.num_agents).is_not(None))
            )
        ).all()

        matches_by_pool, match_counts_by_pool = build_scored_matches_from_rows(role_rows)
        role_scorer = AmongThemRoleWinRateScorer()
        for pool_id, matches in matches_by_pool.items():
            policy_ids = sorted({policy_version_id for match in matches for policy_version_id in match.policy_scores})
            scores = role_scorer.compute_scores(policy_ids, matches)
            ranked_scores = sorted(scores.items(), key=lambda row: row[1], reverse=True)
            for rank, (policy_version_id, score) in enumerate(ranked_scores, start=1):
                if policy_version_id not in target_policy_version_ids:
                    continue
                results.setdefault(pool_id, {})[policy_version_id] = PolicyRankRow(
                    rank=rank,
                    score=score,
                    match_count=match_counts_by_pool.get(pool_id, {}).get(policy_version_id, 0),
                )

    if not standard_pool_ids:
        return results

    # Keep this query semantically aligned with RefereeBase.get_leaderboard_with_stats.
    # In particular:
    # - only completed matches with a non-null episode_id count
    # - a match is ignored entirely if any participant score is null
    # - weighted scoring uses EpisodePolicy.num_agents shares within each match
    # - role-win-rate pools are handled above with their custom scorer
    eligible_matches = (
        select(col(Match.id).label("match_id"))
        .select_from(Match)
        .join(Match.job)
        .join(Match.players)
        .where(col(Match.pool_id).in_(standard_pool_ids))
        .where(Match.status == MatchStatus.completed)
        .where(JobRequest.episode_id.is_not(None))  # pyright: ignore[reportAttributeAccessIssue]
        .group_by(col(Match.id))
        .having(func.count().filter(col(MatchPlayer.score).is_(None)) == 0)
    ).subquery()

    match_rows = (
        select(  # pyright: ignore[reportCallIssue]
            col(Match.pool_id).label("pool_id"),
            col(Match.id).label("match_id"),
            col(PoolPlayer.policy_version_id).label("policy_version_id"),
            col(MatchPlayer.score).label("score"),
            col(EpisodePolicy.num_agents).label("num_agents"),
            func.sum(EpisodePolicy.num_agents).over(partition_by=Match.id).label("total_agents"),
        )
        .select_from(Match)
        .join(eligible_matches, eligible_matches.c.match_id == col(Match.id))
        .join(Match.job)
        .join(Match.players)
        .join(MatchPlayer.pool_player)
        .join(
            EpisodePolicy,
            (EpisodePolicy.episode_id == cast(JobRequest.episode_id, Uuid))
            & (EpisodePolicy.policy_version_id == PoolPlayer.policy_version_id),
        )
        .where(col(Match.pool_id).in_(standard_pool_ids))
        .where(Match.status == MatchStatus.completed)
        .where(JobRequest.episode_id.is_not(None))  # pyright: ignore[reportAttributeAccessIssue]
        .where(col(MatchPlayer.score).is_not(None))
        .where(col(EpisodePolicy.num_agents).is_not(None))
    ).subquery()

    aggregated_scores = (
        select(  # pyright: ignore[reportCallIssue]
            match_rows.c.pool_id,
            match_rows.c.policy_version_id,
            (
                func.sum(match_rows.c.score * match_rows.c.num_agents / match_rows.c.total_agents)
                / func.nullif(func.sum(match_rows.c.num_agents / match_rows.c.total_agents), 0)
            ).label("score"),
            func.count(func.distinct(match_rows.c.match_id)).label("match_count"),
        ).group_by(match_rows.c.pool_id, match_rows.c.policy_version_id)
    ).subquery()

    ranked_scores = (
        select(  # pyright: ignore[reportCallIssue]
            aggregated_scores.c.pool_id,
            aggregated_scores.c.policy_version_id,
            aggregated_scores.c.score,
            aggregated_scores.c.match_count,
            func.row_number()
            .over(
                partition_by=aggregated_scores.c.pool_id,
                order_by=aggregated_scores.c.score.desc(),
            )
            .label("rank"),
        )
    ).subquery()

    rows = (
        await session.execute(
            select(  # pyright: ignore[reportCallIssue]
                ranked_scores.c.pool_id,
                ranked_scores.c.policy_version_id,
                ranked_scores.c.rank,
                ranked_scores.c.score,
                ranked_scores.c.match_count,
            )
            .where(col(ranked_scores.c.policy_version_id).in_(sorted(target_policy_version_ids)))
            .where(col(ranked_scores.c.pool_id).in_(standard_pool_ids))
        )
    ).all()

    for pool_id, policy_version_id, rank, score, match_count in rows:
        if rank is None or score is None or match_count is None:
            continue
        results.setdefault(pool_id, {})[policy_version_id] = PolicyRankRow(
            rank=rank,
            score=float(score),
            match_count=match_count,
        )
    return results
