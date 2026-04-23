"""Tests for /assay routes."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from metta.app_backend.auth import AuthContext
from metta.app_backend.queries import policy_queries
from metta.app_backend.test_support.client_adapter import get_user_headers

_MISSION: dict[str, Any] = {
    "mission_name": "harvest_solo",
    "env_config": {"game": {"map_builder": {"seed": 1}}},
    "num_episodes": 3,
    "max_steps": 500,
}

_OTHER_USER = AuthContext(id="other@example.com", email="other@example.com", is_softmax_team_member=False)


async def _create_policy_version(user_id: str = "debug_user_id") -> uuid.UUID:
    policy_id = await policy_queries.upsert_policy(
        name=f"assay-test-policy-{uuid.uuid4().hex[:6]}",
        user_id=user_id,
        attributes={},
    )
    return await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path="s3://test-bucket/fake-policy.tar.gz", git_hash=None, policy_spec={}, attributes={}
    )


@pytest.mark.asyncio
async def test_create_assay_run_201(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    response = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["policy_version_id"] == str(pv_id)
    assert body["total_jobs"] == 3


@pytest.mark.asyncio
async def test_create_assay_run_with_name_and_compat(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    response = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION], "name": "cvc_evals", "compat_version": "1.0"},
        headers=softmax_headers,
    )
    assert response.status_code == 201
    assert response.json()["name"] == "cvc_evals"
    assert response.json()["compat_version"] == "1.0"


@pytest.mark.asyncio
async def test_create_assay_run_idempotent_named(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    payload = {
        "policy_version_id": str(pv_id),
        "missions": [_MISSION],
        "name": "cvc_evals",
        "compat_version": "1.0",
    }
    r1 = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    r2 = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    assert r1.status_code == 201
    assert r2.status_code == 409


@pytest.mark.asyncio
async def test_create_assay_run_different_name_creates_new(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    pv_id = await _create_policy_version()
    r1 = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION], "name": "run_a"},
        headers=softmax_headers,
    )
    r2 = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION], "name": "run_b"},
        headers=softmax_headers,
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]


@pytest.mark.asyncio
async def test_create_assay_run_different_compat_creates_new(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    pv_id = await _create_policy_version()
    r1 = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION], "name": "cvc_evals", "compat_version": "1.0"},
        headers=softmax_headers,
    )
    r2 = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION], "name": "cvc_evals", "compat_version": "2.0"},
        headers=softmax_headers,
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]


@pytest.mark.asyncio
async def test_create_assay_run_unnamed_not_deduplicated(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    pv_id = await _create_policy_version()
    payload = {"policy_version_id": str(pv_id), "missions": [_MISSION]}
    r1 = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    r2 = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]


@pytest.mark.asyncio
async def test_create_assay_run_403_not_owner(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version(user_id="owner@example.com")
    response = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=get_user_headers(_OTHER_USER),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_create_assay_run_404_policy_version_missing(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    response = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(uuid.uuid4()), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_assay_run(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    create_resp = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    run_id = create_resp.json()["id"]
    response = test_client.get(f"/assay/runs/{run_id}", headers=softmax_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_get_assay_run_not_found(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    assert test_client.get(f"/assay/runs/{uuid.uuid4()}", headers=softmax_headers).status_code == 404


@pytest.mark.asyncio
async def test_get_assay_run_404_for_other_user(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    run_id = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    ).json()["id"]
    response = test_client.get(f"/assay/runs/{run_id}", headers=get_user_headers(_OTHER_USER))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_assay_runs(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    count_before = len(test_client.get("/assay/runs", headers=softmax_headers).json())
    test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    assert len(test_client.get("/assay/runs", headers=softmax_headers).json()) == count_before + 1


@pytest.mark.asyncio
async def test_list_assay_runs_scoped_to_caller(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version(user_id="debug_user_id")
    test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    # Other user cannot see runs created by the softmax user
    other_headers = get_user_headers(_OTHER_USER)
    assert test_client.get("/assay/runs", headers=other_headers).json() == []


@pytest.mark.asyncio
async def test_list_assay_runs_filter_by_policy_version(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    pv1_id = await _create_policy_version()
    pv2_id = await _create_policy_version()
    test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv1_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv2_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    runs = test_client.get(f"/assay/runs?policy_version_id={pv1_id}", headers=softmax_headers).json()
    assert all(r["policy_version_id"] == str(pv1_id) for r in runs)
    assert len(runs) == 1


@pytest.mark.asyncio
async def test_list_assay_runs_policy_version_scoped_to_user(
    test_client: TestClient, softmax_headers: dict[str, str]
) -> None:
    pv_id = await _create_policy_version(user_id="debug_user_id")
    test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    )
    # Other user cannot see runs even when filtering by policy_version_id
    response = test_client.get(f"/assay/runs?policy_version_id={pv_id}", headers=get_user_headers(_OTHER_USER))
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_finalize_assay_run(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    run_id = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    ).json()["id"]
    response = test_client.post(f"/assay/runs/{run_id}/finalize", headers=softmax_headers)
    assert response.status_code == 200
    assert response.json()["id"] == run_id


@pytest.mark.asyncio
async def test_finalize_assay_run_404_for_other_user(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    run_id = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    ).json()["id"]
    response = test_client.post(f"/assay/runs/{run_id}/finalize", headers=get_user_headers(_OTHER_USER))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_finalize_nonexistent_run(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    response = test_client.post(f"/assay/runs/{uuid.uuid4()}/finalize", headers=softmax_headers)
    assert response.status_code == 404


# --- Cancel ---


@pytest.mark.asyncio
async def test_cancel_assay_run(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    run_id = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    ).json()["id"]
    response = test_client.post(f"/assay/runs/{run_id}/cancel", headers=softmax_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "failed"
    assert "Cancelled by user" in body["error"]


@pytest.mark.asyncio
async def test_cancel_assay_run_409_already_failed(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    run_id = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    ).json()["id"]
    # Cancel once
    test_client.post(f"/assay/runs/{run_id}/cancel", headers=softmax_headers)
    # Cancel again — should 409
    response = test_client.post(f"/assay/runs/{run_id}/cancel", headers=softmax_headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_cancel_assay_run_404_for_other_user(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    run_id = test_client.post(
        "/assay/runs",
        json={"policy_version_id": str(pv_id), "missions": [_MISSION]},
        headers=softmax_headers,
    ).json()["id"]
    response = test_client.post(f"/assay/runs/{run_id}/cancel", headers=get_user_headers(_OTHER_USER))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_cancel_nonexistent_run(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    response = test_client.post(f"/assay/runs/{uuid.uuid4()}/cancel", headers=softmax_headers)
    assert response.status_code == 404
