import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

import boto3
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from metta.app_backend.auth import AuthContext, can_access_team_routes, require_auth
from metta.app_backend.coworld.manifest_image_ids import manifest_container_image_ids
from metta.app_backend.database import db_session
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId, ContainerImageStatus
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import public_api
from metta.app_backend.v2.models import Coworld

logger = logging.getLogger(__name__)

SUBMITTER_AUTH = Depends(require_auth(allow_player=True))

_ECR_REPO_PREFIX = "cogames"
_STS_SESSION_DURATION_SECONDS = 3600
_SLUG_SEPARATOR_RE = re.compile(r"[^a-z0-9._-]+")
_SLUG_EDGE_RE = re.compile(r"^[._-]+|[._-]+$")


class ImageUploadRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    client_hash: str | None = Field(default=None, min_length=1, max_length=256)


class AwsCredentials(BaseModel):
    access_key_id: str
    secret_access_key: str
    session_token: str


class EcrPushInfo(BaseModel):
    kind: str = "ecr"
    region: str
    registry: str
    repository: str
    tag: str
    image_uri: str
    endpoint_url: str | None = None
    expires_at: datetime
    credentials: AwsCredentials


class ContainerImageResponse(BaseModel):
    id: ContainerImageId
    name: str
    version: int
    client_hash: str | None
    status: str
    image_uri: str | None = None
    image_digest: str | None = None
    public_image_uri: str | None = None


class ImageUploadResponse(BaseModel):
    image: ContainerImageResponse
    pre_signed_info: EcrPushInfo | None = None


class ImageUploadCompleteRequest(BaseModel):
    id: ContainerImageId


def _slug(value: str, fallback: str) -> str:
    slug = _SLUG_SEPARATOR_RE.sub("-", value.lower())
    slug = _SLUG_EDGE_RE.sub("", slug)
    return slug or fallback


def _ecr_repository(user_id: str, name: str) -> str:
    user_segment = f"{_slug(user_id, 'user')}-{hashlib.sha256(user_id.encode()).hexdigest()[:12]}"
    max_name_length = 256 - len(_ECR_REPO_PREFIX) - len(user_segment) - 2
    name_slug = _SLUG_EDGE_RE.sub("", _slug(name, "image")[:max_name_length]) or "image"
    return f"{_ECR_REPO_PREFIX}/{user_segment}/{name_slug}"


def _ecr_tag(version: int) -> str:
    return f"v{version}"


def _tagged_image_uri(registry: str, repository: str, tag: str) -> str:
    return f"{registry}/{repository}:{tag}"


def _digest_image_uri(registry: str, repository: str, digest: str) -> str:
    return f"{registry}/{repository}@{digest}"


def _container_image_status(image: ContainerImage, *, include_public_image_uri: bool) -> str:
    if image.status == ContainerImageStatus.READY and include_public_image_uri and image.public_image_uri is not None:
        return "published"
    return image.status.value


def _container_image_response(
    image: ContainerImage,
    registry: str | None = None,
    *,
    include_public_image_uri: bool = False,
) -> ContainerImageResponse:
    image_uri = None
    if image.image_digest is not None and registry is not None:
        image_uri = _digest_image_uri(registry, image.ecr_repository, image.image_digest)
    return ContainerImageResponse(
        id=image.container_image_id,
        name=image.name,
        version=image.version,
        client_hash=image.client_hash,
        status=_container_image_status(image, include_public_image_uri=include_public_image_uri),
        image_uri=image_uri,
        image_digest=image.image_digest,
        public_image_uri=image.public_image_uri if include_public_image_uri else None,
    )


async def _coworld_image_ids_for_response(
    session: AsyncSession,
    images: Sequence[ContainerImage],
) -> set[ContainerImageId]:
    image_ids = {image.container_image_id for image in images}
    if not image_ids:
        return set()

    referenced: set[ContainerImageId] = set()
    coworlds = (await session.execute(select(Coworld))).scalars()
    for coworld in coworlds:
        referenced.update(
            image_id for image_id in manifest_container_image_ids(coworld.manifest) if image_id in image_ids
        )
    return referenced


