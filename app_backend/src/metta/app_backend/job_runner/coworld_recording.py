from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine

from cogames.coworld.schema_validation import validate_json_schema
from metta.app_backend.models.job_request import JobRequestUpdate, JobStatus
from metta.app_backend.otel.job_metrics import get_job_metrics
from metta.app_backend.queries.job_queries import get_job, get_job_policy_version_ids, record_episode_direct, update_job
from mettagrid.util.file import http_url


def finalize_successful_coworld_episode_job(
    job_id: uuid.UUID,
    results: dict[str, Any],
    engine: Engine,
    result_data: dict[str, Any] | None = None,
    replay_uri: str | None = None,
) -> uuid.UUID:
    job_request = get_job(engine, job_id)
    if job_request is None:
        raise ValueError(f"Job {job_id} not found")
    job = job_request.job
    validate_json_schema(results, job["manifest"]["game"]["results_schema"])

    policy_version_ids = get_job_policy_version_ids(engine, job_id)
    scores = [float(score) for score in results["scores"]]
    if len(scores) != len(policy_version_ids):
        raise ValueError(
            f"Job {job_id} results contain {len(scores)} scores for {len(policy_version_ids)} stored policy versions"
        )
    assignments = list(range(len(policy_version_ids)))
    agent_metrics = [(position, "reward", scores[position]) for position in assignments]
    episode_id = uuid.uuid4()
    episode_tags = {
        "job_id": str(job_id),
        "coworld_id": str(job["coworld_id"]),
        **job.get("episode_tags", {}),
    }
    steps = int(results.get("ticks", 0))

    record_episode_direct(
        engine,
        episode_id=episode_id,
        job_id=job_id,
        episode_tags=episode_tags,
        policy_version_ids=policy_version_ids,
        replay_uri=http_url(replay_uri) if replay_uri else None,
        assignments=assignments,
        agent_metrics=agent_metrics,
        attributes={
            "coworld": {
                "coworld_id": job["coworld_id"],
                "players": len(policy_version_ids),
                "results": results,
            },
            "steps": steps,
        },
    )
    get_job_metrics().record_episode_length(steps, job_type="coworld_episode")
    update_job(
        engine,
        job_id,
        JobRequestUpdate(
            status=JobStatus.completed,
            completed_at=datetime.now(UTC),
            result={**(result_data or {}), "episode_id": str(episode_id)},
        ),
    )
    return episode_id
