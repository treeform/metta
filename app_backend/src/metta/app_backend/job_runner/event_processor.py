"""
K8s Event Processor - processes stored k8s events from the database.

This decouples event storage (watcher) from event processing, enabling:
- Replay of events for debugging
- Parallel processing if needed
- Cleaner separation of concerns
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, cast
from uuid import UUID

from botocore.exceptions import ClientError
from kubernetes import client
from kubernetes.client.rest import ApiException  # type: ignore[attr-defined]
from kubernetes.config.kube_config import load_kube_config
from pydantic import AliasChoices, AliasPath, BaseModel, Field
from sqlalchemy import Engine, func
from sqlmodel import Session, create_engine, select

from metta.app_backend.config import settings
from metta.app_backend.ec2_pricing import get_instance_hourly_cost
from metta.app_backend.health_server import start_health_server, update_heartbeat
from metta.app_backend.job_runner.config import (
    LABEL_APP,
    LABEL_APP_VALUE,
    LABEL_JOB_ID,
    get_dispatch_config,
)
from metta.app_backend.job_runner.coworld_recording import finalize_successful_coworld_episode_job
from metta.app_backend.job_runner.episode_recording import finalize_successful_episode_job
from metta.app_backend.job_runner.job_artifacts import JobArtifact, job_policy_secrets_key
from metta.app_backend.job_runner.shared import (
    capture_pod_logs,
    copy_replay_to_public,
    get_s3_client,
)
from metta.app_backend.job_runner.tournament_cluster import get_tournament_clients, new_tournament_clients
from metta.app_backend.models.job_request import JobRequest, JobRequestUpdate, JobStatus, JobType
from metta.app_backend.models.k8s_events import K8sEvent
from metta.app_backend.otel.event_processor_metrics import get_event_processor_metrics
from metta.app_backend.otel.job_metrics import compute_job_cost, get_job_metrics
from metta.app_backend.queries.job_queries import get_job, list_jobs_by_status, update_job
from metta.common.otel.tracing import init_otel_tracing, trace
from metta.common.util.log_config import init_logging, suppress_noisy_logs
from mettagrid.runner.types import PureSingleEpisodeResult, RunnerError, RuntimeInfo

logger = logging.getLogger(__name__)

_EXCEPTION_LINE_RE = re.compile(r"(?:^|\s)(?:[\w.]+)?(?:Error|Exception)(?:Group)?(?::|\s|$)")

POLL_INTERVAL_SECONDS = 5
BATCH_SIZE = 500
RECONCILE_INTERVAL_SECONDS = 60
GAUGE_REFRESH_INTERVAL_SECONDS = 30
RECONCILE_GRACE_PERIOD_SECONDS = 600  # 10 min — catch jobs stuck in running/dispatched with no pod
WORKER_THREADS = 16
BACKGROUND_IO_THREADS = 8

_db_engine = None
_background_executor: ThreadPoolExecutor | None = None


class _ReplayCopyJobPayload(BaseModel):
    game_engine: str = Field(
        default="mettagrid",
        validation_alias=AliasChoices(AliasPath("env", "game_engine"), "game_engine"),
    )


class _CoworldReplayCopyJobPayload(BaseModel):
    game_name: str = Field(validation_alias=AliasPath("manifest", "game", "name"))

    @property
    def game_engine(self) -> str:
        if self.game_name == "among_them":
            return "bitworld"
        return "coworld"


def _get_background_executor() -> ThreadPoolExecutor:
    global _background_executor
    if _background_executor is None:
        _background_executor = ThreadPoolExecutor(max_workers=BACKGROUND_IO_THREADS, thread_name_prefix="bg-io")
    return _background_executor


def _fire_and_forget(fn: Callable, *args: Any) -> None:
    def _wrapped():
        try:
            fn(*args)
        except Exception as e:
            logger.error(f"Background I/O failed ({fn.__name__}): {e}", exc_info=True)

    _get_background_executor().submit(_wrapped)


def _get_db_engine():
    global _db_engine
    if _db_engine is None:
        if not settings.STATS_DB_URI:
            raise ValueError("STATS_DB_URI not set")
        uri = settings.STATS_DB_URI
        if uri.startswith("postgres://"):
            uri = uri.replace("postgres://", "postgresql+psycopg://", 1)
        elif uri.startswith("postgresql://"):
            uri = uri.replace("postgresql://", "postgresql+psycopg://", 1)
        _db_engine = create_engine(uri, pool_pre_ping=True)
    return _db_engine


@dataclass(frozen=True)
class _ThreadClients:
    core_v1: client.CoreV1Api
    batch_v1: client.BatchV1Api


_thread_local = threading.local()


def _get_thread_clients(cfg_dispatch) -> _ThreadClients:
    clients: _ThreadClients | None = getattr(_thread_local, "clients", None)
    if clients is None:
        if cfg_dispatch.LOCAL_DEV:
            if not cfg_dispatch.LOCAL_DEV_K8S_CONTEXT:
                raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
            load_kube_config(context=cfg_dispatch.LOCAL_DEV_K8S_CONTEXT)
            core_v1, batch_v1 = client.CoreV1Api(), client.BatchV1Api()
        else:
            core_v1, batch_v1 = new_tournament_clients()
        clients = _ThreadClients(core_v1=core_v1, batch_v1=batch_v1)
        _thread_local.clients = clients
    return clients


def _get_k8s_clients() -> tuple[client.CoreV1Api, client.BatchV1Api] | None:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
        return client.CoreV1Api(), client.BatchV1Api()
    return get_tournament_clients()


def _fetch_unprocessed_events(session: Session, limit: int = BATCH_SIZE) -> list[K8sEvent]:
    """Fetch unprocessed events ordered by event_time."""
    stmt = (
        select(K8sEvent)
        .where(K8sEvent.processed_at.is_(None))  # type: ignore[union-attr]
        .order_by(K8sEvent.event_time)  # type: ignore[arg-type]
        .limit(limit)
    )
    return list(session.exec(stmt).all())


def _get_unprocessed_backlog_stats() -> tuple[int, float]:
    """Return current unprocessed backlog size and oldest event age in seconds."""
    with Session(_get_db_engine(), expire_on_commit=False) as session:
        stmt = select(func.count(), func.min(K8sEvent.event_time)).where(K8sEvent.processed_at.is_(None))  # type: ignore[arg-type,union-attr]
        count, oldest_event_time = cast(tuple[int, datetime | None], session.exec(stmt).one())
    if oldest_event_time is None:
        return count, 0.0
    oldest_age_seconds = (datetime.now(UTC) - oldest_event_time.astimezone(UTC)).total_seconds()
    return count, max(oldest_age_seconds, 0.0)


def _update_backlog_metrics() -> None:
    backlog_count, backlog_oldest_age_seconds = _get_unprocessed_backlog_stats()
    event_metrics = get_event_processor_metrics()
    event_metrics.update_backlog(backlog_count, backlog_oldest_age_seconds)


def _refresh_backlog_metrics_best_effort() -> None:
    try:
        _update_backlog_metrics()
    except Exception as e:
        logger.warning(f"Failed to refresh backlog metrics: {e}")


def _mark_processed_batch(engine, event_ids: list[int]) -> None:
    if not event_ids:
        return
    now = datetime.now(UTC)
    metrics = get_job_metrics()
    with Session(engine) as session:
        for eid in event_ids:
            event = session.get(K8sEvent, eid)
            if event:
                event.processed_at = now
                session.add(event)
                metrics.record_event_processing_lag(event.created_at, now, job_type=JobType.episode.value)
        session.commit()


@dataclass(frozen=True, slots=True)
class EventCtx:
    """Parsed context from a raw K8s pod event. Built once, threaded to all handlers."""

    event_type: str
    phase: str | None
    job_id: UUID
    pod_name: str
    job_name: str | None
    container_running: bool
    container_failed: bool

    @staticmethod
    def parse(event_data: dict) -> EventCtx | None:
        """Parse raw event dict. Returns None if not a tracked pod."""
        pod_data = event_data.get("object", {})
        metadata = pod_data.get("metadata", {})
        labels = metadata.get("labels", {})
        pod_name = metadata.get("name", "unknown")

        job_id_str = labels.get(LABEL_JOB_ID)
        if not job_id_str:
            return None

        try:
            job_id = UUID(job_id_str)
        except ValueError:
            logger.warning(f"Invalid job_id label '{job_id_str}' for pod {pod_name}")
            return None

        status = pod_data.get("status", {})
        phase = status.get("phase")

        owner_refs = metadata.get("ownerReferences", [])
        job_name = next((ref["name"] for ref in owner_refs if ref.get("kind") == "Job"), None)

        container_statuses = status.get("containerStatuses", [])
        container_running = any(cs.get("state", {}).get("running") for cs in container_statuses)
        container_failed = _event_has_failed_container(status)

        return EventCtx(
            event_type=event_data.get("type", ""),
            phase=phase,
            job_id=job_id,
            pod_name=pod_name,
            job_name=job_name,
            container_running=container_running,
            container_failed=container_failed,
        )


def _event_has_failed_container(status: dict) -> bool:
    for cs in status.get("containerStatuses", []):
        terminated = cs.get("state", {}).get("terminated")
        if terminated and terminated.get("exitCode", 0) != 0:
            return True
    return False


def _pod_failed_container_error(pod: client.V1Pod) -> str | None:
    if not pod.status or not pod.status.container_statuses:
        return None
    for cs in pod.status.container_statuses:
        if not cs.state or not cs.state.terminated:
            continue
        terminated = cs.state.terminated
        if terminated.exit_code == 0:
            continue
        reason = terminated.reason or "terminated"
        return f"Container {cs.name} {reason} with exit code {terminated.exit_code}"
    return None


def _pod_job_name(pod: client.V1Pod) -> str | None:
    if not pod.metadata or not pod.metadata.owner_references:
        return None
    return next((ref.name for ref in pod.metadata.owner_references if ref.kind == "Job"), None)


def _read_results_from_s3(job_id: UUID, bucket: str, key: str) -> tuple[PureSingleEpisodeResult | None, str | None]:
    s3 = get_s3_client()
    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        data = json.loads(response["Body"].read().decode("utf-8"))
        return PureSingleEpisodeResult.model_validate(data), None
    except s3.exceptions.NoSuchKey:
        msg = f"NoSuchKey s3://{bucket}/{key}"
        logger.warning(f"No results found in S3 for job {job_id}: {msg}")
        return None, msg
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
        logger.error(f"Failed to read results from S3 for job {job_id}: {msg}")
        return None, msg


def _read_results_with_retry(job_id: UUID, bucket: str, key: str) -> tuple[PureSingleEpisodeResult | None, str | None]:
    delays = [0.5, 1, 2]
    last_error: str | None = None
    for i, delay in enumerate(delays):
        results, err = _read_results_from_s3(job_id, bucket, key)
        if results is not None:
            return results, None
        last_error = err
        if i < len(delays) - 1:
            time.sleep(delay)
    return None, last_error


def _read_json_results_from_s3(job_id: UUID, bucket: str, key: str) -> tuple[dict[str, Any] | None, str | None]:
    s3 = get_s3_client()
    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(response["Body"].read().decode("utf-8")), None
    except s3.exceptions.NoSuchKey:
        msg = f"NoSuchKey s3://{bucket}/{key}"
        logger.warning(f"No results found in S3 for job {job_id}: {msg}")
        return None, msg
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
        logger.error(f"Failed to read json results from S3 for job {job_id}: {msg}")
        return None, msg


def _read_json_results_with_retry(job_id: UUID, bucket: str, key: str) -> tuple[dict[str, Any] | None, str | None]:
    delays = [0.5, 1, 2]
    last_error: str | None = None
    for i, delay in enumerate(delays):
        results, err = _read_json_results_from_s3(job_id, bucket, key)
        if results is not None:
            return results, None
        last_error = err
        if i < len(delays) - 1:
            time.sleep(delay)
    return None, last_error


def _delete_k8s_job(batch_v1: client.BatchV1Api, job_name: str):
    try:
        cfg = get_dispatch_config()
        batch_v1.delete_namespaced_job(name=job_name, namespace=cfg.JOB_NAMESPACE, propagation_policy="Background")
    except ApiException as e:
        if e.status == 404:
            logger.debug(f"K8s job {job_name} already deleted")
        else:
            logger.error(f"Failed to delete k8s job {job_name}: {e}")
    except Exception as e:
        logger.error(f"Failed to delete k8s job {job_name}: {e}")


def _get_job_failure_reason(batch_v1: client.BatchV1Api, job_name: str) -> str | None:
    """Get failure reason from the parent Job's conditions (e.g., DeadlineExceeded, BackoffLimitExceeded)."""
    if not job_name:
        return None
    try:
        cfg = get_dispatch_config()
        job = batch_v1.read_namespaced_job(name=job_name, namespace=cfg.JOB_NAMESPACE)
        if job.status and job.status.conditions:  # type: ignore[union-attr]
            for cond in job.status.conditions:  # type: ignore[union-attr]
                if cond.type == "Failed" and cond.reason:
                    return cond.reason
    except Exception:
        pass
    return None