def _assume_artifacts_role(policy: str | None = None) -> dict[str, str | datetime]:
    cfg = get_dispatch_config()
    sts = boto3.client("sts", endpoint_url=cfg.ARTIFACTS_AWS_ENDPOINT_URL)
    assume_role_kwargs: dict[str, str | int] = {
        "RoleArn": cfg.ARTIFACTS_ROLE_ARN,
        "RoleSessionName": "container-images",
        "DurationSeconds": _STS_SESSION_DURATION_SECONDS,
        "ExternalId": cfg.ARTIFACTS_EXTERNAL_ID,
    }
    if policy is not None:
        assume_role_kwargs["Policy"] = policy
    assumed = sts.assume_role(**assume_role_kwargs)
    credentials = assumed["Credentials"]
    return {
        "aws_access_key_id": credentials["AccessKeyId"],
        "aws_secret_access_key": credentials["SecretAccessKey"],
        "aws_session_token": credentials["SessionToken"],
        "expires_at": credentials["Expiration"],
    }


def _artifacts_client(service_name: str):
    cfg = get_dispatch_config()
    credentials = _assume_artifacts_role()
    return boto3.client(
        service_name,
        region_name=cfg.ARTIFACTS_ECR_REGION,
        endpoint_url=cfg.ARTIFACTS_AWS_ENDPOINT_URL,
        aws_access_key_id=credentials["aws_access_key_id"],
        aws_secret_access_key=credentials["aws_secret_access_key"],
        aws_session_token=credentials["aws_session_token"],
    )


def _artifacts_registry() -> str:
    cfg = get_dispatch_config()
    if cfg.ARTIFACTS_ECR_PUSH_REGISTRY is not None:
        return cfg.ARTIFACTS_ECR_PUSH_REGISTRY
    credentials = _assume_artifacts_role()
    sts = boto3.client(
        "sts",
        endpoint_url=cfg.ARTIFACTS_AWS_ENDPOINT_URL,
        aws_access_key_id=credentials["aws_access_key_id"],
        aws_secret_access_key=credentials["aws_secret_access_key"],
        aws_session_token=credentials["aws_session_token"],
    )
    account_id = sts.get_caller_identity()["Account"]
    return f"{account_id}.dkr.ecr.{cfg.ARTIFACTS_ECR_REGION}.amazonaws.com"


def _ensure_ecr_repository(repository: str) -> None:
    ecr = _artifacts_client("ecr")
    try:
        ecr.create_repository(
            repositoryName=repository,
            imageTagMutability="IMMUTABLE",
            imageScanningConfiguration={"scanOnPush": False},
        )
        logger.info("Created Container image ECR repository %s", repository)
    except ecr.exceptions.RepositoryAlreadyExistsException:
        pass
    _ensure_ecr_pull_policy(ecr, repository)


def ensure_ecr_pull_policy(repository: str) -> None:
    if not _ecr_pull_account_ids():
        return
    _ensure_ecr_pull_policy(_artifacts_client("ecr"), repository)


def _ecr_pull_account_ids() -> list[str]:
    cfg = get_dispatch_config()
    return [account_id.strip() for account_id in cfg.ARTIFACTS_ECR_PULL_ACCOUNT_IDS.split(",") if account_id.strip()]


def _ensure_ecr_pull_policy(ecr, repository: str) -> None:
    account_ids = _ecr_pull_account_ids()
    if not account_ids:
        return

    ecr.set_repository_policy(
        repositoryName=repository,
        policyText=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Sid": "AllowCoworldRuntimePull",
                        "Effect": "Allow",
                        "Principal": {"AWS": [f"arn:aws:iam::{account_id}:root" for account_id in account_ids]},
                        "Action": [
                            "ecr:BatchCheckLayerAvailability",
                            "ecr:BatchGetImage",
                            "ecr:DescribeImages",
                            "ecr:GetDownloadUrlForLayer",
                        ],
                    }
                ],
            }
        ),
    )


