import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import metta.trainingboard.local.backend.server as server_module
from metta.trainingboard.local.backend.server import (
    _resolve_frontend_target,
    build_board_payload_for_state_dir,
    build_dashboard_for_state_dir,
    build_pipeline_audit,
    build_task_ranking_for_state_dir,
    build_training_dashboard_snapshot,
    build_training_focus_dashboard,
    cache_path_for_state_dir,
    dashboard_cache_path_for_state_dir,
    default_repo_cache_path,
    parse_args,
    task_ranking_llm_cache_path_for_state_dir,
)
from metta.trainingboard.models import FeedPostKind


def _reset_feed_cache_state() -> None:
    server_module._feed_cache_payload = None
    server_module._feed_cache_key = None
    server_module._feed_cache_expires_at = 0.0


def _reset_training_dashboard_cache_state() -> None:
    server_module._training_dashboard_cache_payload = None
    server_module._training_dashboard_cache_key = None
    server_module._training_dashboard_cache_expires_at = 0.0


def test_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8877


def test_parse_args_normalizes_base_path() -> None:
    args = parse_args(["--base-path", "/train-board/"])
    assert args.base_path == "/train-board"


def test_parse_args_rejects_relative_base_path() -> None:
    with pytest.raises(SystemExit):
        parse_args(["--base-path", "train-board"])


def test_resolve_frontend_target_blocks_traversal(tmp_path: Path) -> None:
    static_root = tmp_path / "static"
    static_root.mkdir(parents=True)

    assert _resolve_frontend_target(static_root, "../secrets.txt") is None
    assert _resolve_frontend_target(static_root, "../static/app.js") is None
    assert _resolve_frontend_target(static_root, "app.js") == (static_root / "app.js").resolve()


def test_build_dashboard_for_state_dir_works_without_cache(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        server_module,
        "_load_board_inputs_for_state_dir",
        lambda _state_dir: ([], {}, tmp_path / "llm.ndjson"),
    )
    payload = build_dashboard_for_state_dir(tmp_path)
    assert "ranked_axes" in payload
    assert len(payload["ranked_axes"]) == 6
    assert payload["scoring_source"] == "llm_only"
    assert payload["llm_scored_tasks"] == 0
    assert payload["tasks_total"] == 0
    assert payload["llm_coverage"] == 0.0


def test_build_dashboard_for_state_dir_marks_llm_only_when_scores_exist(
    monkeypatch,
    tmp_path: Path,
    make_llm_scores,
    make_paper,
) -> None:
    paper = make_paper("task-1", title="Opaque task")
    llm_scores = make_llm_scores(evidence_confidence=0.75)
    monkeypatch.setattr(
        server_module,
        "_load_board_inputs_for_state_dir",
        lambda _state_dir: ([paper], {"task-1": llm_scores}, tmp_path / "task_llm_scores.ndjson"),
    )

    payload = build_dashboard_for_state_dir(tmp_path)
    assert payload["scoring_source"] == "llm_only"
    assert payload["llm_scored_tasks"] == 1
    assert payload["tasks_total"] == 1
    assert payload["llm_coverage"] == 1.0


def test_build_task_ranking_for_state_dir_works_without_llm_cache(tmp_path: Path) -> None:
    payload = build_task_ranking_for_state_dir(tmp_path, limit=7)
    assert "ranked_tasks" in payload
    assert len(payload["ranked_tasks"]) <= 7


def test_build_board_payload_for_state_dir_contains_dashboard_and_ranking(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    load_counts = {"papers": 0, "llm": 0}
    server_module._pipeline_audit_cache_payload = None
    server_module._pipeline_audit_cache_expires_at = 0.0
    monkeypatch.setattr(
        server_module,
        "load_normalized_records",
        lambda _path: load_counts.__setitem__("papers", load_counts["papers"] + 1) or [],
    )
    monkeypatch.setattr(
        server_module,
        "load_llm_scores_by_gid",
        lambda _path: load_counts.__setitem__("llm", load_counts["llm"] + 1) or {},
    )
    monkeypatch.setattr(
        server_module,
        "build_pipeline_audit",
        lambda: {"supports_multi_policy_training": True},
    )
    monkeypatch.setattr(
        server_module,
        "build_training_dashboard_snapshot",
        lambda _state_dir: {
            "available": True,
            "generated_at": "2026-03-19T00:00:00Z",
            "jobs": [],
            "pipeline": {
                "generated_at": "2026-03-19T00:00:00Z",
                "available": True,
                "source": "training_dashboard_snapshot",
                "experiments": {"running_now": 2},
            },
        },
    )
    monkeypatch.setattr(
        server_module,
        "build_research_programs_snapshot",
        lambda _papers: SimpleNamespace(
            model_dump=lambda: {"program_count": 1, "programs": [{"program_name": "Misc & Forwarded"}]}
        ),
    )
    payload = build_board_payload_for_state_dir(tmp_path)
    assert "dashboard" in payload
    assert "task_ranking" in payload
    assert "pipeline" in payload
    assert "pipeline_audit" in payload
    assert "research_funnel" in payload
    assert "research_programs" in payload
    assert "training_dashboard" in payload
    assert "training_focus_dashboard" in payload
    assert len(payload["dashboard"]["ranked_axes"]) == 6
    assert "scoring_source" in payload["dashboard"]
    assert "ranked_tasks" in payload["task_ranking"]
    assert payload["pipeline"]["experiments"]["running_now"] == 2
    assert payload["pipeline_audit"]["supports_multi_policy_training"] is True
    assert load_counts == {"papers": 1, "llm": 1}


def test_build_summary_feed_reads_local_files_when_s3_bucket_unset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)
    monkeypatch.setattr(
        server_module,
        "build_training_dashboard_snapshot",
        lambda _state_dir: {"available": False, "generated_at": None, "jobs": [], "notes": []},
    )

    feed_dir = tmp_path / server_module.FEED_DIR_NAME
    feed_dir.mkdir(parents=True, exist_ok=True)
    (feed_dir / "2026-03-17T120000Z-old.json").write_text(
        json.dumps(
            {
                "kind": "status_update",
                "timestamp": "2026-03-17T12:00:00Z",
                "header": "Old post",
                "body": "old body",
            }
        ),
        encoding="utf-8",
    )
    (feed_dir / "2026-03-18T120000Z-new.json").write_text(
        json.dumps(
            {
                "kind": "analysis_report",
                "timestamp": "2026-03-18T12:00:00Z",
                "header": "New post",
                "body": "new body",
            }
        ),
        encoding="utf-8",
    )

    payload = server_module.build_summary_feed(tmp_path)

    assert [post["header"] for post in payload["posts"]] == ["New post", "Old post"]


