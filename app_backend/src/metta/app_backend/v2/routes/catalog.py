from __future__ import annotations

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateGameRequest
from metta.app_backend.v2.coworlds import coworld_name_exists
from metta.app_backend.v2.models import Coworld, Game, GameId, GamePublic, League
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    TEAM_AUTH,
    can_access_private_v2_leagues,
    ensure_slug_free,
    load_scalar_or_404,
    resolve_slug,
)

router = APIRouter(tags=["v2"])


async def _latest_coworld_ids_by_name(session: Any, names: list[str]) -> dict[str, str]:
    if not names:
        return {}
    rn = (
        func.row_number()
        .over(
            partition_by=Coworld.name,
            order_by=[col(Coworld.created_at).desc(), col(Coworld.id).desc()],
        )
        .label("rn")
    )
    inner = select(Coworld.name, Coworld.coworld_id, rn).where(col(Coworld.name).in_(names)).subquery()
    stmt = select(inner.c.name, inner.c.coworld_id).where(inner.c.rn == 1)
    rows = (await session.execute(stmt)).all()
    return {row.name: str(row.coworld_id) for row in rows}


def _game_public(game: Game, coworld_ids: dict[str, str]) -> GamePublic:
    public = GamePublic.model_validate(game)
    if game.coworld_name:
        public.coworld_id = coworld_ids.get(game.coworld_name)
    return public


@router.get("/games", response_model=list[GamePublic])
@timed_http_handler
async def list_games(user: AuthContext = SUBMITTER_AUTH) -> list[GamePublic]:
    async with db_session(read_only=True) as session:
        stmt = select(Game).where(col(Game.coworld_name).is_not(None)).order_by(Game.created_at.desc()).distinct()
        if not can_access_private_v2_leagues(user):
            stmt = (
                stmt.join(League, League.game_id == Game.id)
                .where(col(League.disabled_at).is_(None))
                .where(col(League.public).is_(True))
            )
        games = (await session.execute(stmt)).scalars().all()
        coworld_ids = await _latest_coworld_ids_by_name(session, [g.coworld_name for g in games if g.coworld_name])
    return [_game_public(g, coworld_ids) for g in games]


@router.post("/games", response_model=GamePublic)
@timed_http_handler
async def create_game(request: V2CreateGameRequest, user: AuthContext = TEAM_AUTH) -> GamePublic:
    slug = resolve_slug(request.name, request.slug)
    coworld_name = request.coworld_name.strip()
    async with db_session() as session:
        await ensure_slug_free(session, Game, "Game", slug)
        existing_coworld_game = (
            await session.execute(select(Game).where(Game.coworld_name == coworld_name))
        ).scalar_one_or_none()
        if existing_coworld_game is not None:
            raise HTTPException(status_code=409, detail=f"Coworld {coworld_name!r} already has a v2 game")
        if not await coworld_name_exists(session, coworld_name):
            raise HTTPException(status_code=400, detail=f"Coworld {coworld_name!r} not found")
        game = Game(
            name=request.name.strip(),
            slug=slug,
            coworld_name=coworld_name,
            description=request.description,
            owner_user_id=user.id,
            notes=request.notes,
        )
        session.add(game)
        await session.commit()
        await session.refresh(game)
        coworld_ids = await _latest_coworld_ids_by_name(session, [coworld_name])
    return _game_public(game, coworld_ids)


@router.get("/games/{game_id}", response_model=GamePublic)
@timed_http_handler
async def get_game(game_id: GameId, user: AuthContext = SUBMITTER_AUTH) -> GamePublic:
    async with db_session(read_only=True) as session:
        stmt = select(Game).where(Game.game_id == game_id).where(col(Game.coworld_name).is_not(None)).distinct()
        if not can_access_private_v2_leagues(user):
            stmt = (
                stmt.join(League, League.game_id == Game.id)
                .where(col(League.disabled_at).is_(None))
                .where(col(League.public).is_(True))
            )
        game = await load_scalar_or_404(session, stmt, "Game", game_id)
        coworld_ids = await _latest_coworld_ids_by_name(session, [game.coworld_name] if game.coworld_name else [])
    return _game_public(game, coworld_ids)
