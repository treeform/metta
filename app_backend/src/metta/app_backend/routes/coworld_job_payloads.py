import asyncio
import copy
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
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


def _pull_image_uri(image: str, push_registry: str, pull_registry: str) -> str:
    if image.startswith(f"{push_registry}/"):
        return f"{pull_registry}/{image.removeprefix(f'{push_registry}/')}"
    return image


def _artifact_repository(image: str, push_registry: str) -> str | None:
    if not image.startswith(f"{push_registry}/"):
        return None
    repository_ref = image.removeprefix(f"{push_registry}/")
    repository_ref = repository_ref.split("@", 1)[0]
    return repository_ref.rsplit(":", 1)[0]


def _manifest_artifact_repositories(manifest: dict[str, Any], push_registry: str) -> list[str]:
    repositories: list[str] = []
    game_repository = _artifact_repository(manifest["game"]["runnable"]["image"], push_registry)
    if game_repository is not None:
        repositories.append(game_repository)
    for section in ("player", "grader", "reporter", "commissioner", "diagnoser", "optimizer"):
        for runnable in manifest.get(section, []):
            repository = _artifact_repository(runnable["image"], push_registry)
            if repository is not None:
                repositories.append(repository)
    return repositories


def _manifest_for_runner(manifest: dict[str, Any], push_registry: str, pull_registry: str) -> dict[str, Any]:
    if push_registry == pull_registry:
        return manifest

    manifest = copy.deepcopy(manifest)
    manifest["game"]["runnable"]["image"] = _pull_image_uri(
        manifest["game"]["runnable"]["image"], push_registry, pull_registry
    )
    for section in ("player", "grader", "reporter", "commissioner", "diagnoser", "optimizer"):
        for runnable in manifest.get(section, []):
            runnable["image"] = _pull_image_uri(runnable["image"], push_registry, pull_registry)
    return manifest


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

        rows = (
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

    policies_by_id = {policy_version.id: (policy_version, policy, image) for policy_version, policy, image in rows}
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
    for repository in _manifest_artifact_repositories(coworld.manifest, push_registry):
        await asyncio.to_thread(ensure_ecr_pull_policy, repository)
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
            "manifest": _manifest_for_runner(coworld.manifest, push_registry, registry),
            "game_config": copy.deepcopy(request.game_config),
            "players": players,
            "episode_tags": request.episode_tags,
        },
        resolved,
    )
