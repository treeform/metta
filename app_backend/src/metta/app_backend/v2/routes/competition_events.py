from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter
from sqlalchemy.orm import selectinload
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.models import (
    CompetitionEvent,
    CompetitionEventAudience,
    CompetitionEventPublic,
    Division,
    DivisionId,
    League,
    LeagueId,
    Mod,
    Round,
    RoundId,
)
from metta.app_backend.v2.routes._shared import TEAM_AUTH

router = APIRouter(tags=["v2"])

_EVENT_EAGER = (
    selectinload(CompetitionEvent.player),
    selectinload(CompetitionEvent.policy_version).selectinload(PolicyVersion.policy),
    selectinload(CompetitionEvent.league).selectinload(League.game),
    selectinload(CompetitionEvent.league).selectinload(League.mod).selectinload(Mod.game),
    selectinload(CompetitionEvent.division).selectinload(Division.league).selectinload(League.game),
    selectinload(CompetitionEvent.division)
    .selectinload(Division.league)
    .selectinload(League.mod)
    .selectinload(Mod.game),
    selectinload(CompetitionEvent.round),
    selectinload(CompetitionEvent.league_policy_membership),
    selectinload(CompetitionEvent.submission),
)


@router.get("/competition-events", response_model=list[CompetitionEventPublic])
@timed_http_handler
async def list_events(
    league_id: LeagueId | None = None,
    division_id: DivisionId | None = None,
    round_id: RoundId | None = None,
    event_type: str | None = None,
    audience: CompetitionEventAudience | None = None,
    player_id: PlayerId | None = None,
    user_id: str | None = None,
    policy_version_id: UUID | None = None,
    limit: int = 50,
    _user: AuthContext = TEAM_AUTH,
) -> list[CompetitionEvent]:
    async with db_session(read_only=True) as session:
        stmt = (
            select(CompetitionEvent)
            .options(*_EVENT_EAGER)
            .order_by(CompetitionEvent.created_at.desc(), CompetitionEvent.id.desc())
            .limit(limit)
        )
        if league_id is not None:
            stmt = stmt.join(League, League.id == CompetitionEvent.league_id).where(League.league_id == league_id)
        if division_id is not None:
            stmt = stmt.join(Division, Division.id == CompetitionEvent.division_id).where(
                Division.division_id == division_id
            )
        if round_id is not None:
            stmt = stmt.join(Round, Round.id == CompetitionEvent.round_id).where(Round.round_id == round_id)
        if event_type is not None:
            stmt = stmt.where(CompetitionEvent.event_type == event_type)
        if audience is not None:
            stmt = stmt.where(CompetitionEvent.audience == audience)
        if player_id is not None:
            stmt = stmt.where(CompetitionEvent.player_id == player_id)
        if user_id is not None:
            stmt = stmt.where(CompetitionEvent.user_id == user_id)
        if policy_version_id is not None:
            stmt = stmt.where(CompetitionEvent.policy_version_id == policy_version_id)
        events = (await session.execute(stmt)).scalars().all()
    return list(events)
