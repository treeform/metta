from __future__ import annotations

import json
import logging
import time
from base64 import urlsafe_b64encode
from importlib.resources import files
from typing import Literal, cast
from urllib.parse import quote

from coworld.runner.runner import CONTAINER_WORKDIR
from coworld.types import CoworldManifest
from kubernetes import client
from kubernetes.client.rest import ApiException  # type: ignore[attr-defined]

from metta.app_backend.job_runner.config import LABEL_APP, get_dispatch_config
from metta.app_backend.job_runner.dispatcher import (
    _command_args,
    _create_or_keep_resource,
    _create_or_read_job,
    _env_var,
    _workload_node_selector,
    _workload_tolerations,
    get_coworld_play_k8s_clients,
    get_coworld_replay_proxy_request_config,
)
from metta.app_backend.v2.models import PlaySessionId

logger = logging.getLogger(__name__)
COWORLD_PLAY_APP_LABEL = "coworld-hosted-play"
COWORLD_PLAY_PROXY_PORT = 8081
ENCODED_PATH_PREFIX = "__coworld_proxy"
CoworldPlayRuntimeStatus = Literal["starting", "ready", "ended"]


def coworld_play_resource_name(play_session_id: PlaySessionId) -> str:
    return f"coworld-play-{str(play_session_id).removeprefix('ps_').replace('-', '')}"


def coworld_play_proxy_base_url(play_session_id: PlaySessionId) -> str:
    cfg = get_dispatch_config()
    if not cfg.STATS_SERVER_URI:
        raise ValueError("STATS_SERVER_URI must be set to create Coworld play sessions")
    return f"{cfg.STATS_SERVER_URI.rstrip('/')}/v2/coworlds/play/session/{play_session_id}/proxy"


def coworld_play_proxy_url(play_session_id: PlaySessionId, path: str) -> str:
    return f"{coworld_play_proxy_base_url(play_session_id)}/{path.lstrip('/')}"


def coworld_play_proxy_ws_url(play_session_id: PlaySessionId, path: str) -> str:
    url = coworld_play_proxy_url(play_session_id, path)
    if url.startswith("https://"):
        return f"wss://{url.removeprefix('https://')}"
    if url.startswith("http://"):
        return f"ws://{url.removeprefix('http://')}"
    return url


def coworld_play_proxy_target(
    resource_name: str, path: str, protocol: Literal["http", "ws"], query: str = ""
) -> tuple[str, str | None, dict[str, str]]:
    cluster_url, ca_path, headers = get_coworld_replay_proxy_request_config()
    if protocol == "ws":
        if cluster_url.startswith("https://"):
            cluster_url = f"wss://{cluster_url.removeprefix('https://')}"
        elif cluster_url.startswith("http://"):
            cluster_url = f"ws://{cluster_url.removeprefix('http://')}"
    service = quote(f"{resource_name}:8080", safe=":")
    service_path = _encoded_proxy_path(path, query)
    cfg = get_dispatch_config()
    return (
        f"{cluster_url}/api/v1/namespaces/{cfg.JOB_NAMESPACE}/services/{service}/proxy/{service_path}",
        ca_path,
        headers,
    )


def _encoded_proxy_path(path: str, query: str) -> str:
    target_path = f"/{path.lstrip('/')}"
    if query:
        target_path = f"{target_path}?{query}"
    encoded = urlsafe_b64encode(target_path.encode()).decode().rstrip("=")
    return f"{ENCODED_PATH_PREFIX}/{encoded}"


def coworld_play_runtime_status(resource_name: str) -> CoworldPlayRuntimeStatus:
    cfg = get_dispatch_config()
    core_v1, batch_v1 = get_coworld_play_k8s_clients()
    endpoints = core_v1.list_namespaced_endpoints(
        namespace=cfg.JOB_NAMESPACE,
        field_selector=f"metadata.name={resource_name}",
    )
    if any(
        bool(subset.addresses) and bool(subset.ports)
        for endpoint in endpoints.items or []
        for subset in endpoint.subsets or []
    ):
        return "ready"

    jobs = batch_v1.list_namespaced_job(
        namespace=cfg.JOB_NAMESPACE,
        field_selector=f"metadata.name={resource_name}",
    )
    if not jobs.items:
        return "ended"
    job_status = jobs.items[0].status
    if job_status is not None and ((job_status.succeeded or 0) > 0 or (job_status.failed or 0) > 0):
        return "ended"
    return "starting"


def coworld_play_session_ready(resource_name: str, timeout_seconds: float | None = None) -> bool:
    cfg = get_dispatch_config()
    timeout = cfg.COWORLD_REPLAY_SESSION_READY_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    deadline = time.monotonic() + timeout

    while True:
        runtime_status = coworld_play_runtime_status(resource_name)
        if runtime_status == "ready":
            return True
        if runtime_status == "ended":
            return False

        remaining_seconds = deadline - time.monotonic()
        if remaining_seconds <= 0:
            logger.warning("Coworld play session %s did not become ready within %.1fs", resource_name, timeout)
            return False
        time.sleep(min(0.5, remaining_seconds))


