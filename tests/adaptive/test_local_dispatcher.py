"""Tests for LocalDispatcher local launch behavior."""

from __future__ import annotations

from typing import Any

import pytest

from metta.adaptive.dispatcher.local import LocalDispatcher
from metta.adaptive.models import JobDefinition, JobTypes


class _DummyProcess:
    _next_pid = 1000

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs
        self.pid = _DummyProcess._next_pid
        _DummyProcess._next_pid += 1
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode


def test_local_dispatcher_pins_training_jobs_to_distinct_gpus(monkeypatch: pytest.MonkeyPatch) -> None:
    launched: list[_DummyProcess] = []

    def _fake_popen(*args: Any, **kwargs: Any) -> _DummyProcess:
        process = _DummyProcess(*args, **kwargs)
        launched.append(process)
        return process

    monkeypatch.setattr("metta.adaptive.dispatcher.local.subprocess.Popen", _fake_popen)

    dispatcher = LocalDispatcher(capture_output=False, visible_gpu_ids=["0", "1"])

    job_a = JobDefinition(
        run_id="run_a",
        cmd="recipes.experiment.cogsguard.train",
        gpus=1,
        type=JobTypes.LAUNCH_TRAINING,
    )
    job_b = JobDefinition(
        run_id="run_b",
        cmd="recipes.experiment.cogsguard.train",
        gpus=1,
        type=JobTypes.LAUNCH_TRAINING,
    )

    dispatcher.dispatch(job_a)
    dispatcher.dispatch(job_b)

    assert launched[0].args[0][:2] == ["./devops/run.sh", "recipes.experiment.cogsguard.train"]
    assert launched[0].kwargs["env"]["NUM_GPUS"] == "1"
    assert launched[0].kwargs["env"]["NUM_NODES"] == "1"
    assert launched[0].kwargs["env"]["CUDA_VISIBLE_DEVICES"] == "0"
    assert launched[1].kwargs["env"]["CUDA_VISIBLE_DEVICES"] == "1"


def test_local_dispatcher_reuses_gpu_slots_after_process_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    launched: list[_DummyProcess] = []

    def _fake_popen(*args: Any, **kwargs: Any) -> _DummyProcess:
        process = _DummyProcess(*args, **kwargs)
        launched.append(process)
        return process

    monkeypatch.setattr("metta.adaptive.dispatcher.local.subprocess.Popen", _fake_popen)

    dispatcher = LocalDispatcher(capture_output=False, visible_gpu_ids=["0"])

    first_job = JobDefinition(
        run_id="run_a",
        cmd="recipes.experiment.cogsguard.train",
        gpus=1,
        type=JobTypes.LAUNCH_TRAINING,
    )
    second_job = JobDefinition(
        run_id="run_b",
        cmd="recipes.experiment.cogsguard.train",
        gpus=1,
        type=JobTypes.LAUNCH_TRAINING,
    )

    dispatcher.dispatch(first_job)
    launched[0].returncode = 0

    dispatcher.dispatch(second_job)

    assert launched[1].kwargs["env"]["CUDA_VISIBLE_DEVICES"] == "0"


def test_local_dispatcher_does_not_pin_eval_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    launched: list[_DummyProcess] = []

    def _fake_popen(*args: Any, **kwargs: Any) -> _DummyProcess:
        process = _DummyProcess(*args, **kwargs)
        launched.append(process)
        return process

    monkeypatch.setattr("metta.adaptive.dispatcher.local.subprocess.Popen", _fake_popen)

    dispatcher = LocalDispatcher(capture_output=False, visible_gpu_ids=["0", "1"])
    eval_job = JobDefinition(run_id="run_eval", cmd="recipes.experiment.cogsguard.evaluate", type=JobTypes.LAUNCH_EVAL)

    dispatcher.dispatch(eval_job)

    assert launched[0].args[0][:3] == ["uv", "run", "./tools/run.py"]
    assert "CUDA_VISIBLE_DEVICES" not in launched[0].kwargs["env"]
    assert "NUM_GPUS" not in launched[0].kwargs["env"]


def test_local_dispatcher_raises_when_no_free_gpu_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("metta.adaptive.dispatcher.local.subprocess.Popen", _DummyProcess)

    dispatcher = LocalDispatcher(capture_output=False, visible_gpu_ids=["0"])
    dispatcher.dispatch(
        JobDefinition(run_id="run_a", cmd="recipes.experiment.cogsguard.train", gpus=1, type=JobTypes.LAUNCH_TRAINING)
    )

    with pytest.raises(RuntimeError, match="Not enough free local GPUs"):
        dispatcher.dispatch(
            JobDefinition(
                run_id="run_b",
                cmd="recipes.experiment.cogsguard.train",
                gpus=1,
                type=JobTypes.LAUNCH_TRAINING,
            )
        )


def test_local_dispatcher_serializes_list_args_as_json(monkeypatch: pytest.MonkeyPatch) -> None:
    launched: list[_DummyProcess] = []

    def _fake_popen(*args: Any, **kwargs: Any) -> _DummyProcess:
        process = _DummyProcess(*args, **kwargs)
        launched.append(process)
        return process

    monkeypatch.setattr("metta.adaptive.dispatcher.local.subprocess.Popen", _fake_popen)

    dispatcher = LocalDispatcher(capture_output=False, visible_gpu_ids=["0"])
    dispatcher.dispatch(
        JobDefinition(
            run_id="run_a",
            cmd="recipes.experiment.cogsguard.train",
            gpus=1,
            type=JobTypes.LAUNCH_TRAINING,
            args={"variants": ["milestones", "credit"]},
        )
    )

    assert 'variants=["milestones","credit"]' in launched[0].args[0]


def test_local_dispatcher_honors_explicit_empty_cuda_visible_devices(monkeypatch: pytest.MonkeyPatch) -> None:
    def _unexpected_nvidia_smi(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("nvidia-smi should not run when CUDA_VISIBLE_DEVICES is explicitly empty")

    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    monkeypatch.setattr("metta.adaptive.dispatcher.local.subprocess.run", _unexpected_nvidia_smi)

    assert LocalDispatcher._discover_visible_gpu_ids() == []


def test_local_dispatcher_respects_explicit_empty_visible_gpu_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    def _unexpected_discovery() -> list[str]:
        raise AssertionError("GPU discovery should not run when visible_gpu_ids is explicitly empty")

    monkeypatch.setattr(LocalDispatcher, "_discover_visible_gpu_ids", staticmethod(_unexpected_discovery))

    dispatcher = LocalDispatcher(capture_output=False, visible_gpu_ids=[])

    assert dispatcher._visible_gpu_ids == ()
