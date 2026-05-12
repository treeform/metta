from __future__ import annotations

import asyncio
import copy
from typing import Any, Literal

from coworld.types import CoworldManifest
from fastapi import HTTPException
from sqlmodel import col, select

from metta.app_backend.coworld.manifest_image_ids import manifest_container_image_ids
from metta.app_backend.database import db_session
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId, ContainerImageStatus
from metta.app_backend.routes.container_image_routes import (
    _artifacts_registry,
    _digest_image_uri,
    ensure_ecr_pull_policy,
)
from metta.app_backend.v2.models import Coworld

type CoworldStoredManifest = dict[str, Any]
type CoworldResolvedManifest = dict[str, Any]
type CoworldManifestImageTarget = Literal["public", "runner"]


def _replace_container_image_ids(value: Any, replacements: dict[ContainerImageId, str]) -> Any:
    if isinstance(value, str) and value.startswith(ContainerImageId.prefix):
        return replacements[ContainerImageId(value)]
    if isinstance(value, list):
        for index, item in enumerate(value):
            value[index] = _replace_container_image_ids(item, replacements)
    if isinstance(value, dict):
        for key, item in value.items():
            value[key] = _replace_container_image_ids(item, replacements)
    return value


async def _load_manifest_images(
    user_id: str,
    image_ids: list[ContainerImageId],
) -> dict[ContainerImageId, ContainerImage]:
    async with db_session(read_only=True) as session:
        images = (
            await session.execute(
                select(ContainerImage).where(
                    col(ContainerImage.user_id) == user_id,
                    col(ContainerImage.container_image_id).in_(image_ids),
                )
            )
        ).scalars()
    return {image.container_image_id: image for image in images}


def _missing_images(
    image_ids: list[ContainerImageId],
    images_by_id: dict[ContainerImageId, ContainerImage],
    target: CoworldManifestImageTarget,
) -> list[ContainerImageId]:
    missing: list[ContainerImageId] = []
    for image_id in image_ids:
        if image_id not in images_by_id:
            missing.append(image_id)
            continue
        image = images_by_id[image_id]
        if target == "runner" and (image.status != ContainerImageStatus.READY or image.image_digest is None):
            missing.append(image_id)
        if target == "public" and image.public_image_uri is None:
            missing.append(image_id)
    return missing


async def validate_stored_coworld_manifest_images(manifest: CoworldStoredManifest, user_id: str) -> None:
    CoworldManifest.model_validate(manifest)
    image_ids = manifest_container_image_ids(manifest)
    if not image_ids:
        return

    images_by_id = await _load_manifest_images(user_id, image_ids)
    missing = [image_id for image_id in image_ids if image_id not in images_by_id]
    if missing:
        missing_image_ids = sorted(str(image_id) for image_id in missing)
        raise HTTPException(
            status_code=400,
            detail=f"Coworld image(s) are not owned by user or do not exist: {missing_image_ids}",
        )
    not_ready = _missing_images(image_ids, images_by_id, "runner")
    if not_ready:
        raise HTTPException(
            status_code=409,
            detail=f"Coworld image(s) are not ready: {sorted(str(image_id) for image_id in not_ready)}",
        )


async def resolve_coworld_manifest(
    coworld: Coworld,
    target: CoworldManifestImageTarget,
) -> CoworldResolvedManifest:
    CoworldManifest.model_validate(coworld.manifest)
    image_ids = manifest_container_image_ids(coworld.manifest)
    if not image_ids:
        return copy.deepcopy(coworld.manifest)

    images_by_id = await _load_manifest_images(coworld.user_id, image_ids)
    missing = _missing_images(image_ids, images_by_id, target)
    if missing:
        detail = "Coworld public image(s) are not ready" if target == "public" else "Coworld image(s) are not ready"
        status_code = 409 if target == "public" else 400
        raise HTTPException(
            status_code=status_code, detail=f"{detail}: {sorted(str(image_id) for image_id in missing)}"
        )

    replacements: dict[ContainerImageId, str] = {}
    if target == "public":
        for image_id in image_ids:
            public_image_uri = images_by_id[image_id].public_image_uri
            assert public_image_uri is not None
            replacements[image_id] = public_image_uri
    else:
        cfg = get_dispatch_config()
        push_registry = await asyncio.to_thread(_artifacts_registry)
        registry = cfg.ARTIFACTS_ECR_PULL_REGISTRY or push_registry
        for image_id in image_ids:
            image = images_by_id[image_id]
            assert image.image_digest is not None
            await asyncio.to_thread(ensure_ecr_pull_policy, image.ecr_repository)
            replacements[image_id] = _digest_image_uri(registry, image.ecr_repository, image.image_digest)

    resolved = _replace_container_image_ids(copy.deepcopy(coworld.manifest), replacements)
    CoworldManifest.model_validate(resolved)
    return resolved


async def resolve_coworld_manifest_for_display(coworld: Coworld) -> CoworldResolvedManifest:
    """Resolve a manifest for read-only display: substitute public image URIs where available,
    and leave unresolved container_image_ids in place so callers can still render the page."""
    CoworldManifest.model_validate(coworld.manifest)
    image_ids = manifest_container_image_ids(coworld.manifest)
    if not image_ids:
        return copy.deepcopy(coworld.manifest)

    images_by_id = await _load_manifest_images(coworld.user_id, image_ids)
    replacements: dict[ContainerImageId, str] = {}
    for image_id in image_ids:
        image = images_by_id.get(image_id)
        if image is not None and image.public_image_uri is not None:
            replacements[image_id] = image.public_image_uri
        else:
            replacements[image_id] = str(image_id)

    resolved = _replace_container_image_ids(copy.deepcopy(coworld.manifest), replacements)
    CoworldManifest.model_validate(resolved)
    return resolved
