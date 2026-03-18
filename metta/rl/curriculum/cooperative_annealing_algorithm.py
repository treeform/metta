"""Cooperative annealing algorithm — progressive partner quality broadening.

Early in training, strongly prefer top-ranked partners (who can carry the
learner and demonstrate cooperative behavior). As the agent improves,
gradually broaden sampling to include the full partner pool.

Two modes:
- Linear: temperature tracks smoothed performance continuously
- Threshold: temperature advances in discrete steps when mastery is sustained
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import Field

from metta.rl.curriculum.stats import StatsCache
from metta.rl.curriculum.types import CurriculumAlgorithmConfig, CurriculumTask


class CooperativeAnnealingConfig(CurriculumAlgorithmConfig):
    """Configuration for scaffolded cooperation algorithm."""

    type: str = "cooperative_annealing"
    mode: Literal["linear", "threshold"] = Field(default="linear")

    min_temperature: float = Field(
        default=1.0,
        gt=0.0,
        description="Starting temperature (low = concentrate on top partners)",
    )
    max_temperature: float = Field(
        default=10.0,
        gt=0.0,
        description="Final temperature (high = sample broadly from full pool)",
    )
    smoothing_window: int = Field(default=10, gt=0)
    monotonic: bool = Field(default=True, description="If True, temperature only increases")

    # Threshold mode parameters
    mastery_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    epochs_to_advance: int = Field(default=10, gt=0)
    temperature_step: float = Field(default=1.0, gt=0.0)

    def algorithm_type(self) -> str:
        return "cooperative_annealing"

    def create(self, num_tasks: int) -> "CooperativeAnnealingAlgorithm":
        return CooperativeAnnealingAlgorithm(num_tasks, self)


class CooperativeAnnealingAlgorithm:
    """Curriculum algorithm that biases partner selection toward top-ranked policies
    early in training, broadening as the agent improves.

    Each task in the pool has a `pool_rank` (0 = best on leaderboard). The algorithm
    scores tasks via exp(-rank / temperature), where temperature grows with the
    agent's smoothed performance.
    """

    def __init__(self, num_tasks: int, config: CooperativeAnnealingConfig):
        self.num_tasks = num_tasks
        self.config = config
        self._stats_cache = StatsCache()
        self._performance_history: list[float] = []
        self._max_temperature_seen: float = config.min_temperature

        # Threshold mode state
        self._current_threshold_temperature: float = config.min_temperature
        self._consecutive_mastery_epochs: int = 0

        # task_id -> pool_rank mapping, populated via on_task_created
        self._task_ranks: dict[int, int] = {}

    @property
    def temperature(self) -> float:
        """Current temperature controlling partner selection breadth."""
        if self.config.mode == "linear":
            return self._linear_temperature()
        return self._current_threshold_temperature

    @property
    def _smoothed_performance(self) -> float:
        if not self._performance_history:
            return 0.0
        return sum(self._performance_history) / len(self._performance_history)

    def _linear_temperature(self) -> float:
        raw = self.config.min_temperature + self._smoothed_performance * (
            self.config.max_temperature - self.config.min_temperature
        )
        if self.config.monotonic:
            self._max_temperature_seen = max(self._max_temperature_seen, raw)
            return self._max_temperature_seen
        return raw

    def score_tasks(self, task_ids: list[int]) -> dict[int, float]:
        temp = self.temperature
        scores: dict[int, float] = {}
        for tid in task_ids:
            rank = self._task_ranks.get(tid, 0)
            scores[tid] = math.exp(-rank / temp)
        return scores

    def update_task_performance(self, task_id: int, score: float) -> None:
        score = max(0.0, min(1.0, score))
        self._performance_history.append(score)
        if len(self._performance_history) > self.config.smoothing_window:
            self._performance_history.pop(0)

        # Threshold mode advancement
        if self.config.mode == "threshold":
            if self._smoothed_performance >= self.config.mastery_threshold:
                self._consecutive_mastery_epochs += 1
                if self._consecutive_mastery_epochs >= self.config.epochs_to_advance:
                    self._current_threshold_temperature = min(
                        self._current_threshold_temperature + self.config.temperature_step,
                        self.config.max_temperature,
                    )
                    self._consecutive_mastery_epochs = 0
            else:
                self._consecutive_mastery_epochs = 0

    def on_task_created(self, task: CurriculumTask) -> None:
        rank = task.bucket_values.get("pool_rank", 0)
        self._task_ranks[task.task_id] = rank

    def on_task_evicted(self, task_id: int) -> None:
        self._task_ranks.pop(task_id, None)

    def recommend_eviction(self, task_ids: list[int]) -> int | None:
        return task_ids[0] if task_ids else None

    def should_evict_task(self, task_id: int, min_presentations: int = 5) -> bool:
        return True

    def stats(self, prefix: str = "") -> dict[str, float]:
        return self._stats_cache.get(self._get_base_stats, prefix)

    def _get_base_stats(self) -> dict[str, float]:
        stats: dict[str, float] = {
            "temperature": self.temperature,
            "smoothed_performance": self._smoothed_performance,
            "num_tracked_tasks": float(len(self._task_ranks)),
        }
        if self.config.mode == "threshold":
            stats["consecutive_mastery_epochs"] = float(self._consecutive_mastery_epochs)
        return stats

    def get_state(self) -> dict[str, Any]:
        return {
            "type": self.config.algorithm_type(),
            "performance_history": list(self._performance_history),
            "max_temperature_seen": self._max_temperature_seen,
            "current_threshold_temperature": self._current_threshold_temperature,
            "consecutive_mastery_epochs": self._consecutive_mastery_epochs,
            "task_ranks": dict(self._task_ranks),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self._performance_history = state.get("performance_history", [])
        self._max_temperature_seen = state.get("max_temperature_seen", self.config.min_temperature)
        self._current_threshold_temperature = state.get("current_threshold_temperature", self.config.min_temperature)
        self._consecutive_mastery_epochs = state.get("consecutive_mastery_epochs", 0)
        self._task_ranks = {int(k): v for k, v in state.get("task_ranks", {}).items()}