def _push_policy(repository: str) -> str:
    cfg = get_dispatch_config()
    registry = _artifacts_registry()
    account_id = registry.split(".", 1)[0]
    repository_arn = f"arn:aws:ecr:{cfg.ARTIFACTS_ECR_REGION}:{account_id}:repository/{repository}"
    return json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {"Effect": "Allow", "Action": "ecr:GetAuthorizationToken", "Resource": "*"},
                {
                    "Effect": "Allow",
                    "Action": [
                        "ecr:BatchCheckLayerAvailability",
                        "ecr:InitiateLayerUpload",
                        "ecr:UploadLayerPart",
                        "ecr:CompleteLayerUpload",
                        "ecr:PutImage",
                    ],
                    "Resource": repository_arn,
                },
            ],
        }
    )


def _scoped_push_info(repository: str, tag: str) -> EcrPushInfo:
    cfg = get_dispatch_config()
    registry = _artifacts_registry()
    credentials = _assume_artifacts_role(policy=_push_policy(repository))
    expires_at = cast(datetime, credentials["expires_at"])
    if isinstance(expires_at, datetime) and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return EcrPushInfo(
        region=cfg.ARTIFACTS_ECR_REGION,
        registry=registry,
        repository=repository,
        tag=tag,
        image_uri=_tagged_image_uri(registry, repository, tag),
        endpoint_url=cfg.ARTIFACTS_AWS_ENDPOINT_URL,
        expires_at=expires_at,
        credentials=AwsCredentials(
            access_key_id=str(credentials["aws_access_key_id"]),
            secret_access_key=str(credentials["aws_secret_access_key"]),
            session_token=str(credentials["aws_session_token"]),
        ),
    )


def _uploaded_image_digest(repository: str, tag: str) -> str:
    ecr = _artifacts_client("ecr")
    batch = ecr.batch_get_image(repositoryName=repository, imageIds=[{"imageTag": tag}])
    images = batch["images"]
    if len(images) != 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded image manifest was not found")

    image_digest = images[0]["imageId"]["imageDigest"]
    return image_digest


