import asyncio
import hashlib
import json
import ssl
from copy import deepcopy
from typing import Any
from uuid import UUID

import httpx
import websockets
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlmodel import col, select

from cogames.coworld.types import CoworldManifest
from metta.app_backend.auth import AuthContext, no_auth, require_auth
from metta.app_backend.database import db_session
from metta.app_backend.job_runner.dispatcher import coworld_replay_proxy_target, create_coworld_replay_session
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.coworld_job_payloads import hydrate_coworld_manifest_for_runner
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.v2.models import Coworld, CoworldId, CoworldPublic

SUBMITTER_AUTH = Depends(require_auth(allow_player=True))
PUBLIC_AUTH = Depends(no_auth())
TEAM_AUTH = Depends(require_auth(require_softmax_team_member=True))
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


class CoworldReplaySessionRequest(BaseModel):
    coworld_id: CoworldId
    replay_uri: str


class CoworldReplaySessionResponse(BaseModel):
    viewer_url: str


async def _websocket_to_upstream(websocket: WebSocket, upstream: Any) -> None:
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            await upstream.close()
            return
        if message.get("text") is not None:
            await upstream.send(message["text"])
        elif message.get("bytes") is not None:
            await upstream.send(message["bytes"])


async def _upstream_to_websocket(websocket: WebSocket, upstream: Any) -> None:
    async for message in upstream:
        if isinstance(message, bytes):
            await websocket.send_bytes(message)
        else:
            await websocket.send_text(message)


def _manifest_game_metadata(manifest: dict[str, Any]) -> tuple[str, str]:
    coworld_manifest = CoworldManifest.model_validate(manifest)
    return coworld_manifest.game.name, coworld_manifest.game.version


def _manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()


def _manifest_hash(body: bytes) -> str:
    return f"sha256:{hashlib.sha256(body).hexdigest()}"


def _is_container_image_id(image: str) -> bool:
    return image.startswith(ContainerImageId.prefix)


def _container_image_ids(value: Any) -> set[ContainerImageId]:
    if isinstance(value, str):
        return {ContainerImageId(value)} if _is_container_image_id(value) else set()
    if isinstance(value, list):
        return set().union(*(_container_image_ids(item) for item in value))
    if isinstance(value, dict):
        return set().union(*(_container_image_ids(item) for item in value.values()))
    return set()


def _replace_container_image_ids(value: Any, replacements: dict[ContainerImageId, str | None]) -> Any:
    if isinstance(value, str) and _is_container_image_id(value):
        return replacements[ContainerImageId(value)]
    if isinstance(value, list):
        for index, item in enumerate(value):
            value[index] = _replace_container_image_ids(item, replacements)
    if isinstance(value, dict):
        for key, item in value.items():
            value[key] = _replace_container_image_ids(item, replacements)
    return value


async def _manifest_with_public_images(manifest: dict[str, Any], user_id: str) -> dict[str, Any]:
    CoworldManifest.model_validate(manifest)
    upload_manifest = deepcopy(manifest)
    image_ids = _container_image_ids(upload_manifest)
    if not image_ids:
        return upload_manifest

    async with db_session() as session:
        images = (
            await session.execute(
                select(ContainerImage).where(
                    col(ContainerImage.user_id) == user_id,
                    col(ContainerImage.container_image_id).in_(sorted(image_ids)),
                )
            )
        ).scalars()

    public_images = {image.container_image_id: image.public_image_uri for image in images}
    missing = sorted(
        image_id for image_id in image_ids if image_id not in public_images or public_images[image_id] is None
    )
    if missing:
        raise HTTPException(status_code=409, detail=f"Coworld public image(s) are not ready: {missing}")

    return _replace_container_image_ids(upload_manifest, public_images)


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
    async def get_coworld_manifest(
        coworld_id: CoworldId,
        _user: None = PUBLIC_AUTH,
    ) -> CoworldUploadResponse:
        async with db_session(read_only=True) as session:
            coworld = (
                await session.execute(
                    select(Coworld).where(
                        col(Coworld.coworld_id) == coworld_id,
                    )
                )
            ).scalar_one_or_none()
        if coworld is None:
            raise HTTPException(status_code=404, detail=f"Coworld {coworld_id} not found")
        return CoworldUploadResponse(
            id=coworld.coworld_id,
            name=coworld.name,
            version=coworld.version,
            manifest=await _manifest_with_public_images(coworld.manifest, coworld.user_id),
            manifest_hash=coworld.manifest_hash,
            size_bytes=coworld.size_bytes,
        )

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

    @router.post("/replays/session")
    @timed_http_handler
    async def create_replay_session(
        request: CoworldReplaySessionRequest,
        _user: AuthContext = TEAM_AUTH,
    ) -> CoworldReplaySessionResponse:
        async with db_session(read_only=True) as session:
            coworld = (
                await session.execute(select(Coworld).where(col(Coworld.coworld_id) == request.coworld_id))
            ).scalar_one_or_none()
        if coworld is None:
            raise HTTPException(status_code=404, detail=f"Coworld {request.coworld_id} not found")

        manifest = CoworldManifest.model_validate(await hydrate_coworld_manifest_for_runner(coworld))
        viewer_url = await asyncio.to_thread(create_coworld_replay_session, manifest, request.replay_uri)
        return CoworldReplaySessionResponse(viewer_url=viewer_url)

    @router.get("/replays/sessions/{session_id}/proxy/{path:path}", include_in_schema=False)
    @timed_http_handler
    async def proxy_replay_session_http(
        session_id: UUID,
        path: str,
        request: Request,
        _user: AuthContext | None = PUBLIC_AUTH,
    ) -> Response:
        target_url, ca_path, headers = await asyncio.to_thread(coworld_replay_proxy_target, session_id, path, "http")
        if request.url.query:
            target_url = f"{target_url}?{request.url.query}"

        async with httpx.AsyncClient(verify=ca_path or True) as client:
            upstream = await client.get(target_url, headers=headers)

        response_headers = {}
        content_type = upstream.headers.get("Content-Type")
        if content_type:
            response_headers["Content-Type"] = content_type
        return Response(upstream.content, status_code=upstream.status_code, headers=response_headers)

    @router.websocket("/replays/sessions/{session_id}/proxy/{path:path}")
    async def proxy_replay_session_websocket(websocket: WebSocket, session_id: UUID, path: str) -> None:
        target_url, ca_path, headers = await asyncio.to_thread(coworld_replay_proxy_target, session_id, path, "ws")
        if websocket.url.query:
            target_url = f"{target_url}?{websocket.url.query}"
        ssl_context = ssl.create_default_context(cafile=ca_path) if target_url.startswith("wss://") else None

        async with websockets.connect(target_url, additional_headers=headers, ssl=ssl_context) as upstream:
            await websocket.accept()
            upstream_task = asyncio.create_task(_upstream_to_websocket(websocket, upstream))
            downstream_task = asyncio.create_task(_websocket_to_upstream(websocket, upstream))
            done, pending = await asyncio.wait(
                {upstream_task, downstream_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                task.result()

    return router
