import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import Pool, PoolPlayer, Season
from metta.app_backend.queries import episode_queries, policy_queries
from metta.app_backend.test_support.client_adapter import get_user_headers
from mettagrid.runner.episode_runner import MAX_POLICY_SIZE_BYTES


class _EmptyMappingsResult:
    def all(self) -> list[dict[str, object]]:
        return []


class _EmptyExecuteResult:
    def mappings(self) -> _EmptyMappingsResult:
        return _EmptyMappingsResult()


class _CaptureSession:
    def __init__(self) -> None:
        self.statements: list[Any] = []

    async def execute(self, stmt: Any) -> _EmptyExecuteResult:
        self.statements.append(stmt)
        return _EmptyExecuteResult()


@pytest.mark.asyncio
async def test_get_policy_versions_with_version_filter(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "version-filter@example.com"
    policy_id = await policy_queries.upsert_policy(name="version-filter-policy", user_id=user, attributes={})
    pv1_id = await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )
    pv2_id = await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )

    response = test_client.get(
        "/stats/policy-versions",
        params={"name_exact": "version-filter-policy", "version": 1},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 1
    assert len(body["entries"]) == 1
    assert body["entries"][0]["id"] == str(pv1_id)
    assert body["entries"][0]["version"] == 1

    response = test_client.get(
        "/stats/policy-versions",
        params={"name_exact": "version-filter-policy", "version": 2},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 1
    assert len(body["entries"]) == 1
    assert body["entries"][0]["id"] == str(pv2_id)
    assert body["entries"][0]["version"] == 2


@pytest.mark.asyncio
async def test_get_policies_with_filters(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    user = "policies-filter@example.com"
    await policy_queries.upsert_policy(name="alpha-policy", user_id=user, attributes={})
    await policy_queries.upsert_policy(name="beta-policy", user_id=user, attributes={})
    await policy_queries.upsert_policy(name="gamma-test", user_id=user, attributes={})

    # Use softmax user to bypass visibility filtering (testing query functionality, not visibility)
    response = test_client.get("/stats/policies", params={"name_exact": "alpha-policy"}, headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 1
    assert body["entries"][0]["name"] == "alpha-policy"

    response = test_client.get("/stats/policies", params={"name_fuzzy": "policy"}, headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 2
    names = {e["name"] for e in body["entries"]}
    assert names == {"alpha-policy", "beta-policy"}


@pytest.mark.asyncio
async def test_get_policies_name_fuzzy_prioritizes_exact_matches(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "policy-search-order@example.com"

    async with db_session() as session:
        exact_policy = Policy(
            name="needle",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        prefix_policy = Policy(
            name="needle-run",
            user_id=user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        newer_prefix_policy = Policy(
            name="needle-next",
            user_id=user,
            created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
        )
        session.add(exact_policy)
        session.add(prefix_policy)
        session.add(newer_prefix_policy)
        await session.flush()

    response = test_client.get(
        "/stats/policies",
        params={"name_fuzzy": "needle", "limit": 2},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [entry["name"] for entry in body["entries"]] == ["needle", "needle-next"]


@pytest.mark.asyncio
async def test_get_my_policies(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    my_user = "debug_user_id"
    other_user = "other@example.com"

    my_created_at = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    my_latest_created_at = datetime(2026, 3, 5, 18, 30, tzinfo=UTC)

    async with db_session() as session:
        my_policy = Policy(name="my-policy", user_id=my_user, created_at=my_created_at)
        other_policy = Policy(
            name="other-policy",
            user_id=other_user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        session.add(my_policy)
        session.add(other_policy)
        await session.flush()

        my_v1 = PolicyVersion(
            policy_id=my_policy.id,
            version=1,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        my_v2 = PolicyVersion(
            policy_id=my_policy.id,
            version=2,
            created_at=my_latest_created_at,
        )
        other_v1 = PolicyVersion(
            policy_id=other_policy.id,
            version=1,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        session.add(my_v1)
        session.add(my_v2)
        session.add(other_v1)
        await session.flush()

        my_policy_id = my_policy.id
        my_latest_version_id = my_v2.id

    response = test_client.get("/stats/policies", params={"mine": "true"}, headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 1
    assert len(body["entries"]) == 1
    assert body["entries"][0]["id"] == str(my_policy_id)
    assert body["entries"][0]["name"] == "my-policy"
    assert body["entries"][0]["version_count"] == 2
    assert body["entries"][0]["latest_version_id"] == str(my_latest_version_id)
    assert body["entries"][0]["latest_version"] == 2
    assert body["entries"][0]["latest_version_created_at"] == "2026-03-05T18:30:00Z"


@pytest.mark.asyncio
async def test_get_policies_can_sort_by_latest_version_created_at(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "debug_user_id"

    async with db_session() as session:
        older_policy = Policy(
            name="older-policy",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        newer_policy = Policy(
            name="newer-policy",
            user_id=user,
            created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
        )
        session.add(older_policy)
        session.add(newer_policy)
        await session.flush()

        older_latest = PolicyVersion(
            policy_id=older_policy.id,
            version=2,
            created_at=datetime(2026, 3, 6, 12, 0, tzinfo=UTC),
        )
        newer_latest = PolicyVersion(
            policy_id=newer_policy.id,
            version=1,
            created_at=datetime(2026, 3, 4, 12, 0, tzinfo=UTC),
        )
        session.add(
            PolicyVersion(
                policy_id=older_policy.id,
                version=1,
                created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            )
        )
        session.add(older_latest)
        session.add(newer_latest)
        await session.flush()

    response = test_client.get(
        "/stats/policies",
        params={"mine": "true", "sort": "latest_version_created_at"},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    names = [entry["name"] for entry in body["entries"]]
    assert names[:2] == ["older-policy", "newer-policy"]
    assert body["entries"][0]["latest_version"] == 2
    assert body["entries"][1]["latest_version"] == 1


@pytest.mark.asyncio
async def test_get_policies_sorts_versionless_policies_last_by_latest_version_created_at(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "debug_user_id"

    async with db_session() as session:
        versionless_policy = Policy(
            name="versionless-policy",
            user_id=user,
            created_at=datetime(2026, 3, 7, 12, 0, tzinfo=UTC),
        )
        versioned_policy = Policy(
            name="versioned-policy",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        session.add(versionless_policy)
        session.add(versioned_policy)
        await session.flush()

        session.add(
            PolicyVersion(
                policy_id=versioned_policy.id,
                version=1,
                created_at=datetime(2026, 3, 6, 12, 0, tzinfo=UTC),
            )
        )
        await session.flush()

    response = test_client.get(
        "/stats/policies",
        params={"mine": "true", "sort": "latest_version_created_at"},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    names = [entry["name"] for entry in body["entries"]]
    assert names[:2] == ["versioned-policy", "versionless-policy"]
    assert body["entries"][0]["latest_version"] == 1
    assert body["entries"][1]["latest_version"] is None


@pytest.mark.asyncio
async def test_get_versions_for_policy(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    user = "versions-for-policy@example.com"
    policy_id = await policy_queries.upsert_policy(name="multi-version-policy", user_id=user, attributes={})
    await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )
    await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )
    await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )

    response = test_client.get("/stats/policy-versions", params={"policy_id": str(policy_id)}, headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 3
    assert len(body["entries"]) == 3
    versions = {e["version"] for e in body["entries"]}
    assert versions == {1, 2, 3}


@pytest.mark.asyncio
async def test_get_my_policy_versions(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    my_user = "debug_user_id"
    other_user = "other@example.com"

    my_policy_id = await policy_queries.upsert_policy(name="my-policy", user_id=my_user, attributes={})
    my_pv_id = await policy_queries.create_policy_version(
        policy_id=my_policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )

    other_policy_id = await policy_queries.upsert_policy(name="other-policy", user_id=other_user, attributes={})
    await policy_queries.create_policy_version(
        policy_id=other_policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )

    response = test_client.get("/stats/policy-versions", params={"mine": "true"}, headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["entries"]) == 1
    assert body["entries"][0]["id"] == str(my_pv_id)
    assert body["entries"][0]["name"] == "my-policy"


@pytest.mark.asyncio
async def test_get_policy_versions_name_fuzzy_prioritizes_exact_matches(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "policy-version-search-order@example.com"

    async with db_session() as session:
        exact_policy = Policy(
            name="needle",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        prefix_policy = Policy(
            name="needle-run",
            user_id=user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        newer_prefix_policy = Policy(
            name="needle-next",
            user_id=user,
            created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
        )
        session.add(exact_policy)
        session.add(prefix_policy)
        session.add(newer_prefix_policy)
        await session.flush()

        session.add(
            PolicyVersion(
                policy_id=exact_policy.id,
                version=1,
                created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=prefix_policy.id,
                version=1,
                created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=newer_prefix_policy.id,
                version=1,
                created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
            )
        )
        await session.flush()

    response = test_client.get(
        "/stats/policy-versions",
        params={"name_fuzzy": "needle", "limit": 2},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [entry["name"] for entry in body["entries"]] == ["needle", "needle-next"]


@pytest.mark.asyncio
async def test_search_policy_versions_prioritizes_exact_matches(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "policy-search-endpoint@example.com"

    async with db_session() as session:
        exact_policy = Policy(
            name="needle",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        prefix_policy = Policy(
            name="needle-run",
            user_id=user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        newer_prefix_policy = Policy(
            name="needle-next",
            user_id=user,
            created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
        )
        session.add(exact_policy)
        session.add(prefix_policy)
        session.add(newer_prefix_policy)
        await session.flush()

        session.add(
            PolicyVersion(
                policy_id=exact_policy.id,
                version=1,
                created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=prefix_policy.id,
                version=1,
                created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=newer_prefix_policy.id,
                version=1,
                created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
            )
        )
        await session.flush()

    response = test_client.get(
        "/stats/policy-search",
        params={"q": "needle", "limit": 2},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [(entry["name"], entry["version"]) for entry in body["entries"]] == [
        ("needle", 1),
        ("needle-next", 1),
    ]


@pytest.mark.asyncio
async def test_search_policy_versions_mine_filters_to_authenticated_user(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    async with db_session() as session:
        own_policy = Policy(
            name="mine-only-policy",
            user_id="regular@example.com",
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        other_policy = Policy(
            name="mine-only-policy-other",
            user_id="other-user@example.com",
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        session.add(own_policy)
        session.add(other_policy)
        await session.flush()
        session.add(PolicyVersion(policy_id=own_policy.id, version=1))
        session.add(PolicyVersion(policy_id=other_policy.id, version=1))
        await session.flush()

    response = test_client.get(
        "/stats/policy-search",
        params={"q": "mine-only-policy", "mine": "true", "limit": 10},
        headers=regular_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [(entry["name"], entry["user_id"]) for entry in body["entries"]] == [
        ("mine-only-policy", "regular@example.com"),
    ]


def test_search_policy_versions_all_users_requires_softmax(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    response = test_client.get("/stats/policy-search", headers=regular_headers)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_policy_version_search_filters_to_player_or_unbound(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    owner_user_id = "regular@example.com"

    async with db_session() as session:
        selected_player = Player(owner_user_id=owner_user_id, name="selected")
        other_player = Player(owner_user_id=owner_user_id, name="other")
        session.add(selected_player)
        session.add(other_player)
        await session.flush()
        selected_player_id = PlayerId.validate(f"{PlayerId.prefix}{selected_player.id}")
        other_player_id = PlayerId.validate(f"{PlayerId.prefix}{other_player.id}")

        policy = Policy(name="player-scope-policy", user_id=owner_user_id)
        other_policy = Policy(name="player-scope-other", user_id=owner_user_id)
        session.add(policy)
        session.add(other_policy)
        await session.flush()

        selected_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            player_id=selected_player_id,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        other_player_version = PolicyVersion(
            policy_id=policy.id,
            version=2,
            player_id=other_player_id,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        unbound_version = PolicyVersion(
            policy_id=policy.id,
            version=3,
            created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
        )
        other_policy_version = PolicyVersion(
            policy_id=other_policy.id,
            version=1,
            player_id=other_player_id,
            created_at=datetime(2026, 3, 4, 12, 0, tzinfo=UTC),
        )
        session.add_all([selected_version, other_player_version, unbound_version, other_policy_version])
        await session.flush()
        policy_id = policy.id

    response = test_client.get(
        "/stats/policy-search",
        params={
            "q": "player-scope",
            "mine": "true",
            "player_id": selected_player_id,
            "include_unbound_player": "true",
            "latest_per_policy": "true",
            "limit": 10,
        },
        headers=regular_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [(entry["name"], entry["version"]) for entry in body["entries"]] == [
        ("player-scope-policy", 3),
    ]

    versions_response = test_client.get(
        "/stats/policy-versions",
        params={
            "policy_id": str(policy_id),
            "mine": "true",
            "player_id": selected_player_id,
            "include_unbound_player": "true",
            "limit": 10,
        },
        headers=regular_headers,
    )
    assert versions_response.status_code == 200
    versions_body = versions_response.json()
    assert [entry["version"] for entry in versions_body["entries"]] == [3, 1]


@pytest.mark.asyncio
async def test_search_policy_versions_parses_explicit_version_suffix(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "policy-search-explicit-version@example.com"

    async with db_session() as session:
        exact_policy = Policy(
            name="needle",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        prefix_policy = Policy(
            name="needle-run",
            user_id=user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        session.add(exact_policy)
        session.add(prefix_policy)
        await session.flush()

        session.add(
            PolicyVersion(
                policy_id=exact_policy.id,
                version=1,
                created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=exact_policy.id,
                version=2,
                created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=prefix_policy.id,
                version=2,
                created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
            )
        )
        await session.flush()

    response = test_client.get(
        "/stats/policy-search",
        params={"q": "needle:v2", "limit": 5},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [(entry["name"], entry["version"]) for entry in body["entries"]] == [
        ("needle", 2),
        ("needle-run", 2),
    ]


@pytest.mark.asyncio
async def test_search_policy_versions_empty_query_returns_latest_version_per_policy(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "policy-search-empty-query@example.com"

    async with db_session() as session:
        older_policy = Policy(
            name="older-policy",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        newer_policy = Policy(
            name="newer-policy",
            user_id=user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        session.add(older_policy)
        session.add(newer_policy)
        await session.flush()

        session.add(
            PolicyVersion(
                policy_id=older_policy.id,
                version=1,
                created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=older_policy.id,
                version=2,
                created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=newer_policy.id,
                version=1,
                created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
            )
        )
        await session.flush()

    response = test_client.get(
        "/stats/policy-search",
        params={"limit": 5, "latest_per_policy": "true"},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [(entry["name"], entry["version"]) for entry in body["entries"]] == [
        ("older-policy", 2),
        ("newer-policy", 1),
    ]


@pytest.mark.asyncio
async def test_search_policy_versions_latest_per_policy_query_param(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "policy-search-latest-per-policy@example.com"

    async with db_session() as session:
        alpha_policy = Policy(
            name="demo-policy",
            user_id=user,
            created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        )
        beta_policy = Policy(
            name="demo-policy-next",
            user_id=user,
            created_at=datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
        )
        session.add(alpha_policy)
        session.add(beta_policy)
        await session.flush()

        session.add(
            PolicyVersion(
                policy_id=alpha_policy.id,
                version=1,
                created_at=datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=alpha_policy.id,
                version=2,
                created_at=datetime(2026, 3, 3, 12, 0, tzinfo=UTC),
            )
        )
        session.add(
            PolicyVersion(
                policy_id=beta_policy.id,
                version=1,
                created_at=datetime(2026, 3, 4, 12, 0, tzinfo=UTC),
            )
        )
        await session.flush()

    response = test_client.get(
        "/stats/policy-search",
        params={"q": "demo-policy", "latest_per_policy": "true", "limit": 10},
        headers=softmax_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert [(entry["name"], entry["version"]) for entry in body["entries"]] == [
        ("demo-policy", 2),
        ("demo-policy-next", 1),
    ]


@pytest.mark.asyncio
async def test_query_episodes_by_id_includes_avg_rewards_and_replay(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    user = "episodes@example.com"
    policy_id = await policy_queries.upsert_policy(name="episodes-policy", user_id=user, attributes={})
    pv_id = await policy_queries.create_policy_version(
        policy_id=policy_id,
        s3_path=None,
        git_hash=None,
        policy_spec={},
        attributes={},
    )

    episode_id = uuid.uuid4()
    await episode_queries.record_episode(
        id=episode_id,
        data_uri=f"s3://episodes/{uuid.uuid4()}",
        replay_url="https://example.com/replays/episode-test",
        attributes={"note": "avg reward should be computed"},
        eval_task_id=None,
        thumbnail_url=None,
        tags=[("sim_name", "arena-basic")],
        policy_versions=[(pv_id, 2)],
        policy_metrics=[(pv_id, "reward", 10.0)],
    )

    response = test_client.post(
        "/stats/episodes/query",
        json={"episode_ids": [str(episode_id)], "limit": 1},
        headers=softmax_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert "episodes" in body
    episodes = body["episodes"]
    assert len(episodes) == 1
    episode = episodes[0]
    assert episode["id"] == str(episode_id)
    assert episode["replay_url"] == "https://example.com/replays/episode-test"
    assert episode["avg_rewards"][str(pv_id)] == pytest.approx(5.0)


@pytest.mark.asyncio
async def test_get_episodes_limits_scope_before_aggregating(monkeypatch: pytest.MonkeyPatch) -> None:
    session = _CaptureSession()
    monkeypatch.setattr(episode_queries, "get_db", lambda: session)

    await episode_queries.get_episodes.__wrapped__(primary_policy_version_ids=[uuid.uuid4()], limit=25)

    assert len(session.statements) == 1
    compiled = str(session.statements[0].compile(dialect=postgresql.dialect()))
    normalized_sql = " ".join(compiled.split())
    assert "WITH episode_scope AS (SELECT episodes.id AS id, episodes.internal_id AS internal_id" in normalized_sql
    assert "ORDER BY episodes.created_at DESC LIMIT" in normalized_sql
    assert "FROM episode_scope LEFT OUTER JOIN episode_tags_agg" in normalized_sql
    assert "episode_tags.episode_id IN (SELECT episode_scope.id FROM episode_scope)" in normalized_sql
    assert "JOIN episode_policies ON episode_policies.episode_id = episode_scope.id" in normalized_sql


# --- Authorization Tests ---
# These tests verify the auth model:
# - Internal routes (policy creation, version creation, tags, bulk upload) require SoftmaxUser
# - Public routes (cogames CLI submit, read endpoints) use ExternalUser or are public


@pytest.mark.asyncio
async def test_update_policy_version_tags_requires_softmax(
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    """Test that only softmax team members can update policy tags (internal route)."""
    owner_user = "owner@example.com"

    # Create a policy
    policy_id = await policy_queries.upsert_policy(name="owner-policy-tags", user_id=owner_user, attributes={})
    pv_id = await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )

    # Non-softmax user should get 403
    response = test_client.put(
        f"/stats/policy-versions/{pv_id}/tags",
        json={"env": "prod"},
        headers=regular_headers,
    )
    assert response.status_code == 403

    # Softmax user can update tags on any policy (even not their own)
    response = test_client.put(
        f"/stats/policy-versions/{pv_id}/tags",
        json={"env": "prod"},
        headers=softmax_headers,
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_create_policy_version_requires_softmax(
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    """Test that only softmax team members can create versions via internal route."""
    owner_user = "owner@example.com"

    # Create a policy
    policy_id = await policy_queries.upsert_policy(name="owner-policy-versions", user_id=owner_user, attributes={})

    # Non-softmax user should get 403
    response = test_client.post(
        f"/stats/policies/{policy_id}/versions",
        json={"policy_spec": {}, "attributes": {}},
        headers=regular_headers,
    )
    assert response.status_code == 403

    # Softmax user can create versions on any policy (even not their own)
    response = test_client.post(
        f"/stats/policies/{policy_id}/versions",
        json={"policy_spec": {}, "attributes": {}},
        headers=softmax_headers,
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_create_policy_version_rejects_foreign_s3_bucket(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    policy_id = await policy_queries.upsert_policy(
        name="foreign-bucket-policy",
        user_id="owner@example.com",
        attributes={},
    )

    response = test_client.post(
        f"/stats/policies/{policy_id}/versions",
        json={
            "policy_spec": {},
            "attributes": {},
            "s3_path": "s3://other-policy-bucket/cogames/submissions/policy.zip",
        },
        headers=softmax_headers,
    )

    assert response.status_code == 400
    assert "must use bucket test-policy-bucket" in response.json()["detail"]


@pytest.mark.asyncio
async def test_upsert_policy_requires_softmax(
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    """Test that only softmax team members can use the internal policy creation route."""
    # Non-softmax user should get 403
    response = test_client.post(
        "/stats/policies",
        json={"name": "regular-user-policy", "is_system_policy": False},
        headers=regular_headers,
    )
    assert response.status_code == 403

    # Softmax team member can create policies
    response = test_client.post(
        "/stats/policies",
        json={"name": "softmax-policy", "is_system_policy": False},
        headers=softmax_headers,
    )
    assert response.status_code == 200

    # Softmax team member can create system policies
    response = test_client.post(
        "/stats/policies",
        json={"name": "system-policy", "is_system_policy": True},
        headers=softmax_headers,
    )
    assert response.status_code == 200

    for name, error in (
        ("bad:name", "must not contain ':'"),
        ("a" * 65, "must be at most 64 characters"),
    ):
        response = test_client.post(
            "/stats/policies",
            json={"name": name, "is_system_policy": False},
            headers=softmax_headers,
        )
        assert response.status_code == 422
        assert error in response.text


@pytest.mark.asyncio
async def test_get_policy_version_detail_internal_fields(
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    """Test that internal fields are only populated for softmax users."""
    user = "owner@example.com"
    policy_id = await policy_queries.upsert_policy(name="detail-policy", user_id=user, attributes={})
    pv_id = await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path="s3://bucket/path", git_hash="abc123", policy_spec={"key": "value"}, attributes={}
    )

    # Non-softmax user gets 200 but internal fields are null
    # Must be owned by the regular user so visibility filter passes
    regular_policy_id = await policy_queries.upsert_policy(
        name="regular-detail-policy", user_id="regular@example.com", attributes={}
    )
    regular_pv_id = await policy_queries.create_policy_version(
        policy_id=regular_policy_id,
        s3_path="s3://bucket/regular",
        git_hash="def456",
        policy_spec={"key": "val"},
        attributes={},
    )
    response = test_client.get(f"/stats/policy-versions/{regular_pv_id}", headers=regular_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["s3_path"] is None
    assert body["attributes"] == {}
    assert "git_hash" not in body
    assert "policy_spec" not in body

    # Softmax user sees internal fields
    response = test_client.get(f"/stats/policy-versions/{pv_id}", headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["s3_path"] == "s3://bucket/path"
    assert body["attributes"] == {}


@pytest.mark.asyncio
async def test_get_policy_version_detail_is_public(test_client: TestClient) -> None:
    """Test that policy version detail is accessible without auth for policies in public seasons."""
    user = "owner@example.com"
    policy_id = await policy_queries.upsert_policy(name="public-read-policy", user_id=user, attributes={})
    pv_id = await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path=None, git_hash=None, policy_spec={}, attributes={}
    )

    async with db_session() as session:
        season = Season(name="beta-cvc", canonical=True, public=True)
        session.add(season)
        await session.flush()
        pool = Pool(season_id=season.id, name="public-pool")
        session.add(pool)
        await session.flush()
        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv_id)
        session.add(pool_player)
        await session.flush()

    # Request without auth headers should succeed for policies in public seasons
    response = test_client.get(f"/stats/policy-versions/{pv_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(pv_id)
    assert body["name"] == "public-read-policy"


@pytest.mark.asyncio
async def test_cogames_submit_routes_allow_regular_users(
    test_client: TestClient,
    regular_headers: dict[str, str],
) -> None:
    """Test that cogames submit routes are accessible to regular authenticated users."""
    # Regular users can get presigned URLs for policy submission
    response = test_client.post(
        "/stats/policies/submit/presigned-url",
        headers=regular_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert "upload_url" in body
    assert "upload_id" in body


@pytest.mark.asyncio
async def test_bulk_upload_requires_softmax(
    test_client: TestClient,
    regular_headers: dict[str, str],
    softmax_headers: dict[str, str],
) -> None:
    """Test that bulk episode upload requires softmax team membership."""
    # Non-softmax user should get 403
    response = test_client.post(
        "/stats/episodes/bulk_upload/presigned-url",
        headers=regular_headers,
    )
    assert response.status_code == 403

    # Softmax user can access
    response = test_client.post(
        "/stats/episodes/bulk_upload/presigned-url",
        headers=softmax_headers,
    )
    assert response.status_code == 200


# --- Visibility Filtering Tests ---
# These tests verify that policies/policy versions are filtered based on:
# - Ownership (users can see their own policies)
# - Tournament season (policies submitted to non-hidden seasons are visible)
# - Softmax team membership (softmax users see everything)


async def _create_policy_with_season(
    session: AsyncSession,
    policy_name: str,
    user_id: str,
    season_name: str | None,
    *,
    season_public: bool = False,
) -> tuple[uuid.UUID, uuid.UUID]:
    policy = Policy(name=policy_name, user_id=user_id)
    session.add(policy)
    await session.flush()

    pv = PolicyVersion(policy_id=policy.id, version=1)
    session.add(pv)
    await session.flush()

    if season_name is not None:
        season = (await session.execute(select(Season).filter_by(name=season_name))).scalar_one_or_none()
        if not season:
            season = Season(name=season_name, canonical=True, public=season_public)
            session.add(season)
            await session.flush()

        pool = Pool(season_id=season.id, name=f"{season_name}-pool")
        session.add(pool)
        await session.flush()

        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv.id)
        session.add(pool_player)
        await session.flush()

    return policy.id, pv.id


@pytest.mark.asyncio
async def test_visibility_policies_not_in_season_hidden_from_anonymous(test_client: TestClient) -> None:
    """Test that policies not submitted to any season are hidden from anonymous users."""
    async with db_session() as session:
        # Create a policy NOT submitted to any season
        policy_id, pv_id = await _create_policy_with_season(
            session, "unsubmitted-policy", "some-user@example.com", None
        )

    # Anonymous request should not see this policy
    response = test_client.get("/stats/policies")
    assert response.status_code == 200
    body = response.json()
    policy_ids = {e["id"] for e in body["entries"]}
    assert str(policy_id) not in policy_ids

    # Anonymous request should not see this policy version
    response = test_client.get("/stats/policy-versions")
    assert response.status_code == 200
    body = response.json()
    pv_ids = {e["id"] for e in body["entries"]}
    assert str(pv_id) not in pv_ids

    # Anonymous request should get 404 for this specific policy version
    response = test_client.get(f"/stats/policy-versions/{pv_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_visibility_policies_in_private_season_hidden_from_anonymous(test_client: TestClient) -> None:
    """Test that policies in non-public seasons are hidden from anonymous users."""
    async with db_session() as session:
        policy_id, pv_id = await _create_policy_with_season(
            session, "hidden-season-policy", "some-user@example.com", "test-season", season_public=False
        )

    # Anonymous request should not see this policy
    response = test_client.get("/stats/policies")
    assert response.status_code == 200
    body = response.json()
    policy_ids = {e["id"] for e in body["entries"]}
    assert str(policy_id) not in policy_ids

    # Anonymous request should get 404 for this specific policy version
    response = test_client.get(f"/stats/policy-versions/{pv_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_visibility_policies_in_public_season_visible_to_anonymous(test_client: TestClient) -> None:
    """Test that policies in public seasons are visible to anonymous users."""
    async with db_session() as session:
        policy_id, pv_id = await _create_policy_with_season(
            session, "public-season-policy", "some-user@example.com", "beta-cvc", season_public=True
        )

    # Anonymous request should see this policy
    response = test_client.get("/stats/policies")
    assert response.status_code == 200
    body = response.json()
    policy_ids = {e["id"] for e in body["entries"]}
    assert str(policy_id) in policy_ids

    # Anonymous request should see this policy version
    response = test_client.get("/stats/policy-versions")
    assert response.status_code == 200
    body = response.json()
    pv_ids = {e["id"] for e in body["entries"]}
    assert str(pv_id) in pv_ids

    # Anonymous request should be able to get this specific policy version
    response = test_client.get(f"/stats/policy-versions/{pv_id}")
    assert response.status_code == 200
    assert response.json()["id"] == str(pv_id)


@pytest.mark.asyncio
async def test_visibility_owner_sees_own_policies_regardless_of_season(test_client: TestClient) -> None:
    """Test that policy owners can see their own policies regardless of tournament status."""
    owner_id = "owner@example.com"

    async with db_session() as session:
        # Create a policy NOT submitted to any season
        policy_id, pv_id = await _create_policy_with_season(session, "owner-unsubmitted-policy", owner_id, None)

    # Owner should see their own policy
    owner_headers = get_user_headers(AuthContext(id=owner_id, email=owner_id, is_softmax_team_member=False))
    response = test_client.get("/stats/policies", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    policy_ids = {e["id"] for e in body["entries"]}
    assert str(policy_id) in policy_ids

    # Owner should see their own policy version
    response = test_client.get("/stats/policy-versions", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    pv_ids = {e["id"] for e in body["entries"]}
    assert str(pv_id) in pv_ids

    # Owner should be able to get this specific policy version
    response = test_client.get(f"/stats/policy-versions/{pv_id}", headers=owner_headers)
    assert response.status_code == 200
    assert response.json()["id"] == str(pv_id)


@pytest.mark.asyncio
async def test_visibility_softmax_sees_all_policies(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    """Test that softmax team members can see all policies regardless of ownership or season."""
    async with db_session() as session:
        # Create a policy NOT submitted to any season, owned by someone else
        policy_id, pv_id = await _create_policy_with_season(
            session, "softmax-visibility-policy", "random-user@example.com", None
        )

    # Softmax user should see the policy
    response = test_client.get("/stats/policies", headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    policy_ids = {e["id"] for e in body["entries"]}
    assert str(policy_id) in policy_ids

    # Softmax user should see the policy version
    response = test_client.get("/stats/policy-versions", headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    pv_ids = {e["id"] for e in body["entries"]}
    assert str(pv_id) in pv_ids

    # Softmax user should be able to get this specific policy version
    response = test_client.get(f"/stats/policy-versions/{pv_id}", headers=softmax_headers)
    assert response.status_code == 200
    assert response.json()["id"] == str(pv_id)


@pytest.mark.asyncio
async def test_visibility_versions_for_policy_filtered(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    """Test that get_versions_for_policy respects visibility filtering."""

    async with db_session() as session:
        # Create a policy with two versions:
        # - Version 1: submitted to public season (visible)
        # - Version 2: not submitted (hidden from anonymous)
        policy = Policy(name="multi-version-visibility-policy", user_id="some-user@example.com")
        session.add(policy)
        await session.flush()

        pv1 = PolicyVersion(policy_id=policy.id, version=1)
        pv2 = PolicyVersion(policy_id=policy.id, version=2)
        session.add(pv1)
        session.add(pv2)
        await session.flush()

        season = Season(name="beta-cvc-versions-test", canonical=True, public=True)
        session.add(season)
        await session.flush()

        pool = Pool(season_id=season.id, name="versions-test-pool")
        session.add(pool)
        await session.flush()

        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=pv1.id)
        session.add(pool_player)
        await session.flush()

        policy_id = policy.id
        pv1_id = pv1.id
        pv2_id = pv2.id

    # Anonymous request should only see version 1
    response = test_client.get("/stats/policy-versions", params={"policy_id": str(policy_id)})
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 1
    assert len(body["entries"]) == 1
    assert body["entries"][0]["id"] == str(pv1_id)

    # Softmax user should see both versions
    response = test_client.get("/stats/policy-versions", params={"policy_id": str(policy_id)}, headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_count"] == 2
    pv_ids = {e["id"] for e in body["entries"]}
    assert pv_ids == {str(pv1_id), str(pv2_id)}


# --- Policy Size Enforcement Tests ---


@pytest.mark.asyncio
async def test_complete_upload_rejects_oversized_policy(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    """Completion endpoint returns 413 and deletes the S3 object when actual size exceeds limit."""
    oversized = MAX_POLICY_SIZE_BYTES + 1024

    mock_s3 = AsyncMock()
    mock_s3.head_object.return_value = {"ContentLength": oversized}
    mock_s3.delete_object.return_value = {}

    mock_session = MagicMock()
    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_s3
    mock_session.client.return_value = mock_client_cm

    with patch("aioboto3.Session", return_value=mock_session):
        response = test_client.post(
            "/stats/policies/submit/complete",
            json={"upload_id": str(uuid.uuid4()), "name": "test-policy"},
            headers=regular_headers,
        )

    assert response.status_code == 413
    assert "Policy too large" in response.json()["detail"]
    mock_s3.delete_object.assert_called_once()


@pytest.mark.asyncio
async def test_complete_upload_persists_user_actor_provenance(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    mock_s3 = AsyncMock()
    mock_s3.head_object.return_value = {"ContentLength": 1024}

    mock_session = MagicMock()
    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_s3
    mock_session.client.return_value = mock_client_cm

    with patch("aioboto3.Session", return_value=mock_session):
        response = test_client.post(
            "/stats/policies/submit/complete",
            json={"upload_id": str(uuid.uuid4()), "name": "user-actor-policy"},
            headers=regular_headers,
        )

    assert response.status_code == 200
    body = response.json()

    async with db_session(read_only=True) as session:
        policy_version = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.id == uuid.UUID(body["id"])))
        ).scalar_one()
    assert policy_version.player_id is None


@pytest.mark.asyncio
async def test_complete_upload_announces_first_policy_submission(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    mock_s3 = AsyncMock()
    mock_s3.head_object.return_value = {"ContentLength": 1024}

    mock_session = MagicMock()
    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_s3
    mock_session.client.return_value = mock_client_cm

    mock_commissioner = AsyncMock()
    mock_commissioner.submit.return_value = ["entry-pool"]
    season = Season(name="beta-cvc", canonical=True, public=True)

    with (
        patch("aioboto3.Session", return_value=mock_session),
        patch(
            "metta.app_backend.tournament.season_resolver.resolve_season",
            AsyncMock(return_value=season),
        ),
        patch(
            "metta.app_backend.tournament.commissioners.factory.build_commissioner",
            AsyncMock(return_value=mock_commissioner),
        ),
        patch(
            "metta.app_backend.routes.stats_routes.announce_first_policy_submission",
            new=AsyncMock(),
        ) as mock_announce,
    ):
        response = test_client.post(
            "/stats/policies/submit/complete",
            json={"upload_id": str(uuid.uuid4()), "name": "first-upload-policy", "season": "beta-cvc"},
            headers=regular_headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "first-upload-policy"
    assert body["version"] == 1
    assert body["pools"] == ["entry-pool"]
    mock_commissioner.submit.assert_awaited_once()
    submit_call = mock_commissioner.submit.await_args
    assert submit_call is not None
    assert submit_call.args == (uuid.UUID(body["id"]),)
    assert submit_call.kwargs == {}
    mock_announce.assert_awaited_once()
    await_args = mock_announce.await_args
    assert await_args is not None
    assert await_args.kwargs == {
        "user_id": "regular@example.com",
        "fallback_email": "regular@example.com",
        "policy_name": "first-upload-policy",
        "policy_version": 1,
        "policy_version_id": uuid.UUID(body["id"]),
        "season_name": "beta-cvc",
    }


@pytest.mark.asyncio
async def test_complete_upload_deletes_secrets_when_policy_creation_fails(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    """Secrets created for a submission are deleted if policy creation fails."""
    upload_id = uuid.uuid4()

    # S3 object exists and is within size limit
    mock_s3 = AsyncMock()
    mock_s3.head_object.return_value = {"ContentLength": MAX_POLICY_SIZE_BYTES}
    mock_session = MagicMock()
    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_s3
    mock_session.client.return_value = mock_client_cm

    with (
        patch("aioboto3.Session", return_value=mock_session),
        patch(
            "metta.app_backend.routes.stats_routes.policy_queries.upsert_policy",
            new=AsyncMock(side_effect=RuntimeError("db failure")),
        ),
        patch("boto3.client") as mock_boto_client,
    ):
        mock_secrets_client = MagicMock()
        mock_boto_client.return_value = mock_secrets_client

        response = test_client.post(
            "/stats/policies/submit/complete",
            json={
                "upload_id": str(upload_id),
                "name": "test-policy",
                "policy_secret_env": {"FOO": "bar"},
            },
            headers=regular_headers,
        )

    # Generic failure propagates as 500
    assert response.status_code == 500

    # One secretsmanager client is used for both create and delete
    mock_boto_client.assert_called_with("secretsmanager")
    assert mock_secrets_client.create_secret.call_count == 1
    assert mock_secrets_client.delete_secret.call_count == 1
