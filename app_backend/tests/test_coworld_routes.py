from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from coworld.types import CoworldManifest
from fastapi.testclient import TestClient
from httpx import Response
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.routes.coworld_routes import MAX_COWORLD_MANIFEST_SIZE_BYTES
from metta.app_backend.test_support.client_adapter import get_user_headers
from metta.app_backend.v2.models import Coworld

pytestmark = pytest.mark.asyncio


async def test_coworld_upload_persists_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest()

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"].startswith("cow_")
    assert body["name"] == "paintarena"
    assert body["version"] == "0.1.0"
    assert body["manifest"] == manifest
    assert body["manifest_hash"].startswith("sha256:")
    assert body["size_bytes"] > 0

    async with db_session() as session:
        coworld = (await session.execute(select(Coworld))).scalar_one()
    assert coworld.coworld_id == body["id"]
    assert coworld.user_id == "regular@example.com"
    assert coworld.manifest == manifest


async def test_coworld_upload_is_idempotent_for_same_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    first = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    second = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


async def test_coworld_manifest_can_be_downloaded_without_auth(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    upload = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    coworld_id = upload.json()["id"]

    response = test_client.get(f"/v2/coworlds/{coworld_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == coworld_id
    assert body["manifest"] == _manifest()


async def test_coworld_manifest_download_rewrites_softmax_images_to_public_uris(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    async with db_session() as session:
        game_image = ContainerImage(
            user_id="regular@example.com",
            name="paintarena",
            version=1,
            ecr_repository="cogames/user/paintarena",
            ecr_tag="v1",
            image_digest="sha256:digest",
            public_image_uri="public.ecr.aws/softmax/cogames/user/paintarena@sha256:public-game",
            status=ContainerImageStatus.READY,
        )
        player_image = ContainerImage(
            user_id="regular@example.com",
            name="player",
            version=1,
            ecr_repository="cogames/user/player",
            ecr_tag="v1",
            image_digest="sha256:digest",
            public_image_uri="public.ecr.aws/softmax/cogames/user/player@sha256:public-player",
            status=ContainerImageStatus.READY,
        )
        session.add(game_image)
        session.add(player_image)
        await session.commit()
        await session.refresh(game_image)
        await session.refresh(player_image)

    upload = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _stored_manifest(game_image.container_image_id, player_image.container_image_id)},
        headers=regular_headers,
    )
    coworld_id = upload.json()["id"]

    response = test_client.get(f"/v2/coworlds/{coworld_id}")

    assert response.status_code == 200
    manifest = response.json()["manifest"]
    assert manifest["game"]["runnable"]["image"] == "public.ecr.aws/softmax/cogames/user/paintarena@sha256:public-game"
    assert manifest["game"]["runnable"]["env"]["HELPER_IMAGE"] == (
        "public.ecr.aws/softmax/cogames/user/player@sha256:public-player"
    )
    assert manifest["player"][0]["image"] == "public.ecr.aws/softmax/cogames/user/player@sha256:public-player"


async def test_coworld_manifest_download_leaves_images_without_public_uri_unresolved(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    async with db_session() as session:
        game_image = ContainerImage(
            user_id="regular@example.com",
            name="paintarena",
            version=1,
            ecr_repository="cogames/user/paintarena",
            ecr_tag="v1",
            image_digest="sha256:digest",
            status=ContainerImageStatus.READY,
        )
        player_image = ContainerImage(
            user_id="regular@example.com",
            name="player",
            version=1,
            ecr_repository="cogames/user/player",
            ecr_tag="v1",
            image_digest="sha256:digest",
            public_image_uri="public.ecr.aws/softmax/cogames/user/player@sha256:public-player",
            status=ContainerImageStatus.READY,
        )
        session.add(game_image)
        session.add(player_image)
        await session.commit()
        await session.refresh(game_image)
        await session.refresh(player_image)

    upload = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _stored_manifest(game_image.container_image_id, player_image.container_image_id)},
        headers=regular_headers,
    )
    coworld_id = upload.json()["id"]

    response = test_client.get(f"/v2/coworlds/{coworld_id}")

    assert response.status_code == 200
    manifest = response.json()["manifest"]
    assert manifest["game"]["runnable"]["image"] == str(game_image.container_image_id)
    assert manifest["game"]["runnable"]["env"]["HELPER_IMAGE"] == (
        "public.ecr.aws/softmax/cogames/user/player@sha256:public-player"
    )
    assert manifest["player"][0]["image"] == "public.ecr.aws/softmax/cogames/user/player@sha256:public-player"


