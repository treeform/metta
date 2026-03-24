from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_update_training_dashboard_module():
    module_path = Path(__file__).resolve().parents[3] / "devops" / "cogent" / "update-training-dashboard.py"
    cogent_dir = str(module_path.parent)
    if cogent_dir not in sys.path:
        sys.path.insert(0, cogent_dir)
    spec = importlib.util.spec_from_file_location("cogent_update_training_dashboard", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeRun:
    def __init__(self, run_id: str, *, metadata: dict, summary: dict) -> None:
        self.id = run_id
        self.metadata = metadata
        self.summary = summary


def test_format_run_command_prefers_repo_relative_code_path() -> None:
    dashboard = _load_update_training_dashboard_module()

    command = dashboard._format_run_command(
        {
            "codePath": "tools/run.py",
            "args": [
                "recipes.experiment.cogsguard.train",
                "run=test-run",
                "trainer.note=two words",
            ],
        }
    )

    assert command == "./tools/run.py recipes.experiment.cogsguard.train run=test-run 'trainer.note=two words'"


def test_extract_junction_held_metric_prefers_non_avg_priority_keys() -> None:
    dashboard = _load_update_training_dashboard_module()

    metric_key, metric_value = dashboard._extract_junction_held_metric(
        {
            "env_game/cogs/aligned.junction.held.avg": 1.5,
            "env_collective/cogs/aligned.junction.held": 2.5,
        }
    )

    assert metric_key == "env_collective/cogs/aligned.junction.held"
    assert metric_value == 2.5


def test_enrich_snapshot_jobs_adds_wandb_command_metric_and_url(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    jobs = [
        {
            "job_id": 101,
            "job_name": "alice.cogsguard.20260324",
            "status": "RUNNING",
            "submitted_at": 1742284800,
            "end_at": None,
            "duration_seconds": None,
            "user": "alice@softmax.com",
            "resources": "1x[L4:4]",
        }
    ]

    fake_run = _FakeRun(
        "alice.cogsguard.20260324",
        metadata={
            "codePath": "tools/run.py",
            "args": [
                "recipes.experiment.cogsguard.train",
                "run=alice.cogsguard.20260324",
                "trainer.total_timesteps=1000000",
            ],
        },
        summary={"env_game/cogs/aligned.junction.held": 7.25},
    )
    monkeypatch.setattr(dashboard, "_load_wandb_run", lambda **_kwargs: fake_run)

    enriched = dashboard._enrich_snapshot_jobs_with_wandb(
        jobs,
        entity="metta-research",
        project="metta",
    )

    assert enriched == [
        {
            "job_id": 101,
            "job_name": "alice.cogsguard.20260324",
            "status": "RUNNING",
            "submitted_at": 1742284800,
            "end_at": None,
            "duration_seconds": None,
            "user": "alice@softmax.com",
            "resources": "1x[L4:4]",
            "wandb_url": "https://wandb.ai/metta-research/metta/runs/alice.cogsguard.20260324",
            "run_command": (
                "./tools/run.py recipes.experiment.cogsguard.train "
                "run=alice.cogsguard.20260324 trainer.total_timesteps=1000000"
            ),
            "junction_held_metric": "env_game/cogs/aligned.junction.held",
            "junction_held_value": 7.25,
        }
    ]


def test_enrich_snapshot_jobs_tolerates_wandb_lookup_failures(monkeypatch, capsys) -> None:
    dashboard = _load_update_training_dashboard_module()
    jobs = [
        {
            "job_id": 101,
            "job_name": "missing.run",
            "status": "FAILED",
            "submitted_at": 1742284800,
            "end_at": 1742285800,
            "duration_seconds": 1000,
            "user": "alice@softmax.com",
            "resources": "1x[L4:1]",
        },
        {
            "job_id": 102,
            "job_name": "present.run",
            "status": "RUNNING",
            "submitted_at": 1742284801,
            "end_at": None,
            "duration_seconds": None,
            "user": "bob@softmax.com",
            "resources": "1x[L4:4]",
        },
    ]

    fake_run = _FakeRun(
        "present.run",
        metadata={
            "codePath": "tools/run.py",
            "args": ["recipes.experiment.cogsguard.train", "run=present.run"],
        },
        summary={"env_game/cogs/aligned.junction.held": 3.5},
    )

    def _fake_load_wandb_run(*, run_id: str, **_kwargs):
        if run_id == "missing.run":
            raise RuntimeError("run not found")
        assert run_id == "present.run"
        return fake_run

    monkeypatch.setattr(dashboard, "_load_wandb_run", _fake_load_wandb_run)

    enriched = dashboard._enrich_snapshot_jobs_with_wandb(
        jobs,
        entity="metta-research",
        project="metta",
    )

    assert enriched == [
        {
            "job_id": 101,
            "job_name": "missing.run",
            "status": "FAILED",
            "submitted_at": 1742284800,
            "end_at": 1742285800,
            "duration_seconds": 1000,
            "user": "alice@softmax.com",
            "resources": "1x[L4:1]",
            "wandb_url": None,
            "run_command": None,
            "junction_held_metric": None,
            "junction_held_value": None,
        },
        {
            "job_id": 102,
            "job_name": "present.run",
            "status": "RUNNING",
            "submitted_at": 1742284801,
            "end_at": None,
            "duration_seconds": None,
            "user": "bob@softmax.com",
            "resources": "1x[L4:4]",
            "wandb_url": "https://wandb.ai/metta-research/metta/runs/present.run",
            "run_command": "./tools/run.py recipes.experiment.cogsguard.train run=present.run",
            "junction_held_metric": "env_game/cogs/aligned.junction.held",
            "junction_held_value": 3.5,
        },
    ]

    captured = capsys.readouterr()
    assert "failed to fetch W&B metadata for missing.run" in captured.err
