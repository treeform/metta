# pyright: reportArgumentType=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportOptionalMemberAccess=false, reportUnusedVariable=false, reportUnusedFunction=false
# SQLModel type stubs cause false positives; route handlers appear "unused" inside factory function

import asyncio
import copy
import logging
from datetime import UTC, datetime
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field as PydanticField
from pydantic import field_validator
from sqlalchemy import case, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel, col, select

from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.database import DbSession, WriterDbSession, db_session
from metta.app_backend.models.assay import (
    AssayJob,
    AssayRun,
    AssayStatus,
    MissionSpec,
    _AssayRunFields,
)
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest, JobStatus, JobType
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.scoring import AssayResultsResponse, compute_assay_results

logger = logging.getLogger(__name__)
USER_AUTH = Depends(require_auth())

_FAILURE_THRESHOLD = 0.2  # fraction of failed jobs that marks an entire run as failed


# --- Request / Response models ---


class CreateAssayRunRequest(_AssayRunFields):
    missions: list[MissionSpec]

    @field_validator("missions")
    @classmethod
    def missions_non_empty(cls, v: list[MissionSpec]) -> list[MissionSpec]:
        if not v:
            raise ValueError("missions must not be empty")
        return v


# Keep in sync with the if-branches in cogames.diagnose.load_diagnose_missions().
VALID_MISSION_SETS = frozenset(
    {
        "all",
        "cvc_evals",
        "diagnostic_evals",
        "tournament",
        "integrated_evals",
        "spanning_evals",
        "role_specific_evals",
        "cognitive_substrate_evals",
        "cognitive_substrate_memory",
        "cognitive_substrate_exploration",
        "cognitive_substrate_planning",
    }
)


class SubmitAssayRunRequest(SQLModel):
    """Simplified request for UI/CLI callers that don't build mission specs themselves."""

    policy_version_id: UUID
    name: str | None = None
    compat_version: str | None = None
    mission_set: str = "cvc_evals"
    episodes: int = PydanticField(default=3, gt=0)
    max_steps: int = PydanticField(default=10000, gt=0)

    @field_validator("mission_set")
    @classmethod
    def mission_set_must_be_valid(cls, v: str) -> str:
        if v not in VALID_MISSION_SETS:
            raise ValueError(f"Unknown mission set: {v!r}. Valid sets: {sorted(VALID_MISSION_SETS)}")
        return v


class AssayRunResponse(SQLModel):
    id: UUID
    policy_version_id: UUID
    user_id: str
    name: str | None
    compat_version: str | None
    status: AssayStatus
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None

    @classmethod
    def from_run(cls, run: AssayRun, completed_jobs: int, failed_jobs: int) -> "AssayRunResponse":
        status = _derive_status(run, completed_jobs, failed_jobs)
        # If status was just derived as terminal but the ORM object hasn't
        # been refreshed yet (opportunistic materialization uses a separate
        # session), fill in completed_at so the response is self-consistent.
        completed_at = run.completed_at
        if status in (AssayStatus.completed, AssayStatus.failed) and completed_at is None:
            completed_at = datetime.now(UTC)
        return cls(
            id=run.id,
            policy_version_id=run.policy_version_id,
            user_id=run.user_id,
            name=run.name,
            compat_version=run.compat_version,
            status=status,
            total_jobs=run.total_jobs,
            completed_jobs=completed_jobs,
            failed_jobs=failed_jobs,
            error=run.error,
            created_at=run.created_at,
            started_at=run.started_at,
            completed_at=completed_at,
        )


# --- Helpers ---


async def _job_counts_bulk(session: AsyncSession, run_ids: list[UUID]) -> dict[UUID, tuple[int, int]]:
    """Return {run_id: (completed_jobs, failed_jobs)} for the given run IDs."""
    if not run_ids:
        return {}
    rows = (
        await session.execute(
            select(
                AssayJob.assay_run_id,
                func.count(case((JobRequest.status == JobStatus.completed, 1))).label("completed"),
                func.count(case((JobRequest.status == JobStatus.failed, 1))).label("failed"),
            )
            .select_from(AssayJob)
            .outerjoin(JobRequest, AssayJob.job_id == JobRequest.id)
            .where(col(AssayJob.assay_run_id).in_(run_ids))
            .group_by(AssayJob.assay_run_id)
        )
    ).all()
    return {row.assay_run_id: (row.completed, row.failed) for row in rows}


