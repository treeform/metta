"""Asynchronous optimizing scheduler with capped eval concurrency.

Training launches fill free slots once there is no eval backlog. Completed
observations plus constant-liar fantasies for in-flight suggestions are fed
back into the optimizer so pending runs still diversify later proposals.
"""

from __future__ import annotations

import logging
from statistics import fmean
from typing import Any

from pydantic import Field

from metta.adaptive.models import JobDefinition, JobStatus, RunInfo
from metta.adaptive.utils import generate_run_id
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


class AsyncCappedSchedulerConfig(Config):
    """Configuration for the asynchronous optimizing scheduler."""

    max_trials: int = 10
    recipe_module: str = "recipes.experiment.arena"
    train_entrypoint: str = "train"
    eval_entrypoint: str = "evaluate"
    base_overrides: dict[str, Any] = Field(default_factory=dict)
    eval_overrides: dict[str, Any] = Field(default_factory=dict)
    stats_server_uri: str | None = None
    gpus: int = 1
    nodes: int = 1
    experiment_id: str = "async"
    protein_config: Any = Field(description="ProteinConfig for optimization")
    force_eval: bool = False
    max_concurrent_evals: int = 1
    liar_strategy: str = "best"
    sweep_config_hash: str | None = None


class AsyncCappedOptimizingScheduler:
    """Asynchronous scheduler with capped eval concurrency and CL fantasies."""

    def __init__(self, config: AsyncCappedSchedulerConfig, state: SchedulerState | None = None):
        from metta.sweep.optimizer.protein import ProteinOptimizer  # noqa: PLC0415

        self.config = config
        self.optimizer = ProteinOptimizer(config.protein_config)
        self.state = state or SchedulerState()
        logger.info(
            "[AsyncCappedOptimizingScheduler] Initialized (max_trials=%s, max_concurrent_evals=%s)",
            config.max_trials,
            config.max_concurrent_evals,
        )

    def schedule(self, runs: list[RunInfo], available_training_slots: int) -> list[JobDefinition]:
        runs = filter_runs(
            runs,
            self.config.sweep_config_hash,
            logger=logger,
            scheduler_name="AsyncCappedOptimizingScheduler",
        )
        self.state.refresh(runs, force_eval=self.config.force_eval)

        jobs = self._schedule_evals(runs)
        if self._has_eval_backlog(runs):
            return jobs

        total_created = len(self.state.known_run_ids(runs))
        remaining_trials = self.config.max_trials - total_created
        to_launch = min(max(0, available_training_slots), remaining_trials)
        if to_launch <= 0:
            if remaining_trials <= 0:
                logger.info(
                    "[AsyncCappedOptimizingScheduler] Max trials reached (%s). No further training will be scheduled",
                    self.config.max_trials,
                )
            return jobs

        observations = self._collect_observations(runs)
        fantasies = self._build_constant_liar_fantasies(runs, observations)
        if fantasies:
            logger.info(
                "[AsyncCappedOptimizingScheduler] Applying %d constant-liar fantasy observation(s)",
                len(fantasies),
            )

        logger.info(
            "[AsyncCappedOptimizingScheduler] Requesting %s suggestion(s) (loaded obs=%s, fantasies=%s)",
            to_launch,
            len(observations),
            len(fantasies),
        )
        suggestions = self.optimizer.suggest(observations + fantasies, n_suggestions=to_launch)
        if not suggestions:
            logger.warning("[AsyncCappedOptimizingScheduler] Optimizer returned no suggestions")
            return jobs

        for trial_num, suggestion in enumerate(suggestions, start=total_created + 1):
            run_id = generate_run_id(self.config.experiment_id, trial_num)
            jobs.append(build_training_job(self.config, run_id, suggestion))
            self.state.mark_training_scheduled(run_id, suggestion)
            logger.info("[AsyncCappedOptimizingScheduler] Scheduling training %s", run_id)

        return jobs

    def is_experiment_complete(self, runs: list[RunInfo]) -> bool:
        runs = filter_runs(
            runs,
            self.config.sweep_config_hash,
            logger=logger,
            scheduler_name="AsyncCappedOptimizingScheduler",
        )
        finished = [run for run in runs if run.status in TERMINAL_STATUSES]
        if len(finished) < self.config.max_trials:
            return False

        completed = [run for run in runs if run.status == JobStatus.COMPLETED]
        logger.info(
            "[AsyncCappedOptimizingScheduler] Experiment complete! %s/%s trials finished (%s successful)",
            len(finished),
            self.config.max_trials,
            len(completed),
        )
        return True

    def _schedule_evals(self, runs: list[RunInfo]) -> list[JobDefinition]:
        jobs: list[JobDefinition] = []
        run_by_id = {run.run_id: run for run in runs}
        eval_capacity = self.state.eval_capacity(self.config.max_concurrent_evals)
        if eval_capacity <= 0:
            return jobs

        for run_id in list(self.state.runs_pending_force_eval):
            if eval_capacity <= 0:
                return jobs
            if run_id not in run_by_id:
                self.state.runs_pending_force_eval.discard(run_id)
                continue
            jobs.append(build_eval_job(self.config, run_id))
            self.state.mark_eval_scheduled(run_id)
            eval_capacity -= 1
            logger.info("[AsyncCappedOptimizingScheduler] Scheduling forced re-evaluation for %s", run_id)

        for run in runs:
            if eval_capacity <= 0:
                break
            if run.status != JobStatus.TRAINING_DONE_NO_EVAL:
                continue
            jobs.append(build_eval_job(self.config, run.run_id))
            self.state.mark_eval_scheduled(run.run_id)
            eval_capacity -= 1
            logger.info("[AsyncCappedOptimizingScheduler] Scheduling evaluation for %s", run.run_id)

        return jobs

    def _has_eval_backlog(self, runs: list[RunInfo]) -> bool:
        return bool(self.state.runs_pending_force_eval or self.state.runs_in_eval) or any(
            run.status == JobStatus.TRAINING_DONE_NO_EVAL for run in runs
        )

    def _collect_observations(self, runs: list[RunInfo]) -> list[dict[str, Any]]:
        observations: list[dict[str, Any]] = []
        for run in runs:
            if run.status != JobStatus.COMPLETED or not isinstance(run.summary, dict):
                continue
            score = run.summary.get("sweep/score")
            if score is None:
                continue
            cost = run.summary.get("sweep/cost", 0.0)
            observations.append(
                {
                    "score": float(score),
                    "cost": float(cost),
                    "suggestion": extract_suggestion(run) or {},
                }
            )
        return observations

    def _build_constant_liar_fantasies(
        self, runs: list[RunInfo], observations: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        liar_score = self._liar_score(observations)
        liar_cost = 0.0 if not observations else fmean(float(observation["cost"]) for observation in observations)
        return [
            {
                "score": liar_score,
                "cost": liar_cost,
                "suggestion": suggestion,
            }
            for suggestion in self.state.in_flight_suggestions(runs).values()
        ]

    def _liar_score(self, observations: list[dict[str, Any]]) -> float:
        if not observations:
            return 0.0

        scores = [float(observation["score"]) for observation in observations]
        if self.config.liar_strategy == "best":
            return max(scores)
        if self.config.liar_strategy == "worst":
            return min(scores)
        return fmean(scores)
