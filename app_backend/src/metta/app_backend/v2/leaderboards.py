from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.v2.models import (
    LeaderboardRecentRoundPublic,
    Round,
    RoundCompletedRankingShift,
    RoundResult,
    RoundStatus,
)

DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW = 48


class DivisionLeaderboardSnapshot(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    rank: int
    avg_score: float
    rounds_played: int
    policy_version_ids: set[UUID] = Field(default_factory=set)
    recent_rounds: list[LeaderboardRecentRoundPublic] | None = None


class _LeaderboardAgg(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    policy_version_ids: set[UUID] = Field(default_factory=set)
    scores: list[float] = Field(default_factory=list)


class PlayerRoundResult(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    policy_version_id: UUID
    round_id: UUID
    score: float
    rank: int


def _aggregate_player_round_results(
    result_rows: list[tuple[RoundResult, PolicyVersion, Player | None]],
) -> list[PlayerRoundResult]:
    player_rounds: dict[tuple[PlayerId, UUID], PlayerRoundResult] = {}
    for result, policy_version, player in result_rows:
        assert policy_version.player_id is not None, f"PolicyVersion {policy_version.id} is missing player_id"
        player_id = policy_version.player_id
        key = (player_id, result.round_id)
        current = player_rounds.get(key)
        if current is None or (result.score, -result.rank) > (current.score, -current.rank):
            player_rounds[key] = PlayerRoundResult(
                player_id=player_id,
                player_name=None if player is None else player.name,
                policy_version_id=policy_version.id,
                round_id=result.round_id,
                score=result.score,
                rank=result.rank,
            )
    return list(player_rounds.values())


def compare_division_leaderboard_snapshots(
    before: list[DivisionLeaderboardSnapshot],
    after: list[DivisionLeaderboardSnapshot],
) -> list[RoundCompletedRankingShift]:
    before_by_player = {entry.player_id: entry for entry in before}
    shifts: list[RoundCompletedRankingShift] = []
    for after_entry in after:
        before_entry = before_by_player.get(after_entry.player_id)
        if before_entry is None or before_entry.rank != after_entry.rank:
            shifts.append(
                RoundCompletedRankingShift(
                    player_id=after_entry.player_id,
                    player_name=after_entry.player_name,
                    previous_rank=None if before_entry is None else before_entry.rank,
                    current_rank=after_entry.rank,
                    rank_delta=None if before_entry is None else before_entry.rank - after_entry.rank,
                    avg_score=after_entry.avg_score,
                    rounds_played=after_entry.rounds_played,
                )
            )
    return shifts


async def load_division_leaderboard_snapshot(
    session: AsyncSession,
    *,
    division_id: UUID,
    include_recent_rounds: int = 0,
) -> list[DivisionLeaderboardSnapshot]:
    completed_rounds = list(
        (
            await session.execute(
                select(Round)
                .where(Round.division_id == division_id)
                .where(Round.status == RoundStatus.completed)
                .order_by(Round.round_number.desc())
                .limit(DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW)
            )
        )
        .scalars()
        .all()
    )
    completed_round_ids = [round_row.id for round_row in completed_rounds]

    recent_rounds: list[Round] = []
    if include_recent_rounds > 0:
        recent_rounds = list(
            (
                await session.execute(
                    select(Round)
                    .where(Round.division_id == division_id)
                    .order_by(Round.round_number.desc())
                    .limit(include_recent_rounds)
                )
            )
            .scalars()
            .all()
        )

    if not completed_round_ids and not recent_rounds:
        return []

    scored_round_ids = list({*completed_round_ids, *{r.id for r in recent_rounds}})
    result_rows = []
    if scored_round_ids:
        result_rows = (
            await session.execute(
                select(RoundResult, PolicyVersion, Player)
                .join(PolicyVersion, PolicyVersion.id == RoundResult.policy_version_id)
                .outerjoin(Player, Player.player_id == PolicyVersion.player_id)
                .where(RoundResult.round_id.in_(scored_round_ids))
            )
        ).all()

    completed_set = set(completed_round_ids)
    player_round_results = _aggregate_player_round_results(result_rows)
    aggs: dict[PlayerId, _LeaderboardAgg] = {}
    for player_round in player_round_results:
        if player_round.round_id not in completed_set:
            continue
        if player_round.player_id not in aggs:
            aggs[player_round.player_id] = _LeaderboardAgg(
                player_id=player_round.player_id,
                player_name=player_round.player_name,
            )
        aggs[player_round.player_id].policy_version_ids.add(player_round.policy_version_id)
        aggs[player_round.player_id].scores.append(player_round.score)

    ranks_by_round_and_player = {
        (player_round.round_id, player_round.player_id): player_round.rank for player_round in player_round_results
    }
    scores_by_round_and_player = {
        (player_round.round_id, player_round.player_id): player_round.score for player_round in player_round_results
    }

    def build_recent_rounds(player_id: PlayerId) -> list[LeaderboardRecentRoundPublic] | None:
        if not recent_rounds:
            return None
        out: list[LeaderboardRecentRoundPublic] = []
        for r in recent_rounds:
            rank = ranks_by_round_and_player.get((r.id, player_id))
            score = scores_by_round_and_player.get((r.id, player_id))
            out.append(
                LeaderboardRecentRoundPublic(
                    id=r.round_id,
                    round_number=r.round_number,
                    status=r.status,
                    rank=rank,
                    score=score,
                    started_at=r.started_at,
                    completed_at=r.completed_at,
                )
            )
        return out

    ranked_aggs = sorted(
        aggs.values(),
        key=lambda agg: (
            -(sum(agg.scores) / len(agg.scores)),
            agg.player_name or "",
            str(agg.player_id),
        ),
    )
    return [
        DivisionLeaderboardSnapshot(
            player_id=agg.player_id,
            player_name=agg.player_name,
            rank=rank,
            avg_score=sum(agg.scores) / len(agg.scores),
            rounds_played=len(agg.scores),
            policy_version_ids=agg.policy_version_ids,
            recent_rounds=build_recent_rounds(agg.player_id),
        )
        for rank, agg in enumerate(ranked_aggs, start=1)
    ]
