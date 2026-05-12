"""Shared utilities for job runner components (watcher, event processor)."""

from __future__ import annotations

import gzip
import logging
import threading
import time
from typing import cast
from uuid import UUID

import boto3
from botocore.client import BaseClient
from kubernetes import client

from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.job_runner.job_artifacts import JobArtifact
from metta.common.util.constants import SOFTMAX_S3_BUCKET
from mettagrid.bitworld import validate_bitworld_replay_bytes

logger = logging.getLogger(__name__)

SOFTMAX_PUBLIC_S3_REGIONAL_BASE_URL = f"https://{SOFTMAX_S3_BUCKET}.s3.us-east-1.amazonaws.com"
BITWORLD_AMONG_THEM_REPLAY_PREFIX = "bitworld/among_them/replays"
GZIP_MAGIC = b"\x1f\x8b"

_s3_client: BaseClient | None = None
_s3_client_lock = threading.Lock()


def get_s3_client() -> BaseClient:
    global _s3_client
    if _s3_client is None:
        with _s3_client_lock:
            if _s3_client is None:
                _s3_client = boto3.client("s3")
    return _s3_client


def _public_replay_destination(job_id: UUID, game_engine: str) -> tuple[str, str]:
    cfg = get_dispatch_config()
    if game_engine == "bitworld":
        dest_key = f"{BITWORLD_AMONG_THEM_REPLAY_PREFIX}/{job_id}.rep"
        dest_uri = f"{SOFTMAX_PUBLIC_S3_REGIONAL_BASE_URL}/{dest_key}"
    else:
        dest_key = f"replays/{job_id}.json.z"
        dest_uri = f"s3://{SOFTMAX_S3_BUCKET}/{dest_key}"

    if cfg.LOCAL_DEV and cfg.S3_PRESIGNED_ENDPOINT:
        return dest_key, f"{cfg.S3_PRESIGNED_ENDPOINT.rstrip('/')}/{SOFTMAX_S3_BUCKET}/{dest_key}"
    return dest_key, dest_uri


def _put_bitworld_replay(
    s3: BaseClient,
    *,
    source_bucket: str,
    source_key: str,
    dest_key: str,
) -> None:
    replay_body = s3.get_object(Bucket=source_bucket, Key=source_key)["Body"].read()
    if replay_body.startswith(GZIP_MAGIC):
        replay_body = gzip.decompress(replay_body)
    validate_bitworld_replay_bytes(replay_body)
    s3.put_object(
        Bucket=SOFTMAX_S3_BUCKET,
        Key=dest_key,
        Body=replay_body,
        ContentType="application/octet-stream",
    )


def copy_replay_to_public(job_id: UUID, *, game_engine: str = "mettagrid") -> str | None:
    cfg = get_dispatch_config()
    if not cfg.EVAL_S3_BUCKET:
        return None

    source_key = JobArtifact.REPLAY.key(job_id)
    s3 = get_s3_client()

    delays = [0.5, 1, 2]
    replay_exists = False
    for i, delay in enumerate(delays):
        try:
            s3.head_object(Bucket=cfg.EVAL_S3_BUCKET, Key=source_key)
            replay_exists = True
            break
        except s3.exceptions.ClientError:
            if i < len(delays) - 1:
                time.sleep(delay)

    if not replay_exists:
        logger.warning(f"Replay not found in EVAL bucket for job {job_id}, skipping copy")
        return None

    dest_key, dest_uri = _public_replay_destination(job_id, game_engine)

    try:
        if game_engine == "bitworld":
            _put_bitworld_replay(
                s3,
                source_bucket=cfg.EVAL_S3_BUCKET,
                source_key=source_key,
                dest_key=dest_key,
            )
        else:
            s3.copy_object(
                Bucket=SOFTMAX_S3_BUCKET,
                Key=dest_key,
                CopySource={"Bucket": cfg.EVAL_S3_BUCKET, "Key": source_key},
                MetadataDirective="COPY",
            )
        logger.info(f"Copied replay to {dest_uri} for job {job_id}")
        return dest_uri
    except Exception as e:
        logger.error(f"Failed to copy replay for job {job_id}: {e}")
        return None


def _pod_log_container_names(core_v1: client.CoreV1Api, pod_name: str) -> list[str]:
    cfg = get_dispatch_config()
    pod = cast(client.V1Pod, core_v1.read_namespaced_pod(name=pod_name, namespace=cfg.JOB_NAMESPACE))
    spec = cast(client.V1PodSpec, pod.spec)
    init_containers = spec.init_containers or []
    containers = spec.containers or []
    return [container.name for container in [*init_containers, *containers]]


def capture_pod_logs(core_v1: client.CoreV1Api, pod_name: str, job_id: UUID):
    cfg = get_dispatch_config()
    try:
        container_names = _pod_log_container_names(core_v1, pod_name)
    except Exception as e:
        logger.warning(f"Failed to read pod metadata for job {job_id} pod {pod_name}: {e}")
        return

    logs_by_container: list[str] = []
    for container_name in container_names:
        try:
            logs = core_v1.read_namespaced_pod_log(
                name=pod_name,
                namespace=cfg.JOB_NAMESPACE,
                container=container_name,
                tail_lines=10000,
            )
        except Exception as e:
            logger.warning(f"Failed to read logs for job {job_id} pod {pod_name} container {container_name}: {e}")
            continue
        if logs:
            logs_by_container.append(f"===== container: {container_name} =====\n{logs.rstrip()}")

    if not logs_by_container:
        return

    logs = "\n\n".join(logs_by_container) + "\n"
    try:
        get_s3_client().put_object(
            Bucket=cfg.EVAL_S3_BUCKET,
            Key=JobArtifact.LOGS.key(job_id),
            Body=logs.encode("utf-8"),
            ContentType="text/plain",
        )
        logger.info(f"Captured logs for job {job_id} ({len(logs)} bytes)")
    except Exception as e:
        logger.error(f"Failed to upload logs for job {job_id}: {e}")
