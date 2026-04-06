"""Small localhost server for the trainingboard six-axis dashboard."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shlex
import sys
import time
import urllib.parse
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional, cast

import boto3

from metta.trainingboard.llm_scoring import default_llm_cache_path, load_llm_scores_by_gid
from metta.trainingboard.models import (
    CogsguardTrainDefaultsAudit,
    FeedPost,
    FeedPostKind,
    LaunchReliabilityAudit,
    LLMTaskScores,
    LossInventoryAudit,
    MultiPolicySupportAudit,
    RankedTask,
    ResearchPaperRecord,
    SummaryFeed,
    TrainingPipelineAuditSnapshot,
    TrainingPipelineSnapshot,
)
from metta.trainingboard.normalized_cache import load_normalized_records
from metta.trainingboard.pipeline_metrics import (
    build_research_funnel_snapshot,
    build_research_programs_snapshot,
    build_training_pipeline_audit_snapshot,
)
from metta.trainingboard.scoring import (
    build_dashboard_snapshot,
    build_task_leaderboards,
    build_task_ranking_snapshot,
)

FRONTEND_ROOT = Path(__file__).resolve().parents[1] / "frontend"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8877
DEFAULT_STATE_DIR = Path("~/.trainingboard").expanduser()
DEFAULT_CACHE_RELATIVE_PATH = Path("cache/asana_research_cache.ndjson")
DEFAULT_REPO_CACHE_FILE_NAME = "asana_research_cache.ndjson"
DEFAULT_REPO_LLM_CACHE_FILE_NAME = "task_llm_scores.ndjson"
REPO_CACHE_DIRECTORY = Path("trainboard/data")
PIPELINE_AUDIT_CACHE_TTL_SECONDS = 1800

_pipeline_audit_cache_payload: Optional[dict] = None
_pipeline_audit_cache_expires_at: float = 0.0

FEED_DIR_NAME = "feed"
DEFAULT_FEED_DIR = Path("~/.trainingboard/feed").expanduser()
FEED_CACHE_TTL_SECONDS = 30
TRAINBOARD_S3_BUCKET_ENV = "TRAINBOARD_S3_BUCKET"
TRAINBOARD_S3_PREFIX_ENV = "TRAINBOARD_S3_PREFIX"
DEFAULT_TRAINBOARD_S3_PREFIX = "trainboard/"
TRAINING_DASHBOARD_DIR_NAME = "training-dashboard"
TRAINING_DASHBOARD_LATEST_FILE_NAME = "latest.json"
TRAINING_DASHBOARD_CACHE_TTL_SECONDS = 3600
_feed_cache_payload: Optional[dict] = None
_feed_cache_key: Optional[tuple[str, str, str, str, str]] = None
_feed_cache_expires_at: float = 0.0
_feed_s3_client: Optional[Any] = None
_training_dashboard_cache_payload: Optional[dict] = None
_training_dashboard_cache_key: Optional[tuple[str, str, str, str]] = None
_training_dashboard_cache_expires_at: float = 0.0
_RUN_MONTH_PATTERN = re.compile(
    r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|"
    r"january|february|march|april|june|july|august|september|october|november|december)"
    r"(\d{1,2})$",
    re.IGNORECASE,
)
_RUN_COMPACT_DATE_PATTERN = re.compile(r"^(20\d{2})(\d{2})(\d{2})([a-z])?$", re.IGNORECASE)
_RUN_PR_PATTERN = re.compile(r"^pr(\d+)$", re.IGNORECASE)
_TRAINING_GROUP_THREAD_PREFIX = "training-group:"
_TRAINING_FOCUS_TIMING_NOTE = "Human time, LLM loop time, and frustration are not instrumented in the current snapshot."
_ANALYSIS_METRIC_LINE_PATTERN = re.compile(
    r"(?im)^\s*(?:[-*]\s+)?(?:\*\*)?(?P<label>[^:\n]+?)(?:\*\*)?:\s*"
    r"candidate mean (?P<candidate>[-+]?\d+(?:\.\d+)?) "
    r"vs control mean (?P<control>[-+]?\d+(?:\.\d+)?)"
    r",\s*Δ\s*=\s*(?P<delta>[-+]?\d+(?:\.\d+)?)"
    r".*?—\s*(?:\*\*)?(?P<significance>significant|not significant)(?:\*\*)?\s*$"
)
_RUN_NAME_RANGE_PATTERN = re.compile(
    r"\b(?P<prefix>[A-Za-z0-9_.-]*[A-Za-z_][A-Za-z0-9_.-]*\.)(?P<start>\d{2})(?:-|–)(?P<end>\d{2})(?!\d)\b"
)
_RUN_NAME_TOKEN_PATTERN = re.compile(r"\b[A-Za-z0-9_]+(?:[.-][A-Za-z0-9_]+){2,}\b")
_RUN_TOKEN_LABELS = {
    "cogsguard": ("Cogsguard", True),
    "clips": ("Clips", True),
    "cogs": ("Cogs", True),
    "objective_mine": ("objective mine", True),
    "no_teacher": ("without teacher guidance", True),
    "teacher": ("with teacher guidance", True),
    "no_routed": ("without routed actions", True),
    "routed": ("with routed actions", True),
}


def _normalize_base_path(raw: str) -> str:
    value = raw.strip()
    if not value or value == "/":
        return ""
    if not value.startswith("/"):
        msg = "base path must start with '/'"
        raise ValueError(msg)
    return value.rstrip("/")


def _strip_base_path(path: str, base_path: str) -> Optional[str]:
    if not base_path:
        return path
    if path == base_path:
        return "/"
    if path.startswith(f"{base_path}/"):
        return path[len(base_path) :]
    return None


def cache_path_for_state_dir(state_dir: Path) -> Path:
    return state_dir.expanduser() / DEFAULT_CACHE_RELATIVE_PATH


def llm_cache_path_for_state_dir(state_dir: Path) -> Path:
    return default_llm_cache_path(state_dir)


def _discover_repo_cache_dir() -> Optional[Path]:
    module_path = Path(__file__).resolve()
    for parent in module_path.parents:
        candidate = parent / REPO_CACHE_DIRECTORY
        if candidate.is_dir():
            return candidate

    cwd = Path.cwd().resolve()
    for parent in (cwd, *cwd.parents):
        candidate = parent / REPO_CACHE_DIRECTORY
        if candidate.is_dir():
            return candidate
    return None


def _default_repo_cache_path(
    file_name: str,
    *,
    state_dir: Optional[Path],
    state_path_for_dir: Callable[[Path], Path],
) -> Path:
    repo_cache_dir = _discover_repo_cache_dir()
    if repo_cache_dir is not None:
        return repo_cache_dir / file_name
    return state_path_for_dir(state_dir or DEFAULT_STATE_DIR)


def default_repo_cache_path(state_dir: Optional[Path] = None) -> Path:
    return _default_repo_cache_path(
        DEFAULT_REPO_CACHE_FILE_NAME,
        state_dir=state_dir,
        state_path_for_dir=cache_path_for_state_dir,
    )


def default_repo_llm_cache_path(state_dir: Optional[Path] = None) -> Path:
    return _default_repo_cache_path(
        DEFAULT_REPO_LLM_CACHE_FILE_NAME,
        state_dir=state_dir,
        state_path_for_dir=llm_cache_path_for_state_dir,
    )


def _prefer_newer_cache(state_path: Path, repo_path: Path) -> Path:
    if repo_path.is_file() and state_path.is_file():
        if repo_path.stat().st_mtime >= state_path.stat().st_mtime:
            return repo_path
        return state_path
    if repo_path.is_file():
        return repo_path
    if state_path.is_file():
        return state_path
    return repo_path


def dashboard_cache_path_for_state_dir(state_dir: Path) -> Path:
    return _prefer_newer_cache(cache_path_for_state_dir(state_dir), default_repo_cache_path(state_dir))


def task_ranking_llm_cache_path_for_state_dir(state_dir: Path) -> Path:
    return _prefer_newer_cache(llm_cache_path_for_state_dir(state_dir), default_repo_llm_cache_path(state_dir))


def _load_board_inputs_for_state_dir(
    state_dir: Path,
) -> tuple[list[ResearchPaperRecord], dict[str, LLMTaskScores], Path]:
    llm_cache_path = task_ranking_llm_cache_path_for_state_dir(state_dir)
    return (
        load_normalized_records(dashboard_cache_path_for_state_dir(state_dir)),
        load_llm_scores_by_gid(llm_cache_path),
        llm_cache_path,
    )


def build_dashboard_payload(
    papers: list[ResearchPaperRecord],
    *,
    llm_scores_by_gid: dict[str, LLMTaskScores],
    llm_cache_path: Path,
) -> dict:
    snapshot = build_dashboard_snapshot(papers, llm_scores_by_gid=llm_scores_by_gid)
    llm_scored_tasks = sum(1 for paper in papers if paper.gid in llm_scores_by_gid)
    total_tasks = len(papers)
    payload = snapshot.model_dump()
    payload["scoring_source"] = "llm_only"
    payload["llm_scored_tasks"] = llm_scored_tasks
    payload["tasks_total"] = total_tasks
    payload["llm_coverage"] = round(llm_scored_tasks / total_tasks, 3) if total_tasks > 0 else 0.0
    payload["llm_cache_path"] = str(llm_cache_path)
    return payload


def build_task_ranking_payload(
    papers: list[ResearchPaperRecord],
    *,
    llm_scores_by_gid: dict[str, LLMTaskScores],
    llm_cache_path: Path,
    limit: int = 60,
    leaderboard_top_n: Optional[int] = None,
) -> dict:
    full_snapshot = build_task_ranking_snapshot(
        papers,
        limit=None if leaderboard_top_n is not None else limit,
        llm_scores_by_gid=llm_scores_by_gid,
        require_llm_scores=True,
    )
    payload = full_snapshot.model_dump()
    if leaderboard_top_n is not None:
        leaderboards = build_task_leaderboards(full_snapshot.ranked_tasks, top_n=leaderboard_top_n)
        top_overall = cast(list[RankedTask], leaderboards["top_overall"])
        top_by_axis = cast(dict[str, list[RankedTask]], leaderboards["top_by_axis"])
        payload["ranked_tasks"] = payload["ranked_tasks"][: max(0, limit)]
        payload["leaderboards"] = {
            "top_overall": [task.model_dump() for task in top_overall],
            "top_by_axis": {axis_id: [task.model_dump() for task in tasks] for axis_id, tasks in top_by_axis.items()},
        }
    payload["llm_cache_path"] = str(llm_cache_path)
    return payload


def build_dashboard_for_state_dir(state_dir: Path) -> dict:
    papers, llm_scores_by_gid, llm_cache_path = _load_board_inputs_for_state_dir(state_dir)
    return build_dashboard_payload(papers, llm_scores_by_gid=llm_scores_by_gid, llm_cache_path=llm_cache_path)


def build_task_ranking_for_state_dir(state_dir: Path, limit: int = 60, leaderboard_top_n: int = 10) -> dict:
    papers, llm_scores_by_gid, llm_cache_path = _load_board_inputs_for_state_dir(state_dir)
    return build_task_ranking_payload(
        papers,
        llm_scores_by_gid=llm_scores_by_gid,
        llm_cache_path=llm_cache_path,
        limit=limit,
        leaderboard_top_n=leaderboard_top_n,
    )


def build_board_payload_for_state_dir(state_dir: Path) -> dict:
    papers, llm_scores_by_gid, llm_cache_path = _load_board_inputs_for_state_dir(state_dir)
    training_dashboard = build_training_dashboard_snapshot(state_dir)
    summary_feed = build_summary_feed(state_dir, training_dashboard=training_dashboard)
    pipeline_snapshot = _pipeline_snapshot_from_training_dashboard(training_dashboard)
    return {
        "summary_feed": summary_feed,
        "training_dashboard": training_dashboard,
        "training_focus_dashboard": build_training_focus_dashboard(summary_feed, training_dashboard),
        "dashboard": build_dashboard_payload(
            papers, llm_scores_by_gid=llm_scores_by_gid, llm_cache_path=llm_cache_path
        ),
        "task_ranking": build_task_ranking_payload(
            papers,
            llm_scores_by_gid=llm_scores_by_gid,
            llm_cache_path=llm_cache_path,
        ),
        "pipeline": pipeline_snapshot,
        "pipeline_audit": build_pipeline_audit(),
        "research_funnel": build_research_funnel_snapshot(
            papers,
            llm_scores_by_gid=llm_scores_by_gid,
        ).model_dump(),
        "research_programs": build_research_programs_snapshot(papers).model_dump(),
    }


def _pipeline_snapshot_from_training_dashboard(training_dashboard: dict) -> dict:
    pipeline = training_dashboard.get("pipeline")
    if isinstance(pipeline, dict) and pipeline:
        return pipeline

    notes = training_dashboard.get("notes") or []
    note = str(notes[0]) if notes else "Pipeline snapshot missing from training dashboard snapshot."
    return TrainingPipelineSnapshot(
        generated_at=str(training_dashboard.get("generated_at") or datetime.now(tz=UTC).isoformat()),
        available=False,
        source="training_dashboard_snapshot",
        notes=[note],
    ).model_dump()


def build_pipeline_snapshot_for_state_dir(state_dir: Path) -> dict:
    return _pipeline_snapshot_from_training_dashboard(build_training_dashboard_snapshot(state_dir))


def build_pipeline_snapshot() -> dict:
    return build_pipeline_snapshot_for_state_dir(DEFAULT_STATE_DIR)


def build_pipeline_audit() -> dict:
    now_monotonic = time.monotonic()
    global _pipeline_audit_cache_payload, _pipeline_audit_cache_expires_at
    if _pipeline_audit_cache_payload is not None and now_monotonic < _pipeline_audit_cache_expires_at:
        return _pipeline_audit_cache_payload

    try:
        payload = build_training_pipeline_audit_snapshot().model_dump()
    except Exception as exc:
        payload = _build_unavailable_pipeline_audit_payload(exc)
    _pipeline_audit_cache_payload = payload
    _pipeline_audit_cache_expires_at = now_monotonic + PIPELINE_AUDIT_CACHE_TTL_SECONDS
    return payload


def _build_unavailable_pipeline_audit_payload(exc: Exception) -> dict:
    note = f"Pipeline audit unavailable: {type(exc).__name__}: {exc}"
    return TrainingPipelineAuditSnapshot(
        generated_at=datetime.now(tz=UTC).isoformat(),
        supports_multi_policy_training=False,
        cogsguard_train_defaults=CogsguardTrainDefaultsAudit(
            command="-",
            default_layout="-",
            default_num_agents=1,
            default_max_steps=1,
            default_policy_assets=[],
            default_losses=[],
            conditional_losses=[],
            progress_metric="-",
        ),
        multi_policy=MultiPolicySupportAudit(
            supported=False,
            mechanism="Unavailable",
            evidence_paths=[],
            example_recipe="-",
            example_policies=[],
            example_slices=[],
        ),
        launch_reliability=LaunchReliabilityAudit(
            has_automatic_retry=False,
            retry_strategy="Unavailable",
            notes=[note],
        ),
        loss_inventory=LossInventoryAudit(recipe_loss_keys=[], core_loss_modules=[]),
    ).model_dump()


def _feed_dir_for_state_dir(state_dir: Path) -> Path:
    return state_dir.expanduser() / FEED_DIR_NAME


def _normalize_trainboard_s3_prefix(raw_prefix: str) -> str:
    normalized = raw_prefix.strip().strip("/")
    if not normalized:
        return ""
    return f"{normalized}/"


def _trainboard_s3_bucket() -> str:
    return os.environ.get(TRAINBOARD_S3_BUCKET_ENV, "").strip()


def _trainboard_s3_prefix() -> str:
    raw_prefix = os.environ.get(TRAINBOARD_S3_PREFIX_ENV, DEFAULT_TRAINBOARD_S3_PREFIX)
    return _normalize_trainboard_s3_prefix(raw_prefix)


def _feed_s3_prefix() -> str:
    return f"{_trainboard_s3_prefix()}{FEED_DIR_NAME}/"


def _training_dashboard_s3_key() -> str:
    return f"{_trainboard_s3_prefix()}{TRAINING_DASHBOARD_DIR_NAME}/{TRAINING_DASHBOARD_LATEST_FILE_NAME}"


def _training_dashboard_local_path_for_state_dir(state_dir: Path) -> Path:
    return state_dir.expanduser() / TRAINING_DASHBOARD_DIR_NAME / TRAINING_DASHBOARD_LATEST_FILE_NAME


def _training_dashboard_local_source_marker(local_path: Path) -> str:
    if not local_path.is_file():
        return "missing"
    stat = local_path.stat()
    return f"{stat.st_mtime_ns}:{stat.st_size}"


def _training_dashboard_cache_key_for_env(state_dir: Path) -> tuple[str, str, str, str]:
    bucket = _trainboard_s3_bucket()
    if bucket:
        return ("s3", bucket, _training_dashboard_s3_key(), "")
    local_path = _training_dashboard_local_path_for_state_dir(state_dir)
    return ("local", str(local_path), "", _training_dashboard_local_source_marker(local_path))


def _training_dashboard_unavailable_payload(note: str) -> dict:
    return {
        "available": False,
        "generated_at": None,
        "jobs": [],
        "notes": [note],
    }


def _training_dashboard_available_payload(payload: dict) -> dict:
    merged = dict(payload)
    merged.setdefault("generated_at", None)
    merged.setdefault("jobs", [])
    merged["available"] = True
    return merged


def _load_training_dashboard_snapshot_from_s3(*, bucket: str, key: str) -> dict:
    s3_client = _feed_s3_client_for_load()
    listing = s3_client.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1)
    contents = listing.get("Contents", [])
    if not contents or contents[0].get("Key") != key:
        return _training_dashboard_unavailable_payload(f"Snapshot missing at s3://{bucket}/{key}")

    response = s3_client.get_object(Bucket=bucket, Key=key)
    raw = json.loads(response["Body"].read())
    return _training_dashboard_available_payload(raw)


def _load_training_dashboard_snapshot_from_local(*, local_path: Path) -> dict:
    if not local_path.is_file():
        return _training_dashboard_unavailable_payload(f"Snapshot missing at {local_path}")
    raw = json.loads(local_path.read_text(encoding="utf-8"))
    return _training_dashboard_available_payload(raw)


def build_training_dashboard_snapshot(state_dir: Path) -> dict:
    global _training_dashboard_cache_payload, _training_dashboard_cache_key, _training_dashboard_cache_expires_at

    now = time.monotonic()
    cache_key = _training_dashboard_cache_key_for_env(state_dir)
    if (
        _training_dashboard_cache_payload is not None
        and _training_dashboard_cache_key == cache_key
        and now < _training_dashboard_cache_expires_at
    ):
        return _training_dashboard_cache_payload

    bucket = _trainboard_s3_bucket()
    if bucket:
        payload = _load_training_dashboard_snapshot_from_s3(bucket=bucket, key=_training_dashboard_s3_key())
    else:
        payload = _load_training_dashboard_snapshot_from_local(
            local_path=_training_dashboard_local_path_for_state_dir(state_dir)
        )

    _training_dashboard_cache_payload = payload
    _training_dashboard_cache_key = cache_key
    _training_dashboard_cache_expires_at = now + TRAINING_DASHBOARD_CACHE_TTL_SECONDS
    return payload


def _feed_local_source_marker(feed_dir: Path) -> str:
    if not feed_dir.is_dir():
        return "missing"
    file_count = 0
    latest_mtime_ns = 0
    total_size = 0
    for path in feed_dir.glob("*.json"):
        file_count += 1
        stat = path.stat()
        latest_mtime_ns = max(latest_mtime_ns, stat.st_mtime_ns)
        total_size += stat.st_size
    return f"{file_count}:{latest_mtime_ns}:{total_size}"


def _feed_cache_key_for_state_dir(
    state_dir: Path, *, training_dashboard: Optional[dict] = None
) -> tuple[str, str, str, str, str]:
    bucket = _trainboard_s3_bucket()
    source_marker = ""
    training_marker = ""
    if training_dashboard is not None:
        training_marker = str(training_dashboard.get("generated_at") or "")
        if not training_marker and training_dashboard.get("available") is False:
            training_marker = "unavailable"
    if bucket:
        return ("s3", bucket, _feed_s3_prefix(), source_marker, training_marker)
    source_marker = _feed_local_source_marker(_feed_dir_for_state_dir(state_dir))
    return ("local", str(state_dir.expanduser()), "", source_marker, training_marker)


def _feed_s3_client_for_load() -> Any:
    global _feed_s3_client
    if _feed_s3_client is None:
        _feed_s3_client = boto3.client("s3")
    return _feed_s3_client


def _normalize_feed_post_payload(raw: dict[str, Any], *, fallback_post_id: str) -> FeedPost:
    payload = dict(raw)
    if "id" in payload and "post_id" not in payload:
        payload["post_id"] = payload.pop("id")
    if "post_id" not in payload or not payload["post_id"]:
        payload["post_id"] = fallback_post_id
    if "related_ids" not in payload and "related_id" in payload:
        related = payload.pop("related_id")
        payload["related_ids"] = [related] if related else []
    if "thread" in payload and "thread_id" not in payload:
        payload["thread_id"] = payload.pop("thread")
    if "link_text" in payload and "link_label" not in payload:
        payload["link_label"] = payload.pop("link_text")
    return FeedPost.model_validate(payload)


def _load_feed_posts_from_local(feed_dir: Path) -> list[FeedPost]:
    if not feed_dir.is_dir():
        return []
    posts: list[FeedPost] = []
    for path in sorted(feed_dir.glob("*.json"), reverse=True):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if "timestamp" not in raw or not raw["timestamp"]:
            mtime = path.stat().st_mtime
            raw["timestamp"] = datetime.fromtimestamp(mtime, tz=UTC).isoformat()
        posts.append(_normalize_feed_post_payload(raw, fallback_post_id=path.stem))
    return posts


def _load_feed_posts_from_s3(*, bucket: str, prefix: str) -> list[FeedPost]:
    s3_client = _feed_s3_client_for_load()
    paginator = s3_client.get_paginator("list_objects_v2")
    keys: list[str] = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for object_entry in page.get("Contents", []):
            key = object_entry["Key"]
            if key.endswith(".json"):
                keys.append(key)

    posts: list[FeedPost] = []
    for key in sorted(keys, reverse=True):
        response = s3_client.get_object(Bucket=bucket, Key=key)
        raw = json.loads(response["Body"].read())
        fallback_post_id = Path(key).stem
        posts.append(_normalize_feed_post_payload(raw, fallback_post_id=fallback_post_id))
    return posts


def _load_feed_posts(state_dir: Path) -> list[FeedPost]:
    bucket = _trainboard_s3_bucket()
    if bucket:
        return _load_feed_posts_from_s3(bucket=bucket, prefix=_feed_s3_prefix())
    return _load_feed_posts_from_local(_feed_dir_for_state_dir(state_dir))


def _iso_timestamp_from_unix_seconds(seconds: Any) -> str:
    numeric = float(seconds)
    return datetime.fromtimestamp(numeric, tz=UTC).isoformat().replace("+00:00", "Z")


def _title_case_phrase(value: str) -> str:
    phrase = value.strip()
    if not phrase:
        return ""
    return phrase[0].upper() + phrase[1:]


def _actor_handle(actor: str) -> str:
    handle = actor.strip().split("@", 1)[0]
    return handle.lower()


def _extract_recipe_label(command: str) -> str:
    if not command.strip():
        return ""
    try:
        parts = shlex.split(command)
    except ValueError:
        parts = command.split()
    for part in parts:
        if part.endswith(".train"):
            recipe_name = part.rsplit(".", 2)[-2].replace("_", " ").strip()
            if recipe_name:
                return _title_case_phrase(recipe_name)
    return ""


def _infer_recipe_label_from_tokens(tokens: list[str]) -> str:
    for token in tokens:
        normalized = token.strip().lower()
        if normalized == "cogsguard":
            return "Cogsguard"
    return ""


def _humanize_run_token(token: str) -> tuple[str, bool]:
    normalized = token.strip().lower()
    if not normalized:
        return "", False
    if normalized in _RUN_TOKEN_LABELS:
        return _RUN_TOKEN_LABELS[normalized]
    if normalized.startswith("routed_"):
        suffix = token.split("_", 1)[1].replace("_", " ").strip()
        if suffix:
            return f"with routed {suffix}", True
    if match := _RUN_PR_PATTERN.match(normalized):
        return f"PR {match.group(1)}", True
    if match := _RUN_MONTH_PATTERN.match(normalized):
        month_token, day = match.groups()
        month_name = month_token[:3].capitalize() if len(month_token) <= 3 else month_token.capitalize()
        return f"{month_name} {int(day)}", True
    if match := _RUN_COMPACT_DATE_PATTERN.match(normalized):
        year, month, day, _suffix = match.groups()
        try:
            parsed_date = datetime(int(year), int(month), int(day), tzinfo=UTC)
        except ValueError:
            return token.replace("_", " "), False
        return f"{parsed_date.strftime('%B')} {parsed_date.day}", True
    return token.replace("_", " "), False


def _build_training_run_summary(job: dict[str, Any]) -> tuple[str, str]:
    job_name = str(job.get("job_name") or "").strip()
    actor = str(job.get("user") or "").strip()
    actor_key = _actor_handle(actor)
    command = str(job.get("run_command") or "").strip()
    recipe_label = _extract_recipe_label(command)
    tokens = [token for token in job_name.split(".") if token]
    if not recipe_label:
        recipe_label = _infer_recipe_label_from_tokens(tokens)

    subject_phrases: list[str] = []
    modifier_phrases: list[str] = []
    known_detail_count = 0
    pr_labels: list[str] = []
    date_labels: list[str] = []
    for index, token in enumerate(tokens):
        normalized = token.strip().lower()
        if not normalized:
            continue
        if index == 0 and actor_key and normalized == actor_key:
            continue
        label, is_known = _humanize_run_token(token)
        if not label:
            continue
        if label.startswith("PR "):
            pr_labels.append(label)
            continue
        if _RUN_MONTH_PATTERN.match(normalized) or _RUN_COMPACT_DATE_PATTERN.match(normalized):
            date_labels.append(label)
            continue
        if recipe_label and label.lower() == recipe_label.lower():
            known_detail_count += int(is_known)
            continue
        if label.startswith(("with ", "without ")):
            modifier_phrases.append(label)
        else:
            subject_phrases.append(label)
        known_detail_count += int(is_known)

    detail_phrases = [*subject_phrases, *modifier_phrases]
    header_detail = " ".join(detail_phrases).strip()
    if recipe_label and header_detail:
        summary_header = f"{recipe_label}: {_title_case_phrase(header_detail)}"
    elif header_detail:
        summary_header = _title_case_phrase(header_detail)
    elif recipe_label:
        summary_header = f"{recipe_label} training run"
    elif job_name:
        summary_header = _title_case_phrase(job_name.replace(".", " ").replace("_", " "))
    else:
        summary_header = "Training run"

    recipe_phrase = f"{recipe_label} training run" if recipe_label else "training run"
    if header_detail and known_detail_count > 0:
        lead = f"This {recipe_phrase.lower()} targets {header_detail}."
    elif header_detail:
        lead = f'This {recipe_phrase.lower()} is named "{header_detail}".'
    elif job_name:
        lead = f'This {recipe_phrase.lower()} is named "{job_name}".'
    else:
        lead = "This training run has no additional metadata yet."

    details: list[str] = [lead]
    if pr_labels:
        details.append(f"It tracks {' and '.join(pr_labels)}.")
    if actor and date_labels:
        details.append(f"It was started by {actor} on {date_labels[0]}.")
    elif actor:
        details.append(f"It was started by {actor}.")
    elif date_labels:
        details.append(f"It was logged on {date_labels[0]}.")
    return summary_header, " ".join(details)


def _should_skip_training_feed_job(job: dict[str, Any]) -> bool:
    actor = str(job.get("user") or "").strip().lower()
    job_name = str(job.get("job_name") or "").strip().lower()
    if actor == "github":
        return True
    return job_name.startswith("runner.checks.")


def _looks_like_training_group_suffix(token: str) -> bool:
    normalized = token.strip().lower()
    if not normalized:
        return False
    if _RUN_MONTH_PATTERN.match(normalized) or _RUN_COMPACT_DATE_PATTERN.match(normalized):
        return True
    return normalized.isdigit() and len(normalized) <= 4


def _normalized_training_group_name(job_name: str) -> str:
    tokens = [token.strip() for token in job_name.split(".") if token.strip()]
    while len(tokens) > 2 and _looks_like_training_group_suffix(tokens[-1]):
        tokens.pop()
    return ".".join(tokens) if tokens else job_name.strip()


def _training_group_slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "unknown"


def _training_group_key(post: FeedPost) -> tuple[str, str]:
    actor_slug = _training_group_slug(post.actor or "unknown")
    group_name = _normalized_training_group_name(post.header or "")
    return actor_slug, group_name or (post.header or "")


def _training_group_thread_id(post: FeedPost) -> str:
    actor_slug, group_name = _training_group_key(post)
    encoded_group_name = urllib.parse.quote(group_name, safe="")
    return f"{_TRAINING_GROUP_THREAD_PREFIX}{actor_slug}:{encoded_group_name}"


def _training_group_status_summary(posts: list[FeedPost]) -> str:
    return _training_status_summary([str(post.status or "") for post in posts])


def _month_day_label_from_iso(timestamp: str) -> str:
    if not timestamp:
        return ""
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return f"{parsed.strftime('%B')} {parsed.day}"


def _grouped_training_run_summary(posts: list[FeedPost]) -> tuple[str, str]:
    newest_post = max(posts, key=lambda post: post.timestamp)
    run_name = _normalized_training_group_name(newest_post.header or "") or newest_post.header
    command = newest_post.command
    summary_header, _summary_body = _build_training_run_summary(
        {
            "job_name": run_name,
            "user": newest_post.actor,
            "run_command": command,
        }
    )
    if len(posts) > 1:
        summary_header = f"{summary_header} ({len(posts)} runs)"

    distinct_headers = {post.header for post in posts if post.header.strip()}
    if len(distinct_headers) == 1:
        lead = f"{len(posts)} runs with this exact name are grouped here."
    else:
        lead = f"{len(posts)} related training runs from the same run family are grouped here."

    body_parts = [lead]
    status_summary = _training_group_status_summary(posts)
    if status_summary:
        body_parts.append(f"Statuses: {status_summary}.")
    latest_started = _month_day_label_from_iso(newest_post.timestamp)
    if newest_post.actor and latest_started:
        body_parts.append(f"Latest run was started by {newest_post.actor} on {latest_started}.")
    elif newest_post.actor:
        body_parts.append(f"Latest run was started by {newest_post.actor}.")
    if len(distinct_headers) > 1:
        body_parts.append(f'Latest run: "{newest_post.header}".')
    return summary_header, " ".join(body_parts)


def _group_standalone_training_feed_posts(posts: list[FeedPost]) -> list[FeedPost]:
    grouped_posts: dict[tuple[str, str], list[FeedPost]] = {}
    for post in posts:
        if str(post.thread_id or "").strip():
            continue
        grouped_posts.setdefault(_training_group_key(post), []).append(post)

    for posts_in_group in grouped_posts.values():
        if len(posts_in_group) <= 1:
            continue
        synthetic_thread_id = _training_group_thread_id(posts_in_group[0])
        summary_header, summary_body = _grouped_training_run_summary(posts_in_group)
        newest_post = max(posts_in_group, key=lambda post: post.timestamp)
        for post in posts_in_group:
            post.thread_id = synthetic_thread_id
        newest_post.summary_header = summary_header
        newest_post.summary_body = summary_body
    return posts


def _training_dashboard_feed_posts(training_dashboard: dict) -> list[FeedPost]:
    if not training_dashboard.get("available"):
        return []

    posts: list[FeedPost] = []
    for job in training_dashboard.get("jobs", []):
        if _should_skip_training_feed_job(job):
            continue
        submitted_at = job.get("submitted_at")
        if submitted_at in (None, ""):
            continue
        job_id = job.get("job_id")
        job_name = str(job.get("job_name") or f"job-{job_id or 'unknown'}")
        metric_value = job.get("junction_held_value")
        formatted_metric_value = ""
        if metric_value not in (None, ""):
            try:
                formatted_metric_value = f"{float(metric_value):.3f}"
            except (TypeError, ValueError):
                formatted_metric_value = str(metric_value)
        meta = [str(job.get("user") or "-")]
        if formatted_metric_value:
            meta.append(f"Junction Held {formatted_metric_value}")
        metric_label = str(job.get("junction_held_metric") or "Junction held")
        if metric_label:
            meta.append(metric_label)
        related_ids = job.get("feed_related_ids") or job.get("related_ids") or []
        if isinstance(related_ids, str):
            related_ids = [related_ids]
        summary_header, summary_body = _build_training_run_summary(job)
        post = FeedPost(
            post_id=f"training-run-{job_id or job_name}",
            kind=FeedPostKind.TRAINING_RUN,
            timestamp=_iso_timestamp_from_unix_seconds(submitted_at),
            header=job_name,
            body="",
            summary_header=summary_header,
            summary_body=summary_body,
            link_url=str(job.get("wandb_url") or ""),
            link_label="Open run",
            thread_id=str(job.get("feed_thread_id") or job.get("thread_id") or ""),
            related_ids=[str(entry) for entry in related_ids if str(entry).strip()],
            actor=str(job.get("user") or ""),
            status=str(job.get("status") or ""),
            meta=meta,
            command=str(job.get("run_command") or ""),
            metric_label=metric_label,
            metric_value=formatted_metric_value,
        )
        posts.append(post)
    return _group_standalone_training_feed_posts(posts)


def build_summary_feed(state_dir: Path, *, training_dashboard: Optional[dict] = None) -> dict:
    global _feed_cache_payload, _feed_cache_key, _feed_cache_expires_at
    now = time.monotonic()
    dashboard_snapshot = (
        training_dashboard if training_dashboard is not None else build_training_dashboard_snapshot(state_dir)
    )
    cache_key = _feed_cache_key_for_state_dir(state_dir, training_dashboard=dashboard_snapshot)
    if _feed_cache_payload is not None and _feed_cache_key == cache_key and now < _feed_cache_expires_at:
        return _feed_cache_payload

    posts = _load_feed_posts(state_dir)
    posts.extend(_training_dashboard_feed_posts(dashboard_snapshot))
    payload = SummaryFeed.build(posts).model_dump()
    _feed_cache_payload = payload
    _feed_cache_key = cache_key
    _feed_cache_expires_at = now + FEED_CACHE_TTL_SECONDS
    return payload


def _strip_analysis_report_prefix(header: str) -> str:
    cleaned = re.sub(r"^\s*\[analysis_report\]\s*", "", header.strip(), flags=re.IGNORECASE)
    if cleaned and cleaned[0].islower():
        return cleaned[0].upper() + cleaned[1:]
    return cleaned


def _clean_training_focus_text(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip())
    if not normalized:
        return ""
    normalized = normalized.replace("**", "")
    normalized = re.sub(r"^(?:[-*]\s+)+", "", normalized)
    return normalized.strip()


def _training_focus_named_field_pattern(label: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?im)^\s*(?:[-*]\s+)?(?:\d+\.\s+)?(?:\*\*)?{re.escape(label)}(?:\*\*:|:\*\*|:)[ \t]*([^\r\n]*)\s*$"
    )


def _extract_named_field(text: str, label: str) -> str:
    match = _training_focus_named_field_pattern(label).search(text)
    if not match:
        return ""
    return _clean_training_focus_text(match.group(1))


def _split_sentences(text: str) -> list[str]:
    normalized = _clean_training_focus_text(text)
    if not normalized:
        return []
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", normalized) if part.strip()]


def _first_matching_sentence(text: str, patterns: list[str]) -> str:
    lowered_patterns = [pattern.lower() for pattern in patterns]
    for sentence in _split_sentences(text):
        lowered_sentence = sentence.lower()
        if any(pattern in lowered_sentence for pattern in lowered_patterns):
            return sentence
    return ""


def _analysis_narrative_lines(text: str) -> list[str]:
    named_fields = ("Approach", "Baseline", "Evaluation", "Verdict", "Recommended next step", "Critical caveat")
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _ANALYSIS_METRIC_LINE_PATTERN.match(line):
            continue
        if any(_training_focus_named_field_pattern(label).match(line) for label in named_fields):
            continue
        if line.startswith("* "):
            continue
        cleaned = _clean_training_focus_text(line)
        if cleaned:
            lines.append(cleaned)
    return lines


def _findings_sentence(text: str) -> str:
    narrative_lines = _analysis_narrative_lines(text)
    if not narrative_lines:
        return ""
    if len(narrative_lines) == 1:
        return narrative_lines[0]
    return narrative_lines[-1]


def _parse_metric_rollup(text: str) -> dict[str, Any]:
    metrics: list[dict[str, Any]] = []
    for match in _ANALYSIS_METRIC_LINE_PATTERN.finditer(text):
        label = match.group("label").strip()
        delta = float(match.group("delta"))
        significance = match.group("significance").strip().lower() == "significant"
        metrics.append(
            {
                "label": label,
                "delta": delta,
                "significant": significance,
            }
        )
    if not metrics:
        return {
            "tracked_metric_count": 0,
            "improved_metric_count": 0,
            "significant_positive_metric_count": 0,
            "summary": "",
        }

    improved = [metric for metric in metrics if metric["delta"] > 0]
    significant_positive = [metric for metric in improved if metric["significant"]]
    tracked_count = len(metrics)
    improved_count = len(improved)
    significant_positive_count = len(significant_positive)
    summary = ""
    if tracked_count == improved_count and significant_positive_count == tracked_count:
        summary = f"All {tracked_count} tracked resources improved significantly."
    elif improved_count > 0 and significant_positive_count == 1:
        strongest = significant_positive[0]["label"].replace(" Deposited", "").lower()
        summary = (
            f"{improved_count} of {tracked_count} tracked resources improved, "
            f"but {strongest} was the only significant gain."
        )
    elif improved_count > 0 and significant_positive_count > 1:
        summary = (
            f"{improved_count} of {tracked_count} tracked resources improved, "
            f"with {significant_positive_count} significant gains."
        )
    elif improved_count > 0:
        summary = f"{improved_count} of {tracked_count} tracked resources improved, but none were significant."
    else:
        summary = "No tracked resources improved against control."
    return {
        "tracked_metric_count": tracked_count,
        "improved_metric_count": improved_count,
        "significant_positive_metric_count": significant_positive_count,
        "summary": summary,
    }


def _title_from_summary_header(summary_header: str) -> str:
    if ":" in summary_header:
        return summary_header.split(":", 1)[1].strip()
    return summary_header.strip()


def _parse_iso_timestamp(raw: str) -> Optional[datetime]:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _date_range_label(timestamps: list[str]) -> str:
    parsed = sorted(
        timestamp for timestamp in (_parse_iso_timestamp(raw) for raw in timestamps) if timestamp is not None
    )
    if not parsed:
        return ""
    first = parsed[0]
    last = parsed[-1]
    if first.date() == last.date():
        return f"{first.strftime('%B')} {first.day}"
    return f"{first.strftime('%B')} {first.day} to {last.strftime('%B')} {last.day}"


def _format_duration_label(duration_seconds: int) -> str:
    if duration_seconds <= 0:
        return "0h"
    hours = duration_seconds // 3600
    minutes = (duration_seconds % 3600) // 60
    days = hours // 24
    remaining_hours = hours % 24
    if days:
        if remaining_hours:
            return f"{days}d {remaining_hours}h"
        return f"{days}d"
    if hours:
        return f"{hours}h"
    if minutes:
        return f"{minutes}m"
    return "<1m"


def _format_large_count(value: int) -> str:
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(value)


def _training_status_summary(statuses: list[str]) -> str:
    ordered_statuses = ["RUNNING", "FAILED_SETUP", "FAILED_CONTROLLER", "FAILED", "CANCELLED", "SUCCEEDED"]
    counts = Counter(status.strip().upper() or "UNKNOWN" for status in statuses)
    labels: list[str] = []
    for status in ordered_statuses:
        count = counts.pop(status, 0)
        if count:
            labels.append(f"{count} {status.lower().replace('_', ' ')}")
    for status, count in sorted(counts.items()):
        labels.append(f"{count} {status.lower().replace('_', ' ')}")
    return ", ".join(labels)


def _training_focus_timing(wall_clock_seconds: int) -> dict[str, Any]:
    return {
        "wall_clock_seconds": wall_clock_seconds,
        "wall_clock_label": _format_duration_label(wall_clock_seconds),
        "human_time_label": "Untracked",
        "llm_loop_time_label": "Untracked",
        "frustration_label": "Untracked",
        "note": _TRAINING_FOCUS_TIMING_NOTE,
    }


def _empty_metric_rollup() -> dict[str, Any]:
    return {
        "tracked_metric_count": 0,
        "improved_metric_count": 0,
        "significant_positive_metric_count": 0,
        "summary": "",
    }


def _infer_goal_label(*, title: str, body: str, run_names: list[str]) -> str:
    haystack = " ".join([title, body, *run_names]).lower()
    if any(keyword in haystack for keyword in ("vicreg", "future attribute", "auxiliary", "distributional return")):
        return "Dense losses"
    if any(keyword in haystack for keyword in ("teacher", "distill", "kickstart", "clon")):
        return "Teacher / distillation"
    if any(keyword in haystack for keyword in ("fabric", "cognitivesubstrate", "popgym", "wrapper tuning", "runtime")):
        return "Architecture / environment"
    if any(keyword in haystack for keyword in ("anomaly", "state tracking", "memory")):
        return "Anomaly investigation"
    return "Training systems"


def _is_training_focus_note_kind(kind: Any) -> bool:
    normalized = str(kind or "").strip().lower()
    return normalized == "analysis_report" or normalized.startswith("experiment")


def _wandb_run_name_from_url(url: str) -> str:
    value = str(url or "").strip()
    if not value:
        return ""
    parsed = urllib.parse.urlparse(value)
    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) >= 2 and path_parts[-2] == "runs":
        return path_parts[-1]
    return ""


def _normalize_focus_title_key(title: str) -> str:
    normalized = _strip_analysis_report_prefix(title)
    normalized = re.sub(r"\bpr\s*#?\s*\d+\b", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized.lower())
    return normalized.strip()


def _expand_run_name_ranges(text: str) -> set[str]:
    matches: set[str] = set()
    for match in _RUN_NAME_RANGE_PATTERN.finditer(text):
        prefix = match.group("prefix")
        start = int(match.group("start"))
        end = int(match.group("end"))
        width = len(match.group("start"))
        if end < start or end - start > 20:
            continue
        for value in range(start, end + 1):
            matches.add(f"{prefix}{value:0{width}d}")
    return matches


def _extract_run_name_candidates_from_text(text: str) -> set[str]:
    if not text.strip():
        return set()
    candidates = _expand_run_name_ranges(text)
    wandb_run_name = _wandb_run_name_from_url(text)
    if wandb_run_name:
        candidates.add(wandb_run_name)
    for token in _RUN_NAME_TOKEN_PATTERN.findall(text):
        if "/" in token or "://" in token:
            continue
        if token.count(".") < 2:
            continue
        if not any(character.isdigit() for character in token):
            continue
        candidates.add(token.strip("()[]{}.,;:"))
    return {candidate for candidate in candidates if candidate}


def _run_family_key(run_name: str) -> str:
    tokens = [token.strip() for token in run_name.split(".") if token.strip()]
    while len(tokens) > 2 and _looks_like_training_group_suffix(tokens[-1]):
        tokens.pop()
    tokens = [token for token in tokens if not _RUN_PR_PATTERN.match(token.lower())]
    return ".".join(tokens).lower()


def _training_focus_post_run_names(post: dict[str, Any]) -> set[str]:
    candidates: set[str] = set()
    for key in ("header", "body", "link_url"):
        candidates.update(_extract_run_name_candidates_from_text(str(post.get(key) or "")))
    return candidates


def _training_focus_group_key(post: dict[str, Any]) -> str:
    thread_id = str(post.get("thread_id") or "").strip()
    if thread_id:
        return thread_id
    if _is_training_focus_note_kind(post.get("kind")):
        run_families = {family for name in _training_focus_post_run_names(post) if (family := _run_family_key(name))}
        if len(run_families) == 1:
            return f"training-focus-family:{next(iter(run_families))}"
        normalized_title = _normalize_focus_title_key(str(post.get("header") or ""))
        if normalized_title:
            return f"training-focus-note:{normalized_title}"
    post_id = str(post.get("post_id") or "").strip()
    if post_id:
        return post_id
    return f"standalone:{post.get('header', '')}:{post.get('timestamp', '')}"


def _group_training_focus_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    ordered_groups: list[dict[str, Any]] = []
    ordered_posts = sorted(posts, key=lambda post: str(post.get("timestamp") or ""), reverse=True)
    for post in ordered_posts:
        thread_id = _training_focus_group_key(post)
        group = grouped.get(thread_id)
        if group is None:
            group = {"thread_id": thread_id, "posts": []}
            grouped[thread_id] = group
            ordered_groups.append(group)
        group["posts"].append(post)
    return ordered_groups


def _matching_training_jobs(group: dict[str, Any], training_dashboard: dict) -> list[dict[str, Any]]:
    posts = list(group.get("posts") or [])
    thread_id = str(group.get("thread_id") or "").strip()
    run_names = {
        str(post.get("header") or "").strip() for post in posts if post.get("kind") == FeedPostKind.TRAINING_RUN
    }
    note_posts = [post for post in posts if _is_training_focus_note_kind(post.get("kind"))]
    for post in note_posts:
        run_names.update(_training_focus_post_run_names(post))
    run_families = {family for name in run_names if (family := _run_family_key(name))}
    note_text = " ".join(str(post.get(key) or "") for post in note_posts for key in ("header", "body", "link_url"))
    matching: list[dict[str, Any]] = []
    for job in list(training_dashboard.get("jobs") or []):
        job_thread_id = str(job.get("feed_thread_id") or job.get("thread_id") or "").strip()
        job_name = str(job.get("job_name") or "").strip()
        if thread_id and job_thread_id and job_thread_id == thread_id:
            matching.append(job)
            continue
        if job_name and job_name in run_names:
            matching.append(job)
            continue
        if run_families and job_name and _run_family_key(job_name) in run_families:
            matching.append(job)
            continue
        if job_name and note_text and job_name in note_text:
            matching.append(job)
    return matching


def _training_focus_experiment(group: dict[str, Any], training_dashboard: dict) -> Optional[dict[str, Any]]:
    posts = list(group.get("posts") or [])
    training_posts = [post for post in posts if post.get("kind") == FeedPostKind.TRAINING_RUN]
    narrative_posts = [post for post in posts if _is_training_focus_note_kind(post.get("kind"))]
    if not training_posts and not narrative_posts:
        return None
    primary_note = narrative_posts[0] if narrative_posts else None
    primary_run = training_posts[0] if training_posts else None
    matching_jobs = _matching_training_jobs(group, training_dashboard)
    run_names = [
        str(post.get("header") or "").strip() for post in training_posts if str(post.get("header") or "").strip()
    ]
    title = _strip_analysis_report_prefix(str(primary_note.get("header") or "")) if primary_note else ""
    if not title and primary_run:
        title = _title_from_summary_header(str(primary_run.get("summary_header") or "")) or str(
            primary_run.get("header") or ""
        )
    if not title:
        title = "Training experiment"

    body = str(primary_note.get("body") or "") if primary_note else ""
    goal_label = _infer_goal_label(title=title, body=body, run_names=run_names)
    range_label = _date_range_label([str(post.get("timestamp") or "") for post in posts])

    wall_clock_seconds = sum(
        int(job.get("duration_seconds") or 0) for job in matching_jobs if job.get("duration_seconds")
    )
    run_count = len(matching_jobs) if matching_jobs else len(training_posts)
    latest_step = max(
        (int(job.get("latest_step") or 0) for job in matching_jobs if job.get("latest_step") is not None), default=0
    )
    status_summary = _training_status_summary(
        [str(job.get("status") or "") for job in matching_jobs]
    ) or _training_status_summary([str(post.get("status") or "") for post in training_posts])

    if primary_note:
        why_it_ran = _first_matching_sentence(
            body,
            ["motivation was to", "hypothesis is that", "goal was to", "test whether"],
        )
        resource_rollup = _parse_metric_rollup(body)
        findings = _findings_sentence(body)
        verdict = _extract_named_field(body, "Verdict").upper()
        plain_english_result = findings
        executive_summary_sentence = (_split_sentences(body) or [""])[0]
        if resource_rollup["summary"]:
            verdict_prefix = verdict.title() if verdict else "Result"
            plain_english_result = f"{verdict_prefix}: {resource_rollup['summary']}"
        experiment = {
            "thread_id": str(group.get("thread_id") or ""),
            "title": title,
            "category_label": goal_label,
            "date_range_label": range_label,
            "executive_summary": _clean_training_focus_text(f"{goal_label} experiment. {executive_summary_sentence}")
            if executive_summary_sentence
            else "",
            "why_it_ran": why_it_ran,
            "what_changed": _extract_named_field(body, "Approach"),
            "what_it_involved": _extract_named_field(body, "Evaluation")
            or (f"{run_count} run{'s' if run_count != 1 else ''} over {range_label}." if run_count > 0 else ""),
            "findings": findings,
            "plain_english_result": plain_english_result or findings or (_split_sentences(body) or [""])[0],
            "verdict": verdict,
            "next_step": _extract_named_field(body, "Recommended next step"),
            "biggest_confound": _extract_named_field(body, "Critical caveat"),
            "status_summary": status_summary,
            "run_count": run_count,
            "latest_step": latest_step or None,
            "latest_step_label": _format_large_count(latest_step) if latest_step else "Untracked",
            "timing": _training_focus_timing(wall_clock_seconds),
            "resource_rollup": resource_rollup,
            "primary_link_url": str(primary_note.get("link_url") or ""),
            "primary_link_label": str(primary_note.get("link_label") or "Open note"),
        }
        return experiment

    fallback_summary = str(primary_run.get("summary_body") or "") if primary_run else ""
    fallback_findings = _split_sentences(fallback_summary)[0] if fallback_summary else ""
    if goal_label == "Training systems" or run_count <= 1:
        return None
    return {
        "thread_id": str(group.get("thread_id") or ""),
        "title": title,
        "category_label": goal_label,
        "date_range_label": range_label,
        "executive_summary": "",
        "why_it_ran": "",
        "what_changed": "",
        "what_it_involved": f"{run_count} run{'s' if run_count != 1 else ''} over {range_label}.",
        "findings": "",
        "plain_english_result": fallback_findings,
        "verdict": "",
        "next_step": "",
        "biggest_confound": "",
        "status_summary": status_summary,
        "run_count": run_count,
        "latest_step": latest_step or None,
        "latest_step_label": _format_large_count(latest_step) if latest_step else "Untracked",
        "timing": _training_focus_timing(wall_clock_seconds),
        "resource_rollup": _empty_metric_rollup(),
        "primary_link_url": str(primary_run.get("link_url") or ""),
        "primary_link_label": str(primary_run.get("link_label") or "Open run"),
    }


def build_training_focus_dashboard(summary_feed: dict, training_dashboard: dict) -> dict:
    groups_by_goal: dict[str, list[dict[str, Any]]] = {}
    grouped_posts = _group_training_focus_posts(list(summary_feed.get("posts") or []))
    experiments: list[dict[str, Any]] = []
    for group in grouped_posts:
        experiment = _training_focus_experiment(group, training_dashboard)
        if experiment is None:
            continue
        experiments.append(experiment)
        groups_by_goal.setdefault(experiment["category_label"], []).append(experiment)

    goal_groups = [
        {
            "goal_id": re.sub(r"[^a-z0-9]+", "-", goal.lower()).strip("-"),
            "goal_label": goal,
            "experiment_count": len(goal_experiments),
            "experiments": goal_experiments,
        }
        for goal, goal_experiments in sorted(groups_by_goal.items(), key=lambda item: item[0])
    ]
    overall_range_label = _date_range_label(
        [str(post.get("timestamp") or "") for post in list(summary_feed.get("posts") or [])]
    )
    return {
        "generated_at": str(training_dashboard.get("generated_at") or summary_feed.get("generated_at") or ""),
        "available": bool(experiments),
        "range_label": overall_range_label,
        "timing_note": _TRAINING_FOCUS_TIMING_NOTE,
        "goal_groups": goal_groups,
    }


def build_research_funnel_for_state_dir(state_dir: Path) -> dict:
    papers, llm_scores_by_gid, _ = _load_board_inputs_for_state_dir(state_dir)
    return build_research_funnel_snapshot(
        papers,
        llm_scores_by_gid=llm_scores_by_gid,
    ).model_dump()


def build_research_programs_for_state_dir(state_dir: Path) -> dict:
    papers, _, _ = _load_board_inputs_for_state_dir(state_dir)
    return build_research_programs_snapshot(papers).model_dump()


def _resolve_frontend_target(base: Path, file_name: str) -> Optional[Path]:
    raw_target = Path(file_name)
    if raw_target.is_absolute() or ".." in raw_target.parts:
        return None
    target = (base / raw_target).resolve()
    try:
        target.relative_to(base.resolve())
    except ValueError:
        return None
    return target


def _query_int(
    query_params: dict[str, list[str]],
    *,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    if key not in query_params or not query_params[key]:
        return default
    raw = query_params[key][0]
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


class TrainingBoardHTTPServer(ThreadingHTTPServer):
    state_dir: Path
    base_path: str


class TrainingBoardHandler(BaseHTTPRequestHandler):
    server: TrainingBoardHTTPServer

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        request_path = _strip_base_path(parsed.path, self.server.base_path)
        if request_path is None:
            self._write_json(404, {"error": "not found"})
            return
        query_params = urllib.parse.parse_qs(parsed.query)
        if request_path == "/":
            self._serve_file(FRONTEND_ROOT / "templates" / "index.html", "text/html; charset=utf-8")
            return

        if request_path == "/api/v1/task-ranking":
            limit = _query_int(query_params, key="limit", default=60, minimum=0, maximum=1000)
            top_n = _query_int(query_params, key="top_n", default=10, minimum=0, maximum=100)
            self._write_json(
                200,
                build_task_ranking_for_state_dir(self.server.state_dir, limit=limit, leaderboard_top_n=top_n),
            )
            return

        api_payload_builders: dict[str, Callable[[], dict]] = {
            "/api/v1/dashboard": lambda: build_dashboard_for_state_dir(self.server.state_dir),
            "/api/v1/board": lambda: build_board_payload_for_state_dir(self.server.state_dir),
            "/api/v1/summary-feed": lambda: build_summary_feed(self.server.state_dir),
            "/api/v1/pipeline": lambda: build_pipeline_snapshot_for_state_dir(self.server.state_dir),
            "/api/v1/pipeline-audit": build_pipeline_audit,
            "/api/v1/research-funnel": lambda: build_research_funnel_for_state_dir(self.server.state_dir),
            "/api/v1/research-programs": lambda: build_research_programs_for_state_dir(self.server.state_dir),
        }
        if request_path in api_payload_builders:
            self._write_json(200, api_payload_builders[request_path]())
            return

        if request_path.startswith("/static/"):
            file_name = request_path.removeprefix("/static/")
            target = _resolve_frontend_target(FRONTEND_ROOT / "static", file_name)
            if target is None or not target.is_file():
                self._write_json(404, {"error": "static asset not found"})
                return
            mime_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self._serve_file(target, mime_type)
            return

        self._write_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        request_path = _strip_base_path(parsed.path, self.server.base_path)
        if request_path == "/api/v1/recompute":
            self._write_json(200, build_board_payload_for_state_dir(self.server.state_dir))
            return
        self._write_json(404, {"error": "not found"})

    def _serve_file(self, path: Path, content_type: str) -> None:
        payload = path.read_bytes()
        if path == FRONTEND_ROOT / "templates" / "index.html":
            payload = payload.decode("utf-8").replace("__TRAINBOARD_BASE_PATH__", self.server.base_path).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _write_json(self, status_code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run trainingboard local dashboard server")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    parser.add_argument("--base-path", default="")
    args = parser.parse_args(argv)
    try:
        args.base_path = _normalize_base_path(args.base_path)
    except ValueError as exc:
        parser.error(str(exc))
    return args


def run_server(args: argparse.Namespace) -> None:
    host = args.host
    port = args.port
    state_dir = Path(args.state_dir).expanduser()
    base_path = _normalize_base_path(args.base_path)

    httpd = TrainingBoardHTTPServer((host, port), TrainingBoardHandler)
    httpd.state_dir = state_dir
    httpd.base_path = base_path

    print(f"trainingboard server listening on http://{host}:{port}{base_path or ''}")
    print(f"state dir: {state_dir}")
    print(f"cache: {dashboard_cache_path_for_state_dir(state_dir)}")
    httpd.serve_forever()


if __name__ == "__main__":
    run_server(parse_args(sys.argv[1:]))
