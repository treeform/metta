"""Shared scheduler state tracking for sweep schedulers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from metta.adaptive.models import JobStatus, RunInfo
from metta.sweep.schedulers.common import TERMINAL_STATUSES, extract_suggestion

TRAINING_STATUSES = frozenset({JobStatus.PENDING, JobStatus.IN_TRAINING})
UNSEEN_PERSISTENCE_GRACE_REFRESHES = 1


@dataclass
class SchedulerState:
    """Persistent state shared across sweep schedulers."""

    runs_in_training: set[str] = field(default_factory=set)
    runs_in_eval: set[str] = field(default_factory=set)
    runs_completed: set[str] = field(default_factory=set)
    runs_pending_force_eval: set[str] = field(default_factory=set)
    in_progress_suggestions: dict[str, dict[str, Any]] = field(default_factory=dict)
    runs_awaiting_persistence: dict[str, int] = field(default_factory=dict)

    def refresh(self, runs: list[RunInfo], *, force_eval: bool = False) -> None:
        present_run_ids = {run.run_id for run in runs}
        previous_in_eval = set(self.runs_in_eval)
        previous_pending_force_eval = set(self.runs_pending_force_eval)

        self.runs_in_training -= self.runs_completed
        self.runs_in_eval -= self.runs_completed
        self.runs_pending_force_eval -= self.runs_completed

        for run in runs:
            self.runs_awaiting_persistence.pop(run.run_id, None)
            status = run.status
            if status in TERMINAL_STATUSES:
                self._mark_completed(run.run_id)
                continue

            if status in TRAINING_STATUSES:
                self._mark_training(run.run_id)
            elif status == JobStatus.TRAINING_DONE_NO_EVAL:
                self._mark_training_done(run.run_id)
            elif status == JobStatus.IN_EVAL:
                self._mark_in_eval(
                    run.run_id,
                    force_eval=force_eval,
                    previous_in_eval=previous_in_eval,
                    previous_pending_force_eval=previous_pending_force_eval,
                )

            self._cache_suggestion(run)

        self._expire_unpersisted_training(present_run_ids)
        self._prune_completed_suggestions()

    def eval_capacity(self, max_concurrent_evals: int | None) -> int | None:
        if max_concurrent_evals is None:
            return None
        return max(0, max_concurrent_evals - len(self.runs_in_eval))

    def known_run_ids(self, runs: list[RunInfo]) -> set[str]:
        return (
            {run.run_id for run in runs}
            | self.runs_in_training
            | self.runs_in_eval
            | self.runs_completed
            | self.runs_pending_force_eval
        )

    def in_flight_suggestions(self, runs: list[RunInfo]) -> dict[str, dict[str, Any]]:
        active_run_ids = self.known_run_ids(runs) - self.runs_completed
        return {
            run_id: dict(suggestion)
            for run_id, suggestion in self.in_progress_suggestions.items()
            if run_id in active_run_ids
        }

    def mark_eval_scheduled(self, run_id: str) -> None:
        self.runs_in_training.discard(run_id)
        self.runs_pending_force_eval.discard(run_id)
        self.runs_in_eval.add(run_id)

    def mark_training_scheduled(self, run_id: str, suggestion: dict[str, Any] | None = None) -> None:
        self.runs_completed.discard(run_id)
        self.runs_in_eval.discard(run_id)
        self.runs_pending_force_eval.discard(run_id)
        self.runs_in_training.add(run_id)
        self.runs_awaiting_persistence[run_id] = 0
        if suggestion is not None:
            self.in_progress_suggestions[run_id] = dict(suggestion)

    def model_dump(self) -> dict[str, Any]:
        return {
            "runs_in_training": list(self.runs_in_training),
            "runs_in_eval": list(self.runs_in_eval),
            "runs_completed": list(self.runs_completed),
            "runs_pending_force_eval": list(self.runs_pending_force_eval),
            "in_progress_suggestions": dict(self.in_progress_suggestions),
            "runs_awaiting_persistence": dict(self.runs_awaiting_persistence),
        }

    @classmethod
    def model_validate(cls, data: dict[str, Any]) -> "SchedulerState":
        return cls(
            runs_in_training=set(data.get("runs_in_training", [])),
            runs_in_eval=set(data.get("runs_in_eval", [])),
            runs_completed=set(data.get("runs_completed", [])),
            runs_pending_force_eval=set(data.get("runs_pending_force_eval", [])),
            in_progress_suggestions=dict(data.get("in_progress_suggestions", {})),
            runs_awaiting_persistence=dict(data.get("runs_awaiting_persistence", {})),
        )

    def _mark_training(self, run_id: str) -> None:
        self.runs_in_training.add(run_id)
        self.runs_in_eval.discard(run_id)
        self.runs_completed.discard(run_id)
        self.runs_pending_force_eval.discard(run_id)

    def _mark_training_done(self, run_id: str) -> None:
        if run_id in self.runs_in_eval:
            self.runs_in_training.discard(run_id)
        else:
            self.runs_in_training.add(run_id)
            self.runs_in_eval.discard(run_id)
        self.runs_completed.discard(run_id)

    def _mark_in_eval(
        self,
        run_id: str,
        *,
        force_eval: bool,
        previous_in_eval: set[str],
        previous_pending_force_eval: set[str],
    ) -> None:
        self.runs_in_training.discard(run_id)
        self.runs_completed.discard(run_id)
        self.runs_in_eval.add(run_id)
        if force_eval and run_id not in previous_in_eval and run_id not in previous_pending_force_eval:
            self.runs_pending_force_eval.add(run_id)
        else:
            self.runs_pending_force_eval.discard(run_id)

    def _mark_completed(self, run_id: str) -> None:
        self.runs_completed.add(run_id)
        self.runs_in_training.discard(run_id)
        self.runs_in_eval.discard(run_id)
        self.runs_pending_force_eval.discard(run_id)

    def _cache_suggestion(self, run: RunInfo) -> None:
        suggestion = extract_suggestion(run)
        if suggestion is not None and run.run_id not in self.in_progress_suggestions:
            self.in_progress_suggestions[run.run_id] = suggestion

    def _expire_unpersisted_training(self, present_run_ids: set[str]) -> None:
        for run_id, missing_refreshes in list(self.runs_awaiting_persistence.items()):
            if run_id in present_run_ids:
                continue

            missing_refreshes += 1
            if missing_refreshes <= UNSEEN_PERSISTENCE_GRACE_REFRESHES:
                self.runs_awaiting_persistence[run_id] = missing_refreshes
                continue

            del self.runs_awaiting_persistence[run_id]
            self.runs_in_training.discard(run_id)
            self.in_progress_suggestions.pop(run_id, None)

    def _prune_completed_suggestions(self) -> None:
        for run_id in list(self.in_progress_suggestions):
            if run_id in self.runs_completed:
                del self.in_progress_suggestions[run_id]
