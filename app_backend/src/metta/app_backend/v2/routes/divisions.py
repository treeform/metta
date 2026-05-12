from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateDivisionRequest
from metta.app_backend.v2.commissioners import (
    DivisionDescriptionContext,
    DivisionSnapshot,
    LeagueSnapshot,
    MembershipSnapshot,
    RoundSnapshot,
    get_commissioner,
)
from metta.app_backend.v2.coworlds import canonical_coworld_ids_by_name, league_public_with_canonical_coworld
from metta.app_backend.v2.models import (
    Division,
    DivisionId,
    DivisionPublic,
    Game,
    League,
    LeagueId,
    LeaguePolicyMembership,
    Mod,
    Round,
)
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    TEAM_AUTH,
    assert_league_coworld_backed,
    assert_league_enabled,
    can_access_private_v2_leagues,
    load_scalar_or_404,
    make_public_id_getter,
)

router = APIRouter(tags=["v2"])

_get_league = make_public_id_getter(League, League.league_id, "League")

_DIVISION_EAGER = (
    selectinload(Division.league).selectinload(League.game),
    selectinload(Division.league).selectinload(League.mod).selectinload(Mod.game),
)


async def _division_publics(session, divisions: list[Division]) -> list[DivisionPublic]:
    if not divisions:
        return []

    division_ids = [division.id for division in divisions]
    memberships = (
        (
            await session.execute(
                select(LeaguePolicyMembership)
                .where(LeaguePolicyMembership.division_id.in_(division_ids))
                .where(LeaguePolicyMembership.is_active.is_(True))
            )
        )
        .scalars()
        .all()
    )
    rounds = (
        (
            await session.execute(
                select(Round).where(Round.division_id.in_(division_ids)).order_by(Round.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    memberships_by_division: dict[UUID, list[LeaguePolicyMembership]] = {division.id: [] for division in divisions}
    for membership in memberships:
        memberships_by_division[membership.division_id].append(membership)

    rounds_by_division: dict[UUID, list[Round]] = {division.id: [] for division in divisions}
    for round_row in rounds:
        rounds_by_division[round_row.division_id].append(round_row)

    coworld_ids = await canonical_coworld_ids_by_name(
        session,
        [division.league.game.coworld_name for division in divisions if division.league.game.coworld_name],
    )
    public_divisions: list[DivisionPublic] = []
    for division in divisions:
        public = DivisionPublic.model_validate(division)
        public.league = league_public_with_canonical_coworld(division.league, coworld_ids)
        public.commissioner_description = get_commissioner(division.league.commissioner_key).describe_division(
            DivisionDescriptionContext(
                league=LeagueSnapshot.from_orm(division.league),
                division=DivisionSnapshot.from_orm(division),
                active_memberships=[MembershipSnapshot.from_orm(m) for m in memberships_by_division[division.id]],
                recent_rounds=[RoundSnapshot.from_orm(r) for r in rounds_by_division[division.id]],
            )
        )
        public_divisions.append(public)
    return public_divisions


@router.get("/divisions", response_model=list[DivisionPublic])
@timed_http_handler
async def list_divisions(
    league_id: LeagueId | None = None,
    user: AuthContext = SUBMITTER_AUTH,
) -> list[DivisionPublic]:
    async with db_session(read_only=True) as session:
        stmt = select(Division).options(*_DIVISION_EAGER).order_by(Division.created_at.desc())
        if league_id is not None:
            stmt = stmt.join(League, League.id == Division.league_id).where(League.league_id == league_id)
        else:
            stmt = stmt.join(League, League.id == Division.league_id)
        stmt = stmt.where(col(League.disabled_at).is_(None))
        stmt = stmt.join(Game, Game.id == League.game_id).where(col(Game.coworld_name).is_not(None))
        if not can_access_private_v2_leagues(user):
            stmt = stmt.where(col(League.public).is_(True))
        divisions = (await session.execute(stmt)).scalars().all()
        return await _division_publics(session, list(divisions))


@router.post("/divisions", response_model=DivisionPublic)
@timed_http_handler
async def create_division(request: V2CreateDivisionRequest, _user: AuthContext = TEAM_AUTH) -> DivisionPublic:
    league = await _get_league(request.league_id)
    assert_league_enabled(league)
    async with db_session() as session:
        await assert_league_coworld_backed(session, league)
        division = Division(
            league_id=league.id,
            name=request.name.strip(),
            level=request.level,
            description=request.description,
            notes=request.notes,
        )
        session.add(division)
        await session.commit()
        stmt = select(Division).options(*_DIVISION_EAGER).where(Division.id == division.id)
        created = await load_scalar_or_404(session, stmt, "Division", division.id)
        return (await _division_publics(session, [created]))[0]


@router.get("/divisions/{division_id}", response_model=DivisionPublic)
@timed_http_handler
async def get_division(division_id: DivisionId, user: AuthContext = SUBMITTER_AUTH) -> DivisionPublic:
    async with db_session(read_only=True) as session:
        stmt = select(Division).options(*_DIVISION_EAGER).where(Division.division_id == division_id)
        stmt = (
            stmt.join(League, League.id == Division.league_id)
            .where(col(League.disabled_at).is_(None))
            .join(Game, Game.id == League.game_id)
            .where(col(Game.coworld_name).is_not(None))
        )
        if not can_access_private_v2_leagues(user):
            stmt = stmt.where(col(League.public).is_(True))
        division = await load_scalar_or_404(session, stmt, "Division", division_id)
        return (await _division_publics(session, [division]))[0]
