from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

import metta.trainingboard.cli as cli_module
from metta.trainingboard.cli import main
from metta.trainingboard.models import ResearchPaperRecord


def _sync_summary() -> SimpleNamespace:
    return SimpleNamespace(
        source_key="project-1:all",
        used_project_fallback=False,
        output_records_total=0,
        records_written=0,
        story_reuse_count=0,
        story_refetch_count=0,
        tasks_total=0,
        paper_link_count=0,
        recommendation_count=0,
    )


def _install_rank_tasks_cache_mocks(
    monkeypatch,
    tmp_path: Path,
    captured: dict[str, object],
    *,
    records: list[ResearchPaperRecord],
    llm_scores: dict[str, object],
    cache_name: str = "cache.ndjson",
    llm_cache_name: str = "llm-cache.ndjson",
) -> None:
    monkeypatch.setattr(
        cli_module,
        "dashboard_cache_path_for_state_dir",
        lambda state_dir: (captured.setdefault("state_dir", state_dir), tmp_path / cache_name)[1],
    )
    monkeypatch.setattr(
        cli_module,
        "load_normalized_records",
        lambda cache_path: (captured.setdefault("cache_path", cache_path), records)[1],
    )
    monkeypatch.setattr(
        cli_module,
        "task_ranking_llm_cache_path_for_state_dir",
        lambda state_dir: (captured.setdefault("llm_state_dir", state_dir), tmp_path / llm_cache_name)[1],
    )
    monkeypatch.setattr(
        cli_module,
        "load_llm_score_cache",
        lambda cache_path: (captured.setdefault("loaded_llm_cache_path", cache_path), llm_scores)[1],
    )


def test_cli_help_lists_expected_commands() -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    for command in ("serve", "ingest-asana", "snapshot", "rank-tasks"):
        assert command in result.output


@pytest.mark.parametrize(
    ("extra_args", "expected_output"),
    [
        ([], cli_module.default_repo_cache_path),
        (["--no-repo-output"], cli_module.cache_path_for_state_dir),
    ],
)
def test_ingest_asana_uses_expected_output(
    monkeypatch,
    tmp_path: Path,
    extra_args: list[str],
    expected_output,
) -> None:
    captured_paths: dict[str, Path] = {}

    def fake_sync_project_research(**kwargs):
        captured_paths["output_path"] = kwargs["output_path"]
        captured_paths["raw_cache_path"] = kwargs["raw_cache_path"]
        return [], _sync_summary()

    monkeypatch.setattr(cli_module, "sync_project_research", fake_sync_project_research)

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "ingest-asana",
            "--project-gid",
            "project-1",
            "--token",
            "token-1",
            *extra_args,
            "--state-dir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert captured_paths["output_path"] == expected_output(tmp_path)
    assert captured_paths["raw_cache_path"] == cli_module.default_raw_cache_path(tmp_path, "project-1", None)


def test_rank_tasks_uses_cache_and_prints_json(monkeypatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}
    _install_rank_tasks_cache_mocks(
        monkeypatch,
        tmp_path,
        captured,
        records=[],
        llm_scores={"task-1": SimpleNamespace(scores="llm-score")},
    )

    def fake_build_task_ranking_payload(
        papers: list[ResearchPaperRecord],
        *,
        llm_scores_by_gid: object,
        llm_cache_path: Path,
        limit: int,
        leaderboard_top_n: int | None = None,
    ) -> dict[str, object]:
        captured["papers"] = papers
        captured["limit"] = limit
        captured["llm_scores_by_gid"] = llm_scores_by_gid
        captured["payload_llm_cache_path"] = llm_cache_path
        captured["leaderboard_top_n"] = leaderboard_top_n
        return {"tasks_scored": 3, "ranked_tasks": [{"gid": "task-1"}]}

    monkeypatch.setattr(cli_module, "build_task_ranking_payload", fake_build_task_ranking_payload)

    runner = CliRunner()
    result = runner.invoke(main, ["rank-tasks", "--state-dir", str(tmp_path), "--limit", "7"])

    assert result.exit_code == 0
    assert captured["state_dir"] == tmp_path
    assert captured["cache_path"] == tmp_path / "cache.ndjson"
    assert captured["papers"] == []
    assert captured["limit"] == 7
    assert captured["loaded_llm_cache_path"] == tmp_path / "llm-cache.ndjson"
    assert captured["payload_llm_cache_path"] == tmp_path / "llm-cache.ndjson"
    assert captured["llm_scores_by_gid"] == {"task-1": "llm-score"}
    assert captured["leaderboard_top_n"] is None
    assert '"tasks_scored": 3' in result.output


