import json
import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pytest import FixtureRequest
from sqlalchemy import CheckConstraint
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.job_runner import coworld_image_publisher
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.models.players import Player
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.routes import container_image_routes, stats_routes
from metta.app_backend.v2.models import Coworld

pytestmark = pytest.mark.asyncio


def _push_info(repository: str, tag: str) -> container_image_routes.EcrPushInfo:
    return container_image_routes.EcrPushInfo(
        region="us-east-1",
        registry="123456789012.dkr.ecr.us-east-1.amazonaws.com",
        repository=repository,
        tag=tag,
        image_uri=f"123456789012.dkr.ecr.us-east-1.amazonaws.com/{repository}:{tag}",
        expires_at=datetime(2026, 5, 6, 21, tzinfo=UTC),
        credentials=container_image_routes.AwsCredentials(
            access_key_id="access-key",
            secret_access_key="secret-key",
            session_token="session-token",
        ),
    )


@pytest.fixture(autouse=True)
def mock_container_image_ecr(monkeypatch: pytest.MonkeyPatch, request: FixtureRequest) -> None:
    monkeypatch.setattr(container_image_routes, "_ensure_ecr_repository", lambda repository: None)
    monkeypatch.setattr(container_image_routes, "_scoped_push_info", _push_info)
    monkeypatch.setattr(
        container_image_routes,
        "_artifacts_registry",
        lambda: "123456789012.dkr.ecr.us-east-1.amazonaws.com",
    )
    if request.node.name == "test_uploaded_image_digest_returns_ecr_digest":
        return
    monkeypatch.setattr(
        container_image_routes,
        "_uploaded_image_digest",
        lambda repository, tag: "sha256:uploaded-image-digest",
    )


