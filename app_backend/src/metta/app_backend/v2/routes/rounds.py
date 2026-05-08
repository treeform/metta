from __future__ import annotations

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateRoundRequest
from metta.app_backend.v2.commissioners import RoundSchedulingConfig, V2RoundConfig
from metta.app_backend.v2.leaderboards import load_division_leaderboard_snapshot
from metta.app_backend.v2.models import (
    Division,
    DivisionId,
    LeaderboardEntryPublic,
    League,
    LeagueId,
    Mod,
    ModEnvConfig,
    PolicyPool,
    PolicyPoolEntry,
    PolicyPoolEntryPublic,
    PolicyPoolPublic,
    PoolDetailPublic,
    PoolId,
    Round,
    RoundDetailPublic,
    RoundId,
    RoundListPublic,
    RoundPublic,
    RoundResult,
    RoundResultPublic,
    RoundStatus,
)
from metta.app_backend.v2.round_invariants import load_active_rounds_by_division, lock_round_divisions
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    TEAM_AUTH,
    can_access_private_v2_leagues,
    load_scalar_or_404,
    make_public_id_getter,
)
from metta.common.compat_version import get_compat_version

router = APIRouter(tags=["v2"])

_get_division = make_public_id_getter(Division, Division.division_id, "Division")

_ROUND_EAGER = (
    selectinload(Round.division).selectinload(Division.league).selectinload(League.game),
    selectinload(Round.division).selectinload(Division.league).selectinload(League.mod).selectinload(Mod.game),
)

_POOL_EAGER = (
    selectinload(PolicyPool.mod).selectinload(Mod.game),
    selectinload(PolicyPool.env_config),
    selectinload(PolicyPool.round),
)

_POOL_ENTRY_EAGER = (
    selectinload(PolicyPoolEntry.pool),
    selectinload(PolicyPoolEntry.policy_version).selectinload(PolicyVersion.policy),
    selectinload(PolicyPoolEntry.player),
    selectinload(PolicyPoolEntry.league_policy_membership),
)

_ROUND_RESULT_EAGER = (
    selectinload(RoundResult.policy_version).selectinload(PolicyVersion.policy),
    selectinload(RoundResult.policy_version).selectinload(PolicyVersion.player),
)


@router.get("/rounds", response_model=RoundListPublic)
@timed_http_handler
async def list_rounds(
    league_id: LeagueId | None = None,
    division_id: DivisionId | None = None,
    status: RoundStatus | None = None,
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthContext = SUBMITTER_AUTH,
) -> RoundListPublic:
    can_see_private = can_access_private_v2_leagues(user)
    async with db_session(read_only=True) as session:
        stmt = select(Round).options(*_ROUND_EAGER)
        count_stmt = select(func.count()).select_from(Round)
        if league_id is not None or division_id is not None or not can_see_private:
            stmt = stmt.join(Division, Division.id == Round.division_id)
            count_stmt = count_stmt.join(Division, Division.id == Round.division_id)
            if division_id is not None:
                stmt = stmt.where(Division.division_id == division_id)
                count_stmt = count_stmt.where(Division.division_id == division_id)
            if league_id is not None or not can_see_private:
                stmt = stmt.join(League, League.id == Division.league_id)
                count_stmt = count_stmt.join(League, League.id == Division.league_id)
                if league_id is not None:
                    stmt = stmt.where(League.league_id == league_id)
                    count_stmt = count_stmt.where(League.league_id == league_id)
                if not can_see_private:
                    stmt = stmt.where(col(League.public).is_(True))
                    count_stmt = count_stmt.where(col(League.public).is_(True))
        if status is not None:
            stmt = stmt.where(Round.status == status)
            count_stmt = count_stmt.where(Round.status == status)
        total_count = (await session.execute(count_stmt)).scalar_one()
        rounds = (
            (await session.execute(stmt.order_by(Round.created_at.desc()).offset(offset).limit(limit))).scalars().all()
        )
    return RoundListPublic(entries=list(rounds), total_count=total_count, limit=limit, offset=offset)


