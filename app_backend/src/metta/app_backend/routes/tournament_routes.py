import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import boto3
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload, selectinload
from sqlmodel import col, select

# pyright: reportArgumentType=false
# SQLModel's Relationship() returns the target type, not SQLAlchemy's InstrumentedAttribute,
# causing false positives on join() and selectinload() calls.
from metta.app_backend.auth import (
    AuthContext,
    can_access_team_routes,
    maybe_auth,
    no_auth,
    require_auth,
)
from metta.app_backend.database import db_session
from metta.app_backend.episode_runner_images import (
    get_episode_runner_registry,
    list_available_episode_runner_compat_versions,
)
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.job_runner.job_artifacts import (
    JobArtifact,
    job_policy_log_key,
    job_policy_log_prefix,
    read_job_artifact,
)
from metta.app_backend.models.episodes import Episode, EpisodeJob
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import (
    Match,
    MatchPlayer,
    MatchStatus,
    MembershipChange,
    MettagridEnvConfig,
    Pool,
    PoolPlayer,
    Season,
    Team,
    TeamPolicyVersion,
)
from metta.app_backend.notifications.discord import announce_first_policy_submission
from metta.app_backend.queries import policy_queries
from metta.app_backend.queries.episode_stats import (
    EpisodeResponse,
    PolicyVersionSummary,
    build_episode_response,
)
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import exclude_from_public_docs, public_api
from metta.app_backend.tournament import registry as tournament_registry
from metta.app_backend.tournament.commissioners.base import CommissionerBase, PoolDescription
from metta.app_backend.tournament.commissioners.beta_test import BetaTestCommissioner
from metta.app_backend.tournament.commissioners.factory import build_commissioner
from metta.app_backend.tournament.commissioners.teams.base import TeamCommissionerBase
from metta.app_backend.tournament.progress import StageStats, TeamTournamentProgress
from metta.app_backend.tournament.referees.base import PolicyRankRow, get_freeplay_leaderboard_ranks_for_policy_ids
from metta.app_backend.tournament.referees.role_win_rate import AmongThemRoleWinRateScorer
from metta.app_backend.tournament.referees.teams.score_stage import (
    ScoreStageReferee,
    get_team_policy_placement_leaderboard_for_policy_ids,
)
from metta.app_backend.tournament.scripts.roll_season import roll_season_version
from metta.app_backend.tournament.season_resolver import get_season_versions, parse_season_ref, resolve_season
from metta.app_backend.tournament.settings import DEFAULT_FREEPLAY_SEASON
from metta.app_backend.tournament.stage_stats import build_stage_stats_row, load_stage_stats_counts
from metta.app_backend.tournament.tournament_ops import apply_membership_changes, replace_in_entry_pool

logger = logging.getLogger(__name__)
USER_AUTH = Depends(require_auth())
SUBMITTER_AUTH = Depends(require_auth(allow_player=True))
OPTIONAL_AUTH = Depends(maybe_auth())
OWNER_AUTH = Depends(require_auth(allow_player=True))
OWNER_OPTIONAL_AUTH = Depends(maybe_auth(allow_player=True))
PUBLIC_AUTH = Depends(no_auth())
TEAM_AUTH = Depends(require_auth(require_softmax_team_member=True))
ADMIN_AUTH = Depends(require_auth(require_softmax_admin=True))


def _include_commissioner_in_user_summaries(commissioner: CommissionerBase) -> bool:
    return not isinstance(commissioner, BetaTestCommissioner)


async def _validate_requested_compat_version(raw_compat_version: str) -> str:
    compat_version = raw_compat_version.strip()
    if not compat_version:
        raise HTTPException(status_code=400, detail="compat_version is required")

    available_compat_versions = await list_available_episode_runner_compat_versions()
    if compat_version not in available_compat_versions:
        raise HTTPException(
            status_code=400,
            detail=f"compat_version {compat_version} is not available in {get_episode_runner_registry()}",
        )
    return compat_version


def _agent_idx_from_filename(filename: str) -> int | None:
    """Extract agent index from a policy log filename like 'policy_agent_3.txt'."""
    m = re.match(r"policy_agent_(\d+)\.txt", filename)
    return int(m.group(1)) if m else None


async def get_session(request: Request):
    async with db_session(read_only=request.method == "GET") as session:
        yield session


class LeaderboardEntry(BaseModel):
    rank: int = Field(description="1-indexed position on the leaderboard")
    policy: PolicyVersionSummary = Field(description="Identity of the ranked policy version")
    score: float = Field(description="Elo or rating score")
    score_stddev: float | None = Field(
        default=None,
        description="Standard deviation of per-match policy scores under the leaderboard weighting.",
    )
    score_percentiles: dict[int, float] = Field(
        default_factory=dict,
        description="Weighted percentiles of per-match policy scores, keyed by percentile (e.g. 30, 60, 90).",
    )
    matches: int = Field(description="Number of matches played")


class ScorePoliciesLeaderboardEntry(BaseModel):
    rank: int = Field(description="1-indexed position on the score-policies leaderboard")
    policy: PolicyVersionSummary = Field(description="Identity of the ranked policy version")
    placement_score: float = Field(
        description=(
            "Sum of a policy's best team placements (top_k). "
            "Missing appearances are penalized as (total ranked teams + 1)."
        )
    )
    team_appearances: int = Field(description="Number of ranked teams containing this policy")
    team_ranks: list[int] = Field(
        description=(
            "Sorted 1-indexed team ranks where this policy appears in the source team pool used for "
            "score-policies placement scoring"
        )
    )


class FreeplayDetails(BaseModel):
    user_id: str
    matches_remaining: int
    last_match_at: datetime | None
    entered_at: datetime | None
    pool: str
    failed: int = 0
    retired: bool = False


class FreeplayResultEntry(BaseModel):
    leaderboard: LeaderboardEntry
    freeplay: FreeplayDetails


class PoolMembership(BaseModel):
    pool_name: str = Field(description="Name of the pool")
    active: bool = Field(description="Whether the policy is currently active in this pool")
    completed: int = Field(description="Number of completed matches")
    failed: int = Field(description="Number of failed matches")
    pending: int = Field(description="Number of pending matches")


class PolicySummary(BaseModel):
    policy: PolicyVersionSummary = Field(description="Identity of the policy version")
    pools: list[PoolMembership] = Field(description="Pool membership details for this policy")
    entered_at: str = Field(description="ISO 8601 timestamp of when the policy entered the season")


class SubmitRequest(BaseModel):
    policy_version_id: UUID = Field(description="ID of the policy version to submit")


class SubmitResponse(BaseModel):
    pools: list[str] = Field(description="Names of pools the policy was added to")


class MatchPlayerInfo(BaseModel):
    policy: PolicyVersionSummary = Field(description="Identity of the participating policy version")
    num_agents: int = Field(description="Number of agents controlled by this policy in the match")
    score: float | None = Field(description="Score awarded to this player, if the match completed")


class MatchResponse(BaseModel):
    id: UUID = Field(description="Unique match identifier")
    season_name: str = Field(description="Name of the season this match belongs to")
    pool_name: str = Field(description="Name of the pool this match was played in")
    status: str = Field(description="Match status: pending, running, completed, or failed")
    assignments: list[int] = Field(description="Per-agent policy index assignment")
    players: list[MatchPlayerInfo] = Field(description="Participating policies and their results")
    error: str | None = Field(description="Error message if the match failed")
    error_type: str | None = Field(description="Error classification if failed")
    episode_id: UUID | None = Field(description="Episode identifier, present if a game was recorded")
    job_id: UUID | None = Field(description="Job identifier, present if match has an associated job")
    episode: EpisodeResponse | None = Field(default=None, description="Full episode data, included in detail responses")
    created_at: datetime = Field(description="When the match was created")


class TeamCogSummary(BaseModel):
    position: int = Field(description="0-indexed slot position of this cog inside the team")
    policy: PolicyVersionSummary = Field(description="Policy version backing this team slot")


class TeamSummary(BaseModel):
    id: UUID = Field(description="Unique team identifier")
    pool_name: str = Field(description="Name of the pool (stage bucket) where this team record exists")
    eliminated: bool = Field(description="Whether this team was culled in its team-eval round")
    score: float | None = Field(
        description="Team score computed for elimination ranking in its current round, if scored"
    )
    matches: int = Field(default=0, description="Number of completed match records linked to this team_id")
    cogs: list[TeamCogSummary] = Field(
        description="Ordered team composition; each cog is one slot containing a policy version"
    )
    created_at: str = Field(description="ISO 8601 timestamp when this team row was created")


class MembershipHistoryEntry(BaseModel):
    season_name: str = Field(description="Name of the season")
    season_version: int | None = Field(description="Version of the season")
    pool_name: str = Field(description="Name of the pool")
    action: str = Field(description="Membership action (e.g. added, removed, retired)")
    notes: str | None = Field(description="Optional notes about the membership change")
    created_at: str = Field(description="ISO 8601 timestamp of the membership change")


class TopPerformingSeasonPolicyRow(BaseModel):
    policy_id: UUID = Field(description="Policy identifier")
    policy_version_id: UUID = Field(description="Policy version identifier")
    policy_name: str | None = Field(description="Policy display name")
    policy_version: int | None = Field(description="Policy version number")
    entered_at: str = Field(description="ISO 8601 timestamp when the policy entered the selected season version")
    rank: int | None = Field(description="1-indexed leaderboard rank, if the policy is currently ranked")
    score: float | None = Field(description="Leaderboard score, if the policy is currently ranked")


class TopPerformingPoliciesBySeasonEntry(BaseModel):
    season_name: str = Field(description="Season name")
    season_ref: str = Field(description="Exact season reference including version, e.g. 'beta:v3'")
    season_display_name: str = Field(description="Human-readable season display name")
    season_version: int = Field(description="Selected season version")
    canonical: bool = Field(description="Whether the selected season version is canonical")
    best_rank: int | None = Field(description="Best current leaderboard rank among the user's policies in this season")
    latest_submission: str | None = Field(
        description="ISO 8601 timestamp of the latest submitted policy in this season"
    )
    total_policy_count: int = Field(description="Total number of the user's submitted policy versions in this season")
    policies: list[TopPerformingSeasonPolicyRow] = Field(
        description="Top submitted policies for this season, sorted by rank first and latest submission second"
    )


class HomeRankedPolicySummary(BaseModel):
    policy_id: UUID = Field(description="Policy identifier")
    policy_version_id: UUID = Field(description="Policy version identifier")
    policy_name: str | None = Field(description="Policy display name")
    policy_version: int | None = Field(description="Policy version number")
    rank: int = Field(description="1-indexed leaderboard rank")
    score: float = Field(description="Leaderboard score")
    season_name: str = Field(description="Season name")
    season_ref: str = Field(description="Exact season reference including version, e.g. 'beta:v3'")
    season_version: int = Field(description="Selected season version")
    season_display_name: str = Field(description="Human-readable season display name")
    canonical: bool = Field(description="Whether the selected season version is canonical")


class LatestUploadedPolicySummary(BaseModel):
    policy_id: UUID = Field(description="Policy identifier")
    policy_version_id: UUID = Field(description="Most recently uploaded policy version identifier")
    policy_name: str | None = Field(description="Policy display name")
    policy_version: int | None = Field(description="Policy version number")
    created_at: str = Field(description="Upload timestamp for the latest policy version")


class HomeRecentSeasonEntrySummary(BaseModel):
    policy_id: UUID = Field(description="Policy identifier")
    policy_version_id: UUID = Field(description="Policy version identifier")
    policy_name: str | None = Field(description="Policy display name")
    policy_version: int | None = Field(description="Policy version number")
    entered_at: str = Field(description="ISO 8601 timestamp when the policy entered the current season")


class MyHomeSummary(BaseModel):
    owned_policy_count: int = Field(description="Number of distinct policies owned by the authenticated user")
    has_submission: bool = Field(
        description="Whether the authenticated user has submitted a policy to any visible season"
    )
    best_policy: HomeRankedPolicySummary | None = Field(description="Best ranked policy across selected seasons")
    latest_uploaded_policy: LatestUploadedPolicySummary | None = Field(
        description="Most recently uploaded policy version owned by the authenticated user"
    )
    current_season_name: str | None = Field(
        default=None,
        description="Canonical public season name used for current-season home feed cards",
    )
    recent_current_season_entries: list[HomeRecentSeasonEntrySummary] = Field(
        default_factory=list,
        description="Most recent policy entries in the current season, limited for home-page display",
    )


class VoRTimeSeriesPoint(BaseModel):
    timestamp: str = Field(description="ISO 8601 timestamp of the match")
    policy_name: str = Field(description="Policy lineage name")
    policy_version: int = Field(description="Version number")
    score: float = Field(description="Match score (VoR)")


class VoRTimeSeriesResponse(BaseModel):
    points: list[VoRTimeSeriesPoint] = Field(description="Time-series points for all relevant policies")
    downsampled: bool = Field(default=False, description="Whether the data has been downsampled")


class LineageStat(BaseModel):
    policy_name: str = Field(description="Policy lineage name")
    best_version: int = Field(description="Version with the highest VoR/score")
    best_score: float = Field(description="Best VoR/score across all versions")
    latest_version: int = Field(description="Most recently uploaded version number")
    total_matches: int = Field(description="Total completed matches across all versions")
    is_active: bool = Field(description="Whether any version had a match in the last hour")


class LineageStatsResponse(BaseModel):
    lineages: list[LineageStat] = Field(description="Per-lineage aggregated statistics")


class PoolInfo(BaseModel):
    id: UUID | None = Field(default=None, description="Database identifier of the pool")
    name: str = Field(description="Name of the pool")
    description: str = Field(description="Human-readable description of the pool")
    config_id: UUID | None = Field(default=None, description="Identifier of the pool's environment configuration")


class PoolConfigInfo(BaseModel):
    pool_name: str = Field(description="Name of the pool")
    game_engine: str = Field(description="Episode runner game engine for this pool")
    config: dict[str, Any] = Field(description="Environment configuration")


