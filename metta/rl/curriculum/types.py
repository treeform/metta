"""Base types for curriculum module to avoid circular imports.

This module contains base classes and types that are shared between
curriculum.py and learning_progress_algorithm.py.
"""

from __future__ import annotations

import abc
from abc import ABC
from dataclasses import dataclass, field
from typing import Any, ClassVar, runtime_checkable

from pydantic import ConfigDict, Field
from typing_extensions import Protocol

from mettagrid.base_config import Config


@dataclass(frozen=True)
class GeneratedTask:
    """Return type of TaskGenerator.get_task().

    Bundles the generated config with the bucket values that produced it,
    eliminating the _last_bucket_values sidechannel.
    """

    config: Any
    bucket_values: dict[str, Any] = field(default_factory=dict)


@dataclass
class TaskMetrics:
    """Mutable per-task performance counters, separated from task identity."""

    num_completions: int = 0
    total_score: float = 0.0
    mean_score: float = 0.0
    num_scheduled: int = 0

    def complete(self, score: float) -> None:
        self.num_completions += 1
        self.total_score += score
        self.mean_score = self.total_score / self.num_completions


@dataclass(frozen=True)
class CurriculumTask:
    """A task instance: frozen identity + mutable metrics.

    Identity (task_id, config, bucket_values) is immutable.
    Metrics are mutable through the composed TaskMetrics object.
    """

    task_id: int
    config: Any
    bucket_values: dict[str, Any] = field(default_factory=dict)
    metrics: TaskMetrics = field(default_factory=TaskMetrics, compare=False, hash=False)

    def complete(self, score: float) -> None:
        self.metrics.complete(score)


class CurriculumAlgorithmConfig(Config, ABC):
    """Hyperparameters for the CurriculumAlgorithm."""

    type: str = Field(description="Type of algorithm hyperparameters")

    @abc.abstractmethod
    def algorithm_type(self) -> str:
        """Return the algorithm type string used in configs."""
        pass

    @abc.abstractmethod
    def create(self, num_tasks: int) -> "CurriculumAlgorithm":
        """Create the curriculum algorithm with these hyperparameters.

        Args:
            num_tasks: Number of tasks the algorithm will manage

        Returns:
            Configured curriculum algorithm instance
        """
        pass

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
    )


@runtime_checkable
class CurriculumAlgorithm(Protocol):
    """Protocol for curriculum algorithms.

    Algorithms are responsible for scoring tasks, recommending evictions,
    tracking task performance, and providing feedback to Curriculum for task selection.
    """

    def score_tasks(self, task_ids: list[int]) -> dict[int, float]: ...
    def update_task_performance(self, task_id: int, score: float) -> None: ...
    def recommend_eviction(self, task_ids: list[int]) -> int | None: ...
    def on_task_evicted(self, task_id: int) -> None: ...
    def on_task_created(self, task: CurriculumTask) -> None: ...
    def should_evict_task(self, task_id: int, min_presentations: int = 5) -> bool: ...
    def stats(self, prefix: str = "") -> dict[str, float]: ...
    def get_state(self) -> dict[str, Any]: ...
    def load_state(self, state: dict[str, Any]) -> None: ...
