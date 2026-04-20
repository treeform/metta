"""
Observatory backend treats users as opaque user ids. The ids are managed by softmax.com login service.

There are several ways to authenticate requests:

1) `X-User-Id` and `X-Auth-Secret` header pair, where `X-Auth-Secret` is the secret static key that is shared between
the backend and softmax.com login service. This is used for requests from softmax.com.

2) `Authorization` header with Bearer token (Observatory credentials resolve locally; legacy machineTokens
   fall back to remote validation via softmax.com /api/validate)

3) `X-Auth-Token` header (old machine-token path, remove once callers migrate to Authorization header)
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Optional
from uuid import UUID

import httpx
from fastapi import HTTPException, Request, status
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlmodel import col, select

from metta.app_backend.config import settings
from metta.app_backend.credential_tokens import get_token_hash, parse_token_prefix
from metta.app_backend.database import db_session
from metta.app_backend.models.credentials import (
    Credential,
    CredentialScope,
)
from metta.app_backend.models.players import Player
from metta.app_backend.models.user_settings import UserSettings
from metta.app_backend.user_data import load_user_id
from metta.common.otel.tracing import trace


class AuthSubjectType(StrEnum):
    USER = "user"
    PLAYER = "player"


class AuthMode(StrEnum):
    REQUIRED = "required"
    OPTIONAL = "optional"
    NONE = "none"


@dataclass(frozen=True)
class AuthPolicy:
    mode: AuthMode = AuthMode.REQUIRED
    allow_user_credentials: bool = True
    allow_player: bool = False
    require_softmax_team_member: bool = False
    require_softmax_admin: bool = False
    required_scopes: frozenset[str] = field(default_factory=frozenset)
    enforce_write_scope: bool = True


class AuthContext(BaseModel):
    id: str
    email: str
    is_softmax_team_member: bool = Field(default=False, alias="is_softmax_team_member")
    is_softmax_admin: bool = Field(default=False, alias="is_softmax_admin")
    discord_id: Optional[str] = Field(default=None)
    subject_type: AuthSubjectType = Field(default=AuthSubjectType.USER)
    subject_id: str | None = Field(default=None)
    scopes: set[str] = Field(default_factory=set)
    credential_id: UUID | None = Field(default=None)

    @property
    def is_player(self) -> bool:
        return self.subject_type == AuthSubjectType.PLAYER

    @property
    def is_user_credential(self) -> bool:
        return self.subject_type == AuthSubjectType.USER and self.credential_id is not None

    @property
    def owner_user_id(self) -> str:
        return self.id


def can_access_team_routes(principal: AuthContext | None) -> bool:
    return principal is not None and principal.is_softmax_team_member


def can_access_admin_routes(principal: AuthContext | None) -> bool:
    return principal is not None and principal.is_softmax_admin


def _normalize_required_scopes(required_scopes: Iterable[str | CredentialScope]) -> frozenset[str]:
    return frozenset(scope.value if isinstance(scope, CredentialScope) else scope for scope in required_scopes)


def _raise_player_not_authorized() -> None:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Player credentials are not authorized for this route",
    )


def _raise_credentials_not_authorized() -> None:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Credentials are not authorized for this route",
    )


def _raise_failed_to_authenticate() -> None:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Failed to authenticate",
    )


def _coerce_principal(principal: AuthContext, *, allow_player: bool) -> AuthContext:
    if principal.subject_type == AuthSubjectType.PLAYER and not allow_player:
        _raise_player_not_authorized()
    return principal


def get_authenticated_principal_from_header(request: Request) -> Optional[AuthContext]:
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
        return AuthContext(
            id=owner_user_id,
            email=owner_email,
            subject_type=AuthSubjectType.USER,
            subject_id=owner_user_id,
            is_softmax_team_member=is_softmax_team_member,
        )
    return None


def _token_from_request(request: Request) -> str | None:
    # TODO(old machine-token path): remove X-Auth-Token support once all callers use Authorization header
    token = request.headers.get("X-Auth-Token")
    if not token:
        authorization_header = request.headers.get("Authorization", "")
        if authorization_header.lower().startswith("bearer "):
            token = authorization_header.split(" ", 1)[1]
    return token


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def _local_credential_principal(token: str) -> AuthContext | None:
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
        is_softmax_team_member = (
            subject_type == AuthSubjectType.USER and owner is not None and owner.is_softmax_team_member is True
        )
        base_principal = {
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
            return AuthContext(**base_principal, subject_id=str(player.player_id))

        return AuthContext(
            **base_principal,
            subject_id=credential.subject_id,
            is_softmax_team_member=is_softmax_team_member,
        )


def _apply_request_auth_overrides(request: Request, principal: AuthContext) -> AuthContext:
    if can_access_team_routes(principal) and request.headers.get("X-Act-As-External", "").lower() == "true":
        return principal.model_copy(update={"is_softmax_team_member": False, "is_softmax_admin": False})
    return principal


def _enforce_write_scope(request: Request, principal: AuthContext, *, enforce_write_scope: bool) -> None:
    if (
        not enforce_write_scope
        or principal.credential_id is None
        or principal.subject_type != AuthSubjectType.USER
        or request.method in SAFE_METHODS
    ):
        return
    if CredentialScope.WRITE not in principal.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Credential is read-only and cannot access this route",
        )


def _enforce_required_scopes(principal: AuthContext, *, required_scopes: frozenset[str]) -> None:
    if not required_scopes or principal.credential_id is None:
        return
    missing_scopes = sorted(required_scopes - principal.scopes)
    if not missing_scopes:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Credential is missing required scopes: {', '.join(missing_scopes)}",
    )


@trace("auth.resolve_authenticated_user")
async def resolve_authenticated_principal(request: Request) -> Optional[AuthContext]:
    principal = get_authenticated_principal_from_header(request)
    if principal is None:
        token = _token_from_request(request)
        if not token:
            return None
        principal = await validate_token_via_login_service(
            token, from_validate_route=request.headers.get("X-From-Validate-Route", "").strip().lower() == "true"
        )
        if principal is None:
            return None
    return _apply_request_auth_overrides(request, principal)


async def get_optional_principal(
    request: Request,
    *,
    allow_player: bool = False,
    include_softmax_admin: bool = False,
) -> Optional[AuthContext]:
    principal = await resolve_authenticated_principal(request)
    if not principal or (principal.subject_type == AuthSubjectType.PLAYER and not allow_player):
        return None
    if include_softmax_admin and can_access_team_routes(principal):
        return await _populate_softmax_admin(principal)
    return principal


async def _resolve_principal_for_policy(request: Request, policy: AuthPolicy) -> AuthContext | None:
    principal = await resolve_authenticated_principal(request)
    if principal is None:
        if policy.mode == AuthMode.OPTIONAL:
            return None
        _raise_failed_to_authenticate()

    assert principal is not None
    if policy.mode == AuthMode.OPTIONAL and principal.is_player and not policy.allow_player:
        return None

    principal = _coerce_principal(principal, allow_player=policy.allow_player)
    if principal.is_user_credential and not policy.allow_user_credentials:
        _raise_credentials_not_authorized()

    _enforce_write_scope(request, principal, enforce_write_scope=policy.enforce_write_scope)
    _enforce_required_scopes(principal, required_scopes=policy.required_scopes)

    if policy.require_softmax_team_member or policy.require_softmax_admin:
        if not can_access_team_routes(principal):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User is not a softmax team member",
            )

    if policy.require_softmax_admin:
        principal = await _populate_softmax_admin(principal)
        if not can_access_admin_routes(principal):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User is not a softmax admin",
            )

    return principal


_AUTH_POLICY_ATTR = "__auth_policy__"


def _build_policy_dependency(policy: AuthPolicy):
    async def dependency(request: Request) -> AuthContext | None:
        return await _resolve_principal_for_policy(request, policy)

    setattr(dependency, _AUTH_POLICY_ATTR, policy)
    return dependency


def require_auth(
    *,
    allow_user_credentials: bool = True,
    allow_player: bool = False,
    require_softmax_team_member: bool = False,
    require_softmax_admin: bool = False,
    required_scopes: Iterable[str | CredentialScope] = (),
    enforce_write_scope: bool = True,
):
    return _build_policy_dependency(
        AuthPolicy(
            mode=AuthMode.REQUIRED,
            allow_user_credentials=allow_user_credentials,
            allow_player=allow_player,
            require_softmax_team_member=require_softmax_team_member,
            require_softmax_admin=require_softmax_admin,
            required_scopes=_normalize_required_scopes(required_scopes),
            enforce_write_scope=enforce_write_scope,
        )
    )


def maybe_auth(
    *,
    allow_user_credentials: bool = True,
    allow_player: bool = False,
    require_softmax_team_member: bool = False,
    require_softmax_admin: bool = False,
    required_scopes: Iterable[str | CredentialScope] = (),
    enforce_write_scope: bool = True,
):
    return _build_policy_dependency(
        AuthPolicy(
            mode=AuthMode.OPTIONAL,
            allow_user_credentials=allow_user_credentials,
            allow_player=allow_player,
            require_softmax_team_member=require_softmax_team_member,
            require_softmax_admin=require_softmax_admin,
            required_scopes=_normalize_required_scopes(required_scopes),
            enforce_write_scope=enforce_write_scope,
        )
    )


def no_auth():
    async def dependency() -> None:
        return None

    setattr(dependency, _AUTH_POLICY_ATTR, AuthPolicy(mode=AuthMode.NONE))
    return dependency


def _iter_dependants(dependant: Dependant):
    for dependency in dependant.dependencies:
        yield dependency
        yield from _iter_dependants(dependency)


def get_route_auth_policy(route: APIRoute) -> AuthPolicy | None:
    policies = [
        policy
        for dependant in _iter_dependants(route.dependant)
        if (policy := getattr(dependant.call, _AUTH_POLICY_ATTR, None)) is not None
    ]
    if not policies:
        return None
    if len(policies) > 1:
        raise RuntimeError(f"Expected exactly one auth policy for route {route.path}, found {len(policies)}")
    return policies[0]


async def _populate_softmax_admin(principal: AuthContext) -> AuthContext:
    if not can_access_team_routes(principal):
        return principal.model_copy(update={"is_softmax_admin": False})

    async with db_session(read_only=True) as session:
        user_settings = (
            await session.execute(select(UserSettings).where(UserSettings.user_id == principal.id))
        ).scalar_one_or_none()

    return principal.model_copy(update={"is_softmax_admin": False if user_settings is None else user_settings.admin})


@trace("auth.validate_token")
async def validate_token_via_login_service(token: str, *, from_validate_route: bool = False) -> Optional[AuthContext]:
    # TODO(old machine-token path): remove the remote /api/validate call once softmax.com
    # no longer issues machineTokens and all tokens resolve locally via _local_credential_principal
    if settings.DEBUG_USER_EMAIL and token == settings.DEBUG_USER_EMAIL:
        return AuthContext(
            id=settings.DEBUG_USER_EMAIL,
            email=settings.DEBUG_USER_EMAIL,
            subject_type=AuthSubjectType.USER,
            subject_id=settings.DEBUG_USER_EMAIL,
            is_softmax_team_member=True,
            is_softmax_admin=True,
        )

    local_principal = await _local_credential_principal(token)
    if local_principal is not None:
        return local_principal

    if from_validate_route:
        return None  # break the infinite loop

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
                    return AuthContext(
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