def test_build_summary_feed_refreshes_when_local_feed_changes_without_cache_reset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)
    monkeypatch.setattr(
        server_module,
        "build_training_dashboard_snapshot",
        lambda _state_dir: {"available": False, "generated_at": None, "jobs": [], "notes": []},
    )

    feed_dir = tmp_path / server_module.FEED_DIR_NAME
    feed_dir.mkdir(parents=True, exist_ok=True)
    first_post = feed_dir / "2026-03-17T120000Z-old.json"
    first_post.write_text(
        json.dumps(
            {
                "kind": "status_update",
                "timestamp": "2026-03-17T12:00:00Z",
                "header": "Old post",
                "body": "old body",
            }
        ),
        encoding="utf-8",
    )

    first_payload = server_module.build_summary_feed(tmp_path)
    assert [post["header"] for post in first_payload["posts"]] == ["Old post"]

    second_post = feed_dir / "2026-03-18T120000Z-new.json"
    second_post.write_text(
        json.dumps(
            {
                "kind": "analysis_report",
                "timestamp": "2026-03-18T12:00:00Z",
                "header": "New post",
                "body": "new body",
            }
        ),
        encoding="utf-8",
    )
    first_stat = second_post.stat()
    os.utime(second_post, ns=(first_stat.st_atime_ns, first_stat.st_mtime_ns + 1_000_000))

    second_payload = server_module.build_summary_feed(tmp_path)
    assert [post["header"] for post in second_payload["posts"]] == ["New post", "Old post"]


def test_build_summary_feed_reads_s3_files_when_bucket_is_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.setenv(server_module.TRAINBOARD_S3_BUCKET_ENV, "observatory-private")
    monkeypatch.setenv(server_module.TRAINBOARD_S3_PREFIX_ENV, "/custom-root/")
    monkeypatch.setattr(
        server_module,
        "build_training_dashboard_snapshot",
        lambda _state_dir: {"available": False, "generated_at": None, "jobs": [], "notes": []},
    )

    objects_by_key = {
        "custom-root/feed/2026-03-17T120000Z-old.json": {
            "kind": "status_update",
            "timestamp": "2026-03-17T12:00:00Z",
            "header": "Old post",
            "body": "old body",
        },
        "custom-root/feed/2026-03-18T120000Z-new.json": {
            "kind": "analysis_report",
            "timestamp": "2026-03-18T12:00:00Z",
            "header": "New post",
            "body": "new body",
            "link_url": "https://example.com/report",
        },
    }
    get_object_calls: list[tuple[str, str]] = []

    class _FakeBody:
        def __init__(self, raw: bytes) -> None:
            self._raw = raw

        def read(self) -> bytes:
            return self._raw

    class _FakePaginator:
        def paginate(self, *, Bucket: str, Prefix: str) -> list[dict[str, list[dict[str, str]]]]:
            assert Bucket == "observatory-private"
            assert Prefix == "custom-root/feed/"
            return [
                {
                    "Contents": [
                        {"Key": "custom-root/feed/2026-03-17T120000Z-old.json"},
                        {"Key": "custom-root/feed/2026-03-18T120000Z-new.json"},
                        {"Key": "custom-root/feed/README.txt"},
                    ]
                }
            ]

    class _FakeS3Client:
        def get_paginator(self, name: str) -> _FakePaginator:
            assert name == "list_objects_v2"
            return _FakePaginator()

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, _FakeBody]:
            get_object_calls.append((Bucket, Key))
            return {"Body": _FakeBody(json.dumps(objects_by_key[Key]).encode("utf-8"))}

    monkeypatch.setattr(server_module, "_feed_s3_client_for_load", lambda: _FakeS3Client())

    payload = server_module.build_summary_feed(tmp_path)

    assert get_object_calls == [
        ("observatory-private", "custom-root/feed/2026-03-18T120000Z-new.json"),
        ("observatory-private", "custom-root/feed/2026-03-17T120000Z-old.json"),
    ]
    assert [post["header"] for post in payload["posts"]] == ["New post", "Old post"]
    assert payload["posts"][0]["link_url"] == "https://example.com/report"


def test_feed_post_payload_normalizes_manual_run_kind() -> None:
    post = server_module._normalize_feed_post_payload(
        {
            "kind": "run",
            "timestamp": "2026-03-20T05:28:02.140957Z",
            "header": "PR9641 canonical-surface junction metric restored",
            "body": "Metric restored.",
            "link_url": "https://wandb.ai/metta-research/metta/runs/example",
        },
        fallback_post_id="2026-03-20T052802Z-653ac431",
    )

    assert post.kind == FeedPostKind.TRAINING_RUN
    assert post.post_id == "2026-03-20T052802Z-653ac431"


