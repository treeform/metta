"""TrainerComponent wrappers for non-env curricula (FCP, config overrides)."""

from __future__ import annotations

import logging
from abc import abstractmethod
from typing import Any

from metta.rl.curriculum.curriculum import Curriculum
from metta.rl.curriculum.pool_source import PoolSource
from metta.rl.curriculum.task_generator import PolicyPoolGenerator
from metta.rl.curriculum.types import CurriculumTask
from metta.rl.training.component import TrainerComponent

logger = logging.getLogger(__name__)


class CurriculumComponent(TrainerComponent):
    """Adaptive curriculum that runs per-epoch as a TrainerComponent.

    Reads a feedback metric from stats_reporter, updates the algorithm,
    selects a new task, and applies it via _apply_task().
    """

    _master_only = True

    def __init__(self, curriculum: Curriculum, feedback_metric: str, name: str):
        super().__init__(epoch_interval=1, step_interval=0)
        self._curriculum = curriculum
        self._feedback_metric = feedback_metric
        self._name = name
        self._current_task = curriculum.get_task()

    def register(self, context: Any) -> None:
        super().register(context)
        self._apply_task(self._current_task)

    def on_epoch_end(self, epoch: int) -> None:
        score = self._read_metric()
        if score is not None:
            self._current_task.complete(score)
            self._curriculum.update_task_performance(self._current_task.task_id, score)
        self._current_task = self._curriculum.get_task()
        self._apply_task(self._current_task)

    def _read_metric(self) -> float | None:
        stats_reporter = getattr(self.context, "stats_reporter", None)
        if stats_reporter is None:
            return None
        payload = stats_reporter.get_latest_payload()
        if payload is None:
            return None
        return payload.get(self._feedback_metric)

    @abstractmethod
    def _apply_task(self, task: CurriculumTask) -> None: ...


class PolicyPoolComponent(CurriculumComponent):
    """Fictitious co-play: swaps a frozen policy's weights from a checkpoint pool.

    Pool sources provide checkpoint URIs (leaderboard, training run, local dir).
    The curriculum algorithm selects which checkpoint to load, scored by
    the feedback metric (e.g., win rate, episode return).
    """

    def __init__(
        self,
        curriculum: Curriculum,
        feedback_metric: str,
        target_policy_name: str,
        sources: list[PoolSource],
        name: str = "fcp",
    ):
        super().__init__(curriculum, feedback_metric, name)
        self._target_policy_name = target_policy_name
        self._sources = sources
        self._generator: PolicyPoolGenerator = curriculum._task_generator  # type: ignore[assignment]

    def register(self, context: Any) -> None:
        # Skip CurriculumComponent.register's _apply_task — the initial task
        # from __init__ has an empty config because the pool was empty.
        TrainerComponent.register(self, context)
        # Populate pool, then draw and apply a real task.
        self._fetch_sources()
        self._current_task = self._curriculum.get_task()
        self._apply_task(self._current_task)

    def _fetch_sources(self) -> None:
        for source in self._sources:
            for uri in source.fetch(self.context):
                self._generator.add_checkpoint(uri)

    def on_epoch_end(self, epoch: int) -> None:
        super().on_epoch_end(epoch)

    def _apply_task(self, task: CurriculumTask) -> None:
        uri = task.config
        if not uri:
            return
        from mettagrid.policy.loader import initialize_or_load_policy  # noqa: PLC0415
        from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri  # noqa: PLC0415

        spec = policy_spec_from_uri(uri)
        policy_env_info = self.context.policy_assets.get(self._target_policy_name).policy_env_info
        device = str(self.context.device)
        new_policy = initialize_or_load_policy(policy_env_info, spec, device_override=device)
        new_policy.eval()
        for param in new_policy.parameters():
            param.requires_grad = False
        self.context.policy_assets.replace(self._target_policy_name, new_policy)
        logger.info("FCP: loaded %s into frozen policy '%s'", uri, self._target_policy_name)
