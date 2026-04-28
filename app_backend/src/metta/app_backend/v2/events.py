from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.models.players import Player
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.v2.leaderboards import (
    DivisionLeaderboardSnapshot,
    compare_division_leaderboard_snapshots,
    load_division_leaderboard_snapshot,
)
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
    SubmissionId,
)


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
    before_rankings: list[DivisionLeaderboardSnapshot],
    result_count: int,
) -> None:
    after_rankings = await load_division_leaderboard_snapshot(
        session,
        division_id=division.id,
    )
    shifts = compare_division_leaderboard_snapshots(before_rankings, after_rankings)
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