def _derive_status(run: AssayRun, completed_jobs: int, failed_jobs: int) -> AssayStatus:
    """Derive terminal status from live job counts."""
    if run.status in (AssayStatus.completed, AssayStatus.failed) or run.total_jobs == 0:
        return run.status
    if completed_jobs + failed_jobs >= run.total_jobs:
        return AssayStatus.failed if failed_jobs / run.total_jobs > _FAILURE_THRESHOLD else AssayStatus.completed
    return run.status


async def _materialize_terminal_status(
    session: AsyncSession, runs: list[AssayRun], counts: dict[UUID, tuple[int, int]]
) -> None:
    """Write back terminal status to DB for runs that have finished.

    This materializes the derived status so that the dedup index
    correctly excludes completed/failed runs from active-name checks.
    Must be called with a writable session.
    """
    now = datetime.now(UTC)
    changed = False
    for run in runs:
        if run.status in (AssayStatus.completed, AssayStatus.failed):
            continue
        completed, failed = counts.get(run.id, (0, 0))
        derived = _derive_status(run, completed, failed)
        if derived != run.status:
            run.status = derived
            run.completed_at = now
            changed = True
    if changed:
        await session.commit()


async def _maybe_materialize(run_ids: list[UUID], counts: dict[UUID, tuple[int, int]]) -> None:
    """Opportunistically write back terminal status via a separate writer session.

    Called from read-only GET handlers so that finished runs get materialized
    even if no one calls the explicit /finalize endpoint.  Must bypass the
    context-var session (which is read-only for GET) and open a fresh writer.
    """
    from metta.app_backend.database import _get_session_factory  # noqa: PLC0415

    # Only bother opening a writer session if there's something to update
    pending_ids = [
        rid
        for rid in run_ids
        if rid in counts and sum(counts[rid]) >= 1  # has some finished jobs
    ]
    if not pending_ids:
        return
    factory = _get_session_factory(read_only=False)
    async with factory() as session:
        runs = [(await session.get(AssayRun, rid)) for rid in pending_ids]
        runs = [r for r in runs if r is not None and r.status not in (AssayStatus.completed, AssayStatus.failed)]
        if runs:
            await _materialize_terminal_status(session, runs, counts)


