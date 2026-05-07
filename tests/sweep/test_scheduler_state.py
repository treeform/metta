import pytest

from metta.sweep.schedulers.common import extract_suggestion
from metta.sweep.schedulers.state import SchedulerState
from tests.helpers.sweep import make_run as _run


def test_scheduler_state_refresh_and_transitions():
    state = SchedulerState()
    pending = _run("pending", started_training=False)
    in_eval = _run("in_eval", completed_training=True, started_eval=True, summary={"sweep/suggestion": {"lr": 0.01}})
    completed = _run(
        "done",
        completed_training=True,
        started_eval=True,
        evaluated=True,
        summary={"sweep/suggestion": {"lr": 0.02}},
    )

    state.refresh([pending, in_eval, completed], force_eval=True)
    assert state.runs_in_training == {"pending"}
    assert state.runs_pending_force_eval == {"in_eval"}
    assert state.runs_in_eval == {"in_eval"}
    assert state.in_progress_suggestions["in_eval"] == {"lr": 0.01}
    assert "done" not in state.in_progress_suggestions

    state.mark_eval_scheduled("in_eval")
    assert state.runs_pending_force_eval == set()
    assert state.runs_in_eval == {"in_eval"}

    state.refresh(
        [
            pending,
            _run(
                "in_eval",
                completed_training=True,
                started_eval=True,
                evaluated=True,
                summary={"sweep/suggestion": {"lr": 0.01}},
            ),
        ],
        force_eval=False,
    )
    assert "in_eval" in state.runs_completed
    assert "in_eval" not in state.in_progress_suggestions
    assert state.eval_capacity(max_concurrent_evals=1) == 1


def test_force_eval_counts_capacity_and_is_one_shot():
    state = SchedulerState()
    run = _run("r1", completed_training=True, started_eval=True)

    state.refresh([run], force_eval=True)
    assert state.runs_pending_force_eval == {"r1"}
    assert state.runs_in_eval == {"r1"}
    assert state.eval_capacity(max_concurrent_evals=1) == 0

    state.mark_eval_scheduled("r1")
    state.refresh([run], force_eval=True)
    assert state.runs_pending_force_eval == set()


def test_training_done_no_eval_keeps_eval_tracking():
    state = SchedulerState()
    state.refresh([_run("r_eval", completed_training=True, started_eval=True)], force_eval=False)
    state.refresh([_run("r_eval", completed_training=True)], force_eval=False)
    assert state.runs_in_eval == {"r_eval"}
    assert state.runs_in_training == set()


def test_suggestion_caching_is_sticky():
    state = SchedulerState()
    state.refresh([_run("r_sugg", summary={"sweep/suggestion": {"lr": 0.1}})], force_eval=False)
    state.refresh([_run("r_sugg", summary={"sweep/suggestion": {"lr": 0.2}})], force_eval=False)
    assert state.in_progress_suggestions["r_sugg"]["lr"] == 0.1


def test_unpersisted_training_is_released_after_grace_refresh():
    state = SchedulerState()
    state.mark_training_scheduled("local", {"lr": 0.1})

    state.refresh([], force_eval=False)
    assert state.runs_in_training == {"local"}
    assert state.in_progress_suggestions == {"local": {"lr": 0.1}}

    state.refresh([], force_eval=False)
    assert state.runs_in_training == set()
    assert state.in_progress_suggestions == {}


def test_model_dump_roundtrip():
    state = SchedulerState(
        runs_in_training={"t1"},
        runs_in_eval={"e1"},
        runs_completed={"c1"},
        runs_pending_force_eval={"p1"},
        in_progress_suggestions={"t1": {"lr": 0.3}},
        runs_awaiting_persistence={"t1": 1},
    )

    restored = SchedulerState.model_validate(state.model_dump())
    assert restored.runs_in_training == {"t1"}
    assert restored.runs_in_eval == {"e1"}
    assert restored.runs_completed == {"c1"}
    assert restored.runs_pending_force_eval == {"p1"}
    assert restored.in_progress_suggestions == {"t1": {"lr": 0.3}}
    assert restored.runs_awaiting_persistence == {"t1": 1}


def test_model_validate_requires_complete_state():
    with pytest.raises(KeyError):
        SchedulerState.model_validate({"runs_in_training": []})


def test_extract_suggestion_reads_flattened_summary_keys():
    assert extract_suggestion(
        _run(
            "flat",
            summary={
                "sweep/suggestion.lr": 0.01,
                "sweep/suggestion.batch_size": 64,
                "other": "ignored",
            },
        )
    ) == {"lr": 0.01, "batch_size": 64}
