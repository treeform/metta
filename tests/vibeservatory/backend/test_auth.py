from __future__ import annotations

import asyncio
from types import SimpleNamespace

from metta.app_backend.auth import AuthSubjectType
from vibeservatory.backend.dashboard_backend import auth as dashboard_auth


def test_validate_token_via_login_service_user_credential_success(monkeypatch) -> None:
    async def fake_validate_backend_token(token: str):
        return SimpleNamespace(
            id="credential-user-1",
            email="credential-user-1@softmax.com",
            is_softmax_team_member=True,
            subject_type=AuthSubjectType.USER,
        )

    monkeypatch.setattr(dashboard_auth, "_validate_backend_token", fake_validate_backend_token)

    user = asyncio.run(dashboard_auth.validate_token_via_login_service("usr_mock_token_payload"))

    assert user is not None
    assert user.id == "credential-user-1"
    assert user.is_softmax_team_member is True


def test_validate_token_via_login_service_user_credential_lookup_error_returns_none(monkeypatch) -> None:
    async def fake_validate_backend_token(_token: str):
        return None

    monkeypatch.setattr(dashboard_auth, "_validate_backend_token", fake_validate_backend_token)

    user = asyncio.run(dashboard_auth.validate_token_via_login_service("usr_mock_token_payload"))

    assert user is None