async def _create_episode_jobs(run: AssayRun, missions: list[MissionSpec]) -> list[tuple[UUID | None, str]]:
    """Create JobRequest rows directly in the DB and dispatch to k8s.

    Follows the same pattern as POST /jobs/batch — no HTTP round-trip to ourselves.
    Returns list of (job_id, mission_name).
    """
    from metta.app_backend.episode_runner_images import get_episode_runner_image_for_compat  # noqa: PLC0415
    from metta.app_backend.job_runner.dispatcher import dispatch_job  # noqa: PLC0415

    # Phase 1: create all JobRequest + JobPolicyVersion rows in one transaction
    db_jobs: list[tuple[JobRequest, str]] = []
    async with db_session() as session:
        pv_stmt = (
            select(PolicyVersion, Policy.name)
            .join(Policy, Policy.id == PolicyVersion.policy_id)
            .where(PolicyVersion.id == run.policy_version_id)
        )
        pv_row = (await session.execute(pv_stmt)).one()
        pv, policy_name = pv_row
        s3_key = urlparse(pv.s3_path).path.lstrip("/")
        policy_display_name = f"{policy_name}:v{pv.version}"

        for spec in missions:
            for episode_idx in range(spec.num_episodes):
                env_config = copy.deepcopy(spec.env_config)
                num_agents = env_config.get("game", {}).get("num_agents", 1)
                job_spec = {
                    "env": env_config,
                    "policy_uris": [f"metta://policy/{run.policy_version_id}"],
                    "policy_names": [policy_display_name],
                    "assignments": [0] * num_agents,
                    "seed": episode_idx,
                    "max_steps": spec.max_steps,
                    "episode_tags": {"assay_run_id": str(run.id), "mission_name": spec.mission_name},
                }
                if episode_runner_image := get_episode_runner_image_for_compat(run.compat_version):
                    job_spec["episode_runner_image"] = episode_runner_image
                db_job = JobRequest(
                    job_type=JobType.episode, job=job_spec, user_id=run.user_id, status=JobStatus.pending
                )
                session.add(db_job)
                db_jobs.append((db_job, spec.mission_name))

        await session.flush()
        for db_job, mission_name in db_jobs:
            session.add(JobPolicyVersion(job_id=db_job.id, position=0, policy_version_id=run.policy_version_id))
            session.add(AssayJob(assay_run_id=run.id, job_id=db_job.id, mission_name=mission_name))
        await session.commit()

    # Phase 2: dispatch each job and immediately mark it dispatched so the
    # event processor can transition it through running → completed.
    s3_keys = {0: s3_key}
    pv_ids = {0: run.policy_version_id}
    dispatched_count = 0
    try:
        for db_job, _ in db_jobs:
            await asyncio.to_thread(dispatch_job, db_job, policy_s3_keys=s3_keys, policy_version_ids=pv_ids)
            async with db_session() as session:
                job = await session.get(JobRequest, db_job.id)
                if job is not None and job.status == JobStatus.pending:
                    job.status = JobStatus.dispatched
                    job.dispatched_at = datetime.now(UTC)
                await session.commit()
            dispatched_count += 1
    except Exception as exc:
        logger.exception("Dispatch failed for assay run %s after %d/%d jobs", run.id, dispatched_count, len(db_jobs))
        async with db_session() as session:
            # Mark undispatched jobs as failed so they don't run
            undispatched_ids = [db_job.id for db_job, _ in db_jobs[dispatched_count:]]
            if undispatched_ids:
                for job_id in undispatched_ids:
                    job = await session.get(JobRequest, job_id)
                    if job is not None and job.status == JobStatus.pending:
                        job.status = JobStatus.failed
            failed_run = await session.get(AssayRun, run.id)
            if failed_run is not None:
                failed_run.status = AssayStatus.failed
                failed_run.error = f"Dispatch failed: {exc}"
            if dispatched_count > 0:
                logger.warning(
                    "%d jobs already dispatched for failed run %s — will run to completion",
                    dispatched_count,
                    run.id,
                )
            await session.commit()
        raise

    return [(db_job.id, mission_name) for db_job, mission_name in db_jobs]


def _build_mission_specs(mission_set: str, episodes: int, max_steps: int) -> list[MissionSpec]:
    """Resolve a named mission set into concrete MissionSpec objects."""
    from cogames.diagnose import load_diagnose_missions  # noqa: PLC0415

    missions = load_diagnose_missions(mission_set)
    specs: list[MissionSpec] = []
    for mission in missions:
        env_cfg = mission.make_env()
        env_cfg.game.max_steps = max_steps
        specs.append(
            MissionSpec(
                mission_name=mission.full_name(),
                env_config=env_cfg.model_dump(mode="json"),
                num_episodes=episodes,
                max_steps=max_steps,
            )
        )
    return specs


# --- Router factory ---


