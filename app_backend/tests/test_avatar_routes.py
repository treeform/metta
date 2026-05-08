import io
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import select

from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player


def _player_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_player(test_client: TestClient, regular_headers: dict[str, str], name: str) -> dict:
    response = test_client.post("/players", json={"name": name}, headers=regular_headers)
    assert response.status_code == 200
    return response.json()


def _create_player_credential(
    test_client: TestClient,
    regular_headers: dict[str, str],
    player_id: str,
    name: str,
) -> dict:
    response = test_client.post(
        f"/players/{player_id}/credentials",
        json={"name": name},
        headers=regular_headers,
    )
    assert response.status_code == 200
    return response.json()


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), color="navy").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_player_avatar_upload_accepts_matching_player_credentials(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "avatar-player")
    credential = _create_player_credential(test_client, regular_headers, player["id"], "avatar-cli")
    upload_avatar = AsyncMock(return_value="https://softmax-public.s3.amazonaws.com/avatars/players/full.webp")

    with patch("metta.app_backend.routes.avatar_routes._process_and_upload_avatar", upload_avatar):
        response = test_client.post(
            f"/v2/players/{player['id']}/avatar",
            headers=_player_headers(credential["token"]),
            files={"file": ("avatar.png", _png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    avatar_url = response.json()["avatar_url"]
    assert avatar_url.startswith("https://softmax-public.s3.amazonaws.com/avatars/players/full.webp?v=")
    upload_avatar.assert_awaited_once()

    async with db_session(read_only=True) as session:
        stored_player = (await session.execute(select(Player).where(Player.player_id == player["id"]))).scalar_one()
    assert stored_player.avatar_url == avatar_url


def test_player_avatar_upload_rejects_mismatched_player_credentials(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    alpha = _create_player(test_client, regular_headers, "avatar-alpha")
    beta = _create_player(test_client, regular_headers, "avatar-beta")
    credential = _create_player_credential(test_client, regular_headers, alpha["id"], "avatar-alpha-cli")
    upload_avatar = AsyncMock(return_value="https://example.com/avatar.webp")

    with patch("metta.app_backend.routes.avatar_routes._process_and_upload_avatar", upload_avatar):
        response = test_client.post(
            f"/v2/players/{beta['id']}/avatar",
            headers=_player_headers(credential["token"]),
            files={"file": ("avatar.png", _png_bytes(), "image/png")},
        )

    assert response.status_code == 403
    assert response.json() == {"detail": "player_id does not match authenticated player"}
    upload_avatar.assert_not_awaited()


def test_player_avatar_upload_rejects_corrupt_image_payload(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "avatar-corrupt")
    credential = _create_player_credential(test_client, regular_headers, player["id"], "avatar-corrupt-cli")
    upload_avatar = AsyncMock(return_value="https://example.com/avatar.webp")

    with patch("metta.app_backend.routes.avatar_routes._process_and_upload_avatar", upload_avatar):
        response = test_client.post(
            f"/v2/players/{player['id']}/avatar",
            headers=_player_headers(credential["token"]),
            files={"file": ("avatar.png", b"not an image", "image/png")},
        )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid or corrupt image file"}
    upload_avatar.assert_not_awaited()


@pytest.mark.asyncio
async def test_player_avatar_delete_unbinds_with_player_credentials(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "avatar-delete")
    credential = _create_player_credential(test_client, regular_headers, player["id"], "avatar-delete-cli")

    async with db_session() as session:
        stored_player = (await session.execute(select(Player).where(Player.player_id == player["id"]))).scalar_one()
        stored_player.avatar_url = "https://example.com/avatar.webp"
        session.add(stored_player)
        await session.commit()

    response = test_client.delete(
        f"/v2/players/{player['id']}/avatar",
        headers=_player_headers(credential["token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"avatar_url": None}

    async with db_session(read_only=True) as session:
        stored_player = (await session.execute(select(Player).where(Player.player_id == player["id"]))).scalar_one()
    assert stored_player.avatar_url is None
