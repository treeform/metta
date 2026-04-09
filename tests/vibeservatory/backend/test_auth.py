from __future__ import annotations

import asyncio
from types import SimpleNamespace

from vibeservatory.backend.dashboard_backend import auth as dashboard_auth


def test_validate_token_via_login_service_user_credential_success(monkeypatch) -> None:
    async def fake_get_user_credential_user(token: str):
        assert token.startswith("usr_")
        return SimpleNamespace(
            id="credential-user-1",
            email="credential-user-1@softmax.com",
            is_softmax_team_member=True,
        )

    monkeypatch.setattr(dashboard_auth, "get_user_credential_user", fake_get_user_credential_user)

    user = asyncio.run(dashboard_auth.validate_token_via_login_service("usr_mock_token_payload"))

    assert user is not None
    assert user.id == "credential-user-1"
    assert user.is_softmax_team_member is True


def test_validate_token_via_login_service_user_credential_lookup_error_returns_none(monkeypatch) -> None:
    async def fake_get_user_credential_user(_token: str):
        raise RuntimeError("db unavailable")

    monkeypatch.setattr(dashboard_auth, "get_user_credential_user", fake_get_user_credential_user)

    user = asyncio.run(dashboard_auth.validate_token_via_login_service("usr_mock_token_payload"))

    assert user is None
