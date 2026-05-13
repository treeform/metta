from __future__ import annotations

import json
import logging
import os
import time
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Literal, cast
from urllib.parse import quote, urlparse
from uuid import UUID, uuid4

if TYPE_CHECKING:
    from coworld.types import CoworldManifest

import boto3
from botocore import UNSIGNED
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError
from kubernetes import client
from kubernetes.client.rest import ApiException  # type: ignore[attr-defined]
from kubernetes.config.kube_config import load_kube_config

from metta.app_backend.job_runner.config import (
    LABEL_APP,
    LABEL_APP_VALUE,
    LABEL_JOB_ID,
    get_dispatch_config,
)
from metta.app_backend.job_runner.job_artifacts import (
    JobArtifact,
    job_policy_log_key,
    job_policy_secrets_key,
)
from metta.app_backend.job_runner.tournament_cluster import (
    get_tournament_client,
    get_tournament_clients,
    get_tournament_proxy_request_config,
)
from metta.app_backend.models.job_request import JobRequest, JobType
from metta.app_backend.tournament.settings import JOB_TIMEOUT_SECONDS
from mettagrid.util.file import http_url

logger = logging.getLogger(__name__)

_COWORLD_WORKDIR = "/coworld"
_MAX_ASSUME_ROLE_DURATION_SECONDS = 12 * 60 * 60
_PRESIGN_ROLE_SESSION_NAME = "job-artifact-presign"
_PRESIGN_ROLE_DURATION_BUFFER_SECONDS = 900


def _assume_role_with_web_identity(
    role_arn: str,
    role_session_name: str,
    duration_seconds: int,
    web_identity_token_file: str,
) -> dict[str, str]:
    token = Path(web_identity_token_file).read_text(encoding="utf-8").strip()
    assumed = boto3.client("sts", config=BotoConfig(signature_version=UNSIGNED)).assume_role_with_web_identity(
        RoleArn=role_arn,
        RoleSessionName=role_session_name,
        DurationSeconds=duration_seconds,
        WebIdentityToken=token,
    )
    creds = assumed["Credentials"]
    return {
        "aws_access_key_id": creds["AccessKeyId"],
        "aws_secret_access_key": creds["SecretAccessKey"],
        "aws_session_token": creds["SessionToken"],
    }


def _build_presign_s3_client(expiration: int, endpoint: str | None) -> Any:
    client_kwargs = {
        "config": BotoConfig(signature_version="s3v4"),
        **({"endpoint_url": endpoint} if endpoint else {}),
    }
    requested_duration = expiration + _PRESIGN_ROLE_DURATION_BUFFER_SECONDS
    duration = min(_MAX_ASSUME_ROLE_DURATION_SECONDS, max(900, requested_duration))
    presign_role_arn = os.environ.get("AWS_ROLE_ARN")
    web_identity_token_file = os.environ.get("AWS_WEB_IDENTITY_TOKEN_FILE")

    if presign_role_arn and web_identity_token_file:
        web_identity_creds = _assume_role_with_web_identity(
            role_arn=presign_role_arn,
            role_session_name=_PRESIGN_ROLE_SESSION_NAME,
            duration_seconds=duration,
            web_identity_token_file=web_identity_token_file,
        )
        return boto3.client("s3", **web_identity_creds, **client_kwargs)

    return boto3.client("s3", **client_kwargs)


def get_k8s_client() -> client.BatchV1Api:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
        return client.BatchV1Api()
    return get_tournament_client()


def get_coworld_play_k8s_clients() -> tuple[client.CoreV1Api, client.BatchV1Api]:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
        return client.CoreV1Api(), client.BatchV1Api()
    return get_tournament_clients()


def get_coworld_replay_k8s_clients() -> tuple[client.CoreV1Api, client.AppsV1Api]:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
        return client.CoreV1Api(), client.AppsV1Api()
    core_v1, batch_v1 = get_tournament_clients()
    return core_v1, client.AppsV1Api(batch_v1.api_client)


