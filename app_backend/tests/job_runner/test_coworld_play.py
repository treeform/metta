import base64
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from coworld.types import CoworldManifest
from kubernetes import client

from metta.app_backend.job_runner import coworld_play
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.v2.models import PlaySessionId


def test_create_coworld_play_session_builds_game_proxy_job_and_service(monkeypatch) -> None:
    monkeypatch.setenv("COWORLD_PLAY_SESSION_TTL_SECONDS", "123")
    get_dispatch_config.cache_clear()
    core_v1 = MagicMock()
    batch_v1 = MagicMock()
    batch_v1.create_namespaced_job.return_value = client.V1Job(
        metadata=client.V1ObjectMeta(name="coworld-play", uid="job-uid")
    )
    monkeypatch.setattr(coworld_play, "get_coworld_play_k8s_clients", lambda: (core_v1, batch_v1))
    play_session_id = PlaySessionId.validate("ps_00000000-0000-0000-0000-000000000001")

    resource_name = coworld_play.create_coworld_play_session(
        play_session_id,
        CoworldManifest.model_validate(_manifest()),
        {"tokens": ["token-0", "token-1"]},
    )

    assert resource_name == "coworld-play-00000000000000000000000000000001"
    job = batch_v1.create_namespaced_job.call_args.kwargs["body"]
    assert job.metadata.name == resource_name
    assert job.metadata.labels["app"] == "coworld-hosted-play"
    assert "job-id" not in job.metadata.labels
    assert job.spec.active_deadline_seconds == 123
    pod_spec = job.spec.template.spec
    assert [container.name for container in pod_spec.containers] == ["game", "proxy"]
    game = pod_spec.containers[0]
    assert game.image == "paintarena:latest"
    assert game.command == ["python"]
    assert game.args == ["/app/server.py"]
    game_env = {env.name: env.value for env in game.env}
    assert game_env["COGAME_CONFIG_URI"] == "file:///coworld/config/config.json"
    assert game_env["COGAME_RESULTS_URI"] == "file:///coworld/out/results.json"
    assert game_env["COGAME_SAVE_REPLAY_URI"] == "file:///coworld/out/replay.json"
    proxy = pod_spec.containers[1]
    assert proxy.image == "public.ecr.aws/docker/library/python:3.12-slim"
    assert proxy.args == ["/coworld/config/coworld_play_proxy.py"]
    proxy_env = {env.name: env.value for env in proxy.env}
    assert proxy_env == {
        "COWORLD_PROXY_LISTEN_PORT": "8081",
        "COWORLD_PROXY_TARGET_HOST": "127.0.0.1",
        "COWORLD_PROXY_TARGET_PORT": "8080",
    }
    assert proxy.readiness_probe.http_get.path == "/healthz"
    assert proxy.readiness_probe.http_get.port == 8081

    config_map = core_v1.create_namespaced_config_map.call_args.kwargs["body"]
    assert config_map.metadata.name == resource_name
    assert json.loads(config_map.data["config.json"]) == {"tokens": ["token-0", "token-1"]}
    assert "coworld_play_proxy.py" in config_map.data
    service = core_v1.create_namespaced_service.call_args.kwargs["body"]
    assert service.metadata.name == resource_name
    assert service.spec.selector["coworld-play-session"] == resource_name
    assert service.spec.ports[0].port == 8080
    assert service.spec.ports[0].target_port == 8081


def test_coworld_play_proxy_target_points_at_service_proxy(monkeypatch) -> None:
    monkeypatch.setenv("JOB_NAMESPACE", "games")
    get_dispatch_config.cache_clear()
    monkeypatch.setattr(
        coworld_play,
        "get_coworld_replay_proxy_request_config",
        lambda: ("https://cluster.example.com", "/tmp/ca.crt", {"Authorization": "Bearer token"}),
    )

    target, ca_path, headers = coworld_play.coworld_play_proxy_target(
        "coworld-play-resource", "clients/player", "ws", "slot=0&token=token-0"
    )

    prefix = "wss://cluster.example.com/api/v1/namespaces/games/services/coworld-play-resource:8080/proxy/"
    assert target.startswith(prefix)
    assert "?" not in target
    encoded_path = target.removeprefix(prefix)
    assert encoded_path.startswith("__coworld_proxy/")
    encoded = encoded_path.removeprefix("__coworld_proxy/")
    assert base64.urlsafe_b64decode(f"{encoded}{'=' * (-len(encoded) % 4)}").decode() == (
        "/clients/player?slot=0&token=token-0"
    )
    assert ca_path == "/tmp/ca.crt"
    assert headers == {"Authorization": "Bearer token"}