def _get_pod_error_from_event(event_data: dict, batch_v1: client.BatchV1Api, job_name: str | None = None) -> str:
    """Extract error info from stored event data and K8s Job status."""
    pod_data = event_data.get("object", {})
    status = pod_data.get("status", {})

    if status.get("reason"):
        return status["reason"]

    for status_key in ("initContainerStatuses", "containerStatuses"):
        for container_status in status.get(status_key, []):
            terminated = container_status.get("state", {}).get("terminated")
            if terminated:
                message = (terminated.get("message") or "").strip()
                reason = (terminated.get("reason") or "").strip()
                return message or reason or "container terminated"

    if job_name:
        job_error = _get_job_failure_reason(batch_v1, job_name)
        if job_error:
            return job_error

    return status.get("message") or "Pod failed"


def _extract_context(
    lines: list[str],
    start_idx: int,
    end_idx: int,
    *,
    drop_blank: bool = True,
) -> str | None:
    context_lines = lines[start_idx:end_idx]
    if drop_blank:
        context_lines = [line for line in context_lines if line.strip()]
    if not context_lines:
        return None
    result = "\n".join(context_lines)
    if len(result) <= 500:
        return result
    return result[:500] + "..."


def _scan_backwards_for_markers(
    lines: list[str],
    markers: tuple[str, ...],
    *,
    max_scan_lines: int = 100,
) -> int:
    stop_idx = max(0, len(lines) - max_scan_lines)
    normalized_markers = tuple(marker.lower() for marker in markers)
    for i in range(len(lines) - 1, stop_idx, -1):
        line = lines[i].lower()
        if any(marker in line for marker in normalized_markers):
            return i
    return -1


