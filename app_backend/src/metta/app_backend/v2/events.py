from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.v2.models import (
    COMPETITION_EVENT_LEAGUE_POLICY_MEMBERSHIP_PLACED,
    COMPETITION_EVENT_ROUND_COMPLETED,
    CompetitionEvent,
    CompetitionEventAudience,
    Division,
    DivisionId,
    League,
    LeagueId,
    LeaguePolicyMembership,
    LeaguePolicyMembershipId,
    LeaguePolicyMembershipPlacedEventPayload,
    LeagueSubmission,
    Round,
    RoundCompletedEventPayload,
    RoundCompletedRankingShift,
    RoundId,
    RoundResult,
    RoundStatus,
    SubmissionId,
)


class DivisionRankSnapshot(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    rank: int
    avg_score: float
    rounds_played: int
    best_rank: int


class _DivisionRankAgg(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    scores: list[float] = Field(default_factory=list)
    best_rank: int


async def load_division_player_rankings(
    session: AsyncSession,
    *,
    division_id: UUID,
    extra_round_id: UUID | None = None,
) -> list[DivisionRankSnapshot]:
    completed_round_ids = list(
        (
            await session.execute(
                select(Round.id).where(Round.division_id == division_id).where(Round.status == RoundStatus.completed)
            )
        )
        .scalars()
        .all()
    )
    round_ids = {*completed_round_ids}
    if extra_round_id is not None:
        round_ids.add(extra_round_id)
    if not round_ids:
        return []

    result_rows = (
        await session.execute(
            select(RoundResult, PolicyVersion, Player)
            .join(PolicyVersion, PolicyVersion.id == RoundResult.policy_version_id)
            .outerjoin(Player, Player.player_id == PolicyVersion.player_id)
            .where(RoundResult.round_id.in_(list(round_ids)))
        )
    ).all()

    aggs: dict[PlayerId, _DivisionRankAgg] = {}
    for result, policy_version, player in result_rows:
        assert policy_version.player_id is not None, f"PolicyVersion {policy_version.id} is missing player_id"
        player_id = policy_version.player_id
        if player_id not in aggs:
            aggs[player_id] = _DivisionRankAgg(
                player_id=player_id,
                player_name=None if player is None else player.name,
                best_rank=result.rank,
            )
        aggs[player_id].scores.append(result.score)
        aggs[player_id].best_rank = min(aggs[player_id].best_rank, result.rank)

    ranked = sorted(
        aggs.values(),
        key=lambda agg: (
            -(sum(agg.scores) / len(agg.scores)),
            agg.best_rank,
            agg.player_name or "",
            str(agg.player_id),
        ),
    )
    return [
        DivisionRankSnapshot(
            player_id=agg.player_id,
            player_name=agg.player_name,
            rank=rank,
            avg_score=sum(agg.scores) / len(agg.scores),
            rounds_played=len(agg.scores),
            best_rank=agg.best_rank,
        )
        for rank, agg in enumerate(ranked, start=1)
    ]


def _noun(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


def _rank_shift_summary(shifts: list[RoundCompletedRankingShift]) -> str:
    if not shifts:
        return "division rankings were unchanged"

    new_count = sum(1 for shift in shifts if shift.previous_rank is None)
    improved_count = sum(1 for shift in shifts if shift.rank_delta is not None and shift.rank_delta > 0)
    dropped_count = sum(1 for shift in shifts if shift.rank_delta is not None and shift.rank_delta < 0)
    parts: list[str] = []
    if new_count:
        parts.append(f"{new_count} new {_noun(new_count, 'ranked player', 'ranked players')}")
    if improved_count:
        parts.append(f"{improved_count} moved up")
    if dropped_count:
        parts.append(f"{dropped_count} moved down")
    return ", ".join(parts)


async def record_round_completed_event(
    session: AsyncSession,
    *,
    round_row: Round,
    league: League,
    division: Division,
    before_rankings: list[DivisionRankSnapshot],
    result_count: int,
) -> None:
    after_rankings = await load_division_player_rankings(
        session,
        division_id=division.id,
        extra_round_id=round_row.id,
    )
    before_by_player = {ranking.player_id: ranking for ranking in before_rankings}
    shifts: list[RoundCompletedRankingShift] = []
    for after in after_rankings:
        before = before_by_player[after.player_id] if after.player_id in before_by_player else None
        if before is None or before.rank != after.rank:
            shifts.append(
                RoundCompletedRankingShift(
                    player_id=after.player_id,
                    player_name=after.player_name,
                    previous_rank=None if before is None else before.rank,
                    current_rank=after.rank,
                    rank_delta=None if before is None else before.rank - after.rank,
                    avg_score=after.avg_score,
                    rounds_played=after.rounds_played,
                )
            )
    payload = RoundCompletedEventPayload(
        league_id=LeagueId.validate(f"{LeagueId.prefix}{league.id}"),
        league_name=league.name,
        division_id=DivisionId.validate(f"{DivisionId.prefix}{division.id}"),
        division_name=division.name,
        round_id=RoundId.validate(f"{RoundId.prefix}{round_row.id}"),
        round_number=round_row.round_number,
        result_count=result_count,
        ranking_shifts=shifts,
    )
    summary = f"{result_count} {_noun(result_count, 'policy', 'policies')} scored; {_rank_shift_summary(shifts)}."
    session.add(
        CompetitionEvent(
            event_type=COMPETITION_EVENT_ROUND_COMPLETED,
            audience=CompetitionEventAudience.public,
            league_id=league.id,
            division_id=division.id,
            round_id=round_row.id,
            headline=f"{division.name} round #{round_row.round_number} completed",
            summary=summary,
            payload=payload.model_dump(mode="json"),
        )
    )


async def record_league_policy_membership_placed_event(
    session: AsyncSession,
    *,
    league: League,
    division: Division,
    membership: LeaguePolicyMembership,
    policy_version: PolicyVersion,
    submission: LeagueSubmission | None = None,
) -> None:
    assert membership.player_id is not None, f"LeaguePolicyMembership {membership.id} is missing player_id"
    player = (await session.execute(select(Player).where(Player.player_id == membership.player_id))).scalar_one()
    policy = (await session.execute(select(Policy).where(Policy.id == policy_version.policy_id))).scalar_one()
    payload = LeaguePolicyMembershipPlacedEventPayload(
        league_id=league.league_id,
        league_name=league.name,
        division_id=division.division_id,
        division_name=division.name,
        league_policy_membership_id=LeaguePolicyMembershipId.validate(
            f"{LeaguePolicyMembershipId.prefix}{membership.id}"
        ),
        submission_id=None if submission is None else SubmissionId.validate(f"{SubmissionId.prefix}{submission.id}"),
        policy_version_id=policy_version.id,
        policy_label=f"{policy.name}:v{policy_version.version}",
        player_id=membership.player_id,
        player_name=player.name,
    )
    session.add(
        CompetitionEvent(
            event_type=COMPETITION_EVENT_LEAGUE_POLICY_MEMBERSHIP_PLACED,
            audience=CompetitionEventAudience.player,
            user_id=player.owner_user_id,
            player_id=membership.player_id,
            policy_version_id=policy_version.id,
            league_id=league.id,
            division_id=division.id,
            league_policy_membership_id=membership.id,
            submission_id=None if submission is None else submission.id,
            headline=f"{player.name} placed into {division.name}",
            summary=f"{payload.policy_label} entered {league.name}.",
            payload=payload.model_dump(mode="json"),
        )
    )
