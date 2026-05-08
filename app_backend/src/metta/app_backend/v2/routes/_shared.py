from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any, Literal, TypeVar

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from fastapi import Depends, HTTPException
from sqlmodel import select

from metta.app_backend.auth import AuthContext, can_access_team_routes, require_auth
from metta.app_backend.database import db_session
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.policy_artifacts import policy_s3_key_from_path
from metta.app_backend.v2.commissioners import RoundSchedulingConfig
from metta.app_backend.v2.models import League, ModEnvConfig

TEAM_AUTH = Depends(require_auth(require_softmax_team_member=True))
SUBMITTER_AUTH = Depends(require_auth(allow_player=True))

T = TypeVar("T")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not slug:
        raise HTTPException(status_code=400, detail="slug must contain at least one alphanumeric character")
    return slug


def resolve_slug(name: str, slug: str | None) -> str:
    return slugify(slug if slug and slug.strip() else name)


async def load_one_or_404(session: Any, stmt: Any, label: str, id_value: Any) -> Any:
    row = (await session.execute(stmt)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{label} {id_value} not found")
    return row


async def load_scalar_or_404(session: Any, stmt: Any, label: str, id_value: Any) -> Any:
    obj = (await session.execute(stmt)).scalar_one_or_none()
    if obj is None:
        raise HTTPException(status_code=404, detail=f"{label} {id_value} not found")
    return obj


async def ensure_slug_free(session: Any, model: type[T], label: str, slug: str, **extra: Any) -> None:
    stmt = select(model.id).where(model.slug == slug)
    for attr, value in extra.items():
        stmt = stmt.where(getattr(model, attr) == value)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        scope = " in this game" if extra else ""
        raise HTTPException(status_code=409, detail=f"{label} slug {slug} already exists{scope}")


def make_public_id_getter(model: type[T], id_attr: Any, label: str) -> Callable[[Any], Awaitable[T]]:
    async def getter(id_value: Any) -> T:
        async with db_session(read_only=True) as session:
            obj = (await session.execute(select(model).where(id_attr == id_value))).scalar_one_or_none()
        if obj is None:
            raise HTTPException(status_code=404, detail=f"{label} {id_value} not found")
        return obj

    return getter


def make_pk_getter(model: type[T], label: str) -> Callable[[Any], Awaitable[T]]:
    async def getter(pk: Any) -> T:
        async with db_session(read_only=True) as session:
            obj = await session.get(model, pk)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"{label} {pk} not found")
        return obj

    return getter


def authenticated_player_id(user: AuthContext) -> PlayerId | None:
    if not user.is_player:
        return None
    assert user.subject_id is not None, "player principals must carry subject_id"
    return PlayerId.validate(user.subject_id)


def can_access_private_v2_leagues(user: AuthContext) -> bool:
    return can_access_team_routes(user)


async def league_policy_artifact_kind(session: Any, league: League) -> Literal["container_image", "s3"]:
    if league.mod_id is None:
        env_config_ids = RoundSchedulingConfig.model_validate(league.commissioner_config or {}).env_config_ids()
        game_engines = set(
            (
                await session.execute(
                    select(MettagridEnvConfig.game_engine).where(MettagridEnvConfig.id.in_(env_config_ids))
                )
            )
            .scalars()
            .all()
        )
    else:
        game_engines = set(
            (
                await session.execute(
                    select(MettagridEnvConfig.game_engine)
                    .join(ModEnvConfig, ModEnvConfig.env_config_id == MettagridEnvConfig.id)
                    .where(ModEnvConfig.mod_id == league.mod_id)
                )
            )
            .scalars()
            .all()
        )
    if not game_engines and league.coworld_name is not None:
        return "container_image"
    if not game_engines:
        return "s3"
    if game_engines == {"coworld"}:
        return "container_image"
    if "coworld" in game_engines:
        raise HTTPException(status_code=400, detail="League mixes Coworld and non-Coworld env configs")
    return "s3"


async def assert_policy_version_has_league_artifact(
    session: Any,
    league: League,
    policy_version: PolicyVersion,
) -> None:
    artifact_kind = await league_policy_artifact_kind(session, league)
    if artifact_kind == "container_image":
        if policy_version.container_image_id is None:
            raise HTTPException(
                status_code=400,
                detail=f"Policy version {policy_version.id} has no container_image_id",
            )
        image = (
            await session.execute(
                select(ContainerImage).where(ContainerImage.container_image_id == policy_version.container_image_id)
            )
        ).scalar_one()
        if image.status != ContainerImageStatus.READY or image.image_digest is None:
            raise HTTPException(status_code=400, detail=f"Policy version {policy_version.id} image is not ready")
    elif not policy_version.s3_path:
        raise HTTPException(status_code=400, detail=f"Policy version {policy_version.id} has no s3_path")
    else:
        policy_s3_key_from_path(policy_version.s3_path, policy_version_id=policy_version.id)