def _extract_python_traceback(lines: list[str]) -> str | None:
    """Extract final exception context from a Python traceback block."""
    traceback_start = -1
    for i in range(len(lines) - 1, -1, -1):
        if "Traceback (most recent call last):" in lines[i]:
            traceback_start = i
            break

    if traceback_start == -1:
        return None

    exception_line = -1
    for i in range(len(lines) - 1, traceback_start, -1):
        line = lines[i].strip()
        if _EXCEPTION_LINE_RE.search(line):
            exception_line = i
            break

    if exception_line == -1:
        # No clear exception found, return traceback header with some context
        end_idx = min(traceback_start + 10, len(lines))
        return "\n".join(lines[traceback_start:end_idx])

    # Extract exception with context (2 lines before, exception line, 2 lines after)
    start_idx = max(traceback_start, exception_line - 2)
    end_idx = min(exception_line + 3, len(lines))
    context_lines = [line for line in lines[start_idx:end_idx] if line.strip()]

    result = "\n".join(context_lines)
    if len(result) > 500:
        result = result[:500] + "..."

    return result


def _extract_policy_server_error(lines: list[str]) -> str | None:
    """Extract policy-server-related error context from recent log lines."""
    policy_error_markers = (
        "Policy server failed",
        "Policy server returned",
        "Policy server request failed",
        "Policy server exited",
        "PolicyStepError",
        "failed to connect",
        "connection refused",
        "ConnectionClosedError",
        "ConnectionClosedOK",
        "received 1011",
        "sent 1011",
        "grpc",
    )
    marker_idx = _scan_backwards_for_markers(lines, policy_error_markers)
    if marker_idx == -1:
        return None

    start_idx = max(0, marker_idx - 2)
    end_idx = min(marker_idx + 5, len(lines))
    return _extract_context(lines, start_idx, end_idx)


def _extract_generic_error(lines: list[str]) -> str | None:
    """Extract generic error-like context from recent log lines."""
    error_patterns = (
        "error",
        "critical",
        "failed",
        "fatal",
        "exception:",
        "abort",
        "crash",
    )
    marker_idx = _scan_backwards_for_markers(lines, error_patterns)
    if marker_idx == -1:
        return None

    start_idx = max(0, marker_idx - 1)
    end_idx = min(marker_idx + 3, len(lines))
    return _extract_context(lines, start_idx, end_idx)


