from __future__ import annotations

from typing import NoReturn
from uuid import UUID

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.queries.player_queries import get_or_create_default_player
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.api_types import (
    V2CreateLeagueRequest,
    V2CreateLeagueSubmissionRequest,
    V2LeagueVisibilitySettings,
    V2UpdateLeagueVisibilityRequest,
)
from metta.app_backend.v2.commissioners import RoundSchedulingConfig, is_registered_commissioner
from metta.app_backend.v2.league_policy_memberships import (
    create_league_policy_membership,
    policy_version_has_active_league_policy_membership,
    select_league_submission_division,
)
from metta.app_backend.v2.models import (
    Division,
    DivisionLadderEntryPublic,
    Game,
    GameId,
    League,
    LeagueId,
    LeaguePolicyMembership,
    LeaguePublic,
    LeagueSubmission,
    LeagueSubmissionPublic,
    LeagueSubmissionStatus,
    Mod,
)
from metta.app_backend.v2.routes._shared import (
    SUBMITTER_AUTH,
    TEAM_AUTH,
    assert_policy_version_has_league_artifact,
    authenticated_player_id,
    can_access_private_v2_leagues,
    ensure_slug_free,
    load_scalar_or_404,
    make_public_id_getter,
    resolve_slug,
)

_LEAGUE_EAGER = (
    selectinload(League.game),
    selectinload(League.mod).selectinload(Mod.game),
)

_SUBMISSION_EAGER = (
    selectinload(LeagueSubmission.league).selectinload(League.game),
    selectinload(LeagueSubmission.league).selectinload(League.mod).selectinload(Mod.game),
    selectinload(LeagueSubmission.policy_version).selectinload(PolicyVersion.policy),
    selectinload(LeagueSubmission.policy_version).selectinload(PolicyVersion.player),
    selectinload(LeagueSubmission.league_policy_membership),
)

router = APIRouter(tags=["v2"])

_get_game = make_public_id_getter(Game, Game.game_id, "Game")
_get_mod = make_public_id_getter(Mod, Mod.mod_id, "Mod")
_get_league = make_public_id_getter(League, League.league_id, "League")


async def _load_submission(session, submission_id: UUID) -> LeagueSubmission:
    stmt = select(LeagueSubmission).options(*_SUBMISSION_EAGER).where(LeagueSubmission.id == submission_id)
    return await load_scalar_or_404(session, stmt, "Submission", submission_id)


def _raise_league_not_found(league_id: LeagueId) -> NoReturn:
    raise HTTPException(status_code=404, detail=f"League {league_id} not found")


def _assert_league_visible(league: League, user: AuthContext) -> None:
    if not league.public and not can_access_private_v2_leagues(user):
        _raise_league_not_found(league.league_id)


async def _submission_player_id(
    session,
    *,
    user: AuthContext,
    policy_owner_user_id: str,
    requested_player_id: PlayerId | None,
) -> PlayerId:
    if policy_owner_user_id != user.id:
        if not user.is_softmax_team_member:
            raise HTTPException(status_code=403, detail="Cannot submit another user's policy version")
        policy_owner = AuthContext(id=policy_owner_user_id, email="", subject_id=policy_owner_user_id)
        player = await get_or_create_default_player(session, policy_owner)
        return PlayerId.validate(f"{PlayerId.prefix}{player.id}")

    if user.is_player:
        player_id = authenticated_player_id(user)
        assert player_id is not None
        if requested_player_id is not None and requested_player_id != player_id:
            raise HTTPException(status_code=403, detail="player_id does not match authenticated player")
        return player_id

    if requested_player_id is not None:
        player_stmt = (
            select(Player)
            .where(Player.player_id == requested_player_id)
            .where(Player.owner_user_id == user.id)
            .where(col(Player.disabled_at).is_(None))
        )
        return (await load_scalar_or_404(session, player_stmt, "Player", requested_player_id)).player_id

    player = await get_or_create_default_player(session, user)
    return PlayerId.validate(f"{PlayerId.prefix}{player.id}")


async def _requires_submission_processor(session, league: League) -> bool:
    env_config_ids = RoundSchedulingConfig.model_validate(league.commissioner_config or {}).env_config_ids()
    if not env_config_ids:
        return False

    env_config = await session.get(MettagridEnvConfig, env_config_ids[0])
    return env_config is None or env_config.game_engine == "coworld"


