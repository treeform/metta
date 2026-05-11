import asyncio
import copy
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false, reportAssignmentType=false
# SQLModel query fields are typed as plain Python values, which causes false positives
# on join()/where()/order_by()/in_() expressions in query-heavy modules.
from metta.app_backend.auth import AuthContext, can_access_team_routes
from metta.app_backend.clients.stats_client import StatsClient
from metta.app_backend.database import db_session
from metta.app_backend.episode_runner_images import get_episode_runner_image_for_compat
from metta.app_backend.models.episodes import Episode, EpisodeJob, EpisodePolicy, EpisodePolicyMetric
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest, JobRequestCreate, JobStatus, JobType
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.tournament.settings import settings
from metta.app_backend.v2.models import (
    POSTGRES_INT32_MAX,
    POSTGRES_INT32_MIN,
    EpisodeRequest,
    EpisodeRequestPolicy,
    EpisodeRequestStatus,
    Mod,
    ModEnvConfig,
    ModId,
)
from metta.common.compat_version import get_compat_version
from mettagrid.config.any_env_config import resolve_env_config_type


class V2CreateEpisodeRequestRequest(BaseModel):
    mod_id: ModId
    policy_version_ids: list[UUID]
    assignments: list[int] | None = None
    requested_seed: int | None = Field(default=None, ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
    num_episodes: int = Field(default=1, gt=0)
    max_steps: int | None = Field(default=None, gt=0)
    notes: str | None = None


class EpisodeRequestRuntime(BaseModel):
    policy_version_ids: list[UUID]
    job_id: UUID | None
    episode_id: UUID | None
    status: EpisodeRequestStatus
    scores: list["EpisodeRequestScore"]


class EpisodeRequestScore(BaseModel):
    policy_version_id: UUID
    score: float


class CoworldEpisodeEnvConfig(BaseModel):
    coworld_id: str
    game_config: dict[str, Any]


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


def build_episode_job_spec(
    *,
    env_config: MettagridEnvConfig,
    policy_version_ids: list[UUID],
    seed: int,
    assignments: list[int],
    episode_tags: dict[str, str],
    max_steps: int | None = None,
) -> dict[str, Any]:
    if env_config.game_engine == "coworld":
        coworld_config = CoworldEpisodeEnvConfig.model_validate(env_config.config)
        player_policy_version_ids = [policy_version_ids[assignment] for assignment in assignments]
        job_spec: dict[str, Any] = {
            "coworld_id": coworld_config.coworld_id,
            "game_config": copy.deepcopy(coworld_config.game_config),
            "policy_version_ids": player_policy_version_ids,
            "episode_tags": episode_tags,
        }
        return job_spec

    active_policy_version_ids, compact_assignments = compact_assigned_policy_versions(
        policy_version_ids=policy_version_ids,
        assignments=assignments,
    )
    job_spec: dict[str, Any] = {
        "env": copy.deepcopy(env_config.config),
        "policy_uris": [f"metta://policy/{pv_id}" for pv_id in active_policy_version_ids],
        "assignments": compact_assignments,
        "seed": seed,
        "episode_tags": episode_tags,
        "game_engine": env_config.game_engine,
    }
    if max_steps is not None:
        env_type = resolve_env_config_type(job_spec["env"])
        env_type.set_max_steps(job_spec["env"], max_steps)
    if episode_runner_image := get_episode_runner_image_for_compat(env_config.compat_version):
        job_spec["episode_runner_image"] = episode_runner_image
    return job_spec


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
            await session.execute(
                select(EpisodeRequest, MettagridEnvConfig)
                .join(MettagridEnvConfig, MettagridEnvConfig.id == EpisodeRequest.env_config_id)
                .where(EpisodeRequest.id.in_(request_ids))
            )
        ).all()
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

    env_config_by_request = {ep_request.id: env_config for ep_request, env_config in request_rows}
    policy_version_ids_by_request: dict[UUID, list[UUID]] = {}
    for policy_link in policy_links:
        policy_version_ids_by_request.setdefault(policy_link.episode_request_id, []).append(
            policy_link.policy_version_id
        )

    request_by_id = {ep_request.id: ep_request for ep_request, _ in request_rows}
    pending_specs: list[PendingEpisodeJobSpec] = []
    for request_id in request_ids:
        ep_request = request_by_id.get(request_id)
        if ep_request is None or ep_request.job_request_id is not None:
            continue
        policy_version_ids = policy_version_ids_by_request.get(request_id, [])
        assert policy_version_ids, f"EpisodeRequest {request_id} is missing policy versions"
        assert ep_request.seed is not None, f"EpisodeRequest {request_id} is missing seed"
        env_config = env_config_by_request[request_id]
        pending_specs.append(
            PendingEpisodeJobSpec(
                request_id=request_id,
                job_type=JobType.coworld_episode if env_config.game_engine == "coworld" else JobType.episode,
                job=build_episode_job_spec(
                    env_config=env_config,
                    policy_version_ids=policy_version_ids,
                    seed=ep_request.seed,
                    assignments=ep_request.assignments,
                    episode_tags=ep_request.episode_tags,
                    max_steps=ep_request.max_steps,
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


async def create_user_episode_requests(
    request: V2CreateEpisodeRequestRequest,
    user: AuthContext,
) -> list[EpisodeRequest]:
    compat_version = get_compat_version()
    async with db_session(read_only=True) as session:
        mod = (await session.execute(select(Mod).where(Mod.mod_id == request.mod_id))).scalar_one_or_none()
        if mod is None:
            raise HTTPException(status_code=404, detail=f"Mod {request.mod_id} not found")

        env_config_stmt = (
            select(MettagridEnvConfig)
            .join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
            .where(ModEnvConfig.mod_id == mod.id)
            .where(MettagridEnvConfig.compat_version == compat_version)
        )
        env_configs = (await session.execute(env_config_stmt)).scalars().all()
        if not env_configs:
            raise HTTPException(
                status_code=404,
                detail=f"Mod {request.mod_id} has no env_config for compat_version {compat_version}",
            )
        if len(env_configs) > 1:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Mod {request.mod_id} has multiple env_configs for compat_version {compat_version}; "
                    "schedule a round or use a mod with one env_config"
                ),
            )
        env_config = env_configs[0]

        num_agents = env_config.effective_num_agents()
        assignments = validate_assignments(
            policy_version_ids=request.policy_version_ids,
            assignments=request.assignments,
            num_agents=num_agents,
        )

        policy_rows = (
            await session.execute(
                select(PolicyVersion, Policy)
                .join(Policy, Policy.id == PolicyVersion.policy_id)
                .where(PolicyVersion.id.in_(request.policy_version_ids))
            )
        ).all()
        policy_by_id = {policy_version.id: (policy_version, policy) for policy_version, policy in policy_rows}
        missing_policy_ids = [
            str(policy_version_id)
            for policy_version_id in request.policy_version_ids
            if policy_version_id not in policy_by_id
        ]
        if missing_policy_ids:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown policy_version_ids: {', '.join(missing_policy_ids)}",
            )

        ordered_policies = [policy_by_id[policy_version_id] for policy_version_id in request.policy_version_ids]
        if not can_access_team_routes(user):
            if user.is_player:
                assert user.subject_id is not None, "player principals must carry subject_id"
                player_id = PlayerId.validate(user.subject_id)
                for policy_version, _ in ordered_policies:
                    if policy_version.player_id != player_id:
                        raise HTTPException(
                            status_code=403,
                            detail=f"Policy version {policy_version.id} is not assigned to authenticated player",
                        )
            else:
                for policy_version, policy in ordered_policies:
                    if policy.user_id != user.id:
                        raise HTTPException(status_code=403, detail=f"Policy version {policy_version.id} is not yours")
        for policy_version, _ in ordered_policies:
            if env_config.game_engine == "coworld":
                if policy_version.container_image_id is None:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Policy version {policy_version.id} has no container_image_id",
                    )
            elif not policy_version.s3_path:
                raise HTTPException(status_code=400, detail=f"Policy version {policy_version.id} has no s3_path")
        mod_internal_id = mod.id
        env_config_internal_id = env_config.id

    seeds = [(request.requested_seed or 0) + episode_index for episode_index in range(request.num_episodes)]

    async with db_session() as session:
        episode_requests: list[EpisodeRequest] = []
        for episode_index, seed in enumerate(seeds):
            ep_request = EpisodeRequest(
                pool_id=None,
                mod_id=mod_internal_id,
                env_config_id=env_config_internal_id,
                requester_user_id=user.id,
                job_index=episode_index,
                assignments=assignments,
                seed=seed,
                max_steps=request.max_steps,
                episode_tags={},
            )
            session.add(ep_request)
            episode_requests.append(ep_request)

        await session.flush()

        for ep_request in episode_requests:
            for position, policy_version_id in enumerate(request.policy_version_ids):
                session.add(
                    EpisodeRequestPolicy(
                        episode_request_id=ep_request.id,
                        position=position,
                        policy_version_id=policy_version_id,
                    )
                )

        await session.commit()

    await dispatch_episode_requests([ep_request.id for ep_request in episode_requests])
    return episode_requests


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
        scores: list[EpisodeRequestScore] = []
        if ep_request.job_request_id is not None:
            episode = episode_by_job_id.get(ep_request.job_request_id)
            if episode is not None:
                episode_id = episode.id
            job = job_by_id.get(ep_request.job_request_id)
            if episode is not None and job is not None and job.status == JobStatus.completed:
                scores = scores_by_job_id.get(ep_request.job_request_id, [])

        runtime_by_request[ep_request.id] = EpisodeRequestRuntime(
            policy_version_ids=resolved_policy_version_ids_by_request.get(ep_request.id, []),
            job_id=ep_request.job_request_id,
            episode_id=episode_id,
            status=_resolve_episode_request_status(ep_request, job_by_id=job_by_id),
            scores=scores,
        )

    return runtime_by_request
