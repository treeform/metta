from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.credentials import Credential
from metta.app_backend.models.players import Player
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import Pool, PoolPlayer, Season
from metta.app_backend.queries import policy_queries


def _player_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_player(test_client: TestClient, regular_headers: dict[str, str], name: str) -> dict:
    response = test_client.post("/players", json={"name": name}, headers=regular_headers)
    assert response.status_code == 200
    return response.json()


def _create_player_credential(
    test_client: TestClient, regular_headers: dict[str, str], player_id: str, name: str
) -> dict:
    response = test_client.post(
        f"/players/{player_id}/credentials",
        json={"name": name},
        headers=regular_headers,
    )
    assert response.status_code == 200
    return response.json()


def _login_player(test_client: TestClient, regular_headers: dict[str, str], player_id: str) -> dict:
    response = test_client.post(f"/players/{player_id}/login", headers=regular_headers)
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_player_management_and_whoami(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "alpha")
    assert player["id"].startswith("ply_")
    assert player["name"] == "alpha"

    async with db_session(read_only=True) as session:
        db_player = (await session.execute(select(Player).where(Player.player_id == player["id"]))).scalar_one()
        assert isinstance(db_player.id, UUID)
        assert db_player.player_id == player["id"]

    listed_players = test_client.get("/players", headers=regular_headers)
    assert listed_players.status_code == 200
    assert [entry["name"] for entry in listed_players.json()] == ["alpha"]

    credential = _create_player_credential(test_client, regular_headers, player["id"], "alpha-cli")
    assert credential["token"].startswith("ply_")
    assert credential["scopes"] == []

    listed_credentials = test_client.get(
        f"/players/{player['id']}/credentials",
        headers=regular_headers,
    )
    assert listed_credentials.status_code == 200
    assert listed_credentials.json() == [
        {
            "id": credential["id"],
            "player_id": player["id"],
            "name": "alpha-cli",
            "token_preview": credential["token_preview"],
            "created_at": credential["created_at"],
            "expires_at": None,
            "scopes": [],
        }
    ]

    whoami = test_client.get("/whoami", headers=_player_headers(credential["token"]))
    assert whoami.status_code == 200
    assert whoami.json() == {
        "user_email": "unknown",
        "is_softmax_team_member": False,
        "is_softmax_admin": False,
        "subject_type": "player",
        "owner_user_id": "regular@example.com",
        "subject_id": player["id"],
        "scopes": [],
    }

    forbidden = test_client.post(
        "/players",
        json={"name": "nested"},
        headers=_player_headers(credential["token"]),
    )
    assert forbidden.status_code == 403
    assert forbidden.json() == {"detail": "Player credentials are not authorized for this route"}

    revoked = test_client.delete(
        f"/players/{player['id']}/credentials/{credential['id']}",
        headers=regular_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json() == {"id": credential["id"]}

    listed_credentials = test_client.get(
        f"/players/{player['id']}/credentials",
        headers=regular_headers,
    )
    assert listed_credentials.status_code == 200
    assert listed_credentials.json() == []


@pytest.mark.asyncio
async def test_player_login_mints_short_lived_player_token(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "logged-in-player")
    login = _login_player(test_client, regular_headers, player["id"])
    token_headers = _player_headers(login["token"])

    assert login["player_id"] == player["id"]
    assert login["token"].startswith("ply_")
    assert datetime.fromisoformat(login["expires_at"].replace("Z", "+00:00"))

    listed_credentials = test_client.get(
        f"/players/{player['id']}/credentials",
        headers=regular_headers,
    )
    assert listed_credentials.status_code == 200
    assert len(listed_credentials.json()) == 1
    session_credential = listed_credentials.json()[0]
    assert session_credential["player_id"] == player["id"]
    assert session_credential["name"].startswith("session-")
    assert session_credential["expires_at"] == login["expires_at"]

    async with db_session(read_only=True) as session:
        credentials = (
            (
                await session.execute(
                    select(Credential)
                    .where(Credential.owner_user_id == "regular@example.com")
                    .where(Credential.subject_id == player["id"])
                    .where(col(Credential.expires_at).is_not(None))
                )
            )
            .scalars()
            .all()
        )
    assert len(credentials) == 1

    whoami = test_client.get("/whoami", headers=token_headers)
    assert whoami.status_code == 200
    assert whoami.json() == {
        "user_email": "unknown",
        "is_softmax_team_member": False,
        "is_softmax_admin": False,
        "subject_type": "player",
        "owner_user_id": "regular@example.com",
        "subject_id": player["id"],
        "scopes": [],
    }

    forbidden = test_client.post(
        "/players",
        json={"name": "nested"},
        headers=token_headers,
    )
    assert forbidden.status_code == 403
    assert forbidden.json() == {"detail": "Player credentials are not authorized for this route"}


def test_user_credentials_can_list_players_and_login_player(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "direct-user-only")

    user_credential = test_client.post(
        "/credentials",
        json={"name": "direct-user-only"},
        headers=regular_headers,
    )
    assert user_credential.status_code == 200

    players = test_client.get("/players", headers=_player_headers(user_credential.json()["token"]))
    assert players.status_code == 200
    assert [entry["id"] for entry in players.json()] == [player["id"]]

    login = test_client.post(
        f"/players/{player['id']}/login",
        headers=_player_headers(user_credential.json()["token"]),
    )
    assert login.status_code == 200
    assert login.json()["player_id"] == player["id"]


@pytest.mark.asyncio
async def test_player_credentials_can_submit_policies(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "whoami-only")
    credential = _create_player_credential(test_client, regular_headers, player["id"], "whoami-only-cli")
    token_headers = _player_headers(credential["token"])

    mock_s3 = AsyncMock()
    mock_s3.generate_presigned_url.return_value = "https://example.com/upload"
    mock_s3.head_object.return_value = {"ContentLength": 1024}

    mock_session = MagicMock()
    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_s3
    mock_session.client.return_value = mock_client_cm

    with patch("aioboto3.Session", return_value=mock_session):
        presigned = test_client.post("/stats/policies/submit/presigned-url", headers=token_headers)
    assert presigned.status_code == 200
    presigned_body = presigned.json()
    assert presigned_body["upload_url"] == "https://example.com/upload"
    assert presigned_body["s3_key"].startswith("cogames/submissions/regular@example.com/")
    assert presigned_body["upload_id"]

    with patch("aioboto3.Session", return_value=mock_session):
        complete = test_client.post(
            "/stats/policies/submit/complete",
            json={"upload_id": presigned_body["upload_id"], "name": "player-policy"},
            headers=token_headers,
        )
    assert complete.status_code == 200
    complete_body = complete.json()
    assert complete_body["name"] == "player-policy"
    assert complete_body["version"] == 1
    mock_s3.head_object.assert_awaited_once()
    assert mock_s3.head_object.await_args is not None
    assert mock_s3.head_object.await_args.kwargs["Key"] == presigned_body["s3_key"]

    async with db_session(read_only=True) as session:
        policy_version = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.id == UUID(complete_body["id"])))
        ).scalar_one()
    assert policy_version.player_id == player["id"]

    mock_commissioner = AsyncMock()
    mock_commissioner.submit.return_value = ["entry-pool"]
    season = Season(name="test", canonical=True, public=True)
    with (
        patch(
            "metta.app_backend.routes.tournament_routes._resolve_season_and_commissioner_or_404",
            new=AsyncMock(return_value=("test", season, mock_commissioner)),
        ),
        patch(
            "metta.app_backend.routes.tournament_routes.announce_first_policy_submission",
            new=AsyncMock(),
        ) as mock_announce,
    ):
        submit = test_client.post(
            "/tournament/seasons/test/submissions",
            json={"policy_version_id": complete_body["id"]},
            headers=token_headers,
        )
    assert submit.status_code == 200
    assert submit.json() == {"pools": ["entry-pool"]}
    mock_commissioner.submit.assert_awaited_once()
    submit_call = mock_commissioner.submit.await_args
    assert submit_call is not None
    assert submit_call.args == (UUID(complete_body["id"]),)
    assert submit_call.kwargs == {}
    mock_announce.assert_awaited_once()


