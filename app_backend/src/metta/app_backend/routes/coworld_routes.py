import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api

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
    def validate_game_metadata(self) -> "CoworldManifestUploadRequest":
        CoworldManifestMetadata.model_validate(self.manifest)
        return self


class CoworldUploadResponse(BaseModel):
    upload_id: uuid.UUID
    name: str
    version: str
    manifest: dict[str, Any]
    size_bytes: int


def _manifest_game_metadata(manifest: dict[str, Any]) -> tuple[str, str]:
    metadata = CoworldManifestMetadata.model_validate(manifest)
    return metadata.game.name, metadata.game.version


@public_api
def create_coworld_router() -> APIRouter:
    router = APIRouter(prefix="/v2/coworlds", tags=["coworlds"])

    @router.post("/upload")
    @timed_http_handler
    async def upload_coworld_manifest(
        request: CoworldManifestUploadRequest,
        _user: AuthContext = SUBMITTER_AUTH,
    ) -> CoworldUploadResponse:
        name, version = _manifest_game_metadata(request.manifest)
        body = json.dumps(request.manifest, sort_keys=True, separators=(",", ":")).encode()
        size_bytes = len(body)
        if size_bytes > MAX_COWORLD_MANIFEST_SIZE_BYTES:
            raise HTTPException(
                413,
                f"Coworld manifest too large: {size_bytes / 1024:.0f} KB "
                f"(max {MAX_COWORLD_MANIFEST_SIZE_BYTES // 1024} KB)",
            )

        upload_id = uuid.uuid4()
        return CoworldUploadResponse(
            upload_id=upload_id,
            name=name,
            version=version,
            manifest=request.manifest,
            size_bytes=size_bytes,
        )

    return router