class SeasonVersionInfo(BaseModel):
    version: int = Field(description="Season version number")
    canonical: bool = Field(description="Whether this is the canonical (active) version")
    disabled_at: str | None = Field(description="ISO 8601 timestamp when this version was disabled")
    created_at: str = Field(description="ISO 8601 timestamp when this version was created")
    compat_version: str | None = Field(default=None, description="Compatibility version string (e.g. '0.4')")


class RollSeasonRequest(BaseModel):
    compat_version: str = Field(min_length=1, description="Compatibility version for the rolled season")


class UpdateCurrentSeasonCompatVersionRequest(BaseModel):
    compat_version: str = Field(min_length=1, description="Compatibility version for the current canonical season")


class SeasonVisibilitySettings(BaseModel):
    public: bool = Field(description="Whether this season is visible to non-Softmax users")
    hidden: bool = Field(description="Whether this season is excluded from season list endpoints")


class UpdateCurrentSeasonVisibilityRequest(SeasonVisibilitySettings):
    pass


class RetirePolicyRequest(BaseModel):
    notes: str | None = Field(default=None, description="Optional notes explaining why the policy is being retired")


class RetirePolicyResponse(BaseModel):
    policy_version_id: UUID = Field(description="ID of the retired policy version")
    pools_retired: list[str] = Field(description="Names of pools the policy was retired from")


def _extract_game_description(commissioner: CommissionerBase, season_version: int) -> str:
    for referee in commissioner.get_referees(season_version).values():
        if referee.game is not None and referee.game.game_description:
            return referee.game.game_description
    return ""


def _pool_summary(pool_desc: PoolDescription, db_pools: dict[str, Pool]) -> PoolInfo:
    db_pool = db_pools.get(pool_desc.name)
    return PoolInfo(
        id=db_pool.id if db_pool is not None else None,
        name=pool_desc.name,
        description=pool_desc.description,
        config_id=db_pool.env_config_id if db_pool is not None else None,
    )


class SeasonSummary(BaseModel):
    id: UUID = Field(description="Unique season identifier")
    name: str = Field(description="Short name of the season")
    display_name: str = Field(description="Human-readable season title for UI display")
    version: int = Field(description="Season version number")
    canonical: bool = Field(description="Whether this is the canonical (active) version")
    summary: str = Field(description="Human-readable description of the season")
    game_description: str = Field(default="", description="Markdown description of the game and its rules")
    entry_pool: str | None = Field(default=None, description="Name of the pool where new policies are submitted")
    leaderboard_pool: str | None = Field(default=None, description="Name of the pool used for the leaderboard")
    is_default: bool = Field(description="Whether this is the default season for its tournament type")
    status: Literal["not_started", "in_progress", "complete"] = Field(description="High-level tournament status")
    compat_version: str | None = Field(default=None, description="Compatibility version string (e.g. '0.4')")
    created_at: str = Field(description="ISO 8601 timestamp when this season version was created")
    public: bool = Field(description="Whether this season is visible to non-Softmax users")
    tournament_type: Literal["freeplay", "team"] = Field(description="Tournament format")
    auto_roll_hour_utc: int | None = Field(default=None, description="UTC hour (0-23) when completed seasons auto-roll")
    pools: list[PoolInfo] = Field(description="Pools in this season")

    @classmethod
    async def from_commissioner(
        cls,
        season: Season,
        season_name: str,
        pools_by_name: dict[str, Pool] | None = None,
    ) -> "SeasonSummary":
        commissioner = await build_commissioner(season_name, season_id=season.id)
        desc = commissioner.description_for_version(season.version)
        db_pools = pools_by_name or {}

        auto_roll_hour_utc = None
        if season.team_tournament_config is not None:
            from metta.app_backend.tournament.commissioners.teams.config import TeamTournamentConfig  # noqa: PLC0415

            auto_roll_hour_utc = TeamTournamentConfig.model_validate(season.team_tournament_config).auto_roll_hour_utc

        return cls(
            id=season.id,
            name=season_name,
            display_name=commissioner.display_name,
            version=season.version,
            canonical=season.canonical,
            summary=desc.summary,
            game_description=_extract_game_description(commissioner, season.version),
            entry_pool=commissioner.entry_pool,
            leaderboard_pool=commissioner.leaderboard_pool,
            is_default=season_name == DEFAULT_FREEPLAY_SEASON,
            status=season.implied_status,
            compat_version=season.compat_version,
            created_at=season.created_at.isoformat(),
            public=season.public,
            tournament_type=season.tournament_type,
            auto_roll_hour_utc=auto_roll_hour_utc,
            pools=[_pool_summary(p, db_pools) for p in desc.pools],
        )


class SeasonDetail(SeasonSummary):
    status: Literal["not_started", "in_progress", "complete"] = Field(
        description="High-level tournament status inferred from season/progress state"
    )
    started_at: str | None = Field(default=None, description="ISO 8601 timestamp when the season was started")
    tournament_type: Literal["freeplay", "team"] = Field(description="Tournament format")
    entrant_count: int = Field(description="Unique policy versions that have entered the season")
    active_entrant_count: int = Field(description="Unique non-retired policy versions still active in the season")
    match_count: int = Field(description="Total matches created across all pools in this season")
    stage_count: int = Field(description="Number of configured stages")

    @classmethod
    async def from_commissioner(
        cls,
        season: Season,
        season_name: str,
        counts: tuple[int, int, int],
        pools_by_name: dict[str, Pool] | None = None,
    ) -> "SeasonDetail":
        commissioner = await build_commissioner(season_name, season_id=season.id)
        desc = commissioner.description_for_version(season.version)
        db_pools = pools_by_name or {}
        entrant_count, active_entrant_count, match_count = counts
        tournament_type = season.tournament_type
        status = season.implied_status
        stage_count = len(desc.pools)
        if tournament_type == "team":
            assert isinstance(commissioner, TeamCommissionerBase)
            progress = await commissioner.get_progress()
            status = _infer_team_season_status(season, progress)
            stage_count = len(progress.stage_flow)
        return cls(
            id=season.id,
            name=season_name,
            version=season.version,
            canonical=season.canonical,
            summary=desc.summary,
            game_description=_extract_game_description(commissioner, season.version),
            entry_pool=commissioner.entry_pool,
            leaderboard_pool=commissioner.leaderboard_pool,
            is_default=season_name == DEFAULT_FREEPLAY_SEASON,
            compat_version=season.compat_version,
            pools=[_pool_summary(p, db_pools) for p in desc.pools],
            public=season.public,
            status=status,
            display_name=commissioner.display_name,
            created_at=season.created_at.isoformat(),
            started_at=season.started_at.isoformat() if season.started_at else None,
            tournament_type=tournament_type,
            entrant_count=entrant_count,
            active_entrant_count=active_entrant_count,
            match_count=match_count,
            stage_count=stage_count,
        )


def _infer_team_season_status(
    season: Season,
    progress: TeamTournamentProgress,
) -> Literal["not_started", "in_progress", "complete"]:
    if season.implied_status == "complete":
        return "complete"
    if not progress.started:
        return "not_started"
    if progress.phase == "complete":
        return "complete"
    return "in_progress"


async def _resolve_season_or_404(
    session: AsyncSession,
    season_name: str,
    *,
    user: AuthContext | None = None,
) -> tuple[str, Season]:
    name, version = parse_season_ref(season_name)
    if name not in tournament_registry.SEASONS:
        raise HTTPException(status_code=404, detail="Season not found")
    season = await resolve_season(session, name, version)
    if not season:
        raise HTTPException(status_code=404, detail="Season version not found")
    if not season.public and not can_access_team_routes(user):
        raise HTTPException(status_code=404, detail="Season not found")
    return name, season


async def _resolve_canonical_season_by_id_or_404(
    session: AsyncSession,
    season_id: UUID,
) -> tuple[str, Season]:
    season = (await session.execute(select(Season).where(Season.id == season_id))).scalar_one_or_none()
    if not season:
        raise HTTPException(status_code=404, detail="Season not found")
    if not season.canonical:
        raise HTTPException(status_code=400, detail="Only the canonical season version can be rolled")
    if season.name not in tournament_registry.SEASONS:
        raise HTTPException(status_code=404, detail="Season not found")
    return season.name, season


async def _get_pools_by_name(session: AsyncSession, season_id: UUID) -> dict[str, Pool]:
    pools = (await session.execute(select(Pool).where(Pool.season_id == season_id))).scalars().all()
    return {p.name: p for p in pools if p.name}


async def _load_policy_version_summaries(
    session: AsyncSession,
    policy_version_ids: list[UUID],
) -> dict[UUID, PolicyVersionSummary]:
    if not policy_version_ids:
        return {}

    pvs_result = (
        (
            await session.execute(
                select(PolicyVersion)
                .where(col(PolicyVersion.id).in_(policy_version_ids))
                .options(selectinload(PolicyVersion.policy))
            )
        )
        .scalars()
        .all()
    )
    return {pv.id: PolicyVersionSummary.from_model(pv) for pv in pvs_result}


async def _resolve_season_and_commissioner_or_404(
    session: AsyncSession,
    season_name: str,
    *,
    user: AuthContext | None = None,
) -> tuple[str, Season, CommissionerBase]:
    name, season = await _resolve_season_or_404(session, season_name, user=user)
    commissioner = await build_commissioner(name, season_id=season.id)
    return name, season, commissioner


async def _resolve_team_commissioner_or_400(
    session: AsyncSession,
    season_name: str,
    *,
    user: AuthContext | None = None,
    detail: str,
) -> tuple[str, Season, TeamCommissionerBase]:
    name, season, commissioner = await _resolve_season_and_commissioner_or_404(
        session,
        season_name,
        user=user,
    )
    if not isinstance(commissioner, TeamCommissionerBase):
        raise HTTPException(status_code=400, detail=detail)
    return name, season, commissioner


async def _build_policy_leaderboard(
    session: AsyncSession,
    commissioner: CommissionerBase,
    *,
    pool_name: str | None = None,
) -> list[LeaderboardEntry]:
    leaderboard = await commissioner.get_leaderboard_with_stats(pool_name=pool_name)
    if not leaderboard:
        return []

    pv_ids = [entry.policy_version_id for entry in leaderboard]
    policy_summaries = await _load_policy_version_summaries(session, pv_ids)
    return [
        LeaderboardEntry(
            rank=i + 1,
            policy=policy_summaries.get(
                entry.policy_version_id,
                PolicyVersionSummary(id=entry.policy_version_id, name=None, version=None),
            ),
            score=entry.score,
            score_stddev=entry.score_stddev,
            score_percentiles=entry.score_percentiles,
            matches=entry.match_count,
        )
        for i, entry in enumerate(leaderboard)
    ]


async def _build_score_policies_leaderboard(
    session: AsyncSession,
    commissioner: TeamCommissionerBase,
) -> list[ScorePoliciesLeaderboardEntry]:
    row = (
        await session.execute(
            select(Pool, Season.version)
            .join(Pool.season)
            .where(Pool.season_id == commissioner.season_id)
            .where(Pool.name == commissioner.leaderboard_pool)
        )
    ).one_or_none()
    if row is None:
        return []
    pool, season_version = row

    score_referee = commissioner.get_referees(season_version).get(commissioner.leaderboard_pool)
    assert isinstance(score_referee, ScoreStageReferee)

    leaderboard = await score_referee.get_leaderboard_with_team_ranks(pool.id)
    if not leaderboard:
        return []

    pv_ids = [pv_id for pv_id, _, _ in leaderboard]
    policy_summaries = await _load_policy_version_summaries(session, pv_ids)
    return [
        ScorePoliciesLeaderboardEntry(
            rank=i + 1,
            policy=policy_summaries.get(pv_id, PolicyVersionSummary(id=pv_id, name=None, version=None)),
            placement_score=score,
            team_appearances=len(team_ranks),
            team_ranks=team_ranks,
        )
        for i, (pv_id, score, team_ranks) in enumerate(leaderboard)
    ]


def _compare_home_ranked_policies(left: HomeRankedPolicySummary, right: HomeRankedPolicySummary) -> int:
    if left.rank != right.rank:
        return left.rank - right.rank
    if left.score != right.score:
        return -1 if left.score > right.score else 1
    return 0


async def _build_team_summaries(
    session: AsyncSession,
    *,
    season_id: UUID,
    limit: int = 50,
    offset: int = 0,
    pool_name: str | None = None,
    eliminated: bool | None = None,
    policy_version_id: UUID | None = None,
) -> list[TeamSummary]:
    query = (
        select(Team)
        .join(Team.pool)
        .where(Pool.season_id == season_id)
        .options(
            selectinload(Team.policy_versions).options(
                selectinload(TeamPolicyVersion.policy_version).options(
                    selectinload(PolicyVersion.policy),
                    raiseload("*"),
                ),
                raiseload("*"),
            ),
            selectinload(Team.pool).raiseload("*"),
            raiseload("*"),
        )
    )

    if pool_name is not None:
        query = query.where(Pool.name == pool_name)
    if eliminated is not None:
        query = query.where(Team.eliminated == eliminated)
    if policy_version_id is not None:
        subq = select(TeamPolicyVersion.team_id).where(TeamPolicyVersion.policy_version_id == policy_version_id)
        query = query.where(col(Team.id).in_(subq))

    query = query.order_by(Team.score.desc().nulls_last(), col(Team.created_at).desc()).limit(limit).offset(offset)  # type: ignore[union-attr]

    teams = (await session.execute(query)).scalars().all()
    team_ids = [t.id for t in teams]
    match_counts: dict[UUID, int] = {}
    if team_ids:
        match_rows = await session.execute(
            select(Match.team_id, func.count())
            .where(col(Match.team_id).in_(team_ids))
            .where(Match.status == MatchStatus.completed)
            .group_by(Match.team_id)
        )
        match_counts = {row[0]: row[1] for row in match_rows.all() if row[0] is not None}

    return [
        TeamSummary(
            id=t.id,
            pool_name=t.pool.name or "",
            eliminated=t.eliminated,
            score=t.score,
            matches=match_counts.get(t.id, 0),
            cogs=[
                TeamCogSummary(
                    position=tpv.position,
                    policy=PolicyVersionSummary.from_model(tpv.policy_version),
                )
                for tpv in sorted(t.policy_versions, key=lambda c: c.position)
            ],
            created_at=t.created_at.isoformat(),
        )
        for t in teams
    ]


