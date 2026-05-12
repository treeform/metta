"""v2 background pipeline.

End-to-end flow for rounds and submissions:

1. `run_round_runner_once` processes pending league submissions, then advances
   any claimed/running rounds one step.
2. Submissions resolve into `LeaguePolicyMembership` rows per the league's
   placement strategy ("manual" rejects, "auto" places into lowest division).
3. Rounds are planned into `PolicyPool` stages by the `Commissioner`, each
   stage gets entries + episode requests, which are either dispatched to the
   stats server or executed locally via mock scoring.
4. Once every pool completes, the round is finalized with aggregate results.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.database import db_session, get_sync_db_url
from metta.app_backend.job_runner.episode_recording import finalize_successful_episode_job
from metta.app_backend.models.episodes import Episode, EpisodeJob
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest, JobStatus, JobType
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.queries.episode_stats import compute_episode_stats
from metta.app_backend.v2.commissioners import (
    DEFAULT_STAGES,
    PLACEMENT_DRY_RUN_POOL_TYPE,
    Commissioner,
    DivisionChange,
    DivisionSnapshot,
    EpisodeResult,
    LeagueSnapshot,
    MembershipSnapshot,
    OnRoundCompletedContext,
    PoolConfig,
    PoolEntryPlan,
    PoolPlan,
    RoundPolicyScore,
    RoundResultSnapshot,
    RoundSnapshot,
    RoundSpec,
    ScheduleContext,
    StoredEpisodeJobPayload,
    SubmissionPlacementContext,
    SubmissionPlacementPoolConfig,
    V2RoundConfig,
    get_commissioner,
    is_registered_commissioner,
)
from metta.app_backend.v2.coworlds import CoworldRuntimeConfig, canonical_coworld_runtime_config
from metta.app_backend.v2.episode_requests import (
    compact_assigned_policy_versions,
    dispatch_episode_requests,
)
from metta.app_backend.v2.events import record_round_completed_event
from metta.app_backend.v2.leaderboards import load_division_leaderboard_snapshot
from metta.app_backend.v2.league_policy_memberships import (
    create_league_policy_membership,
    move_membership_to_division,
    policy_version_has_active_league_policy_membership,
    select_league_submission_division,
)
from metta.app_backend.v2.models import (
    Division,
    EpisodeRequest,
    EpisodeRequestPolicy,
    Game,
    League,
    LeaguePolicyMembership,
    LeagueSubmission,
    LeagueSubmissionStatus,
    PolicyPool,
    PolicyPoolEntry,
    PoolStatus,
    Round,
    RoundExecutionBackend,
    RoundResult,
    RoundStatus,
)
from metta.app_backend.v2.round_invariants import load_active_rounds_by_division, lock_round_divisions
from metta.app_backend.v2.seed import reconcile_seed_coworld_leagues
from mettagrid.runner.types import PureSingleEpisodeResult

logger = logging.getLogger(__name__)
_recording_engine: tuple[str, Engine] | None = None


# ---------------------------------------------------------------------------
# Submission processor: drains pending league submissions into memberships.
# ---------------------------------------------------------------------------


async def _claim_pending_submission_ids(limit: int = 10) -> list[UUID]:
    async with db_session() as session:
        rows = await session.execute(
            text(
                """
                WITH claimable AS (
                    SELECT league_submissions.id
                    FROM league_submissions
                    JOIN leagues ON leagues.id = league_submissions.league_id
                    JOIN games ON games.id = leagues.game_id
                    WHERE league_submissions.status = 'pending'
                      AND leagues.disabled_at IS NULL
                      AND games.coworld_name IS NOT NULL
                    ORDER BY league_submissions.created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT :limit
                )
                UPDATE league_submissions
                SET status = 'processing'::league_submission_status
                FROM claimable
                WHERE league_submissions.id = claimable.id
                RETURNING league_submissions.id
                """
            ),
            {"limit": limit},
        )
        return [row[0] for row in rows.all()]


async def _load_processing_submission_ids(limit: int = 10) -> list[UUID]:
    async with db_session(read_only=True) as session:
        rows = await session.execute(
            select(LeagueSubmission.id)
            .join(League, League.id == LeagueSubmission.league_id)
            .join(Game, Game.id == League.game_id)
            .where(LeagueSubmission.status == LeagueSubmissionStatus.processing)
            .where(col(League.disabled_at).is_(None))
            .where(col(Game.coworld_name).is_not(None))
            .order_by(LeagueSubmission.created_at)
            .limit(limit)
        )
        return list(rows.scalars().all())


async def _submission_placement_runtime_config(
    session: Any,
    *,
    submission: LeagueSubmission,
    league: League,
) -> CoworldRuntimeConfig | None:
    game = await session.get(Game, league.game_id)
    assert game is not None, f"League {league.id} references unknown game {league.game_id}"
    if game.coworld_name is None:
        submission.status = LeagueSubmissionStatus.rejected
        submission.notes = "league game is not Coworld-backed"
        return None
    return await canonical_coworld_runtime_config(session, game.coworld_name)


async def _load_submission_placement_pool(
    session: Any,
    *,
    submission: LeagueSubmission,
) -> PolicyPool | None:
    return (
        await session.execute(
            select(PolicyPool)
            .where(PolicyPool.pool_type == PLACEMENT_DRY_RUN_POOL_TYPE)
            .where(PolicyPool.config["league_submission_id"].as_string() == str(submission.submission_id))
            .order_by(PolicyPool.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def _create_submission_placement_pool(
    session: Any,
    *,
    submission: LeagueSubmission,
    plan: PoolPlan,
) -> PolicyPool:
    pool = PolicyPool(
        round_id=None,
        pool_index=None,
        label=plan.label,
        pool_type=plan.pool_type,
        mod_id=None,
        env_config_id=plan.env_config_id,
        config=plan.config,
        status=PoolStatus.pending,
    )
    session.add(pool)
    await session.flush()
    logger.info("Created placement dry-run pool %s for submission %s", pool.pool_id, submission.submission_id)
    return pool


async def _placement_pool_has_pending_work(session: Any, pool: PolicyPool) -> bool:
    entries = await _load_pool_entries(session, pool.id)
    ep_requests = await _load_pool_episode_requests(session, pool.id)
    return not entries or not ep_requests or any(ep_request.job_request_id is None for ep_request in ep_requests)


async def _process_submission_placement_pool(
    session: Any,
    *,
    submission: LeagueSubmission,
    league: League,
    division: Division,
    policy_version: PolicyVersion,
    config: dict[str, Any],
) -> bool | None:
    submission_internal_id = submission.id
    runtime_config = await _submission_placement_runtime_config(session, submission=submission, league=league)
    if runtime_config is None:
        if submission.status == LeagueSubmissionStatus.rejected:
            return True
        return None

    if not is_registered_commissioner(league.commissioner_key):
        submission.status = LeagueSubmissionStatus.rejected
        submission.notes = f"unknown commissioner_key: {league.commissioner_key!r}"
        return True

    commissioner = get_commissioner(league.commissioner_key)
    assert policy_version.player_id is not None, f"policy version {policy_version.id} must have a player_id"
    plan = commissioner.plan_submission_placement_pool(
        SubmissionPlacementContext(
            league=LeagueSnapshot.from_orm(league),
            submission_public_id=submission.submission_id,
            policy_version_id=policy_version.id,
            player_id=policy_version.player_id,
            env_config_id=runtime_config.env_config_id,
            num_agents=runtime_config.num_agents,
        )
    )
    if plan is None:
        return None

    placement_pool = await _load_submission_placement_pool(session, submission=submission)
    created_pool = placement_pool is None
    if placement_pool is None:
        placement_pool = await _create_submission_placement_pool(session, submission=submission, plan=plan)

    if placement_pool.status == PoolStatus.failed:
        submission.status = LeagueSubmissionStatus.rejected
        submission.notes = f"placement dry-run failed: {placement_pool.error}"
        return True

    if placement_pool.status != PoolStatus.completed:
        pending_before = True if created_pool else await _placement_pool_has_pending_work(session, placement_pool)
        status_before = placement_pool.status
        placement_pool_id = placement_pool.id
        await _execute_pool(
            session=session,
            execution_backend=RoundExecutionBackend.dispatch,
            pool=placement_pool,
            league_memberships=[],
            division=division,
            commissioner=commissioner,
            round_config=None,
        )
        placement_pool = (
            await session.execute(select(PolicyPool).where(PolicyPool.id == placement_pool_id))
        ).scalar_one()

    if placement_pool.status == PoolStatus.failed:
        submission = (
            await session.execute(select(LeagueSubmission).where(LeagueSubmission.id == submission_internal_id))
        ).scalar_one()
        submission.status = LeagueSubmissionStatus.rejected
        submission.notes = f"placement dry-run failed: {placement_pool.error}"
        return True

    if placement_pool.status != PoolStatus.completed:
        return created_pool or pending_before or status_before != placement_pool.status

    return None


async def _process_submission(submission_id: UUID) -> bool:
    async with db_session() as session:
        submission = (
            await session.execute(
                select(LeagueSubmission).where(LeagueSubmission.id == submission_id).with_for_update()
            )
        ).scalar_one_or_none()
        if submission is None or submission.status != LeagueSubmissionStatus.processing:
            return False

        league = (await session.execute(select(League).where(League.id == submission.league_id))).scalar_one()
        if league.disabled_at is not None:
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = "league is disabled"
            return True
        game = await session.get(Game, league.game_id)
        assert game is not None, f"League {league.id} references unknown game {league.game_id}"
        if game.coworld_name is None:
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = "league is not Coworld-backed"
            return True
        divisions = list(
            (await session.execute(select(Division).where(Division.league_id == league.id).order_by(Division.level)))
            .scalars()
            .all()
        )

        config = league.commissioner_config or {}
        if config.get("reject_submissions"):
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = "league is configured to reject submissions"
            return True

        policy_version = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.id == submission.policy_version_id))
        ).scalar_one()
        if policy_version.player_id is None:
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = f"policy version {submission.policy_version_id} must have a player_id"
            return True
        if await policy_version_has_active_league_policy_membership(session, league.id, submission.policy_version_id):
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = (
                f"policy version {submission.policy_version_id} already has an active membership in this league"
            )
            return True
        if not divisions:
            submission.status = LeagueSubmissionStatus.rejected
            submission.notes = "league has no divisions"
            return True

        division = select_league_submission_division(league, divisions)
        assert division is not None, "division list was checked above"
        league_internal_id = league.id
        division_internal_id = division.id
        division_name = division.name
        policy_version_internal_id = policy_version.id

        placement_result = await _process_submission_placement_pool(
            session,
            submission=submission,
            league=league,
            division=division,
            policy_version=policy_version,
            config=config,
        )
        if placement_result is not None:
            return placement_result

        submission = (
            await session.execute(
                select(LeagueSubmission).where(LeagueSubmission.id == submission_id).with_for_update()
            )
        ).scalar_one()
        league = await session.get(League, league_internal_id)
        assert league is not None, f"League {league_internal_id} not found"
        division = await session.get(Division, division_internal_id)
        assert division is not None, f"Division {division_internal_id} not found"
        policy_version = await session.get(PolicyVersion, policy_version_internal_id)
        assert policy_version is not None, f"PolicyVersion {policy_version_internal_id} not found"

        submission_public_id = submission.submission_id
        await create_league_policy_membership(
            session=session,
            league=league,
            division=division,
            policy_version=policy_version,
            submission=submission,
            is_champion=True,
        )

        logger.info("Placed submission %s into division %s", submission_public_id, division_name)
        return True


async def run_submission_processor_once(limit: int = 10) -> int:
    claimed_ids = await _claim_pending_submission_ids(limit=limit)
    processing_ids = await _load_processing_submission_ids(limit=limit)
    submission_ids = list(dict.fromkeys([*claimed_ids, *processing_ids]))
    processed_count = 0
    for submission_id in submission_ids:
        if await _process_submission(submission_id):
            processed_count += 1
    return processed_count


# ---------------------------------------------------------------------------
# Mock episode execution: used when a round's execution_backend is "mock".
# ---------------------------------------------------------------------------


def _stable_mock_score(policy_version_id: UUID, seed_order: int, seed: int) -> float:
    digest = hashlib.sha256(f"{seed}:{seed_order}:{policy_version_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big") / float(1 << 64)


def _build_mock_episode_result(
    *,
    entries: list[PolicyPoolEntry],
    mock_scores: dict[UUID, float] | None,
    seed: int,
    episode_request_id: UUID,
) -> EpisodeResult:
    if mock_scores is not None:
        return EpisodeResult(
            episode_request_id=episode_request_id,
            scores=[
                RoundPolicyScore(
                    policy_version_id=entry.policy_version_id,
                    player_id=entry.player_id,
                    score=mock_scores[entry.policy_version_id],
                )
                for entry in entries
            ],
        )

    ordered_entries = sorted(
        entries,
        key=lambda entry: (
            _stable_mock_score(entry.policy_version_id, entry.seed_order, seed),
            entry.seed_order,
            str(entry.policy_version_id),
        ),
    )
    score_by_policy = {
        entry.policy_version_id: float(len(ordered_entries) - rank) for rank, entry in enumerate(ordered_entries)
    }
    return EpisodeResult(
        episode_request_id=episode_request_id,
        scores=[
            RoundPolicyScore(
                policy_version_id=entry.policy_version_id,
                player_id=entry.player_id,
                score=score_by_policy[entry.policy_version_id],
            )
            for entry in entries
        ],
    )


def _get_recording_engine() -> Engine:
    global _recording_engine
    db_url = get_sync_db_url()
    if _recording_engine is None or _recording_engine[0] != db_url:
        if _recording_engine is not None:
            _recording_engine[1].dispose()
        _recording_engine = (db_url, create_engine(db_url))
    return _recording_engine[1]


def _build_mock_runner_result(
    *,
    entries: list[PolicyPoolEntry],
    assignments: list[int],
    mock_scores: dict[UUID, float] | None,
    seed: int,
) -> PureSingleEpisodeResult:
    mock_result = _build_mock_episode_result(
        entries=entries,
        mock_scores=mock_scores,
        seed=seed,
        episode_request_id=UUID(int=0),
    )
    score_by_policy = {score.policy_version_id: score.score for score in mock_result.scores}
    rewards = [score_by_policy[entries[assignment].policy_version_id] for assignment in assignments]
    return PureSingleEpisodeResult(
        rewards=rewards,
        action_timeouts=[0] * len(assignments),
        stats={"game": {}, "agent": [{} for _ in assignments]},
        steps=1,
    )


# ---------------------------------------------------------------------------
# Round execution: plan pools → populate entries → dispatch/mock episodes →
# sync completion → finalize round.
# ---------------------------------------------------------------------------


def _mark_round_failed(round_row: Round, error: str) -> None:
    round_row.status = RoundStatus.failed
    round_row.error = error
    round_row.completed_at = datetime.now(UTC)


def _mark_pool_failed(pool: PolicyPool, error: str) -> None:
    pool.status = PoolStatus.failed
    pool.error = error
    pool.completed_at = datetime.now(UTC)


def _mark_pool_completed(pool: PolicyPool) -> None:
    pool.status = PoolStatus.completed
    pool.completed_at = datetime.now(UTC)


class StoredCoworldEpisodeResults(BaseModel):
    scores: list[float]

    model_config = {"extra": "allow"}


class StoredCoworldEpisodeAttributes(BaseModel):
    results: StoredCoworldEpisodeResults


class StoredCoworldEpisodeMetadata(BaseModel):
    coworld: StoredCoworldEpisodeAttributes


def _build_completed_episode_result(
    *,
    ep_request: EpisodeRequest,
    episode: Episode,
    job_request: JobRequest,
    player_id_by_policy: dict[UUID, Any],
) -> EpisodeResult:
    if job_request.job_type == JobType.coworld_episode:
        attributes = StoredCoworldEpisodeMetadata.model_validate(episode.attributes)
        scores = attributes.coworld.results.scores
        return EpisodeResult(
            episode_request_id=ep_request.id,
            scores=[
                RoundPolicyScore(
                    policy_version_id=policy_link.policy_version_id,
                    player_id=player_id_by_policy.get(policy_link.policy_version_id),
                    score=float(scores[policy_link.position]),
                )
                for policy_link in sorted(job_request.policy_versions, key=lambda item: item.position)
            ],
            game_results=attributes.coworld.results.model_dump(mode="json"),
        )

    job_payload = StoredEpisodeJobPayload.model_validate(job_request.job)
    _game_stats, policy_results, _steps = compute_episode_stats(
        episode,
        job_payload.assignments,
        job_request.policy_versions,
    )
    return EpisodeResult(
        episode_request_id=ep_request.id,
        scores=[
            RoundPolicyScore(
                policy_version_id=policy_result.policy.id,
                player_id=player_id_by_policy.get(policy_result.policy.id),
                score=policy_result.avg_reward,
            )
            for policy_result in policy_results
        ],
    )


def _plan_round_pool(*, round_config: V2RoundConfig, env_config_id: UUID) -> PoolPlan:
    """Build the single ``PoolPlan`` for a round from its stage config."""
    stages = round_config.stages or DEFAULT_STAGES
    assert len(stages) == 1, "v2 rounds must declare exactly one stage"
    stage = stages[0]
    return PoolPlan(
        label=stage.label,
        pool_type="arena",
        env_config_id=env_config_id,
        config=PoolConfig(
            seed=round_config.seed,
            num_episodes=stage.num_episodes,
            min_episodes_per_entrant=stage.min_episodes_per_entrant,
            assignments=round_config.assignments,
            mock_scores=round_config.mock_scores,
        ).model_dump(mode="json"),
    )


def _plan_pool_entries(
    *,
    pool: PolicyPool,
    league_memberships: list[LeaguePolicyMembership],
    division: Division,
    round_config: V2RoundConfig | None,
) -> list[PoolEntryPlan]:
    """Build the seeded ``PoolEntryPlan`` list for a non-placement pool.

    Active champions of the division get in. ``round_config.entrant_policy_version_ids``
    overrides this with an explicit ordered list (used for manually-created rounds).
    """
    if pool.pool_type == PLACEMENT_DRY_RUN_POOL_TYPE:
        config = SubmissionPlacementPoolConfig.model_validate(pool.config)
        return [
            PoolEntryPlan(
                policy_version_id=config.policy_version_id,
                player_id=config.player_id,
                seed_order=0,
            )
        ]

    if round_config and round_config.entrant_policy_version_ids:
        entrant_order = {pvid: i for i, pvid in enumerate(round_config.entrant_policy_version_ids)}
        source_memberships = sorted(
            [m for m in league_memberships if m.division_id == division.id and m.policy_version_id in entrant_order],
            key=lambda m: entrant_order[m.policy_version_id],
        )
    else:
        source_memberships = [m for m in league_memberships if m.division_id == division.id and m.is_champion]

    return [
        PoolEntryPlan(
            league_policy_membership_id=membership.id,
            policy_version_id=membership.policy_version_id,
            player_id=membership.player_id,
            seed_order=i,
        )
        for i, membership in enumerate(source_memberships)
    ]


async def _load_pool_entries(session: Any, pool_id: UUID) -> list[PolicyPoolEntry]:
    return list(
        (
            await session.execute(
                select(PolicyPoolEntry).where(PolicyPoolEntry.pool_id == pool_id).order_by(PolicyPoolEntry.seed_order)
            )
        )
        .scalars()
        .all()
    )


async def _load_pool_episode_requests(session: Any, pool_id: UUID) -> list[EpisodeRequest]:
    return list(
        (
            await session.execute(
                select(EpisodeRequest).where(EpisodeRequest.pool_id == pool_id).order_by(EpisodeRequest.job_index)
            )
        )
        .scalars()
        .all()
    )


async def _missing_policy_artifact_labels(
    session: Any,
    policy_version_ids: list[UUID],
) -> list[str]:
    rows = (
        await session.execute(
            select(PolicyVersion, Policy)
            .join(Policy, Policy.id == PolicyVersion.policy_id)
            .where(PolicyVersion.id.in_(policy_version_ids))
            .where(col(PolicyVersion.container_image_id).is_(None))
            .order_by(Policy.name, PolicyVersion.version)
        )
    ).all()
    return [f"{policy.name}:v{policy_version.version} ({policy_version.id})" for policy_version, policy in rows]


async def _claim_pending_round_ids(limit: int = 10) -> list[UUID]:
    async with db_session() as session:
        rows = await session.execute(
            text(
                """
                WITH claimable AS (
                    SELECT rounds.id
                    FROM rounds
                    JOIN divisions ON divisions.id = rounds.division_id
                    JOIN leagues ON leagues.id = divisions.league_id
                    JOIN games ON games.id = leagues.game_id
                    WHERE rounds.status = 'pending'
                      AND leagues.disabled_at IS NULL
                      AND games.coworld_name IS NOT NULL
                    ORDER BY rounds.created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT :limit
                )
                UPDATE rounds
                SET status = 'claimed'::round_status
                FROM claimable
                WHERE rounds.id = claimable.id
                RETURNING rounds.id
                """
            ),
            {"limit": limit},
        )
        return [row[0] for row in rows.all()]


async def _next_round_number(session: Any, division_id: UUID) -> int:
    max_rn = (
        await session.execute(
            select(Round.round_number)
            .where(Round.division_id == division_id)
            .order_by(Round.round_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return (max_rn or 0) + 1


@dataclass
class PipelineWriteBatch:
    """Accumulates round creation and division changes, then writes them atomically.

    Assigns per-division round numbers without collision across a batch, and
    groups graduation moves with follow-up round creation into a single write.
    """

    commissioner_key: str
    rounds: list[RoundSpec] = field(default_factory=list)
    graduation_changes: list[DivisionChange] = field(default_factory=list)

    async def apply(self, session: Any) -> None:
        """Write all accumulated changes into *session*.  Caller commits."""
        for change in self.graduation_changes:
            await move_membership_to_division(
                session=session,
                membership_id=change.membership_id,
                to_division_id=change.to_division_id,
                reason=change.reason,
            )

        round_division_ids = [spec.division_id for spec in self.rounds]
        await lock_round_divisions(session, round_division_ids)
        active_rounds_by_division = await load_active_rounds_by_division(session, round_division_ids)

        next_numbers: dict[UUID, int] = {}
        for spec in self.rounds:
            div_id = spec.division_id
            active_round = active_rounds_by_division.get(div_id)
            if active_round is not None:
                logger.info(
                    "Skipping round creation for division %s because active round %s is %s",
                    div_id,
                    active_round.id,
                    active_round.status,
                )
                continue
            if div_id not in next_numbers:
                next_numbers[div_id] = await _next_round_number(session, div_id)
            round_row = Round(
                division_id=div_id,
                round_number=next_numbers[div_id],
                commissioner_key=self.commissioner_key,
                execution_backend=spec.execution_backend,
                round_config=spec.round_config.model_dump(mode="json"),
            )
            session.add(round_row)
            active_rounds_by_division[div_id] = round_row
            next_numbers[div_id] += 1


async def _schedule_commissioner_rounds() -> int:
    batches: list[PipelineWriteBatch] = []

    async with db_session(read_only=True) as session:
        leagues = list(
            (
                await session.execute(
                    select(League)
                    .join(Game, Game.id == League.game_id)
                    .where(col(League.disabled_at).is_(None))
                    .where(col(Game.coworld_name).is_not(None))
                )
            )
            .scalars()
            .all()
        )
        for league in leagues:
            try:
                commissioner = get_commissioner(league.commissioner_key)
            except ValueError:
                logger.warning("League %s has unknown commissioner_key: %s", league.id, league.commissioner_key)
                continue

            divisions = list(
                (
                    await session.execute(
                        select(Division).where(Division.league_id == league.id).order_by(Division.level)
                    )
                )
                .scalars()
                .all()
            )
            if not divisions:
                continue

            active_memberships = list(
                (
                    await session.execute(
                        select(LeaguePolicyMembership)
                        .where(LeaguePolicyMembership.league_id == league.id)
                        .where(LeaguePolicyMembership.is_active.is_(True))
                    )
                )
                .scalars()
                .all()
            )

            recent_rounds = list(
                (
                    await session.execute(
                        select(Round)
                        .join(Division, Division.id == Round.division_id)
                        .where(Division.league_id == league.id)
                        .order_by(Round.created_at.desc())
                        .limit(50)
                    )
                )
                .scalars()
                .all()
            )

            ctx = ScheduleContext(
                league=LeagueSnapshot.from_orm(league),
                divisions=[DivisionSnapshot.from_orm(d) for d in divisions],
                active_memberships=[MembershipSnapshot.from_orm(m) for m in active_memberships],
                recent_rounds=[RoundSnapshot.from_orm(r) for r in recent_rounds],
            )

            division_ids = {d.id for d in divisions}
            specs = [s for s in commissioner.schedule_rounds(ctx) if s.division_id in division_ids]
            if specs:
                batches.append(PipelineWriteBatch(commissioner_key=league.commissioner_key, rounds=specs))

    total = sum(len(b.rounds) for b in batches)
    if total == 0:
        return 0

    async with db_session() as session:
        for batch in batches:
            await batch.apply(session)

    return total


async def run_round_runner_once(limit: int = 10) -> int:
    submissions_processed = await run_submission_processor_once(limit=limit)
    await reconcile_seed_coworld_leagues()
    await _schedule_commissioner_rounds()

    claimed_ids = await _claim_pending_round_ids(limit=limit)
    async with db_session(read_only=True) as session:
        active_ids = (
            (
                await session.execute(
                    select(Round.id)
                    .join(Division, Division.id == Round.division_id)
                    .join(League, League.id == Division.league_id)
                    .join(Game, Game.id == League.game_id)
                    .where(Round.status.in_([RoundStatus.claimed, RoundStatus.running]))
                    .where(col(League.disabled_at).is_(None))
                    .where(col(Game.coworld_name).is_not(None))
                    .order_by(Round.created_at)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )

    processed = 0
    seen: set[UUID] = set()
    for round_id in [*claimed_ids, *active_ids]:
        if round_id in seen:
            continue
        seen.add(round_id)
        await _execute_round(round_id)
        processed += 1
    return submissions_processed + processed


async def run_round_runner_forever(limit: int = 10, poll_seconds: float = 5.0) -> None:
    while True:
        processed = await run_round_runner_once(limit=limit)
        if processed == 0:
            await asyncio.sleep(poll_seconds)


async def _execute_round(round_id: UUID) -> None:
    async with db_session() as session:
        row = (
            await session.execute(
                select(Round, Division, League, Game)
                .join(Division, Division.id == Round.division_id)
                .join(League, League.id == Division.league_id)
                .join(Game, Game.id == League.game_id)
                .where(Round.id == round_id)
                .with_for_update()
            )
        ).one_or_none()
        if row is None:
            return

        round_row, division, league, game = row
        if round_row.status in {RoundStatus.completed, RoundStatus.failed, RoundStatus.cancelled}:
            return
        if league.disabled_at is not None or game.coworld_name is None:
            return
        runtime_config = await canonical_coworld_runtime_config(session, game.coworld_name)

        league_id = league.id
        division_id = division.id
        if not is_registered_commissioner(league.commissioner_key):
            _mark_round_failed(round_row, f"unknown commissioner_key: {league.commissioner_key!r}")
            return
        commissioner = get_commissioner(league.commissioner_key)

        existing_pools = list(
            (
                await session.execute(
                    select(PolicyPool).where(PolicyPool.round_id == round_id).order_by(PolicyPool.pool_index)
                )
            )
            .scalars()
            .all()
        )

        league_memberships = list(
            (
                await session.execute(
                    select(LeaguePolicyMembership)
                    .where(LeaguePolicyMembership.league_id == league.id)
                    .where(LeaguePolicyMembership.is_active.is_(True))
                    .order_by(LeaguePolicyMembership.start_time)
                )
            )
            .scalars()
            .all()
        )

        parsed_round_config = V2RoundConfig.model_validate(round_row.round_config)

        if not existing_pools:
            pool_plan = _plan_round_pool(
                round_config=parsed_round_config,
                env_config_id=runtime_config.env_config_id,
            )
            pool = PolicyPool(
                round_id=round_id,
                pool_index=0,
                label=pool_plan.label,
                pool_type=pool_plan.pool_type,
                mod_id=None,
                env_config_id=pool_plan.env_config_id,
                config=pool_plan.config,
                status=PoolStatus.pending,
            )
            session.add(pool)
            existing_pools.append(pool)

            if round_row.started_at is None:
                round_row.started_at = datetime.now(UTC)
            round_row.status = RoundStatus.running
            await session.commit()
            await session.refresh(pool)

        [pool] = existing_pools
        execution_backend = round_row.execution_backend

        pool = (await session.execute(select(PolicyPool).where(PolicyPool.id == pool.id))).scalar_one()
        if pool.status == PoolStatus.failed:
            _mark_round_failed(round_row, f"PolicyPool {pool.id} failed: {pool.error}")
            await session.commit()
            return

        if pool.status != PoolStatus.completed:
            await _execute_pool(
                session=session,
                execution_backend=execution_backend,
                pool=pool,
                league_memberships=league_memberships,
                division=division,
                commissioner=commissioner,
                round_config=parsed_round_config,
            )
            pool = (await session.execute(select(PolicyPool).where(PolicyPool.id == pool.id))).scalar_one()

            if pool.status == PoolStatus.failed:
                _mark_round_failed(round_row, f"PolicyPool {pool.id} failed: {pool.error}")
                await session.commit()
                return

            if pool.status != PoolStatus.completed:
                await session.commit()
                return

        entries = await _load_pool_entries(session, pool.id)
        episode_results = await _load_pool_episode_results(session, pool=pool, entries=entries)

        round_row = (await session.execute(select(Round).where(Round.id == round_id))).scalar_one()

        complete = commissioner.complete_round(
            round_row=round_row,
            pool=pool,
            entries=entries,
            episode_results=episode_results,
        )
        before_rankings = await load_division_leaderboard_snapshot(session, division_id=division_id)

        player_id_by_policy_version_id = {entry.policy_version_id: entry.player_id for entry in entries}
        rankings = complete.results[0].rankings if complete.results else []

        for ranking in rankings:
            session.add(
                RoundResult(
                    round_id=round_id,
                    policy_version_id=ranking.policy_version_id,
                    rank=ranking.rank,
                    score=ranking.score,
                    result_metadata=dict(ranking.result_metadata),
                )
            )

        round_result_snapshots = [
            RoundResultSnapshot(
                round_id=round_id,
                policy_version_id=r.policy_version_id,
                rank=r.rank,
                score=r.score,
            )
            for r in rankings
        ]

        round_row.round_display = complete.round_display
        round_row.status = RoundStatus.completed
        round_row.completed_at = datetime.now(UTC)
        await session.flush()

        # --- on_round_completed (same transaction — flush makes results visible) ---

        league = (await session.execute(select(League).where(League.id == league_id))).scalar_one()
        division = (await session.execute(select(Division).where(Division.id == division_id))).scalar_one()
        scoring_player_ids = set()
        for ranking in rankings:
            player_id = player_id_by_policy_version_id.get(ranking.policy_version_id)
            assert player_id is not None, f"Round result for policy {ranking.policy_version_id} is missing player_id"
            scoring_player_ids.add(player_id)
        await record_round_completed_event(
            session,
            round_row=round_row,
            league=league,
            division=division,
            before_rankings=before_rankings,
            player_count=len(scoring_player_ids),
        )

        all_divisions = list(
            (await session.execute(select(Division).where(Division.league_id == league.id).order_by(Division.level)))
            .scalars()
            .all()
        )

        division_memberships = list(
            (
                await session.execute(
                    select(LeaguePolicyMembership)
                    .where(LeaguePolicyMembership.division_id == division.id)
                    .where(LeaguePolicyMembership.is_active.is_(True))
                    .order_by(LeaguePolicyMembership.start_time)
                )
            )
            .scalars()
            .all()
        )

        recent_round_ids = list(
            (
                await session.execute(
                    select(Round.id)
                    .where(Round.division_id == division.id)
                    .where(Round.status == RoundStatus.completed)
                    .order_by(Round.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )

        recent_results: list[RoundResult] = []
        if recent_round_ids:
            recent_results = list(
                (await session.execute(select(RoundResult).where(RoundResult.round_id.in_(recent_round_ids))))
                .scalars()
                .all()
            )

        ctx = OnRoundCompletedContext(
            league=LeagueSnapshot.from_orm(league),
            division=DivisionSnapshot.from_orm(division),
            all_divisions=[DivisionSnapshot.from_orm(d) for d in all_divisions],
            round_config=parsed_round_config,
            round_results=round_result_snapshots,
            division_memberships=[MembershipSnapshot.from_orm(m) for m in division_memberships],
            recent_results=[RoundResultSnapshot.from_orm(r) for r in recent_results],
            commissioner_config=league.commissioner_config,
        )

        result = commissioner.on_round_completed(ctx)

        assert not complete.graduation_changes, (
            "complete_round returned graduation_changes; no commissioner currently emits these and the "
            "pipeline doesn't translate them yet — wire up the translation before introducing a producer."
        )

        valid_division_ids = {d.id for d in all_divisions}
        batch = PipelineWriteBatch(
            commissioner_key=league.commissioner_key,
            rounds=[s for s in result.follow_up_rounds if s.division_id in valid_division_ids],
            graduation_changes=result.graduation_changes,
        )
        await batch.apply(session)


async def _execute_pool(
    *,
    session: Any,
    execution_backend: RoundExecutionBackend,
    pool: PolicyPool,
    league_memberships: list[LeaguePolicyMembership],
    division: Division,
    commissioner: Commissioner,
    round_config: V2RoundConfig | None = None,
) -> None:
    existing_entries = await _load_pool_entries(session, pool.id)

    if not existing_entries:
        entry_plans = _plan_pool_entries(
            pool=pool,
            league_memberships=league_memberships,
            division=division,
            round_config=round_config,
        )
        if not entry_plans:
            _mark_pool_failed(pool, f"Pool {pool.id} has no entries to schedule")
            return
        for plan in entry_plans:
            entry = PolicyPoolEntry(
                pool_id=pool.id,
                league_policy_membership_id=plan.league_policy_membership_id,
                policy_version_id=plan.policy_version_id,
                player_id=plan.player_id,
                seed_order=plan.seed_order,
                metadata_=None,
            )
            session.add(entry)
            existing_entries.append(entry)
        pool.status = PoolStatus.running
        pool.started_at = datetime.now(UTC)
        await session.flush()

    pool_config = PoolConfig.model_validate(pool.config)
    assert pool.env_config_id is not None, f"Pool {pool.id} is missing env_config_id"
    env_config = await session.get(MettagridEnvConfig, pool.env_config_id)
    assert env_config is not None, f"Pool {pool.id} references unknown env_config {pool.env_config_id}"
    assert env_config.game_engine == "coworld", f"Pool {pool.id} env_config {env_config.id} is not Coworld-backed"
    assert env_config.num_agents is not None, f"Pool {pool.id} env_config {env_config.id} is missing num_agents"
    coworld_id = env_config.config["coworld_id"]
    game_config = env_config.config["game_config"]

    if execution_backend != RoundExecutionBackend.mock:
        missing_artifacts = await _missing_policy_artifact_labels(
            session,
            [entry.policy_version_id for entry in existing_entries],
        )
        if missing_artifacts:
            _mark_pool_failed(pool, f"Dispatch requires policy artifacts: {', '.join(missing_artifacts)}")
            return

    existing_ep_requests = await _load_pool_episode_requests(session, pool.id)

    if not existing_ep_requests:
        if pool.pool_type == PLACEMENT_DRY_RUN_POOL_TYPE:
            placement_config = SubmissionPlacementPoolConfig.model_validate(pool.config)
            assert placement_config.assignments is not None, f"Placement pool {pool.id} is missing assignments"
            ep_request = EpisodeRequest(
                pool_id=pool.id,
                mod_id=pool.mod_id,
                env_config_id=pool.env_config_id,
                coworld_id=coworld_id,
                game_config=copy.deepcopy(game_config),
                requester_user_id="commissioner",
                job_index=0,
                assignments=placement_config.assignments,
                seed=placement_config.seed,
                episode_tags={
                    "pool_id": str(pool.id),
                    "purpose": "placement_dry_run",
                    "league_submission_id": str(placement_config.league_submission_id),
                },
            )
            session.add(ep_request)
            existing_ep_requests.append(ep_request)
        else:
            schedule = commissioner.schedule_episodes(
                pool=pool,
                entries=existing_entries,
                num_agents=env_config.num_agents,
            )
            if not schedule.episodes:
                _mark_pool_failed(pool, f"Pool {pool.id} schedule_episodes produced no requests")
                return

            entry_index_by_policy_version_id = {
                entry.policy_version_id: idx for idx, entry in enumerate(existing_entries)
            }
            for job_index, episode in enumerate(schedule.episodes):
                assert episode.seed is not None, (
                    f"Pool {pool.id} schedule_episodes returned episode {episode.request_id} without a seed"
                )
                ep_request = EpisodeRequest(
                    pool_id=pool.id,
                    mod_id=pool.mod_id,
                    env_config_id=pool.env_config_id,
                    coworld_id=coworld_id,
                    game_config=copy.deepcopy(game_config),
                    requester_user_id="commissioner",
                    job_index=job_index,
                    assignments=[
                        entry_index_by_policy_version_id[policy_version_id]
                        for policy_version_id in episode.policy_version_ids
                    ],
                    seed=episode.seed,
                    episode_tags=dict(episode.tags),
                )
                session.add(ep_request)
                existing_ep_requests.append(ep_request)

        await session.flush()

        for ep_request in existing_ep_requests:
            for position, entry in enumerate(existing_entries):
                session.add(
                    EpisodeRequestPolicy(
                        episode_request_id=ep_request.id,
                        position=position,
                        policy_version_id=entry.policy_version_id,
                    )
                )

        await session.commit()
        if execution_backend != RoundExecutionBackend.mock:
            await dispatch_episode_requests([ep_request.id for ep_request in existing_ep_requests])
            return

    pool_internal_id = pool.id
    if execution_backend == RoundExecutionBackend.mock:
        policy_version_ids = [entry.policy_version_id for entry in existing_entries]
        engine = _get_recording_engine()
        pending_mock_requests = [ep_request for ep_request in existing_ep_requests if ep_request.job_request_id is None]
        if pending_mock_requests:
            dispatched_at = datetime.now(UTC)
            for ep_request in pending_mock_requests:
                assert ep_request.seed is not None, f"EpisodeRequest {ep_request.id} is missing seed"
                active_policy_version_ids, compact_assignments = compact_assigned_policy_versions(
                    policy_version_ids=policy_version_ids,
                    assignments=ep_request.assignments,
                )
                assert ep_request.coworld_id is not None, f"EpisodeRequest {ep_request.id} is missing coworld_id"
                assert ep_request.game_config is not None, f"EpisodeRequest {ep_request.id} is missing game_config"
                job_payload = {
                    "coworld_id": ep_request.coworld_id,
                    "game_config": copy.deepcopy(ep_request.game_config),
                    "policy_uris": [f"metta://policy/{pv_id}" for pv_id in active_policy_version_ids],
                    "assignments": compact_assignments,
                    "seed": ep_request.seed,
                    "episode_tags": ep_request.episode_tags,
                    "game_engine": "coworld",
                }
                job_request = JobRequest(
                    job_type=JobType.episode,
                    job=job_payload,
                    user_id=ep_request.requester_user_id,
                    status=JobStatus.dispatched,
                    dispatched_at=dispatched_at,
                )
                session.add(job_request)
                await session.flush()
                for position, policy_version_id in enumerate(active_policy_version_ids):
                    session.add(
                        JobPolicyVersion(
                            job_id=job_request.id,
                            position=position,
                            policy_version_id=policy_version_id,
                        )
                    )
                ep_request.job_request_id = job_request.id
            await session.commit()
        for ep_request in existing_ep_requests:
            assert ep_request.job_request_id is not None, f"EpisodeRequest {ep_request.id} is missing a job"
            assert ep_request.seed is not None, f"EpisodeRequest {ep_request.id} is missing seed"
            finalize_successful_episode_job(
                ep_request.job_request_id,
                _build_mock_runner_result(
                    entries=existing_entries,
                    assignments=ep_request.assignments,
                    mock_scores=pool_config.mock_scores,
                    seed=ep_request.seed,
                ),
                engine,
            )
    else:
        pending_dispatch_request_ids = [
            ep_request.id for ep_request in existing_ep_requests if ep_request.job_request_id is None
        ]
        if pending_dispatch_request_ids:
            await session.commit()
            await dispatch_episode_requests(pending_dispatch_request_ids)
    session.expire_all()
    fresh_ep_requests = await _load_pool_episode_requests(session, pool_internal_id)
    pool = (await session.execute(select(PolicyPool).where(PolicyPool.id == pool_internal_id))).scalar_one()
    await _sync_pool_completion(
        session=session,
        pool=pool,
        ep_requests=fresh_ep_requests,
    )


MAX_EPISODE_RETRIES = 2
EPISODE_RETRY_TAG = "retry_count"


def _episode_retry_count(ep_request: EpisodeRequest) -> int:
    return int(ep_request.episode_tags.get(EPISODE_RETRY_TAG, "0"))


def _mark_episode_for_retry(ep_request: EpisodeRequest, retry_count: int) -> None:
    ep_request.episode_tags = {**ep_request.episode_tags, EPISODE_RETRY_TAG: str(retry_count + 1)}
    ep_request.job_request_id = None


async def _sync_pool_completion(
    *,
    session: Any,
    pool: PolicyPool,
    ep_requests: list[EpisodeRequest],
) -> None:
    all_completed = True

    for ep_request in ep_requests:
        if ep_request.job_request_id is None:
            all_completed = False
            continue

        job_request = (
            await session.execute(select(JobRequest).where(JobRequest.id == ep_request.job_request_id))
        ).scalar_one()

        if job_request.status == JobStatus.failed:
            retry_count = _episode_retry_count(ep_request)
            if pool.pool_type != PLACEMENT_DRY_RUN_POOL_TYPE and retry_count < MAX_EPISODE_RETRIES:
                logger.warning(
                    "Episode %s job %s failed (attempt %d/%d), retrying: %s",
                    ep_request.id,
                    job_request.id,
                    retry_count + 1,
                    MAX_EPISODE_RETRIES + 1,
                    job_request.error,
                )
                _mark_episode_for_retry(ep_request, retry_count)
                all_completed = False
                continue
            _mark_pool_failed(
                pool,
                f"Job {job_request.id} failed after {retry_count + 1} attempts: {job_request.error}",
            )
            return

        if job_request.status != JobStatus.completed:
            all_completed = False
            continue

    if not all_completed:
        return

    _mark_pool_completed(pool)


async def _load_pool_episode_results(
    session: Any, *, pool: PolicyPool, entries: list[PolicyPoolEntry]
) -> list[EpisodeResult]:
    """Reconstruct ``EpisodeResult``s for every completed episode in the pool."""
    if pool.pool_type == PLACEMENT_DRY_RUN_POOL_TYPE:
        return []
    ep_requests = await _load_pool_episode_requests(session, pool.id)
    player_id_by_policy = {entry.policy_version_id: entry.player_id for entry in entries}
    results: list[EpisodeResult] = []
    for ep_request in ep_requests:
        assert ep_request.job_request_id is not None, (
            f"Pool {pool.id} marked complete but EpisodeRequest {ep_request.id} has no job"
        )
        job_request = (
            await session.execute(
                select(JobRequest)
                .options(
                    selectinload(JobRequest.policy_versions)
                    .selectinload(JobPolicyVersion.policy_version)
                    .selectinload(PolicyVersion.policy)
                )
                .where(JobRequest.id == ep_request.job_request_id)
            )
        ).scalar_one()
        episode = (
            await session.execute(
                select(Episode)
                .join(EpisodeJob, EpisodeJob.episode_id == Episode.id)
                .where(EpisodeJob.job_id == job_request.id)
            )
        ).scalar_one()
        results.append(
            _build_completed_episode_result(
                ep_request=ep_request,
                episode=episode,
                job_request=job_request,
                player_id_by_policy=player_id_by_policy,
            )
        )
    return results
