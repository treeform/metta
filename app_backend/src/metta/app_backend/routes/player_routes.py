from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.config import settings
from metta.app_backend.credential_tokens import (
    generate_token_pair,
    generate_token_preview,
)
from metta.app_backend.database import db_session
from metta.app_backend.models.credentials import (
    Credential,
    CredentialScope,
    CredentialSubjectType,
    CredentialTokenPrefix,
)
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.queries.player_queries import get_or_create_default_player
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.user_data import Ownable

DIRECT_USER_AUTH = Depends(require_auth(allow_user_credentials=False))
USER_AUTH = Depends(require_auth())
MAX_ACTIVE_PLAYERS_PER_USER = 2


class PlayerResponse(Ownable):
    id: PlayerId
    name: str
    is_default: bool
    avatar_url: str | None = None
    created_at: datetime
    disabled_at: datetime | None = None

    @classmethod
    def from_model(cls, player: Player) -> "PlayerResponse":
        return cls(
            id=player.player_id,
            name=player.name,
            is_default=player.is_default,
            avatar_url=player.avatar_url,
            user_id=player.owner_user_id,
            created_at=player.created_at,
            disabled_at=player.disabled_at,
        )


class PlayerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class PlayerRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class PlayerCredentialDeleteResponse(BaseModel):
    id: UUID


class PlayerCredentialResponseBase(BaseModel):
    id: UUID
    player_id: PlayerId
    name: str
    token_preview: str
    created_at: datetime
    expires_at: datetime | None = None
    scopes: list[str]

    @classmethod
    def from_model(cls, credential: Credential) -> "PlayerCredentialResponseBase":
        return cls(
            id=credential.id,
            player_id=PlayerId.validate(credential.subject_id),
            name=credential.name,
            token_preview=credential.token_preview,
            created_at=credential.created_at,
            expires_at=credential.expires_at,
            scopes=credential.scopes,
        )


class PlayerCredentialCreateRequest(BaseModel):
    name: str
    scopes: list[CredentialScope] = Field(default_factory=list)


class PlayerCredentialCreateResponse(PlayerCredentialResponseBase):
    token: str


class PlayerLoginResponse(BaseModel):
    player_id: PlayerId
    token: str
    expires_at: datetime


async def _get_owned_player(player_id: PlayerId, owner_user_id: str) -> Player:
    async with db_session(read_only=True) as session:
        player = (
            await session.execute(
                select(Player)
                .where(Player.player_id == player_id)
                .where(Player.owner_user_id == owner_user_id)
                .where(col(Player.disabled_at).is_(None))
            )
        ).scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail=f"Player {player_id} not found")
    return player


async def _lock_player_creation(session: AsyncSession, owner_user_id: str) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:owner_user_id))"), {"owner_user_id": owner_user_id}
    )


async def _count_active_players(session: AsyncSession, owner_user_id: str) -> int:
    return (
        await session.execute(
            select(func.count())
            .select_from(Player)
            .where(Player.owner_user_id == owner_user_id)
            .where(col(Player.disabled_at).is_(None))
        )
    ).scalar_one()


def _build_player_credential(
    *,
    owner_user_id: str,
    player_id: PlayerId,
    name: str,
    scopes: list[str],
    expires_at: datetime | None = None,
) -> tuple[Credential, str]:
    token, hashed_token = generate_token_pair(prefix=CredentialTokenPrefix.PLAYER)
    credential = Credential(
        owner_user_id=owner_user_id,
        name=name,
        subject_type=CredentialSubjectType.PLAYER,
        subject_id=str(player_id),
        token_hash=hashed_token,
        token_preview=generate_token_preview(token),
        token_prefix=CredentialTokenPrefix.PLAYER,
        scopes=scopes,
        expires_at=expires_at,
    )
    return credential, token


