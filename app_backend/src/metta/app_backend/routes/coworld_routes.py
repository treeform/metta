import asyncio
import copy
import hashlib
import json
import secrets
import ssl
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
import websockets
from coworld.manifest_validation import game_config_with_tokens, infer_fixed_token_count
from coworld.schema_validation import validate_json_schema
from coworld.types import CoworldManifest
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext, maybe_auth, no_auth, require_auth
from metta.app_backend.coworld.manifest_images import (
    resolve_coworld_manifest,
    resolve_coworld_manifest_for_display,
    validate_stored_coworld_manifest_images,
)
from metta.app_backend.database import db_session
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.job_runner.coworld_play import (
    coworld_play_proxy_target,
    coworld_play_proxy_url,
    coworld_play_proxy_ws_url,
    coworld_play_runtime_status,
    coworld_play_session_ready,
    create_coworld_play_session,
    terminate_coworld_play_session,
)
from metta.app_backend.job_runner.dispatcher import (
    coworld_replay_pool_name,
    coworld_replay_proxy_target,
    coworld_replay_session_ready,
    create_coworld_replay_session,
)
from metta.app_backend.models.players import Player
from metta.app_backend.queries.player_queries import get_or_create_default_player
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.v2.coworlds import (
    coworld_upload_should_be_canonical,
    coworld_version_key,
    normalize_coworld_version,
)
from metta.app_backend.v2.models import Coworld, CoworldId, CoworldPlaySession, CoworldPublic, PlaySessionId

SUBMITTER_AUTH = Depends(require_auth(allow_player=True))
PUBLIC_AUTH = Depends(no_auth())
OPTIONAL_AUTH = Depends(maybe_auth(allow_player=True))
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
    canonical: bool


class CoworldPlaySessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coworld_id: CoworldId
    variant_id: str | None = None
    game_config: dict[str, Any] | None = None
    allow_spectators: bool = False


class CoworldPlaySessionCreateResponse(BaseModel):
    session_id: PlaySessionId
    join_url: str
    lobby_url: str
    player_count: int
    global_url: str | None


class CoworldReplaySessionRequest(BaseModel):
    coworld_id: CoworldId
    replay_uri: str


class CoworldReplaySessionResponse(BaseModel):
    viewer_url: str


class PlaySessionPlayerResponse(BaseModel):
    slot: int
    label: str
    user_id: str | None = None
    player_id: str | None = None
    player_name: str | None = None
    joined_at: datetime | None = None


class HostedPlaySessionResponse(BaseModel):
    session_id: PlaySessionId
    game_name: str
    player_count: int
    slots_filled: int
    allow_spectators: bool
    status: str
    created_at: datetime
    expires_at: datetime
    ended_at: datetime | None
    lobby_url: str
    global_url: str | None
    players: list[PlaySessionPlayerResponse]
    can_terminate: bool


class PlaySessionStateResponse(BaseModel):
    game_name: str
    player_count: int
    slots_filled: int
    allow_spectators: bool
    global_url: str | None
    status: str
    players: list[PlaySessionPlayerResponse] = Field(default_factory=list)


class JoinResponse(BaseModel):
    player_url: str
    slot: int
    player: PlaySessionPlayerResponse


class TerminatePlaySessionResponse(BaseModel):
    session_id: PlaySessionId
    status: str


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


async def _proxy_websocket_until_done(websocket: Any, upstream: Any, timeout_seconds: float) -> None:
    upstream_task = asyncio.create_task(_upstream_to_websocket(websocket, upstream))
    downstream_task = asyncio.create_task(_websocket_to_upstream(websocket, upstream))
    done, pending = await asyncio.wait(
        {upstream_task, downstream_task},
        timeout=timeout_seconds,
        return_when=asyncio.FIRST_COMPLETED,
    )
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    if not done:
        await upstream.close()
        await websocket.close(code=1000, reason="Replay session expired")
        return
    for task in done:
        task.result()


def _manifest_game_metadata(manifest: dict[str, Any]) -> tuple[str, str]:
    coworld_manifest = CoworldManifest.model_validate(manifest)
    return coworld_manifest.game.name, normalize_coworld_version(coworld_manifest.game.version)