def test_build_summary_feed_merges_manual_posts_and_training_runs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    feed_dir = tmp_path / server_module.FEED_DIR_NAME
    feed_dir.mkdir(parents=True, exist_ok=True)
    (feed_dir / "2026-03-24T120000Z-layout.json").write_text(
        json.dumps(
            {
                "kind": "analysis",
                "timestamp": "2026-03-24T12:00:00Z",
                "header": "Laboratory overview refreshed",
                "body": "Board layout updated.",
                "thread_id": "laboratory-refresh",
                "related_ids": ["lab.monthly.compute.running"],
            }
        ),
        encoding="utf-8",
    )

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-24T16:00:00Z",
                "jobs": [
                    {
                        "job_id": 101,
                        "job_name": "lab.monthly.compute.running",
                        "status": "RUNNING",
                        "submitted_at": 1711292400,
                        "user": "edison@softmax.com",
                        "wandb_url": "https://wandb.ai/metta-research/metta/runs/lab.monthly.compute.running",
                        "run_command": (
                            "./tools/run.py recipes.experiment.cogsguard.train run=lab.monthly.compute.running"
                        ),
                        "junction_held_metric": "env_game/cogs/aligned.junction.held",
                        "junction_held_value": 7.21,
                        "feed_thread_id": "laboratory-refresh",
                        "feed_related_ids": ["2026-03-24T120000Z-layout"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = server_module.build_summary_feed(tmp_path)

    assert payload["posts"][0]["kind"] == "analysis"
    assert payload["posts"][1]["kind"] == "training_run"
    assert payload["posts"][1]["header"] == "lab.monthly.compute.running"
    assert payload["posts"][1]["thread_id"] == "laboratory-refresh"
    assert payload["posts"][1]["related_ids"] == ["2026-03-24T120000Z-layout"]
    assert payload["posts"][1]["command"].startswith("./tools/run.py")
    assert payload["posts"][1]["metric_value"] == "7.210"
    assert payload["posts"][1]["summary_header"] == "Cogsguard: Lab monthly compute running"
    assert "This cogsguard training run is named" in payload["posts"][1]["summary_body"]


def test_build_training_run_summary_generates_english_fallback_from_name_and_actor() -> None:
    header, body = server_module._build_training_run_summary(
        {
            "job_name": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
            "user": "subho@softmax.com",
        }
    )

    assert header == "Cogsguard: Clips objective mine without teacher guidance without routed actions"
    assert (
        body
        == "This cogsguard training run targets Clips objective mine without teacher guidance without routed actions. "
        "It was started by subho@softmax.com on March 25."
    )


def test_build_training_run_summary_mentions_recipe_and_pr_when_available() -> None:
    header, body = server_module._build_training_run_summary(
        {
            "job_name": "relh.pr10143.slankyteacherkick.adaworld.20260325c",
            "user": "relh@softmax.com",
            "run_command": (
                "./tools/run.py recipes.experiment.cogsguard.train "
                "run=relh.pr10143.slankyteacherkick.adaworld.20260325c"
            ),
        }
    )

    assert header == "Cogsguard: Slankyteacherkick adaworld"
    assert body == (
        'This cogsguard training run is named "slankyteacherkick adaworld". '
        "It tracks PR 10143. It was started by relh@softmax.com on March 25."
    )


def test_build_summary_feed_attaches_generated_summary_fields_to_standalone_training_runs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-25T19:21:37Z",
                "jobs": [
                    {
                        "job_id": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
                        "job_name": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
                        "status": "FAILED",
                        "submitted_at": 1742932828,
                        "user": "subho@softmax.com",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = server_module.build_summary_feed(tmp_path)

    assert len(payload["posts"]) == 1
    assert payload["posts"][0]["kind"] == "training_run"
    assert payload["posts"][0]["summary_header"] == (
        "Cogsguard: Clips objective mine without teacher guidance without routed actions"
    )
    assert (
        payload["posts"][0]["summary_body"]
        == "This cogsguard training run targets Clips objective mine without teacher guidance without routed actions. "
        "It was started by subho@softmax.com on March 25."
    )


def test_build_summary_feed_skips_github_ci_training_runs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-25T19:21:37Z",
                "jobs": [
                    {
                        "job_id": "runner.checks.2026.03.25-030236-arena_basic_easy_shaped.train_100m",
                        "job_name": "runner.checks.2026.03.25-030236-arena_basic_easy_shaped.train_100m",
                        "status": "FAILED_SETUP",
                        "submitted_at": 1742868000,
                        "user": "github",
                    },
                    {
                        "job_id": "ak.bottleneck_v25_sync_tasks",
                        "job_name": "ak.bottleneck_v25_sync_tasks",
                        "status": "RUNNING",
                        "submitted_at": 1742931694,
                        "user": "akerbec@softmax.com",
                        "wandb_url": "https://wandb.ai/metta-research/metta/runs/ak.bottleneck_v25_sync_tasks",
                        "run_command": (
                            "./tools/run.py recipes.experiment.cogsguard_bottleneck.train_uniform "
                            "size=large normalize_rewards=True task_period=512 run=ak.bottleneck_v25_sync_tasks"
                        ),
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = server_module.build_summary_feed(tmp_path)

    assert [post["header"] for post in payload["posts"]] == ["ak.bottleneck_v25_sync_tasks"]


def test_build_summary_feed_groups_duplicate_standalone_training_runs_by_exact_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-25T19:21:37Z",
                "jobs": [
                    {
                        "job_id": "subho-1",
                        "job_name": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
                        "status": "FAILED_SETUP",
                        "submitted_at": 1742932828,
                        "user": "subho@softmax.com",
                    },
                    {
                        "job_id": "subho-2",
                        "job_name": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
                        "status": "FAILED_SETUP",
                        "submitted_at": 1742936428,
                        "user": "subho@softmax.com",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = server_module.build_summary_feed(tmp_path)

    assert len(payload["posts"]) == 2
    assert {post["thread_id"] for post in payload["posts"]} == {
        "training-group:subho-softmax-com:subho.cogsguard.no_teacher.no_routed.clips.objective_mine"
    }
    assert payload["posts"][0]["summary_header"].endswith("(2 runs)")
    assert "2 runs with this exact name are grouped here." in payload["posts"][0]["summary_body"]


def test_build_summary_feed_groups_related_training_runs_by_family(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_feed_cache_state()
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-25T19:21:37Z",
                "jobs": [
                    {
                        "job_id": "ada-1",
                        "job_name": "av.ada_smal.03.19.01",
                        "status": "FAILED",
                        "submitted_at": 1742370447,
                        "user": "alexv@softmax.com",
                    },
                    {
                        "job_id": "ada-2",
                        "job_name": "av.ada_smal.03.19.02",
                        "status": "SUCCEEDED",
                        "submitted_at": 1742371223,
                        "user": "alexv@softmax.com",
                    },
                    {
                        "job_id": "ada-3",
                        "job_name": "av.ada_smal.03.19.03",
                        "status": "RUNNING",
                        "submitted_at": 1742372324,
                        "user": "alexv@softmax.com",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = server_module.build_summary_feed(tmp_path)

    assert len(payload["posts"]) == 3
    assert {post["thread_id"] for post in payload["posts"]} == {"training-group:alexv-softmax-com:av.ada_smal"}
    assert payload["posts"][0]["summary_header"].endswith("(3 runs)")
    assert "3 related training runs from the same run family are grouped here." in payload["posts"][0]["summary_body"]
    assert "Statuses: 1 running, 1 failed, 1 succeeded." in payload["posts"][0]["summary_body"]
    assert 'Latest run: "av.ada_smal.03.19.03".' in payload["posts"][0]["summary_body"]


def test_build_training_focus_dashboard_groups_experiments_by_goal_and_parses_report_fields() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "future-pred-note",
                "kind": "analysis_report",
                "timestamp": "2026-03-25T00:18:00Z",
                "header": "[analysis_report] future attribute prediction auxiliary loss on PPO miner policy",
                "body": (
                    "The candidate group adds a Future Attribute Prediction (FAP) auxiliary head to a standard PPO "
                    "miner backbone. The motivation was to test whether predicting future inventory attributes would "
                    "improve miner deposition behavior.\n"
                    "* Approach: add a Future Attribute Prediction head to PPO miner training\n"
                    "* Baseline: PPO miner backbone without the auxiliary head\n"
                    "* Evaluation: 3 candidate runs vs 5 control runs over steps 0-700M\n"
                    "* Verdict: MIXED\n"
                    "* Carbon Deposited: candidate mean 164.89 vs control mean 165.41, Δ = -0.52 "
                    "(95% CI: [-117.0, +98.5]) — not significant\n"
                    "* Silicon Deposited: candidate mean 203.77 vs control mean 154.84, Δ = +48.93 "
                    "(95% CI: [-17.1, +117.1]) — not significant\n"
                    "* Germanium Deposited: candidate mean 154.12 vs control mean 150.54, Δ = +3.58 "
                    "(95% CI: [-115.6, +98.6]) — not significant\n"
                    "* Oxygen Deposited: candidate mean 196.32 vs control mean 147.20, Δ = +49.12 "
                    "(95% CI: [+10.5, +92.4]) — significant\n"
                    "Oxygen deposition showed a statistically significant improvement under FAP, while the other "
                    "resources were inconclusive.\n"
                    "Recommended next step: Repeat with matched infrastructure and more seeds.\n"
                    "Critical caveat: One candidate run was broken and the candidate jobs ran much faster than the "
                    "controls."
                ),
                "thread_id": "dense-losses-fap",
                "link_url": "https://example.com/fap-report",
                "link_label": "Open note",
            },
            {
                "post_id": "training-run-fap-1",
                "kind": "training_run",
                "timestamp": "2026-03-24T22:00:00Z",
                "header": "av.future_pred_probe.03.24.01",
                "thread_id": "dense-losses-fap",
                "actor": "edison@softmax.com",
                "status": "FAILED",
                "summary_header": "Cogsguard: Future pred probe",
                "summary_body": "Fallback summary.",
            },
            {
                "post_id": "training-run-fap-2",
                "kind": "training_run",
                "timestamp": "2026-03-25T05:00:00Z",
                "header": "av.future_pred_probe.03.24.02",
                "thread_id": "dense-losses-fap",
                "actor": "edison@softmax.com",
                "status": "SUCCEEDED",
                "summary_header": "Cogsguard: Future pred probe",
                "summary_body": "Fallback summary.",
            },
        ],
    }
    training_dashboard = {
        "available": True,
        "generated_at": "2026-03-26T00:00:00Z",
        "jobs": [
            {
                "job_id": "fap-1",
                "job_name": "av.future_pred_probe.03.24.01",
                "status": "FAILED",
                "submitted_at": 1742853600,
                "end_at": 1742860800,
                "duration_seconds": 7200,
                "user": "edison@softmax.com",
                "resources": "1x[L4:4]",
                "wandb_url": "https://wandb.ai/example/fap-1",
                "run_command": "./tools/run.py recipes.experiment.cogsguard.train run=av.future_pred_probe.03.24.01",
                "junction_held_metric": "env_game/cogs/aligned.junction.held",
                "junction_held_value": 4.5,
                "latest_step": 320_000_000,
                "feed_thread_id": "dense-losses-fap",
            },
            {
                "job_id": "fap-2",
                "job_name": "av.future_pred_probe.03.24.02",
                "status": "SUCCEEDED",
                "submitted_at": 1742878800,
                "end_at": 1742889600,
                "duration_seconds": 10_800,
                "user": "edison@softmax.com",
                "resources": "1x[L4:4]",
                "wandb_url": "https://wandb.ai/example/fap-2",
                "run_command": "./tools/run.py recipes.experiment.cogsguard.train run=av.future_pred_probe.03.24.02",
                "junction_held_metric": "env_game/cogs/aligned.junction.held",
                "junction_held_value": 7.25,
                "latest_step": 700_000_000,
                "feed_thread_id": "dense-losses-fap",
            },
        ],
    }

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    assert payload["available"] is True
    assert payload["range_label"] == "March 24 to March 25"
    assert payload["goal_groups"][0]["goal_label"] == "Dense losses"
    assert payload["goal_groups"][0]["experiment_count"] == 1

    experiment = payload["goal_groups"][0]["experiments"][0]
    assert experiment["title"] == "Future attribute prediction auxiliary loss on PPO miner policy"
    assert experiment["category_label"] == "Dense losses"
    assert experiment["date_range_label"] == "March 24 to March 25"
    assert experiment["verdict"] == "MIXED"
    assert experiment["why_it_ran"].startswith("The motivation was to test whether predicting future inventory")
    assert experiment["what_changed"] == "add a Future Attribute Prediction head to PPO miner training"
    assert experiment["what_it_involved"] == "3 candidate runs vs 5 control runs over steps 0-700M"
    assert experiment["plain_english_result"] == (
        "Mixed: 3 of 4 tracked resources improved, but oxygen was the only significant gain."
    )
    assert experiment["findings"].startswith("Oxygen deposition showed a statistically significant improvement")
    assert experiment["next_step"] == "Repeat with matched infrastructure and more seeds."
    assert experiment["biggest_confound"].startswith("One candidate run was broken")
    assert experiment["timing"]["wall_clock_label"] == "5h"
    assert experiment["timing"]["human_time_label"] == "Untracked"
    assert experiment["timing"]["llm_loop_time_label"] == "Untracked"
    assert experiment["timing"]["frustration_label"] == "Untracked"
    assert experiment["status_summary"] == "1 failed, 1 succeeded"
    assert experiment["run_count"] == 2
    assert experiment["latest_step"] == 700_000_000
    assert experiment["latest_step_label"] == "700.0M"


def test_build_training_focus_dashboard_falls_back_to_run_metadata_for_multi_run_training_only_groups() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "training-run-1",
                "kind": "training_run",
                "timestamp": "2026-03-25T01:00:00Z",
                "header": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
                "thread_id": (
                    "training-group:subho-softmax-com:subho.cogsguard.no_teacher.no_routed.clips.objective_mine"
                ),
                "actor": "subho@softmax.com",
                "status": "FAILED_SETUP",
                "summary_header": "Cogsguard: Clips objective mine without teacher guidance without routed actions",
                "summary_body": (
                    "This cogsguard training run targets Clips objective mine without teacher guidance without routed "
                    "actions. It was started by subho@softmax.com on March 25."
                ),
            },
            {
                "post_id": "training-run-2",
                "kind": "training_run",
                "timestamp": "2026-03-25T02:00:00Z",
                "header": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25-retry",
                "thread_id": (
                    "training-group:subho-softmax-com:subho.cogsguard.no_teacher.no_routed.clips.objective_mine"
                ),
                "actor": "subho@softmax.com",
                "status": "SUCCEEDED",
                "summary_header": "Cogsguard: Clips objective mine without teacher guidance without routed actions",
                "summary_body": (
                    "This cogsguard training run targets Clips objective mine without teacher guidance without routed "
                    "actions. It was started by subho@softmax.com on March 25."
                ),
            },
        ],
    }
    training_dashboard = {
        "available": True,
        "generated_at": "2026-03-26T00:00:00Z",
        "jobs": [
            {
                "job_id": "run-1",
                "job_name": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25",
                "status": "FAILED_SETUP",
                "submitted_at": 1742864400,
                "end_at": 1742868000,
                "duration_seconds": 3600,
                "user": "subho@softmax.com",
                "resources": "1x[L4:4]",
                "run_command": (
                    "./tools/run.py recipes.experiment.cogsguard.train "
                    "run=subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25"
                ),
                "latest_step": 12_000_000,
            },
            {
                "job_id": "run-2",
                "job_name": "subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25-retry",
                "status": "SUCCEEDED",
                "submitted_at": 1742868000,
                "end_at": 1742871600,
                "duration_seconds": 3600,
                "user": "subho@softmax.com",
                "resources": "1x[L4:4]",
                "run_command": (
                    "./tools/run.py recipes.experiment.cogsguard.train "
                    "run=subho.cogsguard.no_teacher.no_routed.clips.objective_mine.march25-retry"
                ),
                "latest_step": 24_000_000,
            },
        ],
    }

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    assert payload["goal_groups"][0]["goal_label"] == "Teacher / distillation"
    experiment = payload["goal_groups"][0]["experiments"][0]
    assert experiment["title"] == "Clips objective mine without teacher guidance without routed actions"
    assert experiment["date_range_label"] == "March 25"
    assert experiment["executive_summary"] == ""
    assert experiment["why_it_ran"] == ""
    assert experiment["what_changed"] == ""
    assert experiment["what_it_involved"] == "2 runs over March 25."
    assert (
        experiment["plain_english_result"]
        == "This cogsguard training run targets Clips objective mine without teacher guidance without routed actions."
    )
    assert experiment["findings"] == ""
    assert experiment["timing"]["wall_clock_label"] == "2h"
    assert experiment["status_summary"] == "1 failed setup, 1 succeeded"
    assert experiment["run_count"] == 2
    assert experiment["latest_step_label"] == "24.0M"


def test_build_training_focus_dashboard_suppresses_training_system_fallback_cards() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "status-only",
                "kind": "status_update",
                "timestamp": "2026-03-24T08:00:00Z",
                "header": "Queue status",
                "body": "GPU queue is stable.",
                "thread_id": "ops-status",
            },
            {
                "post_id": "runtime-analysis",
                "kind": "analysis",
                "timestamp": "2026-03-25T01:00:00Z",
                "header": "Runtime stall triage",
                "body": "Goal was to inspect runtime stalls before the next launch window.",
                "thread_id": "ops-thread",
            },
            {
                "post_id": "runtime-run",
                "kind": "training_run",
                "timestamp": "2026-03-25T02:00:00Z",
                "header": "relh.fabric_runtime.20260325",
                "thread_id": "ops-thread",
                "actor": "relh@softmax.com",
                "status": "RUNNING",
                "summary_header": "Cogsguard: Fabric runtime tuning",
                "summary_body": "This cogsguard training run targets Fabric runtime tuning.",
            },
        ],
    }
    training_dashboard = {
        "available": True,
        "generated_at": "2026-03-26T00:00:00Z",
        "jobs": [
            {
                "job_id": "runtime-1",
                "job_name": "relh.fabric_runtime.20260325",
                "status": "RUNNING",
                "submitted_at": 1742864400,
                "end_at": None,
                "duration_seconds": 1800,
                "user": "relh@softmax.com",
                "resources": "1x[L4:4]",
                "run_command": ("./tools/run.py recipes.experiment.cogsguard.train run=relh.fabric_runtime.20260325"),
                "latest_step": 42_000_000,
                "feed_thread_id": "ops-thread",
            }
        ],
    }

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    assert payload["available"] is False
    assert payload["goal_groups"] == []


def test_build_training_focus_dashboard_groups_repeated_note_updates_by_run_family() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "baseline-parity-2",
                "kind": "experiment",
                "timestamp": "2026-03-21T20:16:55Z",
                "header": "PR9853 baseline-parity 50B run live",
                "body": (
                    "PR9853 relh/cogsguard-resplit-06-baseline-parity is now running as "
                    "baselineparity.objectivemine.relh.pr9853.50b.20260321a with nlanky teacher guidance."
                ),
                "link_url": "https://wandb.ai/metta-research/metta/runs/baselineparity.objectivemine.relh.pr9853.50b.20260321a",
            },
            {
                "post_id": "baseline-parity-1",
                "kind": "experiment",
                "timestamp": "2026-03-20T04:29:54Z",
                "header": "PR9637 baseline-parity 50B run live",
                "body": (
                    "PR9637 relh/cogsguard-resplit-06-baseline-parity is now running as "
                    "pr9637.baselineparity.objectivemine.relh.50b.20260319b with nlanky teacher guidance."
                ),
                "link_url": "https://wandb.ai/metta-research/metta/runs/pr9637.baselineparity.objectivemine.relh.50b.20260319b",
            },
        ],
    }
    training_dashboard = {
        "available": True,
        "generated_at": "2026-03-26T00:00:00Z",
        "jobs": [
            {
                "job_id": "baseline-1",
                "job_name": "pr9637.baselineparity.objectivemine.relh.50b.20260319b",
                "status": "SUCCEEDED",
                "submitted_at": 1742444994,
                "end_at": 1742448594,
                "duration_seconds": 3600,
                "user": "relh@softmax.com",
                "resources": "1x[L4:4]",
            },
            {
                "job_id": "baseline-2",
                "job_name": "baselineparity.objectivemine.relh.pr9853.50b.20260321a",
                "status": "SUCCEEDED",
                "submitted_at": 1742588215,
                "end_at": 1742591815,
                "duration_seconds": 3600,
                "user": "relh@softmax.com",
                "resources": "1x[L4:4]",
            },
        ],
    }

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    assert payload["available"] is True
    assert payload["goal_groups"][0]["goal_label"] == "Teacher / distillation"
    assert payload["goal_groups"][0]["experiment_count"] == 1
    experiment = payload["goal_groups"][0]["experiments"][0]
    assert experiment["title"] == "PR9853 baseline-parity 50B run live"
    assert experiment["date_range_label"] == "March 20 to March 21"
    assert experiment["run_count"] == 2
    assert experiment["status_summary"] == "2 succeeded"
    assert experiment["timing"]["wall_clock_label"] == "2h"


