# ruff: noqa: E402
# need this to import and call suppress_noisy_logs first
from metta.common.util.log_config import suppress_noisy_logs

suppress_noisy_logs()
import uuid
from collections.abc import Iterator
from unittest.mock import MagicMock

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import sql
from testcontainers.postgres import PostgresContainer

from metta.app_backend import config as app_config
from metta.app_backend.clients.stats_client import StatsClient
from metta.app_backend.database import run_alembic_upgrade
from metta.app_backend.server import create_app
from metta.app_backend.test_support.client_adapter import (
    create_test_stats_client,
    get_fake_softmax_user,
    get_user_headers,
)
from metta.common.tests_support import docker_client_fixture

# Register the docker_client fixture (session-scoped so postgres_container can depend on it)
docker_client = docker_client_fixture(scope="session")


def pytest_configure(config: pytest.Config):
    """Configure test settings before any tests run (works with xdist workers)."""
    app_config.settings.RUN_MIGRATIONS = True
    app_config.settings.OBSERVATORY_AUTH_SECRET = "test_secret"


@pytest.fixture(scope="session")
def postgres_container(docker_client):
    """Create a PostgreSQL container for testing (session-scoped for performance)."""
    _ = docker_client
    container = PostgresContainer(
        image="postgres:17",
        username="test_user",
        password="test_password",
        dbname="test_db",
        driver=None,
    )
    container.start()
    yield container
    container.stop()


TEMPLATE_DB_NAME = "test_template"


@pytest.fixture(scope="session")
def template_db_uri(postgres_container: PostgresContainer) -> str:
    """Create a template database with Alembic migrations pre-applied.

    This runs once per session. Individual tests clone from this template,
    which is much faster than running migrations for each test.
    """
    db_uri = postgres_container.get_connection_url()

    # Create the template database
    with psycopg.connect(db_uri, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TEMPLATE_DB_NAME)))
            cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEMPLATE_DB_NAME)))

    # Run Alembic migrations on template
    template_uri = db_uri.replace("/test_db", f"/{TEMPLATE_DB_NAME}")
    app_config.settings.STATS_DB_URI = template_uri
    app_config.settings.STATS_DB_READ_ONLY_URI = template_uri
    run_alembic_upgrade()

    return db_uri  # Return base URI for cloning operations


def clone_template_database(base_uri: str) -> tuple[str, str]:
    """Clone the template database for an isolated test.

    Returns (cloned_db_uri, db_name) tuple.
    """
    db_name = f"test_{uuid.uuid4().hex[:8]}"

    with psycopg.connect(base_uri, autocommit=True) as conn:
        with conn.cursor() as cur:
            # Must disconnect all connections from template before cloning
            cur.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(db_name), sql.Identifier(TEMPLATE_DB_NAME)
                )
            )

    cloned_uri = base_uri.replace("/test_db", f"/{db_name}")
    return cloned_uri, db_name


def drop_database(base_uri: str, db_name: str) -> None:
    """Drop a database (used for cleanup)."""
    with psycopg.connect(base_uri, autocommit=True) as conn:
        with conn.cursor() as cur:
            # Terminate any connections to the database first
            cur.execute(
                sql.SQL("""
                    SELECT pg_terminate_backend(pg_stat_activity.pid)
                    FROM pg_stat_activity
                    WHERE pg_stat_activity.datname = %s
                    AND pid <> pg_backend_pid()
                """),
                [db_name],
            )
            cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(db_name)))


@pytest.fixture
def softmax_headers() -> dict[str, str]:
    """Authentication headers for a softmax team member."""
    return get_user_headers(get_fake_softmax_user())


@pytest.fixture
def regular_headers() -> dict[str, str]:
    """Authentication headers for a regular (non-softmax) user."""
    from metta.app_backend.auth import AuthContext  # noqa: PLC0415

    return get_user_headers(
        AuthContext(id="regular@example.com", email="regular@example.com", is_softmax_team_member=False)
    )