@public_api
def create_players_router() -> APIRouter:
    router = APIRouter(tags=["players"])

    @router.get("/players")
    @timed_http_handler
    async def list_players(
        user: AuthContext = USER_AUTH,
    ) -> list[PlayerResponse]:
        async with db_session() as session:
            await get_or_create_default_player(session, user)
            await session.commit()
            players = (
                (
                    await session.execute(
                        select(Player)
                        .where(Player.owner_user_id == user.id)
                        .where(col(Player.disabled_at).is_(None))
                        .order_by(col(Player.is_default).desc(), col(Player.created_at).desc())
                    )
                )
                .scalars()
                .unique()
                .all()
            )
        return [PlayerResponse.from_model(player) for player in players]

    @router.post("/players")
    @timed_http_handler
    async def create_player(
        request: PlayerCreateRequest,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> PlayerResponse:
        async with db_session() as session:
            await _lock_player_creation(session, user.id)
            active_player_count = await _count_active_players(session, user.id)
            if active_player_count >= MAX_ACTIVE_PLAYERS_PER_USER:
                raise HTTPException(
                    status_code=409,
                    detail=f"Users are limited to {MAX_ACTIVE_PLAYERS_PER_USER} active players",
                )
            player = Player(owner_user_id=user.id, name=request.name)
            session.add(player)
            try:
                await session.commit()
            except IntegrityError as e:
                raise HTTPException(status_code=409, detail=f"Player with name {request.name} already exists") from e
            await session.refresh(player)
        return PlayerResponse.from_model(player)

    @router.patch("/players/{player_id}")
    @timed_http_handler
    async def rename_player(
        player_id: PlayerId,
        request: PlayerRenameRequest,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> PlayerResponse:
        new_name = request.name.strip()
        if not new_name:
            raise HTTPException(status_code=400, detail="Player name cannot be empty")
        async with db_session() as session:
            player = (
                await session.execute(
                    select(Player)
                    .where(Player.player_id == player_id)
                    .where(Player.owner_user_id == user.id)
                    .where(col(Player.disabled_at).is_(None))
                )
            ).scalar_one_or_none()
            if player is None:
                raise HTTPException(status_code=404, detail=f"Player {player_id} not found")
            player.name = new_name
            session.add(player)
            try:
                await session.commit()
            except IntegrityError as e:
                raise HTTPException(status_code=409, detail=f"Player with name {new_name} already exists") from e
            await session.refresh(player)
        return PlayerResponse.from_model(player)

    @router.post("/players/{player_id}/default")
    @timed_http_handler
    async def set_default_player(
        player_id: PlayerId,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> PlayerResponse:
        async with db_session() as session:
            player = (
                await session.execute(
                    select(Player)
                    .where(Player.player_id == player_id)
                    .where(Player.owner_user_id == user.id)
                    .where(col(Player.disabled_at).is_(None))
                )
            ).scalar_one_or_none()
            if player is None:
                raise HTTPException(status_code=404, detail=f"Player {player_id} not found")

            current_defaults = (
                (
                    await session.execute(
                        select(Player).where(Player.owner_user_id == user.id).where(col(Player.is_default).is_(True))
                    )
                )
                .scalars()
                .all()
            )
            for current_default in current_defaults:
                current_default.is_default = False
                session.add(current_default)
            await session.flush()

            player.is_default = True
            session.add(player)
            await session.commit()
            await session.refresh(player)
        return PlayerResponse.from_model(player)

    @router.get("/players/{player_id}/credentials")
    @timed_http_handler
    async def list_player_credentials(
        player_id: PlayerId,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> list[PlayerCredentialResponseBase]:
        await _get_owned_player(player_id, user.id)
        async with db_session(read_only=True) as session:
            credentials = (
                (
                    await session.execute(
                        select(Credential)
                        .where(Credential.owner_user_id == user.id)
                        .where(Credential.subject_type == CredentialSubjectType.PLAYER)
                        .where(Credential.subject_id == str(player_id))
                        .where(col(Credential.revoked_at).is_(None))
                        .order_by(col(Credential.created_at).desc())
                    )
                )
                .scalars()
                .unique()
                .all()
            )
        return [PlayerCredentialResponseBase.from_model(credential) for credential in credentials]

    @router.post("/players/{player_id}/credentials")
    @timed_http_handler
    async def create_player_credential(
        player_id: PlayerId,
        request: PlayerCredentialCreateRequest,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> PlayerCredentialCreateResponse:
        player = await _get_owned_player(player_id, user.id)
        credential, token = _build_player_credential(
            owner_user_id=user.id,
            player_id=player.player_id,
            name=request.name,
            scopes=sorted({scope.value for scope in request.scopes}),
        )
        async with db_session() as session:
            session.add(credential)
            try:
                await session.commit()
            except IntegrityError as e:
                raise HTTPException(
                    status_code=409,
                    detail=f"Credential with name {request.name} already exists",
                ) from e
            await session.refresh(credential)
        return PlayerCredentialCreateResponse(
            **PlayerCredentialResponseBase.from_model(credential).model_dump(),
            token=token,
        )

    @router.post("/players/{player_id}/login")
    @timed_http_handler
    async def login_player(
        player_id: PlayerId,
        user: AuthContext = USER_AUTH,
    ) -> PlayerLoginResponse:
        player = await _get_owned_player(player_id, user.id)
        credential, token = _build_player_credential(
            owner_user_id=user.id,
            player_id=player.player_id,
            name=f"session-{uuid4()}",
            scopes=[],
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.PLAYER_LOGIN_TTL_SECONDS),
        )
        async with db_session() as session:
            session.add(credential)
            await session.commit()
            await session.refresh(credential)
        assert credential.expires_at is not None
        return PlayerLoginResponse(
            player_id=player.player_id,
            token=token,
            expires_at=credential.expires_at,
        )

    @router.delete("/players/{player_id}/credentials/{credential_id}")
    @timed_http_handler
    async def revoke_player_credential(
        player_id: PlayerId,
        credential_id: UUID,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> PlayerCredentialDeleteResponse:
        await _get_owned_player(player_id, user.id)
        async with db_session() as session:
            credential = (
                await session.execute(
                    select(Credential)
                    .where(Credential.id == credential_id)
                    .where(Credential.owner_user_id == user.id)
                    .where(Credential.subject_type == CredentialSubjectType.PLAYER)
                    .where(Credential.subject_id == str(player_id))
                    .where(col(Credential.revoked_at).is_(None))
                )
            ).scalar_one_or_none()
            if credential is None:
                raise HTTPException(status_code=404, detail=f"Credential {credential_id} not found")
            credential.revoked_at = datetime.now(UTC)
            await session.commit()
        return PlayerCredentialDeleteResponse(id=credential_id)

    return router
