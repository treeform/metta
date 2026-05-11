from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, HTTPException, Query
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2EnvConfigDetail, V2EnvConfigRow, V2PolicyVersionRow
from metta.app_backend.v2.models import League, Mod, ModEnvConfig
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    authenticated_player_id,
    can_access_private_v2_leagues,
    make_pk_getter,
)
from metta.app_backend.v2.schema import V2SchemaResponse, load_schema

router = APIRouter(tags=["v2"])

_get_env_config = make_pk_getter(MettagridEnvConfig, "Environment config")


@router.get("/schema")
@timed_http_handler
async def get_v2_schema(
    include_counts: bool = Query(default=False),
    user: AuthContext = SUBMITTER_AUTH,
) -> V2SchemaResponse:
    async with db_session(read_only=True) as session:
        return await load_schema(session, include_counts=include_counts and can_access_private_v2_leagues(user))


@router.get("/env-configs")
@timed_http_handler
async def list_env_configs(
    limit: int = Query(default=100, ge=1, le=500),
    user: AuthContext = SUBMITTER_AUTH,
) -> list[V2EnvConfigRow]:
    async with db_session(read_only=True) as session:
        stmt = select(MettagridEnvConfig).order_by(MettagridEnvConfig.created_at.desc()).limit(limit)
        if not can_access_private_v2_leagues(user):
            stmt = (
                stmt.join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
                .join(Mod, Mod.id == ModEnvConfig.mod_id)
                .join(League, League.mod_id == Mod.id)
                .where(col(League.public).is_(True))
                .distinct()
            )
        env_configs = (await session.execute(stmt)).scalars().all()
    return [V2EnvConfigRow.from_model(env_config) for env_config in env_configs]


@router.get("/env-configs/{env_config_id}")
@timed_http_handler
async def get_env_config(env_config_id: UUID, user: AuthContext = SUBMITTER_AUTH) -> V2EnvConfigDetail:
    if can_access_private_v2_leagues(user):
        env_config = await _get_env_config(env_config_id)
    else:
        async with db_session(read_only=True) as session:
            env_config = (
                await session.execute(
                    select(MettagridEnvConfig)
                    .join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
                    .join(Mod, Mod.id == ModEnvConfig.mod_id)
                    .join(League, League.mod_id == Mod.id)
                    .where(MettagridEnvConfig.id == env_config_id)
                    .where(col(League.public).is_(True))
                    .distinct()
                )
            ).scalar_one_or_none()
        if env_config is None:
            raise HTTPException(status_code=404, detail=f"Environment config {env_config_id} not found")
    return V2EnvConfigDetail.from_model(env_config)


@router.get("/policy-versions")
@timed_http_handler
async def list_policy_versions(
    limit: int = Query(default=100, ge=1, le=500),
    q: str | None = None,
    mine: bool = Query(default=False),
    player_id: PlayerId | None = None,
    user: AuthContext = SUBMITTER_AUTH,
) -> list[V2PolicyVersionRow]:
    async with db_session(read_only=True) as session:
        stmt = (
            select(PolicyVersion, Policy, Player)
            .join(Policy, Policy.id == PolicyVersion.policy_id)
            .outerjoin(Player, Player.player_id == PolicyVersion.player_id)
            .order_by(PolicyVersion.created_at.desc())
        )
        authenticated_player = authenticated_player_id(user)
        if player_id is not None:
            stmt = stmt.where(PolicyVersion.player_id == player_id)
        if authenticated_player is not None:
            stmt = stmt.where(PolicyVersion.player_id == authenticated_player)
        elif mine or not can_access_private_v2_leagues(user):
            stmt = stmt.where(Policy.user_id == user.id)
        if q is not None and q.strip():
            escaped_q = q.strip().replace("%", r"\%").replace("_", r"\_")
            stmt = stmt.where(Policy.name.ilike(f"%{escaped_q}%"))
        stmt = stmt.limit(limit)
        rows = (await session.execute(stmt)).all()
    return [V2PolicyVersionRow.from_models(*row) for row in rows]
