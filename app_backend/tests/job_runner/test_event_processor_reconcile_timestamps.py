from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from metta.app_backend.job_runner.event_processor import _reconcile_stale_jobs
from metta.app_backend.models.job_request import JobStatus, JobType


def test_reconcile_handles_naive_job_timestamps():
    core_v1 = MagicMock()
    core_v1.list_namespaced_pod.return_value = SimpleNamespace(items=[])

    job = SimpleNamespace(
        id=uuid4(),
        status=JobStatus.dispatched,
        job_type=JobType.episode,
        completed_at=None,
        result=None,
        dispatched_at=None,
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )

    with (
        patch("metta.app_backend.job_runner.event_processor.list_jobs_by_status", return_value=[job]),
        patch("metta.app_backend.job_runner.event_processor._update_job_status") as mock_update,
    ):
        _reconcile_stale_jobs(core_v1)

    mock_update.assert_not_called()


def test_reconcile_completes_coworld_job_with_s3_results_after_pod_disappears():
    core_v1 = MagicMock()
    core_v1.list_namespaced_pod.return_value = SimpleNamespace(items=[])

    job = SimpleNamespace(
        id=uuid4(),
        status=JobStatus.running,
        job_type=JobType.coworld_episode,
        completed_at=None,
        result=None,
        dispatched_at=datetime.now(UTC) - timedelta(minutes=15),
        created_at=datetime.now(UTC) - timedelta(minutes=15),
    )
    results = {"scores": [1.0], "steps": 10000, "mission": "machina_1"}
    engine = object()

    with (
        patch("metta.app_backend.job_runner.event_processor._get_db_engine", return_value=engine),
        patch("metta.app_backend.job_runner.event_processor.list_jobs_by_status", return_value=[job]),
        patch(
            "metta.app_backend.job_runner.event_processor._read_json_results_with_retry",
            return_value=(results, None),
        ),
        patch("metta.app_backend.job_runner.event_processor.finalize_successful_coworld_episode_job") as finalize,
        patch("metta.app_backend.job_runner.event_processor._cleanup_policy_secrets_bundle") as cleanup,
        patch("metta.app_backend.job_runner.event_processor._update_job_status") as mock_update,
    ):
        _reconcile_stale_jobs(core_v1)

    finalize.assert_called_once_with(job.id, results, engine=engine)
    cleanup.assert_called_once_with(job.id)
    mock_update.assert_not_called()
