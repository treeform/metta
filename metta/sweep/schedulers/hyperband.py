"""Hyperband scheduler with resume-based promotions across training budgets."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

from pydantic import Field

from metta.adaptive.models import JobDefinition, JobStatus, RunInfo
from metta.adaptive.utils import create_eval_job, create_training_job, generate_run_id
from metta.common.util.constants import SOFTMAX_S3_POLICY_PREFIX
from metta.sweep.protein_config import ProteinObservation
from metta.sweep.schedulers.common import extract_suggestion
from metta.sweep.schedulers.state import SchedulerState
from mettagrid.base_config import Config

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BracketSpec:
    bracket: int
    budgets: tuple[int, ...]
    counts: tuple[int, ...]


class HyperbandSchedulerConfig(Config):
    """Configuration for the Hyperband scheduler."""

    recipe_module: str = "recipes.experiment.arena"
    train_entrypoint: str = "train"
    eval_entrypoint: str = "evaluate"
    base_overrides: dict[str, Any] = Field(default_factory=dict)
    eval_overrides: dict[str, Any] = Field(default_factory=dict)
    stats_server_uri: str | None = None
    gpus: int = 1
    nodes: int = 1
    experiment_id: str = "hyperband"
    protein_config: Any = Field(description="ProteinConfig for sampling initial suggestions")
    max_trials: int = 5
    max_concurrent_evals: int = 1
    min_resource: int = 100_000_000
    max_resource: int = 300_000_000
    reduction_factor: int = 3
    budget_key: str = "trainer.total_timesteps"
    resume_key: str = "initial_policy_uri"
    sweep_config_hash: str | None = None


class HyperbandScheduler:
    """Bracketed budget scheduler with checkpoint-based promotions."""

    def __init__(self, config: HyperbandSchedulerConfig):
        from metta.sweep.optimizer.protein import ProteinOptimizer  # noqa: PLC0415

        self.config = config
        self.optimizer = ProteinOptimizer(config.protein_config)
        self.state = SchedulerState()
        self._brackets = self._build_brackets()
        logger.info(
            "[HyperbandScheduler] Initialized (brackets=%s, min_resource=%s, max_resource=%s, eta=%s)",
            len(self._brackets),
            config.min_resource,
            config.max_resource,
            config.reduction_factor,
        )

    def schedule(self, runs: list[RunInfo], available_training_slots: int) -> list[JobDefinition]:
        jobs: list[JobDefinition] = []

        runs = self._filter_runs(runs)
        self.state.refresh(runs)

        eval_capacity = self.state.eval_capacity(self.config.max_concurrent_evals)
        eval_candidates = [run for run in runs if run.status == JobStatus.TRAINING_DONE_NO_EVAL]
        if eval_capacity is not None:
            eval_candidates = eval_candidates[:eval_capacity]
        for run in eval_candidates:
            job = create_eval_job(
                run_id=run.run_id,
                experiment_id=self.config.experiment_id,
                recipe_module=self.config.recipe_module,
                eval_entrypoint=self.config.eval_entrypoint,
                stats_server_uri=self.config.stats_server_uri,
                eval_overrides=self.config.eval_overrides,
            )
            jobs.append(job)
            self.state.mark_eval_scheduled(run.run_id)
            logger.info("[HyperbandScheduler] Scheduling evaluation for %s", run.run_id)

        remaining_capacity = max(0, available_training_slots)
        if remaining_capacity <= 0:
            return jobs

        observations = self._collect_observations(runs)
        for bracket in self._brackets:
            if remaining_capacity <= 0:
                break

            for rung in range(1, len(bracket.budgets)):
                if remaining_capacity <= 0:
                    break
                promoted_jobs = self._plan_promotions(runs, bracket, rung, remaining_capacity)
                jobs.extend(promoted_jobs)
                remaining_capacity -= len(promoted_jobs)

            if remaining_capacity <= 0:
                break

            launched_in_rung0 = len(self._runs_for_rung(runs, bracket.bracket, 0))
            missing = bracket.counts[0] - launched_in_rung0
            if missing <= 0:
                continue
            to_launch = min(missing, remaining_capacity)
            suggestions = self.optimizer.suggest(observations, n_suggestions=to_launch)
            for suggestion in suggestions:
                run_id = generate_run_id(self.config.experiment_id, self._next_trial_number(runs, jobs))
                overrides = dict(self.config.base_overrides)
                overrides.update(suggestion)
                overrides[self.config.budget_key] = bracket.budgets[0]
                job = create_training_job(
                    run_id=run_id,
                    experiment_id=self.config.experiment_id,
                    recipe_module=self.config.recipe_module,
                    train_entrypoint=self.config.train_entrypoint,
                    gpus=self.config.gpus,
                    nodes=self.config.nodes,
                    stats_server_uri=self.config.stats_server_uri,
                    train_overrides=overrides,
                )
                job.metadata.update(
                    {
                        "sweep/suggestion": suggestion,
                        "sweep/hyperband/bracket": bracket.bracket,
                        "sweep/hyperband/rung": 0,
                        "sweep/hyperband/budget": bracket.budgets[0],
                        "sweep/hyperband/root_run_id": run_id,
                    }
                )
                if self.config.sweep_config_hash:
                    job.metadata["sweep/config_hash"] = self.config.sweep_config_hash
                jobs.append(job)
                self.state.mark_training_scheduled(run_id, suggestion)
                remaining_capacity -= 1
                logger.info(
                    "[HyperbandScheduler] Scheduling rung-0 training %s (bracket=%s, budget=%s)",
                    run_id,
                    bracket.bracket,
                    bracket.budgets[0],
                )
                if remaining_capacity <= 0:
                    break

        return jobs

    def is_experiment_complete(self, runs: list[RunInfo]) -> bool:
        runs = self._filter_runs(runs)
        if any(run.status not in _TERMINAL_STATUSES for run in runs):
            return False
        if any(run.status == JobStatus.TRAINING_DONE_NO_EVAL for run in runs):
            return False
        return not self._can_launch_more_training(runs)

    def _plan_promotions(
        self,
        runs: list[RunInfo],
        bracket: BracketSpec,
        rung: int,
        capacity: int,
    ) -> list[JobDefinition]:
        if capacity <= 0:
            return []

        previous_runs = self._runs_for_rung(runs, bracket.bracket, rung - 1)
        if len(previous_runs) < bracket.counts[rung - 1]:
            return []
        if any(run.status not in _TERMINAL_STATUSES for run in previous_runs):
            return []

        successful_previous_runs = self._sorted_scored_runs(previous_runs)
        if not successful_previous_runs:
            return []

        existing_runs = self._runs_for_rung(runs, bracket.bracket, rung)
        occupied_runs = [run for run in existing_runs if run.status not in {JobStatus.FAILED, JobStatus.STALE}]
        existing_roots = {self._root_run_id(run) for run in occupied_runs}
        target_promotions = min(bracket.counts[rung], len(successful_previous_runs))
        if len(occupied_runs) >= target_promotions:
            return []

        jobs: list[JobDefinition] = []
        for candidate in successful_previous_runs:
            if len(jobs) >= capacity or len(occupied_runs) + len(jobs) >= target_promotions:
                break
            root_run_id = self._root_run_id(candidate)
            if root_run_id in existing_roots:
                continue

            suggestion = extract_suggestion(candidate)
            if suggestion is None:
                continue
            run_id = generate_run_id(self.config.experiment_id, self._next_trial_number(runs, jobs))
            overrides = dict(self.config.base_overrides)
            overrides.update(suggestion)
            overrides[self.config.budget_key] = bracket.budgets[rung]
            overrides[self.config.resume_key] = f"{SOFTMAX_S3_POLICY_PREFIX}/{candidate.run_id}:latest"
            job = create_training_job(
                run_id=run_id,
                experiment_id=self.config.experiment_id,
                recipe_module=self.config.recipe_module,
                train_entrypoint=self.config.train_entrypoint,
                gpus=self.config.gpus,
                nodes=self.config.nodes,
                stats_server_uri=self.config.stats_server_uri,
                train_overrides=overrides,
            )
            job.metadata.update(
                {
                    "sweep/suggestion": suggestion,
                    "sweep/hyperband/bracket": bracket.bracket,
                    "sweep/hyperband/rung": rung,
                    "sweep/hyperband/budget": bracket.budgets[rung],
                    "sweep/hyperband/parent_run_id": candidate.run_id,
                    "sweep/hyperband/root_run_id": root_run_id,
                }
            )
            if self.config.sweep_config_hash:
                job.metadata["sweep/config_hash"] = self.config.sweep_config_hash
            jobs.append(job)
            logger.info(
                "[HyperbandScheduler] Promoting %s -> %s (bracket=%s, rung=%s, budget=%s)",
                candidate.run_id,
                run_id,
                bracket.bracket,
                rung,
                bracket.budgets[rung],
            )

        return jobs

    def _can_launch_more_training(self, runs: list[RunInfo]) -> bool:
        for bracket in self._brackets:
            launched_in_rung0 = len(self._runs_for_rung(runs, bracket.bracket, 0))
            if launched_in_rung0 < bracket.counts[0]:
                return True
            for rung in range(1, len(bracket.budgets)):
                previous_runs = self._runs_for_rung(runs, bracket.bracket, rung - 1)
                if len(previous_runs) < bracket.counts[rung - 1]:
                    continue
                successful_previous_runs = self._sorted_scored_runs(previous_runs)
                target_promotions = min(bracket.counts[rung], len(successful_previous_runs))
                existing_runs = self._runs_for_rung(runs, bracket.bracket, rung)
                occupied_runs = [run for run in existing_runs if run.status not in {JobStatus.FAILED, JobStatus.STALE}]
                if len(occupied_runs) < target_promotions:
                    return True
        return False

    def _collect_observations(self, runs: list[RunInfo]) -> list[ProteinObservation]:
        observations: list[ProteinObservation] = []
        for run in runs:
            if run.status != JobStatus.COMPLETED:
                continue
            summary = run.summary or {}
            score = summary.get("sweep/score")
            suggestion = extract_suggestion(run)
            if score is None or suggestion is None:
                continue
            observations.append(
                ProteinObservation(
                    score=float(score),
                    cost=float(summary["sweep/cost"]),
                    suggestion=suggestion,
                )
            )
        return observations

    def _filter_runs(self, runs: list[RunInfo]) -> list[RunInfo]:
        if not self.config.sweep_config_hash:
            return runs
        return [run for run in runs if (run.summary or {}).get("sweep/config_hash") == self.config.sweep_config_hash]

    def _build_brackets(self) -> list[BracketSpec]:
        if self.config.min_resource <= 0:
            raise ValueError("min_resource must be positive")
        if self.config.max_resource < self.config.min_resource:
            raise ValueError("max_resource must be >= min_resource")
        if self.config.reduction_factor <= 1:
            raise ValueError("reduction_factor must be > 1")

        max_bracket = int(
            math.floor(
                math.log(
                    self.config.max_resource / self.config.min_resource,
                    self.config.reduction_factor,
                )
            )
        )
        remaining_initial_trials = self.config.max_trials
        brackets: list[BracketSpec] = []
        total_brackets = max_bracket + 1
        for bracket in range(max_bracket, -1, -1):
            if remaining_initial_trials <= 0:
                break
            standard_initial = int(
                math.ceil((total_brackets / (bracket + 1)) * (self.config.reduction_factor**bracket))
            )
            if bracket == 0:
                initial_count = remaining_initial_trials
            else:
                initial_count = min(standard_initial, remaining_initial_trials)
            base_budget = self.config.max_resource / (self.config.reduction_factor**bracket)
            budgets = []
            counts = []
            for rung in range(bracket + 1):
                budgets.append(int(round(base_budget * (self.config.reduction_factor**rung))))
                counts.append(max(1, initial_count // (self.config.reduction_factor**rung)))
            budgets[-1] = self.config.max_resource
            brackets.append(BracketSpec(bracket=bracket, budgets=tuple(budgets), counts=tuple(counts)))
            remaining_initial_trials -= initial_count
        return brackets

    def _next_trial_number(self, runs: list[RunInfo], jobs: list[JobDefinition]) -> int:
        return len(runs) + len(jobs) + 1

    def _runs_for_rung(self, runs: list[RunInfo], bracket: int, rung: int) -> list[RunInfo]:
        return [run for run in runs if self._run_matches(run, bracket, rung)]

    def _run_matches(self, run: RunInfo, bracket: int, rung: int) -> bool:
        summary = run.summary or {}
        return summary.get("sweep/hyperband/bracket") == bracket and summary.get("sweep/hyperband/rung") == rung

    def _root_run_id(self, run: RunInfo) -> str:
        summary = run.summary or {}
        root_run_id = summary.get("sweep/hyperband/root_run_id")
        return str(root_run_id) if root_run_id else run.run_id

    def _sorted_scored_runs(self, runs: list[RunInfo]) -> list[RunInfo]:
        completed = [
            run
            for run in runs
            if run.status == JobStatus.COMPLETED and (run.summary or {}).get("sweep/score") is not None
        ]
        reverse = self.config.protein_config.goal == "maximize"
        return sorted(completed, key=lambda run: float((run.summary or {})["sweep/score"]), reverse=reverse)


_TERMINAL_STATUSES = {
    JobStatus.COMPLETED,
    JobStatus.FAILED,
    JobStatus.STALE,
}