def get_coworld_replay_proxy_request_config() -> tuple[str, str | None, dict[str, str]]:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
        kube_config = client.Configuration.get_default_copy()
        token = kube_config.api_key.get("authorization")
        headers = {"Authorization": token} if token else {}
        return kube_config.host.rstrip("/"), kube_config.ssl_ca_cert, headers
    return get_tournament_proxy_request_config()


def _fetch_policy_secrets(policy_version_ids: dict[int, UUID]) -> dict[int, dict[str, str]]:
    """Fetch per-policy secrets from Secrets Manager. Returns only policies that have secrets."""
    sm = boto3.client("secretsmanager")
    secrets: dict[int, dict[str, str]] = {}
    for position, pv_id in policy_version_ids.items():
        secret_name = f"cogames/policy-secrets/{pv_id}"
        try:
            resp = sm.get_secret_value(SecretId=secret_name)
            secrets[position] = json.loads(resp["SecretString"])
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                pass  # No secrets for this policy version — that's fine
            else:
                raise
    return secrets


def dispatch_job(
    job: JobRequest,
    policy_s3_keys: dict[int, str] | None = None,
    policy_version_ids: dict[int, UUID] | None = None,
) -> str:
    if job.job_type == JobType.episode:
        return create_episode_job(job, policy_s3_keys or {}, policy_version_ids or {})
    if job.job_type == JobType.coworld_episode:
        return create_coworld_episode_job(job, policy_version_ids or {})
    raise ValueError(f"Unknown job type: {job.job_type}")


def _env_var(name: str, value: str) -> client.V1EnvVar:
    return client.V1EnvVar(name=name, value=value)


def _field_env_var(name: str, field_path: str) -> client.V1EnvVar:
    return client.V1EnvVar(
        name=name,
        value_from=client.V1EnvVarSource(field_ref=client.V1ObjectFieldSelector(field_path=field_path)),
    )


def _workload_tolerations(workload_type: str) -> list[client.V1Toleration] | None:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        return None
    return [
        client.V1Toleration(
            key="workload-type",
            operator="Equal",
            value=workload_type,
            effect="NoSchedule",
        )
    ]


def _workload_node_selector(workload_type: str) -> dict[str, str] | None:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        return None
    return {"workload-type": workload_type}


def _command_args(run: list[str]) -> tuple[list[str] | None, list[str] | None]:
    if not run:
        return None, None
    return [run[0]], run[1:]


def _create_or_keep_resource(create_fn: Callable[..., Any], *, namespace: str, body: Any) -> None:
    try:
        create_fn(namespace=namespace, body=body)
    except ApiException as e:
        if e.status != 409:
            raise


def _create_or_patch_resource(
    create_fn: Callable[..., Any],
    patch_fn: Callable[..., Any],
    *,
    namespace: str,
    name: str,
    body: Any,
) -> None:
    try:
        create_fn(namespace=namespace, body=body)
    except ApiException as e:
        if e.status != 409:
            raise
        patch_fn(name=name, namespace=namespace, body=body)


def _create_or_read_job(batch_v1: client.BatchV1Api, *, namespace: str, body: client.V1Job) -> client.V1Job:
    try:
        return cast(client.V1Job, batch_v1.create_namespaced_job(namespace=namespace, body=body))
    except ApiException as e:
        if e.status != 409:
            raise
        return cast(
            client.V1Job,
            batch_v1.read_namespaced_job(
                name=cast(str, cast(client.V1ObjectMeta, body.metadata).name),
                namespace=namespace,
            ),
        )


def _put_job_spec(s3_client: Any, bucket: str, job_id: UUID, job_spec: dict[str, Any]) -> None:
    s3_client.put_object(
        Bucket=bucket,
        Key=JobArtifact.SPEC.key(job_id),
        Body=json.dumps(job_spec).encode("utf-8"),
        ContentType="application/json",
    )


def _presigned_artifact_env_vars(
    job_id: UUID,
    bucket: str,
    expiration: int,
    s3_client: Any,
) -> list[client.V1EnvVar]:
    return [
        _env_var(
            artifact.env_var,
            presign_operation(artifact.direction, bucket, artifact.key(job_id), expiration, s3_client),
        )
        for artifact in JobArtifact.presigned()
        if artifact.env_var is not None
    ]