_LOG_TAIL_BYTES = 256 * 1024  # 256 KiB — enough for ~200 lines of typical log output


def _extract_error_from_logs(job_id: UUID, max_lines: int = 200) -> str | None:
    """Extract meaningful error message from pod logs stored in S3.

    Only fetches the tail of the log file (last 256 KiB via S3 range read) to
    avoid loading multi-MB logs into memory across many concurrent threads.

    Args:
        job_id: The job ID to extract logs for
        max_lines: Maximum number of lines from end of log to scan (default: 200)

    Returns:
        Extracted error message or None if extraction failed
    """
    cfg = get_dispatch_config()
    s3 = get_s3_client()
    key = JobArtifact.LOGS.key(job_id)

    # Single request using an HTTP suffix range (bytes=-N) to fetch only the
    # tail. S3 returns the last N bytes (or the whole object if smaller). This
    # avoids a separate HEAD, eliminating the race where the file is rewritten
    # between HEAD and GET.
    try:
        response = s3.get_object(Bucket=cfg.EVAL_S3_BUCKET, Key=key, Range=f"bytes=-{_LOG_TAIL_BYTES}")
        content_range = response.get("ContentRange", "")
        logs = response["Body"].read().decode("utf-8", errors="replace")
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            logger.debug(f"No logs found in S3 for job {job_id}")
            return None
        logger.warning(f"Failed to read logs from S3 for job {job_id}: {e}")
        return None
    except Exception as e:
        logger.warning(f"Failed to read logs from S3 for job {job_id}: {e}")
        return None

    if not logs:
        return None

    lines = logs.split("\n")
    # If we got a partial range (Content-Range starts after byte 0) the first
    # line is likely truncated mid-text — drop it.
    is_partial = content_range and not content_range.startswith("bytes 0-")
    if is_partial and len(lines) > 1:
        lines = lines[1:]
    tail_lines = lines[-max_lines:] if len(lines) > max_lines else lines

    # Try multiple extraction strategies in order of specificity
    error = _extract_python_traceback(tail_lines)
    if error:
        logger.debug(f"Extracted Python traceback error for job {job_id}")
        return error

    error = _extract_policy_server_error(tail_lines)
    if error:
        logger.debug(f"Extracted policy server error for job {job_id}")
        return error

    error = _extract_generic_error(tail_lines)
    if error:
        logger.debug(f"Extracted generic error for job {job_id}")
        return error

    return None


def _extract_error_from_logs_with_retry(job_id: UUID) -> str | None:
    """Extract error from logs with retry logic.

    Logs may not be immediately available in S3 after capture_pod_logs() completes
    due to S3 eventual consistency. Retry with exponential backoff similar to
    _read_results_with_retry().
    """
    delays = [0.2, 0.5, 1]  # Logs just uploaded by capture_pod_logs in same thread

    for i, delay in enumerate(delays):
        error = _extract_error_from_logs(job_id)
        if error:
            return error
        if i < len(delays) - 1:
            time.sleep(delay)

    return None


def _classify_error(error: str) -> str:
    """Classify error when the runner didn't write structured error_info.

    This only handles infrastructure-level failures where the runner was killed
    externally (OOM, timeout) and couldn't report its own error.
    """
    error_lower = error.lower()
    if "timeout" in error_lower or "deadline" in error_lower:
        return "timeout"
    if "oom" in error_lower or "out of memory" in error_lower or "oomkilled" in error_lower:
        return "oom"
    return "unknown"


def _get_runner_images_from_event(event_data: dict) -> tuple[str | None, str | None]:
    """Extract runner image reference and immutable image ID from stored event data."""
    pod_data = event_data.get("object", {})
    status = pod_data.get("status", {})
    container_statuses = status.get("containerStatuses", [])
    if not container_statuses:
        return None, None
    container_status = container_statuses[0]
    return container_status.get("image"), container_status.get("imageID")


def _get_node_pricing_info(event_data: dict, core_v1: client.CoreV1Api) -> dict[str, str]:
    """Extract instance_type and capacity_type from the node the pod ran on.

    Labels are pre-populated by the watcher at event store time (while the node is still
    alive). Falls back to a live k8s lookup for events stored before this change.
    """
    labels: dict[str, str] = event_data.get("node_labels") or {}
    if not labels:
        pod_data = event_data.get("object", {})
        node_name = pod_data.get("spec", {}).get("nodeName")
        if not node_name:
            return {}
        try:
            node = cast(client.V1Node, core_v1.read_node(node_name))
        except ApiException:
            return {}
        labels = (node.metadata.labels or {}) if node.metadata else {}
    result: dict[str, str] = {}
    instance_type = (labels or {}).get("node.kubernetes.io/instance-type")
    if instance_type:
        result["instance_type"] = instance_type
    capacity_type = (labels or {}).get("karpenter.sh/capacity-type")
    if capacity_type:
        result["capacity_type"] = capacity_type
    return result


def _read_runtime_info(job_id: UUID) -> RuntimeInfo:
    """Read runtime info from S3."""
    cfg = get_dispatch_config()
    s3 = get_s3_client()
    try:
        response = s3.get_object(Bucket=cfg.EVAL_S3_BUCKET, Key=JobArtifact.RUNTIME_INFO.key(job_id))
        return RuntimeInfo.model_validate_json(response["Body"].read())
    except Exception:
        return RuntimeInfo()