@router.post("/rounds", response_model=RoundPublic)
@timed_http_handler
async def create_round(
    request: V2CreateRoundRequest,
    _user: AuthContext = TEAM_AUTH,
) -> Round:
    division = await _get_division(request.division_id)
    compat_version = get_compat_version()
    async with db_session(read_only=True) as session:
        league = (await session.execute(select(League).where(League.id == division.league_id))).scalar_one()
        league_config = RoundSchedulingConfig.model_validate(league.commissioner_config or {})
        league_mod = None if league.mod_id is None else await session.get(Mod, league.mod_id)
        mod_id = request.round_config.mod_id or league_config.default_mod_id
        if mod_id is None and league_mod is not None:
            mod_id = league_mod.mod_id
        mod = None
        if mod_id is not None:
            mod = (await session.execute(select(Mod).where(Mod.mod_id == mod_id))).scalar_one_or_none()
            if mod is None:
                raise HTTPException(status_code=404, detail=f"Mod {mod_id} not found")
            if mod.game_id != league.game_id:
                raise HTTPException(
                    status_code=400,
                    detail=f"Mod {mod_id} does not belong to league {league.league_id}",
                )
        env_config = None
        if request.round_config.mod_id is None and league_config.env_config_ids():
            default_env_config_id = league_config.env_config_ids()[0]
            if mod is None:
                env_config = await session.get(MettagridEnvConfig, default_env_config_id)
            else:
                env_config = (
                    await session.execute(
                        select(MettagridEnvConfig)
                        .join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
                        .where(ModEnvConfig.mod_id == mod.id)
                        .where(MettagridEnvConfig.id == default_env_config_id)
                    )
                ).scalar_one_or_none()
        if env_config is None and mod is not None:
            env_config = (
                await session.execute(
                    select(MettagridEnvConfig)
                    .join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
                    .where(ModEnvConfig.mod_id == mod.id)
                    .where(MettagridEnvConfig.compat_version == compat_version)
                )
            ).scalar_one_or_none()
        if env_config is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Mod {mod_id} has no env_config for compat_version {compat_version}"
                    if mod_id is not None
                    else f"League {league.league_id} has no default env_config"
                ),
            )
        execution_backend = request.execution_backend or league_config.effective_execution_backend()
        stages = request.round_config.stages if request.round_config.stages is not None else league_config.stages

    round_config = V2RoundConfig(
        mod_id=None if mod is None else mod.mod_id,
        env_config_id=env_config.id,
        seed=request.round_config.seed,
        assignments=request.round_config.assignments,
        mock_scores=request.round_config.mock_scores,
        stages=stages,
        entrant_policy_version_ids=request.round_config.entrant_policy_version_ids,
    )

    async with db_session() as session:
        await lock_round_divisions(session, [division.id])
        active_round = (await load_active_rounds_by_division(session, [division.id])).get(division.id)
        if active_round is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Division {division.division_id} already has active round {active_round.round_id}",
            )

        max_round_number = (
            await session.execute(
                select(Round.round_number)
                .where(Round.division_id == division.id)
                .order_by(Round.round_number.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        next_round_number = (max_round_number or 0) + 1

        round_row = Round(
            division_id=division.id,
            round_number=next_round_number,
            commissioner_key=league.commissioner_key,
            execution_backend=execution_backend,
            round_config=round_config.model_dump(mode="json"),
        )
        session.add(round_row)
        await session.commit()
        stmt = select(Round).options(*_ROUND_EAGER).where(Round.id == round_row.id)
        return await load_scalar_or_404(session, stmt, "Round", round_row.id)


@router.get("/rounds/{round_id}", response_model=RoundDetailPublic)
@timed_http_handler
async def get_round(round_id: RoundId, user: AuthContext = SUBMITTER_AUTH) -> RoundDetailPublic:
    async with db_session(read_only=True) as session:
        round_stmt = select(Round).options(*_ROUND_EAGER).where(Round.round_id == round_id)
        if not can_access_private_v2_leagues(user):
            round_stmt = (
                round_stmt.join(Division, Division.id == Round.division_id)
                .join(League, League.id == Division.league_id)
                .where(col(League.public).is_(True))
            )
        round_row: Round = await load_scalar_or_404(session, round_stmt, "Round", round_id)
        pools = (
            (
                await session.execute(
                    select(PolicyPool)
                    .options(*_POOL_EAGER)
                    .where(PolicyPool.round_id == round_row.id)
                    .order_by(PolicyPool.pool_index)
                )
            )
            .scalars()
            .all()
        )
        results = (
            (
                await session.execute(
                    select(RoundResult)
                    .options(*_ROUND_RESULT_EAGER)
                    .where(RoundResult.round_id == round_row.id)
                    .order_by(RoundResult.rank)
                )
            )
            .scalars()
            .all()
        )

    base = RoundPublic.model_validate(round_row).model_dump()
    return RoundDetailPublic(
        **base,
        pools=[PolicyPoolPublic.model_validate(p) for p in pools],
        results=[RoundResultPublic.model_validate(r) for r in results],
    )


@router.get("/pools", response_model=list[PolicyPoolPublic])
@timed_http_handler
async def list_pools(
    round_id: RoundId | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: AuthContext = SUBMITTER_AUTH,
) -> list[PolicyPool]:
    can_see_private = can_access_private_v2_leagues(user)
    async with db_session(read_only=True) as session:
        stmt = select(PolicyPool).options(*_POOL_EAGER).order_by(PolicyPool.created_at.desc())
        if round_id is not None:
            stmt = stmt.join(Round, Round.id == PolicyPool.round_id).where(Round.round_id == round_id)
        elif not can_see_private:
            stmt = stmt.join(Round, Round.id == PolicyPool.round_id)
        if not can_see_private:
            stmt = (
                stmt.join(Division, Division.id == Round.division_id)
                .join(League, League.id == Division.league_id)
                .where(col(League.public).is_(True))
            )
        pools = (await session.execute(stmt.offset(offset).limit(limit))).scalars().all()
    return list(pools)


@router.get("/pools/{pool_id}", response_model=PoolDetailPublic)
@timed_http_handler
async def get_pool(pool_id: PoolId, user: AuthContext = SUBMITTER_AUTH) -> PoolDetailPublic:
    async with db_session(read_only=True) as session:
        pool_stmt = select(PolicyPool).options(*_POOL_EAGER).where(PolicyPool.pool_id == pool_id)
        if not can_access_private_v2_leagues(user):
            pool_stmt = (
                pool_stmt.join(Round, Round.id == PolicyPool.round_id)
                .join(Division, Division.id == Round.division_id)
                .join(League, League.id == Division.league_id)
                .where(col(League.public).is_(True))
            )
        pool: PolicyPool = await load_scalar_or_404(session, pool_stmt, "PolicyPool", pool_id)
        entries = (
            (
                await session.execute(
                    select(PolicyPoolEntry)
                    .options(*_POOL_ENTRY_EAGER)
                    .where(PolicyPoolEntry.pool_id == pool.id)
                    .order_by(PolicyPoolEntry.seed_order)
                )
            )
            .scalars()
            .all()
        )

    base = PolicyPoolPublic.model_validate(pool).model_dump()
    return PoolDetailPublic(
        **base,
        entries=[PolicyPoolEntryPublic.model_validate(e) for e in entries],
    )


@router.get("/divisions/{division_id}/leaderboard", response_model=list[LeaderboardEntryPublic])
@timed_http_handler
async def get_division_leaderboard(
    division_id: DivisionId,
    include_recent_rounds: int = 0,
    user: AuthContext = SUBMITTER_AUTH,
) -> list[LeaderboardEntryPublic]:
    async with db_session(read_only=True) as session:
        stmt = select(Division).where(Division.division_id == division_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.join(League, League.id == Division.league_id).where(col(League.public).is_(True))
        division = await load_scalar_or_404(session, stmt, "Division", division_id)
        snapshots = await load_division_leaderboard_snapshot(
            session,
            division_id=division.id,
            include_recent_rounds=include_recent_rounds,
        )
    return [
        LeaderboardEntryPublic(
            player_id=snapshot.player_id,
            player_name=snapshot.player_name,
            avg_score=snapshot.avg_score,
            rounds_played=snapshot.rounds_played,
            recent_rounds=snapshot.recent_rounds,
        )
        for snapshot in snapshots
    ]