def _policy_log_env_var(
    job_id: UUID,
    agent_count: int,
    bucket: str,
    expiration: int,
    s3_client: Any,
) -> client.V1EnvVar | None:
    if agent_count == 0:
        return None
    urls = {
        str(agent_idx): presign_operation("put", bucket, job_policy_log_key(job_id, agent_idx), expiration, s3_client)
        for agent_idx in range(agent_count)
    }
    return _env_var("POLICY_LOG_URLS", json.dumps(urls))


def _policy_secrets_env_var(
    job_id: UUID,
    policy_version_ids: dict[int, UUID],
    bucket: str,
    kms_key_id: str,
    s3_client: Any,
    presign_s3_client: Any,
) -> client.V1EnvVar | None:
    policy_secrets = _fetch_policy_secrets(policy_version_ids)
    if not policy_secrets:
        return None

    bundle = {"policies": {str(pos): secrets for pos, secrets in policy_secrets.items()}}
    bundle_key = job_policy_secrets_key(job_id)
    s3_client.put_object(
        Bucket=bucket,
        Key=bundle_key,
        Body=json.dumps(bundle).encode("utf-8"),
        ContentType="application/json",
        ServerSideEncryption="aws:kms",
        SSEKMSKeyId=kms_key_id,
    )
    logger.info("Created policy secrets bundle for job %s", job_id)
    return _env_var("POLICY_SECRETS_URI", presign_operation("get", bucket, bundle_key, 3600, presign_s3_client))


