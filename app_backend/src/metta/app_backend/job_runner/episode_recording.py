import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from metta.app_backend.models.episodes import EpisodeJob
from metta.app_backend.models.job_request import JobRequestUpdate, JobStatus
from metta.app_backend.otel.job_metrics import get_job_metrics
from metta.app_backend.queries.job_queries import (
    get_job,
    get_job_policy_version_ids,
    record_episode_direct,
    update_job,
)
from mettagrid.runner.types import EpisodeJobSummary, PureSingleEpisodeResult
from mettagrid.util.file import http_url

logger = logging.getLogger(__name__)


def _stats_with_top_level_agent_metrics(results: PureSingleEpisodeResult) -> dict[str, Any]:
    return {
        "game": dict(results.stats["game"]),
        "agent": [
            {
                **agent_stats,
                "reward": float(results.rewards[agent_id]),
                "action_timeout": float(results.action_timeouts[agent_id]),
            }
            for agent_id, agent_stats in enumerate(results.stats["agent"])
        ],
    }


def record_job_episode(
    job_id: uuid.UUID,
    job: EpisodeJobSummary,
    results: PureSingleEpisodeResult,
    engine: Engine,
    result_data: dict[str, Any] | None = None,
    replay_uri: str | None = None,
) -> uuid.UUID:
    policy_version_ids = get_job_policy_version_ids(engine, job_id)
    if len(policy_version_ids) != len(job.policy_uris):
        raise ValueError(
            f"Job {job_id} has {len(policy_version_ids)} stored policy versions for {len(job.policy_uris)} policy URIs"
        )
    episode_tags = {"job_id": str(job_id), **job.episode_tags}
    episode_id = uuid.uuid4()

    agent_metrics: list[tuple[int, str, float]] = []
    stats = _stats_with_top_level_agent_metrics(results)
    for agent_id, _assignment in enumerate(job.assignments):
        for metric_name, metric_value in stats["agent"][agent_id].items():
            agent_metrics.append((agent_id, metric_name, metric_value))

    attributes = {
        "stats": stats,
        "steps": results.steps,
    }

    record_episode_direct(
        engine,
        episode_id=episode_id,
        job_id=job_id,
        episode_tags=episode_tags,
        policy_version_ids=policy_version_ids,
        replay_uri=http_url(replay_uri) if replay_uri else None,
        assignments=job.assignments,
        agent_metrics=agent_metrics,
        attributes=attributes,
    )

    get_job_metrics().record_episode_length(results.steps, job_type="episode")

    final_result = {**(result_data or {}), "episode_id": str(episode_id)}
    update_job(engine, job_id, JobRequestUpdate(result=final_result))
    logger.info(f"Recorded episode {episode_id} for job {job_id}")
    return episode_id


def _get_recorded_episode_id(engine: Engine, job_id: uuid.UUID) -> uuid.UUID | None:
    with Session(engine) as session:
        episode_job = session.exec(select(EpisodeJob).where(EpisodeJob.job_id == job_id)).first()
    return None if episode_job is None else episode_job.episode_id


def finalize_successful_episode_job(
    job_id: uuid.UUID,
    results: PureSingleEpisodeResult,
    engine: Engine,
    result_data: dict[str, Any] | None = None,
    replay_uri: str | None = None,
) -> uuid.UUID:
    episode_id = _get_recorded_episode_id(engine, job_id)
    if episode_id is None:
        job_request = get_job(engine, job_id)
        if job_request is None:
            raise ValueError(f"Job {job_id} not found")
        episode_id = record_job_episode(
            job_id,
            EpisodeJobSummary.model_validate(job_request.job),
            results,
            engine,
            result_data=result_data,
            replay_uri=replay_uri,
        )

    update_job(
        engine,
        job_id,
        JobRequestUpdate(
            status=JobStatus.completed,
            completed_at=datetime.now(UTC),
        ),
    )
    return episode_id