def test_build_training_focus_dashboard_matches_note_run_ranges_to_jobs() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "vic-rec-note",
                "kind": "experiment_triggered",
                "timestamp": "2026-03-20T05:57:32Z",
                "header": "av.vic_rec_core: VICReg core-predictive contrastive loss launched (3 runs)",
                "body": ("Launched 3 runs (av.vic_rec_core.03.19.01-03) using the new vic_rec_core auxiliary loss."),
                "link_url": "https://wandb.ai/metta-research/metta/runs/av.vic_rec_core.03.19.01",
            }
        ],
    }
    training_dashboard = {
        "available": True,
        "generated_at": "2026-03-26T00:00:00Z",
        "jobs": [
            {
                "job_id": "vic-1",
                "job_name": "av.vic_rec_core.03.19.01",
                "status": "SUCCEEDED",
                "submitted_at": 1742440000,
                "end_at": 1742443600,
                "duration_seconds": 3600,
                "user": "alex@softmax.com",
                "resources": "8x[A10G]",
            },
            {
                "job_id": "vic-2",
                "job_name": "av.vic_rec_core.03.19.02",
                "status": "SUCCEEDED",
                "submitted_at": 1742440100,
                "end_at": 1742443700,
                "duration_seconds": 3600,
                "user": "alex@softmax.com",
                "resources": "8x[A10G]",
            },
            {
                "job_id": "vic-3",
                "job_name": "av.vic_rec_core.03.19.03",
                "status": "FAILED_SETUP",
                "submitted_at": 1742440200,
                "end_at": 1742442000,
                "duration_seconds": 1800,
                "user": "alex@softmax.com",
                "resources": "8x[A10G]",
            },
        ],
    }

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    assert payload["available"] is True
    assert payload["goal_groups"][0]["goal_label"] == "Dense losses"
    experiment = payload["goal_groups"][0]["experiments"][0]
    assert experiment["run_count"] == 3
    assert experiment["status_summary"] == "1 failed setup, 2 succeeded"
    assert experiment["what_it_involved"] == "3 runs over March 20."
    assert experiment["timing"]["wall_clock_label"] == "2h"


