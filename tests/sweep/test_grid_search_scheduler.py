"""Tests for GridSearchScheduler behavior."""

from typing import Any

from metta.adaptive.models import JobTypes
from metta.sweep.parameter_config import CategoricalParameterConfig
from metta.sweep.schedulers.grid_search import GridSearchScheduler, GridSearchSchedulerConfig
from tests.helpers.sweep import make_run as _run


def _scheduler(params: dict[str, Any], **kwargs: Any) -> GridSearchScheduler:
    return GridSearchScheduler(GridSearchSchedulerConfig(parameters=params, **kwargs))


def test_grid_scheduler_basic_flow():
    scheduler = _scheduler(
        {
            "model.color": CategoricalParameterConfig(choices=["red", "blue"]),
            "trainer.device": ["cpu", "cuda"],
        },
        experiment_id="grid_exp",
        max_trials=3,
    )

    jobs = scheduler.schedule([], available_training_slots=2)
    assert len(jobs) == 2
    assert all(job.type == JobTypes.LAUNCH_TRAINING for job in jobs)
    for job in jobs:
        suggestion = job.metadata["sweep/suggestion"]
        assert suggestion["model.color"] in {"red", "blue"}
        assert suggestion["trainer.device"] in {"cpu", "cuda"}

    assert scheduler.schedule([_run(job.run_id) for job in jobs], available_training_slots=0) == []

    jobs3 = scheduler.schedule([_run(job.run_id, completed_training=True) for job in jobs], available_training_slots=0)
    assert len(jobs3) == 2
    assert all(job.type == JobTypes.LAUNCH_EVAL for job in jobs3)

    completed_runs = [
        _run(job.run_id, completed_training=True, started_eval=True, evaluated=True, summary=job.metadata)
        for job in jobs
    ]
    jobs4 = scheduler.schedule(completed_runs, available_training_slots=1)
    assert len(jobs4) == 1
    assert jobs4[0].type == JobTypes.LAUNCH_TRAINING
    assert scheduler.is_experiment_complete(
        completed_runs + [_run(jobs4[0].run_id, completed_training=True, started_eval=True, evaluated=True)]
    )


def test_grid_scheduler_ignores_non_categorical_leaves():
    scheduler = _scheduler(
        {
            "policy_assets.learner0.optimizer.device": ["cpu", "cuda"],
            "policy_assets.learner0.optimizer.learning_rate": 1e-3,
        },
        experiment_id="grid_bad",
    )

    jobs = scheduler.schedule([], available_training_slots=1)
    suggestion = jobs[0].metadata["sweep/suggestion"]
    assert len(jobs) == 1
    assert suggestion["policy_assets.learner0.optimizer.device"] in {"cpu", "cuda"}
    assert "policy_assets.learner0.optimizer.learning_rate" not in suggestion


def test_grid_scheduler_accepts_list_and_nested_config():
    scheduler = _scheduler(
        {
            "policy_assets.learner0.optimizer.device": ["cpu", "cuda"],
            "model.color": CategoricalParameterConfig(choices=["red", "blue"]),
        },
        experiment_id="grid_ok",
    )

    jobs = scheduler.schedule([], available_training_slots=1)
    suggestion = jobs[0].metadata["sweep/suggestion"]
    assert len(jobs) == 1
    assert suggestion["policy_assets.learner0.optimizer.device"] in {"cpu", "cuda"}
    assert suggestion["model.color"] in {"red", "blue"}


def test_grid_scheduler_resume_hydrates_from_runs():
    scheduler = _scheduler(
        {
            "model.color": CategoricalParameterConfig(choices=["red", "blue"]),
            "trainer.device": ["cpu", "cuda"],
        },
        experiment_id="grid_resume",
    )
    used_suggestions = [
        {"model.color": "red", "trainer.device": "cpu"},
        {"model.color": "red", "trainer.device": "cuda"},
    ]
    completed_runs = [
        _run(
            f"grid_resume_trial_{index:04d}",
            completed_training=True,
            started_eval=True,
            evaluated=True,
            summary={"sweep/suggestion": suggestion},
        )
        for index, suggestion in enumerate(used_suggestions, start=1)
    ]

    jobs = scheduler.schedule(completed_runs, available_training_slots=2)
    launched = [{**job.metadata["sweep/suggestion"]} for job in jobs]
    assert len(jobs) == 2
    for suggestion in launched:
        assert suggestion["model.color"] == "blue"
        assert suggestion["trainer.device"] in {"cpu", "cuda"}
    assert {(suggestion["model.color"], suggestion["trainer.device"]) for suggestion in used_suggestions}.isdisjoint(
        {(suggestion["model.color"], suggestion["trainer.device"]) for suggestion in launched}
    )


def test_grid_scheduler_eval_throttling():
    scheduler = _scheduler(
        {
            "model.color": CategoricalParameterConfig(choices=["red", "blue"]),
            "trainer.device": ["cpu", "cuda"],
        },
        experiment_id="grid_throttle",
        max_concurrent_evals=1,
    )

    jobs = scheduler.schedule(
        [_run("r1", completed_training=True), _run("r2", completed_training=True)],
        available_training_slots=5,
    )
    eval_jobs = [job for job in jobs if job.type == JobTypes.LAUNCH_EVAL]
    train_jobs = [job for job in jobs if job.type == JobTypes.LAUNCH_TRAINING]
    assert len(eval_jobs) == 1
    assert 1 <= len(train_jobs) <= 5


def test_grid_scheduler_ignores_runs_with_mismatched_sweep_config_hash():
    scheduler = _scheduler(
        {"model.color": CategoricalParameterConfig(choices=["red", "blue"])},
        experiment_id="grid_hash",
        max_trials=1,
        sweep_config_hash="expected",
    )

    jobs = scheduler.schedule(
        [
            _run(
                "other_hash",
                completed_training=True,
                started_eval=True,
                evaluated=True,
                summary={
                    "sweep/config_hash": "other",
                    "sweep/suggestion": {"model.color": "red"},
                },
            )
        ],
        available_training_slots=1,
    )

    assert len(jobs) == 1
    assert jobs[0].type == JobTypes.LAUNCH_TRAINING
