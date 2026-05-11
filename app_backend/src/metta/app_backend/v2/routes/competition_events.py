from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter
from sqlalchemy import and_, or_
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.models import (
    CompetitionEvent,
    CompetitionEventAudience,
    CompetitionEventPublic,
    Division,
    DivisionId,
    Game,
    League,
    LeagueId,
    Mod,
    Round,
    RoundId,
)
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    authenticated_player_id,
    can_access_private_v2_leagues,
)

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
    user: AuthContext = SUBMITTER_AUTH,
) -> list[CompetitionEvent]:
    can_see_private = can_access_private_v2_leagues(user)
    authenticated_player = authenticated_player_id(user)
    async with db_session(read_only=True) as session:
        stmt = (
            select(CompetitionEvent)
            .options(*_EVENT_EAGER)
            .order_by(CompetitionEvent.created_at.desc(), CompetitionEvent.id.desc())
            .limit(limit)
        )
        if league_id is not None:
            stmt = stmt.join(League, League.id == CompetitionEvent.league_id).where(League.league_id == league_id)
            stmt = stmt.join(Game, Game.id == League.game_id)
        else:
            stmt = stmt.outerjoin(League, League.id == CompetitionEvent.league_id)
            stmt = stmt.outerjoin(Game, Game.id == League.game_id)
        stmt = stmt.where(or_(col(CompetitionEvent.league_id).is_(None), col(League.disabled_at).is_(None)))
        stmt = stmt.where(or_(col(CompetitionEvent.league_id).is_(None), col(Game.coworld_name).is_not(None)))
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
        if authenticated_player is not None:
            stmt = stmt.where(CompetitionEvent.player_id == authenticated_player)
        if user_id is not None:
            stmt = stmt.where(CompetitionEvent.user_id == user_id)
        if policy_version_id is not None:
            stmt = stmt.where(CompetitionEvent.policy_version_id == policy_version_id)
        if not can_see_private:
            visible_player_ids = (
                [authenticated_player]
                if authenticated_player is not None
                else select(Player.player_id).where(Player.owner_user_id == user.id)
            )
            stmt = stmt.where(
                or_(
                    CompetitionEvent.audience == CompetitionEventAudience.public,
                    and_(
                        CompetitionEvent.audience == CompetitionEventAudience.player,
                        col(CompetitionEvent.player_id).in_(visible_player_ids),
                    ),
                )
            )
            stmt = stmt.where(or_(col(CompetitionEvent.league_id).is_(None), col(League.public).is_(True)))
        events = (await session.execute(stmt)).scalars().all()
    return list(events)