def test_build_training_focus_dashboard_strips_markdown_from_note_fields() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "analysis-1",
                "kind": "analysis_report",
                "timestamp": "2026-03-25T06:00:00Z",
                "header": "[analysis_report] Future attribute prediction auxiliary loss on PPO miner policy",
                "thread_id": "dense-losses-thread",
                "body": (
                    "Dense losses experiment. The candidate group adds a Future Attribute Prediction (FAP) auxiliary "
                    "head to a standard PPO miner backbone.\n\n"
                    "Oxygen deposition improved with FAP, but one candidate run appears broken.\n"
                    "**Verdict:** mixed\n"
                    "**Approach:** add a Future Attribute Prediction head to PPO miner training\n"
                    "**Evaluation:** 3 candidate runs vs 5 control runs over steps 0-700M\n"
                    "**Critical caveat:** One candidate run was broken.\n"
                    "**Recommended next step:** Repeat with matched infrastructure and more seeds.\n"
                ),
                "link_url": "https://example.com/note",
                "link_label": "Open note",
            }
        ],
    }
    training_dashboard = {"available": True, "generated_at": "2026-03-26T00:00:00Z", "jobs": []}

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    experiment = payload["goal_groups"][0]["experiments"][0]
    assert experiment["verdict"] == "MIXED"
    assert experiment["what_changed"] == "add a Future Attribute Prediction head to PPO miner training"
    assert experiment["what_it_involved"] == "3 candidate runs vs 5 control runs over steps 0-700M"
    assert experiment["findings"] == "Oxygen deposition improved with FAP, but one candidate run appears broken."
    assert (
        experiment["plain_english_result"]
        == "Oxygen deposition improved with FAP, but one candidate run appears broken."
    )
    assert experiment["biggest_confound"] == "One candidate run was broken."
    assert experiment["next_step"] == "Repeat with matched infrastructure and more seeds."


