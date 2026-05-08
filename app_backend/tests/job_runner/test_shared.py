from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from metta.app_backend.job_runner.job_artifacts import JobArtifact
from metta.app_backend.job_runner.shared import capture_pod_logs


def _container(name: str) -> SimpleNamespace:
    return SimpleNamespace(name=name)


@patch("metta.app_backend.job_runner.shared.get_dispatch_config")
@patch("metta.app_backend.job_runner.shared.get_s3_client")
def test_capture_pod_logs_uploads_all_pod_containers(mock_s3_client, mock_cfg) -> None:
    job_id = uuid4()
    core_v1 = MagicMock()
    s3 = MagicMock()

    mock_cfg.return_value = MagicMock(JOB_NAMESPACE="jobs", EVAL_S3_BUCKET="eval-bucket")
    mock_s3_client.return_value = s3
    core_v1.read_namespaced_pod.return_value = SimpleNamespace(
        spec=SimpleNamespace(
            init_containers=[_container("coworld-init-config")],
            containers=[_container("game"), _container("worker")],
        )
    )
    core_v1.read_namespaced_pod_log.side_effect = [
        "init log\n",
        "game log\n",
        "worker log\n",
    ]

    capture_pod_logs(core_v1, "pod-123", job_id)

    assert [call.kwargs["container"] for call in core_v1.read_namespaced_pod_log.call_args_list] == [
        "coworld-init-config",
        "game",
        "worker",
    ]
    s3.put_object.assert_called_once_with(
        Bucket="eval-bucket",
        Key=JobArtifact.LOGS.key(job_id),
        Body=(
            "===== container: coworld-init-config =====\n"
            "init log\n\n"
            "===== container: game =====\n"
            "game log\n\n"
            "===== container: worker =====\n"
            "worker log\n"
        ).encode("utf-8"),
        ContentType="text/plain",
    )
