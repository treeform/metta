from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
# SQLModel query fields are typed as plain Python values, which causes false positives
# on join()/where()/order_by() expressions in query-heavy modules.
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.v2.events import record_league_policy_membership_placed_event
from metta.app_backend.v2.models import (
    Division,
    League,
    LeaguePolicyMembership,
    LeagueSubmission,
    LeagueSubmissionStatus,
)


async def policy_version_has_active_league_policy_membership(
    session: AsyncSession,
    league_id: UUID,
    policy_version_id: UUID,
) -> bool:
    result = await session.execute(
        select(LeaguePolicyMembership.id)
        .where(LeaguePolicyMembership.league_id == league_id)
        .where(LeaguePolicyMembership.policy_version_id == policy_version_id)
        .where(LeaguePolicyMembership.is_active.is_(True))
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _demote_other_active_champions(
    session: AsyncSession,
    *,
    league_id: UUID,
    player_id: PlayerId,
    keep_membership_id: UUID | None = None,
) -> None:
    active_champions = (
        (
            await session.execute(
                select(LeaguePolicyMembership)
                .where(LeaguePolicyMembership.league_id == league_id)
                .where(LeaguePolicyMembership.player_id == player_id)
                .where(LeaguePolicyMembership.is_active.is_(True))
                .where(LeaguePolicyMembership.is_champion.is_(True))
            )
        )
        .scalars()
        .all()
    )
    for membership in active_champions:
        if keep_membership_id is not None and membership.id == keep_membership_id:
            continue
        membership.is_champion = False


async def promote_league_policy_membership_to_champion(
    session: AsyncSession,
    membership: LeaguePolicyMembership,
) -> None:
    assert membership.player_id is not None, f"LeaguePolicyMembership {membership.id} is missing player_id"
    await _demote_other_active_champions(
        session,
        league_id=membership.league_id,
        player_id=membership.player_id,
        keep_membership_id=membership.id,
    )
    await session.flush()
    membership.is_champion = True


async def create_league_policy_membership(
    *,
    session: AsyncSession,
    league: League,
    division: Division,
    policy_version: PolicyVersion,
    submission: LeagueSubmission | None = None,
    is_champion: bool = True,
    notes: str | None = None,
) -> LeaguePolicyMembership:
    assert policy_version.player_id is not None, f"PolicyVersion {policy_version.id} is missing player_id"

    now = datetime.now(UTC)
    active_memberships = (
        (
            await session.execute(
                select(LeaguePolicyMembership)
                .where(LeaguePolicyMembership.league_id == league.id)
                .where(LeaguePolicyMembership.policy_version_id == policy_version.id)
                .where(LeaguePolicyMembership.is_active.is_(True))
                .order_by(LeaguePolicyMembership.start_time.desc())
            )
        )
        .scalars()
        .all()
    )

    for membership in active_memberships:
        membership.is_active = False
        membership.end_time = now

    membership = LeaguePolicyMembership(
        league_id=league.id,
        division_id=division.id,
        policy_version_id=policy_version.id,
        player_id=policy_version.player_id,
        is_active=True,
        is_champion=False,
        start_time=now,
        notes=notes,
    )
    session.add(membership)
    await session.flush()

    if is_champion:
        await promote_league_policy_membership_to_champion(session, membership)

    if submission is not None:
        submission_in_session = await session.get(LeagueSubmission, submission.id)
        if submission_in_session is not None:
            submission_in_session.status = LeagueSubmissionStatus.placed
            submission_in_session.league_policy_membership_id = membership.id

    await record_league_policy_membership_placed_event(
        session,
        league=league,
        division=division,
        membership=membership,
        policy_version=policy_version,
        submission=submission,
    )

    return membership


async def move_membership_to_division(
    *,
    session: AsyncSession,
    membership_id: UUID,
    to_division_id: UUID,
    reason: str,
) -> LeaguePolicyMembership:
    membership = await session.get(LeaguePolicyMembership, membership_id)
    assert membership is not None, f"LeaguePolicyMembership {membership_id} not found"

    target_division = await session.get(Division, to_division_id)
    assert target_division is not None, f"Division {to_division_id} not found"

    league = await session.get(League, membership.league_id)
    assert league is not None, f"League {membership.league_id} not found"

    policy_version = await session.get(PolicyVersion, membership.policy_version_id)
    assert policy_version is not None, f"PolicyVersion {membership.policy_version_id} not found"

    return await create_league_policy_membership(
        session=session,
        league=league,
        division=target_division,
        policy_version=policy_version,
        is_champion=membership.is_champion,
        notes=reason,
    )