def create_coworld_episode_job(job: JobRequest, policy_version_ids: dict[int, UUID] | None = None) -> str:
    cfg = get_dispatch_config()
    batch_v1 = get_k8s_client()
    job_name = f"job-{job.id.hex[:8]}"
    service_name = f"{job_name}-game"

    if not cfg.EVAL_S3_BUCKET:
        raise ValueError("EVAL_S3_BUCKET must be set")

    job_spec = dict(job.job)
    player_count = len(job_spec["players"])
    job_spec.pop("coworld_id", None)
    game_runnable = job_spec["manifest"]["game"]["runnable"]

    exp = JOB_TIMEOUT_SECONDS + 3600
    presign_s3_client = _build_presign_s3_client(exp, cfg.S3_PRESIGNED_ENDPOINT)
    s3_client = boto3.client("s3")
    _put_job_spec(s3_client, cfg.EVAL_S3_BUCKET, job.id, job_spec)
    env_vars = _presigned_artifact_env_vars(job.id, cfg.EVAL_S3_BUCKET, exp, presign_s3_client)
    policy_secrets_env = None
    if policy_version_ids and cfg.POLICY_SECRETS_BUCKET and cfg.POLICY_SECRETS_KMS_KEY_ID:
        policy_secrets_env = _policy_secrets_env_var(
            job.id,
            policy_version_ids,
            cfg.POLICY_SECRETS_BUCKET,
            cfg.POLICY_SECRETS_KMS_KEY_ID,
            s3_client,
            presign_s3_client,
        )
    policy_log_env = _policy_log_env_var(job.id, player_count, cfg.EVAL_S3_BUCKET, exp, presign_s3_client)
    if policy_log_env is not None:
        env_vars.append(policy_log_env)

    labels = {LABEL_APP: LABEL_APP_VALUE, LABEL_JOB_ID: str(job.id), "coworld-component": "game"}
    work_volume = client.V1Volume(name="coworld-workdir", empty_dir=client.V1EmptyDirVolumeSource())

    coordinator_image = cfg.COWORLD_COORDINATOR_IMAGE or cfg.EPISODE_RUNNER_IMAGE
    if not coordinator_image:
        raise ValueError("COWORLD_COORDINATOR_IMAGE or EPISODE_RUNNER_IMAGE must be set")

    game_command, game_args = _command_args(game_runnable.get("run", []))
    game_artifact_env_vars = [
        _env_var("COGAME_CONFIG_URI", f"file://{_COWORLD_WORKDIR}/config.json"),
        _env_var("COGAME_RESULTS_URI", f"file://{_COWORLD_WORKDIR}/results.json"),
        _env_var("COGAME_SAVE_REPLAY_URI", f"file://{_COWORLD_WORKDIR}/replay.json"),
    ]

    init_config = client.V1Container(
        name="coworld-init-config",
        image=coordinator_image,
        image_pull_policy="IfNotPresent" if cfg.LOCAL_DEV else "Always",
        command=["python", "-m", "coworld.runner.kubernetes_runner", "init-config"],
        env=[*env_vars, *game_artifact_env_vars, _env_var("COWORLD_WORKDIR", _COWORLD_WORKDIR)],
        volume_mounts=[client.V1VolumeMount(name="coworld-workdir", mount_path=_COWORLD_WORKDIR)],
    )

    game = client.V1Container(
        name="game",
        image=game_runnable["image"],
        image_pull_policy="IfNotPresent" if cfg.LOCAL_DEV else "Always",
        command=game_command,
        args=game_args,
        env=[
            *[_env_var(key, value) for key, value in game_runnable.get("env", {}).items()],
            *game_artifact_env_vars,
        ],
        ports=[client.V1ContainerPort(container_port=8080, name="http")],
        volume_mounts=[client.V1VolumeMount(name="coworld-workdir", mount_path=_COWORLD_WORKDIR)],
    )

    worker = client.V1Container(
        name="worker",
        image=coordinator_image,
        image_pull_policy="IfNotPresent" if cfg.LOCAL_DEV else "Always",
        command=["python", "-m", "coworld.runner.kubernetes_runner", "run"],
        env=[
            *env_vars,
            *([policy_secrets_env] if policy_secrets_env is not None else []),
            _env_var("COWORLD_WORKDIR", _COWORLD_WORKDIR),
            _env_var("COWORLD_SERVICE_NAME", service_name),
            _env_var("JOB_ID", str(job.id)),
            _env_var("JOB_NAME", job_name),
            _env_var("JOB_NAMESPACE", cfg.JOB_NAMESPACE),
            _field_env_var("POD_NAME", "metadata.name"),
            _field_env_var("POD_UID", "metadata.uid"),
            *([_env_var("COWORLD_PLAYER_IMAGE_PULL_POLICY", "IfNotPresent")] if cfg.LOCAL_DEV else []),
            *([] if cfg.LOCAL_DEV else [_env_var("COWORLD_WORKLOAD_TYPE", cfg.COWORLD_WORKLOAD_TYPE)]),
        ],
        volume_mounts=[client.V1VolumeMount(name="coworld-workdir", mount_path=_COWORLD_WORKDIR)],
    )

    k8s_job = client.V1Job(
        metadata=client.V1ObjectMeta(name=job_name, namespace=cfg.JOB_NAMESPACE, labels=labels),
        spec=client.V1JobSpec(
            backoff_limit=0,
            active_deadline_seconds=JOB_TIMEOUT_SECONDS,
            ttl_seconds_after_finished=3600,
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(labels=labels, annotations={"karpenter.sh/do-not-disrupt": "true"}),
                spec=client.V1PodSpec(
                    restart_policy="Never",
                    service_account_name="episode-runner",
                    volumes=[work_volume],
                    init_containers=[init_config],
                    tolerations=_workload_tolerations(cfg.COWORLD_WORKLOAD_TYPE),
                    node_selector=_workload_node_selector(cfg.COWORLD_WORKLOAD_TYPE),
                    containers=[game, worker],
                ),
            ),
        ),
    )

    try:
        batch_v1.create_namespaced_job(namespace=cfg.JOB_NAMESPACE, body=k8s_job)
    except ApiException as e:
        if e.status != 409:
            raise
        logger.info("K8s Job %s already exists for job %s", job_name, job.id)
        return job_name
    logger.info("Created coworld k8s Job %s for job %s", job_name, job.id)
    return job_name


def coworld_replay_pool_name(coworld_id: str) -> str:
    return f"coworld-replay-{sha256(coworld_id.encode()).hexdigest()[:16]}"


