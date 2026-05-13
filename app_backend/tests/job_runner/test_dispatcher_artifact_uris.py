import json
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from coworld.types import CoworldManifest
from kubernetes.client.rest import ApiException  # type: ignore[attr-defined]

from metta.app_backend.job_runner import dispatcher
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.job_request import JobRequest, JobType


def _make_job_request() -> JobRequest:
    return JobRequest(
        id=uuid4(),
        job_type=JobType.episode,
        job={
            "type": "single_episode",
            "policy_uris": ["s3://ignored/policy.zip"],
            "policy_names": ["alpha:v7"],
            "assignments": [0],
            "env": {"name": "test-env"},
        },
        user_id="test-user",
    )


def _make_coworld_job_request() -> JobRequest:
    return JobRequest(
        id=uuid4(),
        job_type=JobType.coworld_episode,
        job={
            "coworld_id": "cow_11111111-1111-1111-1111-111111111111",
            "manifest": {
                "game": {
                    "runnable": {
                        "type": "game",
                        "image": "paintarena:latest",
                        "run": ["python", "/app/game/server.py"],
                    },
                    "results_schema": {"type": "object"},
                }
            },
            "game_config": {"width": 12, "height": 8, "players": [{"team": 0}]},
            "players": [{"image": "paintarena:latest", "run": ["python", "/app/player/player.py"]}],
            "episode_tags": {},
        },
        user_id="test-user",
    )


def _make_replay_manifest() -> dict:
    return {
        "game": {
            "name": "paintarena",
            "version": "0.1.0",
            "description": "Paintarena",
            "owner": "cogames@softmax.com",
            "runnable": {
                "type": "game",
                "image": "paintarena:latest",
                "run": ["python", "/app/game/server.py"],
            },
            "config_schema": {"type": "object", "required": ["tokens"], "properties": {"tokens": {"type": "array"}}},
            "results_schema": {"type": "object"},
            "protocols": {
                "player": {"type": "uri", "value": "https://example.com/p.md"},
                "global": {"type": "uri", "value": "https://example.com/g.md"},
            },
        },
        "player": [
            {
                "id": "sweep-painter",
                "name": "Sweep Painter",
                "description": "Paints tiles",
                "type": "player",
                "image": "paintarena:latest",
                "run": ["python", "/app/player/player.py"],
            }
        ],
        "variants": [{"id": "default", "name": "Default", "description": "Default variant", "game_config": {}}],
        "certification": {"game_config": {}, "players": [{"player_id": "sweep-painter"}]},
    }


def test_create_episode_job_presigns_runner_artifacts(monkeypatch, mock_k8s_client):
    monkeypatch.setenv("POLICY_S3_BUCKET", "observatory-private")
    monkeypatch.setenv("EVAL_S3_BUCKET", "observatory-private")
    monkeypatch.delenv("AWS_ROLE_ARN", raising=False)
    monkeypatch.delenv("AWS_WEB_IDENTITY_TOKEN_FILE", raising=False)
    get_dispatch_config.cache_clear()

    s3_client = MagicMock()
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: s3_client)
    monkeypatch.setattr(
        dispatcher,
        "presign_operation",
        lambda operation, bucket, key, expiration, presign_client: f"presigned://{operation}/{bucket}/{key}",
    )

    job = _make_job_request()
    dispatcher.create_episode_job(job, policy_s3_keys={0: "cogames/submissions/policy.zip"})

    body = mock_k8s_client.create_namespaced_job.call_args.kwargs["body"]
    env_vars = body.spec.template.spec.containers[0].env
    env_by_name = {env_var.name: env_var.value for env_var in env_vars}
    prefix = f"jobs/{job.id}"

    assert env_by_name["JOB_SPEC_URI"] == f"presigned://get/observatory-private/{prefix}/spec.json"
    assert env_by_name["RESULTS_URI"] == f"presigned://put/observatory-private/{prefix}/results.json"
    assert env_by_name["RUNTIME_INFO_URI"] == f"presigned://put/observatory-private/{prefix}/runtime_info.json"
    assert env_by_name["REPLAY_URI"] == f"presigned://put/observatory-private/{prefix}/replay.json.z"
    assert env_by_name["DEBUG_URI"] == f"presigned://put/observatory-private/{prefix}/debug.zip"
    assert json.loads(env_by_name["POLICY_LOG_URLS"]) == {
        "0": f"presigned://put/observatory-private/{prefix}/policy_agent_0.txt"
    }

    put_body = json.loads(s3_client.put_object.call_args.kwargs["Body"].decode("utf-8"))
    assert put_body["policy_uris"] == ["presigned://get/observatory-private/cogames/submissions/policy.zip"]
    assert put_body["policy_names"] == ["alpha:v7"]