def _manifest_with_version(manifest: dict[str, Any], version: str) -> dict[str, Any]:
    normalized_manifest = copy.deepcopy(manifest)
    game = normalized_manifest["game"]
    assert isinstance(game, dict)
    game["version"] = version
    return normalized_manifest


def _resolve_game_config(
    manifest: CoworldManifest,
    variant_id: str | None,
    custom_config: dict[str, Any] | None,
) -> dict[str, Any]:
    if custom_config is not None:
        return dict(custom_config)
    if variant_id is not None:
        for variant in manifest.variants:
            if variant.id == variant_id:
                return dict(variant.game_config)
        raise HTTPException(status_code=400, detail=f"Variant {variant_id!r} not found in manifest")
    return dict(manifest.variants[0].game_config)


def _manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()


def _manifest_hash(body: bytes) -> str:
    return f"sha256:{hashlib.sha256(body).hexdigest()}"


def _play_session_id(session_id: UUID) -> PlaySessionId:
    return PlaySessionId.validate(f"ps_{session_id}")


def _player_responses(player_count: int, player_claims: list[dict[str, Any]]) -> list[PlaySessionPlayerResponse]:
    claims_by_slot = {int(claim["slot"]): claim for claim in player_claims}
    players = []
    for slot in range(player_count):
        claim = claims_by_slot.get(slot, {})
        players.append(
            PlaySessionPlayerResponse(
                slot=slot,
                label=claim.get("label") or f"Player {slot + 1}",
                user_id=claim.get("user_id"),
                player_id=claim.get("player_id"),
                player_name=claim.get("player_name"),
                joined_at=claim.get("joined_at"),
            )
        )
    return players


def _play_client_url(
    session_id: PlaySessionId,
    client_path: str,
    websocket_path: str,
    query: dict[str, str | int] | None = None,
) -> str:
    websocket_url = coworld_play_proxy_ws_url(session_id, websocket_path)
    if query is not None:
        websocket_url = f"{websocket_url}?{urlencode(query)}"
    return f"{coworld_play_proxy_url(session_id, client_path)}?{urlencode({'address': websocket_url})}"


def _global_client_url(session_id: PlaySessionId) -> str:
    return _play_client_url(session_id, "clients/global", "global")


def _player_client_url(session_id: PlaySessionId, slot: int, token: str) -> str:
    return _play_client_url(session_id, "clients/player", "player", {"slot": slot, "token": token})


def _hosted_session_response(
    play_session: CoworldPlaySession,
    *,
    session_ttl_seconds: int,
    viewer_user_id: str,
) -> HostedPlaySessionResponse:
    is_active = play_session.status in {"ready", "running"}
    return HostedPlaySessionResponse(
        session_id=play_session.play_session_id,
        game_name=play_session.game_name,
        player_count=play_session.player_count,
        slots_filled=play_session.slots_claimed,
        allow_spectators=play_session.allow_spectators,
        status=play_session.status,
        created_at=play_session.created_at,
        expires_at=play_session.created_at + timedelta(seconds=session_ttl_seconds),
        ended_at=play_session.ended_at,
        lobby_url=f"/observatory/v2/coworld-play/{play_session.play_session_id}",
        global_url=(
            _global_client_url(play_session.play_session_id) if play_session.allow_spectators and is_active else None
        ),
        players=_player_responses(play_session.player_count, play_session.player_claims),
        can_terminate=is_active and play_session.user_id == viewer_user_id,
    )


async def _claim_player(session: Any, user: AuthContext | None, slot: int) -> dict[str, Any]:
    claim: dict[str, Any] = {
        "slot": slot,
        "label": f"Player {slot + 1}",
        "joined_at": datetime.now(UTC).isoformat(),
    }
    if user is None:
        return claim
    if user.is_player:
        assert user.subject_id is not None, "player principals must carry subject_id"
        player = (
            await session.execute(
                select(Player)
                .where(Player.player_id == user.subject_id)
                .where(Player.owner_user_id == user.id)
                .where(col(Player.disabled_at).is_(None))
            )
        ).scalar_one()
    else:
        player = await get_or_create_default_player(session, user)
    claim["user_id"] = user.id
    claim["player_id"] = str(player.player_id)
    claim["player_name"] = player.name
    claim["label"] = player.name
    return claim


