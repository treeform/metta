from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateRoundRequest
from metta.app_backend.v2.commissioners import V2RoundConfig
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
    RoundPublic,
    RoundResult,
    RoundResultPublic,
    RoundStatus,
)
from metta.app_backend.v2.routes._shared import TEAM_AUTH, load_scalar_or_404, make_public_id_getter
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


@dataclass
class _LeaderboardAgg:
    policy_version: PolicyVersion
    policy: Policy
    player: Player | None
    player_id: PlayerId | None
    scores: list[float]
    best_rank: int


@router.get("/rounds", response_model=list[RoundPublic])
@timed_http_handler
async def list_rounds(
    league_id: LeagueId | None = None,
    division_id: DivisionId | None = None,
    status: RoundStatus | None = None,
    _user: AuthContext = TEAM_AUTH,
) -> list[Round]:
    async with db_session(read_only=True) as session:
        stmt = select(Round).options(*_ROUND_EAGER).order_by(Round.created_at.desc())
        if league_id is not None or division_id is not None:
            stmt = stmt.join(Division, Division.id == Round.division_id)
            if division_id is not None:
                stmt = stmt.where(Division.division_id == division_id)
            if league_id is not None:
                stmt = stmt.join(League, League.id == Division.league_id).where(League.league_id == league_id)
        if status is not None:
            stmt = stmt.where(Round.status == status)
        rounds = (await session.execute(stmt)).scalars().all()
    return list(rounds)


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
        mod = (await session.execute(select(Mod).where(Mod.mod_id == request.round_config.mod_id))).scalar_one_or_none()
        if mod is None:
            raise HTTPException(status_code=404, detail=f"Mod {request.round_config.mod_id} not found")
        if mod.game_id != league.game_id:
            raise HTTPException(
                status_code=400,
                detail=f"Mod {request.round_config.mod_id} does not belong to league {league.league_id}",
            )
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
                detail=(f"Mod {request.round_config.mod_id} has no env_config for compat_version {compat_version}"),
            )

    round_config = V2RoundConfig(
        mod_id=request.round_config.mod_id,
        env_config_id=env_config.id,
        seed=request.round_config.seed,
        assignments=request.round_config.assignments,
        mock_scores=request.round_config.mock_scores,
        stages=request.round_config.stages,
    )

    async with db_session() as session:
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
            execution_backend=request.execution_backend,
            round_config=round_config.model_dump(mode="json"),
        )
        session.add(round_row)
        await session.commit()
        stmt = select(Round).options(*_ROUND_EAGER).where(Round.id == round_row.id)
        return await load_scalar_or_404(session, stmt, "Round", round_row.id)


@router.get("/rounds/{round_id}", response_model=RoundDetailPublic)
@timed_http_handler
async def get_round(round_id: RoundId, _user: AuthContext = TEAM_AUTH) -> RoundDetailPublic:
    async with db_session(read_only=True) as session:
        round_stmt = select(Round).options(*_ROUND_EAGER).where(Round.round_id == round_id)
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
    _user: AuthContext = TEAM_AUTH,
) -> list[PolicyPool]:
    async with db_session(read_only=True) as session:
        stmt = select(PolicyPool).options(*_POOL_EAGER).order_by(PolicyPool.created_at.desc())
        if round_id is not None:
            stmt = stmt.join(Round, Round.id == PolicyPool.round_id).where(Round.round_id == round_id)
        pools = (await session.execute(stmt)).scalars().all()
    return list(pools)


@router.get("/pools/{pool_id}", response_model=PoolDetailPublic)
@timed_http_handler
async def get_pool(pool_id: PoolId, _user: AuthContext = TEAM_AUTH) -> PoolDetailPublic:
    async with db_session(read_only=True) as session:
        pool_stmt = select(PolicyPool).options(*_POOL_EAGER).where(PolicyPool.pool_id == pool_id)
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
    _user: AuthContext = TEAM_AUTH,
) -> list[LeaderboardEntryPublic]:
    division = await _get_division(division_id)
    async with db_session(read_only=True) as session:
        completed_round_ids = (
            (
                await session.execute(
                    select(Round.id)
                    .where(Round.division_id == division.id)
                    .where(Round.status == RoundStatus.completed)
                )
            )
            .scalars()
            .all()
        )
        if not completed_round_ids:
            return []

        result_rows = (
            await session.execute(
                select(RoundResult, PolicyVersion, Policy, Player)
                .join(PolicyVersion, PolicyVersion.id == RoundResult.policy_version_id)
                .join(Policy, Policy.id == PolicyVersion.policy_id)
                .outerjoin(Player, Player.player_id == PolicyVersion.player_id)
                .where(RoundResult.round_id.in_(completed_round_ids))
            )
        ).all()

    agg: dict[UUID, _LeaderboardAgg] = {}
    for result, policy_version, policy, player in result_rows:
        pvid = policy_version.id
        if pvid not in agg:
            agg[pvid] = _LeaderboardAgg(
                policy_version=policy_version,
                policy=policy,
                player=player,
                player_id=policy_version.player_id,
                scores=[],
                best_rank=result.rank,
            )
        agg[pvid].scores.append(result.score)
        agg[pvid].best_rank = min(agg[pvid].best_rank, result.rank)

    entries = [
        LeaderboardEntryPublic(
            policy_version_id=a.policy_version.id,
            policy_label=f"{a.policy.name}:v{a.policy_version.version}",
            player_id=a.player_id,
            player_name=None if a.player is None else a.player.name,
            avg_score=sum(a.scores) / len(a.scores),
            rounds_played=len(a.scores),
            best_rank=a.best_rank,
        )
        for a in agg.values()
    ]
    entries.sort(key=lambda e: (-e.avg_score, e.best_rank))
    return entries
