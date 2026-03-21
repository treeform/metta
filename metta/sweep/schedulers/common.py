from __future__ import annotations

import logging
from typing import Any, Protocol

from metta.adaptive.models import JobDefinition, JobStatus, RunInfo
from metta.adaptive.utils import create_eval_job, create_training_job

TERMINAL_STATUSES = frozenset({JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.STALE})


class SchedulerConfig(Protocol):
    experiment_id: str
    recipe_module: str
    train_entrypoint: str
    eval_entrypoint: str
    base_overrides: dict[str, Any]
    eval_overrides: dict[str, Any]
    stats_server_uri: str | None
    gpus: int
    nodes: int
    sweep_config_hash: str | None


def extract_suggestion(run: RunInfo) -> dict[str, Any] | None:
    if not isinstance(run.summary, dict):
        return None

    suggestion = run.summary.get("sweep/suggestion")
    if isinstance(suggestion, dict):
        return dict(suggestion)

    prefix = "sweep/suggestion."
    flattened = {
        key[len(prefix) :]: value
        for key, value in run.summary.items()
        if isinstance(key, str) and key.startswith(prefix)
    }
    return flattened or None


def filter_runs(
    runs: list[RunInfo],
    sweep_config_hash: str | None,
    *,
    logger: logging.Logger,
    scheduler_name: str,
) -> list[RunInfo]:
    if not sweep_config_hash:
        return runs

    filtered = [run for run in runs if (run.summary or {}).get("sweep/config_hash") == sweep_config_hash]
    skipped = len(runs) - len(filtered)
    if skipped:
        logger.debug("[%s] Skipping %d run(s) with mismatched sweep config hash", scheduler_name, skipped)
    return filtered


def build_eval_job(config: SchedulerConfig, run_id: str) -> JobDefinition:
    return create_eval_job(
        run_id=run_id,
        experiment_id=config.experiment_id,
        recipe_module=config.recipe_module,
        eval_entrypoint=config.eval_entrypoint,
        stats_server_uri=config.stats_server_uri,
        eval_overrides=config.eval_overrides,
    )


def build_training_job(config: SchedulerConfig, run_id: str, suggestion: dict[str, Any]) -> JobDefinition:
    job = create_training_job(
        run_id=run_id,
        experiment_id=config.experiment_id,
        recipe_module=config.recipe_module,
        train_entrypoint=config.train_entrypoint,
        gpus=config.gpus,
        nodes=config.nodes,
        stats_server_uri=config.stats_server_uri,
        train_overrides={**config.base_overrides, **suggestion},
    )
    job.metadata["sweep/suggestion"] = dict(suggestion)
    if config.sweep_config_hash:
        job.metadata["sweep/config_hash"] = config.sweep_config_hash
    return job