def _read_runner_error(job_id: UUID) -> RunnerError | None:
    """Read structured error_info.json written by the runner on failure.

    Returns None only when the artifact is missing (runner was killed before
    it could write). Other failures are raised to avoid silent misclassification.
    """
    cfg = get_dispatch_config()
    s3 = get_s3_client()
    try:
        response = s3.get_object(Bucket=cfg.EVAL_S3_BUCKET, Key=JobArtifact.ERROR_INFO.key(job_id))
        return RunnerError.model_validate_json(response["Body"].read())
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            return None
        raise


def _get_pod_finished_at(event_data: dict) -> datetime | None:
    """Extract container finishedAt from k8s event, the actual pod termination time."""
    pod_data = event_data.get("object", {})
    for cs in pod_data.get("status", {}).get("containerStatuses", []):
        finished = cs.get("state", {}).get("terminated", {}).get("finishedAt")
        if finished:
            if isinstance(finished, str):
                return datetime.fromisoformat(finished.replace("Z", "+00:00"))
            if isinstance(finished, datetime):
                return finished.replace(tzinfo=UTC) if finished.tzinfo is None else finished
    return None


def _build_result_metadata(
    event_data: dict,
    core_v1: client.CoreV1Api,
    job_id: UUID,
    *,
    dispatched_at: datetime | None = None,
    running_at: datetime | None = None,
) -> dict[str, Any]:
    """Build metadata persisted on job results for both success and failure paths.

    Cost is computed from dispatched_at (or running_at) to the pod's actual
    termination time (finishedAt), falling back to now if unavailable.
    """
    result_data: dict[str, Any] = {}
    runner_image, runner_image_id = _get_runner_images_from_event(event_data)
    if runner_image:
        result_data["runner_image"] = runner_image
    if runner_image_id:
        result_data["runner_image_id"] = runner_image_id
    pricing_info = _get_node_pricing_info(event_data, core_v1)
    result_data.update(pricing_info)
    result_data.update(_read_runtime_info(job_id).model_dump(exclude_none=True))
    instance_type = pricing_info.get("instance_type")
    capacity_type = pricing_info.get("capacity_type")
    cost_start = dispatched_at or running_at
    cost_end = _get_pod_finished_at(event_data) or datetime.now(UTC)
    if cost_start and instance_type:
        cost_per_pod_hour = get_instance_hourly_cost(
            instance_type, capacity_type, region=get_dispatch_config().EVAL_CLUSTER_REGION
        )
        cost = compute_job_cost(cost_start, cost_end, cost_per_pod_hour)
        if cost is not None:
            result_data["cost_usd"] = round(cost, 6)
        elif cost_per_pod_hour <= 0:
            logger.warning(f"No pricing data for job {job_id} instance_type={instance_type}")
    return result_data


def _update_job_status(
    job_id: UUID,
    status: JobStatus,
    error: str | None = None,
    error_type: str | None = None,
    worker: str | None = None,
    result: dict[str, Any] | None = None,
):
    engine = _get_db_engine()
    now = datetime.now(UTC)
    running_at = now if status == JobStatus.running else None
    completed_at = now if status in (JobStatus.completed, JobStatus.failed) else None
    update_job(
        engine,
        job_id,
        JobRequestUpdate(
            status=status,
            error=error,
            error_type=error_type,
            worker=worker,
            result=result,
            running_at=running_at,
            completed_at=completed_at,
        ),
    )


def _fetch_job_if_actionable(ctx: EventCtx) -> JobRequest | None:
    job_request = get_job(_get_db_engine(), ctx.job_id)
    if job_request is None:
        logger.warning(f"Job {ctx.job_id} not found in DB, skipping (pod {ctx.pod_name})")
        return None
    if job_request.status in (JobStatus.completed, JobStatus.failed):
        logger.info(f"Job {ctx.job_id} already {job_request.status.value}, skipping (pod {ctx.pod_name})")
        return None
    return job_request


def _cleanup_policy_secrets_bundle(job_id: UUID) -> None:
    """Delete the per-job secrets bundle from S3 after job terminates.

    Best-effort: a lifecycle rule on the bucket provides a fallback if this fails.
    """
    cfg = get_dispatch_config()
    if not cfg.POLICY_SECRETS_BUCKET:
        return
    try:
        s3 = get_s3_client()
        s3.delete_object(Bucket=cfg.POLICY_SECRETS_BUCKET, Key=job_policy_secrets_key(job_id))
        logger.info("Deleted policy secrets bundle for job %s", job_id)
    except Exception:
        logger.warning("Failed to delete policy secrets bundle for job %s", job_id, exc_info=True)