@pytest.mark.parametrize(
    ("flag", "value", "message"),
    [
        ("--limit", "-1", "--limit must be non-negative."),
        ("--llm-task-limit", "-3", "--llm-task-limit must be non-negative."),
        ("--llm-task-offset", "-2", "--llm-task-offset must be non-negative."),
    ],
)
def test_rank_tasks_rejects_negative_values(flag: str, value: str, message: str) -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["rank-tasks", flag, value])
    assert result.exit_code != 0
    assert message in result.output


def test_rank_tasks_llm_mode_uses_llm_scores(monkeypatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}

    class FakeSummary:
        def model_dump(self) -> dict[str, object]:
            return {
                "processed_count": 1,
                "scored_count": 1,
                "reused_count": 0,
                "task_offset": 0,
                "task_limit": 1,
            }

    records = [
        ResearchPaperRecord(
            gid="task-1",
            title="Task one",
            notes="",
            permalink_url="https://example.com/task-1",
            custom_fields={},
            paper_links=[],
            recommendations=[],
            inferred_axis_scores={},
        )
    ]

    def fake_resolve_openai_api_key(*, explicit_key: str, token_env: str) -> str:
        captured["explicit_key"] = explicit_key
        captured["token_env"] = token_env
        return "key-123"

    _install_rank_tasks_cache_mocks(
        monkeypatch,
        tmp_path,
        captured,
        records=records,
        llm_scores={"task-1": SimpleNamespace(scores="cached-llm-score")},
        cache_name="tasks.ndjson",
    )

    def fake_score_tasks_with_openai(
        papers: list[ResearchPaperRecord],
        *,
        model: str,
        api_key: str,
        cache_path: Path,
        task_limit: int | None,
        task_offset: int,
        force_refresh: bool,
    ) -> tuple[dict[str, object], FakeSummary]:
        captured["llm_papers"] = papers
        captured["llm_model"] = model
        captured["llm_api_key"] = api_key
        captured["llm_cache_path"] = cache_path
        captured["llm_task_limit"] = task_limit
        captured["llm_task_offset"] = task_offset
        captured["llm_force_refresh"] = force_refresh
        return {"task-1": object()}, FakeSummary()

    def fake_build_task_ranking_payload(
        papers: list[ResearchPaperRecord],
        *,
        llm_scores_by_gid: dict[str, object],
        llm_cache_path: Path,
        limit: int,
        leaderboard_top_n: int | None = None,
    ) -> dict[str, object]:
        captured["build_papers"] = papers
        captured["build_limit"] = limit
        captured["build_llm_scores"] = llm_scores_by_gid
        captured["build_llm_cache_path"] = llm_cache_path
        captured["build_leaderboard_top_n"] = leaderboard_top_n
        return {"tasks_scored": 1, "ranked_tasks": [{"gid": "task-1"}]}

    monkeypatch.setattr(cli_module, "resolve_openai_api_key", fake_resolve_openai_api_key)
    monkeypatch.setattr(cli_module, "score_tasks_with_openai", fake_score_tasks_with_openai)
    monkeypatch.setattr(cli_module, "build_task_ranking_payload", fake_build_task_ranking_payload)

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "rank-tasks",
            "--state-dir",
            str(tmp_path),
            "--limit",
            "5",
            "--llm",
            "--llm-model",
            "gpt-4.1-mini",
            "--llm-task-limit",
            "1",
            "--llm-task-offset",
            "5",
            "--llm-force-refresh",
        ],
    )

    assert result.exit_code == 0
    assert captured["llm_papers"] == records
    assert captured["llm_model"] == "gpt-4.1-mini"
    assert captured["llm_api_key"] == "key-123"
    assert captured["llm_cache_path"] == tmp_path / "llm-cache.ndjson"
    assert captured["loaded_llm_cache_path"] == tmp_path / "llm-cache.ndjson"
    assert captured["llm_task_limit"] == 1
    assert captured["llm_task_offset"] == 5
    assert captured["llm_force_refresh"] is True
    assert captured["build_llm_scores"] == {"task-1": "cached-llm-score"}
    assert captured["build_llm_cache_path"] == tmp_path / "llm-cache.ndjson"
    assert captured["build_leaderboard_top_n"] is None
    assert '"llm_summary"' in result.output