def create_coworld_play_session(
    play_session_id: PlaySessionId,
    manifest: CoworldManifest,
    game_config: dict[str, object],
) -> str:
    cfg = get_dispatch_config()
    core_v1, batch_v1 = get_coworld_play_k8s_clients()
    name = coworld_play_resource_name(play_session_id)
    labels = {
        LABEL_APP: COWORLD_PLAY_APP_LABEL,
        "coworld-component": "hosted-play",
        "coworld-play-session": name,
    }
    game_runnable = manifest.game.runnable
    game_command, game_args = _command_args(list(game_runnable.run))

    game = client.V1Container(
        name="game",
        image=game_runnable.image,
        image_pull_policy="IfNotPresent" if cfg.LOCAL_DEV else "Always",
        command=game_command,
        args=game_args,
        env=[
            *[_env_var(key, value) for key, value in game_runnable.env.items()],
            _env_var("COGAME_CONFIG_URI", f"file://{CONTAINER_WORKDIR}/config/config.json"),
            _env_var("COGAME_RESULTS_URI", f"file://{CONTAINER_WORKDIR}/out/results.json"),
            _env_var("COGAME_SAVE_REPLAY_URI", f"file://{CONTAINER_WORKDIR}/out/replay.json"),
        ],
        ports=[client.V1ContainerPort(container_port=8080, name="http")],
        volume_mounts=[
            client.V1VolumeMount(name="coworld-config", mount_path=f"{CONTAINER_WORKDIR}/config", read_only=True),
            client.V1VolumeMount(name="coworld-output", mount_path=f"{CONTAINER_WORKDIR}/out"),
        ],
    )
    proxy = client.V1Container(
        name="proxy",
        image=cfg.COWORLD_PLAY_PROXY_IMAGE,
        image_pull_policy="IfNotPresent",
        command=["python"],
        args=[f"{CONTAINER_WORKDIR}/config/coworld_play_proxy.py"],
        env=[
            _env_var("COWORLD_PROXY_LISTEN_PORT", str(COWORLD_PLAY_PROXY_PORT)),
            _env_var("COWORLD_PROXY_TARGET_HOST", "127.0.0.1"),
            _env_var("COWORLD_PROXY_TARGET_PORT", "8080"),
        ],
        ports=[client.V1ContainerPort(container_port=COWORLD_PLAY_PROXY_PORT, name="proxy")],
        readiness_probe=client.V1Probe(
            http_get=client.V1HTTPGetAction(path="/healthz", port=COWORLD_PLAY_PROXY_PORT),
            period_seconds=1,
            failure_threshold=3,
        ),
        volume_mounts=[
            client.V1VolumeMount(name="coworld-config", mount_path=f"{CONTAINER_WORKDIR}/config", read_only=True),
        ],
    )

    job = client.V1Job(
        metadata=client.V1ObjectMeta(name=name, namespace=cfg.JOB_NAMESPACE, labels=labels),
        spec=client.V1JobSpec(
            backoff_limit=0,
            active_deadline_seconds=cfg.COWORLD_PLAY_SESSION_TTL_SECONDS,
            ttl_seconds_after_finished=3600,
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(labels=labels, annotations={"karpenter.sh/do-not-disrupt": "true"}),
                spec=client.V1PodSpec(
                    restart_policy="Never",
                    service_account_name="episode-runner",
                    volumes=[
                        client.V1Volume(
                            name="coworld-config",
                            config_map=client.V1ConfigMapVolumeSource(name=name),
                        ),
                        client.V1Volume(name="coworld-output", empty_dir=client.V1EmptyDirVolumeSource()),
                    ],
                    tolerations=_workload_tolerations(cfg.COWORLD_WORKLOAD_TYPE),
                    node_selector=_workload_node_selector(cfg.COWORLD_WORKLOAD_TYPE),
                    containers=[game, proxy],
                ),
            ),
        ),
    )
    created_job = _create_or_read_job(batch_v1, namespace=cfg.JOB_NAMESPACE, body=job)
    owner_references = [
        client.V1OwnerReference(
            api_version="batch/v1",
            kind="Job",
            name=name,
            uid=cast(str, cast(client.V1ObjectMeta, created_job.metadata).uid),
        )
    ]
    config_map = client.V1ConfigMap(
        metadata=client.V1ObjectMeta(
            name=name,
            namespace=cfg.JOB_NAMESPACE,
            labels=labels,
            owner_references=owner_references,
        ),
        data={
            "config.json": json.dumps(game_config, indent=2),
            "coworld_play_proxy.py": files("metta.app_backend.job_runner")
            .joinpath("coworld_play_proxy.py")
            .read_text(),
        },
    )
    service = client.V1Service(
        metadata=client.V1ObjectMeta(
            name=name,
            namespace=cfg.JOB_NAMESPACE,
            labels=labels,
            owner_references=owner_references,
        ),
        spec=client.V1ServiceSpec(
            selector=labels,
            ports=[client.V1ServicePort(name="http", port=8080, target_port=COWORLD_PLAY_PROXY_PORT)],
        ),
    )
    _create_or_keep_resource(core_v1.create_namespaced_config_map, namespace=cfg.JOB_NAMESPACE, body=config_map)
    _create_or_keep_resource(core_v1.create_namespaced_service, namespace=cfg.JOB_NAMESPACE, body=service)
    logger.info("Created coworld play session %s", name)
    return name


def terminate_coworld_play_session(resource_name: str) -> None:
    cfg = get_dispatch_config()
    core_v1, batch_v1 = get_coworld_play_k8s_clients()
    for delete_fn in (
        core_v1.delete_namespaced_service,
        core_v1.delete_namespaced_config_map,
        batch_v1.delete_namespaced_job,
    ):
        try:
            delete_fn(name=resource_name, namespace=cfg.JOB_NAMESPACE)
        except ApiException as e:
            if e.status != 404:
                raise
