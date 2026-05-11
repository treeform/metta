from __future__ import annotations

from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, Query
from sqlalchemy import and_, or_
from sqlmodel import col, select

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
    Division,
    EpisodeRequest,
    EpisodeRequestId,
    EpisodeRequestPolicy,
    League,
    Mod,
    ModId,
    PolicyPool,
    PoolId,
    Round,
)
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    authenticated_player_id,
    can_access_private_v2_leagues,
    load_one_or_404,
)

router = APIRouter(tags=["v2"])


def _episode_request_select():
    return (
        select(EpisodeRequest, Mod, MettagridEnvConfig, PolicyPool)
        .outerjoin(Mod, Mod.id == EpisodeRequest.mod_id)
        .join(MettagridEnvConfig, MettagridEnvConfig.id == EpisodeRequest.env_config_id)
        .outerjoin(PolicyPool, PolicyPool.id == EpisodeRequest.pool_id)
    )


def _episode_request_has_player(player_id: PlayerId):
    return EpisodeRequest.id.in_(
        select(EpisodeRequestPolicy.episode_request_id)
        .join(PolicyVersion, PolicyVersion.id == EpisodeRequestPolicy.policy_version_id)
        .where(PolicyVersion.player_id == player_id)
    )


async def _load_episode_request_rows(session, request_ids: list[UUID]):
    stmt = _episode_request_select().where(EpisodeRequest.id.in_(request_ids))
    return (await session.execute(stmt)).all()


async def _load_episode_request_participants(
    session,
    request_ids: list[UUID],
) -> tuple[dict[UUID, list[V2EpisodeRequestParticipant]], dict[UUID, list[UUID]]]:
    if not request_ids:
        return {}, {}

    assignment_rows = (
        await session.execute(
            select(EpisodeRequest.id, EpisodeRequest.assignments).where(EpisodeRequest.id.in_(request_ids))
        )
    ).all()
    active_positions_by_request = {request_id: set(assignments) for request_id, assignments in assignment_rows}
    participants_by_request: dict[UUID, list[V2EpisodeRequestParticipant]] = {
        request_id: [] for request_id in request_ids
    }
    policy_version_ids_by_request: dict[UUID, list[UUID]] = {request_id: [] for request_id in request_ids}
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

    for policy_link, policy_version, policy, player in rows:
        policy_version_ids_by_request[policy_link.episode_request_id].append(policy_link.policy_version_id)
        if policy_link.position not in active_positions_by_request[policy_link.episode_request_id]:
            continue
        participants_by_request[policy_link.episode_request_id].append(
            V2EpisodeRequestParticipant.from_models(
                policy_link.position,
                policy_version,
                policy,
                player,
            )
        )
    return participants_by_request, policy_version_ids_by_request


@router.get("/episode-requests")
@timed_http_handler
async def list_episode_requests(
    mod_id: ModId | None = None,
    player_id: PlayerId | None = None,
    pool_id: PoolId | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: AuthContext = SUBMITTER_AUTH,
) -> list[V2EpisodeRequestRow]:
    player_scope = authenticated_player_id(user)
    async with db_session(read_only=True) as session:
        stmt = _episode_request_select().order_by(EpisodeRequest.created_at.desc())
        if not can_access_private_v2_leagues(user):
            requester_clause = (
                _episode_request_has_player(player_scope)
                if player_scope is not None
                else EpisodeRequest.requester_user_id == user.id
            )
            stmt = (
                stmt.outerjoin(Round, Round.id == PolicyPool.round_id)
                .outerjoin(Division, Division.id == Round.division_id)
                .outerjoin(League, League.id == Division.league_id)
                .where(
                    or_(
                        requester_clause,
                        and_(col(EpisodeRequest.pool_id).is_not(None), col(League.public).is_(True)),
                    )
                )
            )
        if mod_id is not None:
            stmt = stmt.where(Mod.mod_id == mod_id)
        if player_id is not None:
            stmt = stmt.where(_episode_request_has_player(player_id))
        if player_scope is not None:
            stmt = stmt.where(_episode_request_has_player(player_scope))
        if pool_id is not None:
            stmt = stmt.where(PolicyPool.pool_id == pool_id)
        rows = (await session.execute(stmt.offset(offset).limit(limit))).all()
        request_ids = [ep_request.id for ep_request, _, _, _ in rows]
        participants_by_request, policy_version_ids_by_request = await _load_episode_request_participants(
            session, request_ids
        )
    runtime_by_request = await resolve_episode_request_runtimes(
        request_ids,
        ep_requests=[ep_request for ep_request, _, _, _ in rows],
        policy_version_ids_by_request=policy_version_ids_by_request,
    )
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
    user: AuthContext = SUBMITTER_AUTH,
) -> list[V2EpisodeRequestRow]:
    created = await create_user_episode_requests(request, user)
    async with db_session(read_only=True) as session:
        rows = await _load_episode_request_rows(session, [r.id for r in created])
        request_ids = [ep_request.id for ep_request, _, _, _ in rows]
        participants_by_request, policy_version_ids_by_request = await _load_episode_request_participants(
            session, request_ids
        )
    runtime_by_request = await resolve_episode_request_runtimes(
        request_ids,
        ep_requests=[ep_request for ep_request, _, _, _ in rows],
        policy_version_ids_by_request=policy_version_ids_by_request,
    )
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
    user: AuthContext = SUBMITTER_AUTH,
) -> V2EpisodeRequestRow:
    player_scope = authenticated_player_id(user)
    async with db_session(read_only=True) as session:
        stmt = _episode_request_select().where(EpisodeRequest.episode_request_id == episode_request_id)
        if not can_access_private_v2_leagues(user):
            requester_clause = (
                _episode_request_has_player(player_scope)
                if player_scope is not None
                else EpisodeRequest.requester_user_id == user.id
            )
            stmt = (
                stmt.outerjoin(Round, Round.id == PolicyPool.round_id)
                .outerjoin(Division, Division.id == Round.division_id)
                .outerjoin(League, League.id == Division.league_id)
                .where(
                    or_(
                        requester_clause,
                        and_(col(EpisodeRequest.pool_id).is_not(None), col(League.public).is_(True)),
                    )
                )
            )
        if player_scope is not None:
            stmt = stmt.where(_episode_request_has_player(player_scope))
        ep_request, mod, env_config, pool = await load_one_or_404(session, stmt, "Episode request", episode_request_id)
        request_ids = [ep_request.id]
        participants_by_request, policy_version_ids_by_request = await _load_episode_request_participants(
            session, request_ids
        )
    runtime_by_request = await resolve_episode_request_runtimes(
        request_ids,
        ep_requests=[ep_request],
        policy_version_ids_by_request=policy_version_ids_by_request,
    )
    return V2EpisodeRequestRow.from_models(
        ep_request,
        mod,
        env_config,
        pool,
        runtime_by_request.get(ep_request.id),
        participants_by_request[ep_request.id],
    )
