from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from psycopg import AsyncConnection

from metta.app_backend.credential_tokens import compare_tokens, generate_token_pair
from metta.app_backend.database import db_session
from metta.app_backend.models.credentials import (
    Credential,
    CredentialSubjectType,
    CredentialTokenPrefix,
)
from metta.app_backend.user_data import UserRow


class TestCredentialRoutes:
    def test_create_list_delete_credentials(self, test_client: TestClient, regular_headers: dict[str, str]):
        response = test_client.post("/credentials", json={"name": "account-1"}, headers=regular_headers)
        assert response.status_code == 200
        credential_1 = response.json()
        assert credential_1["name"] == "account-1"
        assert credential_1["scopes"] == ["write"]
        assert credential_1["token"].startswith("usr_")

        response = test_client.post("/credentials", json={"name": "account-2"}, headers=regular_headers)
        assert response.status_code == 200
        credential_2 = response.json()

        id_1 = credential_1["id"]
        id_2 = credential_2["id"]
        assert id_1 != id_2
        UUID(id_1)
        UUID(id_2)

        response = test_client.get("/credentials", headers=regular_headers)
        assert response.status_code == 200
        credentials = response.json()
        assert {credential["id"] for credential in credentials} == {id_1, id_2}
        for credential in credentials:
            assert "token" not in credential
            assert "token_hash" not in credential
            assert "token_preview" in credential

        response = test_client.delete(f"/credentials/{id_1}", headers=regular_headers)
        assert response.status_code == 200
        assert response.json() == {"id": id_1}

        response = test_client.get("/credentials", headers=regular_headers)
        assert response.status_code == 200
        assert [credential["id"] for credential in response.json()] == [id_2]

        response = test_client.post("/credentials", json={"name": "account-1"}, headers=regular_headers)
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_token_hash_matches_compare_tokens(
        self, test_client: TestClient, regular_headers: dict[str, str], stats_repo: str
    ):
        response = test_client.post("/credentials", json={"name": "hash-check"}, headers=regular_headers)
        assert response.status_code == 200
        credential = response.json()
        credential_id = UUID(credential["id"])
        token = credential["token"]

        async with await AsyncConnection.connect(stats_repo) as conn:
            row = await conn.execute("SELECT token_hash FROM credentials WHERE id = %s", (str(credential_id),))
            record = await row.fetchone()
            assert record is not None
            stored_hash = record[0]

        assert compare_tokens(token, stored_hash)

    def test_user_credential_token_authenticates(self, test_client: TestClient, regular_headers: dict[str, str]):
        response = test_client.post("/credentials", json={"name": "auth-check"}, headers=regular_headers)
        assert response.status_code == 200
        token = response.json()["token"]

        response = test_client.get("/whoami", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json() == {
            "user_email": "unknown",
            "is_softmax_team_member": False,
            "is_softmax_admin": False,
            "subject_type": "user",
            "subject_id": "regular@example.com",
            "owner_user_id": "regular@example.com",
            "scopes": ["write"],
        }

    def test_create_credential_accepts_expiration(self, test_client: TestClient, regular_headers: dict[str, str]):
        expires_at = datetime(2030, 1, 1, tzinfo=UTC).isoformat()

        response = test_client.post(
            "/credentials",
            json={"name": "expiring", "expires_at": expires_at},
            headers=regular_headers,
        )

        assert response.status_code == 200
        credential = response.json()
        assert datetime.fromisoformat(credential["expires_at"].replace("Z", "+00:00")) == datetime.fromisoformat(
            expires_at
        )

    def test_team_user_credentials_preserve_team_membership(
        self,
        test_client: TestClient,
        softmax_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ):
        async def fake_load_user_id(
            user_id: str, *, include_sensitive: bool = True, for_auth: bool = False
        ) -> UserRow | None:
            assert user_id == "debug_user_id"
            assert include_sensitive is True
            return UserRow(
                id="debug_user_id",
                email="softmax_user@example.com",
                is_softmax_team_member=True,
            )

        monkeypatch.setattr("metta.app_backend.auth.load_user_id", fake_load_user_id)

        response = test_client.post("/credentials", json={"name": "team-api"}, headers=softmax_headers)
        assert response.status_code == 200
        token = response.json()["token"]

        response = test_client.get("/whoami", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["is_softmax_team_member"] is True

    def test_credential_cannot_create_nested_credentials(
        self, test_client: TestClient, regular_headers: dict[str, str]
    ):
        response = test_client.post("/credentials", json={"name": "bot"}, headers=regular_headers)
        assert response.status_code == 200
        token = response.json()["token"]

        response = test_client.post(
            "/credentials",
            json={"name": "nested-bot"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403
        assert response.json() == {"detail": "Credentials are not authorized for this route"}

    @pytest.mark.asyncio
    async def test_revoked_user_credential_no_longer_authenticates_shared_lookup(
        self, test_client: TestClient, regular_headers: dict[str, str]
    ):
        from metta.app_backend.queries.credential_queries import get_user_credential_user  # noqa: PLC0415

        response = test_client.post("/credentials", json={"name": "revoked-lookup"}, headers=regular_headers)
        assert response.status_code == 200
        credential = response.json()

        response = test_client.delete(f"/credentials/{credential['id']}", headers=regular_headers)
        assert response.status_code == 200

        assert await get_user_credential_user(credential["token"]) is None

    @pytest.mark.asyncio
    async def test_user_scoped_local_credential_authenticates_as_user(self, test_client: TestClient):
        token, hashed_token = generate_token_pair(prefix=CredentialTokenPrefix.USER)

        async with db_session() as session:
            credential = Credential(
                name="user-local",
                owner_user_id="owner-user-id",
                subject_type=CredentialSubjectType.USER,
                subject_id="local-user-id",
                token_hash=hashed_token,
                token_prefix=CredentialTokenPrefix.USER,
                token_preview="usr_....local",
                scopes=[],
            )
            session.add(credential)
            await session.commit()

        response = test_client.get("/whoami", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 200
        assert response.json() == {
            "user_email": "unknown",
            "is_softmax_team_member": False,
            "is_softmax_admin": False,
            "subject_type": "user",
            "subject_id": "local-user-id",
            "owner_user_id": "owner-user-id",
            "scopes": [],
        }

    @pytest.mark.asyncio
    async def test_softmax_team_user_credential_can_access_team_routes(
        self,
        test_client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        softmax_headers: dict[str, str],
    ):
        async def fake_load_user_id(
            user_id: str, *, include_sensitive: bool = True, for_auth: bool = False
        ) -> UserRow | None:
            assert user_id == "debug_user_id"
            assert include_sensitive is True
            return UserRow(
                id="debug_user_id",
                email="softmax_user@example.com",
                is_softmax_team_member=True,
            )

        monkeypatch.setattr("metta.app_backend.auth.load_user_id", fake_load_user_id)

        response = test_client.post("/credentials", json={"name": "team-access"}, headers=softmax_headers)
        assert response.status_code == 200
        token = response.json()["token"]

        response = test_client.get("/whoami", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["is_softmax_team_member"] is True

        response = test_client.post("/jobs/batch", json=[], headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json() == []

    def test_read_only_credential_cannot_write(self, test_client: TestClient, regular_headers: dict[str, str]):
        response = test_client.post(
            "/credentials",
            json={"name": "read-only", "scopes": []},
            headers=regular_headers,
        )
        assert response.status_code == 200
        token = response.json()["token"]

        response = test_client.post(
            "/stats/policies/submit/presigned-url",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403
        assert response.json() == {"detail": "Credential is read-only and cannot access this route"}

    def test_credentials_are_user_scoped(self, test_client: TestClient, regular_headers: dict[str, str]):
        from metta.app_backend.auth import AuthContext  # noqa: PLC0415
        from metta.app_backend.test_support.client_adapter import get_user_headers  # noqa: PLC0415

        other_user = AuthContext(id="other_user_id", email="other@example.com", is_softmax_team_member=False)
        other_headers = get_user_headers(other_user)

        response = test_client.post("/credentials", json={"name": "user-credential"}, headers=regular_headers)
        assert response.status_code == 200
        credential_id = response.json()["id"]

        response = test_client.get("/credentials", headers=other_headers)
        assert response.status_code == 200
        assert response.json() == []

        response = test_client.delete(f"/credentials/{credential_id}", headers=other_headers)
        assert response.status_code == 404
