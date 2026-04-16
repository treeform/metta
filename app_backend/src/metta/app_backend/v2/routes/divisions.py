from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter
from sqlalchemy.orm import selectinload
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateDivisionRequest
from metta.app_backend.v2.models import Division, DivisionId, DivisionPublic, League, Mod
from metta.app_backend.v2.routes._shared import TEAM_AUTH, load_scalar_or_404, make_public_id_getter

router = APIRouter(tags=["v2"])

_get_league = make_public_id_getter(League, League.league_id, "League")

_DIVISION_EAGER = (
    selectinload(Division.league).selectinload(League.game),
    selectinload(Division.league).selectinload(League.mod).selectinload(Mod.game),
)


@router.get("/divisions", response_model=list[DivisionPublic])
@timed_http_handler
async def list_divisions(league_id: UUID | None = None, _user: AuthContext = TEAM_AUTH) -> list[Division]:
    async with db_session(read_only=True) as session:
        stmt = select(Division).options(*_DIVISION_EAGER).order_by(Division.created_at.desc())
        if league_id is not None:
            stmt = stmt.join(League, League.id == Division.league_id).where(League.league_id == league_id)
        divisions = (await session.execute(stmt)).scalars().all()
    return list(divisions)


@router.post("/divisions", response_model=DivisionPublic)
@timed_http_handler
async def create_division(request: V2CreateDivisionRequest, _user: AuthContext = TEAM_AUTH) -> Division:
    league = await _get_league(request.league_id)
    async with db_session() as session:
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
        return await load_scalar_or_404(session, stmt, "Division", division.id)


@router.get("/divisions/{division_id}", response_model=DivisionPublic)
@timed_http_handler
async def get_division(division_id: DivisionId, _user: AuthContext = TEAM_AUTH) -> Division:
    async with db_session(read_only=True) as session:
        stmt = select(Division).options(*_DIVISION_EAGER).where(Division.division_id == division_id)
        return await load_scalar_or_404(session, stmt, "Division", division_id)
