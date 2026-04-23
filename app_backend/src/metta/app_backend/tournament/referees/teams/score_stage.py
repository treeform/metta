from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

# pyright: reportArgumentType=false, reportCallIssue=false
# SQLModel Relationship() type annotations cause false positives on join()/selectinload()
from metta.app_backend.database import get_db
from metta.app_backend.models.tournament import Pool, PoolPlayer, Team
from metta.app_backend.tournament.referees.base import (
    LeaderboardStatsRow,
    MatchCounts,
    MatchRequest,
    PolicyRankRow,
    RefereeBase,
)
from metta.app_backend.tournament.teams.scoring import (
    compute_policy_placement_scores,
    compute_team_average_scores,
    rank_teams_by_score,
)
from mettagrid.config.mettagrid_config import MettaGridConfig


class ScoreStageReferee(RefereeBase):
    description: str

    def __init__(self, *, source_team_pool_name: str, top_k: int) -> None:
        self.source_team_pool_name = source_team_pool_name
        self.top_k = top_k
        self.description = f"Policy scores derived from top {top_k} team placements"

    def make_env(self, seed: int) -> MettaGridConfig:  # pragma: no cover
        raise RuntimeError("ScoreStageReferee does not schedule matches")

    def get_matches_to_schedule(
        self,
        players: list[PoolPlayer],
        match_counts: MatchCounts,
        limit: int = 0,
    ) -> list[MatchRequest]:  # type: ignore[unused-arg]
        return []

    async def _get_policy_placement_leaderboard(self, pool_id: UUID) -> list[tuple[UUID, float, list[int]]]:
        """Canonical team score-policies leaderboard semantics.

        If you change the filtering or scoring logic here, you must also update
        the optimized copy in
        get_team_policy_placement_leaderboard_for_policy_ids,
        which is used by:
        - get_top_performing_policies_by_season
        - get_my_home_summary
        """
        session = get_db()

        output_pool = (await session.execute(select(Pool).where(Pool.id == pool_id))).scalar_one()
        source_pool = (
            await session.execute(
                select(Pool)
                .where(Pool.season_id == output_pool.season_id)
                .where(Pool.name == self.source_team_pool_name)
            )
        ).scalar_one_or_none()
        if source_pool is None:
            return []

        teams_result = await session.execute(
            select(Team).where(Team.pool_id == source_pool.id).options(selectinload(Team.policy_versions))
        )
        teams = list(teams_result.scalars().all())
        if not teams:
            return []

        team_scores = await compute_team_average_scores(
            session,
            pool_id=source_pool.id,
            team_ids={team.id for team in teams},
        )
        ranked = rank_teams_by_score(teams, team_scores)

        pool_player_rows = await session.execute(
            select(PoolPlayer.policy_version_id)
            .where(PoolPlayer.pool_id == pool_id)
            .where(col(PoolPlayer.retired).is_(False))
        )
        output_policy_ids = [row[0] for row in pool_player_rows.all()]

        placement_scores = compute_policy_placement_scores(
            ranked,
            top_k=self.top_k,
            policy_ids=output_policy_ids,
        )
        leaderboard = [(pv_id, placement_scores[pv_id][0], placement_scores[pv_id][1]) for pv_id in output_policy_ids]
        # Sort by placement score (lower=better), then by team appearances descending
        # (more appearances = stronger signal), then by policy version id for determinism.
        return sorted(leaderboard, key=lambda row: (row[1], -len(row[2]), row[0]))

    async def get_leaderboard_with_stats(self, pool_id: UUID) -> list[LeaderboardStatsRow]:
        leaderboard = await self._get_policy_placement_leaderboard(pool_id)
        return [
            LeaderboardStatsRow(
                policy_version_id=pv_id,
                score=score,
                match_count=len(team_ranks),
                # Placement scores are aggregate ranks across teams, so there is no per-match score stddev to report.
                score_stddev=None,
            )
            for pv_id, score, team_ranks in leaderboard
        ]

    async def get_leaderboard_with_team_ranks(self, pool_id: UUID) -> list[tuple[UUID, float, list[int]]]:
        return await self._get_policy_placement_leaderboard(pool_id)


async def get_team_policy_placement_leaderboard_for_policy_ids(
    session: AsyncSession,
    *,
    source_pool_id: UUID,
    output_pool_id: UUID,
    target_policy_version_ids: set[UUID],
    top_k: int,
) -> dict[UUID, PolicyRankRow]:
    """Optimized variant of ScoreStageReferee._get_policy_placement_leaderboard.

    This is used by user-scoped summary endpoints that need canonical team
    placement ranks for a small set of policy ids without rebuilding an entire
    score-policies leaderboard. If ScoreStageReferee._get_policy_placement_leaderboard
    changes, update this function in lockstep.
    """
    if not target_policy_version_ids:
        return {}

    active_output_policy_ids = sorted(
        {
            policy_version_id
            for (policy_version_id,) in (
                await session.execute(
                    select(PoolPlayer.policy_version_id)
                    .where(PoolPlayer.pool_id == output_pool_id)
                    .where(col(PoolPlayer.retired).is_(False))
                )
            ).all()
        }
    )
    if not active_output_policy_ids:
        return {}

    teams = list(
        (
            await session.execute(
                select(Team).where(Team.pool_id == source_pool_id).options(selectinload(Team.policy_versions))
            )
        )
        .scalars()
        .all()
    )
    if not teams:
        return {}

    team_scores = await compute_team_average_scores(
        session,
        pool_id=source_pool_id,
        team_ids={team.id for team in teams},
    )
    ranked_teams = rank_teams_by_score(teams, team_scores)
    placement_scores = compute_policy_placement_scores(
        ranked_teams,
        top_k=top_k,
        policy_ids=active_output_policy_ids,
    )

    # Must match the sort key in _get_policy_placement_leaderboard: placement score
    # ascending, team appearances descending, then policy version id for determinism.
    sorted_rows = sorted(
        placement_scores.items(),
        key=lambda item: (item[1][0], -len(item[1][1]), item[0]),
    )
    all_ranks = {
        policy_version_id: PolicyRankRow(
            rank=index + 1,
            score=score,
            match_count=len(team_ranks),
        )
        for index, (policy_version_id, (score, team_ranks)) in enumerate(sorted_rows)
    }
    return {
        policy_version_id: rank_row
        for policy_version_id, rank_row in all_ranks.items()
        if policy_version_id in target_policy_version_ids
    }
