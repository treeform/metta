#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "boto3",
#     "wandb>=0.23.0",
#     "skypilot",
#     "pyjwt",
#     "cryptography",
# ]
# ///
"""Build and publish the trainboard training-runs snapshot."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import Any

import boto3
import sky
import sky.jobs
import wandb
from credentials import load_credentials
from sky.server.common import get_server_url
from sky.skylet import constants as skylet_constants

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINBOARD_SRC_ROOT = REPO_ROOT / "trainboard" / "src"
if str(TRAINBOARD_SRC_ROOT) not in sys.path:
    sys.path.append(str(TRAINBOARD_SRC_ROOT))

from metta.trainingboard import pipeline_metrics  # noqa: E402

DEFAULT_BUCKET = "observatory-private"
DEFAULT_PREFIX = "trainboard/training-dashboard"
DEFAULT_LOCAL_PATH = Path("~/.trainingboard/training-dashboard/latest.json").expanduser()
SKYPILOT_API_SERVER = "https://skypilot-api.softmax-research.net"
DEFAULT_WANDB_ENTITY = "metta-research"
DEFAULT_WANDB_PROJECT = "metta"
DEFAULT_WANDB_RECENT_RUN_LIMIT = 400
DEFAULT_PIPELINE_STATE_LIMIT = 30
_SANDBOX_HOST_PATTERN = re.compile(r"-sandbox-\d+$")
_INTERNAL_SNAPSHOT_KEYS = {"managed_job_name", "matched_managed_job_names", "wandb_run_id"}
JUNCTION_HELD_METRIC_KEYS = [
    "env_game/cogs/aligned.junction.held",
    "env_game/clips/aligned.junction.held",
    "env_collective/cogs/aligned.junction.held",
    "env_eval/cogs/aligned.junction.held",
    "env_eval/clips/aligned.junction.held",
    "env_game/cogs/aligned.junction.held.avg",
    "env_game/clips/aligned.junction.held.avg",
    "env_collective/cogs/aligned.junction.held.avg",
    "env_eval/cogs/aligned.junction.held.avg",
    "env_eval/clips/aligned.junction.held.avg",
]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Update trainboard training dashboard snapshot")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help=f"S3 bucket (default: {DEFAULT_BUCKET})")
    parser.add_argument(
        "--prefix",
        default=DEFAULT_PREFIX,
        help=f"S3 prefix for dashboard files (default: {DEFAULT_PREFIX})",
    )
    parser.add_argument(
        "--archive",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Also write dated history/<YYYY-MM-DD>.json copy (default: on)",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="Write snapshot to local filesystem instead of S3",
    )
    parser.add_argument(
        "--local-path",
        default=str(DEFAULT_LOCAL_PATH),
        help=f"Local snapshot path for --local mode (default: {DEFAULT_LOCAL_PATH})",
    )
    parser.add_argument(
        "--wandb-entity",
        default=os.environ.get("WANDB_ENTITY", DEFAULT_WANDB_ENTITY),
        help=f"W&B entity for run metadata (default: {DEFAULT_WANDB_ENTITY})",
    )
    parser.add_argument(
        "--wandb-project",
        default=os.environ.get("WANDB_PROJECT", DEFAULT_WANDB_PROJECT),
        help=f"W&B project for run metadata (default: {DEFAULT_WANDB_PROJECT})",
    )
    return parser.parse_args()


def _utc_now_iso() -> str:
    return datetime.now(tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_prefix(raw_prefix: str) -> str:
    return raw_prefix.strip().strip("/")


def _s3_key(prefix: str, file_name: str) -> str:
    normalized = _normalize_prefix(prefix)
    if normalized:
        return f"{normalized}/{file_name}"
    return file_name


def _date_part(iso_utc: str) -> str:
    return iso_utc.split("T", 1)[0]


def _ensure_skypilot_auth() -> None:
    sky_dir = Path("~/.sky").expanduser()
    sky_config = sky_dir / "config.yaml"

    token = os.environ.get("SKYPILOT_API_TOKEN", "")
    if token and not sky_config.is_file():
        sky_dir.mkdir(parents=True, exist_ok=True)
        sky_config.write_text(f"api_server:\n  endpoint: {SKYPILOT_API_SERVER}\n  service_account_token: {token}\n")

    if not sky_dir.is_dir():
        raise RuntimeError(
            "SkyPilot auth is not configured on this host. "
            f"Either set SKYPILOT_API_TOKEN or run "
            f"`uv run python devops/skypilot/login.py api login -e {SKYPILOT_API_SERVER}` once."
        )

    os.environ[skylet_constants.SKY_API_SERVER_URL_ENV_VAR] = SKYPILOT_API_SERVER
    get_server_url.cache_clear()
    server_url = get_server_url().rstrip("/")
    if server_url != SKYPILOT_API_SERVER:
        raise RuntimeError(
            f"SkyPilot is configured for the wrong API server ({server_url}). Expected {SKYPILOT_API_SERVER}."
        )


def _normalize_status(raw_status: Any) -> str:
    return str(raw_status).split(".")[-1]


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _optional_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _optional_epoch_seconds(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return int(dt.timestamp())


def _format_run_command(metadata: dict[str, Any]) -> str:
    code_path = str(metadata.get("codePath") or "").strip()
    program = str(metadata.get("program") or "").strip()
    entrypoint = code_path or program
    if code_path and not code_path.startswith(("/", "./")):
        entrypoint = f"./{code_path}"
    args = [str(arg) for arg in list(metadata.get("args") or [])]
    command_parts = [part for part in [entrypoint, *args] if part]
    if not command_parts:
        return ""
    return shlex.join(command_parts)


def _extract_junction_held_metric(summary: dict[str, Any]) -> tuple[str | None, float | None]:
    for metric_key in JUNCTION_HELD_METRIC_KEYS:
        metric_value = _optional_float(summary.get(metric_key))
        if metric_value is not None:
            return metric_key, metric_value

    fallback_keys = sorted(
        (key for key in summary if "aligned.junction.held" in key),
        key=lambda key: (".avg" in key, key),
    )
    for metric_key in fallback_keys:
        metric_value = _optional_float(summary.get(metric_key))
        if metric_value is not None:
            return metric_key, metric_value
    return None, None


def _extract_latest_step(summary: dict[str, Any]) -> int | None:
    for key in ("metric/agent_step", "_step", "global_step", "trainer/global_step", "trainer_step"):
        value = _optional_int(summary.get(key))
        if value is not None:
            return value
    return None


def _wandb_api(*, timeout: int = 20) -> Any:
    return wandb.Api(timeout=timeout)


def _wandb_project_accessible(*, entity: str, project: str) -> bool:
    try:
        runs = _wandb_api().runs(f"{entity}/{project}", order="-created_at", per_page=1)
        next(iter(runs), None)
    except Exception:
        return False
    return True


def _ensure_wandb_access(*, entity: str, project: str) -> None:
    if _wandb_project_accessible(entity=entity, project=project):
        return
    load_credentials(["WANDB_API_KEY"])
    if _wandb_project_accessible(entity=entity, project=project):
        return
    raise RuntimeError(f"W&B access is not configured for {entity}/{project}")


def _load_recent_wandb_runs(*, entity: str, project: str, limit: int = DEFAULT_WANDB_RECENT_RUN_LIMIT) -> list[Any]:
    runs = _wandb_api().runs(
        f"{entity}/{project}",
        order="-created_at",
        per_page=max(50, min(200, limit)),
        lazy=False,
    )
    return list(islice(runs, max(1, limit)))


def _sandbox_host(host: str) -> bool:
    normalized = host.strip().lower()
    return bool(normalized) and _SANDBOX_HOST_PATTERN.search(normalized) is not None


def _wandb_run_names(run: Any) -> set[str]:
    return {
        candidate
        for candidate in (
            str(getattr(run, "id", "")).strip(),
            str(getattr(run, "name", "")).strip(),
            str(getattr(run, "display_name", "")).strip(),
        )
        if candidate
    }


def _wandb_actor_name(*, run: Any, tags: list[str]) -> str:
    for tag in tags:
        if tag.startswith("user:"):
            return tag.split(":", 1)[1]
    user = getattr(run, "user", None)
    return str(getattr(user, "username", "") or getattr(user, "name", "") or "").strip()


def _wandb_status(state: Any) -> str:
    normalized = str(state).strip().lower()
    if normalized == "running":
        return "RUNNING"
    if normalized == "finished":
        return "SUCCEEDED"
    if normalized in {"failed", "crashed"}:
        return "FAILED"
    if normalized in {"cancelled", "killed"}:
        return "CANCELLED"
    return str(state).upper()


def _looks_like_training_run(*, metadata: dict[str, Any], summary: dict[str, Any]) -> bool:
    args = [str(arg) for arg in list(metadata.get("args") or [])]
    if any(arg == "train" or arg.endswith(".train") for arg in args):
        return True
    command = _format_run_command(metadata)
    if " train " in f" {command} ":
        return True
    metric_key, _ = _extract_junction_held_metric(summary)
    return metric_key is not None


def _wandb_job_record(*, run: Any, entity: str, project: str) -> dict[str, Any] | None:
    metadata = dict(getattr(run, "metadata", {}) or {})
    summary = dict(getattr(run, "summary", {}) or {})
    created_at = _optional_epoch_seconds(getattr(run, "created_at", None))
    if created_at is None:
        return None
    runtime_seconds = _optional_int(summary.get("_runtime"))
    metric_key, metric_value = _extract_junction_held_metric(summary)
    latest_step = _extract_latest_step(summary)
    tags = [str(tag) for tag in list(getattr(run, "tags", []) or [])]
    run_id = str(getattr(run, "id", "")).strip()
    job_name = str(getattr(run, "display_name", None) or getattr(run, "name", None) or run_id)
    end_at = None
    if str(getattr(run, "state", "")).lower() != "running" and runtime_seconds is not None:
        end_at = created_at + runtime_seconds
    return {
        "job_id": run_id,
        "job_name": job_name,
        "wandb_run_id": run_id,
        "status": _wandb_status(getattr(run, "state", "")),
        "submitted_at": created_at,
        "end_at": end_at,
        "duration_seconds": runtime_seconds,
        "user": _wandb_actor_name(run=run, tags=tags),
        "resources": "",
        "wandb_url": str(getattr(run, "url", "") or f"https://wandb.ai/{entity}/{project}/runs/{run_id}"),
        "run_command": _format_run_command(metadata),
        "junction_held_metric": metric_key,
        "junction_held_value": metric_value,
        "latest_step": latest_step,
        "host": str(metadata.get("host") or ""),
    }


def _build_wandb_snapshot_job_records(
    *,
    entity: str,
    project: str,
    managed_job_names: set[str],
) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for run in _load_recent_wandb_runs(entity=entity, project=project):
        metadata = dict(getattr(run, "metadata", {}) or {})
        summary = dict(getattr(run, "summary", {}) or {})
        host = str(metadata.get("host") or "")
        names = _wandb_run_names(run)
        matched_managed_job_names = sorted(names & managed_job_names)
        matches_managed_job = bool(matched_managed_job_names)
        if not matches_managed_job and not _sandbox_host(host):
            continue
        if not matches_managed_job and not _looks_like_training_run(metadata=metadata, summary=summary):
            continue
        job = _wandb_job_record(run=run, entity=entity, project=project)
        if job is not None:
            if matched_managed_job_names:
                job["matched_managed_job_names"] = matched_managed_job_names
            jobs.append(job)
    return jobs


def _snapshot_job_keys(job: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    if managed_job_name := str(job.get("managed_job_name") or "").strip():
        keys.add(f"managed:{managed_job_name}")
    for matched_name in list(job.get("matched_managed_job_names") or []):
        if normalized := str(matched_name).strip():
            keys.add(f"managed:{normalized}")
    if wandb_run_id := str(job.get("wandb_run_id") or "").strip():
        keys.add(f"wandb:{wandb_run_id}")
    elif job_id := str(job.get("job_id") or "").strip():
        keys.add(f"job:{job_id}")
    return keys


def _merge_snapshot_jobs(
    managed_jobs: list[dict[str, Any]],
    wandb_jobs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    key_to_index: dict[str, int] = {}
    for job in managed_jobs:
        merged.append(dict(job))
        index = len(merged) - 1
        for key in _snapshot_job_keys(job):
            key_to_index.setdefault(key, index)

    for job in wandb_jobs:
        keys = _snapshot_job_keys(job)
        existing_index = next((key_to_index[key] for key in keys if key in key_to_index), None)
        if existing_index is None:
            merged.append(dict(job))
            index = len(merged) - 1
            for key in keys:
                key_to_index.setdefault(key, index)
            continue

        existing_job = merged[existing_index]
        for field, value in job.items():
            if existing_job.get(field) in (None, "", []):
                existing_job[field] = value
        for key in keys:
            key_to_index.setdefault(key, existing_index)

    return [
        {key: value for key, value in job.items() if key not in _INTERNAL_SNAPSHOT_KEYS}
        for job in sorted(merged, key=lambda job: _optional_int(job.get("submitted_at")) or 0)
    ]


def _build_snapshot_job_records() -> list[dict[str, Any]]:
    jobs = sky.get(sky.jobs.queue(refresh=False, all_users=True))
    jobs_sorted = sorted(jobs, key=lambda job: _optional_int(job["submitted_at"]) or 0, reverse=False)
    return [
        {
            "job_id": int(job["job_id"]),
            "job_name": str(job["job_name"]),
            "managed_job_name": str(job["job_name"]),
            "status": _normalize_status(job["status"]),
            "submitted_at": _optional_int(job["submitted_at"]),
            "end_at": _optional_int(job["end_at"]),
            "duration_seconds": _optional_int(job["job_duration"]),
            "user": str(job["user_name"]),
            "resources": str(job["resources"]),
        }
        for job in jobs_sorted
    ]


def _build_snapshot_jobs(*, wandb_entity: str, wandb_project: str) -> list[dict[str, Any]]:
    managed_jobs = _build_snapshot_job_records()
    managed_job_names = {str(job["job_name"]).strip() for job in managed_jobs if str(job.get("job_name") or "").strip()}
    wandb_jobs = _build_wandb_snapshot_job_records(
        entity=wandb_entity,
        project=wandb_project,
        managed_job_names=managed_job_names,
    )
    return _merge_snapshot_jobs(managed_jobs, wandb_jobs)


def _build_pipeline_snapshot(*, wandb_entity: str, wandb_project: str) -> dict[str, Any]:
    samples = pipeline_metrics.fetch_wandb_state_samples(
        entity=wandb_entity,
        project=wandb_project,
        per_state_limit=DEFAULT_PIPELINE_STATE_LIMIT,
    )
    return pipeline_metrics.build_training_pipeline_snapshot_from_samples(samples).model_dump()


def _build_snapshot(*, wandb_entity: str, wandb_project: str) -> dict[str, Any]:
    return {
        "generated_at": _utc_now_iso(),
        "jobs": _build_snapshot_jobs(wandb_entity=wandb_entity, wandb_project=wandb_project),
        "pipeline": _build_pipeline_snapshot(wandb_entity=wandb_entity, wandb_project=wandb_project),
    }


def _serialize_snapshot(snapshot: dict[str, Any]) -> bytes:
    return (json.dumps(snapshot, indent=2) + "\n").encode("utf-8")


def _write_local(*, snapshot: dict[str, Any], local_path: Path, archive: bool) -> None:
    local_path.parent.mkdir(parents=True, exist_ok=True)
    payload_bytes = _serialize_snapshot(snapshot)
    local_path.write_bytes(payload_bytes)
    print(f"wrote {local_path}")
    if not archive:
        return
    archive_path = local_path.parent / "history" / f"{_date_part(snapshot['generated_at'])}.json"
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    archive_path.write_bytes(payload_bytes)
    print(f"wrote {archive_path}")


def _write_s3(*, snapshot: dict[str, Any], bucket: str, prefix: str, archive: bool) -> None:
    s3_client = boto3.client("s3")
    payload_bytes = _serialize_snapshot(snapshot)

    latest_key = _s3_key(prefix, "latest.json")
    s3_client.put_object(
        Bucket=bucket,
        Key=latest_key,
        Body=payload_bytes,
        ContentType="application/json",
    )
    print(f"wrote s3://{bucket}/{latest_key}")

    if not archive:
        return
    archive_key = _s3_key(prefix, f"history/{_date_part(snapshot['generated_at'])}.json")
    s3_client.put_object(
        Bucket=bucket,
        Key=archive_key,
        Body=payload_bytes,
        ContentType="application/json",
    )
    print(f"wrote s3://{bucket}/{archive_key}")


def main() -> None:
    args = _parse_args()
    load_credentials(["SKYPILOT_API_TOKEN"])
    _ensure_skypilot_auth()
    _ensure_wandb_access(entity=args.wandb_entity, project=args.wandb_project)
    snapshot = _build_snapshot(wandb_entity=args.wandb_entity, wandb_project=args.wandb_project)

    if args.local:
        _write_local(snapshot=snapshot, local_path=Path(args.local_path).expanduser(), archive=args.archive)
        return

    _write_s3(snapshot=snapshot, bucket=args.bucket, prefix=args.prefix, archive=args.archive)


if __name__ == "__main__":
    main()