def test_coworld_play_proxy_ws_url_converts_public_proxy_origin(monkeypatch) -> None:
    monkeypatch.setenv("STATS_SERVER_URI", "https://stats.example.com")
    get_dispatch_config.cache_clear()
    play_session_id = PlaySessionId.validate("ps_00000000-0000-0000-0000-000000000001")

    assert coworld_play.coworld_play_proxy_ws_url(play_session_id, "player") == (
        "wss://stats.example.com/v2/coworlds/play/session/ps_00000000-0000-0000-0000-000000000001/proxy/player"
    )

    monkeypatch.setenv("STATS_SERVER_URI", "http://stats.example.com")
    get_dispatch_config.cache_clear()

    assert coworld_play.coworld_play_proxy_ws_url(play_session_id, "global") == (
        "ws://stats.example.com/v2/coworlds/play/session/ps_00000000-0000-0000-0000-000000000001/proxy/global"
    )


def test_coworld_play_runtime_status_ready_when_endpoint_exists(monkeypatch) -> None:
    monkeypatch.setenv("JOB_NAMESPACE", "games")
    get_dispatch_config.cache_clear()
    core_v1 = MagicMock()
    batch_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.return_value = SimpleNamespace(
        items=[SimpleNamespace(subsets=[SimpleNamespace(addresses=[object()], ports=[object()])])]
    )
    batch_v1.list_namespaced_job.return_value = client.V1JobList(items=[])
    monkeypatch.setattr(coworld_play, "get_coworld_play_k8s_clients", lambda: (core_v1, batch_v1))

    assert coworld_play.coworld_play_runtime_status("coworld-play-resource") == "ready"
    batch_v1.list_namespaced_job.assert_not_called()


def test_coworld_play_runtime_status_ended_when_job_finished(monkeypatch) -> None:
    monkeypatch.setenv("JOB_NAMESPACE", "games")
    get_dispatch_config.cache_clear()
    core_v1 = MagicMock()
    batch_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.return_value = client.V1EndpointsList(items=[])
    batch_v1.list_namespaced_job.return_value = client.V1JobList(
        items=[client.V1Job(status=client.V1JobStatus(succeeded=1))]
    )
    monkeypatch.setattr(coworld_play, "get_coworld_play_k8s_clients", lambda: (core_v1, batch_v1))

    assert coworld_play.coworld_play_runtime_status("coworld-play-resource") == "ended"


def test_coworld_play_runtime_status_ended_when_job_is_gone(monkeypatch) -> None:
    monkeypatch.setenv("JOB_NAMESPACE", "games")
    get_dispatch_config.cache_clear()
    core_v1 = MagicMock()
    batch_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.return_value = client.V1EndpointsList(items=[])
    batch_v1.list_namespaced_job.return_value = client.V1JobList(items=[])
    monkeypatch.setattr(coworld_play, "get_coworld_play_k8s_clients", lambda: (core_v1, batch_v1))

    assert coworld_play.coworld_play_runtime_status("coworld-play-resource") == "ended"


def test_coworld_play_runtime_status_starting_when_job_has_no_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("JOB_NAMESPACE", "games")
    get_dispatch_config.cache_clear()
    core_v1 = MagicMock()
    batch_v1 = MagicMock()
    core_v1.list_namespaced_endpoints.return_value = client.V1EndpointsList(items=[])
    batch_v1.list_namespaced_job.return_value = client.V1JobList(
        items=[client.V1Job(status=client.V1JobStatus(active=1))]
    )
    monkeypatch.setattr(coworld_play, "get_coworld_play_k8s_clients", lambda: (core_v1, batch_v1))

    assert coworld_play.coworld_play_runtime_status("coworld-play-resource") == "starting"


def _manifest() -> dict[str, object]:
    return {
        "game": {
            "name": "paintarena",
            "version": "0.1.0",
            "description": "Paintarena",
            "owner": "cogames@softmax.com",
            "runnable": {
                "type": "game",
                "image": "paintarena:latest",
                "run": ["python", "/app/server.py"],
            },
            "config_schema": {
                "type": "object",
                "required": ["tokens"],
                "properties": {"tokens": {"type": "array", "items": {"type": "string"}}},
            },
            "results_schema": {"type": "object"},
            "protocols": {
                "player": {"type": "uri", "value": "https://example.com/player.md"},
                "global": {"type": "uri", "value": "https://example.com/global.md"},
            },
        },
        "player": [
            {
                "id": "painter",
                "name": "Painter",
                "description": "Paints",
                "type": "player",
                "image": "painter:latest",
            }
        ],
        "variants": [{"id": "default", "name": "Default", "description": "Default", "game_config": {}}],
        "certification": {"game_config": {}, "players": [{"player_id": "painter"}]},
    }
