"""Core curriculum implementations and utilities."""

from __future__ import annotations

import logging
import random
from typing import TYPE_CHECKING, Any, ClassVar, Optional, Union

if TYPE_CHECKING:
    from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig

from pydantic import ConfigDict, Field

from metta.rl.curriculum.sampling import sample_task_id_from_scores
from metta.rl.curriculum.stats import StatsCache
from metta.rl.curriculum.task_generator import AnyTaskGeneratorConfig, SingleTaskGenerator
from metta.rl.curriculum.types import (
    CurriculumAlgorithm,
    CurriculumAlgorithmConfig,
    CurriculumTask,
    TaskMetrics,
)
from mettagrid.base_config import Config
from mettagrid.config.mettagrid_config import MettaGridConfig

logger = logging.getLogger(__name__)


class DiscreteRandomConfig(CurriculumAlgorithmConfig):
    """Hyperparameters for DiscreteRandomAlgorithm."""

    type: str = "discrete_random"

    def algorithm_type(self) -> str:
        return "discrete_random"

    def create(self, num_tasks: int) -> "DiscreteRandomAlgorithm":
        return DiscreteRandomAlgorithm(num_tasks, self)


class DiscreteRandomAlgorithm:
    """Curriculum algorithm that samples from a discrete distribution of weights.

    A named class for the simplest case where weights don't change based on
    task performance.
    """

    def __init__(self, num_tasks: int, config: DiscreteRandomConfig):
        self.num_tasks = num_tasks
        self.config = config

    def score_tasks(self, task_ids: list[int]) -> dict[int, float]:
        return {task_id: 1.0 for task_id in task_ids}

    def recommend_eviction(self, task_ids: list[int]) -> int | None:
        return None

    def on_task_evicted(self, task_id: int) -> None:
        pass

    def update_task_performance(self, task_id: int, score: float) -> None:
        pass

    def on_task_created(self, task: CurriculumTask) -> None:
        pass

    def should_evict_task(self, task_id: int, min_presentations: int = 5) -> bool:
        return False

    def stats(self, prefix: str = "") -> dict[str, float]:
        return {}

    def get_state(self) -> dict[str, Any]:
        return {"type": self.config.algorithm_type()}

    def load_state(self, state: dict[str, Any]) -> None:
        pass


class CurriculumConfig(Config):
    """Base config for any curriculum that can produce TrainerComponents."""

    def get_trainer_components(self) -> list:
        """Return trainer components needed by this curriculum."""
        return []


class CurriculumComponentConfig(CurriculumConfig):
    """Config for non-env curricula that only produce TrainerComponents."""

    feedback_metric: str = Field(
        default="experience/episode_return", description="Metric from stats_reporter for feedback"
    )


class CurriculumEnvConfig(CurriculumConfig):
    """Configuration for env-level curriculum with task selection."""

    task_generator: AnyTaskGeneratorConfig = Field(description="TaskGenerator configuration")
    max_task_id: int = Field(default=1000000, gt=0, description="Maximum task ID to generate")
    num_active_tasks: int = Field(default=64, gt=0, description="Number of active tasks to maintain")

    # Curriculum behavior options
    min_presentations_for_eviction: int = Field(
        default=5, gt=0, description="Minimum task presentations before eviction"
    )

    algorithm_config: Optional[
        Union[
            "DiscreteRandomConfig",
            "LearningProgressConfig",
            "PrioritizedRegretConfig",
            "RegretLearningProgressConfig",
            "CooperativeAnnealingConfig",
        ]
    ] = Field(default=None, description="Curriculum algorithm hyperparameters")

    @classmethod
    def from_mg(cls, mg_config: MettaGridConfig) -> "CurriculumEnvConfig":
        """Create a CurriculumEnvConfig from a MettaGridConfig."""
        return cls(
            task_generator=SingleTaskGenerator.Config(mg_config=mg_config),
        )

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
    )

    def model_post_init(self, __context) -> None:
        """Validate configuration after initialization."""
        super().model_post_init(__context)

        # max_task_id is inclusive (task ids are sampled from [0, max_task_id]).
        if self.num_active_tasks > self.max_task_id + 1:
            raise ValueError(
                f"num_active_tasks ({self.num_active_tasks}) cannot exceed max_task_id+1 ({self.max_task_id + 1})"
            )

    def make(self) -> "Curriculum":
        """Create a Curriculum from this configuration."""
        return Curriculum(self)