@pytest.mark.asyncio
async def test_player_credentials_can_read_owner_policy_routes(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "owner-reader")
    credential = _create_player_credential(test_client, regular_headers, player["id"], "owner-reader-cli")
    token_headers = _player_headers(credential["token"])

    policy_id = await policy_queries.upsert_policy(
        name="owner-reader-policy",
        user_id="regular@example.com",
        attributes={},
    )
    policy_version_id = await policy_queries.create_policy_version(
        policy_id=policy_id,
        s3_path=None,
        git_hash=None,
        policy_spec={},
        attributes={},
    )

    policy_versions = test_client.get(
        "/stats/policy-versions",
        params={"mine": "true"},
        headers=token_headers,
    )
    assert policy_versions.status_code == 200
    assert policy_versions.json()["entries"][0]["id"] == str(policy_version_id)

    policy_detail = test_client.get(f"/stats/policy-versions/{policy_version_id}", headers=token_headers)
    assert policy_detail.status_code == 200
    assert policy_detail.json()["id"] == str(policy_version_id)

    home_summary = test_client.get("/tournament/my-home-summary", headers=token_headers)
    assert home_summary.status_code == 200
    assert home_summary.json()["owned_policy_count"] == 1

    async with db_session() as session:
        season = Season(name="test-season", canonical=True, public=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="entry-pool")
        session.add(pool)
        await session.flush()

        session.add(PoolPlayer(pool_id=pool.id, policy_version_id=policy_version_id))
        await session.commit()

    memberships = test_client.get("/tournament/my-memberships", headers=token_headers)
    assert memberships.status_code == 200
    assert memberships.json() == {str(policy_version_id): ["test-season"]}

    season_policies = test_client.get(
        "/tournament/seasons/test-season/policies",
        params={"mine": "true"},
        headers=token_headers,
    )
    assert season_policies.status_code == 200
    assert season_policies.json()[0]["policy"]["id"] == str(policy_version_id)


