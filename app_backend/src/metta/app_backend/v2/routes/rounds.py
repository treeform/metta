from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import V2CreateRoundRequest
from metta.app_backend.v2.commissioners import RoundSchedulingConfig, V2RoundConfig
from metta.app_backend.v2.models import (
    Division,
    DivisionId,
    LeaderboardEntryPublic,
    LeaderboardRecentRoundPublic,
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


@router.get("/rounds", response_model=RoundListPublic)
@timed_http_handler
async def list_rounds(
    league_id: LeagueId | None = None,
    division_id: DivisionId | None = None,
    status: RoundStatus | None = None,
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: AuthContext = TEAM_AUTH,
) -> RoundListPublic:
    async with db_session(read_only=True) as session:
        stmt = select(Round).options(*_ROUND_EAGER)
        count_stmt = select(func.count()).select_from(Round)
        if league_id is not None or division_id is not None:
            stmt = stmt.join(Division, Division.id == Round.division_id)
            count_stmt = count_stmt.join(Division, Division.id == Round.division_id)
            if division_id is not None:
                stmt = stmt.where(Division.division_id == division_id)
                count_stmt = count_stmt.where(Division.division_id == division_id)
            if league_id is not None:
                stmt = stmt.join(League, League.id == Division.league_id).where(League.league_id == league_id)
                count_stmt = count_stmt.join(League, League.id == Division.league_id).where(
                    League.league_id == league_id
                )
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
        league_mod = (await session.execute(select(Mod).where(Mod.id == league.mod_id))).scalar_one()
        league_config = RoundSchedulingConfig.model_validate(league.commissioner_config or {})
        mod_id = request.round_config.mod_id or league_config.default_mod_id or league_mod.mod_id
        mod = (await session.execute(select(Mod).where(Mod.mod_id == mod_id))).scalar_one_or_none()
        if mod is None:
            raise HTTPException(status_code=404, detail=f"Mod {mod_id} not found")
        if mod.game_id != league.game_id:
            raise HTTPException(
                status_code=400,
                detail=f"Mod {mod_id} does not belong to league {league.league_id}",
            )
        env_config = None
        if request.round_config.mod_id is None and league_config.default_env_config_id is not None:
            env_config = (
                await session.execute(
                    select(MettagridEnvConfig)
                    .join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
                    .where(ModEnvConfig.mod_id == mod.id)
                    .where(MettagridEnvConfig.id == league_config.default_env_config_id)
                )
            ).scalar_one_or_none()
        if env_config is None:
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
                detail=(f"Mod {mod_id} has no env_config for compat_version {compat_version}"),
            )
        execution_backend = request.execution_backend or league_config.effective_execution_backend()
        stages = request.round_config.stages if request.round_config.stages is not None else league_config.stages

    round_config = V2RoundConfig(
        mod_id=mod.mod_id,
        env_config_id=env_config.id,
        seed=request.round_config.seed,
        assignments=request.round_config.assignments,
        mock_scores=request.round_config.mock_scores,
        stages=stages,
        entrant_policy_version_ids=request.round_config.entrant_policy_version_ids,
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
            execution_backend=execution_backend,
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
    group_by: Literal["policy_version", "player"] = "policy_version",
    include_recent_rounds: int = 0,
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

        recent_rounds: list[Round] = []
        if include_recent_rounds > 0:
            recent_rounds = list(
                (
                    await session.execute(
                        select(Round)
                        .where(Round.division_id == division.id)
                        .order_by(Round.round_number.desc())
                        .limit(include_recent_rounds)
                    )
                )
                .scalars()
                .all()
            )

        if not completed_round_ids and not recent_rounds:
            return []

        # Join round results to policy_version/policy/player so we can aggregate
        # at either grouping level in a single query.
        scored_round_ids = list({*completed_round_ids, *{r.id for r in recent_rounds}})
        result_rows = []
        if scored_round_ids:
            result_rows = (
                await session.execute(
                    select(RoundResult, PolicyVersion, Policy, Player)
                    .join(PolicyVersion, PolicyVersion.id == RoundResult.policy_version_id)
                    .join(Policy, Policy.id == PolicyVersion.policy_id)
                    .outerjoin(Player, Player.player_id == PolicyVersion.player_id)
                    .where(RoundResult.round_id.in_(scored_round_ids))
                )
            ).all()

    # Aggregate on completed rounds only (running/pending rounds shouldn't
    # count toward avg_score / rounds_played).
    completed_set = set(completed_round_ids)
    agg_by_pv: dict[UUID, _LeaderboardAgg] = {}
    for result, policy_version, policy, player in result_rows:
        if result.round_id not in completed_set:
            continue
        pvid = policy_version.id
        if pvid not in agg_by_pv:
            agg_by_pv[pvid] = _LeaderboardAgg(
                policy_version=policy_version,
                policy=policy,
                player=player,
                player_id=policy_version.player_id,
                scores=[],
                best_rank=result.rank,
            )
        agg_by_pv[pvid].scores.append(result.score)
        agg_by_pv[pvid].best_rank = min(agg_by_pv[pvid].best_rank, result.rank)

    # Index per-round ranks so we can attach recent_rounds to each entry.
    # Keyed by (round_id, policy_version_id) → rank.
    ranks_by_round_and_pv: dict[tuple[UUID, UUID], int] = {}
    for result, policy_version, _policy, _player in result_rows:
        ranks_by_round_and_pv[(result.round_id, policy_version.id)] = result.rank

    def build_recent_rounds(policy_version_ids: set[UUID]) -> list[LeaderboardRecentRoundPublic] | None:
        if not recent_rounds:
            return None
        out: list[LeaderboardRecentRoundPublic] = []
        for r in recent_rounds:
            # If multiple of the player's policy_versions appeared in the same
            # round, take the best (lowest) rank.
            ranks = [
                ranks_by_round_and_pv[(r.id, pv)] for pv in policy_version_ids if (r.id, pv) in ranks_by_round_and_pv
            ]
            out.append(
                LeaderboardRecentRoundPublic(
                    id=r.round_id,
                    round_number=r.round_number,
                    status=r.status,
                    rank=min(ranks) if ranks else None,
                    started_at=r.started_at,
                    completed_at=r.completed_at,
                )
            )
        return out

    if group_by == "policy_version":
        entries = [
            LeaderboardEntryPublic(
                policy_version_id=a.policy_version.id,
                policy_label=f"{a.policy.name}:v{a.policy_version.version}",
                player_id=a.player_id,
                player_name=None if a.player is None else a.player.name,
                avg_score=sum(a.scores) / len(a.scores),
                rounds_played=len(a.scores),
                best_rank=a.best_rank,
                recent_rounds=build_recent_rounds({a.policy_version.id}),
            )
            for a in agg_by_pv.values()
        ]
    else:
        # Group by player: collapse a player's multiple policy_versions into
        # one entry. Entries without a player_id are excluded.
        by_player: dict[PlayerId, list[_LeaderboardAgg]] = {}
        for a in agg_by_pv.values():
            if a.player_id is None:
                continue
            by_player.setdefault(a.player_id, []).append(a)
        entries = []
        for player_id, group in by_player.items():
            flat_scores = [s for a in group for s in a.scores]
            entries.append(
                LeaderboardEntryPublic(
                    player_id=player_id,
                    player_name=next((a.player.name for a in group if a.player is not None), None),
                    avg_score=sum(flat_scores) / len(flat_scores) if flat_scores else 0.0,
                    rounds_played=len(flat_scores),
                    best_rank=min(a.best_rank for a in group),
                    recent_rounds=build_recent_rounds({a.policy_version.id for a in group}),
                )
            )
    entries.sort(key=lambda e: (-e.avg_score, e.best_rank))
    return entries