@public_api
def create_container_image_router() -> APIRouter:
    router = APIRouter(prefix="/v2/container_images", tags=["container_images"])

    @router.get("")
    @timed_http_handler
    async def list_container_images(
        limit: int = Query(default=200, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        mine: bool = Query(default=False),
        user: AuthContext = SUBMITTER_AUTH,
    ) -> list[ContainerImageResponse]:
        async with db_session(read_only=True) as session:
            stmt = (
                select(ContainerImage)
                .order_by(
                    col(ContainerImage.created_at).desc(),
                    col(ContainerImage.name).asc(),
                    col(ContainerImage.version).desc(),
                )
                .offset(offset)
                .limit(limit)
            )
            if mine or not can_access_team_routes(user):
                stmt = stmt.where(col(ContainerImage.user_id) == user.id)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            coworld_image_ids = await _coworld_image_ids_for_response(session, rows)
        return [
            _container_image_response(image, include_public_image_uri=image.container_image_id in coworld_image_ids)
            for image in rows
        ]

    @router.get("/{image_id}")
    @timed_http_handler
    async def get_container_image(
        image_id: ContainerImageId,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> ContainerImageResponse:
        async with db_session(read_only=True) as session:
            image = (
                await session.execute(
                    select(ContainerImage).where(
                        col(ContainerImage.container_image_id) == image_id,
                        col(ContainerImage.user_id) == user.id,
                    )
                )
            ).scalar_one_or_none()
            if image is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Container image not found")
            coworld_image_ids = await _coworld_image_ids_for_response(session, [image])
        return _container_image_response(
            image,
            include_public_image_uri=image.container_image_id in coworld_image_ids,
        )

    @router.post("/upload")
    @timed_http_handler
    async def request_image_upload(
        request: ImageUploadRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> ImageUploadResponse:
        async with db_session() as session:
            if request.client_hash is not None:
                client_hash_lock_key = f"container-image-client-hash:{user.id}:{request.client_hash}"
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": client_hash_lock_key},
                )
                existing = (
                    await session.execute(
                        select(ContainerImage).where(
                            col(ContainerImage.user_id) == user.id,
                            col(ContainerImage.client_hash) == request.client_hash,
                        )
                    )
                ).scalar_one_or_none()

                if existing is not None:
                    await asyncio.to_thread(ensure_ecr_pull_policy, existing.ecr_repository)
                    pre_signed_info = None
                    registry = None
                    if existing.status == ContainerImageStatus.PENDING:
                        pre_signed_info = await asyncio.to_thread(
                            _scoped_push_info,
                            existing.ecr_repository,
                            existing.ecr_tag,
                        )
                    elif existing.image_digest is not None:
                        registry = await asyncio.to_thread(_artifacts_registry)
                    coworld_image_ids = await _coworld_image_ids_for_response(session, [existing])
                    return ImageUploadResponse(
                        image=_container_image_response(
                            existing,
                            registry,
                            include_public_image_uri=existing.container_image_id in coworld_image_ids,
                        ),
                        pre_signed_info=pre_signed_info,
                    )

            lock_key = f"container-image-version:{user.id}:{request.name}"
            await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"), {"lock_key": lock_key})
            max_version = (
                await session.execute(
                    select(func.max(ContainerImage.version)).where(
                        col(ContainerImage.user_id) == user.id,
                        col(ContainerImage.name) == request.name,
                    )
                )
            ).scalar_one_or_none()
            version = (max_version or 0) + 1
            repository = _ecr_repository(user.id, request.name)
            tag = _ecr_tag(version)

            await asyncio.to_thread(_ensure_ecr_repository, repository)
            pre_signed_info = await asyncio.to_thread(_scoped_push_info, repository, tag)
            image = ContainerImage(
                id=uuid4(),
                user_id=user.id,
                name=request.name,
                version=version,
                client_hash=request.client_hash,
                ecr_repository=repository,
                ecr_tag=tag,
                status=ContainerImageStatus.PENDING,
            )
            session.add(image)
            await session.flush()
            return ImageUploadResponse(image=_container_image_response(image), pre_signed_info=pre_signed_info)

    @router.post("/upload/complete")
    @timed_http_handler
    async def complete_image_upload(
        request: ImageUploadCompleteRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> ContainerImageResponse:
        async with db_session() as session:
            image = (
                await session.execute(
                    select(ContainerImage).where(
                        col(ContainerImage.container_image_id) == request.id,
                        col(ContainerImage.user_id) == user.id,
                    )
                )
            ).scalar_one_or_none()
            if image is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Container image not found")

            if image.status == ContainerImageStatus.READY:
                await asyncio.to_thread(ensure_ecr_pull_policy, image.ecr_repository)
                registry = await asyncio.to_thread(_artifacts_registry) if image.image_digest is not None else None
                coworld_image_ids = await _coworld_image_ids_for_response(session, [image])
                return _container_image_response(
                    image,
                    registry,
                    include_public_image_uri=image.container_image_id in coworld_image_ids,
                )

            image_digest = await asyncio.to_thread(_uploaded_image_digest, image.ecr_repository, image.ecr_tag)
            await asyncio.to_thread(ensure_ecr_pull_policy, image.ecr_repository)
            registry = await asyncio.to_thread(_artifacts_registry)
            image.image_digest = image_digest
            image.status = ContainerImageStatus.READY
            image.ready_at = datetime.now(UTC)
            session.add(image)
            await session.flush()
            await session.refresh(image)
            coworld_image_ids = await _coworld_image_ids_for_response(session, [image])
            return _container_image_response(
                image,
                registry,
                include_public_image_uri=image.container_image_id in coworld_image_ids,
            )

    return router
