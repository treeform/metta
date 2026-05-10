import asyncio
import copy
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId, ContainerImageStatus
from metta.app_backend.models.job_request import JobPolicyVersion
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.routes.container_image_routes import (
    _artifacts_registry,
    _digest_image_uri,
    ensure_ecr_pull_policy,
)
from metta.app_backend.v2.models import Coworld, CoworldId


def _format_policy_version_name(name: str, version: int) -> str:
    return f"{name}:v{version}"


class ResolvedJobPolicy(BaseModel):
    position: int
    policy_version_id: UUID
    s3_key: str = ""
    policy_name: str


class _CoworldPolicyAttributes(BaseModel):
    model_config = ConfigDict(extra="allow")

    run: list[str] | None = Field(default=None, min_length=1)
    env: dict[str, str] = Field(default_factory=dict)


class _CoworldEpisodeJobPayload(BaseModel):
    coworld_id: CoworldId
    policy_version_ids: list[UUID] = Field(min_length=1)
    game_config: dict[str, Any]
    episode_tags: dict[str, str] = Field(default_factory=dict)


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


def _replace_container_image_ids(
    value: Any,
    replacements: dict[ContainerImageId, ContainerImage],
    registry: str,
) -> Any:
    if isinstance(value, str) and _is_container_image_id(value):
        container_image = replacements[ContainerImageId(value)]
        assert container_image.image_digest is not None
        return _digest_image_uri(registry, container_image.ecr_repository, container_image.image_digest)
    if isinstance(value, list):
        for index, item in enumerate(value):
            value[index] = _replace_container_image_ids(item, replacements, registry)
    if isinstance(value, dict):
        for key, item in value.items():
            value[key] = _replace_container_image_ids(item, replacements, registry)
    return value


def _manifest_for_runner(
    manifest: dict[str, Any],
    registry: str,
    container_images: dict[ContainerImageId, ContainerImage],
) -> dict[str, Any]:
    manifest = copy.deepcopy(manifest)
    return _replace_container_image_ids(manifest, container_images, registry)


async def hydrate_coworld_manifest_for_runner(coworld: Coworld) -> dict[str, Any]:
    manifest_image_ids = _container_image_ids(coworld.manifest)
    if not manifest_image_ids:
        return copy.deepcopy(coworld.manifest)

    async with db_session(read_only=True) as session:
        image_rows = (
            await session.execute(
                select(ContainerImage).where(
                    col(ContainerImage.user_id) == coworld.user_id,
                    col(ContainerImage.container_image_id).in_(sorted(manifest_image_ids)),
                    col(ContainerImage.status) == ContainerImageStatus.READY,
                    col(ContainerImage.image_digest).is_not(None),
                )
            )
        ).scalars()

    manifest_images = {image.container_image_id: image for image in image_rows}
    missing_manifest_images = sorted(
        str(image_id) for image_id in manifest_image_ids if image_id not in manifest_images
    )
    if missing_manifest_images:
        raise HTTPException(status_code=400, detail=f"Coworld image(s) are not ready: {missing_manifest_images}")

    cfg = get_dispatch_config()
    push_registry = await asyncio.to_thread(_artifacts_registry)
    registry = cfg.ARTIFACTS_ECR_PULL_REGISTRY or push_registry
    for image in manifest_images.values():
        await asyncio.to_thread(ensure_ecr_pull_policy, image.ecr_repository)
    return _manifest_for_runner(coworld.manifest, registry, manifest_images)


async def load_coworld_job_policy_versions(job_id: UUID) -> list[ResolvedJobPolicy]:
    async with db_session(read_only=True) as session:
        rows = (
            await session.execute(
                select(JobPolicyVersion, PolicyVersion, Policy)
                .join(PolicyVersion, col(PolicyVersion.id) == JobPolicyVersion.policy_version_id)
                .join(Policy, col(Policy.id) == PolicyVersion.policy_id)
                .where(JobPolicyVersion.job_id == job_id)
            )
        ).all()
    return [
        ResolvedJobPolicy(
            position=jpv.position,
            policy_version_id=jpv.policy_version_id,
            policy_name=_format_policy_version_name(policy.name, pv.version),
        )
        for jpv, pv, policy in sorted(rows, key=lambda row: row[0].position)
    ]


