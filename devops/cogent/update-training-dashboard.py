#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "boto3",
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
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
import sky
import sky.jobs
from sky.server.common import get_server_url
from sky.skylet import constants as skylet_constants

sys.path.insert(0, str(Path(__file__).resolve().parent))
from credentials import load_credentials

DEFAULT_BUCKET = "observatory-private"
DEFAULT_PREFIX = "trainboard/training-dashboard"
DEFAULT_LOCAL_PATH = Path("~/.trainingboard/training-dashboard/latest.json").expanduser()
SKYPILOT_API_SERVER = "https://skypilot-api.softmax-research.net"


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


def _build_snapshot_jobs() -> list[dict[str, Any]]:
    jobs = sky.get(sky.jobs.queue(refresh=False, all_users=True))
    jobs_sorted = sorted(jobs, key=lambda job: _optional_int(job["submitted_at"]) or 0, reverse=False)
    return [
        {
            "job_id": int(job["job_id"]),
            "job_name": str(job["job_name"]),
            "status": _normalize_status(job["status"]),
            "submitted_at": _optional_int(job["submitted_at"]),
            "end_at": _optional_int(job["end_at"]),
            "duration_seconds": _optional_int(job["job_duration"]),
            "user": str(job["user_name"]),
            "resources": str(job["resources"]),
        }
        for job in jobs_sorted
    ]


def _build_snapshot() -> dict[str, Any]:
    return {
        "generated_at": _utc_now_iso(),
        "jobs": _build_snapshot_jobs(),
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
    snapshot = _build_snapshot()

    if args.local:
        _write_local(snapshot=snapshot, local_path=Path(args.local_path).expanduser(), archive=args.archive)
        return

    _write_s3(snapshot=snapshot, bucket=args.bucket, prefix=args.prefix, archive=args.archive)


if __name__ == "__main__":
    main()
