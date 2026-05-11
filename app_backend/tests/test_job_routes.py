import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlmodel import select

from metta.app_backend.clients.stats_client import StatsClient
from metta.app_backend.coworld import manifest_images
from metta.app_backend.database import db_session
from metta.app_backend.episode_runner_images import build_episode_runner_compat_image
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId, ContainerImageStatus
from metta.app_backend.models.job_request import (
    JobPolicyVersion,
    JobRequest,
    JobRequestCreate,
    JobRequestUpdate,
    JobStatus,
    JobType,
)
from metta.app_backend.queries import policy_queries
from metta.app_backend.routes import coworld_job_payloads, job_routes
from metta.app_backend.v2.models import Coworld


class TestEpisodeJobRoutes:
    def test_create_get_update_jobs(self, stats_client: StatsClient):
        job_1 = JobRequestCreate(
            job_type=JobType.episode,
            job={
                "assignments": [0, 1, 0, 1],
                "env": {"game": {"num_agents": 4}},
                "seed": 42,
                "max_action_time_ms": 5000,
            },
        )
        job_2 = job_1.model_copy(deep=True)

        jobs = [job_1, job_2]

        # Create teh jobs
        job_ids = stats_client.create_jobs(jobs)

        # Check the job ids are distinct
        assert len(job_ids) == 2
        assert len(set(job_ids)) == 2

        # Fetch them by id and check that they match what we submitted
        for i, j in enumerate(jobs):
            job = stats_client.get_job(job_ids[i])
            assert job.job_type == JobType.episode
            assert job.id == job_ids[i]
            for key, value in j.job.items():
                assert job.job[key] == value, f"Mismatch for {key}"

        # Jobs start as dispatched (dispatch_job stub succeeds)
        fetched_job = stats_client.get_job(job_ids[0])
        assert fetched_job.status == JobStatus.dispatched

        # Update to running
        stats_client.update_job(job_ids[0], JobRequestUpdate(status=JobStatus.running, worker="worker1"))
        fetched_job = stats_client.get_job(job_ids[0])
        assert fetched_job.status == JobStatus.running

        # Update to completed
        stats_client.update_job(job_ids[0], JobRequestUpdate(status=JobStatus.completed))
        fetched_job = stats_client.get_job(job_ids[0])
        assert fetched_job.status == JobStatus.completed

        # Fetch jobs by status and confirm filtering works
        completed_jobs = stats_client.list_jobs(statuses=[JobStatus.completed])
        assert len(completed_jobs) == 1
        assert completed_jobs[0].id == job_ids[0]

        dispatched_jobs = stats_client.list_jobs(statuses=[JobStatus.dispatched])
        assert len(dispatched_jobs) == 1
        assert dispatched_jobs[0].id == job_ids[1]

    @pytest.mark.parametrize("idempotency_key", ["abcd", "x" * 201])
    def test_create_job_request_validates_idempotency_key_length(self, idempotency_key: str):
        with pytest.raises(ValidationError):
            JobRequestCreate(
                job_type=JobType.episode,
                idempotency_key=idempotency_key,
                job={
                    "assignments": [0],
                    "env": {"game": {"num_agents": 1}},
                    "seed": 42,
                },
            )

    def test_create_jobs_reuses_idempotency_key(self, stats_client: StatsClient):
        idempotency_key = f"test-job-{uuid4()}"
        job = JobRequestCreate(
            job_type=JobType.episode,
            idempotency_key=idempotency_key,
            job={
                "assignments": [0],
                "env": {"game": {"num_agents": 1}},
                "seed": 42,
            },
        )

        first_job_ids = stats_client.create_jobs([job])
        second_job_ids = stats_client.create_jobs([job.model_copy(deep=True)])

        assert second_job_ids == first_job_ids
        stored_job = stats_client.get_job(first_job_ids[0])
        assert stored_job.idempotency_key == idempotency_key
        assert "idempotency_key" not in stored_job.job

    def test_create_jobs_rejects_duplicate_idempotency_key_in_same_batch(self, stats_client: StatsClient):
        idempotency_key = f"test-job-{uuid4()}"
        job = JobRequestCreate(
            job_type=JobType.episode,
            idempotency_key=idempotency_key,
            job={
                "assignments": [0],
                "env": {"game": {"num_agents": 1}},
                "seed": 42,
            },
        )

        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            stats_client.create_jobs([job, job.model_copy(deep=True)])

        assert exc_info.value.response.status_code == 400
        assert "unique within a batch" in exc_info.value.response.json()["detail"]

    def test_create_jobs_records_transition_for_each_dispatched_job(
        self, stats_client: StatsClient, monkeypatch: pytest.MonkeyPatch
    ):
        transitions = []

        class Metrics:
            def record_transition(self, *args, **kwargs):
                transitions.append((args, kwargs))

        monkeypatch.setattr(job_routes, "get_job_metrics", Metrics)

        job = JobRequestCreate(
            job_type=JobType.episode,
            job={
                "assignments": [0],
                "env": {"game": {"num_agents": 1}},
                "seed": 42,
            },
        )

        job_ids = stats_client.create_jobs([job, job.model_copy(deep=True)])

        assert len(job_ids) == 2
        assert len(transitions) == 2
        assert {kwargs["job"].id for _, kwargs in transitions} == set(job_ids)
        assert all(kwargs["from_status"] == JobStatus.pending for _, kwargs in transitions)
        assert all(kwargs["to_status"] == JobStatus.dispatched for _, kwargs in transitions)

    def test_create_jobs_dispatches_pending_idempotency_retry(
        self, stats_client: StatsClient, monkeypatch: pytest.MonkeyPatch
    ):
        idempotency_key = f"test-job-{uuid4()}"
        job = JobRequestCreate(
            job_type=JobType.episode,
            idempotency_key=idempotency_key,
            job={
                "assignments": [0],
                "env": {"game": {"num_agents": 1}},
                "seed": 42,
            },
        )

        async def create_pending_job() -> UUID:
            async with db_session() as session:
                db_job = JobRequest(
                    job_type=JobType.episode,
                    idempotency_key=job.idempotency_key,
                    job=job.job,
                    user_id="test-user",
                )
                session.add(db_job)
                await session.commit()
                return db_job.id

        pending_job_id = asyncio.run(create_pending_job())
        dispatch_calls: list[UUID] = []
        dispatch_statuses: list[JobStatus] = []
        transitions = []

        def record_dispatch(
            db_job: JobRequest,
            policy_s3_keys: dict | None = None,
            policy_version_ids: dict | None = None,
        ):
            async def stored_status() -> JobStatus:
                async with db_session(read_only=True) as session:
                    stored = await session.get(JobRequest, db_job.id)
                    assert stored is not None
                    return stored.status

            dispatch_statuses.append(asyncio.run(stored_status()))
            dispatch_calls.append(db_job.id)
            return f"mock-k8s-job-{db_job.id.hex[:8]}"

        class Metrics:
            def record_transition(self, *args, **kwargs):
                transitions.append((args, kwargs))

        monkeypatch.setattr(job_routes, "dispatch_job", record_dispatch)
        monkeypatch.setattr(job_routes, "get_job_metrics", Metrics)

        job_ids = stats_client.create_jobs([job])

        assert job_ids == [pending_job_id]
        assert dispatch_calls == [pending_job_id]
        assert dispatch_statuses == [JobStatus.pending]
        assert stats_client.get_job(pending_job_id).status == JobStatus.dispatched
        assert len(transitions) == 1
        assert transitions[0][1]["from_status"] == JobStatus.pending
        assert transitions[0][1]["to_status"] == JobStatus.dispatched

        dispatch_calls.clear()
        assert stats_client.create_jobs([job]) == [pending_job_id]
        assert dispatch_calls == []
        assert len(transitions) == 1

    def test_create_jobs_reuses_concurrently_reserved_idempotency_key(
        self, stats_client: StatsClient, monkeypatch: pytest.MonkeyPatch
    ):
        idempotency_key = f"test-job-{uuid4()}"
        job = JobRequestCreate(
            job_type=JobType.episode,
            idempotency_key=idempotency_key,
            job={
                "assignments": [0],
                "env": {"game": {"num_agents": 1}},
                "seed": 42,
            },
        )
        competing_ids: list[UUID] = []

        async def reserve_idempotency_key(_jobs: list[JobRequestCreate]) -> None:
            async with db_session() as session:
                db_job = JobRequest(
                    job_type=JobType.episode,
                    idempotency_key=job.idempotency_key,
                    job=job.job,
                    user_id="competing-user",
                )
                session.add(db_job)
                await session.commit()
                competing_ids.append(db_job.id)

        dispatch_calls: list[UUID] = []

        def record_dispatch(
            db_job: JobRequest,
            policy_s3_keys: dict | None = None,
            policy_version_ids: dict | None = None,
        ):
            dispatch_calls.append(db_job.id)
            return f"mock-k8s-job-{db_job.id.hex[:8]}"

        monkeypatch.setattr(job_routes, "_validate_episode_runner_images", reserve_idempotency_key)
        monkeypatch.setattr(job_routes, "dispatch_job", record_dispatch)

        job_ids = stats_client.create_jobs([job])

        assert job_ids == competing_ids
        assert dispatch_calls == competing_ids
        assert stats_client.get_job(competing_ids[0]).status == JobStatus.dispatched

    def test_create_jobs_accepts_known_episode_runner_image(self, stats_client: StatsClient):
        with patch(
            "metta.app_backend.routes.job_routes.list_available_episode_runner_compat_versions",
            new=AsyncMock(return_value=["0.6"]),
        ):
            job_ids = stats_client.create_jobs(
                [
                    JobRequestCreate(
                        job_type=JobType.episode,
                        job={
                            "assignments": [0],
                            "env": {"game": {"num_agents": 1}},
                            "seed": 42,
                            "episode_runner_image": build_episode_runner_compat_image("0.6"),
                        },
                    )
                ]
            )

        assert len(job_ids) == 1

    def test_create_jobs_returns_ids_in_submission_order(self, stats_client: StatsClient):
        jobs = [
            JobRequestCreate(
                job_type=JobType.episode,
                job={
                    "assignments": [0],
                    "env": {"game": {"num_agents": 1}},
                    "seed": seed,
                },
            )
            for seed in range(10, 15)
        ]

        job_ids = stats_client.create_jobs(jobs)

        assert [stats_client.get_job(job_id).job["seed"] for job_id in job_ids] == [10, 11, 12, 13, 14]

    def test_create_jobs_rejects_unknown_episode_runner_image(self, stats_client: StatsClient):
        with patch(
            "metta.app_backend.routes.job_routes.list_available_episode_runner_compat_versions",
            new=AsyncMock(return_value=["0.6"]),
        ):
            with pytest.raises(httpx.HTTPStatusError) as exc_info:
                stats_client.create_jobs(
                    [
                        JobRequestCreate(
                            job_type=JobType.episode,
                            job={
                                "assignments": [0],
                                "env": {"game": {"num_agents": 1}},
                                "seed": 42,
                                "episode_runner_image": build_episode_runner_compat_image("0.7"),
                            },
                        )
                    ]
                )

        assert exc_info.value.response.status_code == 400
        assert "episode_runner_image" in exc_info.value.response.json()["detail"]

    def test_create_jobs_injects_policy_names_for_metta_policy_uris(self, stats_client: StatsClient):
        policy_id = stats_client.create_policy("alpha").id
        policy_version_id = stats_client.create_policy_version(
            policy_id,
            policy_spec={},
            s3_path="s3://test-policy-bucket/cogames/submissions/policy.zip",
        ).id
        job_ids = stats_client.create_jobs(
            [
                JobRequestCreate(
                    job_type=JobType.episode,
                    job={
                        "policy_uris": [f"metta://policy/{policy_version_id}"],
                        "assignments": [0],
                        "env": {"game": {"num_agents": 1}},
                        "seed": 42,
                    },
                )
            ]
        )

        stored_job = stats_client.get_job(job_ids[0])
        assert stored_job.job["policy_names"] == ["alpha:v1"]

    def test_create_jobs_rejects_metta_policy_without_s3_path(self, stats_client: StatsClient):
        policy_id = stats_client.create_policy("missing-artifact").id
        policy_version_id = stats_client.create_policy_version(policy_id, policy_spec={}).id

        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            stats_client.create_jobs(
                [
                    JobRequestCreate(
                        job_type=JobType.episode,
                        job={
                            "policy_uris": [f"metta://policy/{policy_version_id}"],
                            "assignments": [0],
                            "env": {"game": {"num_agents": 1}},
                            "seed": 42,
                        },
                    )
                ]
            )

        assert exc_info.value.response.status_code == 400
        assert "has no s3_path" in exc_info.value.response.json()["detail"]

    def test_create_jobs_rejects_metta_policy_in_foreign_s3_bucket(self, stats_client: StatsClient):
        policy_id = stats_client.create_policy("foreign-bucket-artifact").id

        async def create_policy_version_in_foreign_bucket() -> UUID:
            return await policy_queries.create_policy_version(
                policy_id=policy_id,
                s3_path="s3://other-policy-bucket/cogames/submissions/policy.zip",
                git_hash=None,
                policy_spec={},
                attributes={},
            )

        policy_version_id = asyncio.run(create_policy_version_in_foreign_bucket())

        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            stats_client.create_jobs(
                [
                    JobRequestCreate(
                        job_type=JobType.episode,
                        job={
                            "policy_uris": [f"metta://policy/{policy_version_id}"],
                            "assignments": [0],
                            "env": {"game": {"num_agents": 1}},
                            "seed": 42,
                        },
                    )
                ]
            )

        assert exc_info.value.response.status_code == 400
        assert "must use bucket test-policy-bucket" in exc_info.value.response.json()["detail"]

    def test_create_coworld_job_hydrates_runtime_payload(
        self, stats_client: StatsClient, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            coworld_job_payloads,
            "_artifacts_registry",
            lambda: "123456789012.dkr.ecr.us-east-1.amazonaws.com",
        )
        monkeypatch.setattr(
            manifest_images,
            "_artifacts_registry",
            lambda: "123456789012.dkr.ecr.us-east-1.amazonaws.com",
        )
        monkeypatch.setattr(
            coworld_job_payloads,
            "get_dispatch_config",
            lambda: SimpleNamespace(ARTIFACTS_ECR_PULL_REGISTRY="localhost.localstack.cloud:4510"),
        )
        monkeypatch.setattr(
            manifest_images,
            "get_dispatch_config",
            lambda: SimpleNamespace(ARTIFACTS_ECR_PULL_REGISTRY="localhost.localstack.cloud:4510"),
        )
        pull_policy_repositories: list[str] = []
        monkeypatch.setattr(coworld_job_payloads, "ensure_ecr_pull_policy", pull_policy_repositories.append)
        monkeypatch.setattr(manifest_images, "ensure_ecr_pull_policy", pull_policy_repositories.append)

        async def create_coworld_image() -> tuple[str, ContainerImageId]:
            async with db_session() as session:
                game_image = ContainerImage(
                    user_id="regular@example.com",
                    name="paintarena-game",
                    version=1,
                    ecr_repository="cogames/game",
                    ecr_tag="v1",
                    image_digest="sha256:digest",
                    status=ContainerImageStatus.READY,
                )
                declared_player_image = ContainerImage(
                    user_id="regular@example.com",
                    name="paintarena-declared-player",
                    version=1,
                    ecr_repository="cogames/player",
                    ecr_tag="v1",
                    image_digest="sha256:player-digest",
                    status=ContainerImageStatus.READY,
                )
                grader_image = ContainerImage(
                    user_id="regular@example.com",
                    name="paintarena-grader",
                    version=1,
                    ecr_repository="cogames/grader",
                    ecr_tag="v1",
                    image_digest="sha256:grader-digest",
                    status=ContainerImageStatus.READY,
                )
                image = ContainerImage(
                    user_id="regular@example.com",
                    name="paintarena-player",
                    version=1,
                    ecr_repository="cogames/regular-example.com-3340bcead57d/paintarena-player",
                    ecr_tag="v1",
                    image_digest="sha256:player-digest",
                    status=ContainerImageStatus.READY,
                )
                session.add(game_image)
                session.add(declared_player_image)
                session.add(grader_image)
                session.add(image)
                await session.commit()
                await session.refresh(game_image)
                await session.refresh(declared_player_image)
                await session.refresh(grader_image)
                await session.refresh(image)

                coworld = Coworld(
                    user_id="regular@example.com",
                    name=f"paintarena-{uuid4()}",
                    version="0.1.0",
                    manifest={
                        "game": {
                            "name": "paintarena",
                            "version": "0.1.0",
                            "description": "Paintarena test manifest",
                            "owner": "regular@example.com",
                            "runnable": {
                                "type": "game",
                                "image": str(game_image.container_image_id),
                                "run": ["python", "/app/game/server.py"],
                                "env": {"HELPER_IMAGE": str(grader_image.container_image_id)},
                            },
                            "config_schema": {"type": "object"},
                            "results_schema": {"type": "object"},
                            "protocols": {
                                "player": {"type": "uri", "value": "https://example.com/player.md"},
                                "global": {"type": "uri", "value": "https://example.com/global.md"},
                            },
                        },
                        "player": [
                            {
                                "id": "sweep-painter",
                                "name": "Sweep Painter",
                                "type": "player",
                                "image": str(declared_player_image.container_image_id),
                                "description": "Paints tiles.",
                            }
                        ],
                        "grader": [
                            {
                                "id": "score-grader",
                                "name": "Score Grader",
                                "type": "grader",
                                "image": str(grader_image.container_image_id),
                                "description": "Grades scores.",
                            }
                        ],
                        "variants": [
                            {
                                "id": "paintarena-default",
                                "name": "Paint Arena Default",
                                "game_config": {"width": 12, "height": 8},
                                "description": "Default arena.",
                            }
                        ],
                        "certification": {
                            "game_config": {"width": 12, "height": 8},
                            "players": [{"player_id": "sweep-painter"}],
                        },
                    },
                    manifest_hash=f"sha256:{uuid4().hex}",
                    size_bytes=123,
                )
                session.add(coworld)
                await session.commit()
                await session.refresh(coworld)
                return str(coworld.coworld_id), image.container_image_id

        coworld_id, image_id = asyncio.run(create_coworld_image())
        policy_id = stats_client.create_policy(f"paintarena-policy-{uuid4()}").id
        policy_version_id = stats_client.create_policy_version(
            policy_id,
            policy_spec={},
            attributes={"kind": "docker-img", "run": ["python", "/app/player/player.py"], "env": {"ROLE": "painter"}},
            container_image_id=image_id,
        ).id

        job_ids = stats_client.create_jobs(
            [
                JobRequestCreate(
                    job_type=JobType.coworld_episode,
                    job={
                        "coworld_id": coworld_id,
                        "policy_version_ids": [str(policy_version_id)],
                        "game_config": {"width": 12, "height": 8, "players": [{"team": 0}]},
                        "episode_tags": {"smoke": "true"},
                    },
                )
            ]
        )

        stored_job = stats_client.get_job(job_ids[0])
        assert "policy_version_ids" not in stored_job.job
        assert stored_job.job["coworld_id"] == coworld_id
        assert stored_job.job["game_config"] == {"width": 12, "height": 8, "players": [{"team": 0}]}
        assert (
            stored_job.job["manifest"]["game"]["runnable"]["image"]
            == "localhost.localstack.cloud:4510/cogames/game@sha256:digest"
        )
        assert (
            stored_job.job["manifest"]["player"][0]["image"]
            == "localhost.localstack.cloud:4510/cogames/player@sha256:player-digest"
        )
        assert (
            stored_job.job["manifest"]["grader"][0]["image"]
            == "localhost.localstack.cloud:4510/cogames/grader@sha256:grader-digest"
        )
        assert (
            stored_job.job["manifest"]["game"]["runnable"]["env"]["HELPER_IMAGE"]
            == "localhost.localstack.cloud:4510/cogames/grader@sha256:grader-digest"
        )
        assert stored_job.job["policy_names"][0].startswith("paintarena-policy-")
        assert set(pull_policy_repositories) == {
            "cogames/game",
            "cogames/player",
            "cogames/grader",
            "cogames/regular-example.com-3340bcead57d/paintarena-player",
        }
        assert stored_job.job["players"] == [
            {
                "type": "player",
                "image": (
                    "localhost.localstack.cloud:4510/"
                    "cogames/regular-example.com-3340bcead57d/paintarena-player@sha256:player-digest"
                ),
                "run": ["python", "/app/player/player.py"],
                "env": {"ROLE": "painter"},
            }
        ]

        async def load_job_policy_versions() -> list[JobPolicyVersion]:
            async with db_session(read_only=True) as session:
                rows = await session.execute(select(JobPolicyVersion).where(JobPolicyVersion.job_id == job_ids[0]))
                return list(rows.scalars().all())

        job_policy_versions = asyncio.run(load_job_policy_versions())
        assert [(jpv.position, jpv.policy_version_id) for jpv in job_policy_versions] == [(0, policy_version_id)]

    def test_create_coworld_job_payload_requires_game_config(self):
        with pytest.raises(ValidationError, match="game_config"):
            coworld_job_payloads._CoworldEpisodeJobPayload.model_validate(
                {
                    "coworld_id": "cow_11111111-1111-1111-1111-111111111111",
                    "policy_version_ids": [str(uuid4())],
                }
            )