async def hydrate_coworld_episode_job_payload(
    raw_payload: dict[str, Any],
) -> tuple[dict[str, Any], list[ResolvedJobPolicy]]:
    request = _CoworldEpisodeJobPayload.model_validate(raw_payload)
    async with db_session(read_only=True) as session:
        coworld = (
            await session.execute(select(Coworld).where(col(Coworld.coworld_id) == request.coworld_id))
        ).scalar_one_or_none()
        if coworld is None:
            raise HTTPException(status_code=400, detail=f"Coworld {request.coworld_id} not found")

        policy_rows = (
            await session.execute(
                select(PolicyVersion, Policy, ContainerImage)
                .join(Policy, col(Policy.id) == PolicyVersion.policy_id)
                .join(
                    ContainerImage,
                    col(ContainerImage.container_image_id) == PolicyVersion.container_image_id,
                    isouter=True,
                )
                .where(col(PolicyVersion.id).in_(request.policy_version_ids))
            )
        ).all()
        manifest_image_ids = _container_image_ids(coworld.manifest)
        image_rows = (
            await session.execute(
                select(ContainerImage).where(
                    col(ContainerImage.user_id) == coworld.user_id,
                    col(ContainerImage.container_image_id).in_(sorted(manifest_image_ids)),
                    col(ContainerImage.status) == ContainerImageStatus.READY,
                    col(ContainerImage.image_digest).is_not(None),
                )
            )
        ).scalars()

    policies_by_id = {
        policy_version.id: (policy_version, policy, image) for policy_version, policy, image in policy_rows
    }
    manifest_images = {image.container_image_id: image for image in image_rows}
    missing_manifest_images = sorted(
        str(image_id) for image_id in manifest_image_ids if image_id not in manifest_images
    )
    if missing_manifest_images:
        raise HTTPException(status_code=400, detail=f"Coworld image(s) are not ready: {missing_manifest_images}")
    missing = [
        str(policy_version_id)
        for policy_version_id in request.policy_version_ids
        if policy_version_id not in policies_by_id
    ]
    if missing:
        raise HTTPException(status_code=400, detail=f"Policy version(s) not found: {missing}")

    cfg = get_dispatch_config()
    push_registry = await asyncio.to_thread(_artifacts_registry)
    registry = cfg.ARTIFACTS_ECR_PULL_REGISTRY or push_registry
    for image in manifest_images.values():
        await asyncio.to_thread(ensure_ecr_pull_policy, image.ecr_repository)
    players: list[dict[str, Any]] = []
    resolved: list[ResolvedJobPolicy] = []
    for position, policy_version_id in enumerate(request.policy_version_ids):
        policy_version, policy, image = policies_by_id[policy_version_id]
        if image is None:
            raise HTTPException(
                status_code=400,
                detail=f"Policy version {policy_version_id} is not a Coworld image policy",
            )
        if image.status != ContainerImageStatus.READY or image.image_digest is None:
            raise HTTPException(status_code=400, detail=f"Policy version {policy_version_id} image is not ready")

        attributes = _CoworldPolicyAttributes.model_validate(policy_version.attributes or {})
        await asyncio.to_thread(ensure_ecr_pull_policy, image.ecr_repository)
        player: dict[str, Any] = {
            "type": "player",
            "image": _digest_image_uri(registry, image.ecr_repository, image.image_digest),
        }
        if attributes.run is not None:
            player["run"] = attributes.run
        if attributes.env:
            player["env"] = attributes.env
        players.append(player)
        resolved.append(
            ResolvedJobPolicy(
                position=position,
                policy_version_id=policy_version_id,
                policy_name=_format_policy_version_name(policy.name, policy_version.version),
            )
        )

    return (
        {
            "coworld_id": str(request.coworld_id),
            "manifest": _manifest_for_runner(coworld.manifest, registry, manifest_images),
            "game_config": copy.deepcopy(request.game_config),
            "players": players,
            "episode_tags": request.episode_tags,
        },
        resolved,
    )
