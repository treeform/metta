import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from coworld.types import CoworldManifest
from fastapi.testclient import TestClient
from httpx import Response
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.routes.coworld_routes import MAX_COWORLD_MANIFEST_SIZE_BYTES, _proxy_websocket_until_done
from metta.app_backend.test_support.client_adapter import get_user_headers
from metta.app_backend.v2.models import Coworld, CoworldPlaySession

pytestmark = pytest.mark.asyncio


def _url_without_query(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


def _query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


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
    assert body["canonical"] is True
    assert body["manifest"] == manifest
    assert body["manifest_hash"].startswith("sha256:")
    assert body["size_bytes"] > 0

    async with db_session() as session:
        coworld = (await session.execute(select(Coworld))).scalar_one()
    assert coworld.coworld_id == body["id"]
    assert coworld.user_id == "regular@example.com"
    assert coworld.manifest == manifest
    assert coworld.canonical is True


async def test_coworld_upload_is_idempotent_for_same_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    first = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    second = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


async def test_coworld_upload_rejects_equivalent_version_for_existing_name(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    first = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _manifest(version="0.1.6")},
        headers=regular_headers,
    )
    assert first.status_code == 200
    other_headers = get_user_headers(
        AuthContext(id="other@example.com", email="other@example.com", is_softmax_team_member=False)
    )

    second = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _manifest(version="v0.1.6")},
        headers=other_headers,
    )

    assert second.status_code == 409
    assert second.json()["detail"] == "Coworld paintarena:0.1.6 already exists for equivalent version 0.1.6"


async def test_coworld_upload_marks_greatest_version_canonical(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    name = f"canonical-upload-{uuid4().hex}"

    first = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _manifest(name=name, version="0.1.6")},
        headers=regular_headers,
    )
    older = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _manifest(name=name, version="0.1.5")},
        headers=regular_headers,
    )
    newer = test_client.post(
        "/v2/coworlds/upload",
        json={"manifest": _manifest(name=name, version="0.1.7")},
        headers=regular_headers,
    )

    assert first.status_code == 200
    assert older.status_code == 200
    assert newer.status_code == 200
    assert first.json()["canonical"] is True
    assert older.json()["canonical"] is False
    assert newer.json()["canonical"] is True

    async with db_session() as session:
        rows = (await session.execute(select(Coworld).where(Coworld.name == name))).scalars().all()

    assert {row.version: row.canonical for row in rows} == {
        "0.1.5": False,
        "0.1.6": False,
        "0.1.7": True,
    }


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


