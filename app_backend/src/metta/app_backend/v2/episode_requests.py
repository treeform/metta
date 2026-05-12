import asyncio
import copy
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel
from sqlmodel import select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false, reportAssignmentType=false
# SQLModel query fields are typed as plain Python values, which causes false positives
# on join()/where()/order_by()/in_() expressions in query-heavy modules.
from metta.app_backend.clients.stats_client import StatsClient
from metta.app_backend.database import db_session
from metta.app_backend.models.episodes import Episode, EpisodeJob, EpisodePolicy, EpisodePolicyMetric
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest, JobRequestCreate, JobStatus, JobType
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.tournament.settings import settings
from metta.app_backend.v2.models import (
    EpisodeRequest,
    EpisodeRequestPolicy,
    EpisodeRequestStatus,
)


class EpisodeRequestRuntime(BaseModel):
    policy_version_ids: list[UUID]
    job_id: UUID | None
    episode_id: UUID | None
    replay_url: str | None
    status: EpisodeRequestStatus
    scores: list["EpisodeRequestScore"]


class EpisodeRequestScore(BaseModel):
    policy_version_id: UUID
    score: float


class PendingEpisodeJobSpec(BaseModel):
    request_id: UUID
    job_type: JobType
    job: dict[str, Any]


def rollup_episode_request_status(job_status: JobStatus | None) -> EpisodeRequestStatus:
    if job_status is None:
        return EpisodeRequestStatus.pending
    if job_status == JobStatus.pending:
        return EpisodeRequestStatus.pending
    if job_status == JobStatus.dispatched:
        return EpisodeRequestStatus.submitted
    if job_status == JobStatus.running:
        return EpisodeRequestStatus.running
    if job_status == JobStatus.failed:
        return EpisodeRequestStatus.failed
    if job_status == JobStatus.completed:
        return EpisodeRequestStatus.completed
    raise AssertionError(f"unsupported job status: {job_status}")


def validate_assignments(
    *,
    policy_version_ids: list[UUID],
    assignments: list[int] | None,
    num_agents: int,
) -> list[int]:
    if not policy_version_ids:
        raise HTTPException(status_code=400, detail="policy_version_ids must be non-empty")

    if len(policy_version_ids) == 1 and assignments is None:
        return [0] * num_agents

    if assignments is None:
        raise HTTPException(status_code=400, detail="assignments is required when multiple policy_version_ids are set")

    if len(assignments) != num_agents:
        raise HTTPException(status_code=400, detail=f"assignments must contain exactly {num_agents} entries")

    max_policy_index = len(policy_version_ids) - 1
    for assignment in assignments:
        if assignment < 0 or assignment > max_policy_index:
            raise HTTPException(
                status_code=400,
                detail=f"assignment index {assignment} is out of range for {len(policy_version_ids)} policy versions",
            )

    return assignments


def compact_assigned_policy_versions(
    *,
    policy_version_ids: list[UUID],
    assignments: list[int],
) -> tuple[list[UUID], list[int]]:
    active_positions = sorted(set(assignments))
    assert active_positions, "assignments must reference at least one policy"
    position_remap = {position: compact_position for compact_position, position in enumerate(active_positions)}
    return [policy_version_ids[position] for position in active_positions], [
        position_remap[assignment] for assignment in assignments
    ]


def build_coworld_episode_job_spec(
    *,
    coworld_id: str,
    game_config: dict[str, Any],
    policy_version_ids: list[UUID],
    assignments: list[int],
    episode_tags: dict[str, str],
) -> dict[str, Any]:
    player_policy_version_ids = [policy_version_ids[assignment] for assignment in assignments]
    return {
        "coworld_id": coworld_id,
        "game_config": copy.deepcopy(game_config),
        "policy_version_ids": [str(policy_version_id) for policy_version_id in player_policy_version_ids],
        "episode_tags": episode_tags,
    }


def _resolve_episode_request_status(
    ep_request: EpisodeRequest,
    *,
    job_by_id: dict[UUID, JobRequest],
) -> EpisodeRequestStatus:
    if ep_request.job_request_id is None:
        return EpisodeRequestStatus.pending
    job_status = None
    if ep_request.job_request_id in job_by_id:
        job_status = job_by_id[ep_request.job_request_id].status
    return rollup_episode_request_status(job_status)