def _play_proxy_path_allowed(play_session: CoworldPlaySession, path: str) -> bool:
    normalized = path.strip("/")
    if normalized in {"healthz", "clients/player", "player"}:
        return True
    if play_session.allow_spectators and normalized in {"clients/global", "global"}:
        return True
    return False


async def _load_play_session_for_proxy(session_id: PlaySessionId, path: str) -> CoworldPlaySession:
    async with db_session(read_only=True) as session:
        play_session = (
            await session.execute(
                select(CoworldPlaySession).where(col(CoworldPlaySession.play_session_id) == session_id)
            )
        ).scalar_one_or_none()
    if play_session is None:
        raise HTTPException(status_code=404, detail="Play session not found")
    play_session = await _refresh_play_session_runtime_status(play_session)
    if play_session.status not in {"ready", "running"}:
        raise HTTPException(status_code=410, detail="Game is not accepting connections")
    if not _play_proxy_path_allowed(play_session, path):
        raise HTTPException(status_code=404, detail="Play session path not found")
    return play_session


async def _refresh_play_session_runtime_status(play_session: CoworldPlaySession) -> CoworldPlaySession:
    if play_session.status not in {"ready", "running"}:
        return play_session
    runtime_status = await asyncio.to_thread(coworld_play_runtime_status, play_session.resource_name)
    if runtime_status != "ended":
        return play_session

    async with db_session() as session:
        current = (
            await session.execute(
                select(CoworldPlaySession).where(
                    col(CoworldPlaySession.play_session_id) == play_session.play_session_id
                )
            )
        ).scalar_one()
        if current.status in {"ready", "running"}:
            current.status = "ended"
            current.ended_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(current)
        return current