async def test_coworld_upload_rejects_invalid_semantic_version(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest(version="not-a-version")

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 422
    assert "Invalid version" in response.text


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


async def test_coworld_list_returns_uploaded_worlds_newest_first_with_pagination(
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
    other = await _insert_coworld(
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
    assert [row["id"] for row in response.json()] == [other.coworld_id, newest.coworld_id]

    second_page = test_client.get("/v2/coworlds?limit=2&offset=2", headers=regular_headers)

    assert second_page.status_code == 200
    assert [row["id"] for row in second_page.json()] == [middle.coworld_id, old.coworld_id]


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


async def test_coworld_list_mine_filters_regular_users_to_owned_worlds(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    await _insert_coworld(user_id="other@example.com", name="other-world")
    regular = await _insert_coworld(user_id="regular@example.com", name="regular-world")

    response = test_client.get("/v2/coworlds?mine=true", headers=regular_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [regular.coworld_id]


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


async def test_coworld_list_returns_uploaded_worlds_to_authenticated_users(test_client: TestClient) -> None:
    await _insert_coworld(user_id="regular@example.com", name="regular-world")
    await _insert_coworld(user_id="fresh.user@example.com", name="fresh-world")
    headers = get_user_headers(
        AuthContext(id="fresh.user@example.com", email="fresh.user@example.com", is_softmax_team_member=False)
    )

    response = test_client.get("/v2/coworlds", headers=headers)

    assert response.status_code == 200
    assert [row["name"] for row in response.json()] == ["fresh-world", "regular-world"]


async def test_coworld_replay_session_dispatches_for_coworld(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    upload_resp = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    assert upload_resp.status_code == 200
    coworld_id = upload_resp.json()["id"]

    dispatched: list[tuple[str, CoworldManifest, str]] = []

    def _create_session(dispatched_coworld_id: str, manifest: CoworldManifest, replay_uri: str) -> str:
        dispatched.append((dispatched_coworld_id, manifest, replay_uri))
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
    assert dispatched[0][0] == coworld_id
    assert dispatched[0][1].game.name == "paintarena"
    assert dispatched[0][2] == "https://storage.example.com/replays/game1.json.gz"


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
    dispatched: list[tuple[str, CoworldManifest]] = []
    monkeypatch.setattr(
        "metta.app_backend.coworld.manifest_images._artifacts_registry",
        lambda: "123456789012.dkr.ecr.us-east-1.amazonaws.com",
    )
    monkeypatch.setattr(
        "metta.app_backend.coworld.manifest_images.ensure_ecr_pull_policy",
        lambda repository: ensured_repositories.append(repository),
    )

    def _create_session(dispatched_coworld_id: str, manifest: CoworldManifest, replay_uri: str) -> str:
        dispatched.append((dispatched_coworld_id, manifest))
        return "https://viewer.example.com/replay"

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.create_coworld_replay_session", _create_session)

    response = test_client.post(
        "/v2/coworlds/replays/session",
        json={"coworld_id": coworld_id, "replay_uri": "https://storage.example.com/replays/game1.json.gz"},
        headers=softmax_headers,
    )

    assert response.status_code == 200
    assert len(dispatched) == 1
    assert dispatched[0][0] == coworld_id
    manifest = dispatched[0][1]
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


async def test_coworld_play_session_create_uses_backend_proxy(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    monkeypatch.setenv("STATS_SERVER_URI", "https://stats.example.com")
    get_dispatch_config.cache_clear()
    upload_resp = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    assert upload_resp.status_code == 200
    coworld_id = upload_resp.json()["id"]
    created: list[tuple[str, CoworldManifest, dict[str, object]]] = []

    def _create_session(play_session_id, manifest: CoworldManifest, game_config: dict[str, object]) -> str:
        created.append((str(play_session_id), manifest, game_config))
        return "coworld-play-resource"

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.create_coworld_play_session", _create_session)

    response = test_client.post(
        "/v2/coworlds/play/session",
        json={"coworld_id": coworld_id, "allow_spectators": True},
        headers=regular_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["session_id"].startswith("ps_")
    assert body["join_url"] == f"/observatory/v2/coworld-play/{body['session_id']}/join"
    assert body["player_count"] == 2
    assert _url_without_query(body["global_url"]) == (
        f"https://stats.example.com/v2/coworlds/play/session/{body['session_id']}/proxy/clients/global"
    )
    assert _query(body["global_url"]) == {
        "address": [f"wss://stats.example.com/v2/coworlds/play/session/{body['session_id']}/proxy/global"]
    }
    assert len(created) == 1
    assert created[0][0] == body["session_id"]
    assert created[0][1].game.name == "paintarena"
    assert len(cast(list[str], created[0][2]["tokens"])) == 2

    async with db_session() as session:
        play_session = (
            await session.execute(
                select(CoworldPlaySession).where(CoworldPlaySession.play_session_id == body["session_id"])
            )
        ).scalar_one()
    assert play_session.resource_name == "coworld-play-resource"
    assert play_session.player_count == 2
    assert play_session.slots_claimed == 0

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_runtime_status", lambda _name: "ready")
    state = test_client.get(f"/v2/coworlds/play/session/{body['session_id']}")
    assert state.status_code == 200
    global_url = state.json()["global_url"]
    assert _url_without_query(global_url) == (
        f"https://stats.example.com/v2/coworlds/play/session/{body['session_id']}/proxy/clients/global"
    )
    assert _query(global_url) == {
        "address": [f"wss://stats.example.com/v2/coworlds/play/session/{body['session_id']}/proxy/global"]
    }


async def test_coworld_play_session_create_allows_authenticated_non_owner(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    monkeypatch.setenv("STATS_SERVER_URI", "https://stats.example.com")
    get_dispatch_config.cache_clear()
    coworld = await _insert_coworld(user_id="other@example.com", name="shared-world")
    headers = get_user_headers(
        AuthContext(id="fresh.user@example.com", email="fresh.user@example.com", is_softmax_team_member=False)
    )

    monkeypatch.setattr(
        "metta.app_backend.routes.coworld_routes.create_coworld_play_session",
        lambda _play_session_id, _manifest, _game_config: "coworld-play-resource",
    )

    response = test_client.post(
        "/v2/coworlds/play/session",
        json={"coworld_id": coworld.coworld_id},
        headers=headers,
    )

    assert response.status_code == 200
    async with db_session() as session:
        play_session = (
            await session.execute(
                select(CoworldPlaySession).where(CoworldPlaySession.play_session_id == response.json()["session_id"])
            )
        ).scalar_one()
    assert play_session.coworld_id == coworld.coworld_id
    assert play_session.user_id == "fresh.user@example.com"


async def test_coworld_play_join_waits_for_ready_before_claiming_slot(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    monkeypatch.setenv("STATS_SERVER_URI", "https://stats.example.com")
    get_dispatch_config.cache_clear()
    coworld = await _insert_coworld(user_id="regular@example.com", name="play-world")
    session_id = uuid4()
    play_session_id = f"ps_{session_id}"
    async with db_session() as session:
        session.add(
            CoworldPlaySession(
                id=session_id,
                coworld_id=coworld.coworld_id,
                user_id="regular@example.com",
                game_name="play-world",
                resource_name="coworld-play-resource",
                tokens=["token-0"],
                player_claims=[],
                slots_claimed=0,
                player_count=1,
                allow_spectators=False,
                game_config={"tokens": ["token-0"]},
                status="ready",
            )
        )
        await session.commit()

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_runtime_status", lambda _name: "starting")
    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_session_ready", lambda _name: False)

    response = test_client.post(f"/v2/coworlds/play/session/{play_session_id}/join")

    assert response.status_code == 503
    async with db_session() as session:
        play_session = (
            await session.execute(
                select(CoworldPlaySession).where(CoworldPlaySession.play_session_id == play_session_id)
            )
        ).scalar_one()
    assert play_session.slots_claimed == 0
    assert play_session.player_claims == []

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_runtime_status", lambda _name: "ready")
    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_session_ready", lambda _name: True)

    joined = test_client.post(f"/v2/coworlds/play/session/{play_session_id}/join")

    assert joined.status_code == 200
    assert joined.json()["slot"] == 0
    player_url = joined.json()["player_url"]
    assert _url_without_query(player_url) == (
        f"https://stats.example.com/v2/coworlds/play/session/{play_session_id}/proxy/clients/player"
    )
    assert _query(player_url) == {
        "address": [
            f"wss://stats.example.com/v2/coworlds/play/session/{play_session_id}/proxy/player?slot=0&token=token-0"
        ],
    }


async def test_coworld_play_session_state_marks_ended_when_workload_is_gone(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    monkeypatch.setenv("STATS_SERVER_URI", "https://stats.example.com")
    get_dispatch_config.cache_clear()
    coworld = await _insert_coworld(user_id="regular@example.com", name="expired-play-world")
    session_id = uuid4()
    play_session_id = f"ps_{session_id}"
    async with db_session() as session:
        session.add(
            CoworldPlaySession(
                id=session_id,
                coworld_id=coworld.coworld_id,
                user_id="regular@example.com",
                game_name="expired-play-world",
                resource_name="coworld-play-resource",
                tokens=["token-0"],
                player_claims=[],
                slots_claimed=0,
                player_count=1,
                allow_spectators=True,
                game_config={"tokens": ["token-0"]},
                status="ready",
            )
        )
        await session.commit()

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_runtime_status", lambda _name: "ended")

    response = test_client.get(f"/v2/coworlds/play/session/{play_session_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ended"
    assert body["global_url"] is None
    async with db_session() as session:
        play_session = (
            await session.execute(
                select(CoworldPlaySession).where(CoworldPlaySession.play_session_id == play_session_id)
            )
        ).scalar_one()
    assert play_session.status == "ended"
    assert play_session.ended_at is not None


async def test_coworld_play_join_rejects_ended_workload_without_claiming_slot(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    coworld = await _insert_coworld(user_id="regular@example.com", name="ended-play-world")
    session_id = uuid4()
    play_session_id = f"ps_{session_id}"
    async with db_session() as session:
        session.add(
            CoworldPlaySession(
                id=session_id,
                coworld_id=coworld.coworld_id,
                user_id="regular@example.com",
                game_name="ended-play-world",
                resource_name="coworld-play-resource",
                tokens=["token-0"],
                player_claims=[],
                slots_claimed=0,
                player_count=1,
                allow_spectators=False,
                game_config={"tokens": ["token-0"]},
                status="ready",
            )
        )
        await session.commit()

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_runtime_status", lambda _name: "ended")

    response = test_client.post(f"/v2/coworlds/play/session/{play_session_id}/join")

    assert response.status_code == 410
    async with db_session() as session:
        play_session = (
            await session.execute(
                select(CoworldPlaySession).where(CoworldPlaySession.play_session_id == play_session_id)
            )
        ).scalar_one()
    assert play_session.status == "ended"
    assert play_session.slots_claimed == 0
    assert play_session.player_claims == []


async def test_coworld_play_proxy_forwards_http_to_play_service(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    coworld = await _insert_coworld(user_id="regular@example.com", name="proxy-world")
    session_id = uuid4()
    play_session_id = f"ps_{session_id}"
    async with db_session() as session:
        session.add(
            CoworldPlaySession(
                id=session_id,
                coworld_id=coworld.coworld_id,
                user_id="regular@example.com",
                game_name="proxy-world",
                resource_name="coworld-play-resource",
                tokens=["token-0"],
                player_claims=[],
                slots_claimed=0,
                player_count=1,
                allow_spectators=False,
                game_config={"tokens": ["token-0"]},
                status="ready",
            )
        )
        await session.commit()
    captured: dict[str, object] = {}

    def _proxy_target(resource_name: str, path: str, protocol: str, query: str = ""):
        captured["target"] = (resource_name, path, protocol, query)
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

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_proxy_target", _proxy_target)
    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.coworld_play_runtime_status", lambda _name: "ready")
    monkeypatch.setattr(
        "metta.app_backend.routes.coworld_routes.coworld_play_session_ready", lambda _name, _timeout: True
    )
    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.httpx.AsyncClient", FakeAsyncClient)

    response = test_client.get(f"/v2/coworlds/play/session/{play_session_id}/proxy/clients/player?slot=0&token=token-0")

    assert response.status_code == 200
    assert response.text == "<html>ok</html>"
    assert response.headers["content-type"] == "text/html"
    assert captured["target"] == ("coworld-play-resource", "clients/player", "http", "slot=0&token=token-0")
    assert captured["verify"] == "/tmp/ca.crt"
    assert captured["request"] == (
        "https://cluster.example.com/proxy/clients/player",
        {"Authorization": "Bearer token"},
    )


async def test_coworld_replay_session_pool_timeouts_are_retryable(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    upload_resp = test_client.post("/v2/coworlds/upload", json={"manifest": _manifest()}, headers=regular_headers)
    assert upload_resp.status_code == 200
    coworld_id = upload_resp.json()["id"]

    def _create_session(_coworld_id: str, _manifest: CoworldManifest, _replay_uri: str) -> str:
        raise TimeoutError("pool not ready")

    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.create_coworld_replay_session", _create_session)

    response = test_client.post(
        "/v2/coworlds/replays/session",
        json={"coworld_id": coworld_id, "replay_uri": "https://storage.example.com/replays/game1.json.gz"},
        headers=softmax_headers,
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "2"


async def test_coworld_replay_proxy_forwards_http_to_replay_service(
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    session_id = uuid4()
    captured: dict[str, object] = {}

    def _proxy_target(pool_name: str, path: str, protocol: str):
        captured["target"] = (pool_name, path, protocol)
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
        lambda _pool_name: True,
    )
    monkeypatch.setattr("metta.app_backend.routes.coworld_routes.httpx.AsyncClient", FakeAsyncClient)

    coworld_id = "cow_abc123"
    pool_name = "coworld-replay-f1806c8a359c7a5c"
    response = test_client.get(f"/v2/coworlds/replays/{coworld_id}/sessions/{session_id}/proxy/clients/replay?speed=2")

    assert response.status_code == 200
    assert response.text == "<html>ok</html>"
    assert response.headers["content-type"] == "text/html"
    assert captured["target"] == (pool_name, "clients/replay", "http")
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
        lambda _pool_name: False,
    )

    response = test_client.get(f"/v2/coworlds/replays/cow_abc123/sessions/{session_id}/proxy/clients/replay")

    assert response.status_code == 503
    assert response.text == "Replay session is still starting"
    assert response.headers["retry-after"] == "2"


async def test_coworld_replay_proxy_rejects_private_control_routes(
    test_client: TestClient,
) -> None:
    response = test_client.get(f"/v2/coworlds/replays/cow_abc123/sessions/{uuid4()}/proxy/__coworld/replays/session")

    assert response.status_code == 404


async def test_coworld_replay_websocket_proxy_closes_after_session_ttl() -> None:
    class IdleWebSocket:
        def __init__(self) -> None:
            self.close_args: dict[str, object] | None = None

        async def receive(self) -> dict[str, str]:
            await asyncio.Event().wait()
            return {"type": "websocket.disconnect"}

        async def close(self, *, code: int, reason: str) -> None:
            self.close_args = {"code": code, "reason": reason}

    class IdleUpstream:
        def __init__(self) -> None:
            self.closed = False

        def __aiter__(self) -> "IdleUpstream":
            return self

        async def __anext__(self) -> str:
            await asyncio.Event().wait()
            raise StopAsyncIteration

        async def close(self) -> None:
            self.closed = True

    websocket = IdleWebSocket()
    upstream = IdleUpstream()

    await _proxy_websocket_until_done(websocket, upstream, timeout_seconds=0.01)

    assert upstream.closed
    assert websocket.close_args == {"code": 1000, "reason": "Replay session expired"}


async def _insert_coworld(
    *,
    user_id: str,
    name: str,
    version: str = "0.1.0",
    created_at: datetime | None = None,
    canonical: bool = False,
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
        canonical=canonical,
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
                "properties": {"tokens": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}},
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
        "certification": {
            "game_config": {},
            "players": [{"player_id": "sweep-painter"}, {"player_id": "sweep-painter"}],
        },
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