def _coworld_replay_viewer_url(session_id: UUID, coworld_id: str, replay_uri: str) -> str:
    cfg = get_dispatch_config()
    if not cfg.STATS_SERVER_URI:
        raise ValueError("STATS_SERVER_URI must be set to create Coworld replay sessions")
    coworld = quote(coworld_id, safe="")
    query = quote(_coworld_replay_source_uri(replay_uri), safe="")
    return (
        f"{cfg.STATS_SERVER_URI.rstrip('/')}/v2/coworlds/replays/{coworld}"
        f"/sessions/{session_id.hex}/proxy/clients/replay?uri={query}"
    )


def _validate_coworld_replay_pool_name(pool_name: str) -> None:
    if not pool_name.startswith("coworld-replay-") or "/" in pool_name or ":" in pool_name:
        raise ValueError(f"Invalid Coworld replay pool name: {pool_name}")


def coworld_replay_proxy_target(
    pool_name: str, path: str, protocol: Literal["http", "ws"]
) -> tuple[str, str | None, dict[str, str]]:
    _validate_coworld_replay_pool_name(pool_name)
    cluster_url, ca_path, headers = get_coworld_replay_proxy_request_config()
    if protocol == "ws":
        if cluster_url.startswith("https://"):
            cluster_url = f"wss://{cluster_url.removeprefix('https://')}"
        elif cluster_url.startswith("http://"):
            cluster_url = f"ws://{cluster_url.removeprefix('http://')}"
    service = quote(f"{pool_name}:8080", safe=":")
    service_path = quote(path.lstrip("/"), safe="/")
    cfg = get_dispatch_config()
    return (
        f"{cluster_url}/api/v1/namespaces/{cfg.JOB_NAMESPACE}/services/{service}/proxy/{service_path}",
        ca_path,
        headers,
    )


def _coworld_replay_endpoint_available(endpoints: client.V1EndpointsList) -> bool:
    return any(
        bool(subset.addresses) and bool(subset.ports)
        for endpoint in endpoints.items or []
        for subset in endpoint.subsets or []
    )


def coworld_replay_session_ready(pool_name: str, timeout_seconds: float | None = None) -> bool:
    _validate_coworld_replay_pool_name(pool_name)
    cfg = get_dispatch_config()
    core_v1, _apps_v1 = get_coworld_replay_k8s_clients()
    timeout = cfg.COWORLD_REPLAY_SESSION_READY_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    deadline = time.monotonic() + timeout

    while True:
        endpoints = core_v1.list_namespaced_endpoints(
            namespace=cfg.JOB_NAMESPACE,
            field_selector=f"metadata.name={pool_name}",
        )
        if _coworld_replay_endpoint_available(endpoints):
            return True

        remaining_seconds = deadline - time.monotonic()
        if remaining_seconds <= 0:
            logger.warning("Coworld replay pool %s did not become ready within %.1fs", pool_name, timeout)
            return False
        time.sleep(min(0.5, remaining_seconds))


def _coworld_replay_source_uri(replay_uri: str) -> str:
    if urlparse(replay_uri).scheme == "s3":
        return http_url(replay_uri)
    return replay_uri