class Curriculum:
    """Base curriculum class that uses TaskGenerator to generate EnvConfigs and returns Tasks.

    Curriculum takes a CurriculumConfig, and supports get_task(). It uses the task generator
    to generate the EnvConfig and then returns a Task(env_cfg). It can optionally use a
    CurriculumAlgorithm for intelligent task selection.
    """

    def __init__(self, config: CurriculumEnvConfig, seed: int = 0):
        self._stats_cache = StatsCache()

        self._config = config
        self._task_generator = config.task_generator.create()
        self._rng = random.Random(seed)
        self._tasks: dict[int, CurriculumTask] = {}
        self._task_ids: set[int] = set()
        self._num_created = 0
        self._num_evicted = 0

        self._algorithm: CurriculumAlgorithm | None = None
        if config.algorithm_config is not None:
            self._algorithm = config.algorithm_config.create(config.num_active_tasks)

        # Always initialize task pool at capacity
        self._initialize_at_capacity()

    def get_task(self) -> CurriculumTask:
        """Sample a task from the population."""
        # Curriculum always manages the task pool - no delegation
        if len(self._tasks) < self._config.num_active_tasks:
            task = self._create_task()
        else:
            # At capacity - check if any task meets eviction criteria first
            task = None
            if self._algorithm is not None:
                evictable_tasks = [
                    tid
                    for tid in self._tasks.keys()
                    if self._algorithm.should_evict_task(tid, self._config.min_presentations_for_eviction)
                ]
                if evictable_tasks:
                    # Evict a task that meets the criteria and create a new one
                    evict_candidate = self._algorithm.recommend_eviction(evictable_tasks)
                    if evict_candidate is not None:
                        self._evict_specific_task(evict_candidate)
                        task = self._create_task()

            # If no eviction happened, choose from existing tasks
            if task is None:
                task = self._choose_task()

        task.metrics.num_scheduled += 1
        return task

    def _initialize_at_capacity(self) -> None:
        """Initialize the task pool to full capacity."""
        while len(self._tasks) < self._config.num_active_tasks:
            self._create_task()

    def _evict_specific_task(self, task_id: int) -> None:
        """Evict a specific task by ID."""
        if task_id not in self._tasks:
            return

        # Notify algorithm of eviction
        if self._algorithm is not None:
            self._algorithm.on_task_evicted(task_id)

        self._task_ids.remove(task_id)
        self._tasks.pop(task_id)
        self._num_evicted += 1

    def _choose_task(self) -> CurriculumTask:
        """Choose a task from the population using algorithm guidance."""
        if self._algorithm is not None:
            # Get algorithm's task selection preferences
            task_scores = self._algorithm.score_tasks(list(self._tasks.keys()))
            selected_id = sample_task_id_from_scores(
                task_ids=list(self._tasks.keys()),
                scores=task_scores,
                rng=self._rng,
            )
            return self._tasks[selected_id]

        # Fallback to random selection
        return self._tasks[self._rng.choice(list(self._tasks.keys()))]

    def _create_task(self) -> CurriculumTask:
        """Create a new task."""
        task_id = self._rng.randint(0, self._config.max_task_id)
        while task_id in self._task_ids:
            task_id = self._rng.randint(0, self._config.max_task_id)
        self._task_ids.add(task_id)
        generated = self._task_generator.get_task(task_id)

        task = CurriculumTask(task_id, generated.config, generated.bucket_values)
        self._tasks[task_id] = task
        self._num_created += 1

        # Notify algorithm of new task
        if self._algorithm is not None:
            self._algorithm.on_task_created(task)

        return task

    def update_task_performance(self, task_id: int, score: float):
        """Update the curriculum algorithm with task performance."""
        if self._algorithm is not None:
            self._algorithm.update_task_performance(task_id, score)

        # Invalidate stats cache since task performance affects curriculum stats
        self._stats_cache.invalidate()

    def get_base_stats(self) -> dict[str, float]:
        """Get basic curriculum statistics."""
        base_stats: dict[str, float] = {
            "num_created": float(self._num_created),
            "num_evicted": float(self._num_evicted),
            "num_completions": float(sum(task.metrics.num_completions for task in self._tasks.values())),
            "num_scheduled": float(sum(task.metrics.num_scheduled for task in self._tasks.values())),
            "num_active_tasks": float(len(self._tasks)),
        }

        # Include algorithm stats if available
        if self._algorithm is not None:
            algorithm_stats = self._algorithm.stats("algorithm/")
            base_stats.update(algorithm_stats)

        return base_stats

    def stats(self) -> dict:
        """Return curriculum statistics for logging purposes."""
        return self._stats_cache.get(self.get_base_stats)

    def get_state(self) -> dict[str, Any]:
        """Get curriculum state for checkpointing."""
        state = {
            "config": self._config.model_dump(),  # Save config for validation
            "seed": self._rng.getstate(),
            "num_created": self._num_created,
            "num_evicted": self._num_evicted,
            "tasks": {},
        }

        # Serialize task data (without env_cfg to save space)
        for task_id, task in self._tasks.items():
            state["tasks"][task_id] = {
                "num_completions": task.metrics.num_completions,
                "total_score": task.metrics.total_score,
                "mean_score": task.metrics.mean_score,
                "num_scheduled": task.metrics.num_scheduled,
                "bucket_values": task.bucket_values,
            }

        # Save algorithm state if present
        if self._algorithm is not None:
            state["algorithm_state"] = self._algorithm.get_state()

        return state

    def load_state(self, state: dict[str, Any]) -> None:
        """Load curriculum state from checkpoint."""
        # Validate config matches
        if state["config"] != self._config.model_dump():
            logger.warning("Curriculum config mismatch during restore")

        # Restore counters
        self._num_created = state["num_created"]
        self._num_evicted = state["num_evicted"]

        # Restore random state
        self._rng.setstate(state["seed"])

        # Clear existing tasks
        self._tasks.clear()
        self._task_ids.clear()

        # Restore tasks
        for task_id_str, task_data in state["tasks"].items():
            # Recreate env_cfg using task_id
            task_id = int(task_id_str)
            generated = self._task_generator.get_task(task_id)
            task = CurriculumTask(
                task_id=task_id,
                config=generated.config,
                bucket_values=task_data["bucket_values"],
                metrics=TaskMetrics(
                    num_completions=task_data["num_completions"],
                    total_score=task_data["total_score"],
                    mean_score=task_data["mean_score"],
                    num_scheduled=task_data["num_scheduled"],
                ),
            )

            self._tasks[task_id] = task
            self._task_ids.add(task_id)

        # Restore algorithm state
        if self._algorithm is not None and "algorithm_state" in state:
            self._algorithm.load_state(state["algorithm_state"])


# Import concrete config classes at the end to avoid circular imports
# ruff: noqa: E402
from metta.rl.curriculum.cooperative_annealing_algorithm import CooperativeAnnealingConfig
from metta.rl.curriculum.prioritized_regret_algorithm import PrioritizedRegretConfig
from metta.rl.curriculum.regret_learning_progress_algorithm import RegretLearningProgressConfig

__all__ = [
    "CurriculumTask",
    "CurriculumAlgorithm",
    "CurriculumAlgorithmConfig",
    "DiscreteRandomConfig",
    "DiscreteRandomAlgorithm",
    "CurriculumConfig",
    "CurriculumComponentConfig",
    "CurriculumEnvConfig",
    "Curriculum",
]


# Rebuild Pydantic model to resolve forward references
# ruff: noqa: E402
from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig  # noqa: F401

CurriculumEnvConfig.model_rebuild()