@pytest.fixture(autouse=True)
def fake_aws_credentials(monkeypatch: pytest.MonkeyPatch):
    """Set fake AWS credentials for boto3 (required for presigned URL generation)."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("EVAL_S3_BUCKET", "test-bucket")
    monkeypatch.setenv("POLICY_S3_BUCKET", "test-policy-bucket")
    from metta.app_backend.job_runner.config import get_dispatch_config  # noqa: PLC0415

    get_dispatch_config.cache_clear()


@pytest.fixture(autouse=True)
def mock_k8s_client(monkeypatch: pytest.MonkeyPatch):
    """Prevent any accidental k8s API calls in tests."""
    from metta.app_backend.job_runner import dispatcher  # noqa: PLC0415

    mock_client = MagicMock()
    monkeypatch.setattr(dispatcher, "get_k8s_client", lambda: mock_client)
    yield mock_client


@pytest.fixture(autouse=True)
def mock_dispatch_job(monkeypatch: pytest.MonkeyPatch):
    def stub_dispatch(job, policy_s3_keys: dict | None = None, policy_version_ids: dict | None = None):
        return f"mock-k8s-job-{job.id.hex[:8]}"

    monkeypatch.setattr("metta.app_backend.routes.job_routes.dispatch_job", stub_dispatch)


@pytest.fixture(autouse=True)
def mock_episode_runner_registry(monkeypatch: pytest.MonkeyPatch):
    """Keep /jobs/batch validation off the real GHCR registry in tests.

    `_validate_episode_runner_images` asks GHCR which `compat-v{NN}` tags exist.
    PRs that bump COMPAT_VERSION always hit a window before `compat-v{NEW}` is
    published, so without this stub the v2 dispatch tests would fail on every
    bump. Individual tests (e.g. test_job_routes.py) still override this patch
    to exercise rejection paths.
    """
    from metta.common.compat_version import get_compat_version  # noqa: PLC0415

    async def _list_compat_versions() -> list[str]:
        return [get_compat_version()]

    monkeypatch.setattr(
        "metta.app_backend.routes.job_routes.list_available_episode_runner_compat_versions",
        _list_compat_versions,
    )


@pytest.fixture(autouse=True)
def mock_assay_dispatch(monkeypatch: pytest.MonkeyPatch):
    """Prevent real k8s dispatch from assay route job creation.

    This stubs out _create_episode_jobs entirely so route-level tests don't
    need k8s. The actual job creation + dispatch logic needs a dedicated
    integration test with a real DB and mocked dispatcher (not yet written).
    """

    async def stub_create_episode_jobs(run, missions):
        return [(None, spec.mission_name) for spec in missions for _ in range(spec.num_episodes)]

    monkeypatch.setattr("metta.app_backend.routes.assay_routes._create_episode_jobs", stub_create_episode_jobs)


@pytest.fixture(autouse=True)
def mock_list_available_episode_runner_compat_versions(monkeypatch: pytest.MonkeyPatch):
    """Mock the GHCR tag listing so tests don't depend on image publication.

    _validate_episode_runner_images (job_routes) and _validate_requested_compat_version
    (tournament_routes) call list_available_episode_runner_compat_versions(), which
    fetches the live tag list from GHCR. When COMPAT_VERSION is bumped, the image
    for the new version does not exist yet (chicken-and-egg: CI can't publish it
    until the PR merges). Default the allowed list to the repo's current compat
    version so tests are hermetic. Tests that need specific versions override via
    their own patch() context manager.
    """
    from unittest.mock import AsyncMock  # noqa: PLC0415

    from metta.common.compat_version import get_compat_version  # noqa: PLC0415

    async_mock = AsyncMock(return_value=[get_compat_version()])
    monkeypatch.setattr(
        "metta.app_backend.routes.job_routes.list_available_episode_runner_compat_versions",
        async_mock,
    )
    monkeypatch.setattr(
        "metta.app_backend.routes.tournament_routes.list_available_episode_runner_compat_versions",
        async_mock,
    )


# Function-scoped fixtures using template database cloning for test isolation
@pytest.fixture
def db_context(template_db_uri: str) -> Iterator[str]:
    """Create an isolated database by cloning the template.

    This is much faster than creating a schema and running migrations,
    since PostgreSQL just copies the template's data files.
    """
    cloned_uri, db_name = clone_template_database(template_db_uri)
    yield cloned_uri
    # Cleanup: drop the cloned database
    drop_database(template_db_uri, db_name)


@pytest.fixture
def stats_repo(db_context: str) -> str:
    """Function-scoped stats repo with isolated database."""
    from metta.app_backend import database  # noqa: PLC0415

    database._engine = None
    database._read_only_engine = None
    database._session_factory = None
    database._read_only_session_factory = None
    app_config.settings.STATS_DB_URI = db_context
    app_config.settings.STATS_DB_READ_ONLY_URI = db_context

    # No need to run migrations - template already has them!
    return db_context


@pytest.fixture
def test_app(stats_repo: str) -> FastAPI:
    """Create a FastAPI app with isolated database."""
    _ = stats_repo
    return create_app()


@pytest.fixture
def test_client(test_app: FastAPI) -> TestClient:
    """Create a test client with isolated database."""
    return TestClient(test_app)


@pytest.fixture
def stats_client(test_client: TestClient) -> StatsClient:
    """Create a stats client with isolated database for testing."""
    return create_test_stats_client(test_client, user=get_fake_softmax_user())


@pytest.fixture(autouse=True)
def route_v2_job_submission_through_test_client(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Make v2.episode_requests.submit_episode_jobs hit /jobs/batch via TestClient.

    The production path constructs a real StatsClient and makes an HTTP round-trip
    to settings.STATS_SERVER_URI. Inside pytest we need to route that call back
    through the same in-process FastAPI app that TestClient is serving.
    """
    import asyncio as _asyncio  # noqa: PLC0415

    from metta.app_backend.models.job_request import JobRequestCreate, JobType  # noqa: PLC0415

    if "test_client" not in request.fixturenames:
        return

    tc: TestClient = request.getfixturevalue("test_client")

    async def _submit(job_specs: list[dict]) -> list:
        if not job_specs:
            return []
        payload = [JobRequestCreate(job_type=JobType.episode, job=spec).model_dump(mode="json") for spec in job_specs]

        def _post() -> list:
            response = tc.post(
                "/jobs/batch",
                headers=get_user_headers(get_fake_softmax_user()),
                json=payload,
            )
            response.raise_for_status()
            import uuid as _uuid  # noqa: PLC0415

            return [_uuid.UUID(item) for item in response.json()]

        return await _asyncio.to_thread(_post)

    monkeypatch.setattr("metta.app_backend.v2.episode_requests.submit_episode_jobs", _submit)