def test_build_training_focus_dashboard_ignores_blank_named_fields_in_findings() -> None:
    summary_feed = {
        "generated_at": "2026-03-26T00:00:00Z",
        "posts": [
            {
                "post_id": "analysis-blank-fields",
                "kind": "analysis_report",
                "timestamp": "2026-03-25T06:00:00Z",
                "header": "[analysis_report] Sparse dense-losses note",
                "thread_id": "dense-losses-blank-fields",
                "body": (
                    "Dense losses experiment. Candidate stayed roughly flat.\n\n"
                    "Critical caveat:\n"
                    "Recommended next step:\n"
                ),
            }
        ],
    }
    training_dashboard = {"available": True, "generated_at": "2026-03-26T00:00:00Z", "jobs": []}

    payload = build_training_focus_dashboard(summary_feed, training_dashboard)

    experiment = payload["goal_groups"][0]["experiments"][0]
    assert experiment["findings"] == "Dense losses experiment. Candidate stayed roughly flat."
    assert experiment["plain_english_result"] == "Dense losses experiment. Candidate stayed roughly flat."
    assert experiment["biggest_confound"] == ""
    assert experiment["next_step"] == ""


def test_training_group_thread_id_preserves_punctuation_distinctions() -> None:
    dot_variant = server_module._training_group_thread_id(
        server_module.FeedPost(
            kind="training_run",
            timestamp="2026-03-25T00:00:00Z",
            header="foo.bar.01",
            actor="relh@softmax.com",
            status="RUNNING",
        )
    )
    dash_variant = server_module._training_group_thread_id(
        server_module.FeedPost(
            kind="training_run",
            timestamp="2026-03-25T00:00:00Z",
            header="foo-bar.01",
            actor="relh@softmax.com",
            status="RUNNING",
        )
    )

    assert dot_variant != dash_variant