@trace("tournament.event_processor.handle_succeeded")
def _handle_pod_succeeded(
    core_v1: client.CoreV1Api,
    batch_v1: client.BatchV1Api,
    ctx: EventCtx,
    event_data: dict,
):
    job_request = _fetch_job_if_actionable(ctx)
    if job_request is None:
        return

    cfg = get_dispatch_config()
    if job_request.job_type == JobType.coworld_episode:
        results, read_error = _read_json_results_with_retry(
            ctx.job_id, cfg.EVAL_S3_BUCKET, JobArtifact.RESULTS.key(ctx.job_id)
        )
        if not results:
            detail = f" (last error: {read_error})" if read_error else ""
            error_type = "result_missing" if not read_error or "NoSuchKey" in read_error else "result_error"
            _update_job_status(
                ctx.job_id,
                JobStatus.failed,
                error=f"Pod exited with code 0 but results not found in S3{detail}",
                error_type=error_type,
            )
            _fire_and_forget(capture_pod_logs, core_v1, ctx.pod_name, ctx.job_id)
            if ctx.job_name:
                _delete_k8s_job(batch_v1, ctx.job_name)
            _cleanup_policy_secrets_bundle(ctx.job_id)
            return
        result_data: dict[str, Any] | None = None
        try:
            result_data = _build_result_metadata(
                event_data,
                core_v1,
                ctx.job_id,
                dispatched_at=job_request.dispatched_at,
                running_at=job_request.running_at,
            )
            copy_payload = _CoworldReplayCopyJobPayload.model_validate(job_request.job)
            replay_uri = copy_replay_to_public(ctx.job_id, game_engine=copy_payload.game_engine)
            finalize_successful_coworld_episode_job(
                ctx.job_id,
                results,
                engine=_get_db_engine(),
                result_data=result_data,
                replay_uri=replay_uri,
            )
            logger.info(f"Coworld job {ctx.job_id} completed (pod {ctx.pod_name})")
        except Exception as e:
            logger.error(f"Failed to record coworld episode for job {ctx.job_id}: {e}", exc_info=True)
            _update_job_status(
                ctx.job_id,
                JobStatus.failed,
                error=f"Coworld episode recording failed: {e}",
                error_type="result_error",
                result=result_data or None,
            )
        _fire_and_forget(capture_pod_logs, core_v1, ctx.pod_name, ctx.job_id)
        if ctx.job_name:
            _delete_k8s_job(batch_v1, ctx.job_name)
        _cleanup_policy_secrets_bundle(ctx.job_id)
        return

    results, read_error = _read_results_with_retry(ctx.job_id, cfg.EVAL_S3_BUCKET, JobArtifact.RESULTS.key(ctx.job_id))
    if not results:
        detail = f" (last error: {read_error})" if read_error else ""
        error_type = "result_missing" if not read_error or "NoSuchKey" in read_error else "result_error"
        _update_job_status(
            ctx.job_id,
            JobStatus.failed,
            error=f"Pod exited with code 0 but results not found in S3{detail}",
            error_type=error_type,
        )
        logger.warning(f"Job {ctx.job_id} completed (pod {ctx.pod_name}), no results in S3{detail}")
        _fire_and_forget(capture_pod_logs, core_v1, ctx.pod_name, ctx.job_id)
        if ctx.job_name:
            _delete_k8s_job(batch_v1, ctx.job_name)
        _cleanup_policy_secrets_bundle(ctx.job_id)
        return

    result_data: dict[str, Any] | None = None
    try:
        result_data = _build_result_metadata(
            event_data,
            core_v1,
            ctx.job_id,
            dispatched_at=job_request.dispatched_at,
            running_at=job_request.running_at,
        )
        game_engine = _ReplayCopyJobPayload.model_validate(job_request.job).game_engine
        replay_uri = copy_replay_to_public(ctx.job_id, game_engine=game_engine)
        finalize_successful_episode_job(
            ctx.job_id,
            results,
            engine=_get_db_engine(),
            result_data=result_data,
            replay_uri=replay_uri,
        )
        logger.info(f"Job {ctx.job_id} completed (pod {ctx.pod_name})")
    except Exception as e:
        logger.error(f"Failed to record episode for job {ctx.job_id}: {e}", exc_info=True)
        _update_job_status(
            ctx.job_id,
            JobStatus.failed,
            error=f"Episode recording failed: {e}",
            error_type="result_error",
            result=result_data or None,
        )
        logger.info(f"Job {ctx.job_id} failed (pod {ctx.pod_name}), episode recording failed")

    _fire_and_forget(capture_pod_logs, core_v1, ctx.pod_name, ctx.job_id)
    if ctx.job_name:
        _delete_k8s_job(batch_v1, ctx.job_name)
    _cleanup_policy_secrets_bundle(ctx.job_id)


@trace("tournament.event_processor.handle_failed")
def _handle_pod_failed(
    core_v1: client.CoreV1Api,
    batch_v1: client.BatchV1Api,
    ctx: EventCtx,
    event_data: dict,
):
    job_request = _fetch_job_if_actionable(ctx)
    if job_request is None:
        return

    capture_pod_logs(core_v1, ctx.pod_name, ctx.job_id)

    runner_error = _read_runner_error(ctx.job_id)
    if runner_error:
        error = runner_error.message
        error_type = runner_error.error_type
        error_source = "runner"
    else:
        k8s_error = _get_pod_error_from_event(event_data, batch_v1, job_name=ctx.job_name)
        log_error = _extract_error_from_logs_with_retry(ctx.job_id)
        error_type = _classify_error(k8s_error)
        error = log_error if log_error else k8s_error
        error_source = "logs" if log_error else "k8s"

    fail_result = _build_result_metadata(
        event_data,
        core_v1,
        ctx.job_id,
        dispatched_at=job_request.dispatched_at,
        running_at=job_request.running_at,
    )

    # Attach per-policy failure attribution when the runner identified the culprit.
    if runner_error and runner_error.failed_policy_index is not None:
        if fail_result is None:
            fail_result = {}
        fail_result["failed_policy_index"] = runner_error.failed_policy_index
        if runner_error.failed_policy_uri:
            fail_result["failed_policy_uri"] = runner_error.failed_policy_uri
        if runner_error.failed_policy_name:
            fail_result["failed_policy_name"] = runner_error.failed_policy_name

    _update_job_status(
        ctx.job_id,
        JobStatus.failed,
        error=error,
        error_type=error_type,
        result=fail_result or None,
    )

    failed_policy_label = ""
    if runner_error and runner_error.failed_policy_name:
        failed_policy_label = f", failed_policy={runner_error.failed_policy_name}"
    elif runner_error and runner_error.failed_policy_index is not None:
        failed_policy_label = f", failed_policy_index={runner_error.failed_policy_index}"
    logger.info(
        f"Job {ctx.job_id} failed (pod {ctx.pod_name}, error_source={error_source}{failed_policy_label}): {error}"
    )

    if ctx.job_name:
        _delete_k8s_job(batch_v1, ctx.job_name)
    _cleanup_policy_secrets_bundle(ctx.job_id)


