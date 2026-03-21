from importlib import import_module
from types import SimpleNamespace

from metta.abtest.experiment import ABRun

run_ab_test = import_module("tools.run_ab_test")

RUN = ABRun(experiment="exp", variant="A", index=0, run_id="r0", args=["train", "arena", "run=test"])
RUN_2 = ABRun(experiment="exp", variant="B", index=1, run_id="r1", args=["train", "arena", "run=test-2"])


def test_skypilot_cmd_keeps_launch_flags_without_confirm_false() -> None:
    cmd = run_ab_test._cmd_for_run(
        RUN,
        tool_tokens=["arena.train"],
        cfg=run_ab_test.LaunchConfig(
            skypilot=True,
            dry_run=True,
            parallel=1,
            gpus=2,
            nodes=3,
            cpus=8,
            spot=True,
            max_runtime_hours=1.5,
        ),
    )

    assert cmd[:5] == ["uv", "run", "--active", "devops/skypilot/launch.py", "arena.train"]
    assert cmd[5:-4] == [
        "--gpus",
        "2",
        "--nodes",
        "3",
        "--cpus",
        "8",
        "--max-runtime-hours",
        "1.5",
        "--spot",
        "--dry-run",
    ]
    assert cmd[-4:] == ["--", "train", "arena", "run=test"]
    assert "--confirm=false" not in cmd


def test_main_local_execution_keeps_running_after_failures(monkeypatch) -> None:
    launched: list[list[str]] = []
    exit_codes = iter([1, 0])

    monkeypatch.setattr(run_ab_test, "_load_experiment", lambda _path: SimpleNamespace(tool=["arena.train"]))
    monkeypatch.setattr(run_ab_test, "materialize_runs", lambda _exp: [RUN, RUN_2])
    monkeypatch.setattr(run_ab_test, "_print_cmd", lambda _cmd: None)

    def fake_run_one(cmd: list[str]) -> int:
        launched.append(cmd)
        return next(exit_codes)

    monkeypatch.setattr(run_ab_test, "_run_one", fake_run_one)

    assert run_ab_test.main(["/tmp/exp.py", "--parallel", "1"]) == 1
    assert launched == [
        ["uv", "run", "--active", "tools/run.py", "arena.train", *RUN.args],
        ["uv", "run", "--active", "tools/run.py", "arena.train", *RUN_2.args],
    ]


def test_main_skypilot_stops_on_first_failure(monkeypatch) -> None:
    launched: list[list[str]] = []
    exit_codes = iter([7, 0])

    monkeypatch.setattr(run_ab_test, "_load_experiment", lambda _path: SimpleNamespace(tool=["arena.train"]))
    monkeypatch.setattr(run_ab_test, "materialize_runs", lambda _exp: [RUN, RUN_2])
    monkeypatch.setattr(run_ab_test, "_print_cmd", lambda _cmd: None)

    def fake_run_one(cmd: list[str]) -> int:
        launched.append(cmd)
        return next(exit_codes)

    monkeypatch.setattr(run_ab_test, "_run_one", fake_run_one)

    assert run_ab_test.main(["/tmp/exp.py", "--skypilot"]) == 7
    assert launched == [["uv", "run", "--active", "devops/skypilot/launch.py", "arena.train", "--", *RUN.args]]