def test_build_training_dashboard_snapshot_reads_local_file_when_s3_bucket_unset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-19T06:00:00Z",
                "jobs": [
                    {
                        "job_id": 101,
                        "job_name": "arena_train_v42",
                        "status": "SUCCEEDED",
                        "submitted_at": 1742284800,
                        "end_at": 1742299200,
                        "duration_seconds": 14400,
                        "user": "alice@softmax.com",
                        "resources": "1x[L4:4]",
                        "wandb_url": "https://wandb.ai/metta-research/metta/runs/arena_train_v42",
                        "run_command": "./tools/run.py recipes.experiment.cogsguard.train run=arena_train_v42",
                        "junction_held_metric": "env_game/cogs/aligned.junction.held",
                        "junction_held_value": 4.5,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    payload = build_training_dashboard_snapshot(tmp_path)

    assert payload["available"] is True
    assert payload["generated_at"] == "2026-03-19T06:00:00Z"
    assert payload["jobs"][0]["job_id"] == 101
    assert payload["jobs"][0]["run_command"] == "./tools/run.py recipes.experiment.cogsguard.train run=arena_train_v42"
    assert payload["jobs"][0]["junction_held_value"] == 4.5


def test_build_training_dashboard_snapshot_refreshes_when_local_file_changes_without_cache_reset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    local_snapshot = tmp_path / "training-dashboard" / "latest.json"
    local_snapshot.parent.mkdir(parents=True, exist_ok=True)
    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-19T06:00:00Z",
                "jobs": [{"job_id": 101, "job_name": "arena_train_v42"}],
            }
        ),
        encoding="utf-8",
    )

    first_payload = build_training_dashboard_snapshot(tmp_path)
    assert first_payload["generated_at"] == "2026-03-19T06:00:00Z"
    assert first_payload["jobs"][0]["job_id"] == 101

    local_snapshot.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-19T07:00:00Z",
                "jobs": [{"job_id": 202, "job_name": "arena_train_v43"}],
            }
        ),
        encoding="utf-8",
    )
    updated_stat = local_snapshot.stat()
    os.utime(local_snapshot, ns=(updated_stat.st_atime_ns, updated_stat.st_mtime_ns + 1_000_000))

    second_payload = build_training_dashboard_snapshot(tmp_path)
    assert second_payload["generated_at"] == "2026-03-19T07:00:00Z"
    assert second_payload["jobs"][0]["job_id"] == 202


def test_build_training_dashboard_snapshot_reports_unavailable_when_local_file_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    payload = build_training_dashboard_snapshot(tmp_path)

    assert payload["available"] is False
    assert payload["generated_at"] is None
    assert payload["jobs"] == []
    assert "Snapshot missing at" in payload["notes"][0]


def test_build_training_dashboard_snapshot_reads_s3_file_when_bucket_is_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_training_dashboard_cache_state()
    monkeypatch.setenv(server_module.TRAINBOARD_S3_BUCKET_ENV, "observatory-private")
    monkeypatch.setenv(server_module.TRAINBOARD_S3_PREFIX_ENV, "/custom-root/")

    expected_key = "custom-root/training-dashboard/latest.json"
    listed_prefixes: list[tuple[str, str]] = []
    fetched_objects: list[tuple[str, str]] = []
    snapshot_payload = {
        "generated_at": "2026-03-19T06:00:00Z",
        "jobs": [
            {
                "job_id": 202,
                "job_name": "arena_train_v43",
                "status": "RUNNING",
                "submitted_at": 1742371200,
                "end_at": None,
                "duration_seconds": None,
                "user": "bob@softmax.com",
                "resources": "1x[L4:4]",
            }
        ],
    }

    class _FakeBody:
        def __init__(self, raw: bytes) -> None:
            self._raw = raw

        def read(self) -> bytes:
            return self._raw

    class _FakeS3Client:
        def list_objects_v2(self, *, Bucket: str, Prefix: str, MaxKeys: int) -> dict:
            listed_prefixes.append((Bucket, Prefix))
            assert MaxKeys == 1
            return {"Contents": [{"Key": expected_key}]}

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, _FakeBody]:
            fetched_objects.append((Bucket, Key))
            return {"Body": _FakeBody(json.dumps(snapshot_payload).encode("utf-8"))}

    monkeypatch.setattr(server_module, "_feed_s3_client_for_load", lambda: _FakeS3Client())

    payload = build_training_dashboard_snapshot(tmp_path)

    assert listed_prefixes == [("observatory-private", expected_key)]
    assert fetched_objects == [("observatory-private", expected_key)]
    assert payload["available"] is True
    assert payload["jobs"][0]["job_id"] == 202


def test_build_training_dashboard_snapshot_cache_isolated_by_state_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _reset_training_dashboard_cache_state()
    monkeypatch.delenv(server_module.TRAINBOARD_S3_BUCKET_ENV, raising=False)
    monkeypatch.delenv(server_module.TRAINBOARD_S3_PREFIX_ENV, raising=False)

    state_a = tmp_path / "state-a"
    state_b = tmp_path / "state-b"
    snapshot_a = state_a / "training-dashboard" / "latest.json"
    snapshot_b = state_b / "training-dashboard" / "latest.json"
    snapshot_a.parent.mkdir(parents=True, exist_ok=True)
    snapshot_b.parent.mkdir(parents=True, exist_ok=True)
    snapshot_a.write_text(
        json.dumps({"generated_at": "2026-03-19T06:00:00Z", "jobs": [{"job_id": 1}]}),
        encoding="utf-8",
    )
    snapshot_b.write_text(
        json.dumps({"generated_at": "2026-03-20T06:00:00Z", "jobs": [{"job_id": 2}]}),
        encoding="utf-8",
    )

    payload_a = build_training_dashboard_snapshot(state_a)
    payload_b = build_training_dashboard_snapshot(state_b)

    assert payload_a["jobs"][0]["job_id"] == 1
    assert payload_b["jobs"][0]["job_id"] == 2


