"""Grid-search scheduler for categorical parameter sweeps."""

from __future__ import annotations

import itertools
import logging
from typing import Any

from pydantic import Field

from metta.adaptive.models import JobDefinition, JobStatus, RunInfo
from metta.adaptive.utils import generate_run_id
from metta.sweep.parameter_config import CategoricalParameterConfig
from metta.sweep.schedulers.common import (
    TERMINAL_STATUSES,
    build_eval_job,
    build_training_job,
    extract_suggestion,
    filter_runs,
)
from metta.sweep.schedulers.state import SchedulerState
from mettagrid.base_config import Config

logger = logging.getLogger(__name__)


class GridSearchSchedulerConfig(Config):
    """Configuration for the grid-search scheduler."""

    recipe_module: str = "recipes.experiment.arena"
    train_entrypoint: str = "train"
    eval_entrypoint: str = "evaluate"
    base_overrides: dict[str, Any] = Field(default_factory=dict)
    eval_overrides: dict[str, Any] = Field(default_factory=dict)
    stats_server_uri: str | None = None
    gpus: int = 1
    nodes: int = 1
    experiment_id: str = "grid_search"
    max_trials: int | None = None
    max_concurrent_evals: int | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    sweep_config_hash: str | None = None


class GridSearchScheduler:
    """Scheduler that enumerates a fixed grid of categorical suggestions."""

    def __init__(self, config: GridSearchSchedulerConfig):
        self.config = config
        self.state = SchedulerState()
        self._grid = self._cartesian_product(self._flatten_dims(config.parameters))
        self._dim_names = list(self._grid[0]) if self._grid else []
        logger.info("[GridSearchScheduler] Initialized with grid size=%s", len(self._grid))

    def schedule(self, runs: list[RunInfo], available_training_slots: int) -> list[JobDefinition]:
        runs = filter_runs(
            runs,
            self.config.sweep_config_hash,
            logger=logger,
            scheduler_name="GridSearchScheduler",
        )
        self.state.refresh(runs)

        jobs = self._schedule_evals(runs)
        remaining_capacity = max(0, available_training_slots)
        if remaining_capacity <= 0:
            return jobs

        target_total = (
            len(self._grid) if self.config.max_trials is None else min(self.config.max_trials, len(self._grid))
        )
        used_keys = self._collect_used_suggestion_keys(runs)
        remaining_to_create = target_total - min(len(used_keys), target_total)
        if remaining_to_create <= 0:
            return jobs

        to_launch = min(remaining_capacity, remaining_to_create)
        next_trial_num = len(self.state.known_run_ids(runs)) + 1
        for suggestion in self._next_suggestions(used_keys, to_launch):
            run_id = generate_run_id(self.config.experiment_id, next_trial_num)
            jobs.append(build_training_job(self.config, run_id, suggestion))
            self.state.mark_training_scheduled(run_id, suggestion)
            next_trial_num += 1
            logger.info("[GridSearchScheduler] Scheduling training %s", run_id)

        return jobs

    def is_experiment_complete(self, runs: list[RunInfo]) -> bool:
        runs = filter_runs(
            runs,
            self.config.sweep_config_hash,
            logger=logger,
            scheduler_name="GridSearchScheduler",
        )
        target = len(self._grid) if self.config.max_trials is None else min(self.config.max_trials, len(self._grid))
        finished = [run for run in runs if run.status in TERMINAL_STATUSES]
        if len(finished) < target:
            return False

        completed = [run for run in runs if run.status == JobStatus.COMPLETED]
        logger.info(
            "[GridSearchScheduler] Experiment complete! %s/%s trials finished (%s successful)",
            len(finished),
            target,
            len(completed),
        )
        return True

    def _schedule_evals(self, runs: list[RunInfo]) -> list[JobDefinition]:
        eval_candidates = [run for run in runs if run.status == JobStatus.TRAINING_DONE_NO_EVAL]
        eval_capacity = self.state.eval_capacity(self.config.max_concurrent_evals)
        if eval_capacity == 0:
            return []

        if eval_capacity is not None:
            eval_candidates = eval_candidates[:eval_capacity]

        jobs = [build_eval_job(self.config, run.run_id) for run in eval_candidates]
        for run in eval_candidates:
            self.state.mark_eval_scheduled(run.run_id)
            logger.info("[GridSearchScheduler] Scheduling evaluation for %s", run.run_id)
        return jobs

    def _collect_used_suggestion_keys(self, runs: list[RunInfo]) -> set[tuple[Any, ...]]:
        keys = set()
        for run in runs:
            suggestion = extract_suggestion(run)
            if suggestion:
                keys.add(self._suggestion_key(suggestion))
        for suggestion in self.state.in_flight_suggestions(runs).values():
            keys.add(self._suggestion_key(suggestion))
        return keys

    def _next_suggestions(self, used_keys: set[tuple[Any, ...]], limit: int) -> list[dict[str, Any]]:
        suggestions: list[dict[str, Any]] = []
        for suggestion in self._grid:
            if len(suggestions) >= limit:
                break
            if self._suggestion_key(suggestion) in used_keys:
                continue
            suggestions.append(suggestion)
        return suggestions

    def _suggestion_key(self, suggestion: dict[str, Any]) -> tuple[Any, ...]:
        return tuple(suggestion.get(name) for name in self._dim_names)

    def _flatten_dims(self, params: dict[str, Any], prefix: str = "") -> dict[str, list[Any]]:
        dims: dict[str, list[Any]] = {}
        for key, value in params.items():
            full_key = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                dims.update(self._flatten_dims(value, full_key))
            elif isinstance(value, CategoricalParameterConfig):
                dims[full_key] = list(value.choices)
            elif isinstance(value, list):
                dims[full_key] = list(value)
        return dims

    def _cartesian_product(self, dims: dict[str, list[Any]]) -> list[dict[str, Any]]:
        names = list(dims)
        return [dict(zip(names, combo, strict=False)) for combo in itertools.product(*(dims[name] for name in names))]
