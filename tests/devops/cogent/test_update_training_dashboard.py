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
    def __init__(
        self,
        run_id: str,
        *,
        metadata: dict,
        summary: dict,
        state: str = "finished",
        created_at: str = "2026-03-24T12:00:00Z",
        username: str = "relhsoftmax",
        name: str | None = None,
        display_name: str | None = None,
        url: str | None = None,
        tags: list[str] | None = None,
    ) -> None:
        self.id = run_id
        self.name = name or run_id
        self.display_name = display_name or self.name
        self.metadata = metadata
        self.summary = summary
        self.state = state
        self.created_at = created_at
        self.user = type("User", (), {"username": username, "name": username})()
        self.url = url or f"https://wandb.ai/metta-research/metta/runs/{run_id}"
        self.tags = tags or []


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


def test_build_wandb_snapshot_job_records_adds_sandbox_run(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    fake_run = _FakeRun(
        "alice.cogsguard.20260324",
        metadata={
            "codePath": "tools/run.py",
            "host": "alice-sandbox-1",
            "args": [
                "recipes.experiment.cogsguard.train",
                "run=alice.cogsguard.20260324",
                "trainer.total_timesteps=1000000",
            ],
        },
        summary={"env_game/cogs/aligned.junction.held": 7.25},
        state="running",
        tags=["user:alice"],
    )
    monkeypatch.setattr(dashboard, "_load_recent_wandb_runs", lambda **_kwargs: [fake_run])

    enriched = dashboard._build_wandb_snapshot_job_records(
        entity="metta-research",
        project="metta",
        managed_job_names=set(),
    )

    assert enriched == [
        {
            "job_id": "alice.cogsguard.20260324",
            "job_name": "alice.cogsguard.20260324",
            "wandb_run_id": "alice.cogsguard.20260324",
            "status": "RUNNING",
            "submitted_at": 1774353600,
            "end_at": None,
            "duration_seconds": None,
            "user": "alice",
            "resources": "",
            "wandb_url": "https://wandb.ai/metta-research/metta/runs/alice.cogsguard.20260324",
            "run_command": (
                "./tools/run.py recipes.experiment.cogsguard.train "
                "run=alice.cogsguard.20260324 trainer.total_timesteps=1000000"
            ),
            "junction_held_metric": "env_game/cogs/aligned.junction.held",
            "junction_held_value": 7.25,
            "latest_step": None,
            "host": "alice-sandbox-1",
        }
    ]


def test_build_wandb_snapshot_job_records_captures_latest_step(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    fake_run = _FakeRun(
        "teacher.run",
        metadata={
            "codePath": "tools/run.py",
            "host": "teacher-sandbox-2",
            "args": [
                "recipes.experiment.cogsguard.train",
                "run=teacher.run",
            ],
        },
        summary={
            "env_game/cogs/aligned.junction.held": 2.5,
            "metric/agent_step": 700_000_000,
        },
        state="running",
        tags=["user:teacher"],
    )
    monkeypatch.setattr(dashboard, "_load_recent_wandb_runs", lambda **_kwargs: [fake_run])

    enriched = dashboard._build_wandb_snapshot_job_records(
        entity="metta-research",
        project="metta",
        managed_job_names=set(),
    )

    assert enriched[0]["latest_step"] == 700_000_000


def test_extract_latest_step_prefers_metric_agent_step() -> None:
    dashboard = _load_update_training_dashboard_module()

    latest_step = dashboard._extract_latest_step(
        {
            "metric/agent_step": 700_000_000,
            "_step": 42,
        }
    )

    assert latest_step == 700_000_000


def test_build_wandb_snapshot_job_records_ignores_local_runs(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    local_run = _FakeRun(
        "present.run",
        metadata={
            "codePath": "tools/run.py",
            "host": "mbp.local",
            "args": ["recipes.experiment.cogsguard.train", "run=present.run"],
        },
        summary={"env_game/cogs/aligned.junction.held": 3.5},
    )
    monkeypatch.setattr(dashboard, "_load_recent_wandb_runs", lambda **_kwargs: [local_run])

    enriched = dashboard._build_wandb_snapshot_job_records(
        entity="metta-research",
        project="metta",
        managed_job_names=set(),
    )

    assert enriched == []


def test_merge_snapshot_jobs_fills_managed_job_with_wandb_fields_and_dedupes() -> None:
    dashboard = _load_update_training_dashboard_module()

    merged = dashboard._merge_snapshot_jobs(
        [
            {
                "job_id": 101,
                "job_name": "present.run",
                "managed_job_name": "present.run",
                "status": "RUNNING",
                "submitted_at": 1742284800,
                "end_at": None,
                "duration_seconds": None,
                "user": "alice@softmax.com",
                "resources": "1x[L4:4]",
            }
        ],
        [
            {
                "job_id": "present.run",
                "job_name": "present.run",
                "wandb_run_id": "present.run",
                "matched_managed_job_names": ["present.run"],
                "status": "SUCCEEDED",
                "submitted_at": 1742284801,
                "end_at": None,
                "duration_seconds": None,
                "user": "alice",
                "resources": "",
                "wandb_url": "https://wandb.ai/metta-research/metta/runs/present.run",
                "run_command": "./tools/run.py recipes.experiment.cogsguard.train run=present.run",
                "junction_held_metric": "env_game/cogs/aligned.junction.held",
                "junction_held_value": 3.5,
            }
        ],
    )

    assert merged == [
        {
            "job_id": 101,
            "job_name": "present.run",
            "status": "RUNNING",
            "submitted_at": 1742284800,
            "end_at": None,
            "duration_seconds": None,
            "user": "alice@softmax.com",
            "resources": "1x[L4:4]",
            "wandb_url": "https://wandb.ai/metta-research/metta/runs/present.run",
            "run_command": "./tools/run.py recipes.experiment.cogsguard.train run=present.run",
            "junction_held_metric": "env_game/cogs/aligned.junction.held",
            "junction_held_value": 3.5,
        }
    ]


def test_merge_snapshot_jobs_keeps_duplicate_wandb_job_names_separate() -> None:
    dashboard = _load_update_training_dashboard_module()

    merged = dashboard._merge_snapshot_jobs(
        [],
        [
            {
                "job_id": "run-a",
                "job_name": "shared-name",
                "wandb_run_id": "run-a",
                "status": "SUCCEEDED",
                "submitted_at": 1742284800,
            },
            {
                "job_id": "run-b",
                "job_name": "shared-name",
                "wandb_run_id": "run-b",
                "status": "SUCCEEDED",
                "submitted_at": 1742284801,
            },
        ],
    )

    assert merged == [
        {
            "job_id": "run-a",
            "job_name": "shared-name",
            "status": "SUCCEEDED",
            "submitted_at": 1742284800,
        },
        {
            "job_id": "run-b",
            "job_name": "shared-name",
            "status": "SUCCEEDED",
            "submitted_at": 1742284801,
        },
    ]


def test_ensure_wandb_access_prefers_existing_auth(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    calls: list[list[str]] = []
    monkeypatch.setattr(dashboard, "_wandb_project_accessible", lambda **_kwargs: True)
    monkeypatch.setattr(dashboard, "load_credentials", lambda keys: calls.append(keys))

    dashboard._ensure_wandb_access(entity="metta-research", project="metta")

    assert calls == []


def test_ensure_wandb_access_falls_back_to_secret(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    accessibility = iter([False, True])
    calls: list[list[str]] = []
    monkeypatch.setattr(dashboard, "_wandb_project_accessible", lambda **_kwargs: next(accessibility))
    monkeypatch.setattr(dashboard, "load_credentials", lambda keys: calls.append(keys))

    dashboard._ensure_wandb_access(entity="metta-research", project="metta")

    assert calls == [["WANDB_API_KEY"]]


def test_build_snapshot_includes_pipeline_metrics(monkeypatch) -> None:
    dashboard = _load_update_training_dashboard_module()
    monkeypatch.setattr(dashboard, "_build_snapshot_jobs", lambda **_kwargs: [{"job_id": 1, "job_name": "run-1"}])
    monkeypatch.setattr(
        dashboard,
        "_build_pipeline_snapshot",
        lambda **_kwargs: {"available": True, "source": "wandb_state_samples", "experiments": {"running_now": 2}},
    )

    snapshot = dashboard._build_snapshot(wandb_entity="metta-research", wandb_project="metta")

    assert snapshot["jobs"] == [{"job_id": 1, "job_name": "run-1"}]
    assert snapshot["pipeline"] == {
        "available": True,
        "source": "wandb_state_samples",
        "experiments": {"running_now": 2},
    }