async def test_coworld_upload_rejects_image_ids_not_owned_by_user(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    async with db_session() as session:
        game_image = ContainerImage(
            user_id="other@example.com",
            name="paintarena",
            version=1,
            ecr_repository="cogames/other/paintarena",
            ecr_tag="v1",
            image_digest="sha256:digest",
            status=ContainerImageStatus.READY,
        )
        player_image = ContainerImage(
            user_id="other@example.com",
            name="player",
            version=1,
            ecr_repository="cogames/other/player",
            ecr_tag="v1",
            image_digest="sha256:digest",
            status=ContainerImageStatus.READY,
        )
        session.add(game_image)
        session.add(player_image)
        await session.commit()
        await session.refresh(game_image)
        await session.refresh(player_image)

    response = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _stored_manifest(game_image.container_image_id, player_image.container_image_id)},
        headers=regular_headers,
    )

    assert response.status_code == 400
    assert "not owned by user or do not exist" in response.json()["detail"]


async def test_coworld_upload_rejects_invalid_manifest_metadata(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    response = test_client.post("/v2/coworlds/upload", json={"manifest": {"game": {}}}, headers=regular_headers)

    assert response.status_code == 422
    assert any(detail["loc"][-1] == "name" for detail in response.json()["detail"])


async def test_coworld_upload_rejects_schema_invalid_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest()
    manifest.pop("player")

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 422


async def test_coworld_upload_rejects_protocol_doc_paths(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest()
    game = manifest["game"]
    assert isinstance(game, dict)
    game["protocols"] = {
        "player": {"type": "uri", "value": "game/docs/player.md"},
        "global": {"type": "uri", "value": "https://example.com/global.md"},
    }

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 422
    assert "protocols" in response.text


async def test_coworld_upload_rejects_oversized_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest()
    game = manifest["game"]
    assert isinstance(game, dict)
    game["description"] = "x" * MAX_COWORLD_MANIFEST_SIZE_BYTES

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 413
    assert "Coworld manifest too large" in response.json()["detail"]


async def test_coworld_list_returns_owned_worlds_newest_first_with_pagination(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    created_at = datetime(2026, 5, 8, tzinfo=UTC)
    old = await _insert_coworld(
        user_id="regular@example.com",
        name="old-world",
        version="0.1.0",
        created_at=created_at,
    )
    newest = await _insert_coworld(
        user_id="regular@example.com",
        name="new-world",
        version="0.2.0",
        created_at=created_at + timedelta(minutes=2),
    )
    await _insert_coworld(
        user_id="other@example.com",
        name="other-world",
        version="0.1.0",
        created_at=created_at + timedelta(minutes=3),
    )
    middle = await _insert_coworld(
        user_id="regular@example.com",
        name="middle-world",
        version="0.1.0",
        created_at=created_at + timedelta(minutes=1),
    )

    response = test_client.get("/v2/coworlds?limit=2&offset=0", headers=regular_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [newest.coworld_id, middle.coworld_id]

    second_page = test_client.get("/v2/coworlds?limit=2&offset=2", headers=regular_headers)

    assert second_page.status_code == 200
    assert [row["id"] for row in second_page.json()] == [old.coworld_id]


async def test_coworld_list_returns_all_worlds_for_softmax_team_by_default(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    created_at = datetime(2026, 5, 8, tzinfo=UTC)
    regular = await _insert_coworld(
        user_id="regular@example.com",
        name="regular-world",
        created_at=created_at,
    )
    softmax = await _insert_coworld(
        user_id="debug_user_id",
        name="softmax-world",
        created_at=created_at + timedelta(minutes=1),
    )
    other = await _insert_coworld(
        user_id="other@example.com",
        name="other-world",
        created_at=created_at + timedelta(minutes=2),
    )

    response = test_client.get("/v2/coworlds?limit=10", headers=softmax_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [other.coworld_id, softmax.coworld_id, regular.coworld_id]


async def test_coworld_list_mine_filters_softmax_team_to_owned_worlds(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    await _insert_coworld(user_id="other@example.com", name="other-world")
    softmax = await _insert_coworld(user_id="debug_user_id", name="softmax-world")

    response = test_client.get("/v2/coworlds?mine=true", headers=softmax_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [softmax.coworld_id]


async def test_coworld_detail_returns_owned_world(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    coworld = await _insert_coworld(user_id="regular@example.com", name="detail-world")

    response = test_client.get(f"/v2/coworlds/{coworld.coworld_id}", headers=regular_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == coworld.coworld_id
    assert body["name"] == "detail-world"
    assert body["manifest"] == coworld.manifest


async def test_coworld_detail_is_public(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    coworld = await _insert_coworld(user_id="other@example.com", name="other-world")

    response = test_client.get(f"/v2/coworlds/{coworld.coworld_id}", headers=regular_headers)

    assert response.status_code == 200
    assert response.json()["id"] == coworld.coworld_id


async def test_coworld_player_token_lists_owner_worlds(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    await _insert_coworld(user_id="regular@example.com", name="regular-world")
    player = test_client.post("/players", json={"name": "world-owner"}, headers=regular_headers)
    assert player.status_code == 200
    credential = test_client.post(
        f"/players/{player.json()['id']}/credentials",
        json={"name": "world-owner-cli"},
        headers=regular_headers,
    )
    assert credential.status_code == 200

    response = test_client.get(
        "/v2/coworlds",
        headers={"X-Auth-Token": credential.json()["token"]},
    )

    assert response.status_code == 200
    assert [row["name"] for row in response.json()] == ["regular-world"]


async def test_coworld_list_is_scoped_to_authenticated_user(test_client: TestClient) -> None:
    await _insert_coworld(user_id="regular@example.com", name="regular-world")
    await _insert_coworld(user_id="fresh.user@example.com", name="fresh-world")
    headers = get_user_headers(
        AuthContext(id="fresh.user@example.com", email="fresh.user@example.com", is_softmax_team_member=False)
    )

    response = test_client.get("/v2/coworlds", headers=headers)

    assert response.status_code == 200
    assert [row["name"] for row in response.json()] == ["fresh-world"]


async def test_coworld_replay_session_dispatches_for_coworld(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    upload_resp = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    assert upload_resp.status_code == 200
    coworld_id = upload_resp.json()["id"]

    dispatched: list[tuple[CoworldManifest, str]] = []

    def _create_session(manifest: CoworldManifest, replay_uri: str) -> str:
        dispatched.append((manifest, replay_uri))
        return "https://viewer.example.com/replay"

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.create_coworld_replay_session", _create_session)

    response = test_client.post(
        "/v2/coworlds/replays/session",
        json={"coworld_id": coworld_id, "replay_uri": "https://storage.example.com/replays/game1.json.gz"},
        headers=softmax_headers,
    )

    assert response.status_code == 200
    assert response.json() == {"viewer_url": "https://viewer.example.com/replay"}
    assert len(dispatched) == 1
    assert dispatched[0][0].game.name == "paintarena"
    assert dispatched[0][1] == "https://storage.example.com/replays/game1.json.gz"


async def test_coworld_replay_session_resolves_stored_image_ids_for_runner(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    async with db_session() as session:
        game_image = ContainerImage(
            user_id="regular@example.com",
            name="paintarena",
            version=1,
            ecr_repository="cogames/user/paintarena",
            ecr_tag="v1",
            image_digest="sha256:game",
            status=ContainerImageStatus.READY,
        )
        player_image = ContainerImage(
            user_id="regular@example.com",
            name="player",
            version=1,
            ecr_repository="cogames/user/player",
            ecr_tag="v1",
            image_digest="sha256:player",
            status=ContainerImageStatus.READY,
        )
        session.add(game_image)
        session.add(player_image)
        await session.commit()
        await session.refresh(game_image)
        await session.refresh(player_image)

    upload_resp = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _stored_manifest(game_image.container_image_id, player_image.container_image_id)},
        headers=regular_headers,
    )
    assert upload_resp.status_code == 200
    coworld_id = upload_resp.json()["id"]

    ensured_repositories: list[str] = []
    dispatched: list[CoworldManifest] = []
    monkeypatch.setattr(
        "metta.app_backend.coworld.manifest_images._artifacts_registry",
        lambda: "123456789012.dkr.ecr.us-east-1.amazonaws.com",
    )
    monkeypatch.setattr(
        "metta.app_backend.coworld.manifest_images.ensure_ecr_pull_policy",
        lambda repository: ensured_repositories.append(repository),
    )

    def _create_session(manifest: CoworldManifest, replay_uri: str) -> str:
        dispatched.append(manifest)
        return "https://viewer.example.com/replay"

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.create_coworld_replay_session", _create_session)

    response = test_client.post(
        "/v2/coworlds/replays/session",
        json={"coworld_id": coworld_id, "replay_uri": "https://storage.example.com/replays/game1.json.gz"},
        headers=softmax_headers,
    )

    assert response.status_code == 200
    assert len(dispatched) == 1
    manifest = dispatched[0]
    assert (
        manifest.game.runnable.image
        == "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/user/paintarena@sha256:game"
    )
    assert manifest.game.runnable.env["HELPER_IMAGE"] == (
        "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/user/player@sha256:player"
    )
    assert [player.image for player in manifest.player] == [
        "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/user/player@sha256:player"
    ]
    assert set(ensured_repositories) == {"cogames/user/paintarena", "cogames/user/player"}


async def test_coworld_replay_proxy_forwards_http_to_replay_service(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    session_id = uuid4()
    captured: dict[str, object] = {}

    def _proxy_target(proxied_session_id, path: str, protocol: str):
        captured["target"] = (proxied_session_id, path, protocol)
        return f"https://cluster.example.com/proxy/{path}", "/tmp/ca.crt", {"Authorization": "Bearer token"}

    class FakeAsyncClient:
        def __init__(self, *, verify):
            captured["verify"] = verify

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url: str, *, headers: dict[str, str]):
            captured["request"] = (url, headers)
            return Response(200, content=b"<html>ok</html>", headers={"Content-Type": "text/html"})

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_replay_proxy_target", _proxy_target)
    monkeypatch.setattr(
        "metta.app_backend.routes.coworld_routes.coworld_replay_session_ready",
        lambda _session_id: True,
    )
    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.httpx.AsyncClient", FakeAsyncClient)

    response = test_client.get(f"/v2/coworlds/replays/sessions/{session_id}/proxy/clients/replay?speed=2")

    assert response.status_code == 200
    assert response.text == "<html>ok</html>"
    assert response.headers["content-type"] == "text/html"
    assert captured["target"] == (session_id, "clients/replay", "http")
    assert captured["verify"] == "/tmp/ca.crt"
    assert captured["request"] == (
        "https://cluster.example.com/proxy/clients/replay?speed=2",
        {"Authorization": "Bearer token"},
    )


async def test_coworld_replay_proxy_wait_timeout_returns_retryable_503(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    session_id = uuid4()

    monkeypatch.setattr(
        "metta.app_backend.routes.coworld_routes.coworld_replay_session_ready",
        lambda _session_id: False,
    )

    response = test_client.get(f"/v2/coworlds/replays/sessions/{session_id}/proxy/clients/replay")

    assert response.status_code == 503
    assert response.text == "Replay session is still starting"
    assert response.headers["retry-after"] == "2"


async def _insert_coworld(
    *,
    user_id: str,
    name: str,
    version: str = "0.1.0",
    created_at: datetime | None = None,
) -> Coworld:
    manifest = _manifest(name=name, version=version)
    coworld = Coworld(
        user_id=user_id,
        name=name,
        version=version,
        manifest=manifest,
        manifest_hash=f"sha256:{user_id}:{name}:{version}",
        size_bytes=123,
        created_at=created_at or datetime.now(UTC),
    )
    async with db_session() as session:
        session.add(coworld)
        await session.commit()
        await session.refresh(coworld)
    return coworld


def _manifest(name: str = "paintarena", version: str = "0.1.0") -> dict[str, object]:
    return {
        "$schema": "../../coworld_manifest_schema.json",
        "game": {
            "name": name,
            "version": version,
            "description": "Paintarena test manifest",
            "owner": "cogames@softmax.com",
            "runnable": {
                "type": "game",
                "image": "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/user/paintarena@sha256:digest",
            },
            "config_schema": {
                "type": "object",
                "required": ["tokens"],
                "properties": {"tokens": {"type": "array", "items": {"type": "string"}}},
            },
            "results_schema": {
                "type": "object",
                "required": ["scores"],
                "properties": {"scores": {"type": "array", "items": {"type": "number"}}},
            },
            "protocols": {
                "player": {"type": "uri", "value": "https://example.com/player.md"},
                "global": {"type": "uri", "value": "https://example.com/global.md"},
            },
        },
        "player": [
            {
                "id": "sweep-painter",
                "name": "Sweep Painter",
                "description": "Paints tiles",
                "type": "player",
                "image": "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/user/player@sha256:digest",
            }
        ],
        "variants": [{"id": "default", "name": "Default", "description": "Default test variant", "game_config": {}}],
        "certification": {"game_config": {}, "players": [{"player_id": "sweep-painter"}]},
    }


def _stored_manifest(game_image_id: str, player_image_id: str) -> dict[str, object]:
    name = "paintarena"
    version = "0.1.0"
    manifest = _manifest(name=name, version=version)
    game = manifest["game"]
    assert isinstance(game, dict)
    runnable = game["runnable"]
    assert isinstance(runnable, dict)
    runnable["image"] = game_image_id
    runnable["env"] = {"HELPER_IMAGE": player_image_id}
    players = manifest["player"]
    assert isinstance(players, list)
    player = players[0]
    assert isinstance(player, dict)
    player["image"] = player_image_id
    return manifest