def test_pipeline_and_funnel_routes_respect_base_path(monkeypatch, tmp_path: Path) -> None:
    pipeline_payload = {"available": True, "experiments": {"running_now": 2}}
    audit_payload = {"supports_multi_policy_training": True}
    funnel_payload = {"tasks_total": 4, "stages": {"paper_selected": 3}}
    program_payload = {"program_count": 2, "programs": [{"program_name": "Misc & Forwarded"}]}
    monkeypatch.setattr(server_module, "build_pipeline_snapshot_for_state_dir", lambda _state_dir: pipeline_payload)
    monkeypatch.setattr(server_module, "build_pipeline_audit", lambda: audit_payload)
    monkeypatch.setattr(server_module, "build_research_funnel_for_state_dir", lambda _state_dir: funnel_payload)
    monkeypatch.setattr(server_module, "build_research_programs_for_state_dir", lambda _state_dir: program_payload)

    class _StubHandler:
        def __init__(self, path: str) -> None:
            self.path = path
            self.server = SimpleNamespace(state_dir=tmp_path, base_path="/train-board")
            self.responses: list[tuple[int, dict]] = []

        def _write_json(self, status_code: int, payload: dict) -> None:
            self.responses.append((status_code, payload))

        def _serve_file(self, _path: Path, _content_type: str) -> None:
            raise AssertionError("unexpected file serving in API route test")

    pipeline_handler = _StubHandler("/train-board/api/v1/pipeline")
    server_module.TrainingBoardHandler.do_GET(pipeline_handler)
    assert pipeline_handler.responses == [(200, pipeline_payload)]

    funnel_handler = _StubHandler("/train-board/api/v1/research-funnel")
    server_module.TrainingBoardHandler.do_GET(funnel_handler)
    assert funnel_handler.responses == [(200, funnel_payload)]

    audit_handler = _StubHandler("/train-board/api/v1/pipeline-audit")
    server_module.TrainingBoardHandler.do_GET(audit_handler)
    assert audit_handler.responses == [(200, audit_payload)]

    program_handler = _StubHandler("/train-board/api/v1/research-programs")
    server_module.TrainingBoardHandler.do_GET(program_handler)
    assert program_handler.responses == [(200, program_payload)]

    off_prefix_handler = _StubHandler("/api/v1/pipeline")
    server_module.TrainingBoardHandler.do_GET(off_prefix_handler)
    assert off_prefix_handler.responses == [(404, {"error": "not found"})]


def test_build_pipeline_audit_has_canonical_keys() -> None:
    payload = build_pipeline_audit()
    assert payload["supports_multi_policy_training"] is True
    assert "cogsguard_train_defaults" in payload
    assert "launch_reliability" in payload
    assert "loss_inventory" in payload


def test_pipeline_snapshot_reads_embedded_training_dashboard_snapshot(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        server_module,
        "build_training_dashboard_snapshot",
        lambda _state_dir: {
            "available": True,
            "generated_at": "2026-03-20T00:00:00Z",
            "jobs": [],
            "pipeline": {
                "generated_at": "2026-03-20T00:00:00Z",
                "available": True,
                "source": "training_dashboard_snapshot",
                "experiments": {"running_now": 3},
            },
        },
    )

    payload = server_module.build_pipeline_snapshot_for_state_dir(tmp_path)
    assert payload["available"] is True
    assert payload["source"] == "training_dashboard_snapshot"
    assert payload["experiments"]["running_now"] == 3


def test_pipeline_snapshot_returns_unavailable_when_snapshot_has_no_pipeline(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        server_module,
        "build_training_dashboard_snapshot",
        lambda _state_dir: {"available": True, "generated_at": "2026-03-20T00:00:00Z", "jobs": []},
    )

    payload = server_module.build_pipeline_snapshot_for_state_dir(tmp_path)
    assert payload["available"] is False
    assert payload["source"] == "training_dashboard_snapshot"
    assert "missing" in payload["notes"][0].lower()


def test_pipeline_audit_returns_degraded_payload_when_build_fails(monkeypatch) -> None:
    monkeypatch.setattr(server_module, "_pipeline_audit_cache_payload", None)
    monkeypatch.setattr(server_module, "_pipeline_audit_cache_expires_at", 0.0)
    monkeypatch.setattr(
        server_module,
        "build_training_pipeline_audit_snapshot",
        lambda: (_ for _ in ()).throw(RuntimeError("simulated pipeline audit failure")),
    )

    payload = build_pipeline_audit()
    assert payload["supports_multi_policy_training"] is False
    assert payload["cogsguard_train_defaults"]["command"] == "-"
    assert payload["multi_policy"]["supported"] is False
    assert payload["launch_reliability"]["has_automatic_retry"] is False
    assert "Pipeline audit unavailable" in payload["launch_reliability"]["notes"][0]
    assert "simulated pipeline audit failure" in payload["launch_reliability"]["notes"][0]


@pytest.mark.parametrize(
    ("resolver", "repo_attr", "repo_file_name", "state_path_builder", "state_attr"),
    [
        (
            dashboard_cache_path_for_state_dir,
            "default_repo_cache_path",
            "repo_cache.ndjson",
            lambda state_dir: cache_path_for_state_dir(state_dir),
            None,
        ),
        (
            task_ranking_llm_cache_path_for_state_dir,
            "_default_repo_cache_path",
            "repo_llm_cache.ndjson",
            lambda state_dir: cache_path_for_state_dir(state_dir).parent / "task_llm_scores.ndjson",
            "default_llm_cache_path",
        ),
    ],
)
def test_state_dir_cache_paths_prefer_newer_cache_between_repo_and_state(
    monkeypatch,
    tmp_path: Path,
    resolver,
    repo_attr: str,
    repo_file_name: str,
    state_path_builder,
    state_attr: str | None,
) -> None:
    repo_cache_path = tmp_path / repo_file_name
    repo_cache_path.write_text("", encoding="utf-8")

    state_cache_path = state_path_builder(tmp_path)
    state_cache_path.parent.mkdir(parents=True, exist_ok=True)
    state_cache_path.write_text("", encoding="utf-8")
    if repo_attr == "_default_repo_cache_path":
        monkeypatch.setattr(server_module, repo_attr, lambda *_, **__: repo_cache_path)
    else:
        monkeypatch.setattr(server_module, repo_attr, lambda _: repo_cache_path)
    if state_attr is not None:
        monkeypatch.setattr(server_module, state_attr, lambda _: state_cache_path)

    os.utime(state_cache_path, (1, 1))
    os.utime(repo_cache_path, (2, 2))
    assert resolver(tmp_path) == repo_cache_path

    os.utime(state_cache_path, (3, 3))
    assert resolver(tmp_path) == state_cache_path


def test_dashboard_cache_path_falls_back_to_repo_cache_when_state_missing(monkeypatch, tmp_path: Path) -> None:
    repo_cache_path = tmp_path / "repo_cache.ndjson"
    monkeypatch.setattr(server_module, "default_repo_cache_path", lambda _: repo_cache_path)
    assert dashboard_cache_path_for_state_dir(tmp_path) == repo_cache_path


def test_default_repo_cache_path_falls_back_to_state_cache_when_repo_missing(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(server_module, "REPO_CACHE_DIRECTORY", ".missing-trainboard-cache")
    assert default_repo_cache_path(tmp_path) == cache_path_for_state_dir(tmp_path)
