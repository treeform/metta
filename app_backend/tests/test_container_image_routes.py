import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pytest import FixtureRequest
from sqlalchemy import CheckConstraint
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.models.players import Player
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.routes import container_image_routes, stats_routes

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


async def test_complete_docker_image_policy_creates_policy_version(
    test_client: TestClient,
    regular_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        stats_routes,
        "get_dispatch_config",
        lambda: SimpleNamespace(ARTIFACTS_ECR_PUSH_REGISTRY="123456789012.dkr.ecr.us-east-1.amazonaws.com"),
    )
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