def _ensure_coworld_replay_pool(
    core_v1: client.CoreV1Api,
    apps_v1: client.AppsV1Api,
    *,
    namespace: str,
    pool_name: str,
    manifest: CoworldManifest,
) -> None:
    cfg = get_dispatch_config()
    labels = {
        LABEL_APP: LABEL_APP_VALUE,
        "coworld-component": "replay",
        "coworld-replay-pool": pool_name,
        "coworld-replay-contract": "route-uri-v1",
    }
    game_runnable = manifest.game.runnable
    game_command, game_args = _command_args(list(game_runnable.run))
    service = client.V1Service(
        metadata=client.V1ObjectMeta(name=pool_name, namespace=namespace, labels=labels),
        spec=client.V1ServiceSpec(
            selector=labels,
            ports=[client.V1ServicePort(name="http", port=8080, target_port=8080)],
        ),
    )
    _create_or_patch_resource(
        core_v1.create_namespaced_service,
        core_v1.patch_namespaced_service,
        namespace=namespace,
        name=pool_name,
        body=service,
    )

    deployment = client.V1Deployment(
        metadata=client.V1ObjectMeta(name=pool_name, namespace=namespace, labels=labels),
        spec=client.V1DeploymentSpec(
            replicas=cfg.COWORLD_REPLAY_POOL_REPLICAS,
            selector=client.V1LabelSelector(match_labels=labels),
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(labels=labels),
                spec=client.V1PodSpec(
                    restart_policy="Always",
                    service_account_name="episode-runner",
                    containers=[
                        client.V1Container(
                            name="game",
                            image=game_runnable.image,
                            image_pull_policy="IfNotPresent" if cfg.LOCAL_DEV else "Always",
                            command=game_command,
                            args=game_args,
                            env=[
                                *[_env_var(key, value) for key, value in game_runnable.env.items()],
                                _env_var("COGAME_REPLAY_SERVER", "1"),
                            ],
                            ports=[client.V1ContainerPort(container_port=8080, name="http")],
                        )
                    ],
                    tolerations=_workload_tolerations(cfg.COWORLD_WORKLOAD_TYPE),
                    node_selector=_workload_node_selector(cfg.COWORLD_WORKLOAD_TYPE),
                ),
            ),
        ),
    )
    _create_or_patch_resource(
        apps_v1.create_namespaced_deployment,
        apps_v1.patch_namespaced_deployment,
        namespace=namespace,
        name=pool_name,
        body=deployment,
    )


def create_coworld_replay_session(coworld_id: str, manifest: CoworldManifest, replay_uri: str) -> str:
    cfg = get_dispatch_config()
    session_id = uuid4()
    pool_name = coworld_replay_pool_name(coworld_id)
    core_v1, apps_v1 = get_coworld_replay_k8s_clients()

    _ensure_coworld_replay_pool(
        core_v1,
        apps_v1,
        namespace=cfg.JOB_NAMESPACE,
        pool_name=pool_name,
        manifest=manifest,
    )
    if not coworld_replay_session_ready(pool_name):
        raise TimeoutError(f"Coworld replay pool {pool_name} did not become ready")
    logger.info("Created coworld replay session %s on %s", session_id.hex, pool_name)
    return _coworld_replay_viewer_url(session_id, coworld_id, replay_uri)


