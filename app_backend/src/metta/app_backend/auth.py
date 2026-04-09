"""
Observatory backend treats users as opaque user ids. The ids are managed by softmax.com login service.

There are several ways to authenticate requests:

1) `X-User-Id` and `X-Auth-Secret` header pair, where `X-Auth-Secret` is the secret static key that is shared between
the backend and softmax.com login service. This is used for requests from softmax.com.

2) `Authorization` header with Bearer token

3) `X-Auth-Token` header (legacy header)
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Optional
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlmodel import col, select

from metta.app_backend.config import settings
from metta.app_backend.credential_tokens import get_token_hash, parse_token_prefix
from metta.app_backend.database import db_session
from metta.app_backend.models.credentials import (
    Credential,
    CredentialAccessMode,
    CredentialScope,
)
from metta.app_backend.models.players import Player
from metta.app_backend.models.user_settings import UserSettings
from metta.app_backend.user_data import load_user_id
from metta.common.otel.tracing import trace


class AuthSubjectType(StrEnum):
    USER = "user"
    PLAYER = "player"


class User(BaseModel):
    id: str
    email: str
    is_softmax_team_member: bool = Field(default=False, alias="is_softmax_team_member")
    is_softmax_admin: bool = Field(default=False, alias="is_softmax_admin")
    discord_id: Optional[str] = Field(default=None)
    subject_type: AuthSubjectType = Field(default=AuthSubjectType.USER)
    subject_id: str | None = Field(default=None)
    scopes: set[str] = Field(default_factory=set)
    credential_id: UUID | None = Field(default=None)


def can_access_team_routes(user: User | None) -> bool:
    return user is not None and user.is_softmax_team_member


def can_access_admin_routes(user: User | None) -> bool:
    return user is not None and user.is_softmax_admin


def _coerce_user(user: User, *, allow_player: bool) -> User:
    if user.subject_type == AuthSubjectType.PLAYER and not allow_player:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Player credentials are not authorized for this route",
        )
    return user


def get_authenticated_user_from_header(request: Request) -> Optional[User]:
    if not settings.OBSERVATORY_AUTH_SECRET:
        return None

    # check static secret key that allows softmax.com to bypass token validation
    auth_secret = request.headers.get("X-Auth-Secret")
    if auth_secret != settings.OBSERVATORY_AUTH_SECRET:
        return None

    owner_user_id = request.headers.get("X-User-Id")
    owner_email = request.headers.get(
        "X-User-Email",
        "",  # TODO - allowed empty value for now - current softmax.com doesn't set this header
    )
    is_softmax_team_member = request.headers.get("X-User-Is-Softmax-Team-Member", "false").lower() == "true"

    if owner_user_id:
        return User(
            id=owner_user_id,
            email=owner_email,
            subject_type=AuthSubjectType.USER,
            subject_id=owner_user_id,
            is_softmax_team_member=is_softmax_team_member,
        )
    return None


def _token_from_request(request: Request) -> str | None:
    token = request.headers.get("X-Auth-Token")  # Legacy header
    if not token:
        authorization_header = request.headers.get("Authorization", "")
        if authorization_header.lower().startswith("bearer "):
            token = authorization_header.split(" ", 1)[1]
    return token


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _credential_inherits_owner_access(access_mode: str) -> bool:
    return access_mode == CredentialAccessMode.INHERIT_OWNER


async def _local_credential_user(token: str) -> User | None:
    try:
        parse_token_prefix(token)
        hashed_token = get_token_hash(token)
    except ValueError:
        return None

    now = datetime.now(UTC)
    async with db_session(read_only=True) as session:
        credential = (
            await session.execute(
                select(Credential)
                .where(Credential.token_hash == hashed_token)
                .where(col(Credential.revoked_at).is_(None))
                .where(col(Credential.expires_at).is_(None) | (col(Credential.expires_at) > now))
            )
        ).scalar_one_or_none()
        if credential is None:
            return None

        owner = await load_user_id(credential.owner_user_id, include_sensitive=True)
        subject_type = AuthSubjectType(credential.subject_type)
        owner_email = "" if owner is None or owner.email is None else owner.email
        discord_id = None if owner is None else owner.discord_id
        inherits_owner_access = _credential_inherits_owner_access(credential.access_mode)
        is_softmax_team_member = inherits_owner_access and owner is not None and owner.is_softmax_team_member is True
        base_user = {
            "id": credential.owner_user_id,
            "email": owner_email,
            "subject_type": subject_type,
            "scopes": set(credential.scopes),
            "credential_id": credential.id,
            "discord_id": discord_id,
        }

        if subject_type == AuthSubjectType.PLAYER:
            player = (
                await session.execute(
                    select(Player)
                    .where(Player.player_id == credential.subject_id)
                    .where(Player.owner_user_id == credential.owner_user_id)
                    .where(col(Player.disabled_at).is_(None))
                )
            ).scalar_one_or_none()
            if player is None:
                return None
            return User(**base_user, subject_id=str(player.player_id))

        return User(
            **base_user,
            subject_id=credential.subject_id,
            is_softmax_team_member=is_softmax_team_member,
        )


def _apply_request_auth_overrides(request: Request, user: User) -> User:
    if can_access_team_routes(user) and request.headers.get("X-Act-As-External", "").lower() == "true":
        return user.model_copy(update={"is_softmax_team_member": False, "is_softmax_admin": False})
    return user


def _enforce_credential_scope(request: Request, user: User) -> None:
    if user.credential_id is None or user.subject_type != AuthSubjectType.USER or request.method in SAFE_METHODS:
        return
    if CredentialScope.WRITE not in user.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Credential is read-only and cannot access this route",
        )


@trace("auth.resolve_authenticated_user")
async def resolve_authenticated_user(request: Request) -> Optional[User]:
    user = get_authenticated_user_from_header(request)
    if user is None:
        token = _token_from_request(request)
        if not token:
            return None
        user = await validate_token_via_login_service(token)
        if user is None:
            return None
    user = _apply_request_auth_overrides(request, user)
    _enforce_credential_scope(request, user)
    return user


async def get_user(request: Request) -> Optional[User]:
    user = await resolve_authenticated_user(request)
    if not user or user.subject_type == AuthSubjectType.PLAYER:
        return None
    return user


async def get_user_with_admin(request: Request, *, allow_player: bool = False) -> Optional[User]:
    user = await resolve_authenticated_user(request)
    if not user or (user.subject_type == AuthSubjectType.PLAYER and not allow_player):
        return None
    if not can_access_team_routes(user):
        return user
    return await _populate_softmax_admin(user)


async def get_user_or_raise(request: Request) -> User:
    user = await resolve_authenticated_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Failed to authenticate",
        )
    return _coerce_user(user, allow_player=False)


async def get_user_subject_or_raise(request: Request) -> User:
    user = await get_user_or_raise(request)
    if user.subject_type != AuthSubjectType.USER or user.credential_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Credentials are not authorized for this route",
        )
    return user


async def get_softmax_user_or_raise(request: Request) -> User:
    user = await get_user_or_raise(request)
    if not can_access_team_routes(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a softmax team member",
        )
    return user


async def get_softmax_user_subject_or_raise(request: Request) -> User:
    user = await get_user_subject_or_raise(request)
    if not can_access_team_routes(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a softmax team member",
        )
    return user


async def get_softmax_admin_or_raise(request: Request) -> User:
    user = await get_softmax_user_or_raise(request)
    user = await _populate_softmax_admin(user)
    if not can_access_admin_routes(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a softmax admin",
        )
    return user


async def _no_auth() -> None:
    pass


# Dependency types for use in route decorators.
#
# These control runtime auth only. Public API visibility is separate — see docs_routes.py.
# To hide a specific endpoint from the public OpenAPI spec, use @exclude_from_public_docs.
ExternalUser = Annotated[User, Depends(get_user_or_raise)]  # 401 if not logged in
UserSubject = Annotated[User, Depends(get_user_subject_or_raise)]  # 403 for credentials
SoftmaxUser = Annotated[User, Depends(get_softmax_user_or_raise)]  # 403 if not softmax team
SoftmaxUserSubject = Annotated[
    User, Depends(get_softmax_user_subject_or_raise)
]  # 403 if not softmax team or user-subject
SoftmaxAdmin = Annotated[User, Depends(get_softmax_admin_or_raise)]  # 403 if not softmax admin
MaybeAuthenticatedUser = Annotated[Optional[User], Depends(get_user)]  # always succeeds, user may be None
NoAuthRequired = Annotated[None, Depends(_no_auth)]  # always succeeds, no-op


async def _populate_softmax_admin(user: User) -> User:
    if not can_access_team_routes(user):
        return user.model_copy(update={"is_softmax_admin": False})

    async with db_session(read_only=True) as session:
        user_settings = (
            await session.execute(select(UserSettings).where(UserSettings.user_id == user.id))
        ).scalar_one_or_none()

    return user.model_copy(update={"is_softmax_admin": False if user_settings is None else user_settings.admin})


@trace("auth.validate_token")
async def validate_token_via_login_service(token: str) -> Optional[User]:
    """Validate a machine token via the login service and return the user if valid.

    Returns None if the token is definitively invalid.
    Raises HTTPException(503) if the login service is unreachable or erroring,
    so callers don't confuse infrastructure failures with bad tokens.
    """
    if settings.DEBUG_USER_EMAIL and token == settings.DEBUG_USER_EMAIL:
        return User(
            id=settings.DEBUG_USER_EMAIL,
            email=settings.DEBUG_USER_EMAIL,
            subject_type=AuthSubjectType.USER,
            subject_id=settings.DEBUG_USER_EMAIL,
            is_softmax_team_member=True,
            is_softmax_admin=True,
        )

    local_user = await _local_credential_user(token)
    if local_user is not None:
        return local_user

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{settings.LOGIN_SERVICE_URL}/api/validate",
                headers={"Authorization": f"Bearer {token}"},
                timeout=5.0,
            )

            if response.status_code == 200:
                data = response.json()
                if data.get("valid"):
                    user_info = data.get("user", {})
                    return User(
                        id=user_info.get("id"),
                        email=user_info.get("email"),
                        subject_type=AuthSubjectType.USER,
                        subject_id=user_info.get("id"),
                        is_softmax_team_member=user_info.get("isSoftmaxTeamMember", False),
                        discord_id=user_info.get("discordId", None),
                    )
                return None

            if response.status_code >= 500:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Login service unavailable",
                )

            return None  # 4xx from login service → token is bad
    except HTTPException:
        raise
    except httpx.TransportError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Login service unreachable: {type(e).__name__}",
        ) from e