def test_same_credential_name_is_allowed_for_different_players(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    alpha = _create_player(test_client, regular_headers, "alpha")
    beta = _create_player(test_client, regular_headers, "beta")

    alpha_credential = _create_player_credential(
        test_client,
        regular_headers,
        alpha["id"],
        "shared-name",
    )
    beta_credential = _create_player_credential(
        test_client,
        regular_headers,
        beta["id"],
        "shared-name",
    )

    assert alpha_credential["name"] == "shared-name"
    assert beta_credential["name"] == "shared-name"
    assert alpha_credential["id"] != beta_credential["id"]


@pytest.mark.asyncio
async def test_create_player_rejects_third_active_player(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    _create_player(test_client, regular_headers, "alpha")
    _create_player(test_client, regular_headers, "beta")

    response = test_client.post("/players", json={"name": "gamma"}, headers=regular_headers)
    assert response.status_code == 409
    assert response.json() == {"detail": "Users are limited to 2 active players"}

    async with db_session(read_only=True) as session:
        players = (
            (
                await session.execute(
                    select(Player)
                    .where(Player.owner_user_id == "regular@example.com")
                    .where(col(Player.disabled_at).is_(None))
                )
            )
            .scalars()
            .all()
        )
    assert len(players) == 2


@pytest.mark.asyncio
async def test_create_player_limit_ignores_disabled_players(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    alpha = _create_player(test_client, regular_headers, "alpha")
    _create_player(test_client, regular_headers, "beta")

    async with db_session() as session:
        player = (await session.execute(select(Player).where(Player.player_id == alpha["id"]))).scalar_one()
        player.disabled_at = datetime.now(UTC)
        session.add(player)
        await session.commit()

    response = test_client.post("/players", json={"name": "gamma"}, headers=regular_headers)
    assert response.status_code == 200
    assert response.json()["name"] == "gamma"


def test_get_players_auto_provisions_default_for_fresh_user(
    test_client: TestClient,
) -> None:
    from metta.app_backend.auth import AuthContext  # noqa: PLC0415
    from metta.app_backend.test_support.client_adapter import get_user_headers  # noqa: PLC0415

    headers = get_user_headers(
        AuthContext(id="fresh.user@example.com", email="fresh.user@example.com", is_softmax_team_member=False)
    )
    response = test_client.get("/players", headers=headers)
    assert response.status_code == 200
    players = response.json()
    assert len(players) == 1
    assert players[0]["is_default"] is True
    # Name falls back to email local-part when login service resolve is unavailable.
    assert players[0]["name"] == "fresh.user"


def test_get_players_promotes_existing_player_to_default(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "alpha")
    assert player["is_default"] is False

    response = test_client.get("/players", headers=regular_headers)
    assert response.status_code == 200
    players = response.json()
    assert len(players) == 1
    assert players[0]["id"] == player["id"]
    assert players[0]["is_default"] is True


def test_patch_player_renames(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "alpha")
    response = test_client.patch(
        f"/players/{player['id']}",
        headers=regular_headers,
        json={"name": "beta"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "beta"


def test_player_routes_reject_long_names(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    long_name = "x" * 256

    create_response = test_client.post(
        "/players",
        headers=regular_headers,
        json={"name": long_name},
    )
    assert create_response.status_code == 422, create_response.text

    player = _create_player(test_client, regular_headers, "alpha")
    rename_response = test_client.patch(
        f"/players/{player['id']}",
        headers=regular_headers,
        json={"name": long_name},
    )
    assert rename_response.status_code == 422, rename_response.text


def test_patch_player_rejects_empty_name(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    player = _create_player(test_client, regular_headers, "alpha")
    response = test_client.patch(
        f"/players/{player['id']}",
        headers=regular_headers,
        json={"name": "   "},
    )
    assert response.status_code == 400, response.text


def test_set_default_player_updates_default(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    alpha = _create_player(test_client, regular_headers, "alpha")
    test_client.get("/players", headers=regular_headers)
    beta = _create_player(test_client, regular_headers, "beta")

    response = test_client.post(
        f"/players/{beta['id']}/default",
        headers=regular_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["id"] == beta["id"]
    assert response.json()["is_default"] is True

    players = test_client.get("/players", headers=regular_headers).json()
    assert [(player["id"], player["is_default"]) for player in players] == [
        (beta["id"], True),
        (alpha["id"], False),
    ]


def test_set_default_player_rejects_non_owner(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    from metta.app_backend.auth import AuthContext  # noqa: PLC0415
    from metta.app_backend.test_support.client_adapter import get_user_headers  # noqa: PLC0415

    player = _create_player(test_client, regular_headers, "alpha")
    other_headers = get_user_headers(
        AuthContext(id="other@example.com", email="other@example.com", is_softmax_team_member=False)
    )

    response = test_client.post(
        f"/players/{player['id']}/default",
        headers=other_headers,
    )
    assert response.status_code == 404


def test_patch_player_rejects_non_owner(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    from metta.app_backend.auth import AuthContext  # noqa: PLC0415
    from metta.app_backend.test_support.client_adapter import get_user_headers  # noqa: PLC0415

    player = _create_player(test_client, regular_headers, "alpha")
    other_headers = get_user_headers(
        AuthContext(id="other@example.com", email="other@example.com", is_softmax_team_member=False)
    )
    response = test_client.patch(
        f"/players/{player['id']}",
        headers=other_headers,
        json={"name": "attacker"},
    )
    assert response.status_code == 404
