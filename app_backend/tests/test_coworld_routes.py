import pytest
from fastapi.testclient import TestClient

from metta.app_backend.routes.coworld_routes import MAX_COWORLD_MANIFEST_SIZE_BYTES

pytestmark = pytest.mark.asyncio


async def test_coworld_upload_returns_standalone_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest()

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "paintarena"
    assert body["version"] == "0.1.0"
    assert body["manifest"] == manifest
    assert body["size_bytes"] > 0


async def test_coworld_upload_rejects_invalid_manifest_metadata(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    response = test_client.post("/v2/coworlds/upload", json={"manifest": {"game": {}}}, headers=regular_headers)

    assert response.status_code == 422
    assert any(detail["loc"][-1] == "name" for detail in response.json()["detail"])


async def test_coworld_upload_rejects_oversized_manifest(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    manifest = _manifest()
    manifest["oversized"] = "x" * MAX_COWORLD_MANIFEST_SIZE_BYTES

    response = test_client.post("/v2/coworlds/upload", json={"manifest": manifest}, headers=regular_headers)

    assert response.status_code == 413
    assert "Coworld manifest too large" in response.json()["detail"]


def _manifest() -> dict[str, object]:
    return {
        "game": {
            "name": "paintarena",
            "version": "0.1.0",
            "runnable": {
                "type": "game",
                "image": "123456789012.dkr.ecr.us-east-1.amazonaws.com/cogames/user/paintarena@sha256:digest",
            },
        }
    }