def test_create_episode_job_treats_existing_k8s_job_as_dispatched(monkeypatch, mock_k8s_client):
    monkeypatch.setenv("POLICY_S3_BUCKET", "observatory-private")
    monkeypatch.setenv("EVAL_S3_BUCKET", "observatory-private")
    get_dispatch_config.cache_clear()

    s3_client = MagicMock()
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: s3_client)
    monkeypatch.setattr(
        dispatcher,
        "presign_operation",
        lambda operation, bucket, key, expiration, presign_client: f"presigned://{operation}/{bucket}/{key}",
    )
    mock_k8s_client.create_namespaced_job.side_effect = ApiException(status=409, reason="AlreadyExists")

    job = _make_job_request()

    assert dispatcher.create_episode_job(job, policy_s3_keys={0: "cogames/submissions/policy.zip"}) == (
        f"job-{job.id.hex[:8]}"
    )


def test_create_coworld_episode_job_builds_game_and_worker_pod(monkeypatch, mock_k8s_client):
    monkeypatch.setenv("EVAL_S3_BUCKET", "observatory-private")
    monkeypatch.setenv("EPISODE_RUNNER_IMAGE", "episode-runner:latest")
    monkeypatch.setenv("COWORLD_COORDINATOR_IMAGE", "coworld-coordinator:latest")
    get_dispatch_config.cache_clear()

    s3_client = MagicMock()
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: s3_client)
    monkeypatch.setattr(
        dispatcher,
        "presign_operation",
        lambda operation, bucket, key, expiration, presign_client: f"presigned://{operation}/{bucket}/{key}",
    )
    job = _make_coworld_job_request()
    dispatcher.create_coworld_episode_job(job)

    body = mock_k8s_client.create_namespaced_job.call_args.kwargs["body"]
    pod_spec = body.spec.template.spec
    assert pod_spec.share_process_namespace is None
    assert [container.name for container in pod_spec.init_containers] == ["coworld-init-config"]
    assert [container.name for container in pod_spec.containers] == ["game", "worker"]
    init_config = pod_spec.init_containers[0]
    game, worker = pod_spec.containers
    assert init_config.image == "coworld-coordinator:latest"
    assert init_config.command == ["python", "-m", "coworld.runner.kubernetes_runner", "init-config"]
    init_env = {env.name: env.value for env in init_config.env}
    assert init_env["COGAME_CONFIG_URI"] == "file:///coworld/config.json"
    assert game.image == "paintarena:latest"
    assert game.restart_policy is None
    assert game.command == ["python"]
    assert game.args == ["/app/game/server.py"]
    assert worker.image == "coworld-coordinator:latest"
    assert worker.command == ["python", "-m", "coworld.runner.kubernetes_runner", "run"]
    assert worker.security_context is None
    assert [mount.mount_path for mount in worker.volume_mounts] == ["/coworld"]
    assert [mount.mount_path for mount in game.volume_mounts] == ["/coworld"]
    game_env = {env.name: env.value for env in game.env}
    assert game_env["COGAME_CONFIG_URI"] == "file:///coworld/config.json"
    assert game_env["COGAME_RESULTS_URI"] == "file:///coworld/results.json"
    assert game_env["COGAME_SAVE_REPLAY_URI"] == "file:///coworld/replay.json"

    put_body = json.loads(s3_client.put_object.call_args.kwargs["Body"].decode("utf-8"))
    assert "coworld_id" not in put_body
    assert put_body["game_config"] == {"width": 12, "height": 8, "players": [{"team": 0}]}

    worker_env = {env.name: env.value for env in worker.env}
    assert worker_env["COWORLD_WORKDIR"] == "/coworld"
    assert worker_env["COWORLD_SERVICE_NAME"] == f"job-{job.id.hex[:8]}-game"
    assert worker_env["JOB_NAME"] == f"job-{job.id.hex[:8]}"
    assert json.loads(worker_env["POLICY_LOG_URLS"]) == {
        "0": f"presigned://put/observatory-private/jobs/{job.id}/policy_agent_0.txt"
    }


def test_create_coworld_episode_job_preserves_game_player_metadata(monkeypatch, mock_k8s_client):
    monkeypatch.setenv("EVAL_S3_BUCKET", "observatory-private")
    monkeypatch.setenv("EPISODE_RUNNER_IMAGE", "episode-runner:latest")
    get_dispatch_config.cache_clear()

    s3_client = MagicMock()
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: s3_client)
    monkeypatch.setattr(
        dispatcher,
        "presign_operation",
        lambda operation, bucket, key, expiration, presign_client: f"presigned://{operation}/{bucket}/{key}",
    )
    job = _make_coworld_job_request()
    job.job["game_config"]["players"][0]["role"] = "painter"
    dispatcher.create_coworld_episode_job(job)

    put_body = json.loads(s3_client.put_object.call_args.kwargs["Body"].decode("utf-8"))
    assert put_body["game_config"]["players"][0] == {"team": 0, "role": "painter"}
    assert "role" not in put_body["players"][0]