async def _load_pending_episode_request_specs(
    request_ids: list[UUID],
) -> list[PendingEpisodeJobSpec]:
    async with db_session(read_only=True) as session:
        request_rows = (
            (await session.execute(select(EpisodeRequest).where(EpisodeRequest.id.in_(request_ids)))).scalars().all()
        )
        policy_links = (
            (
                await session.execute(
                    select(EpisodeRequestPolicy)
                    .where(EpisodeRequestPolicy.episode_request_id.in_(request_ids))
                    .order_by(EpisodeRequestPolicy.episode_request_id, EpisodeRequestPolicy.position)
                )
            )
            .scalars()
            .all()
        )

    policy_version_ids_by_request: dict[UUID, list[UUID]] = {}
    for policy_link in policy_links:
        policy_version_ids_by_request.setdefault(policy_link.episode_request_id, []).append(
            policy_link.policy_version_id
        )

    request_by_id = {ep_request.id: ep_request for ep_request in request_rows}
    pending_specs: list[PendingEpisodeJobSpec] = []
    for request_id in request_ids:
        ep_request = request_by_id.get(request_id)
        if ep_request is None or ep_request.job_request_id is not None:
            continue
        policy_version_ids = policy_version_ids_by_request.get(request_id, [])
        assert policy_version_ids, f"EpisodeRequest {request_id} is missing policy versions"
        assert ep_request.seed is not None, f"EpisodeRequest {request_id} is missing seed"
        assert ep_request.coworld_id is not None, f"EpisodeRequest {request_id} is missing coworld_id"
        assert ep_request.game_config is not None, f"EpisodeRequest {request_id} is missing game_config"
        pending_specs.append(
            PendingEpisodeJobSpec(
                request_id=request_id,
                job_type=JobType.coworld_episode,
                job=build_coworld_episode_job_spec(
                    coworld_id=ep_request.coworld_id,
                    game_config=ep_request.game_config,
                    policy_version_ids=policy_version_ids,
                    assignments=ep_request.assignments,
                    episode_tags=ep_request.episode_tags,
                ),
            )
        )
    return pending_specs


def episode_request_idempotency_key(request_id: UUID) -> str:
    return f"v2:episode-request:{request_id}"


async def submit_episode_jobs(request_specs: list[PendingEpisodeJobSpec]) -> list[UUID]:
    if not request_specs:
        return []
    stats_client = StatsClient(settings.STATS_SERVER_URI, machine_token=settings.MACHINE_TOKEN)
    try:
        return await asyncio.to_thread(
            stats_client.create_jobs,
            [
                JobRequestCreate(
                    job_type=spec.job_type,
                    job=spec.job,
                    idempotency_key=episode_request_idempotency_key(spec.request_id),
                )
                for spec in request_specs
            ],
        )
    finally:
        stats_client.close()


async def dispatch_episode_requests(request_ids: list[UUID]) -> None:
    request_specs = await _load_pending_episode_request_specs(request_ids)
    if not request_specs:
        return

    job_ids = await submit_episode_jobs(request_specs)

    async with db_session() as session:
        ep_requests = (
            await session.execute(
                select(EpisodeRequest).where(EpisodeRequest.id.in_([spec.request_id for spec in request_specs]))
            )
        ).scalars()
        ep_request_by_id = {ep_request.id: ep_request for ep_request in ep_requests}
        for spec, job_id in zip(request_specs, job_ids, strict=True):
            ep_request = ep_request_by_id.get(spec.request_id)
            assert ep_request is not None, f"EpisodeRequest {spec.request_id} disappeared before job assignment"
            if ep_request.job_request_id is None:
                ep_request.job_request_id = job_id
        await session.commit()


