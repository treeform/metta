import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlmodel import col, select

from cogames.coworld.types import CoworldManifest
from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.database import db_session
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.v2.models import Coworld, CoworldId, CoworldPublic

SUBMITTER_AUTH = Depends(require_auth(allow_player=True))
MAX_COWORLD_MANIFEST_SIZE_BYTES = 1024 * 1024


class CoworldManifestUploadRequest(BaseModel):
    manifest: dict[str, Any] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> "CoworldManifestUploadRequest":
        CoworldManifest.model_validate(self.manifest)
        return self


class CoworldUploadResponse(BaseModel):
    id: CoworldId
    name: str
    version: str
    manifest: dict[str, Any]
    manifest_hash: str
    size_bytes: int


def _manifest_game_metadata(manifest: dict[str, Any]) -> tuple[str, str]:
    coworld_manifest = CoworldManifest.model_validate(manifest)
    return coworld_manifest.game.name, coworld_manifest.game.version


def _manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()


def _manifest_hash(body: bytes) -> str:
    return f"sha256:{hashlib.sha256(body).hexdigest()}"


@public_api
def create_coworld_router() -> APIRouter:
    router = APIRouter(prefix="/v2/coworlds", tags=["coworlds"])

    @router.get("")
    @timed_http_handler
    async def list_coworlds(
        limit: int = Query(default=200, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        user: AuthContext = SUBMITTER_AUTH,
    ) -> list[CoworldPublic]:
        async with db_session(read_only=True) as session:
            result = await session.execute(
                select(Coworld)
                .where(col(Coworld.user_id) == user.id)
                .order_by(col(Coworld.created_at).desc(), col(Coworld.name).asc(), col(Coworld.version).asc())
                .offset(offset)
                .limit(limit)
            )
            rows = result.scalars().all()
        return [CoworldPublic.model_validate(row) for row in rows]

    @router.get("/{coworld_id}")
    @timed_http_handler
    async def get_coworld(
        coworld_id: CoworldId,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> CoworldPublic:
        async with db_session(read_only=True) as session:
            coworld = (
                await session.execute(
                    select(Coworld).where(
                        col(Coworld.coworld_id) == coworld_id,
                        col(Coworld.user_id) == user.id,
                    )
                )
            ).scalar_one_or_none()
        if coworld is None:
            raise HTTPException(status_code=404, detail=f"Coworld {coworld_id} not found")
        return CoworldPublic.model_validate(coworld)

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