def test_create_coworld_episode_job_passes_policy_secrets_to_worker(monkeypatch, mock_k8s_client):
    monkeypatch.setenv("EVAL_S3_BUCKET", "observatory-private")
    monkeypatch.setenv("POLICY_SECRETS_BUCKET", "observatory-secrets")
    monkeypatch.setenv("POLICY_SECRETS_KMS_KEY_ID", "alias/policy-secrets")
    monkeypatch.setenv("EPISODE_RUNNER_IMAGE", "episode-runner:latest")
    get_dispatch_config.cache_clear()

    s3_client = MagicMock()
    secrets_client = MagicMock()
    secrets_client.get_secret_value.return_value = {
        "SecretString": json.dumps({"USE_BEDROCK": "true", "ANTHROPIC_API_KEY": "sk-ant-test"})
    }

    def boto3_client(service_name, *args, **kwargs):
        if service_name == "secretsmanager":
            return secrets_client
        return s3_client

    monkeypatch.setattr(dispatcher.boto3, "client", boto3_client)
    monkeypatch.setattr(
        dispatcher,
        "presign_operation",
        lambda operation, bucket, key, expiration, presign_client: f"presigned://{operation}/{bucket}/{key}",
    )
    job = _make_coworld_job_request()
    policy_version_id = uuid4()

    dispatcher.create_coworld_episode_job(job, policy_version_ids={0: policy_version_id})

    body = mock_k8s_client.create_namespaced_job.call_args.kwargs["body"]
    assert body.spec.template.spec.share_process_namespace is None
    game = body.spec.template.spec.containers[0]
    worker = body.spec.template.spec.containers[1]
    game_env = {env.name: env.value for env in game.env}
    worker_env = {env.name: env.value for env in worker.env}
    secrets_key = f"job-secrets/{job.id}/bundle.json"
    assert "POLICY_SECRETS_URI" not in game_env
    assert worker_env["POLICY_SECRETS_URI"] == f"presigned://get/observatory-secrets/{secrets_key}"

    secret_put = next(call for call in s3_client.put_object.call_args_list if call.kwargs["Key"] == secrets_key)
    assert secret_put.kwargs["Bucket"] == "observatory-secrets"
    assert secret_put.kwargs["ServerSideEncryption"] == "aws:kms"
    assert secret_put.kwargs["SSEKMSKeyId"] == "alias/policy-secrets"
    assert json.loads(secret_put.kwargs["Body"].decode("utf-8")) == {
        "policies": {"0": {"USE_BEDROCK": "true", "ANTHROPIC_API_KEY": "sk-ant-test"}}
    }


def test_create_coworld_replay_session_builds_replay_pool(monkeypatch):
    monkeypatch.setenv("STATS_SERVER_URI", "https://api.example.com")
    monkeypatch.setenv("COWORLD_REPLAY_POOL_REPLICAS", "2")
    monkeypatch.setenv("JOB_NAMESPACE", "jobs")
    get_dispatch_config.cache_clear()

    core_v1 = MagicMock()
    apps_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.return_value = MagicMock(
        items=[MagicMock(subsets=[MagicMock(addresses=[MagicMock()], ports=[MagicMock()])])]
    )
    monkeypatch.setattr(dispatcher, "get_coworld_replay_k8s_clients", lambda: (core_v1, apps_v1))

    fixed_id = UUID(int=1)
    monkeypatch.setattr(dispatcher, "uuid4", lambda: fixed_id)

    manifest = CoworldManifest.model_validate(_make_replay_manifest())
    replay_uri = "s3://softmax-public/replays/game1.json.z"
    viewer_url = dispatcher.create_coworld_replay_session("cow_test", manifest, replay_uri)

    pool_name = dispatcher.coworld_replay_pool_name("cow_test")
    assert viewer_url == (
        f"https://api.example.com/v2/coworlds/replays/cow_test/sessions/{fixed_id.hex}"
        "/proxy/clients/replay?uri=https%3A%2F%2Fsoftmax-public.s3.amazonaws.com%2Freplays%2Fgame1.json.z"
    )

    deployment = apps_v1.create_namespaced_deployment.call_args.kwargs["body"]
    service = core_v1.create_namespaced_service.call_args.kwargs["body"]
    pod_spec = deployment.spec.template.spec

    assert service.metadata.name == pool_name
    assert deployment.metadata.name == pool_name
    assert deployment.spec.replicas == 2
    game = pod_spec.containers[0]
    assert game.image == "paintarena:latest"
    assert game.command == ["python"]
    assert game.args == ["/app/game/server.py"]
    game_env = {env.name: env.value for env in game.env}
    assert game_env["COGAME_REPLAY_SERVER"] == "1"
    assert service.spec.selector == deployment.spec.selector.match_labels
    assert core_v1.list_namespaced_endpoints.call_args.kwargs == {
        "namespace": "jobs",
        "field_selector": f"metadata.name={pool_name}",
    }


