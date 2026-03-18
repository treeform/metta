"""Regret-based learning progress curriculum algorithm."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from metta.rl.curriculum.progress_tracking import (
    BidirectionalEmaTracker,
    sigmoid_normalized_distribution,
)

from .regret_algorithm_base import RegretAlgorithmBase
from .types import CurriculumAlgorithmConfig, CurriculumTask


@dataclass
class RegretBidirectionalState:
    """Groups the mutable per-task state for regret bidirectional LP."""

    outcomes: dict[int, list[float]] = field(default_factory=dict)
    per_task_fast: dict[int, float] = field(default_factory=dict)
    per_task_slow: dict[int, float] = field(default_factory=dict)

    def remove_task(self, task_id: int) -> None:
        self.outcomes.pop(task_id, None)
        self.per_task_fast.pop(task_id, None)
        self.per_task_slow.pop(task_id, None)

    def get_state(self) -> dict:
        return {
            "outcomes": {k: list(v) for k, v in self.outcomes.items()},
            "per_task_fast": dict(self.per_task_fast),
            "per_task_slow": dict(self.per_task_slow),
        }

    @classmethod
    def from_state(cls, data: dict) -> "RegretBidirectionalState":
        return cls(
            outcomes=data.get("outcomes", data.get("regret_outcomes", {})),
            per_task_fast=dict(data.get("per_task_fast") or data.get("r_fast_by_task") or {}),
            per_task_slow=dict(data.get("per_task_slow") or data.get("r_slow_by_task") or {}),
        )


class RegretLearningProgressConfig(CurriculumAlgorithmConfig):
    """Configuration for regret learning progress."""

    type: str = "regret_learning_progress"

    optimal_value: float = 1.0
    regret_ema_timescale: float = 0.001
    use_bidirectional: bool = True
    exploration_bonus: float = 0.1
    progress_smoothing: float = 0.05
    invert_regret_progress: bool = True
    min_samples_for_lp: int = 2
    memory: int = 25
    max_memory_tasks: int = 1000
    max_bucket_axes: int = 3
    enable_detailed_bucket_logging: bool = False

    def algorithm_type(self) -> str:
        return "regret_learning_progress"

    def create(self, num_tasks: int) -> "RegretLearningProgressAlgorithm":
        return RegretLearningProgressAlgorithm(num_tasks, self)


class RegretLearningProgressAlgorithm(RegretAlgorithmBase):
    """Prioritize tasks where regret decreases fastest."""

    def __init__(self, num_tasks: int, config: RegretLearningProgressConfig):
        super().__init__(num_tasks, config, use_task_tracker=True)
        self.config: RegretLearningProgressConfig = config

        if config.use_bidirectional:
            self._state = RegretBidirectionalState()
            self._ema_tracker = BidirectionalEmaTracker(
                fast=self._state.per_task_fast,
                slow=self._state.per_task_slow,
                ema_timescale=self.config.regret_ema_timescale,
                slow_timescale_factor=0.2,
            )

    def score_tasks(self, task_ids: list[int]) -> dict[int, float]:
        if not self.config.use_bidirectional:
            return super().score_tasks(task_ids)
        if not task_ids:
            return {}

        raw = np.array([self._raw_bidirectional_score(task_id) for task_id in task_ids], dtype=float)
        dist = sigmoid_normalized_distribution(raw)
        return {task_id: float(score) for task_id, score in zip(task_ids, dist, strict=True)}

    def _score_task(self, task_id: int) -> float:
        """Calculate regret learning progress score for a task."""
        if self.config.use_bidirectional:
            # score_tasks() handles normalization and avoids global cached distributions.
            return self._raw_bidirectional_score(task_id)

        if task_id in self._cache_valid_tasks and task_id in self._score_cache:
            return self._score_cache[task_id]

        task_stats = self.task_tracker.get_task_stats(task_id)

        if not task_stats or task_stats["completion_count"] < self.config.min_samples_for_lp:
            score = self.config.exploration_bonus
        else:
            regret_progress = self.regret_tracker.get_regret_progress(task_id)
            if regret_progress is None:
                score = self.config.exploration_bonus
            else:
                score = max(0.0, -regret_progress) if self.config.invert_regret_progress else abs(regret_progress)
                score += self._exploration_boost(task_stats["completion_count"])

        self._score_cache[task_id] = score
        self._cache_valid_tasks.add(task_id)
        return score

    def _raw_bidirectional_score(self, task_id: int) -> float:
        task_stats = self.task_tracker.get_task_stats(task_id)
        if not task_stats or task_stats["completion_count"] < self.config.min_samples_for_lp:
            return self.config.exploration_bonus

        if task_id not in self._state.outcomes or len(self._state.outcomes[task_id]) < 2:
            return self.config.exploration_bonus

        ema = self._ema_tracker.get(task_id)
        if ema is None:
            return self.config.exploration_bonus
        fast, slow = ema

        regret_lp = slow - fast
        lp = abs(regret_lp)
        if self.config.invert_regret_progress:
            lp += max(regret_lp, 0.0) * 0.2
        return lp

    def _get_task_stats(self, task_id: int):
        return self.task_tracker.get_task_stats(task_id)

    def _get_tracked_task_ids(self):
        return self.task_tracker.get_all_tracked_tasks()

    def _eviction_fraction(self) -> float:
        return 0.4

    def _after_task_evicted(self, task_id: int) -> None:
        if self.config.use_bidirectional:
            self._state.remove_task(task_id)
            self._ema_tracker.remove(task_id)
            self._invalidate_score_cache()

    def _after_update_task_performance(self, task_id: int, score: float) -> None:
        if not self.config.use_bidirectional:
            return

        regret = self.regret_tracker.compute_regret(score)
        self._state.outcomes.setdefault(task_id, []).append(regret)
        self._state.outcomes[task_id] = self._state.outcomes[task_id][-self.config.memory :]
        task_regrets = self._state.outcomes[task_id]
        mean_regret = float(np.mean(task_regrets)) if task_regrets else 0.0
        self._ema_tracker.update(task_id, mean_regret)
        self._invalidate_score_cache()

    def _after_task_created(self, task: CurriculumTask) -> None:
        if self.config.use_bidirectional:
            self._invalidate_score_cache()

    def _detailed_stats_prefix(self) -> str:
        return "regret_lp"

    def _get_detailed_stats(self) -> dict[str, float]:
        """Get detailed regret learning progress statistics."""
        if not self._state.outcomes:
            return {
                "num_tracked_tasks": 0.0,
                "mean_regret_lp": 0.0,
                "num_decreasing_regret": 0.0,
                "num_increasing_regret": 0.0,
            }

        stats = {
            "num_tracked_tasks": float(len(self._state.outcomes)),
        }

        regret_changes: list[float] = []
        for task_id in self._state.outcomes.keys():
            ema = self._ema_tracker.get(task_id)
            if ema is None:
                continue
            fast, slow = ema
            regret_changes.append(slow - fast)

        if regret_changes:
            changes_arr = np.asarray(regret_changes, dtype=float)
            stats["mean_regret_lp"] = float(np.mean(changes_arr))
            stats["num_decreasing_regret"] = float(np.sum(changes_arr > 0))
            stats["num_increasing_regret"] = float(np.sum(changes_arr < 0))
        else:
            stats["mean_regret_lp"] = 0.0
            stats["num_decreasing_regret"] = 0.0
            stats["num_increasing_regret"] = 0.0

        return stats

    def _get_extra_state(self) -> dict[str, Any]:
        if not self.config.use_bidirectional:
            return {}
        return self._state.get_state()

    def _load_extra_state(self, state: dict[str, Any]) -> None:
        if "outcomes" not in state and "regret_outcomes" not in state:
            return
        self._state = RegretBidirectionalState.from_state(state)
        self._ema_tracker = BidirectionalEmaTracker(
            fast=self._state.per_task_fast,
            slow=self._state.per_task_slow,
            ema_timescale=self.config.regret_ema_timescale,
            slow_timescale_factor=0.2,
        )
