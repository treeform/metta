import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlmodel import col, select

from cogames.coworld.schema_validation import coworld_manifest_validation_errors
from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.database import db_session
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.v2.models import Coworld, CoworldId

SUBMITTER_AUTH = Depends(require_auth(allow_player=True))
MAX_COWORLD_MANIFEST_SIZE_BYTES = 1024 * 1024


class CoworldGameMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str = Field(min_length=1)
    version: str = Field(min_length=1)


class CoworldManifestMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    game: CoworldGameMetadata


class CoworldManifestUploadRequest(BaseModel):
    manifest: dict[str, Any] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> "CoworldManifestUploadRequest":
        CoworldManifestMetadata.model_validate(self.manifest)
        errors = coworld_manifest_validation_errors(self.manifest)
        if errors:
            raise ValueError(errors[0])
        return self


class CoworldUploadResponse(BaseModel):
    id: CoworldId
    name: str
    version: str
    manifest: dict[str, Any]
    manifest_hash: str
    size_bytes: int


def _manifest_game_metadata(manifest: dict[str, Any]) -> tuple[str, str]:
    metadata = CoworldManifestMetadata.model_validate(manifest)
    return metadata.game.name, metadata.game.version


def _manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()


def _manifest_hash(body: bytes) -> str:
    return f"sha256:{hashlib.sha256(body).hexdigest()}"


@public_api
def create_coworld_router() -> APIRouter:
    router = APIRouter(prefix="/v2/coworlds", tags=["coworlds"])

    @router.post("/upload")
    @timed_http_handler
    async def upload_coworld_manifest(
        request: CoworldManifestUploadRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> CoworldUploadResponse:
        name, version = _manifest_game_metadata(request.manifest)
        body = _manifest_bytes(request.manifest)
        size_bytes = len(body)
        if size_bytes > MAX_COWORLD_MANIFEST_SIZE_BYTES:
            raise HTTPException(
                413,
                f"Coworld manifest too large: {size_bytes / 1024:.0f} KB "
                f"(max {MAX_COWORLD_MANIFEST_SIZE_BYTES // 1024} KB)",
            )

        digest = _manifest_hash(body)
        async with db_session() as session:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"coworld:{user.id}:{name}:{version}"},
            )
            existing = (
                await session.execute(
                    select(Coworld).where(
                        col(Coworld.user_id) == user.id,
                        col(Coworld.name) == name,
                        col(Coworld.version) == version,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.manifest_hash != digest:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Coworld {name}:{version} already exists with a different manifest",
                    )
                return CoworldUploadResponse(
                    id=existing.coworld_id,
                    name=existing.name,
                    version=existing.version,
                    manifest=existing.manifest,
                    manifest_hash=existing.manifest_hash,
                    size_bytes=existing.size_bytes,
                )

            coworld = Coworld(
                user_id=user.id,
                name=name,
                version=version,
                manifest=request.manifest,
                manifest_hash=digest,
                size_bytes=size_bytes,
            )
            session.add(coworld)
            await session.commit()
            await session.refresh(coworld)

        return CoworldUploadResponse(
            id=coworld.coworld_id,
            name=coworld.name,
            version=coworld.version,
            manifest=coworld.manifest,
            manifest_hash=coworld.manifest_hash,
            size_bytes=coworld.size_bytes,
        )

    return router
