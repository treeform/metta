import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from metta.app_backend.database import db_session
from metta.app_backend.routes.coworld_routes import MAX_COWORLD_MANIFEST_SIZE_BYTES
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


def _manifest() -> dict[str, object]:
    return {
        "$schema": "../../coworld_manifest_schema.json",
        "game": {
            "name": "paintarena",
            "version": "0.1.0",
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
            "protocols": {"player": "https://example.com/player.md", "global": "https://example.com/global.md"},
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
        "certification": {"variant_id": "default", "players": [{"player_id": "sweep-painter"}]},
    }
