"""Tests for Hyperband scheduler behavior and promotion flow."""

from datetime import datetime, timezone

from metta.adaptive.models import JobTypes, RunInfo
from metta.sweep.parameter_config import ParameterConfig
from metta.sweep.protein_config import ProteinConfig
from metta.sweep.schedulers.hyperband import HyperbandScheduler, HyperbandSchedulerConfig


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _protein_config() -> ProteinConfig:
    return ProteinConfig(
        metric="test_metric",
        goal="maximize",
        parameters={
            "trainer.optimizer.learning_rate": ParameterConfig(
                min=1e-4,
                max=1e-2,
                distribution="log_normal",
                mean=1e-3,
                scale="auto",
            )
        },
    )


def test_hyperband_launches_first_rung_jobs_with_min_budget() -> None:
    cfg = HyperbandSchedulerConfig(
        experiment_id="hb_launch",
        protein_config=_protein_config(),
        max_trials=5,
        min_resource=100,
        max_resource=300,
        reduction_factor=3,
    )
    scheduler = HyperbandScheduler(cfg)
    scheduler.optimizer.suggest = lambda observations, n_suggestions=1: [  # type: ignore[method-assign]
        {"trainer.optimizer.learning_rate": 1e-3 + i * 1e-4} for i in range(n_suggestions)
    ]

    jobs = scheduler.schedule([], available_training_slots=2)

    assert len(jobs) == 2
    assert all(job.type == JobTypes.LAUNCH_TRAINING for job in jobs)
    for job in jobs:
        assert job.overrides["trainer.total_timesteps"] == 100
        assert job.metadata["sweep/hyperband/bracket"] == 1
        assert job.metadata["sweep/hyperband/rung"] == 0
        assert job.metadata["sweep/hyperband/budget"] == 100
        assert job.metadata["sweep/hyperband/root_run_id"] == job.run_id
        assert "sweep/suggestion" in job.metadata


def test_hyperband_uses_full_trial_budget_across_brackets() -> None:
    cfg = HyperbandSchedulerConfig(
        experiment_id="hb_full_budget",
        protein_config=_protein_config(),
        max_trials=6,
        min_resource=100,
        max_resource=300,
        reduction_factor=3,
    )
    scheduler = HyperbandScheduler(cfg)
    scheduler.optimizer.suggest = lambda observations, n_suggestions=1: [  # type: ignore[method-assign]
        {"trainer.optimizer.learning_rate": 1e-3 + i * 1e-4} for i in range(n_suggestions)
    ]

    jobs = scheduler.schedule([], available_training_slots=10)

    assert len(jobs) == 6
    assert [job.overrides["trainer.total_timesteps"] for job in jobs] == [100, 100, 100, 300, 300, 300]
    assert [job.metadata["sweep/hyperband/bracket"] for job in jobs] == [1, 1, 1, 0, 0, 0]


def test_hyperband_promotes_best_completed_run_to_next_budget() -> None:
    cfg = HyperbandSchedulerConfig(
        experiment_id="hb_promote",
        protein_config=_protein_config(),
        max_trials=5,
        min_resource=100,
        max_resource=300,
        reduction_factor=3,
    )
    scheduler = HyperbandScheduler(cfg)
    scheduler.optimizer.suggest = lambda observations, n_suggestions=1: []  # type: ignore[method-assign]

    runs = []
    for run_id, score in [("run_a", 0.2), ("run_b", 0.8), ("run_c", 0.5)]:
        runs.append(
            RunInfo(
                run_id=run_id,
                created_at=_now(),
                last_updated_at=_now(),
                has_started_training=True,
                has_completed_training=True,
                has_started_eval=True,
                has_been_evaluated=True,
                has_failed=False,
                summary={
                    "sweep/score": score,
                    "sweep/cost": 1.0,
                    "sweep/suggestion": {"trainer.optimizer.learning_rate": 1e-3},
                    "sweep/hyperband/bracket": 1,
                    "sweep/hyperband/rung": 0,
                    "sweep/hyperband/budget": 100,
                    "sweep/hyperband/root_run_id": run_id,
                    "sweep/config_hash": "hash",
                },
            )
        )

    scheduler.config.sweep_config_hash = "hash"
    jobs = scheduler.schedule(runs, available_training_slots=1)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.type == JobTypes.LAUNCH_TRAINING
    assert job.overrides["trainer.total_timesteps"] == 300
    assert job.overrides["initial_policy_uri"] == "s3://softmax-public/policies/run_b:latest"
    assert job.metadata["sweep/hyperband/bracket"] == 1
    assert job.metadata["sweep/hyperband/rung"] == 1
    assert job.metadata["sweep/hyperband/parent_run_id"] == "run_b"
    assert job.metadata["sweep/hyperband/root_run_id"] == "run_b"


def test_hyperband_retries_failed_promotion_slot_for_same_root() -> None:
    cfg = HyperbandSchedulerConfig(
        experiment_id="hb_retry_failed_promotion",
        protein_config=_protein_config(),
        max_trials=5,
        min_resource=100,
        max_resource=300,
        reduction_factor=3,
    )
    scheduler = HyperbandScheduler(cfg)
    scheduler.optimizer.suggest = lambda observations, n_suggestions=1: []  # type: ignore[method-assign]

    runs = []
    for run_id, score in [("run_a", 0.2), ("run_b", 0.8), ("run_c", 0.5)]:
        runs.append(
            RunInfo(
                run_id=run_id,
                created_at=_now(),
                last_updated_at=_now(),
                has_started_training=True,
                has_completed_training=True,
                has_started_eval=True,
                has_been_evaluated=True,
                has_failed=False,
                summary={
                    "sweep/score": score,
                    "sweep/cost": 1.0,
                    "sweep/suggestion": {"trainer.optimizer.learning_rate": 1e-3},
                    "sweep/hyperband/bracket": 1,
                    "sweep/hyperband/rung": 0,
                    "sweep/hyperband/budget": 100,
                    "sweep/hyperband/root_run_id": run_id,
                    "sweep/config_hash": "hash",
                },
            )
        )

    runs.append(
        RunInfo(
            run_id="run_b_rung1_failed",
            created_at=_now(),
            last_updated_at=_now(),
            has_started_training=True,
            has_completed_training=False,
            has_started_eval=False,
            has_been_evaluated=False,
            has_failed=True,
            summary={
                "sweep/hyperband/bracket": 1,
                "sweep/hyperband/rung": 1,
                "sweep/hyperband/budget": 300,
                "sweep/hyperband/parent_run_id": "run_b",
                "sweep/hyperband/root_run_id": "run_b",
                "sweep/config_hash": "hash",
            },
        )
    )

    scheduler.config.sweep_config_hash = "hash"
    jobs = scheduler.schedule(runs, available_training_slots=1)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.overrides["trainer.total_timesteps"] == 300
    assert job.overrides["initial_policy_uri"] == "s3://softmax-public/policies/run_b:latest"
    assert job.metadata["sweep/hyperband/parent_run_id"] == "run_b"
    assert job.metadata["sweep/hyperband/root_run_id"] == "run_b"
