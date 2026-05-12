import asyncio
import logging
import time
import urllib.request
from datetime import UTC, datetime

import boto3
from pydantic import BaseModel
from sqlalchemy import select
from sqlmodel import col

from metta.app_backend.coworld.manifest_image_ids import manifest_container_image_ids
from metta.app_backend.database import db_session
from metta.app_backend.health_server import start_health_server, update_heartbeat
from metta.app_backend.job_runner.config import get_dispatch_config
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId, ContainerImageStatus
from metta.app_backend.routes.container_image_routes import (
    _artifacts_client,
    _assume_artifacts_role,
    _digest_image_uri,
)
from metta.app_backend.v2.models import Coworld
from metta.common.otel.tracing import init_otel_tracing
from metta.common.util.log_config import init_logging, suppress_noisy_logs

logger = logging.getLogger(__name__)

_ECR_LAYER_PART_BYTES = 10 * 1024 * 1024


class OciDescriptor(BaseModel):
    mediaType: str
    digest: str
    size: int | None = None


class OciImageManifest(BaseModel):
    schemaVersion: int
    mediaType: str | None = None
    config: OciDescriptor
    layers: list[OciDescriptor]


class EcrPublicImageDetail(BaseModel):
    imageDigest: str
    imageTags: list[str] = []


class EcrPublicImagesPage(BaseModel):
    imageDetails: list[EcrPublicImageDetail]
    nextToken: str | None = None


def _artifacts_public_ecr_client():
    cfg = get_dispatch_config()
    credentials = _assume_artifacts_role()
    return boto3.client(
        "ecr-public",
        region_name=cfg.ARTIFACTS_ECR_PUBLIC_REGION,
        endpoint_url=cfg.ARTIFACTS_AWS_ENDPOINT_URL,
        aws_access_key_id=credentials["aws_access_key_id"],
        aws_secret_access_key=credentials["aws_secret_access_key"],
        aws_session_token=credentials["aws_session_token"],
    )


def _public_layer_present(public_ecr, repository: str, digest: str) -> bool:
    layers = public_ecr.batch_check_layer_availability(repositoryName=repository, layerDigests=[digest])["layers"]
    return any(layer["layerDigest"] == digest and layer["layerAvailability"] == "AVAILABLE" for layer in layers)


def _upload_public_layer(source_ecr, public_ecr, source_repository: str, public_repository: str, digest: str) -> None:
    if _public_layer_present(public_ecr, public_repository, digest):
        return

    layer_url = source_ecr.get_download_url_for_layer(repositoryName=source_repository, layerDigest=digest)[
        "downloadUrl"
    ]
    upload = public_ecr.initiate_layer_upload(repositoryName=public_repository)
    upload_id = upload["uploadId"]
    completed = False
    try:
        part_first_byte = 0
        with urllib.request.urlopen(layer_url, timeout=60) as response:
            while chunk := response.read(_ECR_LAYER_PART_BYTES):
                part_last_byte = part_first_byte + len(chunk) - 1
                public_ecr.upload_layer_part(
                    repositoryName=public_repository,
                    uploadId=upload_id,
                    partFirstByte=part_first_byte,
                    partLastByte=part_last_byte,
                    layerPartBlob=chunk,
                )
                update_heartbeat()
                part_first_byte = part_last_byte + 1
        public_ecr.complete_layer_upload(
            repositoryName=public_repository,
            uploadId=upload_id,
            layerDigests=[digest],
        )
        completed = True
    finally:
        if not completed:
            public_ecr.abort_layer_upload(repositoryName=public_repository, uploadId=upload_id)


def _public_image_digest_for_tag(public_ecr, repository: str, tag: str) -> str | None:
    next_token = None
    while True:
        request = {"repositoryName": repository, "maxResults": 1000}
        if next_token is not None:
            request["nextToken"] = next_token
        page = EcrPublicImagesPage.model_validate(public_ecr.describe_images(**request))
        for image_detail in page.imageDetails:
            if tag in image_detail.imageTags:
                return image_detail.imageDigest
        next_token = page.nextToken
        if next_token is None:
            return None


