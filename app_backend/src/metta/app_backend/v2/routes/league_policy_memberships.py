from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import (
    V2CreateLeaguePolicyMembershipRequest,
    V2UpdateLeaguePolicyMembershipRequest,
)
from metta.app_backend.v2.league_policy_memberships import (
    create_league_policy_membership,
    promote_league_policy_membership_to_champion,
)
from metta.app_backend.v2.models import (
    Division,
    DivisionId,
    Game,
    League,
    LeagueId,
    LeaguePolicyMembership,
    LeaguePolicyMembershipId,
    LeaguePolicyMembershipPublic,
    Mod,
)
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    TEAM_AUTH,
    assert_league_coworld_backed,
    assert_league_enabled,
    assert_policy_version_has_league_artifact,
    authenticated_player_id,
    can_access_private_v2_leagues,
    load_scalar_or_404,
    make_public_id_getter,
)

router = APIRouter(tags=["v2"])

_get_division = make_public_id_getter(Division, Division.division_id, "Division")
_get_league = make_public_id_getter(League, League.league_id, "League")
_get_policy_version = make_public_id_getter(PolicyVersion, PolicyVersion.id, "Policy version")

_MEMBERSHIP_EAGER = (
    selectinload(LeaguePolicyMembership.league).selectinload(League.game),
    selectinload(LeaguePolicyMembership.league).selectinload(League.mod).selectinload(Mod.game),
    selectinload(LeaguePolicyMembership.division).selectinload(Division.league).selectinload(League.game),
    selectinload(LeaguePolicyMembership.division)
    .selectinload(Division.league)
    .selectinload(League.mod)
    .selectinload(Mod.game),
    selectinload(LeaguePolicyMembership.policy_version).selectinload(PolicyVersion.policy),
    selectinload(LeaguePolicyMembership.player),
)


async def _load_league_policy_membership(session, membership_id: UUID) -> LeaguePolicyMembership:
    stmt = select(LeaguePolicyMembership).options(*_MEMBERSHIP_EAGER).where(LeaguePolicyMembership.id == membership_id)
    return await load_scalar_or_404(session, stmt, "League policy membership", membership_id)


@router.get("/league-policy-memberships", response_model=list[LeaguePolicyMembershipPublic])
@timed_http_handler
async def list_league_policy_memberships(
    league_id: LeagueId | None = None,
    division_id: DivisionId | None = None,
    policy_version_id: UUID | None = None,
    player_id: PlayerId | None = None,
    active_only: bool = False,
    champions_only: bool = False,
    mine: bool = Query(default=False),
    limit: int | None = Query(default=None, ge=1, le=1000),
    user: AuthContext = SUBMITTER_AUTH,
) -> list[LeaguePolicyMembership]:
    async with db_session(read_only=True) as session:
        stmt = (
            select(LeaguePolicyMembership)
            .join(League, League.id == LeaguePolicyMembership.league_id)
            .join(Game, Game.id == League.game_id)
            .options(*_MEMBERSHIP_EAGER)
            .where(col(League.disabled_at).is_(None))
            .where(col(Game.coworld_name).is_not(None))
            .order_by(LeaguePolicyMembership.start_time.desc(), LeaguePolicyMembership.created_at.desc())
        )
        if league_id is not None:
            stmt = stmt.where(League.league_id == league_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.where(col(League.public).is_(True))
        if division_id is not None:
            stmt = stmt.join(Division, Division.id == LeaguePolicyMembership.division_id).where(
                Division.division_id == division_id
            )
        if policy_version_id is not None:
            stmt = stmt.where(LeaguePolicyMembership.policy_version_id == policy_version_id)
        authenticated_player = authenticated_player_id(user)
        if player_id is not None:
            stmt = stmt.where(LeaguePolicyMembership.player_id == player_id)
        if authenticated_player is not None:
            stmt = stmt.where(LeaguePolicyMembership.player_id == authenticated_player)
        elif mine:
            stmt = stmt.where(
                col(LeaguePolicyMembership.player_id).in_(
                    select(Player.player_id)
                    .where(Player.owner_user_id == user.id)
                    .where(col(Player.disabled_at).is_(None))
                )
            )
        if active_only:
            stmt = stmt.where(LeaguePolicyMembership.is_active.is_(True))
        if champions_only:
            stmt = stmt.where(LeaguePolicyMembership.is_champion.is_(True))
        if limit is not None:
            stmt = stmt.limit(limit)
        memberships = (await session.execute(stmt)).scalars().all()
    return list(memberships)


@router.post("/league-policy-memberships", response_model=LeaguePolicyMembershipPublic)
@timed_http_handler
async def create_league_policy_membership_route(
    request: V2CreateLeaguePolicyMembershipRequest,
    _user: AuthContext = TEAM_AUTH,
) -> LeaguePolicyMembership:
    league = await _get_league(request.league_id)
    assert_league_enabled(league)
    division = await _get_division(request.division_id)
    if division.league_id != league.id:
        raise HTTPException(status_code=400, detail="division_id does not belong to league_id")
    policy_version = await _get_policy_version(request.policy_version_id)
    if policy_version.player_id is None:
        raise HTTPException(
            status_code=400,
            detail=f"Policy version {policy_version.id} must have a player_id to enter league play",
        )
    async with db_session(read_only=True) as session:
        await assert_league_coworld_backed(session, league)
        await assert_policy_version_has_league_artifact(session, league, policy_version)

    async with db_session() as session:
        membership = await create_league_policy_membership(
            session=session,
            league=league,
            division=division,
            policy_version=policy_version,
            is_champion=request.is_champion,
            notes=request.notes,
        )
        await session.commit()
        return await _load_league_policy_membership(session, membership.id)


@router.patch(
    "/league-policy-memberships/{league_policy_membership_id}",
    response_model=LeaguePolicyMembershipPublic,
)
@timed_http_handler
async def update_league_policy_membership(
    league_policy_membership_id: LeaguePolicyMembershipId,
    request: V2UpdateLeaguePolicyMembershipRequest,
    _user: AuthContext = TEAM_AUTH,
) -> LeaguePolicyMembership:
    async with db_session() as session:
        membership = (
            await session.execute(
                select(LeaguePolicyMembership)
                .where(LeaguePolicyMembership.league_policy_membership_id == league_policy_membership_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if membership is None:
            raise HTTPException(
                status_code=404,
                detail=f"League policy membership {league_policy_membership_id} not found",
            )
        if not membership.is_active:
            raise HTTPException(
                status_code=409,
                detail=f"League policy membership {league_policy_membership_id} is inactive",
            )
        league = await session.get(League, membership.league_id)
        assert league is not None, f"League {membership.league_id} not found"
        assert_league_enabled(league)
        await assert_league_coworld_backed(session, league)

        if request.is_champion:
            if membership.player_id is None:
                raise HTTPException(
                    status_code=409,
                    detail=f"League policy membership {league_policy_membership_id} has no player_id",
                )
            await promote_league_policy_membership_to_champion(session, membership)
        else:
            membership.is_champion = False
        await session.commit()
        return await _load_league_policy_membership(session, membership.id)