def _handle_pod_running(
    core_v1: client.CoreV1Api,
    batch_v1: client.BatchV1Api,
    ctx: EventCtx,
    event_data: dict,
):
    if ctx.container_running:
        _update_job_status(ctx.job_id, JobStatus.running, worker=ctx.pod_name)
        logger.debug(f"Job {ctx.job_id} running (pod {ctx.pod_name})")


def _handle_pod_deleted(
    core_v1: client.CoreV1Api,
    batch_v1: client.BatchV1Api,
    ctx: EventCtx,
    event_data: dict,
):
    if ctx.phase not in ("Succeeded", "Failed"):
        runner_error = _read_runner_error(ctx.job_id)
        if runner_error:
            error = runner_error.message
            error_type = runner_error.error_type
        else:
            error = "Pod deleted unexpectedly"
            error_type = "pod_deleted"
        _update_job_status(ctx.job_id, JobStatus.failed, error=error, error_type=error_type)
        logger.warning(f"Job {ctx.job_id} failed: pod {ctx.pod_name} deleted unexpectedly (phase={ctx.phase}): {error}")
        _cleanup_policy_secrets_bundle(ctx.job_id)


_PHASE_HANDLERS: dict[str, Callable[..., None]] = {
    "Succeeded": _handle_pod_succeeded,
    "Failed": _handle_pod_failed,
    "Running": _handle_pod_running,
}

_PHASE_PRIORITY: dict[str, int] = {
    "Succeeded": 4,
    "Failed": 3,
    "Running": 1,
}


def _event_priority(ctx: EventCtx) -> int:
    """Priority for dedup: higher = more terminal, more useful to process."""
    if ctx.event_type in ("ADDED", "MODIFIED"):
        if ctx.container_failed:
            return _PHASE_PRIORITY["Failed"]
        return _PHASE_PRIORITY.get(ctx.phase or "", 0)
    if ctx.event_type == "DELETED" and ctx.phase not in ("Succeeded", "Failed"):
        return 2
    return 0


@trace("tournament.event_processor.process_event")
def _process_event(
    core_v1: client.CoreV1Api,
    batch_v1: client.BatchV1Api,
    event: K8sEvent,
) -> None:
    """Process a single k8s event."""
    ctx = EventCtx.parse(event.event)
    if not ctx:
        return

    if ctx.event_type in ("ADDED", "MODIFIED"):
        if ctx.container_failed:
            _handle_pod_failed(core_v1, batch_v1, ctx, event.event)
            return
        handler = _PHASE_HANDLERS.get(ctx.phase or "")
        if handler:
            handler(core_v1, batch_v1, ctx, event.event)
    elif ctx.event_type == "DELETED":
        _handle_pod_deleted(core_v1, batch_v1, ctx, event.event)


def _process_event_threaded(cfg_dispatch, event: K8sEvent) -> None:
    tc = _get_thread_clients(cfg_dispatch)
    _process_event(tc.core_v1, tc.batch_v1, event)


def _group_by_job(events: list[K8sEvent]) -> tuple[dict[UUID, list[K8sEvent]], list[K8sEvent]]:
    groups: dict[UUID, list[K8sEvent]] = {}
    unparseable: list[K8sEvent] = []
    for event in events:
        ctx = EventCtx.parse(event.event)
        if ctx is None:
            unparseable.append(event)
            continue
        groups.setdefault(ctx.job_id, []).append(event)
    return groups, unparseable


def _pick_winner(events: list[K8sEvent]) -> K8sEvent:
    best = events[0]
    ctx = EventCtx.parse(best.event)
    assert ctx is not None
    best_priority = _event_priority(ctx)
    for event in events[1:]:
        ctx = EventCtx.parse(event.event)
        assert ctx is not None
        priority = _event_priority(ctx)
        if priority > best_priority:
            best = event
            best_priority = priority
    return best


def _process_batch(executor: ThreadPoolExecutor, cfg_dispatch, refresh_gauges: bool = False) -> int:
    engine = _get_db_engine()
    with Session(engine, expire_on_commit=False) as session:
        events = _fetch_unprocessed_events(session)
        if refresh_gauges:
            metrics = get_job_metrics()
            metrics.update_running_counts(session, {JobType.episode, JobType.coworld_episode})
            metrics.update_oldest_pending_age(session, {JobType.episode, JobType.coworld_episode})
        if not events:
            return 0

    groups, unparseable = _group_by_job(events)

    all_event_ids: list[int] = [e.id for e in unparseable if e.id]
    futures: dict[Future, tuple[K8sEvent, list[K8sEvent]]] = {}
    for _job_id, group in groups.items():
        winner = _pick_winner(group)
        losers = [e for e in group if e is not winner]
        all_event_ids.extend(e.id for e in losers if e.id)
        futures[executor.submit(_process_event_threaded, cfg_dispatch, winner)] = (winner, group)

    processed_ids: list[int] = []
    for future in as_completed(futures):
        winner, group = futures[future]
        exc = future.exception()
        if exc is None:
            if winner.id:
                processed_ids.append(winner.id)
        else:
            logger.error(f"Failed to process event {winner.id}: {exc}", exc_info=exc)

    processed_count = len(all_event_ids) + len(processed_ids)
    _mark_processed_batch(engine, all_event_ids + processed_ids)
    _refresh_backlog_metrics_best_effort()
    return processed_count


def _get_job_info(pod: client.V1Pod) -> tuple[UUID, str] | None:
    """Extract job ID and pod name from pod labels."""
    if not pod.metadata or not pod.metadata.labels:
        return None
    job_id_str = pod.metadata.labels.get(LABEL_JOB_ID)
    if not job_id_str:
        return None
    return UUID(job_id_str), pod.metadata.name or "unknown"