def create_episode_job(
    job: JobRequest,
    policy_s3_keys: dict[int, str] | None = None,
    policy_version_ids: dict[int, UUID] | None = None,
) -> str:
    cfg = get_dispatch_config()
    batch_v1 = get_k8s_client()
    job_name = f"job-{job.id.hex[:8]}"

    if not cfg.POLICY_S3_BUCKET or not cfg.EVAL_S3_BUCKET:
        raise ValueError("POLICY_S3_BUCKET and EVAL_S3_BUCKET must be set")
    job_spec = job.job.copy()
    episode_runner_image = job_spec.pop("episode_runner_image", None) or cfg.EPISODE_RUNNER_IMAGE
    original_policy_uris: list[str] = job_spec.pop("policy_uris", [])

    resolved_s3_keys: list[str] = []
    for i, uri in enumerate(original_policy_uris):
        key = (policy_s3_keys or {}).get(i)
        if key is None:
            raise ValueError(f"Missing pre-resolved S3 key for policy URI at index {i}: {uri}")
        resolved_s3_keys.append(key)

    exp = JOB_TIMEOUT_SECONDS + 3600
    endpoint = cfg.S3_PRESIGNED_ENDPOINT
    presign_s3_client = _build_presign_s3_client(exp, endpoint)
    job_spec["policy_uris"] = [
        presign_operation("get", cfg.POLICY_S3_BUCKET, k, exp, presign_s3_client) for k in resolved_s3_keys
    ]
    s3_client = boto3.client("s3")
    _put_job_spec(s3_client, cfg.EVAL_S3_BUCKET, job.id, job_spec)
    env_vars = _presigned_artifact_env_vars(job.id, cfg.EVAL_S3_BUCKET, exp, presign_s3_client)

    if policy_version_ids and cfg.POLICY_SECRETS_BUCKET and cfg.POLICY_SECRETS_KMS_KEY_ID:
        policy_secrets_env = _policy_secrets_env_var(
            job.id,
            policy_version_ids,
            cfg.POLICY_SECRETS_BUCKET,
            cfg.POLICY_SECRETS_KMS_KEY_ID,
            s3_client,
            presign_s3_client,
        )
        if policy_secrets_env is not None:
            env_vars.append(policy_secrets_env)

    # Generate presigned URLs for per-agent policy logs
    assignments: list[int] = job_spec.get("assignments", [])
    policy_log_env = _policy_log_env_var(job.id, len(assignments), cfg.EVAL_S3_BUCKET, exp, presign_s3_client)
    if policy_log_env is not None:
        env_vars.append(policy_log_env)

    if cfg.LOCAL_DEV and cfg.LOCAL_DEV_AWS_PROFILE:
        env_vars.append(client.V1EnvVar(name="AWS_PROFILE", value=cfg.LOCAL_DEV_AWS_PROFILE))

    labels = {
        LABEL_APP: LABEL_APP_VALUE,
        LABEL_JOB_ID: str(job.id),
    }

    volumes: list[client.V1Volume] = []
    volume_mounts: list[client.V1VolumeMount] = []

    if cfg.LOCAL_DEV and cfg.LOCAL_DEV_MOUNTS:
        for i, mount in enumerate(cfg.LOCAL_DEV_MOUNTS.split(",")):
            parts = mount.strip().split(":")
            if len(parts) != 2:
                logger.warning(f"Invalid mount format: {mount}, expected 'host:container'")
                continue
            host_path, container_path = parts
            vol_name = f"local-mount-{i}"
            volumes.append(
                client.V1Volume(
                    name=vol_name,
                    host_path=client.V1HostPathVolumeSource(path=host_path),
                )
            )
            volume_mounts.append(client.V1VolumeMount(name=vol_name, mount_path=container_path))

    k8s_job = client.V1Job(
        metadata=client.V1ObjectMeta(
            name=job_name,
            namespace=cfg.JOB_NAMESPACE,
            labels=labels,
        ),
        spec=client.V1JobSpec(
            backoff_limit=0,
            active_deadline_seconds=JOB_TIMEOUT_SECONDS,
            ttl_seconds_after_finished=3600,
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(
                    labels=labels,
                    annotations={
                        "karpenter.sh/do-not-disrupt": "true",
                    },
                ),
                spec=client.V1PodSpec(
                    restart_policy="Never",
                    service_account_name="episode-runner" if not cfg.LOCAL_DEV else None,
                    volumes=volumes,
                    tolerations=_workload_tolerations("jobs"),
                    node_selector=_workload_node_selector("jobs"),
                    containers=[
                        client.V1Container(
                            name="worker",
                            image=episode_runner_image,
                            image_pull_policy="IfNotPresent" if cfg.LOCAL_DEV else "Always",
                            security_context=client.V1SecurityContext(
                                capabilities=client.V1Capabilities(add=["PERFMON"]),
                            ),
                            env=env_vars,
                            volume_mounts=volume_mounts,
                            resources=client.V1ResourceRequirements(
                                requests={"cpu": "3", "memory": ("8Gi" if cfg.LOCAL_DEV else "16Gi")},
                                limits={"cpu": "4", "memory": ("12Gi" if cfg.LOCAL_DEV else "24Gi")},
                            ),
                        )
                    ],
                ),
            ),
        ),
    )

    try:
        batch_v1.create_namespaced_job(namespace=cfg.JOB_NAMESPACE, body=k8s_job)
    except ApiException as e:
        if e.status != 409:
            raise
        logger.info("K8s Job %s already exists for job %s", job_name, job.id)
        return job_name
    logger.info(f"Created k8s Job {job_name} for job {job.id}")
    return job_name


def presign_operation(
    operation: Literal["get", "put"],
    bucket: str,
    key: str,
    expiration: int,
    s3_client: Any,
) -> str:
    return s3_client.generate_presigned_url(
        f"{operation}_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expiration,
    )