async def resolve_episode_request_runtimes(
    request_ids: list[UUID],
    *,
    ep_requests: list[EpisodeRequest] | None = None,
    policy_version_ids_by_request: dict[UUID, list[UUID]] | None = None,
) -> dict[UUID, EpisodeRequestRuntime]:
    if not request_ids:
        return {}

    async with db_session(read_only=True) as session:
        resolved_policy_version_ids_by_request = policy_version_ids_by_request
        if resolved_policy_version_ids_by_request is None:
            policy_links = (
                (
                    await session.execute(
                        select(EpisodeRequestPolicy)
                        .where(EpisodeRequestPolicy.episode_request_id.in_(request_ids))
                        .order_by(EpisodeRequestPolicy.episode_request_id, EpisodeRequestPolicy.position)
                    )
                )
                .scalars()
                .all()
            )
            resolved_policy_version_ids_by_request = {}
            for policy_link in policy_links:
                resolved_policy_version_ids_by_request.setdefault(policy_link.episode_request_id, []).append(
                    policy_link.policy_version_id
                )

        resolved_ep_requests = ep_requests
        if resolved_ep_requests is None:
            resolved_ep_requests = (
                (await session.execute(select(EpisodeRequest).where(EpisodeRequest.id.in_(request_ids))))
                .scalars()
                .all()
            )

        job_request_ids = [r.job_request_id for r in resolved_ep_requests if r.job_request_id is not None]
        job_by_id: dict[UUID, JobRequest] = {}
        if job_request_ids:
            jobs = (await session.execute(select(JobRequest).where(JobRequest.id.in_(job_request_ids)))).scalars().all()
            job_by_id = {j.id: j for j in jobs}

        episode_rows: list[Any] = []
        score_rows: list[Any] = []
        if job_request_ids:
            episode_rows = (
                await session.execute(
                    select(EpisodeJob.job_id, Episode)
                    .join(Episode, Episode.id == EpisodeJob.episode_id)
                    .where(EpisodeJob.job_id.in_(job_request_ids))
                )
            ).all()
            score_rows = (
                await session.execute(
                    select(
                        EpisodeJob.job_id,
                        JobPolicyVersion.position,
                        EpisodePolicy.policy_version_id,
                        EpisodePolicyMetric.value,
                        EpisodePolicy.num_agents,
                    )
                    .join(Episode, Episode.id == EpisodeJob.episode_id)
                    .join(EpisodePolicy, EpisodePolicy.episode_id == Episode.id)
                    .join(
                        JobPolicyVersion,
                        (JobPolicyVersion.job_id == EpisodeJob.job_id)
                        & (JobPolicyVersion.policy_version_id == EpisodePolicy.policy_version_id),
                    )
                    .join(PolicyVersion, PolicyVersion.id == EpisodePolicy.policy_version_id)
                    .join(
                        EpisodePolicyMetric,
                        (EpisodePolicyMetric.episode_internal_id == Episode.internal_id)
                        & (EpisodePolicyMetric.pv_internal_id == PolicyVersion.internal_id)
                        & (EpisodePolicyMetric.metric_name == "reward"),
                    )
                    .where(EpisodeJob.job_id.in_(job_request_ids))
                    .order_by(EpisodeJob.job_id, JobPolicyVersion.position)
                )
            ).all()

    episode_by_job_id = {job_id: episode for job_id, episode in episode_rows}
    scores_by_job_id: dict[UUID, list[EpisodeRequestScore]] = {}
    for job_id, _position, policy_version_id, reward_sum, num_agents in score_rows:
        scores_by_job_id.setdefault(job_id, []).append(
            EpisodeRequestScore(policy_version_id=policy_version_id, score=reward_sum / num_agents)
        )
    runtime_by_request: dict[UUID, EpisodeRequestRuntime] = {}
    for ep_request in resolved_ep_requests:
        episode_id = None
        replay_url = None
        scores: list[EpisodeRequestScore] = []
        if ep_request.job_request_id is not None:
            episode = episode_by_job_id.get(ep_request.job_request_id)
            if episode is not None:
                episode_id = episode.id
                replay_url = episode.replay_url
            job = job_by_id.get(ep_request.job_request_id)
            if episode is not None and job is not None and job.status == JobStatus.completed:
                scores = scores_by_job_id.get(ep_request.job_request_id, [])

        runtime_by_request[ep_request.id] = EpisodeRequestRuntime(
            policy_version_ids=resolved_policy_version_ids_by_request.get(ep_request.id, []),
            job_id=ep_request.job_request_id,
            episode_id=episode_id,
            replay_url=replay_url,
            status=_resolve_episode_request_status(ep_request, job_by_id=job_by_id),
            scores=scores,
        )

    return runtime_by_request
