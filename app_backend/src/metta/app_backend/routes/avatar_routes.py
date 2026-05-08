import io
import logging
import uuid

import aioboto3
from botocore.config import Config
from fastapi import APIRouter, HTTPException, UploadFile
from PIL import Image
from pydantic import BaseModel
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.v2.routes._shared import SUBMITTER_AUTH, authenticated_player_id, load_scalar_or_404
from mettagrid.util.file import http_url

logger = logging.getLogger(__name__)

AVATAR_BUCKET = "softmax-public"
AVATAR_PREFIX = "avatars"
MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5MB
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
AVATAR_SIZES = {"full": 256, "thumb": 64}


class AvatarResponse(BaseModel):
    avatar_url: str | None


def _avatar_s3_key(entity_type: str, entity_id: str, size: str) -> str:
    return f"{AVATAR_PREFIX}/{entity_type}/{entity_id}/{size}.webp"


def _avatar_s3_uri(entity_type: str, entity_id: str, size: str) -> str:
    return f"s3://{AVATAR_BUCKET}/{_avatar_s3_key(entity_type, entity_id, size)}"


async def _process_and_upload_avatar(image_data: bytes, entity_type: str, entity_id: str) -> str:
    img = Image.open(io.BytesIO(image_data))
    img = img.convert("RGBA")

    # Crop to square from center
    width, height = img.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    img = img.crop((left, top, left + side, top + side))

    session = aioboto3.Session()
    async with session.client("s3", config=Config(signature_version="s3v4")) as s3_client:  # type: ignore
        for size_name, px in AVATAR_SIZES.items():
            resized = img.resize((px, px), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            resized.save(buffer, format="WEBP", quality=85)
            buffer.seek(0)

            s3_key = _avatar_s3_key(entity_type, entity_id, size_name)
            await s3_client.put_object(
                Bucket=AVATAR_BUCKET,
                Key=s3_key,
                Body=buffer.getvalue(),
                ContentType="image/webp",
                CacheControl="public, max-age=31536000, immutable",
            )

    return http_url(_avatar_s3_uri(entity_type, entity_id, "full"))


def _resolve_requested_player_id(player_id: PlayerId, user: AuthContext) -> PlayerId:
    authenticated_player = authenticated_player_id(user)
    if authenticated_player is not None and authenticated_player != player_id:
        raise HTTPException(status_code=403, detail="player_id does not match authenticated player")
    return authenticated_player or player_id


async def _load_avatar_player(session, player_id: PlayerId, user: AuthContext) -> Player:
    stmt = select(Player).where(Player.player_id == player_id).where(col(Player.disabled_at).is_(None))
    if not user.is_player:
        stmt = stmt.where(Player.owner_user_id == user.id)
    return await load_scalar_or_404(session, stmt, "Player", player_id)


@public_api
def create_avatar_router() -> APIRouter:
    router = APIRouter(prefix="/v2/players", tags=["avatars"])

    @router.post("/{player_id}/avatar")
    @timed_http_handler
    async def upload_player_avatar(
        player_id: PlayerId,
        file: UploadFile,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> AvatarResponse:
        player_id = _resolve_requested_player_id(player_id, user)

        if file.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail=f"File type {file.content_type} not allowed")

        image_data = await file.read()
        if len(image_data) > MAX_UPLOAD_SIZE:
            raise HTTPException(status_code=400, detail="File too large (max 5MB)")

        try:
            with Image.open(io.BytesIO(image_data)) as img:
                img.load()
        except Exception as err:
            raise HTTPException(status_code=400, detail="Invalid or corrupt image file") from err

        # Add cache-bust suffix so CDN/browser picks up the new version
        bust = uuid.uuid4().hex[:8]
        avatar_url = await _process_and_upload_avatar(image_data, "players", str(player_id))
        avatar_url = f"{avatar_url}?v={bust}"

        async with db_session() as session:
            player = await _load_avatar_player(session, player_id, user)
            player.avatar_url = avatar_url
            session.add(player)
            await session.commit()

        return AvatarResponse(avatar_url=avatar_url)

    @router.delete("/{player_id}/avatar")
    @timed_http_handler
    async def delete_player_avatar(
        player_id: PlayerId,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> AvatarResponse:
        player_id = _resolve_requested_player_id(player_id, user)
        async with db_session() as session:
            player = await _load_avatar_player(session, player_id, user)
            player.avatar_url = None
            session.add(player)
            await session.commit()

        return AvatarResponse(avatar_url=None)

    return router
