from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, Query
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2EpisodeRequestParticipant, V2EpisodeRequestRow
from metta.app_backend.v2.episode_requests import (
    V2CreateEpisodeRequestRequest,
    create_user_episode_requests,
    resolve_episode_request_runtimes,
)
from metta.app_backend.v2.models import (
    EpisodeRequest,
    EpisodeRequestId,
    EpisodeRequestPolicy,
    Mod,
    ModId,
    PolicyPool,
    PoolId,
)
from metta.app_backend.v2.routes._shared import TEAM_AUTH, load_one_or_404

router = APIRouter(tags=["v2"])


def _episode_request_select():
    return (
        select(EpisodeRequest, Mod, MettagridEnvConfig, PolicyPool)
        .join(Mod, Mod.id == EpisodeRequest.mod_id)
        .join(MettagridEnvConfig, MettagridEnvConfig.id == EpisodeRequest.env_config_id)
        .outerjoin(PolicyPool, PolicyPool.id == EpisodeRequest.pool_id)
    )


async def _load_episode_request_rows(session, request_ids: list[UUID]):
    stmt = _episode_request_select().where(EpisodeRequest.id.in_(request_ids))
    return (await session.execute(stmt)).all()


async def _load_episode_request_participants(
    session,
    request_ids: list[UUID],
) -> dict[UUID, list[V2EpisodeRequestParticipant]]:
    if not request_ids:
        return {}

    assignment_rows = (
        await session.execute(
            select(EpisodeRequest.id, EpisodeRequest.assignments).where(EpisodeRequest.id.in_(request_ids))
        )
    ).all()
    active_positions_by_request = {request_id: set(assignments) for request_id, assignments in assignment_rows}
    rows = (
        await session.execute(
            select(EpisodeRequestPolicy, PolicyVersion, Policy, Player)
            .join(PolicyVersion, PolicyVersion.id == EpisodeRequestPolicy.policy_version_id)
            .join(Policy, Policy.id == PolicyVersion.policy_id)
            .outerjoin(Player, Player.player_id == PolicyVersion.player_id)
            .where(EpisodeRequestPolicy.episode_request_id.in_(request_ids))
            .order_by(EpisodeRequestPolicy.episode_request_id, EpisodeRequestPolicy.position)
        )
    ).all()

    participants_by_request: dict[UUID, list[V2EpisodeRequestParticipant]] = {}
    for policy_link, policy_version, policy, player in rows:
        if policy_link.position not in active_positions_by_request[policy_link.episode_request_id]:
            continue
        participants_by_request.setdefault(policy_link.episode_request_id, []).append(
            V2EpisodeRequestParticipant.from_models(
                policy_link.position,
                policy_version,
                policy,
                player,
            )
        )
    return participants_by_request


@router.get("/episode-requests")
@timed_http_handler
async def list_episode_requests(
    mod_id: ModId | None = None,
    player_id: PlayerId | None = None,
    pool_id: PoolId | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    _user: AuthContext = TEAM_AUTH,
) -> list[V2EpisodeRequestRow]:
    async with db_session(read_only=True) as session:
        stmt = _episode_request_select().order_by(EpisodeRequest.created_at.desc())
        if mod_id is not None:
            stmt = stmt.where(Mod.mod_id == mod_id)
        if player_id is not None:
            stmt = stmt.where(
                EpisodeRequest.id.in_(
                    select(EpisodeRequestPolicy.episode_request_id)
                    .join(PolicyVersion, PolicyVersion.id == EpisodeRequestPolicy.policy_version_id)
                    .where(PolicyVersion.player_id == player_id)
                )
            )
        if pool_id is not None:
            stmt = stmt.where(PolicyPool.pool_id == pool_id)
        rows = (await session.execute(stmt.offset(offset).limit(limit))).all()
        request_ids = [ep_request.id for ep_request, _, _, _ in rows]
        participants_by_request = await _load_episode_request_participants(session, request_ids)
    runtime_by_request = await resolve_episode_request_runtimes([ep_request.id for ep_request, _, _, _ in rows])
    return [
        V2EpisodeRequestRow.from_models(
            ep_request,
            mod,
            env_config,
            pool,
            runtime_by_request.get(ep_request.id),
            participants_by_request[ep_request.id],
        )
        for ep_request, mod, env_config, pool in rows
    ]


@router.post("/episode-requests")
@timed_http_handler
async def submit_episode_request(
    request: V2CreateEpisodeRequestRequest,
    user: AuthContext = TEAM_AUTH,
) -> list[V2EpisodeRequestRow]:
    created = await create_user_episode_requests(request, user)
    async with db_session(read_only=True) as session:
        rows = await _load_episode_request_rows(session, [r.id for r in created])
        participants_by_request = await _load_episode_request_participants(session, [r.id for r in created])
    runtime_by_request = await resolve_episode_request_runtimes([r.id for r in created])
    return [
        V2EpisodeRequestRow.from_models(
            ep_request,
            mod,
            env_config,
            pool,
            runtime_by_request.get(ep_request.id),
            participants_by_request[ep_request.id],
        )
        for ep_request, mod, env_config, pool in rows
    ]


@router.get("/episode-requests/{episode_request_id}")
@timed_http_handler
async def get_episode_request(
    episode_request_id: EpisodeRequestId,
    _user: AuthContext = TEAM_AUTH,
) -> V2EpisodeRequestRow:
    async with db_session(read_only=True) as session:
        stmt = _episode_request_select().where(EpisodeRequest.episode_request_id == episode_request_id)
        ep_request, mod, env_config, pool = await load_one_or_404(session, stmt, "Episode request", episode_request_id)
        participants_by_request = await _load_episode_request_participants(session, [ep_request.id])
    runtime_by_request = await resolve_episode_request_runtimes([ep_request.id])
    return V2EpisodeRequestRow.from_models(
        ep_request,
        mod,
        env_config,
        pool,
        runtime_by_request.get(ep_request.id),
        participants_by_request[ep_request.id],
    )