def _reconcile_completed_coworld_job_from_results(job: JobRequest, engine: Engine) -> bool:
    if job.job_type != JobType.coworld_episode:
        return False

    cfg = get_dispatch_config()
    results, _read_error = _read_json_results_with_retry(
        job.id,
        cfg.EVAL_S3_BUCKET,
        JobArtifact.RESULTS.key(job.id),
    )
    if not results:
        return False

    finalize_successful_coworld_episode_job(
        job.id,
        results,
        engine=engine,
    )
    _cleanup_policy_secrets_bundle(job.id)
    return True


@trace("tournament.job.reconcile")
def _reconcile_stale_jobs(core_v1: client.CoreV1Api, batch_v1: client.BatchV1Api | None = None):
    """
    Reconcile jobs that are marked running/dispatched but have no active pod.

    This handles cases where pod terminal events were missed by the watcher
    (e.g., watcher downtime, watch stream disconnection).
    """
    cfg = get_dispatch_config()
    label_selector = f"{LABEL_APP}={LABEL_APP_VALUE}"

    try:
        pods = core_v1.list_namespaced_pod(namespace=cfg.JOB_NAMESPACE, label_selector=label_selector)
    except Exception as e:
        logger.error(f"Failed to list pods for reconciliation: {e}")
        return

    active_job_ids: set[UUID] = set()
    failed_pods_by_job_id: dict[UUID, tuple[str, str | None, str]] = {}
    for pod in pods.items:
        info = _get_job_info(pod)
        if info:
            failed_error = _pod_failed_container_error(pod)
            if failed_error:
                failed_pods_by_job_id[info[0]] = (info[1], _pod_job_name(pod), failed_error)
            else:
                active_job_ids.add(info[0])

    engine = _get_db_engine()
    running_jobs = list_jobs_by_status(engine, [JobStatus.running, JobStatus.dispatched], limit=1000)

    now = datetime.now(UTC)
    stale_count = 0
    completed_count = 0
    skipped_count = 0
    for job in running_jobs:
        failed_pod = failed_pods_by_job_id.get(job.id)
        if failed_pod is not None:
            if _reconcile_completed_coworld_job_from_results(job, engine):
                completed_count += 1
                continue
            pod_name, job_name, failed_error = failed_pod
            logger.warning(f"Reconciliation: job {job.id} marked {job.status} but pod {pod_name} failed")
            capture_pod_logs(core_v1, pod_name, job.id)
            _update_job_status(job.id, JobStatus.failed, error=failed_error, error_type="container_failed")
            if batch_v1 is not None and job_name is not None:
                _delete_k8s_job(batch_v1, job_name)
            _cleanup_policy_secrets_bundle(job.id)
            stale_count += 1
            continue

        if job.id not in active_job_ids:
            if _reconcile_completed_coworld_job_from_results(job, engine):
                completed_count += 1
                continue
            if job.completed_at or job.result:
                logger.info(f"Reconciliation: job {job.id} has results but status={job.status}, marking completed")
                _update_job_status(job.id, JobStatus.completed)
                completed_count += 1
            else:
                ref_time = job.dispatched_at or job.created_at
                if ref_time:
                    if ref_time.tzinfo is None:
                        ref_time = ref_time.replace(tzinfo=UTC)
                    else:
                        ref_time = ref_time.astimezone(UTC)
                    if (now - ref_time).total_seconds() < RECONCILE_GRACE_PERIOD_SECONDS:
                        skipped_count += 1
                        continue
                logger.warning(f"Reconciliation: job {job.id} marked {job.status} but no pod found, marking failed")
                _update_job_status(
                    job.id,
                    JobStatus.failed,
                    error="Pod not found (reconciliation)",
                    error_type="pod_not_found",
                )
                _cleanup_policy_secrets_bundle(job.id)
                stale_count += 1

    if stale_count > 0 or completed_count > 0 or skipped_count > 0:
        logger.info(
            f"Reconciliation: {completed_count} completed, {stale_count} failed, {skipped_count} skipped (grace)"
        )


def run_event_processor():
    cfg = get_dispatch_config()
    start_health_server()

    logger.info(f"Event processor started: stats_server_uri={cfg.STATS_SERVER_URI}")

    last_reconcile = time.monotonic()
    last_gauge_refresh = 0.0
    executor = ThreadPoolExecutor(max_workers=WORKER_THREADS)

    try:
        while True:
            update_heartbeat()
            try:
                _refresh_backlog_metrics_best_effort()
                now = time.monotonic()
                refresh_gauges = now - last_gauge_refresh >= GAUGE_REFRESH_INTERVAL_SECONDS
                if refresh_gauges:
                    last_gauge_refresh = now
                clients = _get_k8s_clients()
                if clients is None:
                    logger.warning("Eval cluster clients unavailable, retrying in 30s")
                    time.sleep(30)
                    continue
                core_v1, batch_v1 = clients

                processed = _process_batch(executor, cfg, refresh_gauges=refresh_gauges)
                if processed > 0:
                    logger.info(f"Processed {processed} events")
                else:
                    time.sleep(POLL_INTERVAL_SECONDS)

                if processed == 0:
                    now = time.monotonic()
                    if now - last_reconcile >= RECONCILE_INTERVAL_SECONDS:
                        _reconcile_stale_jobs(core_v1, batch_v1)
                        last_reconcile = now

            except Exception as e:
                logger.error(f"Event processor error: {e}", exc_info=True)
                time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        executor.shutdown(wait=False)
        if _background_executor is not None:
            _background_executor.shutdown(wait=False)


if __name__ == "__main__":
    init_logging()
    suppress_noisy_logs()
    init_otel_tracing(service_name="k8s-event-processor")
    run_event_processor()