@public_api
def create_assay_router() -> APIRouter:
    router = APIRouter(prefix="/assay", tags=["assay"])

    @router.post("/runs", response_model=AssayRunResponse, status_code=201)
    @timed_http_handler
    async def create_assay_run(
        request: CreateAssayRunRequest,
        user: AuthContext = USER_AUTH,
    ) -> AssayRunResponse:
        async with db_session() as session:
            pv = await session.get(PolicyVersion, request.policy_version_id)
            if pv is None:
                raise HTTPException(status_code=404, detail="Policy version not found")
            if not pv.s3_path:
                raise HTTPException(status_code=400, detail="Policy version has no uploaded artifact")
            policy = await session.get(Policy, pv.policy_id)
            if policy is None or policy.user_id != user.id:
                raise HTTPException(status_code=403, detail="You do not own this policy version")

            # Named runs deduplicate via partial unique index.
            # Check existence first for a clear error message; the index
            # catches races on concurrent inserts.
            if request.name is not None:
                exists = (
                    await session.execute(
                        select(AssayRun.id)
                        .where(col(AssayRun.policy_version_id) == request.policy_version_id)
                        .where(col(AssayRun.compat_version) == request.compat_version)
                        .where(col(AssayRun.name) == request.name)
                        .where(col(AssayRun.status) == AssayStatus.pending)
                        .limit(1)
                    )
                ).first()
                if exists:
                    raise HTTPException(status_code=409, detail="Active assay run with this name already exists")

            run = AssayRun(
                policy_version_id=request.policy_version_id,
                user_id=user.id,
                name=request.name,
                compat_version=request.compat_version,
                status=AssayStatus.pending,
                total_jobs=sum(m.num_episodes for m in request.missions),
                started_at=datetime.now(UTC),
            )
            session.add(run)
            try:
                await session.commit()
            except IntegrityError as exc:
                if "idx_assay_runs_dedup" in str(exc):
                    raise HTTPException(
                        status_code=409, detail="Active assay run with this name already exists"
                    ) from None
                raise
            await session.refresh(run)

        try:
            await _create_episode_jobs(run, request.missions)
        except Exception as exc:
            logger.exception("Job creation failed for assay run %s", run.id)
            # Mark the already-committed run as failed so it doesn't block re-submits
            async with db_session() as cleanup_session:
                failed_run = await cleanup_session.get(AssayRun, run.id)
                if failed_run is not None and failed_run.status == AssayStatus.pending:
                    failed_run.status = AssayStatus.failed
                    failed_run.error = f"Job creation failed: {exc}"
                    await cleanup_session.commit()
            raise
        return AssayRunResponse.from_run(run, 0, 0)

    # /runs/submit must be registered before /runs/{run_id} so FastAPI
    # doesn't try to parse "submit" as a UUID path parameter.
    @router.post("/runs/submit", response_model=AssayRunResponse, status_code=201)
    @timed_http_handler
    async def submit_assay_run(request: SubmitAssayRunRequest, user: AuthContext = USER_AUTH) -> AssayRunResponse:
        """Create an assay run by resolving missions from a named mission set.

        This is the UI-friendly alternative to POST /runs which requires
        callers to provide fully-resolved MissionSpec objects.
        """
        missions = await asyncio.to_thread(
            _build_mission_specs, request.mission_set, request.episodes, request.max_steps
        )
        full_request = CreateAssayRunRequest(
            policy_version_id=request.policy_version_id,
            name=request.name,
            compat_version=request.compat_version,
            missions=missions,
        )
        return await create_assay_run(full_request, user)

    @router.get("/runs/{run_id}")
    @timed_http_handler
    async def get_assay_run(
        run_id: UUID,
        session: DbSession,
        user: AuthContext = USER_AUTH,
    ) -> AssayRunResponse:
        run = await session.get(AssayRun, run_id)
        if run is None or run.user_id != user.id:
            raise HTTPException(status_code=404, detail="Assay run not found")
        counts = await _job_counts_bulk(session, [run_id])
        await _maybe_materialize([run_id], counts)
        completed, failed = counts.get(run_id, (0, 0))
        return AssayRunResponse.from_run(run, completed, failed)

    @router.get("/runs")
    @timed_http_handler
    async def list_assay_runs(
        session: DbSession,
        user: AuthContext = USER_AUTH,
        policy_version_id: UUID | None = Query(default=None),
    ) -> list[AssayRunResponse]:
        query = select(AssayRun).where(col(AssayRun.user_id) == user.id).order_by(col(AssayRun.created_at).desc())
        if policy_version_id is not None:
            query = query.where(col(AssayRun.policy_version_id) == policy_version_id)
        runs = list((await session.execute(query)).scalars().all())
        counts = await _job_counts_bulk(session, [r.id for r in runs])
        await _maybe_materialize([r.id for r in runs], counts)
        return [AssayRunResponse.from_run(r, *counts.get(r.id, (0, 0))) for r in runs]

    @router.get("/runs/{run_id}/results", response_model=AssayResultsResponse)
    @timed_http_handler
    async def get_assay_results(
        run_id: UUID,
        session: DbSession,
        user: AuthContext = USER_AUTH,
    ) -> AssayResultsResponse:
        run = await session.get(AssayRun, run_id)
        if run is None or run.user_id != user.id:
            raise HTTPException(status_code=404, detail="Assay run not found")
        counts = await _job_counts_bulk(session, [run_id])
        await _maybe_materialize([run_id], counts)
        completed, failed = counts.get(run_id, (0, 0))
        status = _derive_status(run, completed, failed)
        if status == AssayStatus.pending:
            raise HTTPException(status_code=409, detail="Assay run is still pending")
        return await compute_assay_results(session, run_id, status)

    @router.post("/runs/{run_id}/finalize", response_model=AssayRunResponse)
    @timed_http_handler
    async def finalize_assay_run(
        run_id: UUID,
        session: WriterDbSession,
        user: AuthContext = USER_AUTH,
    ) -> AssayRunResponse:
        """Materialize terminal status for a run whose jobs have all finished.

        Callers (CLI --watch, CI) should POST here after polling shows all jobs done.
        This writes back the derived completed/failed status so the dedup index
        correctly releases the run name for reuse.
        """
        run = await session.get(AssayRun, run_id)
        if run is None or run.user_id != user.id:
            raise HTTPException(status_code=404, detail="Assay run not found")
        counts = await _job_counts_bulk(session, [run_id])
        await _materialize_terminal_status(session, [run], counts)
        completed, failed = counts.get(run_id, (0, 0))
        return AssayRunResponse.from_run(run, completed, failed)

    @router.post("/runs/{run_id}/cancel", response_model=AssayRunResponse)
    @timed_http_handler
    async def cancel_assay_run(
        run_id: UUID,
        session: WriterDbSession,
        user: AuthContext = USER_AUTH,
    ) -> AssayRunResponse:
        """Cancel a pending assay run.

        Transitions the run to failed and bulk-fails all pending and
        dispatched jobs. Best-effort deletes the k8s jobs for any that
        were already dispatched.
        """
        run = await session.get(AssayRun, run_id)
        if run is None or run.user_id != user.id:
            raise HTTPException(status_code=404, detail="Assay run not found")

        counts = await _job_counts_bulk(session, [run_id])
        await _materialize_terminal_status(session, [run], counts)
        if run.status != AssayStatus.pending:
            raise HTTPException(status_code=409, detail=f"Run is already {run.status.value}")

        job_id_subq = (
            select(AssayJob.job_id)
            .where(
                col(AssayJob.assay_run_id) == run_id,
                col(AssayJob.job_id).is_not(None),
            )
            .scalar_subquery()
        )

        # Collect dispatched job IDs before marking them failed so we can
        # best-effort delete the k8s resources afterwards.
        dispatched_rows = (
            await session.execute(
                select(JobRequest.id)
                .where(col(JobRequest.id).in_(job_id_subq))
                .where(col(JobRequest.status) == JobStatus.dispatched)
            )
        ).all()
        dispatched_job_ids = [row[0] for row in dispatched_rows]

        result = await session.execute(
            update(JobRequest)
            .where(col(JobRequest.id).in_(job_id_subq))
            .where(col(JobRequest.status).in_([JobStatus.pending, JobStatus.dispatched]))
            .values(status=JobStatus.failed)
        )
        cancelled_count = result.rowcount

        run.status = AssayStatus.failed
        run.error = f"Cancelled by user ({cancelled_count} jobs cancelled)"
        run.completed_at = datetime.now(UTC)
        await session.commit()

        if dispatched_job_ids:
            asyncio.get_running_loop().run_in_executor(None, _delete_k8s_jobs_best_effort, dispatched_job_ids)

        counts = await _job_counts_bulk(session, [run_id])
        completed, failed = counts.get(run_id, (0, 0))
        return AssayRunResponse.from_run(run, completed, failed)

    return router


def _delete_k8s_jobs_best_effort(job_ids: list[UUID]) -> None:
    try:
        from metta.app_backend.job_runner.config import get_dispatch_config  # noqa: PLC0415
        from metta.app_backend.job_runner.dispatcher import get_k8s_client  # noqa: PLC0415

        batch_v1 = get_k8s_client()
        cfg = get_dispatch_config()
    except Exception:
        logger.warning("Best-effort k8s job cleanup failed during cancel", exc_info=True)
        return
    for job_id in job_ids:
        try:
            job_name = f"job-{job_id.hex[:8]}"
            batch_v1.delete_namespaced_job(name=job_name, namespace=cfg.JOB_NAMESPACE, propagation_policy="Background")
        except Exception:
            logger.warning("Failed to delete k8s job %s during cancel", job_id, exc_info=True)
