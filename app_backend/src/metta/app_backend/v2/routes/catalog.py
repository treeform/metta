from __future__ import annotations

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateGameRequest, V2CreateModEnvConfigRequest, V2CreateModRequest
from metta.app_backend.v2.models import (
    Game,
    GameId,
    GamePublic,
    League,
    Mod,
    ModEnvConfig,
    ModEnvConfigPublic,
    ModId,
    ModPublic,
)
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    TEAM_AUTH,
    can_access_private_v2_leagues,
    ensure_slug_free,
    load_scalar_or_404,
    make_public_id_getter,
    resolve_slug,
)

router = APIRouter(tags=["v2"])

_get_game = make_public_id_getter(Game, Game.game_id, "Game")


# `response_model=` drives FastAPI's marshaling + OpenAPI schema; the inner return
# annotation stays at the ORM type so pyright sees consistent types. FastAPI
# validates the returned Game/Mod/... instance through XxxPublic via `from_attributes`.


@router.get("/games", response_model=list[GamePublic])
@timed_http_handler
async def list_games(user: AuthContext = SUBMITTER_AUTH) -> list[Game]:
    async with db_session(read_only=True) as session:
        stmt = select(Game).order_by(Game.created_at.desc())
        if not can_access_private_v2_leagues(user):
            stmt = stmt.join(League, League.game_id == Game.id).where(col(League.public).is_(True)).distinct()
        games = (await session.execute(stmt)).scalars().all()
    return list(games)


@router.post("/games", response_model=GamePublic)
@timed_http_handler
async def create_game(request: V2CreateGameRequest, user: AuthContext = TEAM_AUTH) -> Game:
    slug = resolve_slug(request.name, request.slug)
    async with db_session() as session:
        await ensure_slug_free(session, Game, "Game", slug)
        game = Game(
            name=request.name.strip(),
            slug=slug,
            description=request.description,
            owner_user_id=user.id,
            notes=request.notes,
        )
        session.add(game)
        await session.commit()
        await session.refresh(game)
    return game


@router.get("/games/{game_id}", response_model=GamePublic)
@timed_http_handler
async def get_game(game_id: GameId, user: AuthContext = SUBMITTER_AUTH) -> Game:
    async with db_session(read_only=True) as session:
        stmt = select(Game).where(Game.game_id == game_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.join(League, League.game_id == Game.id).where(col(League.public).is_(True)).distinct()
        return await load_scalar_or_404(session, stmt, "Game", game_id)


@router.get("/mods", response_model=list[ModPublic])
@timed_http_handler
async def list_mods(game_id: GameId | None = None, user: AuthContext = SUBMITTER_AUTH) -> list[Mod]:
    async with db_session(read_only=True) as session:
        stmt = select(Mod).options(selectinload(Mod.game)).order_by(Mod.created_at.desc())
        if game_id is not None:
            stmt = stmt.join(Game, Game.id == Mod.game_id).where(Game.game_id == game_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.join(League, League.mod_id == Mod.id).where(col(League.public).is_(True)).distinct()
        mods = (await session.execute(stmt)).scalars().all()
    return list(mods)


@router.post("/mods", response_model=ModPublic)
@timed_http_handler
async def create_mod(request: V2CreateModRequest, user: AuthContext = TEAM_AUTH) -> Mod:
    game = await _get_game(request.game_id)
    slug = resolve_slug(request.name, request.slug)
    async with db_session() as session:
        await ensure_slug_free(session, Mod, "Mod", slug, game_id=game.id)
        mod = Mod(
            game_id=game.id,
            name=request.name.strip(),
            slug=slug,
            description=request.description,
            owner_user_id=user.id,
            notes=request.notes,
        )
        session.add(mod)
        await session.commit()
        await session.refresh(mod, attribute_names=["game"])
    return mod


@router.get("/mods/{mod_id}", response_model=ModPublic)
@timed_http_handler
async def get_mod(mod_id: ModId, user: AuthContext = SUBMITTER_AUTH) -> Mod:
    async with db_session(read_only=True) as session:
        stmt = select(Mod).options(selectinload(Mod.game)).where(Mod.mod_id == mod_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.join(League, League.mod_id == Mod.id).where(col(League.public).is_(True)).distinct()
        return await load_scalar_or_404(session, stmt, "Mod", mod_id)


_MOD_ENV_CONFIG_EAGER = (
    selectinload(ModEnvConfig.mod).selectinload(Mod.game),
    selectinload(ModEnvConfig.env_config),
)


@router.get("/mod-env-configs", response_model=list[ModEnvConfigPublic])
@timed_http_handler
async def list_mod_env_configs(
    mod_id: ModId | None = None,
    env_config_id: UUID | None = None,
    user: AuthContext = SUBMITTER_AUTH,
) -> list[ModEnvConfig]:
    async with db_session(read_only=True) as session:
        stmt = select(ModEnvConfig).options(*_MOD_ENV_CONFIG_EAGER).order_by(ModEnvConfig.created_at.desc())
        joined_mod = False
        if mod_id is not None:
            stmt = stmt.join(Mod, Mod.id == ModEnvConfig.mod_id).where(Mod.mod_id == mod_id)
            joined_mod = True
        if env_config_id is not None:
            stmt = stmt.where(ModEnvConfig.env_config_id == env_config_id)
        if not can_access_private_v2_leagues(user):
            if not joined_mod:
                stmt = stmt.join(Mod, Mod.id == ModEnvConfig.mod_id)
            stmt = stmt.join(League, League.mod_id == Mod.id).where(col(League.public).is_(True)).distinct()
        rows = (await session.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/mod-env-configs", response_model=ModEnvConfigPublic)
@timed_http_handler
async def create_mod_env_config(
    request: V2CreateModEnvConfigRequest,
    _user: AuthContext = TEAM_AUTH,
) -> ModEnvConfig:
    async with db_session() as session:
        mod = (await session.execute(select(Mod).where(Mod.mod_id == request.mod_id))).scalar_one_or_none()
        if mod is None:
            raise HTTPException(status_code=404, detail=f"Mod {request.mod_id} not found")
        env_config = await session.get(MettagridEnvConfig, request.env_config_id)
        if env_config is None:
            raise HTTPException(status_code=404, detail=f"Environment config {request.env_config_id} not found")
        if env_config.compat_version is None:
            raise HTTPException(
                status_code=400,
                detail=f"Environment config {request.env_config_id} has no compat_version",
            )

        clash = (
            await session.execute(
                select(ModEnvConfig)
                .join(MettagridEnvConfig, MettagridEnvConfig.id == ModEnvConfig.env_config_id)
                .where(ModEnvConfig.mod_id == mod.id)
                .where(MettagridEnvConfig.compat_version == env_config.compat_version)
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Mod {request.mod_id} already has an env_config for compat_version {env_config.compat_version}"
                ),
            )

        row = ModEnvConfig(mod_id=mod.id, env_config_id=env_config.id)
        session.add(row)
        await session.commit()
        stmt = select(ModEnvConfig).options(*_MOD_ENV_CONFIG_EAGER).where(ModEnvConfig.id == row.id)
        return await load_scalar_or_404(session, stmt, "ModEnvConfig", row.id)