def _mirror_image_manifest_to_public_ecr(
    source_ecr,
    public_ecr,
    source_repository: str,
    source_tag: str,
    public_repository: str,
    public_tag: str,
) -> str:
    batch = source_ecr.batch_get_image(repositoryName=source_repository, imageIds=[{"imageTag": source_tag}])
    image = batch["images"][0]
    source_digest = image["imageId"]["imageDigest"]
    public_digest = _public_image_digest_for_tag(public_ecr, public_repository, public_tag)
    if public_digest is not None:
        if public_digest != source_digest:
            raise ValueError(
                f"Public ECR tag {public_repository}:{public_tag} points at {public_digest}, expected {source_digest}"
            )
        return public_digest

    image_manifest = image["imageManifest"]
    manifest = OciImageManifest.model_validate_json(image_manifest)
    digests = [manifest.config.digest, *(layer.digest for layer in manifest.layers)]
    for digest in digests:
        _upload_public_layer(source_ecr, public_ecr, source_repository, public_repository, digest)

    public_image = public_ecr.put_image(
        repositoryName=public_repository,
        imageManifest=image_manifest,
        imageTag=public_tag,
    )["image"]
    return public_image["imageId"]["imageDigest"]


def publish_container_image(image: ContainerImage) -> str | None:
    cfg = get_dispatch_config()
    if cfg.ARTIFACTS_ECR_PUBLIC_REGISTRY is None:
        return None
    public_digest = _mirror_image_manifest_to_public_ecr(
        _artifacts_client("ecr"),
        _artifacts_public_ecr_client(),
        image.ecr_repository,
        image.ecr_tag,
        cfg.ARTIFACTS_ECR_PUBLIC_REPOSITORY,
        image.container_image_id,
    )
    return _digest_image_uri(
        cfg.ARTIFACTS_ECR_PUBLIC_REGISTRY,
        cfg.ARTIFACTS_ECR_PUBLIC_REPOSITORY,
        public_digest,
    )


async def publish_pending_container_images() -> int:
    cfg = get_dispatch_config()
    if cfg.ARTIFACTS_ECR_PUBLIC_REGISTRY is None:
        return 0

    async with db_session() as session:
        coworld_image_ids: set[ContainerImageId] = set()
        coworlds = (await session.execute(select(Coworld))).scalars()
        for coworld in coworlds:
            coworld_image_ids.update(manifest_container_image_ids(coworld.manifest))
        if not coworld_image_ids:
            return 0

        images = list(
            (
                await session.execute(
                    select(ContainerImage)
                    .where(
                        col(ContainerImage.container_image_id).in_(coworld_image_ids),
                        col(ContainerImage.status) == ContainerImageStatus.READY,
                        col(ContainerImage.image_digest).is_not(None),
                        col(ContainerImage.public_image_uri).is_(None),
                    )
                    .order_by(col(ContainerImage.ready_at).asc())
                    .limit(cfg.COWORLD_IMAGE_PUBLISHER_BATCH_SIZE)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        for image in images:
            image.public_image_uri = await asyncio.to_thread(publish_container_image, image)
            image.published_at = datetime.now(UTC)
            session.add(image)
            update_heartbeat()
    return len(images)


def run_coworld_image_publisher() -> None:
    cfg = get_dispatch_config()
    start_health_server()
    logger.info("Coworld image publisher started")

    while True:
        update_heartbeat()
        published = asyncio.run(publish_pending_container_images())
        if published > 0:
            logger.info("Published %s Coworld image(s)", published)
        else:
            time.sleep(cfg.COWORLD_IMAGE_PUBLISHER_POLL_SECONDS)


if __name__ == "__main__":
    init_logging()
    suppress_noisy_logs()
    init_otel_tracing(service_name="coworld-image-publisher")
    run_coworld_image_publisher()