async def test_container_image_upload_is_idempotent_while_pending(
    test_client: TestClient,
    regular_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pull_policy_repositories: list[str] = []
    monkeypatch.setattr(container_image_routes, "ensure_ecr_pull_policy", pull_policy_repositories.append)
    payload = {"name": "Paint Arena", "client_hash": "sha256:client-hash"}

    created = test_client.post("/v2/container_images/upload", json=payload, headers=regular_headers)
    repeated = test_client.post(
        "/v2/container_images/upload", json=payload | {"name": "Other Name"}, headers=regular_headers
    )

    assert created.status_code == 200
    assert repeated.status_code == 200
    created_body = created.json()
    repeated_body = repeated.json()
    assert repeated_body["image"]["id"] == created_body["image"]["id"]
    assert repeated_body["image"]["name"] == "Paint Arena"
    assert repeated_body["image"]["status"] == ContainerImageStatus.PENDING
    assert repeated_body["pre_signed_info"]["repository"] == created_body["pre_signed_info"]["repository"]
    assert repeated_body["pre_signed_info"]["tag"] == "v1"
    assert pull_policy_repositories == ["cogames/regular-example.com-3340bcead57d/paint-arena"]

    async with db_session() as session:
        images = (await session.execute(select(ContainerImage))).scalars().all()
    assert len(images) == 1
    assert images[0].client_hash == "sha256:client-hash"
    assert images[0].ecr_repository.startswith("cogames/regular-example.com-")


async def test_container_image_upload_without_client_hash_always_allocates_version(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    created = test_client.post("/v2/container_images/upload", json={"name": "Paint Arena"}, headers=regular_headers)
    repeated = test_client.post("/v2/container_images/upload", json={"name": "Paint Arena"}, headers=regular_headers)

    assert created.status_code == 200
    assert repeated.status_code == 200
    assert created.json()["image"]["version"] == 1
    assert repeated.json()["image"]["version"] == 2


async def test_container_image_list_returns_owned_images_newest_first(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    created_at = datetime(2026, 5, 8, tzinfo=UTC)
    old = await _insert_container_image(
        user_id="regular@example.com",
        name="old-runtime",
        version=1,
        created_at=created_at,
    )
    newest = await _insert_container_image(
        user_id="regular@example.com",
        name="new-runtime",
        version=1,
        created_at=created_at.replace(minute=2),
    )
    await _insert_container_image(
        user_id="other@example.com",
        name="other-runtime",
        version=1,
        created_at=created_at.replace(minute=3),
    )

    response = test_client.get("/v2/container_images?limit=2&offset=0", headers=regular_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [newest.container_image_id, old.container_image_id]


async def test_container_image_list_returns_all_images_for_softmax_team_by_default(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    created_at = datetime(2026, 5, 8, tzinfo=UTC)
    regular = await _insert_container_image(
        user_id="regular@example.com",
        name="regular-runtime",
        version=1,
        created_at=created_at,
    )
    softmax = await _insert_container_image(
        user_id="debug_user_id",
        name="softmax-runtime",
        version=1,
        created_at=created_at.replace(minute=1),
    )
    other = await _insert_container_image(
        user_id="other@example.com",
        name="other-runtime",
        version=1,
        created_at=created_at.replace(minute=2),
    )

    response = test_client.get("/v2/container_images?limit=10", headers=softmax_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [
        other.container_image_id,
        softmax.container_image_id,
        regular.container_image_id,
    ]


async def test_container_image_list_mine_filters_softmax_team_to_owned_images(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    await _insert_container_image(user_id="other@example.com", name="other-runtime", version=1)
    softmax = await _insert_container_image(user_id="debug_user_id", name="softmax-runtime", version=1)

    response = test_client.get("/v2/container_images?mine=true", headers=softmax_headers)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [softmax.container_image_id]


async def test_container_image_list_exposes_public_uri_only_for_coworld_images(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    generic_policy = await _insert_container_image(user_id="regular@example.com", name="paintbot", version=1)
    coworld_runtime = await _insert_container_image(user_id="regular@example.com", name="paintarena-runtime", version=1)
    await _insert_coworld_with_image(coworld_runtime)

    response = test_client.get("/v2/container_images?limit=10", headers=regular_headers)

    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()}
    assert rows[generic_policy.container_image_id]["status"] == "ready"
    assert rows[generic_policy.container_image_id]["public_image_uri"] is None
    assert rows[coworld_runtime.container_image_id]["status"] == "published"
    assert (
        rows[coworld_runtime.container_image_id]["public_image_uri"]
        == "public.ecr.aws/softmax/paintarena-runtime@sha256:public"
    )


async def test_container_image_detail_is_scoped_to_authenticated_user(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    image = await _insert_container_image(user_id="regular@example.com", name="regular-runtime", version=1)
    other_image = await _insert_container_image(user_id="other@example.com", name="other-runtime", version=1)

    response = test_client.get(f"/v2/container_images/{image.container_image_id}", headers=regular_headers)
    other_response = test_client.get(f"/v2/container_images/{other_image.container_image_id}", headers=regular_headers)

    assert response.status_code == 200
    assert response.json()["id"] == image.container_image_id
    assert response.json()["name"] == "regular-runtime"
    assert other_response.status_code == 404


async def test_container_image_complete_records_digest_and_ready_retry_skips_credentials(
    test_client: TestClient,
    regular_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pull_policy_repositories: list[str] = []
    monkeypatch.setattr(container_image_routes, "ensure_ecr_pull_policy", pull_policy_repositories.append)
    upload = test_client.post(
        "/v2/container_images/upload",
        json={"name": "paintarena-runtime", "client_hash": "sha256:client-hash"},
        headers=regular_headers,
    )
    image_id = upload.json()["image"]["id"]

    completed = test_client.post("/v2/container_images/upload/complete", json={"id": image_id}, headers=regular_headers)
    repeated = test_client.post(
        "/v2/container_images/upload",
        json={"name": "paintarena-runtime", "client_hash": "sha256:client-hash"},
        headers=regular_headers,
    )

    assert completed.status_code == 200
    completed_body = completed.json()
    assert completed_body["status"] == ContainerImageStatus.READY
    assert completed_body["image_digest"] == "sha256:uploaded-image-digest"
    assert (
        completed_body["image_uri"] == "123456789012.dkr.ecr.us-east-1.amazonaws.com/"
        "cogames/regular-example.com-3340bcead57d/paintarena-runtime@sha256:uploaded-image-digest"
    )

    assert repeated.status_code == 200
    repeated_body = repeated.json()
    assert repeated_body["image"]["id"] == image_id
    assert repeated_body["image"]["status"] == ContainerImageStatus.READY
    assert repeated_body["pre_signed_info"] is None
    assert pull_policy_repositories == [
        "cogames/regular-example.com-3340bcead57d/paintarena-runtime",
        "cogames/regular-example.com-3340bcead57d/paintarena-runtime",
    ]


async def test_container_image_complete_leaves_public_publish_pending(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    upload = test_client.post(
        "/v2/container_images/upload",
        json={"name": "paintarena-runtime", "client_hash": "sha256:public-client-hash"},
        headers=regular_headers,
    )
    image_id = upload.json()["image"]["id"]

    completed = test_client.post("/v2/container_images/upload/complete", json={"id": image_id}, headers=regular_headers)

    assert completed.status_code == 200
    completed_body = completed.json()
    assert completed_body["public_image_uri"] is None
    async with db_session() as session:
        image = (await session.execute(select(ContainerImage))).scalar_one()
    assert image.image_digest == "sha256:uploaded-image-digest"
    assert image.public_image_uri is None
    assert image.published_at is None


async def test_coworld_image_publisher_publishes_ready_image(
    test_client: TestClient,
    regular_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    published: list[tuple[str, str | None]] = []

    def publish(image: ContainerImage) -> str:
        published.append((image.ecr_repository, image.image_digest))
        return f"public.ecr.aws/softmax/cogames@{image.image_digest}"

    monkeypatch.setattr(coworld_image_publisher, "publish_container_image", publish)
    monkeypatch.setattr(
        coworld_image_publisher,
        "get_dispatch_config",
        lambda: SimpleNamespace(
            ARTIFACTS_ECR_PUBLIC_REGISTRY="public.ecr.aws/softmax",
            COWORLD_IMAGE_PUBLISHER_BATCH_SIZE=5,
        ),
    )
    async with db_session() as session:
        image = ContainerImage(
            user_id="regular@example.com",
            name="paintarena-runtime",
            version=1,
            client_hash="sha256:public-client-hash",
            ecr_repository="cogames/regular-example.com-3340bcead57d/paintarena-runtime",
            ecr_tag="v1",
            image_digest="sha256:uploaded-image-digest",
            status=ContainerImageStatus.READY,
            ready_at=datetime.now(UTC),
        )
        session.add(image)
        await session.flush()
        await session.refresh(image)
        session.add(
            Coworld(
                user_id=image.user_id,
                name="paintarena",
                version="0.1.0",
                manifest={"game": {"runnable": {"image": str(image.container_image_id)}}},
                manifest_hash=f"sha256:{image.container_image_id}",
                size_bytes=123,
            )
        )

    assert await coworld_image_publisher.publish_pending_container_images() == 1

    assert published == [
        ("cogames/regular-example.com-3340bcead57d/paintarena-runtime", "sha256:uploaded-image-digest")
    ]
    async with db_session() as session:
        image = (await session.execute(select(ContainerImage))).scalar_one()
    assert image.public_image_uri == "public.ecr.aws/softmax/cogames@sha256:uploaded-image-digest"
    assert image.published_at is not None

    response = test_client.get("/v2/container_images", headers=regular_headers)
    assert response.status_code == 200
    assert response.json()[0]["status"] == "published"


async def test_coworld_image_publisher_skips_policy_images(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ = test_client
    published: list[str] = []

    def publish(image: ContainerImage) -> str:
        published.append(image.ecr_repository)
        return f"public.ecr.aws/softmax/cogames@{image.image_digest}"

    monkeypatch.setattr(coworld_image_publisher, "publish_container_image", publish)
    monkeypatch.setattr(
        coworld_image_publisher,
        "get_dispatch_config",
        lambda: SimpleNamespace(
            ARTIFACTS_ECR_PUBLIC_REGISTRY="public.ecr.aws/softmax",
            COWORLD_IMAGE_PUBLISHER_BATCH_SIZE=5,
        ),
    )
    async with db_session() as session:
        session.add(
            ContainerImage(
                user_id="regular@example.com",
                name="paintbot",
                version=1,
                client_hash="sha256:policy-client-hash",
                ecr_repository="cogames/regular-example.com-3340bcead57d/paintbot",
                ecr_tag="v1",
                image_digest="sha256:uploaded-image-digest",
                status=ContainerImageStatus.READY,
                ready_at=datetime.now(UTC),
            )
        )

    assert await coworld_image_publisher.publish_pending_container_images() == 0
    assert published == []
    async with db_session() as session:
        image = (await session.execute(select(ContainerImage))).scalar_one()
    assert image.public_image_uri is None
    assert image.published_at is None


async def test_complete_docker_image_policy_creates_policy_version(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    async with db_session() as session:
        image = ContainerImage(
            user_id="regular@example.com",
            name="paintbot",
            version=1,
            client_hash="sha256:client-hash",
            ecr_repository="cogames/regular-example.com-3340bcead57d/paintbot",
            ecr_tag="v1",
            image_digest="sha256:uploaded-image-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.commit()
        await session.refresh(image)
        image_id = str(image.container_image_id)

    response = test_client.post(
        "/stats/policies/docker-img/complete",
        json={"name": "paintbot", "container_image_id": image_id},
        headers=regular_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "paintbot"
    async with db_session() as session:
        policy_version = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.id == body["id"]))
        ).scalar_one()
        default_player = (
            await session.execute(
                select(Player)
                .where(Player.owner_user_id == "regular@example.com")
                .where(col(Player.is_default).is_(True))
            )
        ).scalar_one()
    assert policy_version.s3_path is None
    assert policy_version.container_image_id == image_id
    assert policy_version.player_id == default_player.player_id
    assert default_player.is_default
    assert policy_version.attributes == {"kind": "docker-img"}


async def test_complete_docker_image_policy_stores_policy_secrets(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    async with db_session() as session:
        image = ContainerImage(
            user_id="regular@example.com",
            name="secret-paintbot",
            version=1,
            client_hash="sha256:client-hash",
            ecr_repository="cogames/regular-example.com-3340bcead57d/secret-paintbot",
            ecr_tag="v1",
            image_digest="sha256:uploaded-image-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.commit()
        await session.refresh(image)
        image_id = str(image.container_image_id)

    secrets_client = MagicMock()
    with patch("boto3.client", return_value=secrets_client):
        response = test_client.post(
            "/stats/policies/docker-img/complete",
            json={
                "name": "secret-paintbot",
                "container_image_id": image_id,
                "policy_secret_env": {
                    "USE_BEDROCK": "true",
                    "ANTHROPIC_API_KEY": "sk-ant-test",
                },
            },
            headers=regular_headers,
        )

    assert response.status_code == 200
    body = response.json()
    policy_version_id = body["id"]
    secrets_client.create_secret.assert_called_once_with(
        Name=f"cogames/policy-secrets/{policy_version_id}",
        SecretString=json.dumps({"USE_BEDROCK": "true", "ANTHROPIC_API_KEY": "sk-ant-test"}),
    )
    async with db_session() as session:
        policy_version = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.id == UUID(policy_version_id)))
        ).scalar_one()
    assert str(policy_version.id) == policy_version_id
    assert policy_version.container_image_id == image_id


async def test_complete_docker_image_policy_preserves_creation_failure_when_secret_cleanup_fails(
    test_client: TestClient,
    regular_headers: dict[str, str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with db_session() as session:
        image = ContainerImage(
            user_id="regular@example.com",
            name="secret-paintbot",
            version=1,
            client_hash="sha256:client-hash",
            ecr_repository="cogames/regular-example.com-3340bcead57d/secret-paintbot",
            ecr_tag="v1",
            image_digest="sha256:uploaded-image-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.commit()
        await session.refresh(image)
        image_id = str(image.container_image_id)

    secrets_client = MagicMock()
    secrets_client.delete_secret.side_effect = RuntimeError("delete failure")
    with (
        caplog.at_level(logging.WARNING, logger=stats_routes.logger.name),
        patch("boto3.client", return_value=secrets_client),
        patch(
            "metta.app_backend.routes.stats_routes.policy_queries.create_policy_version",
            new=AsyncMock(side_effect=RuntimeError("db failure")),
        ),
    ):
        response = test_client.post(
            "/stats/policies/docker-img/complete",
            json={
                "name": "secret-paintbot",
                "container_image_id": image_id,
                "policy_secret_env": {"ANTHROPIC_API_KEY": "sk-ant-test"},
            },
            headers=regular_headers,
        )

    assert response.status_code == 500
    assert "db failure" in response.json()["detail"]
    assert "delete failure" not in response.json()["detail"]
    secrets_client.create_secret.assert_called_once()
    secrets_client.delete_secret.assert_called_once()
    assert "Failed to delete policy secrets" in caplog.text


async def test_policy_version_model_rejects_s3_and_container_image_sources() -> None:
    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in PolicyVersion.__table__.constraints  # type: ignore[attr-defined]
        if isinstance(constraint, CheckConstraint)
    }

    assert constraints["ck_policy_versions_one_artifact_source"] == (
        "NOT (s3_path IS NOT NULL AND container_image_id IS NOT NULL)"
    )


async def test_uploaded_image_digest_returns_ecr_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeEcr:
        def batch_get_image(self, **kwargs):
            return {
                "images": [
                    {
                        "imageId": {"imageDigest": "sha256:image-digest"},
                        "imageManifest": '{"config": {"digest": "sha256:config-digest"}}',
                    }
                ]
            }

    monkeypatch.setattr(container_image_routes, "_artifacts_client", lambda service_name: FakeEcr())

    assert container_image_routes._uploaded_image_digest("repo", "v1") == "sha256:image-digest"


def _oci_manifest(layer_digest: str | None = None) -> str:
    layers = []
    if layer_digest is not None:
        layers.append(
            {
                "mediaType": "application/vnd.docker.image.rootfs.diff.tar.gzip",
                "digest": layer_digest,
            }
        )
    return json.dumps(
        {
            "schemaVersion": 2,
            "config": {
                "mediaType": "application/vnd.docker.container.image.v1+json",
                "digest": "sha256:config",
            },
            "layers": layers,
        }
    )


class FakeSourceEcr:
    def __init__(self, manifest: str, image_digest: str = "sha256:public") -> None:
        self._manifest = manifest
        self._image_digest = image_digest

    def batch_get_image(self, **kwargs):
        assert kwargs == {"repositoryName": "private/repo", "imageIds": [{"imageTag": "v1"}]}
        return {"images": [{"imageId": {"imageDigest": self._image_digest}, "imageManifest": self._manifest}]}

    def get_download_url_for_layer(self, **kwargs):
        return {"downloadUrl": f"https://layers.example/{kwargs['layerDigest']}"}


async def test_mirror_image_manifest_to_public_ecr_copies_blobs(monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = _oci_manifest("sha256:layer")

    class FakePublicEcr:
        uploaded_digests: list[str]

        def __init__(self) -> None:
            self.uploaded_digests = []

        def batch_check_layer_availability(self, **kwargs):
            return {"layers": []}

        def describe_images(self, **kwargs):
            assert kwargs == {"repositoryName": "cogames", "maxResults": 1000}
            return {"imageDetails": []}

        def initiate_layer_upload(self, **kwargs):
            assert kwargs["repositoryName"] == "cogames"
            return {"uploadId": f"upload-{len(self.uploaded_digests)}"}

        def upload_layer_part(self, **kwargs):
            assert kwargs["repositoryName"] == "cogames"
            assert kwargs["layerPartBlob"] in (b"config", b"layer")

        def complete_layer_upload(self, **kwargs):
            self.uploaded_digests.extend(kwargs["layerDigests"])

        def put_image(self, **kwargs):
            assert kwargs == {"repositoryName": "cogames", "imageManifest": manifest, "imageTag": "img_test"}
            return {"image": {"imageId": {"imageDigest": "sha256:public"}}}

    class FakeResponse:
        def __init__(self, content: bytes) -> None:
            self._content = content
            self._offset = 0

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            return None

        def read(self, size: int) -> bytes:
            chunk = self._content[self._offset : self._offset + size]
            self._offset += len(chunk)
            return chunk

    def urlopen(url: str, timeout: int) -> FakeResponse:
        assert timeout == 60
        digest = url.rsplit("/", 1)[-1]
        return FakeResponse(digest.split(":", 1)[1].encode())

    public_ecr = FakePublicEcr()
    monkeypatch.setattr(coworld_image_publisher.urllib.request, "urlopen", urlopen)

    public_digest = coworld_image_publisher._mirror_image_manifest_to_public_ecr(
        FakeSourceEcr(manifest),
        public_ecr,
        "private/repo",
        "v1",
        "cogames",
        "img_test",
    )

    assert public_digest == "sha256:public"
    assert public_ecr.uploaded_digests == ["sha256:config", "sha256:layer"]


async def test_mirror_image_manifest_to_public_ecr_reuses_existing_public_tag() -> None:
    manifest = _oci_manifest()

    class FakePublicEcr:
        def describe_images(self, **kwargs):
            assert kwargs == {"repositoryName": "cogames", "maxResults": 1000}
            return {
                "imageDetails": [
                    {"imageTags": ["img_other"], "imageDigest": "sha256:other"},
                    {"imageTags": ["img_test"], "imageDigest": "sha256:public"},
                ]
            }

        def batch_check_layer_availability(self, **kwargs):
            raise AssertionError("existing public image should not re-upload layers")

        def put_image(self, **kwargs):
            raise AssertionError("existing public image should not be overwritten")

    public_digest = coworld_image_publisher._mirror_image_manifest_to_public_ecr(
        FakeSourceEcr(manifest),
        FakePublicEcr(),
        "private/repo",
        "v1",
        "cogames",
        "img_test",
    )

    assert public_digest == "sha256:public"


async def test_mirror_image_manifest_to_public_ecr_rejects_conflicting_public_tag() -> None:
    manifest = _oci_manifest()

    class FakePublicEcr:
        def describe_images(self, **kwargs):
            return {"imageDetails": [{"imageTags": ["img_test"], "imageDigest": "sha256:other"}]}

    with pytest.raises(
        ValueError,
        match="Public ECR tag cogames:img_test points at sha256:other, expected sha256:source",
    ):
        coworld_image_publisher._mirror_image_manifest_to_public_ecr(
            FakeSourceEcr(manifest, "sha256:source"),
            FakePublicEcr(),
            "private/repo",
            "v1",
            "cogames",
            "img_test",
        )


async def test_upload_public_layer_aborts_incomplete_upload_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeSourceEcr:
        def get_download_url_for_layer(self, **kwargs):
            return {"downloadUrl": "https://layers.example/sha256:layer"}

    class FakePublicEcr:
        aborted_uploads: list[str]

        def __init__(self) -> None:
            self.aborted_uploads = []

        def batch_check_layer_availability(self, **kwargs):
            return {"layers": []}

        def initiate_layer_upload(self, **kwargs):
            return {"uploadId": "upload-1"}

        def upload_layer_part(self, **kwargs):
            raise RuntimeError("network failed")

        def abort_layer_upload(self, **kwargs):
            self.aborted_uploads.append(kwargs["uploadId"])

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            return None

        def read(self, size: int) -> bytes:
            return b"layer"

    fake_public_ecr = FakePublicEcr()
    monkeypatch.setattr(
        coworld_image_publisher.urllib.request,
        "urlopen",
        lambda url, timeout: FakeResponse(),
    )

    with pytest.raises(RuntimeError, match="network failed"):
        coworld_image_publisher._upload_public_layer(
            FakeSourceEcr(),
            fake_public_ecr,
            "private/repo",
            "cogames",
            "sha256:layer",
        )

    assert fake_public_ecr.aborted_uploads == ["upload-1"]


async def _insert_container_image(
    *,
    user_id: str,
    name: str,
    version: int,
    created_at: datetime | None = None,
) -> ContainerImage:
    image = ContainerImage(
        user_id=user_id,
        name=name,
        version=version,
        ecr_repository=f"cogames/{user_id}/{name}",
        ecr_tag=f"v{version}",
        image_digest="sha256:uploaded-image-digest",
        public_image_uri=f"public.ecr.aws/softmax/{name}@sha256:public",
        status=ContainerImageStatus.READY,
        created_at=created_at or datetime.now(UTC),
    )
    async with db_session() as session:
        session.add(image)
        await session.commit()
        await session.refresh(image)
    return image


async def _insert_coworld_with_image(image: ContainerImage) -> None:
    async with db_session() as session:
        session.add(
            Coworld(
                user_id=image.user_id,
                name=image.name,
                version=f"v{image.version}",
                manifest={"game": {"runnable": {"image": str(image.container_image_id)}}},
                manifest_hash=f"sha256:{image.container_image_id}",
                size_bytes=123,
            )
        )


async def test_ecr_pull_policy_grants_configured_runtime_accounts(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeEcr:
        policy_text: str | None = None

        def set_repository_policy(self, **kwargs):
            assert kwargs["repositoryName"] == "repo"
            self.policy_text = kwargs["policyText"]

    fake_ecr = FakeEcr()
    monkeypatch.setattr(
        container_image_routes,
        "get_dispatch_config",
        lambda: SimpleNamespace(ARTIFACTS_ECR_PULL_ACCOUNT_IDS="583928386201, 123456789012"),
    )

    container_image_routes._ensure_ecr_pull_policy(fake_ecr, "repo")

    assert fake_ecr.policy_text is not None
    policy = json.loads(fake_ecr.policy_text)
    statement = policy["Statement"][0]
    assert statement["Principal"]["AWS"] == [
        "arn:aws:iam::583928386201:root",
        "arn:aws:iam::123456789012:root",
    ]
    assert "ecr:BatchGetImage" in statement["Action"]
    assert "ecr:GetDownloadUrlForLayer" in statement["Action"]