@public_api
def create_coworld_router() -> APIRouter:
    router = APIRouter(prefix="/v2/coworlds", tags=["coworlds"])

    @router.get("")
    @timed_http_handler
    async def list_coworlds(
        limit: int = Query(default=200, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        mine: bool = Query(default=False),
        user: AuthContext = SUBMITTER_AUTH,
    ) -> list[CoworldPublic]:
        async with db_session(read_only=True) as session:
            stmt = (
                select(Coworld)
                .order_by(col(Coworld.created_at).desc(), col(Coworld.name).asc(), col(Coworld.version).asc())
                .offset(offset)
                .limit(limit)
            )
            if mine:
                stmt = stmt.where(col(Coworld.user_id) == user.id)
            result = await session.execute(stmt)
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
            manifest=await resolve_coworld_manifest_for_display(coworld),
            manifest_hash=coworld.manifest_hash,
            size_bytes=coworld.size_bytes,
            canonical=coworld.canonical,
        )

    @router.post("/upload")
    @timed_http_handler
    async def upload_coworld_manifest(
        request: CoworldManifestUploadRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> CoworldUploadResponse:
        name, version = _manifest_game_metadata(request.manifest)
        manifest = _manifest_with_version(request.manifest, version)
        body = _manifest_bytes(manifest)
        size_bytes = len(body)
        if size_bytes > MAX_COWORLD_MANIFEST_SIZE_BYTES:
            raise HTTPException(
                413,
                f"Coworld manifest too large: {size_bytes / 1024:.0f} KB "
                f"(max {MAX_COWORLD_MANIFEST_SIZE_BYTES // 1024} KB)",
            )
        await validate_stored_coworld_manifest_images(manifest, user.id)

        digest = _manifest_hash(body)
        version_key = coworld_version_key(version)
        async with db_session() as session:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"coworld:{name}"},
            )
            existing_versions = (
                (await session.execute(select(Coworld).where(col(Coworld.name) == name))).scalars().all()
            )
            existing = next(
                (row for row in existing_versions if coworld_version_key(row.version) == version_key),
                None,
            )
            if existing is not None:
                if existing.user_id != user.id or existing.version != version or existing.manifest_hash != digest:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Coworld {name}:{existing.version} already exists for equivalent version {version}",
                    )
                return CoworldUploadResponse(
                    id=existing.coworld_id,
                    name=existing.name,
                    version=existing.version,
                    manifest=existing.manifest,
                    manifest_hash=existing.manifest_hash,
                    size_bytes=existing.size_bytes,
                    canonical=existing.canonical,
                )

            canonical = coworld_upload_should_be_canonical(version, existing_versions)
            if canonical:
                for row in existing_versions:
                    row.canonical = False

            coworld = Coworld(
                user_id=user.id,
                name=name,
                version=version,
                canonical=canonical,
                manifest=manifest,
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
            canonical=coworld.canonical,
        )

    @router.post("/play/session")
    @timed_http_handler
    async def create_play_session(
        request: CoworldPlaySessionCreateRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> CoworldPlaySessionCreateResponse:
        async with db_session(read_only=True) as session:
            coworld = (
                await session.execute(select(Coworld).where(col(Coworld.coworld_id) == request.coworld_id))
            ).scalar_one_or_none()
        if coworld is None:
            raise HTTPException(status_code=404, detail=f"Coworld {request.coworld_id} not found")

        manifest_body = await resolve_coworld_manifest(coworld, "runner")
        manifest = CoworldManifest.model_validate(manifest_body)
        game_config = _resolve_game_config(manifest, request.variant_id, request.game_config)
        player_count = infer_fixed_token_count(manifest.game.config_schema)
        tokens = [secrets.token_urlsafe(16) for _ in range(player_count)]
        playable_game_config = game_config_with_tokens(game_config, tokens)
        validate_json_schema(playable_game_config, manifest.game.config_schema)

        session_uuid = uuid4()
        play_session_id = _play_session_id(session_uuid)
        resource_name = await asyncio.to_thread(
            create_coworld_play_session, play_session_id, manifest, playable_game_config
        )

        play_session = CoworldPlaySession(
            id=session_uuid,
            coworld_id=request.coworld_id,
            user_id=user.id,
            game_name=manifest.game.name,
            resource_name=resource_name,
            tokens=tokens,
            player_claims=[],
            slots_claimed=0,
            player_count=player_count,
            allow_spectators=request.allow_spectators,
            variant_id=request.variant_id,
            game_config=playable_game_config,
            status="ready",
        )
        async with db_session() as session:
            session.add(play_session)
            await session.commit()
            await session.refresh(play_session)

        return CoworldPlaySessionCreateResponse(
            session_id=play_session.play_session_id,
            join_url=f"/observatory/v2/coworld-play/{play_session.play_session_id}/join",
            lobby_url=f"/observatory/v2/coworld-play/{play_session.play_session_id}",
            player_count=play_session.player_count,
            global_url=_global_client_url(play_session.play_session_id) if play_session.allow_spectators else None,
        )

    @router.get("/play/sessions")
    @timed_http_handler
    async def list_hosted_play_sessions(
        user: AuthContext = SUBMITTER_AUTH,
    ) -> list[HostedPlaySessionResponse]:
        session_ttl_seconds = get_dispatch_config().COWORLD_PLAY_SESSION_TTL_SECONDS
        async with db_session(read_only=True) as session:
            play_sessions = (
                (
                    await session.execute(
                        select(CoworldPlaySession)
                        .where(col(CoworldPlaySession.user_id) == user.id)
                        .order_by(col(CoworldPlaySession.created_at).desc())
                    )
                )
                .scalars()
                .all()
            )
        return [
            _hosted_session_response(
                play_session,
                session_ttl_seconds=session_ttl_seconds,
                viewer_user_id=user.id,
            )
            for play_session in play_sessions
        ]

    @router.get("/play/session/{session_id}")
    @timed_http_handler
    async def get_play_session(
        session_id: PlaySessionId,
        _user: None = PUBLIC_AUTH,
    ) -> PlaySessionStateResponse:
        async with db_session(read_only=True) as session:
            play_session = (
                await session.execute(
                    select(CoworldPlaySession).where(col(CoworldPlaySession.play_session_id) == session_id)
                )
            ).scalar_one_or_none()
        if play_session is None:
            raise HTTPException(status_code=404, detail="Play session not found")
        play_session = await _refresh_play_session_runtime_status(play_session)

        global_url = None
        if play_session.allow_spectators and play_session.status in {"ready", "running"}:
            global_url = _global_client_url(play_session.play_session_id)

        return PlaySessionStateResponse(
            game_name=play_session.game_name,
            player_count=play_session.player_count,
            slots_filled=play_session.slots_claimed,
            allow_spectators=play_session.allow_spectators,
            global_url=global_url,
            status=play_session.status,
            players=_player_responses(play_session.player_count, play_session.player_claims),
        )

    @router.post("/play/session/{session_id}/join")
    @timed_http_handler
    async def join_play_session(
        session_id: PlaySessionId,
        user: AuthContext | None = OPTIONAL_AUTH,
    ) -> JoinResponse:
        async with db_session(read_only=True) as session:
            play_session = (
                await session.execute(
                    select(CoworldPlaySession).where(col(CoworldPlaySession.play_session_id) == session_id)
                )
            ).scalar_one_or_none()
        if play_session is None:
            raise HTTPException(status_code=404, detail="Play session not found")
        play_session = await _refresh_play_session_runtime_status(play_session)
        if play_session.status != "ready":
            raise HTTPException(status_code=410, detail="Game is not accepting players")
        if not await asyncio.to_thread(coworld_play_session_ready, play_session.resource_name):
            raise HTTPException(status_code=503, detail="Game is still starting")

        async with db_session() as session:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"play-session:{session_id}"},
            )
            play_session = (
                await session.execute(
                    select(CoworldPlaySession).where(col(CoworldPlaySession.play_session_id) == session_id)
                )
            ).scalar_one()
            runtime_status = await asyncio.to_thread(coworld_play_runtime_status, play_session.resource_name)
            if runtime_status == "ended" and play_session.status in {"ready", "running"}:
                play_session.status = "ended"
                play_session.ended_at = datetime.now(UTC)
                await session.commit()
            if play_session.status != "ready":
                raise HTTPException(status_code=410, detail="Game is not accepting players")
            if user is not None:
                existing_claim = next(
                    (claim for claim in play_session.player_claims if claim.get("user_id") == user.id),
                    None,
                )
                if existing_claim is not None:
                    slot = int(existing_claim["slot"])
                    token = play_session.tokens[slot]
                    player = PlaySessionPlayerResponse.model_validate(existing_claim)
                    player_url = _player_client_url(session_id, slot, token)
                    return JoinResponse(player_url=player_url, slot=slot, player=player)
            if play_session.slots_claimed >= play_session.player_count:
                raise HTTPException(status_code=409, detail="Game is full")

            slot = play_session.slots_claimed
            play_session.slots_claimed += 1
            claim = await _claim_player(session, user, slot)
            play_session.player_claims = [*play_session.player_claims, claim]
            token = play_session.tokens[slot]
            await session.commit()

        player_url = _player_client_url(session_id, slot, token)
        return JoinResponse(player_url=player_url, slot=slot, player=PlaySessionPlayerResponse.model_validate(claim))

    @router.post("/play/session/{session_id}/terminate")
    @timed_http_handler
    async def terminate_play_session(
        session_id: PlaySessionId,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> TerminatePlaySessionResponse:
        async with db_session() as session:
            play_session = (
                await session.execute(
                    select(CoworldPlaySession)
                    .where(col(CoworldPlaySession.play_session_id) == session_id)
                    .where(col(CoworldPlaySession.user_id) == user.id)
                )
            ).scalar_one_or_none()
            if play_session is None:
                raise HTTPException(status_code=404, detail="Play session not found")
            resource_name = play_session.resource_name
            play_session.status = "terminated"
            play_session.ended_at = datetime.now(UTC)
            await session.commit()

        await asyncio.to_thread(terminate_coworld_play_session, resource_name)
        return TerminatePlaySessionResponse(session_id=session_id, status="terminated")

    @router.get("/play/session/{session_id}/proxy/{path:path}", include_in_schema=False)
    @timed_http_handler
    async def proxy_play_session_http(
        session_id: PlaySessionId,
        path: str,
        request: Request,
        _user: AuthContext | None = PUBLIC_AUTH,
    ) -> Response:
        play_session = await _load_play_session_for_proxy(session_id, path)
        if not await asyncio.to_thread(coworld_play_session_ready, play_session.resource_name, 0):
            return Response(
                "Play session is still starting",
                status_code=503,
                headers={"Retry-After": "2"},
            )

        target_url, ca_path, headers = await asyncio.to_thread(
            coworld_play_proxy_target, play_session.resource_name, path, "http"
        )
        if request.url.query:
            target_url = f"{target_url}?{request.url.query}"

        async with httpx.AsyncClient(verify=ca_path or True) as client:
            upstream = await client.get(target_url, headers=headers)

        response_headers = {}
        content_type = upstream.headers.get("Content-Type")
        if content_type:
            response_headers["Content-Type"] = content_type
        return Response(upstream.content, status_code=upstream.status_code, headers=response_headers)

    @router.websocket("/play/session/{session_id}/proxy/{path:path}")
    async def proxy_play_session_websocket(websocket: WebSocket, session_id: PlaySessionId, path: str) -> None:
        play_session = await _load_play_session_for_proxy(session_id, path)
        if not await asyncio.to_thread(coworld_play_session_ready, play_session.resource_name, 0):
            await websocket.close(code=1013)
            return

        target_url, ca_path, headers = await asyncio.to_thread(
            coworld_play_proxy_target, play_session.resource_name, path, "ws"
        )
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

        manifest = CoworldManifest.model_validate(await resolve_coworld_manifest(coworld, "runner"))
        try:
            viewer_url = await asyncio.to_thread(
                create_coworld_replay_session,
                request.coworld_id,
                manifest,
                request.replay_uri,
            )
        except TimeoutError as exc:
            raise HTTPException(status_code=503, detail=str(exc), headers={"Retry-After": "2"}) from exc
        return CoworldReplaySessionResponse(viewer_url=viewer_url)

    @router.get("/replays/{coworld_id}/sessions/{session_id}/proxy/{path:path}", include_in_schema=False)
    @timed_http_handler
    async def proxy_replay_session_http(
        session_id: UUID,
        coworld_id: str,
        path: str,
        request: Request,
        _user: AuthContext | None = PUBLIC_AUTH,
    ) -> Response:
        pool_name = coworld_replay_pool_name(coworld_id)
        if path.startswith("__coworld/") or path == "__coworld":
            raise HTTPException(status_code=404, detail="Replay control routes are private")
        if not await asyncio.to_thread(coworld_replay_session_ready, pool_name):
            return Response(
                "Replay session is still starting",
                status_code=503,
                headers={"Retry-After": "2"},
            )

        target_url, ca_path, headers = await asyncio.to_thread(coworld_replay_proxy_target, pool_name, path, "http")
        if request.url.query:
            target_url = f"{target_url}?{request.url.query}"

        async with httpx.AsyncClient(verify=ca_path or True) as client:
            upstream = await client.get(target_url, headers=headers)

        response_headers = {}
        content_type = upstream.headers.get("Content-Type")
        if content_type:
            response_headers["Content-Type"] = content_type
        return Response(upstream.content, status_code=upstream.status_code, headers=response_headers)

    @router.websocket("/replays/{coworld_id}/sessions/{session_id}/proxy/{path:path}")
    async def proxy_replay_session_websocket(
        websocket: WebSocket, coworld_id: str, session_id: UUID, path: str
    ) -> None:
        pool_name = coworld_replay_pool_name(coworld_id)
        if path.startswith("__coworld/") or path == "__coworld":
            await websocket.close(code=1008)
            return
        if not await asyncio.to_thread(coworld_replay_session_ready, pool_name):
            await websocket.close(code=1013)
            return

        target_url, ca_path, headers = await asyncio.to_thread(coworld_replay_proxy_target, pool_name, path, "ws")
        if websocket.url.query:
            target_url = f"{target_url}?{websocket.url.query}"
        ssl_context = ssl.create_default_context(cafile=ca_path) if target_url.startswith("wss://") else None
        ttl_seconds = get_dispatch_config().COWORLD_REPLAY_SESSION_TTL_SECONDS

        async with websockets.connect(target_url, additional_headers=headers, ssl=ssl_context) as upstream:
            await websocket.accept()
            await _proxy_websocket_until_done(websocket, upstream, ttl_seconds)

    return router
