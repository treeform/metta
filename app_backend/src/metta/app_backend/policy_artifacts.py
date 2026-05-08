from __future__ import annotations

from urllib.parse import urlparse
from uuid import UUID

from fastapi import HTTPException

from metta.app_backend.job_runner.config import get_dispatch_config


def policy_s3_bucket() -> str:
    return get_dispatch_config().POLICY_S3_BUCKET or "observatory-private"


def policy_s3_key_from_path(s3_path: str, *, policy_version_id: UUID | None = None) -> str:
    expected_bucket = policy_s3_bucket()
    parsed = urlparse(s3_path)
    key = parsed.path.lstrip("/")
    subject = f"Policy version {policy_version_id}" if policy_version_id is not None else "Policy version"

    if parsed.scheme != "s3" or not parsed.netloc or not key:
        raise HTTPException(
            status_code=400,
            detail=f"{subject} s3_path must be an s3://{expected_bucket}/... URI",
        )
    if parsed.netloc != expected_bucket:
        raise HTTPException(
            status_code=400,
            detail=f"{subject} s3_path must use bucket {expected_bucket}, got {parsed.netloc}",
        )
    return key