@router.get("/leagues", response_model=list[LeaguePublic])
@timed_http_handler
async def list_leagues(game_id: GameId | None = None, user: AuthContext = SUBMITTER_AUTH) -> list[League]:
    async with db_session(read_only=True) as session:
        stmt = (
            select(League)
            .options(*_LEAGUE_EAGER)
            .where(col(League.hidden).is_(False))
            .order_by(League.created_at.desc())
        )
        if game_id is not None:
            stmt = stmt.join(Game, Game.id == League.game_id).where(Game.game_id == game_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.where(col(League.public).is_(True))
        leagues = (await session.execute(stmt)).scalars().all()
    return list(leagues)


@router.post("/leagues", response_model=LeaguePublic)
@timed_http_handler
async def create_league(request: V2CreateLeagueRequest, user: AuthContext = TEAM_AUTH) -> League:
    game = await _get_game(request.game_id)
    mod = None
    if request.mod_id is not None:
        mod = await _get_mod(request.mod_id)
        if mod.game_id != game.id:
            raise HTTPException(status_code=400, detail="mod_id does not belong to the specified game")
    if not is_registered_commissioner(request.commissioner_key):
        raise HTTPException(status_code=400, detail=f"Unknown commissioner_key: {request.commissioner_key!r}")
    slug = resolve_slug(request.name, request.slug)
    async with db_session() as session:
        await ensure_slug_free(session, League, "League", slug)
        league = League(
            game_id=game.id,
            mod_id=None if mod is None else mod.id,
            coworld_name=None if request.coworld_name is None else request.coworld_name.strip(),
            name=request.name.strip(),
            slug=slug,
            description=request.description,
            commissioner_key=request.commissioner_key,
            commissioner_config=request.commissioner_config,
            rules=request.rules,
            public=request.public,
            hidden=request.hidden,
            notes=request.notes,
        )
        session.add(league)
        await session.commit()
        stmt = select(League).options(*_LEAGUE_EAGER).where(League.id == league.id)
        return await load_scalar_or_404(session, stmt, "League", league.id)


@router.get("/leagues/{league_id}", response_model=LeaguePublic)
@timed_http_handler
async def get_league(league_id: LeagueId, user: AuthContext = SUBMITTER_AUTH) -> League:
    async with db_session(read_only=True) as session:
        stmt = select(League).options(*_LEAGUE_EAGER).where(League.league_id == league_id)
        league = await load_scalar_or_404(session, stmt, "League", league_id)
    _assert_league_visible(league, user)
    return league


@router.get("/leagues/{league_id}/visibility", response_model=V2LeagueVisibilitySettings)
@timed_http_handler
async def get_league_visibility(league_id: LeagueId, _user: AuthContext = TEAM_AUTH) -> V2LeagueVisibilitySettings:
    league = await _get_league(league_id)
    return V2LeagueVisibilitySettings(public=league.public, hidden=league.hidden)


@router.post("/leagues/{league_id}/visibility", response_model=V2LeagueVisibilitySettings)
@timed_http_handler
async def update_league_visibility(
    league_id: LeagueId,
    request: V2UpdateLeagueVisibilityRequest,
    _user: AuthContext = TEAM_AUTH,
) -> V2LeagueVisibilitySettings:
    async with db_session() as session:
        stmt = select(League).where(League.league_id == league_id)
        league = await load_scalar_or_404(session, stmt, "League", league_id)
        league.public = request.public
        league.hidden = request.hidden
        await session.commit()
        return V2LeagueVisibilitySettings(public=league.public, hidden=league.hidden)


@router.get("/leagues/{league_id}/division-ladder", response_model=list[DivisionLadderEntryPublic])
@timed_http_handler
async def get_league_division_ladder(
    league_id: LeagueId,
    user: AuthContext = SUBMITTER_AUTH,
) -> list[DivisionLadderEntryPublic]:
    async with db_session(read_only=True) as session:
        league = (await session.execute(select(League).where(League.league_id == league_id))).scalar_one_or_none()
        if league is None:
            _raise_league_not_found(league_id)
        _assert_league_visible(league, user)

        # Count distinct players so a user with multiple active policy
        # versions in the same division isn't counted multiple times.
        count_subq = (
            select(
                LeaguePolicyMembership.division_id.label("division_id"),
                func.count(func.distinct(LeaguePolicyMembership.player_id)).label("member_count"),
            )
            .where(LeaguePolicyMembership.league_id == league.id)
            .where(LeaguePolicyMembership.is_active.is_(True))
            .where(col(LeaguePolicyMembership.player_id).is_not(None))
            .group_by(LeaguePolicyMembership.division_id)
            .subquery()
        )
        rows = (
            await session.execute(
                select(Division, func.coalesce(count_subq.c.member_count, 0))
                .outerjoin(count_subq, count_subq.c.division_id == Division.id)
                .where(Division.league_id == league.id)
                .order_by(Division.level.asc())
            )
        ).all()
    return [
        DivisionLadderEntryPublic(
            id=division.division_id,
            name=division.name,
            level=division.level,
            member_count=int(member_count),
        )
        for division, member_count in rows
    ]


@router.get("/league-submissions", response_model=list[LeagueSubmissionPublic])
@timed_http_handler
async def list_league_submissions(
    league_id: LeagueId | None = None,
    player_id: PlayerId | None = None,
    policy_version_id: UUID | None = None,
    mine: bool = Query(default=False),
    limit: int | None = Query(default=None, ge=1, le=1000),
    user: AuthContext = SUBMITTER_AUTH,
) -> list[LeagueSubmission]:
    async with db_session(read_only=True) as session:
        stmt = (
            select(LeagueSubmission)
            .join(League, League.id == LeagueSubmission.league_id)
            .options(*_SUBMISSION_EAGER)
            .order_by(LeagueSubmission.created_at.desc())
        )
        if league_id is not None:
            stmt = stmt.where(League.league_id == league_id)
        if not can_access_private_v2_leagues(user):
            stmt = stmt.where(col(League.public).is_(True))
        authenticated_player = authenticated_player_id(user)
        if player_id is not None or authenticated_player is not None or mine:
            stmt = stmt.join(PolicyVersion, PolicyVersion.id == LeagueSubmission.policy_version_id)
            if player_id is not None:
                stmt = stmt.where(PolicyVersion.player_id == player_id)
            if authenticated_player is not None:
                stmt = stmt.where(PolicyVersion.player_id == authenticated_player)
            elif mine:
                stmt = stmt.where(
                    col(PolicyVersion.player_id).in_(
                        select(Player.player_id)
                        .where(Player.owner_user_id == user.id)
                        .where(col(Player.disabled_at).is_(None))
                    )
                )
        if policy_version_id is not None:
            stmt = stmt.where(LeagueSubmission.policy_version_id == policy_version_id)
        if limit is not None:
            stmt = stmt.limit(limit)
        submissions = (await session.execute(stmt)).scalars().all()
    return list(submissions)


@router.post("/league-submissions", response_model=LeagueSubmissionPublic)
@timed_http_handler
async def create_league_submission(
    request: V2CreateLeagueSubmissionRequest,
    user: AuthContext = SUBMITTER_AUTH,
) -> LeagueSubmission:
    league = await _get_league(request.league_id)

    async with db_session() as session:
        pv_stmt = (
            select(PolicyVersion)
            .options(selectinload(PolicyVersion.policy))
            .where(PolicyVersion.id == request.policy_version_id)
        )
        policy_version = await load_scalar_or_404(session, pv_stmt, "Policy version", request.policy_version_id)
        await assert_policy_version_has_league_artifact(session, league, policy_version)
        if await policy_version_has_active_league_policy_membership(session, league.id, policy_version.id):
            raise HTTPException(
                status_code=409,
                detail=f"policy version {policy_version.id} already has an active membership in this league",
            )
        expected_player_id = await _submission_player_id(
            session,
            user=user,
            policy_owner_user_id=policy_version.policy.user_id,
            requested_player_id=request.player_id,
        )
        _assert_league_visible(league, user)
        if policy_version.player_id is None:
            policy_version.player_id = expected_player_id
            session.add(policy_version)
        elif policy_version.player_id != expected_player_id:
            raise HTTPException(
                status_code=409,
                detail=(f"policy version {policy_version.id} is already assigned to player {policy_version.player_id}"),
            )
        submission = LeagueSubmission(
            league_id=league.id,
            policy_version_id=policy_version.id,
            preferences=request.preferences,
            notes=request.notes,
        )
        session.add(submission)
        if (league.commissioner_config or {}).get("reject_submissions"):
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = "league is configured to reject submissions"
        elif not await _requires_submission_processor(session, league):
            divisions = (
                (
                    await session.execute(
                        select(Division).where(Division.league_id == league.id).order_by(Division.level)
                    )
                )
                .scalars()
                .all()
            )
            division = select_league_submission_division(league, divisions)
            if division is None:
                raise HTTPException(status_code=400, detail="league has no divisions")
            await session.flush()
            await create_league_policy_membership(
                session=session,
                league=league,
                division=division,
                policy_version=policy_version,
                submission=submission,
                is_champion=True,
            )
        await session.commit()
        return await _load_submission(session, submission.id)
