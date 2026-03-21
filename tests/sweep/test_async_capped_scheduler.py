"""Tests for AsyncCappedOptimizingScheduler behavior."""

from typing import Any

from metta.adaptive.models import JobTypes
from metta.sweep.parameter_config import ParameterConfig
from metta.sweep.protein_config import ProteinConfig
from metta.sweep.schedulers.async_capped import (
    AsyncCappedOptimizingScheduler,
    AsyncCappedSchedulerConfig,
)
from tests.helpers.sweep import make_run as _run


def _basic_protein_config() -> ProteinConfig:
    return ProteinConfig(
        metric="test_metric",
        goal="maximize",
        parameters={
            "lr": ParameterConfig(
                min=0.001,
                max=0.01,
                distribution="log_normal",
                mean=0.003,
                scale="auto",
            )
        },
    )


def _scheduler(**kwargs: Any) -> AsyncCappedOptimizingScheduler:
    return AsyncCappedOptimizingScheduler(
        AsyncCappedSchedulerConfig(
            recipe_module="test.module",
            train_entrypoint="train",
            eval_entrypoint="evaluate",
            experiment_id="test_async",
            protein_config=_basic_protein_config(),
            max_concurrent_evals=1,
            **kwargs,
        )
    )


def _fixed_suggestions(value: float = 0.003):
    return lambda observations, n_suggestions=1: [{"lr": value} for _ in range(n_suggestions)]


class TestAsyncCappedOptimizingScheduler:
    def test_training_fills_slots(self):
        scheduler = _scheduler(max_trials=5)
        scheduler.optimizer.suggest = _fixed_suggestions()  # type: ignore

        jobs = scheduler.schedule([], available_training_slots=3)

        assert len(jobs) == 3
        assert all(job.type == JobTypes.LAUNCH_TRAINING for job in jobs)

    def test_eval_capped_one_at_a_time(self):
        scheduler = _scheduler(max_trials=10)
        scheduler.optimizer.suggest = _fixed_suggestions()  # type: ignore
        runs = [
            _run("r1", completed_training=True),
            _run("r2", completed_training=True),
        ]

        jobs_1 = scheduler.schedule(runs, available_training_slots=0)
        jobs_2 = scheduler.schedule(runs, available_training_slots=0)

        assert len(jobs_1) == 1
        assert jobs_1[0].type == JobTypes.LAUNCH_EVAL
        assert jobs_2 == []

    def test_fantasies_include_pending(self):
        scheduler = _scheduler(max_trials=10, liar_strategy="mean")
        runs = [
            _run(
                "done",
                completed_training=True,
                started_eval=True,
                evaluated=True,
                summary={
                    "sweep/score": 0.5,
                    "sweep/cost": 100.0,
                    "sweep/suggestion": {"lr": 0.004},
                },
            ),
            _run("p1", summary={"sweep/suggestion": {"lr": 0.002}}),
            _run("p2", summary={"sweep/suggestion": {"lr": 0.006}}),
        ]
        captured: dict[str, int] = {}

        def fake_suggest(observations, n_suggestions=1):
            captured["num_obs"] = len(observations)
            return [{"lr": 0.003} for _ in range(n_suggestions)]

        scheduler.optimizer.suggest = fake_suggest  # type: ignore
        jobs = scheduler.schedule(runs, available_training_slots=1)

        assert captured["num_obs"] == 3
        assert len(jobs) == 1
        assert jobs[0].type == JobTypes.LAUNCH_TRAINING

    def test_ignores_runs_with_mismatched_sweep_config_hash(self):
        scheduler = _scheduler(max_trials=1, sweep_config_hash="expected")
        scheduler.optimizer.suggest = _fixed_suggestions()  # type: ignore

        jobs = scheduler.schedule(
            [
                _run(
                    "other_hash",
                    completed_training=True,
                    started_eval=True,
                    evaluated=True,
                    summary={
                        "sweep/config_hash": "other",
                        "sweep/score": 0.2,
                        "sweep/suggestion": {"lr": 0.002},
                    },
                )
            ],
            available_training_slots=1,
        )

        assert len(jobs) == 1
        assert jobs[0].type == JobTypes.LAUNCH_TRAINING

    def test_pending_local_training_counts_before_store_hydrates(self):
        scheduler = _scheduler(max_trials=2, liar_strategy="mean")
        observed_batches: list[list[dict[str, float | dict[str, float]]]] = []

        def fake_suggest(observations, n_suggestions=1):
            observed_batches.append(list(observations))
            return [{"lr": 0.002 + 0.001 * len(observed_batches)} for _ in range(n_suggestions)]

        scheduler.optimizer.suggest = fake_suggest  # type: ignore
        first_jobs = scheduler.schedule([], available_training_slots=1)
        second_jobs = scheduler.schedule([], available_training_slots=1)

        assert len(first_jobs) == len(second_jobs) == 1
        assert observed_batches[0] == []
        assert len(observed_batches[1]) == 1
        assert observed_batches[1][0]["suggestion"] == first_jobs[0].metadata["sweep/suggestion"]

    def test_pending_local_training_respects_max_trials(self):
        scheduler = _scheduler(max_trials=1)
        scheduler.optimizer.suggest = _fixed_suggestions()  # type: ignore

        assert len(scheduler.schedule([], available_training_slots=1)) == 1
        assert scheduler.schedule([], available_training_slots=1) == []

    def test_missing_store_run_retries_after_grace_refresh(self):
        scheduler = _scheduler(max_trials=1)
        scheduler.optimizer.suggest = _fixed_suggestions()  # type: ignore

        first_jobs = scheduler.schedule([], available_training_slots=1)

        assert len(first_jobs) == 1
        assert scheduler.schedule([], available_training_slots=1) == []

        retry_jobs = scheduler.schedule([], available_training_slots=1)

        assert len(retry_jobs) == 1
        assert first_jobs[0].run_id.startswith("test_async_trial_0001_")
        assert retry_jobs[0].run_id.startswith("test_async_trial_0001_")