def test_coworld_replay_proxy_target_builds_k8s_service_proxy_url(monkeypatch):
    monkeypatch.setenv("JOB_NAMESPACE", "jobs")
    get_dispatch_config.cache_clear()

    monkeypatch.setattr(
        dispatcher,
        "get_coworld_replay_proxy_request_config",
        lambda: ("https://cluster.example.com", "/tmp/ca.crt", {"Authorization": "Bearer token"}),
    )

    target_url, ca_path, headers = dispatcher.coworld_replay_proxy_target(
        "coworld-replay-abc123",
        "replay",
        "ws",
    )

    assert target_url == (
        "wss://cluster.example.com/api/v1/namespaces/jobs/services/coworld-replay-abc123:8080/proxy/replay"
    )
    assert ca_path == "/tmp/ca.crt"
    assert headers == {"Authorization": "Bearer token"}


def test_coworld_replay_session_ready_waits_for_pool_endpoints(monkeypatch):
    monkeypatch.setenv("JOB_NAMESPACE", "jobs")
    get_dispatch_config.cache_clear()

    core_v1 = MagicMock()
    apps_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.side_effect = [
        MagicMock(items=[MagicMock(subsets=[MagicMock(addresses=[], ports=[MagicMock()])])]),
        MagicMock(items=[MagicMock(subsets=[MagicMock(addresses=[MagicMock()], ports=[MagicMock()])])]),
    ]
    monkeypatch.setattr(dispatcher, "get_coworld_replay_k8s_clients", lambda: (core_v1, apps_v1))
    monkeypatch.setattr(dispatcher.time, "sleep", lambda _seconds: None)

    pool_name = "coworld-replay-abc123"

    assert dispatcher.coworld_replay_session_ready(pool_name, timeout_seconds=1)
    assert core_v1.list_namespaced_endpoints.call_args.kwargs == {
        "namespace": "jobs",
        "field_selector": "metadata.name=coworld-replay-abc123",
    }


def test_coworld_replay_session_ready_returns_false_after_timeout(monkeypatch):
    get_dispatch_config.cache_clear()

    core_v1 = MagicMock()
    apps_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.return_value = MagicMock(items=[])
    monkeypatch.setattr(dispatcher, "get_coworld_replay_k8s_clients", lambda: (core_v1, apps_v1))

    assert not dispatcher.coworld_replay_session_ready("coworld-replay-abc123", timeout_seconds=0)


def test_coworld_replay_source_uri_preserves_http_urls():
    replay_uri = "https://storage.example.com/replays/game1.json.gz"

    assert dispatcher._coworld_replay_source_uri(replay_uri) == replay_uri


def test_build_presign_s3_client_uses_web_identity_for_current_role(monkeypatch, tmp_path):
    token_file = tmp_path / "token.jwt"
    token_file.write_text("test-web-identity-token", encoding="utf-8")

    monkeypatch.setenv("AWS_ROLE_ARN", "arn:aws:iam::123456789012:role/observatory-backend")
    monkeypatch.setenv("AWS_WEB_IDENTITY_TOKEN_FILE", str(token_file))
    get_dispatch_config.cache_clear()

    sts_client = MagicMock()
    sts_client.assume_role_with_web_identity.return_value = {
        "Credentials": {
            "AccessKeyId": "AKIA_WEB",
            "SecretAccessKey": "SECRET_WEB",
            "SessionToken": "TOKEN_WEB",
        }
    }
    presign_s3_client = MagicMock()

    def _fake_boto3_client(service_name: str, **kwargs):
        if service_name == "sts":
            return sts_client
        if service_name == "s3":
            if kwargs.get("aws_access_key_id") == "AKIA_WEB":
                return presign_s3_client
            return MagicMock()
        raise AssertionError(f"Unexpected service: {service_name}")

    monkeypatch.setattr(dispatcher.boto3, "client", _fake_boto3_client)

    client = dispatcher._build_presign_s3_client(expiration=4 * 60 * 60, endpoint="https://s3.test.local")
    assert client is presign_s3_client

    sts_client.assume_role_with_web_identity.assert_called_once_with(
        RoleArn="arn:aws:iam::123456789012:role/observatory-backend",
        RoleSessionName="job-artifact-presign",
        DurationSeconds=15300,
        WebIdentityToken="test-web-identity-token",
    )
