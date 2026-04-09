from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.credential_tokens import (
    generate_token_pair,
    generate_token_preview,
)
from metta.app_backend.database import db_session
from metta.app_backend.models.credentials import (
    Credential,
    CredentialAccessMode,
    CredentialScope,
    CredentialSubjectType,
    CredentialTokenPrefix,
)
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.user_data import Ownable

DIRECT_USER_AUTH = Depends(require_auth(allow_user_credentials=False))


class CredentialResponseBase(Ownable):
    id: UUID
    name: str
    access_mode: CredentialAccessMode
    token_preview: str
    created_at: datetime
    expires_at: datetime | None = None
    scopes: list[str]

    @classmethod
    def from_model(
        cls,
        credential: Credential,
    ) -> "CredentialResponseBase":
        return cls(
            id=credential.id,
            name=credential.name,
            user_id=credential.owner_user_id,
            access_mode=CredentialAccessMode(credential.access_mode),
            token_preview=credential.token_preview,
            created_at=credential.created_at,
            expires_at=credential.expires_at,
            scopes=credential.scopes,
        )


class CredentialCreateRequest(BaseModel):
    name: str
    access_mode: CredentialAccessMode = CredentialAccessMode.EXTERNAL
    scopes: list[CredentialScope] = Field(default_factory=lambda: [CredentialScope.WRITE])


class CredentialCreateResponse(CredentialResponseBase):
    token: str


class CredentialDeleteResponse(BaseModel):
    id: UUID


def create_credentials_router() -> APIRouter:
    router = APIRouter(prefix="/credentials", tags=["credentials"])

    @router.post("")
    @timed_http_handler
    async def create_user_credential(
        request: CredentialCreateRequest,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> CredentialCreateResponse:
        if request.access_mode == CredentialAccessMode.INHERIT_OWNER:
            raise HTTPException(
                status_code=400,
                detail="inherit_owner credentials are deprecated and can no longer be created",
            )
        token, hashed_token = generate_token_pair(prefix=CredentialTokenPrefix.USER)
        preview = generate_token_preview(token)

        async with db_session() as session:
            credential = Credential(
                name=request.name,
                owner_user_id=user.id,
                subject_type=CredentialSubjectType.USER,
                subject_id=user.id,
                access_mode=request.access_mode,
                token_hash=hashed_token,
                token_prefix=CredentialTokenPrefix.USER,
                token_preview=preview,
                scopes=sorted({scope.value for scope in request.scopes}),
            )
            session.add(credential)
            try:
                await session.commit()
            except IntegrityError as e:
                raise HTTPException(
                    status_code=409,
                    detail=f"Credential with name {request.name} already exists",
                ) from e

            await session.refresh(credential)
            base = CredentialResponseBase.from_model(credential)
            return CredentialCreateResponse(**base.model_dump(), token=token)

    @router.get("")
    @timed_http_handler
    async def list_user_credentials(
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> list[CredentialResponseBase]:
        async with db_session(read_only=True) as session:
            credentials = (
                (
                    await session.execute(
                        select(Credential)
                        .where(Credential.owner_user_id == user.id)
                        .where(Credential.subject_type == CredentialSubjectType.USER)
                        .where(Credential.subject_id == user.id)
                        .where(col(Credential.revoked_at).is_(None))
                        .order_by(col(Credential.created_at).desc())
                    )
                )
                .scalars()
                .unique()
                .all()
            )
        return [CredentialResponseBase.from_model(credential) for credential in credentials]

    @router.delete("/{credential_id}")
    @timed_http_handler
    async def delete_user_credential(
        credential_id: UUID,
        user: AuthContext = DIRECT_USER_AUTH,
    ) -> CredentialDeleteResponse:
        async with db_session() as session:
            result = await session.execute(
                select(Credential)
                .where(Credential.id == credential_id)
                .where(Credential.owner_user_id == user.id)
                .where(Credential.subject_type == CredentialSubjectType.USER)
                .where(Credential.subject_id == user.id)
                .where(col(Credential.revoked_at).is_(None))
            )
            credential = result.scalar_one_or_none()
            if credential is None:
                raise HTTPException(status_code=404, detail=f"Credential {credential_id} not found")

            credential.revoked_at = datetime.now(UTC)
            await session.commit()
            return CredentialDeleteResponse(id=credential_id)

    return router