@public_api
def create_tournament_router() -> APIRouter:
    router = APIRouter(prefix="/tournament", tags=["tournament"])

    @router.get("/seasons")
    @timed_http_handler
    async def list_seasons(
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[SeasonSummary]:
        query = select(Season).where(col(Season.canonical).is_(True)).where(col(Season.hidden).is_(False))
        query = query.where(col(Season.name).in_(sorted(tournament_registry.SEASONS)))
        if not can_access_team_routes(user):
            query = query.where(col(Season.public).is_(True))
        seasons = (await session.execute(query)).scalars().all()
        results: list[SeasonSummary] = []
        for season in seasons:
            pools_by_name = await _get_pools_by_name(session, season.id)
            results.append(await SeasonSummary.from_commissioner(season, season.name, pools_by_name))
        return results

    @router.get("/seasons/{season_name}")
    @timed_http_handler
    async def get_season(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> SeasonDetail:
        name, season = await _resolve_season_or_404(session, season_name, user=user)
        entrant_count = (
            await session.execute(
                select(func.count(func.distinct(PoolPlayer.policy_version_id)))
                .select_from(Pool)
                .join(PoolPlayer, PoolPlayer.pool_id == Pool.id)
                .where(Pool.season_id == season.id)
            )
        ).scalar_one()
        active_entrant_count = (
            await session.execute(
                select(func.count(func.distinct(PoolPlayer.policy_version_id)))
                .select_from(Pool)
                .join(PoolPlayer, PoolPlayer.pool_id == Pool.id)
                .where(Pool.season_id == season.id, col(PoolPlayer.retired).is_(False))
            )
        ).scalar_one()
        match_count = (
            await session.execute(
                select(func.count(Match.id))
                .select_from(Pool)
                .join(Match, Match.pool_id == Pool.id)
                .where(Pool.season_id == season.id)
            )
        ).scalar_one()
        return await SeasonDetail.from_commissioner(
            season,
            name,
            (int(entrant_count), int(active_entrant_count), int(match_count)),
            await _get_pools_by_name(session, season.id),
        )

    @router.get("/seasons/{season_name}/pools/{pool_name}/config")
    @timed_http_handler
    async def get_pool_config(
        season_name: str,
        pool_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> PoolConfigInfo:
        _, season = await _resolve_season_or_404(session, season_name, user=user)
        pool = (
            await session.execute(
                select(Pool)
                .where(Pool.season_id == season.id)
                .where(Pool.name == pool_name)
                .options(selectinload(Pool.env_config))
            )
        ).scalar_one_or_none()
        if not pool or not pool.env_config:
            raise HTTPException(status_code=404, detail="Pool config not found")
        return PoolConfigInfo(
            pool_name=pool_name,
            game_engine=pool.env_config.game_engine,
            config=pool.env_config.config,
        )

    @router.get("/configs/{config_id}")
    @timed_http_handler
    async def get_config(
        config_id: UUID,
        _user: None = PUBLIC_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> JSONResponse:
        env_config = (await session.execute(select(MettagridEnvConfig).filter_by(id=config_id))).scalar_one_or_none()
        if not env_config:
            raise HTTPException(status_code=404, detail="Config not found")
        return JSONResponse(content=env_config.config)

    @router.get("/compat-versions")
    @timed_http_handler
    async def list_available_compat_versions(_user: None = PUBLIC_AUTH) -> list[str]:
        return await list_available_episode_runner_compat_versions()

    @router.get("/seasons/{season_name}/versions")
    @timed_http_handler
    async def list_season_versions(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[SeasonVersionInfo]:
        await _resolve_season_or_404(session, season_name, user=user)
        name, _ = parse_season_ref(season_name)
        versions = await get_season_versions(session, name)
        if not versions:
            raise HTTPException(status_code=404, detail="Season not found")

        return [
            SeasonVersionInfo(
                version=s.version,
                canonical=s.canonical,
                disabled_at=s.disabled_at.isoformat() if s.disabled_at else None,
                created_at=s.created_at.isoformat(),
                compat_version=s.compat_version,
            )
            for s in versions
        ]

    @router.post("/seasons/{season_id}/roll")
    @exclude_from_public_docs
    @timed_http_handler
    async def roll_season(
        season_id: UUID,
        request: RollSeasonRequest,
        _user: AuthContext = TEAM_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> SeasonSummary:
        name, season = await _resolve_canonical_season_by_id_or_404(session, season_id)
        commissioner_cls = tournament_registry.SEASONS[name]

        compat_version = await _validate_requested_compat_version(request.compat_version)

        initial_season_fields = commissioner_cls.get_initial_season_fields()
        new_season = await roll_season_version(
            session,
            name,
            overrides={"compat_version": compat_version},
            team_tournament_config=initial_season_fields.get("team_tournament_config"),
        )
        return await SeasonSummary.from_commissioner(
            new_season,
            name,
            await _get_pools_by_name(session, new_season.id),
        )

    @router.post("/seasons/{season_id}/update-current-season-compat-version")
    @exclude_from_public_docs
    @timed_http_handler
    async def update_current_season_compat_version(
        season_id: UUID,
        request: UpdateCurrentSeasonCompatVersionRequest,
        _user: AuthContext = TEAM_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> SeasonSummary:
        name, season = await _resolve_canonical_season_by_id_or_404(session, season_id)

        compat_version = await _validate_requested_compat_version(request.compat_version)

        season.compat_version = compat_version
        await session.commit()
        await session.refresh(season)
        return await SeasonSummary.from_commissioner(
            season,
            name,
            await _get_pools_by_name(session, season.id),
        )

    @router.get("/seasons/{season_id}/current-season-visibility")
    @exclude_from_public_docs
    @timed_http_handler
    async def get_current_season_visibility(
        season_id: UUID,
        _user: AuthContext = ADMIN_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> SeasonVisibilitySettings:
        _, season = await _resolve_canonical_season_by_id_or_404(session, season_id)
        return SeasonVisibilitySettings(public=season.public, hidden=season.hidden)

    @router.post("/seasons/{season_id}/update-current-season-visibility")
    @exclude_from_public_docs
    @timed_http_handler
    async def update_current_season_visibility(
        season_id: UUID,
        request: UpdateCurrentSeasonVisibilityRequest,
        _user: AuthContext = ADMIN_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> SeasonVisibilitySettings:
        _, season = await _resolve_canonical_season_by_id_or_404(session, season_id)
        season.public = request.public
        season.hidden = request.hidden
        await session.commit()
        await session.refresh(season)
        return SeasonVisibilitySettings(public=season.public, hidden=season.hidden)

    @router.get("/seasons/{season_name}/leaderboard")
    @timed_http_handler
    async def get_leaderboard(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        pool: str | None = Query(default=None, description="Pool name to scope leaderboard to (overrides default)"),
    ) -> list[LeaderboardEntry]:
        _, _, commissioner = await _resolve_season_and_commissioner_or_404(
            session,
            season_name,
            user=user,
        )
        return await _build_policy_leaderboard(session, commissioner, pool_name=pool)

    @router.get("/seasons/{season_name}/freeplay-results")
    @timed_http_handler
    async def get_freeplay_results(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        search: str | None = Query(default=None, description="Filter policies by name (case-insensitive substring)"),
        all_versions: bool = Query(
            default=False, description="Show all versions instead of only the latest per policy"
        ),
    ) -> list[FreeplayResultEntry]:
        name, season, commissioner = await _resolve_season_and_commissioner_or_404(
            session,
            season_name,
            user=user,
        )

        referees = commissioner.get_referees(season.version)
        pool_names_to_query = [commissioner.leaderboard_pool]
        if commissioner.entry_pool != commissioner.leaderboard_pool:
            pool_names_to_query.append(commissioner.entry_pool)

        pools = (
            (
                await session.execute(
                    select(Pool).where(Pool.season_id == season.id, col(Pool.name).in_(pool_names_to_query))
                )
            )
            .scalars()
            .all()
        )
        pools_by_name: dict[str, Pool] = {p.name: p for p in pools if p.name}
        if not pools_by_name:
            return []

        pool_ids = [p.id for p in pools]
        all_pool_players = (
            (
                await session.execute(
                    select(PoolPlayer)
                    .where(col(PoolPlayer.pool_id).in_(pool_ids))
                    .options(selectinload(PoolPlayer.policy_version).selectinload(PolicyVersion.policy))
                )
            )
            .scalars()
            .all()
        )

        leaderboard_pool = pools_by_name.get(commissioner.leaderboard_pool)
        pool_id_to_name: dict[UUID, str] = {p.id: p.name for p in pools if p.name}
        leaderboard_policy_ids: set[UUID] = set()
        # pp_id -> (pool_name, match_budget)
        pp_pool_info: dict[UUID, tuple[str, int]] = {}

        # Keyed by (policy_id, version) for all_versions, or just policy_id for latest-only.
        # When the same version appears in multiple pools (qualifying + competition),
        # prefer the leaderboard pool entry.
        best_by_key: dict[tuple, PoolPlayer] = {}

        for pp in all_pool_players:
            pv = pp.policy_version
            pool_name = pool_id_to_name[pp.pool_id]
            referee = referees.get(pool_name)
            budget = getattr(referee, "matches_per_player", 20)
            pp_pool_info[pp.id] = (pool_name, budget)

            if leaderboard_pool and pp.pool_id == leaderboard_pool.id:
                leaderboard_policy_ids.add(pv.policy_id)

            key = (pv.policy_id, pv.version) if all_versions else (pv.policy_id,)
            prev = best_by_key.get(key)
            if prev is None:
                best_by_key[key] = pp
            else:
                prev_pool = pp_pool_info[prev.id][0]
                if pool_name == commissioner.leaderboard_pool and prev_pool != commissioner.leaderboard_pool:
                    best_by_key[key] = pp
                elif pool_name == prev_pool and pv.version > prev.policy_version.version:
                    best_by_key[key] = pp

        selected_pps = list(best_by_key.values())

        if search:
            needle = search.lower()
            selected_pps = [pp for pp in selected_pps if needle in pp.policy_version.policy.name.lower()]

        latest_pp_ids = [pp.id for pp in selected_pps]
        if not latest_pp_ids:
            return []

        is_completed = col(Match.status) == MatchStatus.completed
        is_failed = col(Match.status) == MatchStatus.failed
        is_in_progress = col(Match.status).in_([MatchStatus.pending, MatchStatus.scheduled, MatchStatus.running])
        has_score = col(MatchPlayer.score).is_not(None)

        match_stats_rows = (
            await session.execute(
                select(  # pyright: ignore[reportCallIssue]
                    col(MatchPlayer.pool_player_id).label("pp_id"),
                    func.avg(MatchPlayer.score).filter(is_completed, has_score).label("avg_score"),
                    func.stddev_pop(MatchPlayer.score).filter(is_completed, has_score).label("stddev"),
                    func.count().filter(is_completed, has_score).label("completed"),
                    func.count().filter(is_in_progress).label("in_progress"),
                    func.count().filter(is_failed).label("failed"),
                    func.max(Match.completed_at).filter(is_completed).label("last_match_at"),
                    func.array_agg(MatchPlayer.score).filter(is_completed, has_score).label("scores"),
                )
                .join(Match, Match.id == MatchPlayer.match_id)
                .where(col(MatchPlayer.pool_player_id).in_(latest_pp_ids))
                .group_by(col(MatchPlayer.pool_player_id))
            )
        ).all()

        match_stats: dict[UUID, Any] = {row.pp_id: row for row in match_stats_rows}

        def _percentiles(scores: list[float] | None) -> dict[int, float]:
            if not scores:
                return {}
            s = sorted(scores)
            n = len(s)
            result: dict[int, float] = {}
            for p in range(5, 100, 5):
                idx = (p / 100) * (n - 1)
                lo, hi = int(idx), min(int(idx) + 1, n - 1)
                frac = idx - lo
                result[p] = s[lo] + frac * (s[hi] - s[lo])
            return result

        results: list[FreeplayResultEntry] = []
        for rank_idx, pp in enumerate(selected_pps):
            pv = pp.policy_version
            policy = pv.policy
            pool_name, budget = pp_pool_info[pp.id]
            row = match_stats.get(pp.id)
            completed = int(row.completed) if row else 0
            in_prog = int(row.in_progress) if row else 0
            failed = int(row.failed) if row else 0
            avg_score = float(row.avg_score) if row and row.avg_score is not None else 0.0
            stddev = float(row.stddev) if row and row.stddev is not None else None

            results.append(
                FreeplayResultEntry(
                    leaderboard=LeaderboardEntry(
                        rank=rank_idx + 1,
                        policy=PolicyVersionSummary(id=pv.id, name=policy.name, version=pv.version),
                        score=avg_score,
                        score_stddev=stddev,
                        score_percentiles=_percentiles(row.scores if row else None),
                        matches=completed,
                    ),
                    freeplay=FreeplayDetails(
                        user_id=policy.user_id,
                        matches_remaining=max(0, budget - completed - in_prog),
                        last_match_at=row.last_match_at if row else None,
                        entered_at=pp.created_at,
                        pool=pool_name,
                        failed=failed,
                        retired=pp.retired,
                    ),
                )
            )

        results.sort(key=lambda r: (r.freeplay.entered_at is None, r.freeplay.entered_at), reverse=True)
        return results

    @router.get("/seasons/{season_name}/score-policies-leaderboard")
    @timed_http_handler
    async def get_score_policies_leaderboard(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[ScorePoliciesLeaderboardEntry]:
        _, _, commissioner = await _resolve_team_commissioner_or_400(
            session,
            season_name,
            user=user,
            detail="Score-policies leaderboard is only available for team seasons",
        )
        return await _build_score_policies_leaderboard(session, commissioner)

    @router.get("/seasons/{season_name}/policies")
    @timed_http_handler
    async def get_policies(
        season_name: str,
        user: AuthContext | None = OWNER_OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        mine: bool = Query(default=False, description="Filter to only policies owned by the authenticated user"),
    ) -> list[PolicySummary]:
        _, season = await _resolve_season_or_404(session, season_name, user=user)
        query = (
            select(PolicyVersion)
            .join(PolicyVersion.pool_players)
            .join(PoolPlayer.pool)
            .where(Pool.season_id == season.id)
            .options(
                selectinload(PolicyVersion.policy),
                selectinload(PolicyVersion.pool_players).selectinload(PoolPlayer.pool).selectinload(Pool.season),
            )
            .distinct()
        )

        if mine:
            if user:
                query = query.join(PolicyVersion.policy).where(Policy.user_id == user.id)
            else:
                raise HTTPException(status_code=401, detail="Authentication required for mine=true")

        policy_versions = (await session.execute(query)).scalars().all()

        if not policy_versions:
            return []

        counts_query = (
            select(
                PoolPlayer.policy_version_id,
                col(Pool.name).label("pool_name"),  # type: ignore
                Match.status,
                func.count().label("count"),
            )
            .join(MatchPlayer.match)
            .join(MatchPlayer.pool_player)
            .join(PoolPlayer.pool)
            .where(Pool.season_id == season.id)
            .group_by(PoolPlayer.policy_version_id, Pool.name, Match.status)
        )
        counts_rows = (await session.execute(counts_query)).all()

        match_counts: dict[tuple[UUID, str], dict[str, int]] = {}
        for pv_id, pool_name, status, count in counts_rows:
            key = (pv_id, pool_name)
            if key not in match_counts:
                match_counts[key] = {"completed": 0, "failed": 0, "pending": 0}
            if status == MatchStatus.completed:
                match_counts[key]["completed"] += count
            elif status == MatchStatus.failed:
                match_counts[key]["failed"] += count
            else:
                match_counts[key]["pending"] += count

        def get_pool_membership(pv_id: UUID, pp: PoolPlayer) -> PoolMembership:
            pool_name = pp.pool.name or "unknown"
            counts = match_counts.get((pv_id, pool_name), {"completed": 0, "failed": 0, "pending": 0})
            return PoolMembership(
                pool_name=pool_name,
                active=not pp.retired,
                completed=counts["completed"],
                failed=counts["failed"],
                pending=counts["pending"],
            )

        results = []
        for pv in policy_versions:
            season_pool_players = [pp for pp in pv.pool_players if pp.pool.season_id == season.id]
            if not season_pool_players:
                continue
            results.append(
                PolicySummary(
                    policy=PolicyVersionSummary.from_model(pv),
                    pools=[get_pool_membership(pv.id, pp) for pp in season_pool_players],
                    entered_at=min(pp.created_at for pp in season_pool_players).isoformat(),
                )
            )

        return sorted(results, key=lambda x: x.entered_at, reverse=True)

    @router.post("/seasons/{season_name}/policies/{policy_version_id}/retire")
    @exclude_from_public_docs
    @timed_http_handler
    async def retire_policy_from_season(
        season_name: str,
        policy_version_id: UUID,
        request: RetirePolicyRequest,
        _user: AuthContext = ADMIN_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> RetirePolicyResponse:
        name, season = await _resolve_season_or_404(session, season_name)
        commissioner = await build_commissioner(name, season_id=season.id)
        pools_retired = await commissioner.retire(policy_version_id, notes=request.notes)

        if not pools_retired:
            raise HTTPException(
                status_code=404,
                detail="No active pool memberships found for this policy in this season",
            )

        return RetirePolicyResponse(
            policy_version_id=policy_version_id,
            pools_retired=pools_retired,
        )

    def _match_response(
        m: Match,
        season_name: str,
        episode_id: str | None,
        error: str | None,
        error_type: str | None = None,
        *,
        episode: EpisodeResponse | None = None,
    ) -> MatchResponse:
        assignments = m.assignments or []
        agent_counts: dict[int, int] = {}
        for idx in assignments:
            agent_counts[idx] = agent_counts.get(idx, 0) + 1

        players = [
            MatchPlayerInfo(
                policy=PolicyVersionSummary.from_model(mp.pool_player.policy_version),
                num_agents=agent_counts.get(mp.policy_index, 0),
                score=mp.score,
            )
            for mp in sorted(m.players, key=lambda p: p.policy_index)
        ]

        ep_id: UUID | None = None
        if episode_id:
            ep_id = UUID(episode_id)

        return MatchResponse(
            id=m.id,
            season_name=season_name,
            pool_name=m.pool.name,
            status=m.status.value,
            assignments=assignments,
            players=players,
            error=error if m.status == MatchStatus.failed else None,
            error_type=error_type if m.status == MatchStatus.failed else None,
            episode_id=ep_id,
            job_id=m.job_id,
            episode=episode,
            created_at=m.created_at,
        )

    @router.get("/seasons/{season_name}/matches")
    @timed_http_handler
    async def get_matches(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        limit: int = 50,
        offset: int = 0,
        pool_names: list[str] | None = Query(default=None),
        policy_version_ids: list[UUID] | None = Query(default=None),
    ) -> list[MatchResponse]:
        name, season = await _resolve_season_or_404(session, season_name, user=user)
        query = (
            select(Match, JobRequest.episode_id, JobRequest.error, JobRequest.error_type)
            .outerjoin(Match.job)
            .join(Match.pool)
            .where(Pool.season_id == season.id)
        )

        if pool_names:
            query = query.where(col(Pool.name).in_(pool_names))

        if policy_version_ids:
            # Use OR logic: matches containing ANY of the specified policy versions
            subq = (
                select(MatchPlayer.match_id)
                .join(MatchPlayer.pool_player)
                .where(col(PoolPlayer.policy_version_id).in_(policy_version_ids))
            )
            query = query.where(col(Match.id).in_(subq))

        query = (
            query.order_by(col(Match.created_at).desc())
            .limit(limit)
            .offset(offset)
            .options(
                selectinload(Match.players).options(
                    selectinload(MatchPlayer.pool_player).options(
                        selectinload(PoolPlayer.policy_version).options(
                            selectinload(PolicyVersion.policy),
                            raiseload("*"),
                        ),
                        raiseload("*"),
                    ),
                    raiseload("*"),
                ),
                selectinload(Match.pool).raiseload("*"),
                raiseload("*"),
            )
        )

        rows = (await session.execute(query)).all()
        if not rows:
            return []

        return [_match_response(m, name, episode_id, error, error_type) for m, episode_id, error, error_type in rows]

    @router.get("/matches/{match_id}")
    @timed_http_handler
    async def get_match(
        match_id: UUID,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> MatchResponse:
        query = (
            select(Match)
            .where(Match.id == match_id)
            .options(
                selectinload(Match.players).options(
                    selectinload(MatchPlayer.pool_player).options(
                        selectinload(PoolPlayer.policy_version).options(
                            selectinload(PolicyVersion.policy),
                            raiseload("*"),
                        ),
                        raiseload("*"),
                    ),
                    raiseload("*"),
                ),
                selectinload(Match.pool).options(
                    selectinload(Pool.season).raiseload("*"),
                    raiseload("*"),
                ),
                selectinload(Match.job).options(
                    selectinload(JobRequest.policy_versions).options(
                        selectinload(JobPolicyVersion.policy_version).options(
                            selectinload(PolicyVersion.policy),
                            raiseload("*"),
                        ),
                        raiseload("*"),
                    ),
                    selectinload(JobRequest.episode_jobs).options(
                        selectinload(EpisodeJob.episode).options(
                            selectinload(Episode.tags),
                            raiseload("*"),
                        ),
                        raiseload("*"),
                    ),
                    raiseload("*"),
                ),
                raiseload("*"),
            )
        )
        m = (await session.execute(query)).scalar_one_or_none()
        if not m:
            raise HTTPException(status_code=404, detail="Match not found")

        job = m.job
        episode_id_str = job.episode_id if job else None
        error = job.error if job else None
        error_type = job.error_type if job else None
        season_name = m.pool.season.name if m.pool and m.pool.season else "unknown"
        season_obj = m.pool.season if m.pool else None
        if season_obj and not season_obj.public and not can_access_team_routes(user):
            raise HTTPException(status_code=404, detail="Match not found")

        episode_resp: EpisodeResponse | None = None
        if job and job.episode_jobs:
            episode = job.episode_jobs[0].episode
            if episode:
                assignments: list[int] = job.job.get("assignments", [])
                episode_resp = build_episode_response(episode, assignments, job.policy_versions)

        return _match_response(m, season_name, episode_id_str, error, error_type, episode=episode_resp)

    async def _load_match_and_verify_policy_ownership(
        session: AsyncSession,
        match_id: UUID,
        policy_version_id: UUID,
        user: AuthContext,
    ) -> tuple[Match, MatchPlayer]:
        """Load a match and verify the user owns the specified policy.

        Returns the match and the MatchPlayer for the specified policy.
        """
        match = (
            await session.execute(
                select(Match)
                .where(Match.id == match_id)
                .options(
                    selectinload(Match.players)
                    .selectinload(MatchPlayer.pool_player)
                    .selectinload(PoolPlayer.policy_version)
                    .selectinload(PolicyVersion.policy)
                    .raiseload("*"),
                    selectinload(Match.pool).selectinload(Pool.season).raiseload("*"),
                    raiseload("*"),
                )
            )
        ).scalar_one_or_none()
        if not match:
            raise HTTPException(status_code=404, detail="Match not found")
        season_obj = match.pool.season if match.pool else None
        if season_obj and not season_obj.public and not can_access_team_routes(user):
            raise HTTPException(status_code=404, detail="Match not found")
        if not match.job_id:
            raise HTTPException(status_code=404, detail="Match has no associated job")

        pv_player = next((mp for mp in match.players if mp.pool_player.policy_version_id == policy_version_id), None)
        if not pv_player:
            raise HTTPException(status_code=403, detail="Policy is not a participant in this match")
        if pv_player.pool_player.policy_version.policy.user_id != user.id:
            raise HTTPException(status_code=403, detail="You do not own this policy")

        return match, pv_player

    MATCH_ARTIFACT_TYPES = {
        "logs": (JobArtifact.LOGS.key, JobArtifact.LOGS.content_type),
        "error-info": (JobArtifact.ERROR_INFO.key, JobArtifact.ERROR_INFO.content_type),
    }

    @router.get("/matches/{match_id}/{policy_version_id}/artifacts/{artifact_type}")
    @timed_http_handler
    async def get_match_artifact(
        match_id: UUID,
        policy_version_id: UUID,
        artifact_type: str,
        user: AuthContext = USER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> Response:
        if artifact_type not in MATCH_ARTIFACT_TYPES:
            raise HTTPException(status_code=400, detail=f"Unknown artifact type: {artifact_type}")

        match, _ = await _load_match_and_verify_policy_ownership(session, match_id, policy_version_id, user)

        key_fn, media_type = MATCH_ARTIFACT_TYPES[artifact_type]
        content, content_type = await read_job_artifact(match.job_id, key_fn, media_type, artifact_label=artifact_type)
        return Response(content=content, media_type=content_type)

    @router.get("/matches/{match_id}/{policy_version_id}/policy-logs")
    @timed_http_handler
    async def list_match_policy_logs(
        match_id: UUID,
        policy_version_id: UUID,
        user: AuthContext = USER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[str]:
        """List policy log files for a specific policy in a match.

        Returns filenames for agents running the specified policy.
        """
        match, pv_player = await _load_match_and_verify_policy_ownership(session, match_id, policy_version_id, user)

        # Find agent indices that run this policy
        owned_agents = {
            agent_idx
            for agent_idx, policy_position in enumerate(match.assignments)
            if policy_position == pv_player.policy_index
        }

        cfg = get_dispatch_config()
        if not cfg.EVAL_S3_BUCKET:
            raise HTTPException(status_code=501, detail="Storage not configured")

        def _list_logs() -> list[str]:
            s3 = boto3.client("s3")
            prefix = job_policy_log_prefix(match.job_id)
            response = s3.list_objects_v2(Bucket=cfg.EVAL_S3_BUCKET, Prefix=prefix)
            return [
                obj["Key"].split("/")[-1]
                for obj in response.get("Contents", [])
                if _agent_idx_from_filename(obj["Key"].split("/")[-1]) in owned_agents
            ]

        return await asyncio.to_thread(_list_logs)

    @router.get("/matches/{match_id}/{policy_version_id}/policy-logs/{agent_idx}")
    @timed_http_handler
    async def get_match_policy_log(
        match_id: UUID,
        policy_version_id: UUID,
        agent_idx: int,
        user: AuthContext = USER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> Response:
        """Get the policy log for a specific agent in a match.

        The agent must be running the specified policy.
        """
        match, pv_player = await _load_match_and_verify_policy_ownership(session, match_id, policy_version_id, user)

        # Verify this agent runs the specified policy
        if agent_idx >= len(match.assignments) or match.assignments[agent_idx] != pv_player.policy_index:
            raise HTTPException(status_code=403, detail=f"Agent {agent_idx} does not run the specified policy")

        content, media_type = await read_job_artifact(
            match.job_id,
            key_fn=lambda jid: job_policy_log_key(jid, agent_idx),
            media_type="text/plain",
            artifact_label=f"policy log for agent {agent_idx}",
        )
        return Response(content=content, media_type=media_type)

    @router.post("/seasons/{season_name}/submissions")
    @timed_http_handler
    async def submit_policy(
        season_name: str,
        request: SubmitRequest,
        user: AuthContext = SUBMITTER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> SubmitResponse:
        policy_version = (
            await session.execute(
                select(PolicyVersion)
                .where(PolicyVersion.id == request.policy_version_id)
                .options(selectinload(PolicyVersion.policy))
            )
        ).scalar_one_or_none()
        if not policy_version:
            raise HTTPException(status_code=404, detail="Policy version not found")
        if not can_access_team_routes(user) and policy_version.policy.user_id != user.id:
            raise HTTPException(status_code=403, detail="You do not own this policy")

        _, version = parse_season_ref(season_name)
        if version is not None:
            raise HTTPException(status_code=400, detail="Submitting to a season version is not supported")
        _, season, commissioner = await _resolve_season_and_commissioner_or_404(session, season_name, user=user)

        if season.tournament_type == "team":
            entry_pool_row = (
                await session.execute(
                    select(Pool).where(Pool.season_id == season.id, Pool.name == commissioner.entry_pool)
                )
            ).scalar_one_or_none()
            if entry_pool_row is not None:
                removal = await replace_in_entry_pool(session, entry_pool_row, request.policy_version_id)
                if removal is not None:
                    await apply_membership_changes(session, {entry_pool_row.name or "": entry_pool_row}, [removal])
        else:
            existing = (
                await session.execute(
                    select(PoolPlayer)
                    .join(PoolPlayer.pool)
                    .where(Pool.season_id == season.id)
                    .where(PoolPlayer.policy_version_id == request.policy_version_id)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if existing:
                raise HTTPException(status_code=409, detail="Policy already submitted to this season")

        is_first_submission = await policy_queries.count_policy_submissions_for_user(user.id) == 0
        pool_names = await commissioner.submit(request.policy_version_id)
        if is_first_submission:
            if policy_version.policy.user_id == user.id:
                await announce_first_policy_submission(
                    user_id=user.id,
                    fallback_email=user.email,
                    policy_name=policy_version.policy.name,
                    policy_version=policy_version.version,
                    policy_version_id=policy_version.id,
                    season_name=season_name,
                )
        return SubmitResponse(pools=pool_names)

    @router.get("/policies/{policy_version_id}/memberships")
    @timed_http_handler
    async def get_policy_memberships(
        policy_version_id: UUID,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[MembershipHistoryEntry]:
        query = (
            select(MembershipChange)
            .join(MembershipChange.pool_player)
            .join(PoolPlayer.pool)
            .join(Pool.season)
            .where(PoolPlayer.policy_version_id == policy_version_id)
            .order_by(
                col(MembershipChange.created_at).desc(),
                col(MembershipChange.action).asc(),
            )
            .options(selectinload(MembershipChange.pool_player).selectinload(PoolPlayer.pool).selectinload(Pool.season))
        )
        query = query.where(col(Season.hidden).is_(False))
        if not can_access_team_routes(user):
            query = query.where(col(Season.public).is_(True))

        changes = (await session.execute(query)).scalars().all()

        return [
            MembershipHistoryEntry(
                season_name=c.pool_player.pool.season.name if c.pool_player.pool.season else "unknown",
                season_version=c.pool_player.pool.season.version if c.pool_player.pool.season else None,
                pool_name=c.pool_player.pool.name or "unknown",
                action=c.action.value,
                notes=c.notes,
                created_at=c.created_at.isoformat(),
            )
            for c in changes
        ]

    @router.get("/my-memberships")
    @timed_http_handler
    async def get_my_memberships(
        user: AuthContext = OWNER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> dict[str, list[str]]:
        """Get all season memberships for the authenticated user's policy versions.

        Returns a mapping of policy_version_id -> list of season names.
        """
        query = (
            select(PoolPlayer.policy_version_id, Season.name)
            .join(PoolPlayer.pool)
            .join(Pool.season)
            .join(PoolPlayer.policy_version)
            .join(PolicyVersion.policy)
            .where(Policy.user_id == user.id)
            .distinct()
        )
        query = query.where(col(Season.hidden).is_(False))
        if not can_access_team_routes(user):
            query = query.where(col(Season.public).is_(True))
        rows = (await session.execute(query)).all()

        result: dict[str, list[str]] = {}
        for pv_id, season_name in rows:
            pv_id_str = str(pv_id)
            if pv_id_str not in result:
                result[pv_id_str] = []
            result[pv_id_str].append(season_name)

        return result

    @router.get("/top-performing-policies-by-season")
    @timed_http_handler
    async def get_top_performing_policies_by_season(
        user: AuthContext = OWNER_AUTH,
        session: AsyncSession = Depends(get_session),
        policy_limit: int = Query(
            default=10,
            ge=1,
            le=100,
            description="Maximum number of policies to include per season",
        ),
    ) -> list[TopPerformingPoliciesBySeasonEntry]:
        membership_query = (
            select(  # pyright: ignore[reportCallIssue]
                col(PoolPlayer.policy_version_id),
                col(Season.name),
                col(Season.version),
                col(Season.id),
                col(Season.canonical),
            )
            .join(PoolPlayer.pool)
            .join(Pool.season)
            .join(PoolPlayer.policy_version)
            .join(PolicyVersion.policy)
            .where(Policy.user_id == user.id)
            .distinct()
        )
        membership_query = membership_query.where(col(Season.hidden).is_(False))
        if not can_access_team_routes(user):
            membership_query = membership_query.where(col(Season.public).is_(True))
        membership_rows = (await session.execute(membership_query)).all()

        if not membership_rows:
            return []

        selected_seasons: dict[str, tuple[int, UUID, bool]] = {}
        selected_policy_version_ids_by_season: dict[str, set[UUID]] = {}
        for policy_version_id, season_name, season_version, season_id, canonical in membership_rows:
            if season_name not in tournament_registry.SEASONS:
                continue
            current = selected_seasons.get(season_name)
            if current is None or season_version > current[0]:
                selected_seasons[season_name] = (season_version, season_id, canonical)
                selected_policy_version_ids_by_season[season_name] = {policy_version_id}
            elif season_version == current[0]:
                selected_policy_version_ids_by_season.setdefault(season_name, set()).add(policy_version_id)
        if not selected_seasons:
            return []

        selected_policy_version_ids = sorted(
            {pv_id for version_ids in selected_policy_version_ids_by_season.values() for pv_id in version_ids}
        )
        selected_season_ids = sorted({season_id for _, season_id, _ in selected_seasons.values()})
        seasons = (await session.execute(select(Season).where(col(Season.id).in_(selected_season_ids)))).scalars().all()
        seasons_by_id = {season.id: season for season in seasons}

        pools = (
            (await session.execute(select(Pool).where(col(Pool.season_id).in_(selected_season_ids)))).scalars().all()
        )
        pools_by_season_id: dict[UUID, dict[str, Pool]] = {}
        for pool in pools:
            if pool.season_id is None or pool.name is None:
                continue
            pools_by_season_id.setdefault(pool.season_id, {})[pool.name] = pool

        entered_rows = (
            await session.execute(
                select(  # pyright: ignore[reportCallIssue]
                    col(Pool.season_id),
                    col(PoolPlayer.policy_version_id),
                    col(PolicyVersion.policy_id),
                    col(Policy.name),
                    col(PolicyVersion.version),
                    func.min(col(PoolPlayer.created_at)).label("entered_at"),
                )
                .join(PoolPlayer.pool)
                .join(PoolPlayer.policy_version)
                .join(PolicyVersion.policy)
                .where(col(Pool.season_id).in_(selected_season_ids))
                .where(col(PoolPlayer.policy_version_id).in_(selected_policy_version_ids))
                .group_by(
                    Pool.season_id,
                    PoolPlayer.policy_version_id,
                    PolicyVersion.policy_id,
                    Policy.name,
                    PolicyVersion.version,
                )
            )
        ).all()

        entered_rows_by_season_id: dict[UUID, list[tuple[UUID, UUID, str | None, int | None, datetime]]] = {}
        for season_id, policy_version_id, policy_id, policy_name, policy_version, entered_at in entered_rows:
            if season_id is None or entered_at is None:
                continue
            entered_rows_by_season_id.setdefault(season_id, []).append(
                (policy_version_id, policy_id, policy_name, policy_version, entered_at)
            )

        freeplay_pool_ids: list[UUID] = []
        role_win_rate_pool_ids: set[UUID] = set()
        allowed_policy_version_ids_by_pool_id: dict[UUID, set[UUID]] = {}
        team_rank_rows_by_season_id: dict[UUID, dict[UUID, PolicyRankRow]] = {}
        season_display_names: dict[UUID, str] = {}
        freeplay_pool_id_by_season_id: dict[UUID, UUID] = {}

        for season_name, (season_version, season_id, _) in selected_seasons.items():
            season = seasons_by_id.get(season_id)
            if season is None:
                continue
            commissioner = await build_commissioner(season_name, season_id=season_id)
            if not _include_commissioner_in_user_summaries(commissioner):
                continue
            season_display_names[season_id] = commissioner.display_name
            season_pools = pools_by_season_id.get(season_id, {})
            allowed_policy_version_ids = selected_policy_version_ids_by_season.get(season_name, set())
            leaderboard_pool = season_pools.get(commissioner.leaderboard_pool)
            if leaderboard_pool is None or not allowed_policy_version_ids:
                continue

            if season.tournament_type == "team":
                referee = commissioner.get_referees(season_version).get(commissioner.leaderboard_pool)
                if not isinstance(referee, ScoreStageReferee):
                    continue
                source_pool = season_pools.get(referee.source_team_pool_name)
                if source_pool is None:
                    continue
                team_rank_rows_by_season_id[season_id] = await get_team_policy_placement_leaderboard_for_policy_ids(
                    session,
                    source_pool_id=source_pool.id,
                    output_pool_id=leaderboard_pool.id,
                    target_policy_version_ids=allowed_policy_version_ids,
                    top_k=referee.top_k,
                )
            else:
                referee = commissioner.get_referees(season_version).get(commissioner.leaderboard_pool)
                freeplay_pool_ids.append(leaderboard_pool.id)
                if isinstance(getattr(referee, "scorer", None), AmongThemRoleWinRateScorer):
                    role_win_rate_pool_ids.add(leaderboard_pool.id)
                freeplay_pool_id_by_season_id[season_id] = leaderboard_pool.id
                allowed_policy_version_ids_by_pool_id[leaderboard_pool.id] = allowed_policy_version_ids

        freeplay_rank_rows_by_pool_id = await get_freeplay_leaderboard_ranks_for_policy_ids(
            session,
            leaderboard_pool_ids=freeplay_pool_ids,
            target_policy_version_ids={
                policy_version_id
                for policy_version_ids in allowed_policy_version_ids_by_pool_id.values()
                for policy_version_id in policy_version_ids
            },
            role_win_rate_pool_ids=role_win_rate_pool_ids,
        )

        results: list[TopPerformingPoliciesBySeasonEntry] = []
        for season_name, (season_version, season_id, canonical) in selected_seasons.items():
            season = seasons_by_id.get(season_id)
            if season is None:
                continue

            if season_id not in season_display_names:
                continue
            season_ref = f"{season_name}:v{season_version}"
            allowed_policy_version_ids = selected_policy_version_ids_by_season.get(season_name, set())
            if not allowed_policy_version_ids:
                continue

            rank_rows: dict[UUID, PolicyRankRow] = {}
            if season.tournament_type == "team":
                rank_rows = team_rank_rows_by_season_id.get(season_id, {})
            else:
                leaderboard_pool_id = freeplay_pool_id_by_season_id.get(season_id)
                if leaderboard_pool_id is not None:
                    rank_rows = freeplay_rank_rows_by_pool_id.get(leaderboard_pool_id, {})

            policy_rows: list[tuple[TopPerformingSeasonPolicyRow, datetime]] = []
            for policy_version_id, policy_id, policy_name, policy_version, entered_at in entered_rows_by_season_id.get(
                season_id, []
            ):
                if policy_version_id not in allowed_policy_version_ids:
                    continue
                rank_row = rank_rows.get(policy_version_id)
                policy_rows.append(
                    (
                        TopPerformingSeasonPolicyRow(
                            policy_id=policy_id,
                            policy_version_id=policy_version_id,
                            policy_name=policy_name,
                            policy_version=policy_version,
                            entered_at=entered_at.isoformat(),
                            rank=rank_row.rank if rank_row is not None else None,
                            score=rank_row.score if rank_row is not None else None,
                        ),
                        entered_at,
                    )
                )

            policy_rows.sort(
                key=lambda item: (
                    item[0].rank is None,
                    item[0].rank if item[0].rank is not None else 0,
                    -item[1].timestamp(),
                )
            )
            best_rank = next((row.rank for row, _ in policy_rows if row.rank is not None), None)
            latest_submission = max((entered_at for _, entered_at in policy_rows), default=None)
            results.append(
                TopPerformingPoliciesBySeasonEntry(
                    season_name=season_name,
                    season_ref=season_ref,
                    season_display_name=season_display_names.get(season_id, season_name),
                    season_version=season_version,
                    canonical=canonical,
                    best_rank=best_rank,
                    latest_submission=latest_submission.isoformat() if latest_submission is not None else None,
                    total_policy_count=len(policy_rows),
                    policies=[row for row, _ in policy_rows[:policy_limit]],
                )
            )

        results.sort(
            key=lambda season: (
                season.best_rank is None,
                season.best_rank if season.best_rank is not None else 0,
                -(datetime.fromisoformat(season.latest_submission).timestamp()) if season.latest_submission else 0,
                season.season_display_name.lower(),
            )
        )
        return results

    @router.get("/my-home-summary")
    @timed_http_handler
    async def get_my_home_summary(
        user: AuthContext = OWNER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> MyHomeSummary:
        latest_uploaded_policy_row = (
            await session.execute(
                select(PolicyVersion)
                .join(PolicyVersion.policy)
                .where(Policy.user_id == user.id)
                .options(selectinload(PolicyVersion.policy))
                .order_by(col(PolicyVersion.created_at).desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        owned_policy_count = int(
            (
                await session.execute(select(func.count(func.distinct(Policy.id))).where(Policy.user_id == user.id))
            ).scalar_one()
            or 0
        )
        latest_uploaded_policy = (
            LatestUploadedPolicySummary(
                policy_id=latest_uploaded_policy_row.policy_id,
                policy_version_id=latest_uploaded_policy_row.id,
                policy_name=latest_uploaded_policy_row.policy.name,
                policy_version=latest_uploaded_policy_row.version,
                created_at=latest_uploaded_policy_row.created_at.isoformat(),
            )
            if latest_uploaded_policy_row is not None
            else None
        )
        current_season = (
            await session.execute(
                select(Season)
                .where(Season.name == DEFAULT_FREEPLAY_SEASON)
                .where(col(Season.canonical).is_(True))
                .where(col(Season.hidden).is_(False))
                .where(col(Season.public).is_(True))
            )
        ).scalar_one_or_none()
        if current_season is None:
            current_season = (
                await session.execute(
                    select(Season)
                    .where(col(Season.canonical).is_(True))
                    .where(col(Season.hidden).is_(False))
                    .where(col(Season.public).is_(True))
                    .order_by(col(Season.created_at).desc(), col(Season.name).asc())
                    .limit(1)
                )
            ).scalar_one_or_none()

        recent_current_season_entries: list[HomeRecentSeasonEntrySummary] = []
        if current_season is not None:
            recent_current_entry_rows = (
                await session.execute(
                    select(  # pyright: ignore[reportCallIssue]
                        col(PolicyVersion.policy_id),
                        col(PolicyVersion.id),
                        col(Policy.name),
                        col(PolicyVersion.version),
                        func.min(col(PoolPlayer.created_at)).label("entered_at"),
                    )
                    .select_from(PolicyVersion)
                    .join(PolicyVersion.policy)
                    .join(PolicyVersion.pool_players)
                    .join(PoolPlayer.pool)
                    .where(Pool.season_id == current_season.id)
                    .group_by(
                        PolicyVersion.policy_id,
                        PolicyVersion.id,
                        Policy.name,
                        PolicyVersion.version,
                    )
                    .order_by(func.min(col(PoolPlayer.created_at)).desc())
                    .limit(3)
                )
            ).all()
            recent_current_season_entries = [
                HomeRecentSeasonEntrySummary(
                    policy_id=policy_id,
                    policy_version_id=policy_version_id,
                    policy_name=policy_name,
                    policy_version=policy_version,
                    entered_at=entered_at.isoformat(),
                )
                for policy_id, policy_version_id, policy_name, policy_version, entered_at in recent_current_entry_rows
                if entered_at is not None
            ]

        membership_query = (
            select(  # pyright: ignore[reportCallIssue]
                col(PoolPlayer.policy_version_id),
                col(Season.name),
                col(Season.version),
                col(Season.id),
                col(Season.canonical),
            )
            .join(PoolPlayer.pool)
            .join(Pool.season)
            .join(PoolPlayer.policy_version)
            .join(PolicyVersion.policy)
            .where(Policy.user_id == user.id)
            .distinct()
        )
        membership_query = membership_query.where(col(Season.hidden).is_(False))
        if not can_access_team_routes(user):
            membership_query = membership_query.where(col(Season.public).is_(True))
        membership_rows = (await session.execute(membership_query)).all()

        if not membership_rows:
            return MyHomeSummary(
                owned_policy_count=owned_policy_count,
                has_submission=False,
                best_policy=None,
                latest_uploaded_policy=latest_uploaded_policy,
                current_season_name=current_season.name if current_season is not None else None,
                recent_current_season_entries=recent_current_season_entries,
            )

        selected_seasons: dict[str, tuple[int, UUID, bool]] = {}
        selected_policy_version_ids_by_season: dict[str, set[UUID]] = {}
        for policy_version_id, season_name, season_version, season_id, canonical in membership_rows:
            if season_name not in tournament_registry.SEASONS:
                continue
            current = selected_seasons.get(season_name)
            if current is None or season_version > current[0]:
                selected_seasons[season_name] = (season_version, season_id, canonical)
                selected_policy_version_ids_by_season[season_name] = {policy_version_id}
            elif season_version == current[0]:
                selected_policy_version_ids_by_season.setdefault(season_name, set()).add(policy_version_id)
        if not selected_seasons:
            return MyHomeSummary(
                owned_policy_count=owned_policy_count,
                has_submission=False,
                best_policy=None,
                latest_uploaded_policy=latest_uploaded_policy,
                current_season_name=current_season.name if current_season is not None else None,
                recent_current_season_entries=recent_current_season_entries,
            )

        selected_policy_version_ids = sorted(
            {pv_id for version_ids in selected_policy_version_ids_by_season.values() for pv_id in version_ids}
        )
        selected_season_ids = sorted({season_id for _, season_id, _ in selected_seasons.values()})
        seasons = (await session.execute(select(Season).where(col(Season.id).in_(selected_season_ids)))).scalars().all()
        seasons_by_id = {season.id: season for season in seasons}

        version_rows = (
            (
                await session.execute(
                    select(PolicyVersion)
                    .join(PolicyVersion.policy)
                    .where(col(PolicyVersion.id).in_(selected_policy_version_ids))
                    .options(selectinload(PolicyVersion.policy))
                )
            )
            .scalars()
            .all()
        )
        versions_by_id = {pv.id: pv for pv in version_rows}

        pools = (
            (await session.execute(select(Pool).where(col(Pool.season_id).in_(selected_season_ids)))).scalars().all()
        )
        pools_by_season_id: dict[UUID, dict[str, Pool]] = {}
        for pool in pools:
            if pool.season_id is None or pool.name is None:
                continue
            pools_by_season_id.setdefault(pool.season_id, {})[pool.name] = pool

        freeplay_pool_ids: list[UUID] = []
        role_win_rate_pool_ids: set[UUID] = set()
        allowed_policy_version_ids_by_pool_id: dict[UUID, set[UUID]] = {}
        team_rank_rows_by_season_id: dict[UUID, dict[UUID, PolicyRankRow]] = {}
        season_display_names: dict[UUID, str] = {}
        freeplay_pool_id_by_season_id: dict[UUID, UUID] = {}

        for season_name, (season_version, season_id, _) in selected_seasons.items():
            season = seasons_by_id.get(season_id)
            if season is None:
                continue
            commissioner = await build_commissioner(season_name, season_id=season_id)
            if not _include_commissioner_in_user_summaries(commissioner):
                continue
            season_display_names[season_id] = commissioner.display_name
            season_pools = pools_by_season_id.get(season_id, {})
            allowed_policy_version_ids = selected_policy_version_ids_by_season.get(season_name, set())
            leaderboard_pool = season_pools.get(commissioner.leaderboard_pool)
            if leaderboard_pool is None or not allowed_policy_version_ids:
                continue

            if season.tournament_type == "team":
                referee = commissioner.get_referees(season_version).get(commissioner.leaderboard_pool)
                if not isinstance(referee, ScoreStageReferee):
                    continue
                source_pool = season_pools.get(referee.source_team_pool_name)
                if source_pool is None:
                    continue
                team_rank_rows_by_season_id[season_id] = await get_team_policy_placement_leaderboard_for_policy_ids(
                    session,
                    source_pool_id=source_pool.id,
                    output_pool_id=leaderboard_pool.id,
                    target_policy_version_ids=allowed_policy_version_ids,
                    top_k=referee.top_k,
                )
            else:
                referee = commissioner.get_referees(season_version).get(commissioner.leaderboard_pool)
                freeplay_pool_ids.append(leaderboard_pool.id)
                if isinstance(getattr(referee, "scorer", None), AmongThemRoleWinRateScorer):
                    role_win_rate_pool_ids.add(leaderboard_pool.id)
                freeplay_pool_id_by_season_id[season_id] = leaderboard_pool.id
                allowed_policy_version_ids_by_pool_id[leaderboard_pool.id] = allowed_policy_version_ids

        freeplay_rank_rows_by_pool_id = await get_freeplay_leaderboard_ranks_for_policy_ids(
            session,
            leaderboard_pool_ids=freeplay_pool_ids,
            target_policy_version_ids={
                policy_version_id
                for policy_version_ids in allowed_policy_version_ids_by_pool_id.values()
                for policy_version_id in policy_version_ids
            },
            role_win_rate_pool_ids=role_win_rate_pool_ids,
        )

        best_by_policy_id: dict[UUID, HomeRankedPolicySummary] = {}
        for season_name, (season_version, season_id, canonical) in selected_seasons.items():
            season = seasons_by_id.get(season_id)
            if season is None:
                continue
            if season_id not in season_display_names:
                continue

            allowed_policy_version_ids = selected_policy_version_ids_by_season.get(season_name, set())
            if not allowed_policy_version_ids:
                continue

            season_ref = f"{season_name}:v{season_version}"
            if season.tournament_type == "team":
                rank_rows = team_rank_rows_by_season_id.get(season_id, {})
            else:
                leaderboard_pool_id = freeplay_pool_id_by_season_id.get(season_id)
                rank_rows = (
                    freeplay_rank_rows_by_pool_id.get(leaderboard_pool_id, {})
                    if leaderboard_pool_id is not None
                    else {}
                )

            for policy_version_id in allowed_policy_version_ids:
                rank_row = rank_rows.get(policy_version_id)
                if rank_row is None:
                    continue
                policy_version = versions_by_id.get(policy_version_id)
                if policy_version is None:
                    continue
                candidate = HomeRankedPolicySummary(
                    policy_id=policy_version.policy_id,
                    policy_version_id=policy_version.id,
                    policy_name=policy_version.policy.name,
                    policy_version=policy_version.version,
                    rank=rank_row.rank,
                    score=rank_row.score,
                    season_name=season_name,
                    season_ref=season_ref,
                    season_version=season_version,
                    season_display_name=season_display_names.get(season_id, season_name),
                    canonical=canonical,
                )
                existing = best_by_policy_id.get(policy_version.policy_id)
                if existing is None or _compare_home_ranked_policies(candidate, existing) < 0:
                    best_by_policy_id[policy_version.policy_id] = candidate

        ranked_policies = sorted(best_by_policy_id.values(), key=lambda row: (row.rank, -row.score))
        return MyHomeSummary(
            owned_policy_count=owned_policy_count,
            has_submission=True,
            best_policy=ranked_policies[0] if ranked_policies else None,
            latest_uploaded_policy=latest_uploaded_policy,
            current_season_name=current_season.name if current_season is not None else None,
            recent_current_season_entries=recent_current_season_entries,
        )

    @router.get("/my-vor-time-series")
    @timed_http_handler
    async def get_my_vor_time_series(
        season_name: str | None = Query(default=None, description="Season to fetch time-series for"),
        limit: int = Query(default=2000, ge=1, le=10000, description="Max points per lineage"),
        user: AuthContext = OWNER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> VoRTimeSeriesResponse:
        """Return lightweight time-series data for the VoR growth chart."""
        policy_ids = (await session.execute(select(Policy.id).where(Policy.user_id == user.id))).scalars().all()
        if not policy_ids:
            return VoRTimeSeriesResponse(points=[], downsampled=False)

        version_rows = (
            await session.execute(
                select(PolicyVersion.id, PolicyVersion.version, Policy.name)
                .join(PolicyVersion.policy)
                .where(col(PolicyVersion.policy_id).in_(policy_ids))
            )
        ).all()
        version_ids = [row[0] for row in version_rows]
        version_info = {row[0]: (row[2], row[1]) for row in version_rows}  # id -> (name, version)

        if not version_ids:
            return VoRTimeSeriesResponse(points=[], downsampled=False)

        pool_player_rows = (
            await session.execute(
                select(PoolPlayer.id, PoolPlayer.policy_version_id)
                .join(PoolPlayer.pool)
                .join(Pool.season)
                .where(col(PoolPlayer.policy_version_id).in_(version_ids))
                .where(col(Season.name) == season_name if season_name else col(Season.canonical).is_(True))
                .where(col(Season.hidden).is_(False))
            )
        ).all()
        pp_to_version = {row[0]: row[1] for row in pool_player_rows}
        pp_ids = list(pp_to_version.keys())

        if not pp_ids:
            return VoRTimeSeriesResponse(points=[], downsampled=False)

        # Build reverse lookup: pp_id -> (policy_name, version)
        pp_info: dict[UUID, tuple[str, int]] = {}
        for pp_id, version_id in pp_to_version.items():
            info = version_info.get(version_id)
            if info is None:
                continue
            name, version = info
            if name is None:
                continue
            pp_info[pp_id] = (name, version)

        # Single aggregated query: bucket by (policy_name, hour) using date_trunc.
        # For 1600 policies over 60 days = ~96K hourly buckets worst-case, but most
        # lineages are sparse so real output is much smaller.
        # We use the index on (pool_player_id, score) WHERE score IS NOT NULL.
        time_bucket = func.date_trunc("hour", Match.created_at).label("time_bucket")
        rows = (
            await session.execute(
                select(  # pyright: ignore[reportCallIssue]
                    time_bucket,
                    MatchPlayer.pool_player_id,
                    func.avg(MatchPlayer.score).label("avg_score"),
                    func.max(MatchPlayer.score).label("max_score"),
                    func.count().label("n"),
                )
                .join(Match, MatchPlayer.match_id == Match.id)
                .where(col(MatchPlayer.pool_player_id).in_(pp_ids))
                .where(Match.status == MatchStatus.completed)
                .where(col(MatchPlayer.score).is_not(None))
                .group_by(time_bucket, MatchPlayer.pool_player_id)
                .order_by(time_bucket)
            )
        ).all()

        # Aggregate buckets by lineage: combine all pp_ids for same policy into one point per hour
        lineage_buckets: dict[str, dict[datetime, tuple[float, int, int]]] = {}
        for bucket_time, pp_id, avg_score, _max_score, n in rows:
            info = pp_info.get(pp_id)
            if info is None:
                continue
            name, version = info
            buckets = lineage_buckets.setdefault(name, {})
            if bucket_time in buckets:
                existing_score, existing_n, existing_version = buckets[bucket_time]
                total_n = existing_n + n
                combined_score = (existing_score * existing_n + avg_score * n) / total_n
                buckets[bucket_time] = (combined_score, total_n, max(existing_version, version))
            else:
                buckets[bucket_time] = (avg_score, n, version)

        points: list[VoRTimeSeriesPoint] = []
        downsampled = False
        for name, buckets in lineage_buckets.items():
            bucket_count = len(buckets)
            if bucket_count > limit:
                downsampled = True
                sorted_times = sorted(buckets.keys(), reverse=True)[:limit]
                sorted_times.reverse()
            else:
                sorted_times = sorted(buckets.keys())
            for t in sorted_times:
                score, _n, version = buckets[t]
                points.append(
                    VoRTimeSeriesPoint(
                        timestamp=t.isoformat(),
                        policy_name=name,
                        policy_version=version,
                        score=score,
                    )
                )

        return VoRTimeSeriesResponse(points=points, downsampled=downsampled)

    @router.get("/my-lineage-stats")
    @timed_http_handler
    async def get_my_lineage_stats(
        season_name: str | None = Query(default=None, description="Season to scope stats to"),
        user: AuthContext = OWNER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> LineageStatsResponse:
        """Return per-policy-lineage aggregated stats for the dashboard."""
        policy_rows = (await session.execute(select(Policy.id, Policy.name).where(Policy.user_id == user.id))).all()
        if not policy_rows:
            return LineageStatsResponse(lineages=[])

        policy_ids = [row[0] for row in policy_rows]
        policy_names = {row[0]: row[1] for row in policy_rows}

        version_rows = (
            await session.execute(
                select(PolicyVersion.id, PolicyVersion.policy_id, PolicyVersion.version).where(
                    col(PolicyVersion.policy_id).in_(policy_ids)
                )
            )
        ).all()
        version_by_id: dict[UUID, tuple[UUID, int]] = {}  # version_id -> (policy_id, version_num)
        latest_by_policy: dict[UUID, int] = {}  # policy_id -> max version
        for vid, pid, vnum in version_rows:
            version_by_id[vid] = (pid, vnum)
            if pid not in latest_by_policy or vnum > latest_by_policy[pid]:
                latest_by_policy[pid] = vnum

        all_version_ids = [row[0] for row in version_rows]
        if not all_version_ids:
            return LineageStatsResponse(lineages=[])

        season_filter = col(Season.name) == season_name if season_name else col(Season.canonical).is_(True)
        pp_rows = (
            await session.execute(
                select(PoolPlayer.id, PoolPlayer.policy_version_id)
                .join(PoolPlayer.pool)
                .join(Pool.season)
                .where(col(PoolPlayer.policy_version_id).in_(all_version_ids))
                .where(season_filter)
                .where(col(Season.hidden).is_(False))
            )
        ).all()
        pp_to_version = {row[0]: row[1] for row in pp_rows}
        pp_ids = list(pp_to_version.keys())

        if not pp_ids:
            lineages = [
                LineageStat(
                    policy_name=policy_names[pid] or "",
                    best_version=latest_by_policy.get(pid, 1),
                    best_score=0.0,
                    latest_version=latest_by_policy.get(pid, 1),
                    total_matches=0,
                    is_active=False,
                )
                for pid in policy_ids
                if policy_names.get(pid)
            ]
            return LineageStatsResponse(lineages=lineages)

        one_hour_ago = datetime.now(UTC) - timedelta(hours=1)
        stats_rows = (
            await session.execute(
                select(  # pyright: ignore[reportCallIssue]
                    MatchPlayer.pool_player_id,
                    func.count().filter(Match.status == MatchStatus.completed).label("completed"),
                    func.avg(MatchPlayer.score)
                    .filter(
                        Match.status == MatchStatus.completed,
                        col(MatchPlayer.score).is_not(None),
                    )
                    .label("avg_score"),
                    func.max(MatchPlayer.score)
                    .filter(
                        Match.status == MatchStatus.completed,
                        col(MatchPlayer.score).is_not(None),
                    )
                    .label("max_score"),
                    func.max(Match.created_at).label("last_match_at"),
                )
                .join(Match, MatchPlayer.match_id == Match.id)
                .where(col(MatchPlayer.pool_player_id).in_(pp_ids))
                .group_by(MatchPlayer.pool_player_id)
            )
        ).all()

        # Aggregate per policy lineage
        lineage_data: dict[UUID, dict] = {}  # policy_id -> stats
        for pp_id, completed, _avg_score, max_score, last_match_at in stats_rows:
            version_id = pp_to_version.get(pp_id)
            if version_id is None:
                continue
            policy_id, version_num = version_by_id.get(version_id, (None, None))
            if policy_id is None:
                continue
            data = lineage_data.setdefault(
                policy_id,
                {
                    "best_version": version_num,
                    "best_score": float(max_score or 0),
                    "total_matches": 0,
                    "is_active": False,
                },
            )
            data["total_matches"] += int(completed or 0)
            if max_score is not None and float(max_score) > data["best_score"]:
                data["best_score"] = float(max_score)
                data["best_version"] = version_num
            if last_match_at is not None and last_match_at >= one_hour_ago:
                data["is_active"] = True

        lineages = []
        for pid in policy_ids:
            name = policy_names.get(pid)
            if not name:
                continue
            data = lineage_data.get(pid, {})
            lineages.append(
                LineageStat(
                    policy_name=name,
                    best_version=data.get("best_version", latest_by_policy.get(pid, 1)),
                    best_score=data.get("best_score", 0.0),
                    latest_version=latest_by_policy.get(pid, 1),
                    total_matches=data.get("total_matches", 0),
                    is_active=data.get("is_active", False),
                )
            )

        return LineageStatsResponse(lineages=lineages)

    @router.get("/seasons/{season_name}/progress")
    @timed_http_handler
    async def get_progress(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> TeamTournamentProgress:
        _, _, commissioner = await _resolve_team_commissioner_or_400(
            session,
            season_name,
            user=user,
            detail="Progress not available for this season type",
        )
        return await commissioner.get_progress()

    @router.post("/seasons/{season_name}/start")
    @timed_http_handler
    async def start_season(
        season_name: str,
        _user: AuthContext = TEAM_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> TeamTournamentProgress:
        _, season, commissioner = await _resolve_team_commissioner_or_400(
            session,
            season_name,
            user=_user,
            detail="Only team seasons can be started",
        )
        if season.started_at is not None:
            raise HTTPException(status_code=409, detail="Season already started")

        season.started_at = datetime.now(UTC)
        session.add(season)
        await session.commit()
        return await commissioner.get_progress()

    @router.get("/seasons/{season_name}/teams")
    @timed_http_handler
    async def get_teams(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        limit: int = 50,
        offset: int = 0,
        pool_name: str | None = Query(default=None),
        eliminated: bool | None = Query(default=None),
        policy_version_id: UUID | None = Query(default=None),
    ) -> list[TeamSummary]:
        _, season = await _resolve_season_or_404(session, season_name, user=user)
        return await _build_team_summaries(
            session,
            season_id=season.id,
            limit=limit,
            offset=offset,
            pool_name=pool_name,
            eliminated=eliminated,
            policy_version_id=policy_version_id,
        )

    @router.get("/seasons/{season_name}/stages")
    @timed_http_handler
    async def get_stages(
        season_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[StageStats]:
        _, season = await _resolve_season_or_404(session, season_name, user=user)
        pools = (
            (await session.execute(select(Pool).where(Pool.season_id == season.id).order_by(Pool.created_at)))
            .scalars()
            .all()
        )
        counts = await load_stage_stats_counts(
            session,
            {pool.id for pool in pools},
            include_retired_policies=True,
        )

        results: list[StageStats] = []
        for pool in pools:
            if not pool.name:
                continue
            results.append(build_stage_stats_row(pool.name, pool, counts))

        return results

    @router.get("/seasons/{season_name}/leaderboard/{leaderboard_type}/{pool_name}")
    @timed_http_handler
    async def get_stage_leaderboard_by_type(
        season_name: str,
        leaderboard_type: Literal["policy", "team", "score-policies"],
        pool_name: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[LeaderboardEntry] | list[TeamSummary] | list[ScorePoliciesLeaderboardEntry]:
        if leaderboard_type == "policy":
            _, _, commissioner = await _resolve_season_and_commissioner_or_404(
                session,
                season_name,
                user=user,
            )
            return await _build_policy_leaderboard(session, commissioner, pool_name=pool_name)

        if leaderboard_type == "team":
            _, season = await _resolve_season_or_404(session, season_name, user=user)
            return await _build_team_summaries(
                session,
                season_id=season.id,
                pool_name=pool_name,
            )

        _, _, commissioner = await _resolve_team_commissioner_or_400(
            session,
            season_name,
            user=user,
            detail="Score-policies leaderboard is only available for team seasons",
        )
        if pool_name != commissioner.leaderboard_pool:
            raise HTTPException(
                status_code=400,
                detail=f"Score-policies leaderboard must use pool '{commissioner.leaderboard_pool}'",
            )
        return await _build_score_policies_leaderboard(session, commissioner)

    # ── Lineage overview endpoints ─────────────────────────────────────────

    class PolicyRanking(BaseModel):
        season_name: str = Field(description="Season this ranking is from")
        pool_name: str = Field(description="Pool within the season")
        rank: int = Field(description="1-indexed position on the leaderboard")
        score: float = Field(description="Leaderboard score")
        match_count: int = Field(description="Number of matches played in this pool")

    async def _get_rankings_for_policy_version(
        session: AsyncSession,
        policy_version_id: UUID,
        *,
        is_softmax: bool,
    ) -> list[PolicyRanking]:
        """Compute rankings for a policy version across all seasons it participates in."""
        memberships = (
            await session.execute(
                select(
                    Pool.name,
                    col(Season.name).label("season_name"),  # type: ignore[arg-type]
                    col(Season.id).label("season_id"),  # type: ignore[arg-type]
                    col(Season.version).label("season_version"),  # type: ignore[arg-type]
                )
                .select_from(PoolPlayer)
                .join(PoolPlayer.pool)
                .join(Pool.season)
                .where(PoolPlayer.policy_version_id == policy_version_id)
                .where(col(Season.canonical).is_(True))
                .where(col(Season.disabled_at).is_(None))
                .where(col(Season.public).is_(True) if not is_softmax else True)
            )
        ).all()

        # Group by season, collecting all pool names the policy participates in.
        season_pools: dict[str, tuple[UUID, int, set[str]]] = {}
        for pool_name, season_name, season_id, season_version in memberships:
            if season_name not in tournament_registry.SEASONS:
                continue
            entry = season_pools.get(season_name)
            if entry is None:
                season_pools[season_name] = (season_id, season_version, {pool_name or "default"})
            else:
                entry[2].add(pool_name or "default")

        # Resolve leaderboard pools for each season.
        leaderboard_pool_ids: list[UUID] = []
        role_win_rate_pool_ids: set[UUID] = set()
        pool_info: dict[UUID, tuple[str, str]] = {}  # leaderboard_pool_id -> (season_name, pool_name)
        for season_name, (season_id, season_version, _member_pool_names) in season_pools.items():
            commissioner = await build_commissioner(season_name, season_id=season_id)
            if not _include_commissioner_in_user_summaries(commissioner):
                continue
            lb_pool = (
                await session.execute(
                    select(Pool).where(Pool.season_id == season_id).where(Pool.name == commissioner.leaderboard_pool)
                )
            ).scalar_one_or_none()
            if lb_pool is None:
                continue
            leaderboard_pool_ids.append(lb_pool.id)
            referee = commissioner.get_referees(season_version).get(commissioner.leaderboard_pool)
            if isinstance(getattr(referee, "scorer", None), AmongThemRoleWinRateScorer):
                role_win_rate_pool_ids.add(lb_pool.id)
            # Use the leaderboard pool name for display.
            pool_info[lb_pool.id] = (season_name, commissioner.leaderboard_pool)

        rank_rows_by_pool = await get_freeplay_leaderboard_ranks_for_policy_ids(
            session,
            leaderboard_pool_ids=leaderboard_pool_ids,
            target_policy_version_ids={policy_version_id},
            role_win_rate_pool_ids=role_win_rate_pool_ids,
        )

        rankings: list[PolicyRanking] = []
        for pool_id, (season_name, pool_name) in pool_info.items():
            rank_row = rank_rows_by_pool.get(pool_id, {}).get(policy_version_id)
            if rank_row is None:
                continue
            rankings.append(
                PolicyRanking(
                    season_name=season_name,
                    pool_name=pool_name,
                    rank=rank_row.rank,
                    score=rank_row.score,
                    match_count=rank_row.match_count,
                )
            )
        return rankings

    @router.get("/policies/{policy_version_id}/rankings")
    @timed_http_handler
    async def get_policy_rankings(
        policy_version_id: UUID,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> list[PolicyRanking]:
        """Get leaderboard rankings for a policy version across all seasons it participates in."""
        is_softmax = can_access_team_routes(user)
        return await _get_rankings_for_policy_version(session, policy_version_id, is_softmax=is_softmax)

    @router.get("/policies/{policy_version_id}/cross-season-matches")
    @timed_http_handler
    async def get_cross_season_matches(
        policy_version_id: UUID,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        limit: int = Query(default=50, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> list[MatchResponse]:
        """Get matches for a policy version across all seasons."""
        is_softmax = can_access_team_routes(user)

        subq = (
            select(MatchPlayer.match_id)
            .join(MatchPlayer.pool_player)
            .where(PoolPlayer.policy_version_id == policy_version_id)
        )

        query = (
            select(Match, JobRequest.episode_id, JobRequest.error, JobRequest.error_type)
            .outerjoin(Match.job)
            .join(Match.pool)
            .join(Pool.season)
            .where(col(Match.id).in_(subq))
            .where(col(Season.canonical).is_(True))
        )
        if not is_softmax:
            query = query.where(col(Season.public).is_(True))

        query = (
            query.order_by(col(Match.created_at).desc())
            .limit(limit)
            .offset(offset)
            .options(
                selectinload(Match.players).options(
                    selectinload(MatchPlayer.pool_player).options(
                        selectinload(PoolPlayer.policy_version).options(
                            selectinload(PolicyVersion.policy),
                            raiseload("*"),
                        ),
                        raiseload("*"),
                    ),
                    raiseload("*"),
                ),
                selectinload(Match.pool).options(
                    selectinload(Pool.season).raiseload("*"),
                    raiseload("*"),
                ),
                raiseload("*"),
            )
        )

        rows = (await session.execute(query)).all()
        return [
            _match_response(m, m.pool.season.name, episode_id, error, error_type)
            for m, episode_id, error, error_type in rows
        ]

    class PolicyVersionScore(BaseModel):
        version: int
        policy_version_id: UUID
        season_name: str
        pool_name: str
        score: float
        score_stddev: float | None
        match_count: int

    @router.get("/lineages/{policy_id}/version-scores")
    @timed_http_handler
    async def get_policy_version_scores(
        policy_id: UUID,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
        limit: int = Query(default=100, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> list[PolicyVersionScore]:
        """Get average match scores for each version of a policy, grouped by season."""
        is_softmax = can_access_team_routes(user)
        season_filter = col(Season.public).is_(True) if not is_softmax else True

        rows = (
            await session.execute(
                select(
                    PolicyVersion.version,
                    col(PolicyVersion.id).label("pv_id"),  # type: ignore[arg-type]
                    col(Season.name).label("season_name"),  # type: ignore[arg-type]
                    col(Pool.name).label("pool_name"),  # type: ignore[arg-type]
                    func.avg(MatchPlayer.score).label("avg_score"),
                    func.stddev(MatchPlayer.score).label("stddev_score"),
                    func.count(MatchPlayer.id).label("match_count"),
                )
                .select_from(MatchPlayer)
                .join(MatchPlayer.pool_player)
                .join(PoolPlayer.policy_version)
                .join(PolicyVersion.policy)
                .join(PoolPlayer.pool)
                .join(Pool.season)
                .join(MatchPlayer.match)
                .where(Policy.id == policy_id)
                .where(Match.status == MatchStatus.completed)
                .where(col(MatchPlayer.score).is_not(None))
                .where(col(Season.canonical).is_(True))
                .where(col(Season.disabled_at).is_(None))
                .where(season_filter)
                .group_by(PolicyVersion.version, PolicyVersion.id, Season.name, Pool.name)
                .order_by(PolicyVersion.version)
                .limit(limit)
                .offset(offset)
            )
        ).all()

        return [
            PolicyVersionScore(
                version=row.version,
                policy_version_id=row.pv_id,
                season_name=row.season_name,
                pool_name=row.pool_name or "default",
                score=float(row.avg_score),
                score_stddev=float(row.stddev_score) if row.stddev_score is not None else None,
                match_count=row.match_count,
            )
            for row in rows
        ]

    @router.get("/lineages/{policy_id}/version-memberships")
    @timed_http_handler
    async def get_lineage_version_memberships(
        policy_id: UUID,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> dict[str, list[str]]:
        """Get season memberships for all versions of a policy.

        Returns a mapping of policy_version_id -> list of season names.
        """
        is_softmax = can_access_team_routes(user)
        query = (
            select(
                col(PoolPlayer.policy_version_id),
                col(Season.name).label("season_name"),  # type: ignore[arg-type]
            )
            .join(PoolPlayer.pool)
            .join(Pool.season)
            .join(PoolPlayer.policy_version)
            .join(PolicyVersion.policy)
            .where(Policy.id == policy_id)
            .where(col(Season.canonical).is_(True))
            .where(col(Season.disabled_at).is_(None))
            .distinct()
        )
        if not is_softmax:
            query = query.where(col(Season.public).is_(True))

        rows = (await session.execute(query)).all()
        result: dict[str, list[str]] = {}
        for pv_id, season_name in rows:
            result.setdefault(str(pv_id), []).append(season_name)
        return result

    # ── User dashboard endpoints ───────────────────────────────────────────

    class MyPolicySeason(BaseModel):
        season_name: str
        pool_name: str
        rank: int | None = Field(default=None, description="1-indexed position, None if unranked")
        total_ranked: int = 0
        score: float | None = None
        match_count: int = 0
        retired: bool = False

    class MyPolicySummary(BaseModel):
        policy_id: UUID
        policy_name: str
        latest_version: int
        latest_version_id: UUID
        version_count: int
        created_at: datetime
        seasons: list[MyPolicySeason]

    class RecentMatchSummary(BaseModel):
        match_id: UUID
        season_name: str
        pool_name: str
        status: str
        policy_version_id: UUID
        policy_name: str
        policy_version: int
        score: float | None
        opponent_count: int
        completed_at: datetime | None
        created_at: datetime

    class MyQuickStats(BaseModel):
        total_policies: int
        total_versions: int
        total_matches_played: int
        best_rank: int | None = None
        best_rank_season: str | None = None
        seasons_entered: int = 0

    class MyDashboardResponse(BaseModel):
        policies: list[MyPolicySummary]
        recent_matches: list[RecentMatchSummary]
        stats: MyQuickStats

    async def _build_user_dashboard(
        session: AsyncSession,
        user_id: str,
        *,
        is_softmax: bool,
    ) -> MyDashboardResponse:
        """Shared logic for building a user dashboard (used by both /my-dashboard and /users/{user_id})."""
        policy_rows = (
            await session.execute(
                select(
                    col(Policy.id),  # type: ignore[arg-type]
                    col(Policy.name),  # type: ignore[arg-type]
                    col(Policy.created_at),  # type: ignore[arg-type]
                    func.count(col(PolicyVersion.id)).label("version_count"),
                    func.max(col(PolicyVersion.version)).label("latest_version"),
                )
                .join(PolicyVersion, col(PolicyVersion.policy_id) == col(Policy.id))
                .where(Policy.user_id == user_id)
                .group_by(col(Policy.id), col(Policy.name), col(Policy.created_at))
                .order_by(col(Policy.created_at).desc())
            )
        ).all()

        if not policy_rows:
            return MyDashboardResponse(
                policies=[],
                recent_matches=[],
                stats=MyQuickStats(total_policies=0, total_versions=0, total_matches_played=0),
            )

        policy_ids = [pid for pid, *_ in policy_rows]

        latest_pvs = (
            await session.execute(
                select(PolicyVersion.policy_id, PolicyVersion.id, PolicyVersion.version)
                .where(col(PolicyVersion.policy_id).in_(policy_ids))
                .order_by(PolicyVersion.policy_id, col(PolicyVersion.version).desc())
            )
        ).all()
        latest_pv_by_policy: dict[UUID, tuple[UUID, int]] = {}
        for pv_policy_id, pv_id, pv_version in latest_pvs:
            if pv_policy_id not in latest_pv_by_policy:
                latest_pv_by_policy[pv_policy_id] = (pv_id, pv_version)

        all_pv_ids = list(
            (await session.execute(select(PolicyVersion.id).where(col(PolicyVersion.policy_id).in_(policy_ids))))
            .scalars()
            .all()
        )

        season_filter = col(Season.public).is_(True) if not is_softmax else True
        membership_rows = (
            await session.execute(
                select(
                    PolicyVersion.policy_id,
                    PoolPlayer.policy_version_id,
                    col(Pool.name).label("pool_name"),  # type: ignore[arg-type]
                    col(Season.name).label("season_name"),  # type: ignore[arg-type]
                    col(Season.id).label("season_id"),  # type: ignore[arg-type]
                    PoolPlayer.retired,
                )
                .select_from(PoolPlayer)
                .join(PoolPlayer.pool)
                .join(Pool.season)
                .join(PoolPlayer.policy_version)
                .where(col(PoolPlayer.policy_version_id).in_(all_pv_ids))
                .where(col(Season.canonical).is_(True))
                .where(col(Season.disabled_at).is_(None))
                .where(season_filter)
            )
        ).all()

        # Group memberships by season and collect season_ids for batch fetching
        season_memberships: dict[str, list[tuple[UUID, UUID, str, UUID, bool]]] = {}
        season_ids: dict[str, UUID] = {}
        for policy_id, pv_id, pool_name, season_name, season_id, retired in membership_rows:
            if season_name not in tournament_registry.SEASONS:
                continue
            season_ids.setdefault(season_name, season_id)
            season_memberships.setdefault(season_name, []).append((policy_id, pv_id, pool_name, season_id, retired))

        # Fetch all leaderboards concurrently
        async def _fetch_leaderboard(sname: str) -> tuple[str, list]:
            commissioner = await build_commissioner(sname, season_id=season_ids[sname])
            lb = await commissioner.get_leaderboard_with_stats(pool_name=None)
            return sname, lb

        leaderboard_results = await asyncio.gather(*[_fetch_leaderboard(sn) for sn in season_memberships])

        # Build indexed lookup: season -> pv_id -> (rank, score, match_count)
        leaderboard_index: dict[str, dict[UUID, tuple[int, float, int]]] = {}
        leaderboard_sizes: dict[str, int] = {}
        for sname, lb in leaderboard_results:
            leaderboard_sizes[sname] = len(lb)
            idx: dict[UUID, tuple[int, float, int]] = {}
            for i, entry in enumerate(lb):
                idx[entry.policy_version_id] = (i + 1, entry.score, entry.match_count)
            leaderboard_index[sname] = idx

        seasons_by_policy: dict[UUID, list[MyPolicySeason]] = {}
        for sname, members in season_memberships.items():
            idx = leaderboard_index.get(sname, {})
            total_ranked = leaderboard_sizes.get(sname, 0)
            for policy_id, pv_id, pool_name, _season_id, retired in members:
                rank_data = idx.get(pv_id)
                rank = rank_data[0] if rank_data else None
                score = rank_data[1] if rank_data else None
                match_count = rank_data[2] if rank_data else 0
                seasons_by_policy.setdefault(policy_id, []).append(
                    MyPolicySeason(
                        season_name=sname,
                        pool_name=pool_name or "default",
                        rank=rank,
                        total_ranked=total_ranked,
                        score=score,
                        match_count=match_count,
                        retired=retired,
                    )
                )

        policies: list[MyPolicySummary] = []
        for pid, pname, pcreated, vcount, _latest_v in policy_rows:
            latest_pv_id, latest_version = latest_pv_by_policy[pid]
            policies.append(
                MyPolicySummary(
                    policy_id=pid,
                    policy_name=pname,
                    latest_version=latest_version,
                    latest_version_id=latest_pv_id,
                    version_count=vcount,
                    created_at=pcreated,
                    seasons=seasons_by_policy.get(pid, []),
                )
            )

        match_subq = (
            select(MatchPlayer.match_id)
            .join(MatchPlayer.pool_player)
            .join(PoolPlayer.policy_version)
            .join(PolicyVersion.policy)
            .where(Policy.user_id == user_id)
        )
        recent_match_rows = (
            await session.execute(
                select(
                    Match.id,
                    Match.status,
                    Match.completed_at,
                    Match.created_at,
                    col(Pool.name).label("pool_name"),  # type: ignore[arg-type]
                    col(Season.name).label("season_name"),  # type: ignore[arg-type]
                    MatchPlayer.score,
                    MatchPlayer.policy_index,
                    col(PolicyVersion.id).label("pv_id"),  # type: ignore[arg-type]
                    col(PolicyVersion.version).label("pv_version"),  # type: ignore[arg-type]
                    col(Policy.name).label("policy_name"),  # type: ignore[arg-type]
                    func.count(MatchPlayer.id).over(partition_by=Match.id).label("total_players"),
                )
                .select_from(Match)
                .join(Match.pool)
                .join(Pool.season)
                .join(Match.players)
                .join(MatchPlayer.pool_player)
                .join(PoolPlayer.policy_version)
                .join(PolicyVersion.policy)
                .where(col(Match.id).in_(match_subq))
                .where(Policy.user_id == user_id)
                .where(col(Season.canonical).is_(True))
                .where(season_filter)
                .order_by(col(Match.created_at).desc())
                .limit(20)
            )
        ).all()

        recent_matches: list[RecentMatchSummary] = []
        seen_match_ids: set[UUID] = set()
        for row in recent_match_rows:
            if row.id in seen_match_ids:
                continue
            seen_match_ids.add(row.id)
            recent_matches.append(
                RecentMatchSummary(
                    match_id=row.id,
                    season_name=row.season_name,
                    pool_name=row.pool_name or "default",
                    status=row.status.value,
                    policy_version_id=row.pv_id,
                    policy_name=row.policy_name,
                    policy_version=row.pv_version,
                    score=row.score,
                    opponent_count=max(0, row.total_players - 1),
                    completed_at=row.completed_at,
                    created_at=row.created_at,
                )
            )

        best_rank: int | None = None
        best_rank_season: str | None = None
        all_seasons: set[str] = set()
        for p in policies:
            for s in p.seasons:
                all_seasons.add(s.season_name)
                if s.rank is not None and (best_rank is None or s.rank < best_rank):
                    best_rank = s.rank
                    best_rank_season = s.season_name

        return MyDashboardResponse(
            policies=policies,
            recent_matches=recent_matches,
            stats=MyQuickStats(
                total_policies=len(policies),
                total_versions=sum(p.version_count for p in policies),
                total_matches_played=sum(s.match_count for p in policies for s in p.seasons),
                best_rank=best_rank,
                best_rank_season=best_rank_season,
                seasons_entered=len(all_seasons),
            ),
        )

    @router.get("/my-dashboard")
    @timed_http_handler
    async def get_my_dashboard(
        user: AuthContext = USER_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> MyDashboardResponse:
        """Get the authenticated user's dashboard."""
        return await _build_user_dashboard(session, user.id, is_softmax=user.is_softmax_team_member)

    @router.get("/users/{user_id}")
    @timed_http_handler
    async def get_player_profile(
        user_id: str,
        user: AuthContext | None = OPTIONAL_AUTH,
        session: AsyncSession = Depends(get_session),
    ) -> MyDashboardResponse:
        """Get a player's public profile: policies, rankings, recent matches."""
        is_softmax = user is not None and user.is_softmax_team_member
        return await _build_user_dashboard(session, user_id, is_softmax=is_softmax)

    return router
