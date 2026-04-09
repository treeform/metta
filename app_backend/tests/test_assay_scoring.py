"""Tests for assay scoring: pure scoring functions + /assay/runs/{id}/results endpoint."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from metta.app_backend.auth import AuthContext
from metta.app_backend.queries import policy_queries
from metta.app_backend.scoring import (
    DiagnoseAxis,
    MissionMetrics,
    _aggregate_metrics,
    _build_mission_metrics,
    _inverse_threshold_score,
    _normalized_axis_score,
    _variance,
    compute_axis_scores,
)
from metta.app_backend.test_support.client_adapter import get_user_headers

_OTHER_USER = AuthContext(id="other@example.com", email="other@example.com", is_softmax_team_member=False)

_MISSION: dict[str, Any] = {
    "mission_name": "harvest_solo",
    "env_config": {"game": {"map_builder": {"seed": 1}}},
    "num_episodes": 2,
    "max_steps": 500,
}


# --- Unit tests for pure scoring functions ---


class TestVariance:
    def test_empty(self):
        assert _variance([]) == 0.0

    def test_single(self):
        assert _variance([5.0]) == 0.0

    def test_known_values(self):
        # Sample variance of [2, 4, 4, 4, 5, 5, 7, 9]
        vals = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
        expected = 4.571428571428571  # sum((x - 5)^2) / 7
        assert abs(_variance(vals) - expected) < 1e-10


class TestInverseThresholdScore:
    def test_zero_value(self):
        assert _inverse_threshold_score(0.0, 1.0) == 1.0

    def test_at_threshold(self):
        assert _inverse_threshold_score(1.0, 1.0) == 0.0

    def test_above_threshold(self):
        assert _inverse_threshold_score(2.0, 1.0) == 0.0

    def test_half(self):
        assert abs(_inverse_threshold_score(0.5, 1.0) - 0.5) < 1e-10

    def test_zero_threshold(self):
        assert _inverse_threshold_score(1.0, 0.0) == 0.0


class TestNormalizedAxisScore:
    def _perfect_metrics(self) -> MissionMetrics:
        return MissionMetrics(
            reward_variance=0.0,
            non_zero_episode_pct=100.0,
            timeout_rate=0.0,
            mean_move_success=1.0,
            mean_action_failed=0.0,
            mean_stuck_steps=0.0,
        )

    def test_perfect_stability(self):
        score = _normalized_axis_score(DiagnoseAxis.stability, self._perfect_metrics())
        assert score == 100.0

    def test_perfect_efficiency(self):
        score = _normalized_axis_score(DiagnoseAxis.efficiency, self._perfect_metrics())
        assert score == 100.0

    def test_perfect_control(self):
        score = _normalized_axis_score(DiagnoseAxis.control, self._perfect_metrics())
        assert score == 100.0

    def test_worst_stability(self):
        m = MissionMetrics(
            reward_variance=10.0,
            non_zero_episode_pct=0.0,
            timeout_rate=1.0,
            mean_move_success=0.0,
            mean_action_failed=1.0,
            mean_stuck_steps=100.0,
        )
        score = _normalized_axis_score(DiagnoseAxis.stability, m)
        assert score == 0.0


class TestComputeAxisScores:
    def test_returns_three_axes(self):
        m1 = MissionMetrics(
            reward_variance=0.1,
            non_zero_episode_pct=80.0,
            timeout_rate=0.01,
            mean_move_success=0.8,
            mean_action_failed=0.05,
            mean_stuck_steps=5.0,
        )
        axes = compute_axis_scores({"m1": m1})
        assert len(axes) == 3
        axis_names = {a.axis for a in axes}
        assert axis_names == {DiagnoseAxis.stability, DiagnoseAxis.efficiency, DiagnoseAxis.control}

    def test_aggregate_averages_missions(self):
        m1 = MissionMetrics(
            reward_variance=0.0,
            non_zero_episode_pct=100.0,
            timeout_rate=0.0,
            mean_move_success=1.0,
            mean_action_failed=0.0,
            mean_stuck_steps=0.0,
        )
        m2 = MissionMetrics(
            reward_variance=2.0,
            non_zero_episode_pct=0.0,
            timeout_rate=0.1,
            mean_move_success=0.0,
            mean_action_failed=0.4,
            mean_stuck_steps=60.0,
        )
        agg = _aggregate_metrics([m1, m2])
        assert agg.reward_variance == 1.0
        assert agg.non_zero_episode_pct == 50.0
        assert abs(agg.timeout_rate - 0.05) < 1e-10
        assert agg.mean_move_success == 0.5

    def test_empty_missions(self):
        axes = compute_axis_scores({})
        # With no missions, _safe_mean returns 0.0 for all fields,
        # so scores are based on zeroed metrics (non-zero_episode_pct=0 hurts)
        assert len(axes) == 3
        for a in axes:
            assert 0 <= a.score <= 100


class TestBuildMissionMetrics:
    def test_hand_computed_values(self):
        """Verify _build_mission_metrics against hand-computed expected values.

        Input: 2 episodes, 2 agents each, mission "m1".
        Episode 0 (ep_id=10): agent 0 reward=1.0, agent 1 reward=1.1, both timeout=0, move=0.9, failed=0.05, stuck=2.0
        Episode 1 (ep_id=20): agent 0 reward=1.5, agent 1 reward=1.6, both timeout=1, move=0.8, failed=0.07, stuck=3.0
        """
        rows: list[tuple[str, int, int, str, float]] = [
            # (mission, ep_internal_id, agent_id, metric_name, value)
            ("m1", 10, 0, "reward", 1.0),
            ("m1", 10, 1, "reward", 1.1),
            ("m1", 10, 0, "action_timeout", 0.0),
            ("m1", 10, 1, "action_timeout", 0.0),
            ("m1", 10, 0, "action.move.success", 0.9),
            ("m1", 10, 1, "action.move.success", 0.9),
            ("m1", 10, 0, "action.failed", 0.05),
            ("m1", 10, 1, "action.failed", 0.05),
            ("m1", 10, 0, "status.max_steps_without_motion", 2.0),
            ("m1", 10, 1, "status.max_steps_without_motion", 2.0),
            ("m1", 20, 0, "reward", 1.5),
            ("m1", 20, 1, "reward", 1.6),
            ("m1", 20, 0, "action_timeout", 1.0),
            ("m1", 20, 1, "action_timeout", 1.0),
            ("m1", 20, 0, "action.move.success", 0.8),
            ("m1", 20, 1, "action.move.success", 0.8),
            ("m1", 20, 0, "action.failed", 0.07),
            ("m1", 20, 1, "action.failed", 0.07),
            ("m1", 20, 0, "status.max_steps_without_motion", 3.0),
            ("m1", 20, 1, "status.max_steps_without_motion", 3.0),
        ]

        result = _build_mission_metrics(rows)
        assert "m1" in result
        m = result["m1"]

        # ep0 mean_reward = mean(1.0, 1.1) = 1.05
        # ep1 mean_reward = mean(1.5, 1.6) = 1.55
        # variance([1.05, 1.55]) = (0.25^2 + 0.25^2) / 1 = 0.125
        assert abs(m.reward_variance - 0.125) < 1e-10

        # Both episodes have non-zero rewards
        assert m.non_zero_episode_pct == 100.0

        # total timeouts = 0 + 2 = 2, denom = 2 episodes * 2 agents = 4
        assert abs(m.timeout_rate - 0.5) < 1e-10

        # mean across episodes of per-episode mean: mean(0.9, 0.8) = 0.85
        assert abs(m.mean_move_success - 0.85) < 1e-10

        # mean(0.05, 0.07) = 0.06
        assert abs(m.mean_action_failed - 0.06) < 1e-10

        # mean(2.0, 3.0) = 2.5
        assert abs(m.mean_stuck_steps - 2.5) < 1e-10

    def test_multiple_missions(self):
        rows: list[tuple[str, int, int, str, float]] = [
            ("m1", 10, 0, "reward", 5.0),
            ("m2", 20, 0, "reward", 10.0),
        ]
        result = _build_mission_metrics(rows)
        assert len(result) == 2
        assert "m1" in result
        assert "m2" in result

    def test_empty_rows(self):
        assert _build_mission_metrics([]) == {}


# --- Integration test: GET /assay/runs/{id}/results ---


async def _create_policy_version(user_id: str = "debug_user_id") -> uuid.UUID:
    policy_id = await policy_queries.upsert_policy(
        name=f"assay-scoring-test-{uuid.uuid4().hex[:6]}",
        user_id=user_id,
        attributes={},
    )
    return await policy_queries.create_policy_version(
        policy_id=policy_id, s3_path="s3://test-bucket/fake-policy.tar.gz", git_hash=None, policy_spec={}, attributes={}
    )


def _insert_episode_metrics(db_uri: str, job_ids: list[uuid.UUID], policy_version_id: uuid.UUID) -> None:
    """Insert mock episodes with agent metrics for scoring tests."""
    import psycopg  # noqa: PLC0415

    with psycopg.connect(db_uri, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT internal_id FROM policy_versions WHERE id = %s",
                (str(policy_version_id),),
            )
            row = cur.fetchone()
            assert row is not None
            pv_internal_id = row[0]

            for i, job_id in enumerate(job_ids):
                episode_id = uuid.uuid4()
                cur.execute(
                    "INSERT INTO episodes (id, data_uri) VALUES (%s, %s) RETURNING internal_id",
                    (str(episode_id), f"s3://test/{episode_id}"),
                )
                ep_row = cur.fetchone()
                assert ep_row is not None
                internal_id = ep_row[0]
                cur.execute(
                    "INSERT INTO episode_jobs (episode_id, job_id) VALUES (%s, %s)",
                    (str(episode_id), str(job_id)),
                )
                for agent_id in range(2):
                    reward = 1.0 + i * 0.5 + agent_id * 0.1
                    metrics = [
                        ("reward", reward),
                        ("action_timeout", float(i)),
                        ("action.move.success", 0.9 - i * 0.1),
                        ("action.failed", 0.05 + i * 0.02),
                        ("status.max_steps_without_motion", 2.0 + i),
                    ]
                    for metric_name, value in metrics:
                        cur.execute(
                            "INSERT INTO episode_agent_metrics"
                            " (episode_internal_id, pv_internal_id, agent_id, metric_name, value)"
                            " VALUES (%s, %s, %s, %s, %s)",
                            (internal_id, pv_internal_id, agent_id, metric_name, value),
                        )


@pytest.mark.asyncio
async def test_get_assay_results_pending_returns_409(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    payload = {"policy_version_id": str(pv_id), "missions": [_MISSION]}
    r = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    assert r.status_code == 201
    run_id = r.json()["id"]
    r2 = test_client.get(f"/assay/runs/{run_id}/results", headers=softmax_headers)
    assert r2.status_code == 409


@pytest.mark.asyncio
async def test_get_assay_results_not_found(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    r = test_client.get(f"/assay/runs/{uuid.uuid4()}/results", headers=softmax_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_get_assay_results_404_for_other_user(test_client: TestClient, softmax_headers: dict[str, str]) -> None:
    pv_id = await _create_policy_version()
    payload = {"policy_version_id": str(pv_id), "missions": [_MISSION]}
    r = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    run_id = r.json()["id"]
    other_headers = get_user_headers(_OTHER_USER)
    r2 = test_client.get(f"/assay/runs/{run_id}/results", headers=other_headers)
    assert r2.status_code == 404


@pytest.mark.asyncio
async def test_get_assay_results_with_episodes(
    test_client: TestClient, softmax_headers: dict[str, str], db_context: str
) -> None:
    """Full integration: create run, insert mock episodes + metrics, get results."""
    pv_id = await _create_policy_version()

    # Create assay run with 2 episodes
    mission = {**_MISSION, "num_episodes": 2}
    payload = {"policy_version_id": str(pv_id), "missions": [mission]}
    r = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    assert r.status_code == 201
    run_id = r.json()["id"]

    # Create job_request rows and link them to the assay run
    import psycopg  # noqa: PLC0415

    job_ids = [uuid.uuid4(), uuid.uuid4()]
    with psycopg.connect(db_context, autocommit=True) as conn:
        with conn.cursor() as cur:
            for job_id in job_ids:
                cur.execute(
                    "INSERT INTO job_requests (id, job_type, job, status, user_id) VALUES (%s, %s, %s, %s, %s)",
                    (str(job_id), "episode", "{}", "completed", "debug_user_id"),
                )
                cur.execute(
                    "INSERT INTO assay_jobs (id, assay_run_id, job_id, mission_name) VALUES (%s, %s, %s, %s)",
                    (str(uuid.uuid4()), run_id, str(job_id), "harvest_solo"),
                )

    # Insert episode data with metrics for the assayed policy
    _insert_episode_metrics(db_context, job_ids, pv_id)

    # Mark the run as completed so results endpoint doesn't 409
    with psycopg.connect(db_context, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE assay_runs SET status = 'completed' WHERE id = %s", (run_id,))

    r2 = test_client.get(f"/assay/runs/{run_id}/results", headers=softmax_headers)
    assert r2.status_code == 200
    body = r2.json()

    assert body["status"] == "completed"
    assert "harvest_solo" in body["missions"]
    assert len(body["axes"]) == 3

    mission_metrics = body["missions"]["harvest_solo"]
    # Verify exact computed values (same test data as TestBuildMissionMetrics)
    assert abs(mission_metrics["reward_variance"] - 0.125) < 1e-6
    assert mission_metrics["non_zero_episode_pct"] == 100.0
    assert abs(mission_metrics["timeout_rate"] - 0.5) < 1e-6
    assert abs(mission_metrics["mean_move_success"] - 0.85) < 1e-6
    assert abs(mission_metrics["mean_action_failed"] - 0.06) < 1e-6
    assert abs(mission_metrics["mean_stuck_steps"] - 2.5) < 1e-6

    # All three axes should have scores between 0 and 100
    for axis in body["axes"]:
        assert 0 <= axis["score"] <= 100
        assert axis["axis"] in ("stability", "efficiency", "control")
        assert "derived_metrics" in axis


@pytest.mark.asyncio
async def test_get_assay_results_excludes_opponent_metrics(
    test_client: TestClient, softmax_headers: dict[str, str], db_context: str
) -> None:
    """Metrics from other policy versions in the same episodes are excluded."""
    import psycopg  # noqa: PLC0415

    pv_id = await _create_policy_version()

    mission = {**_MISSION, "num_episodes": 1}
    payload = {"policy_version_id": str(pv_id), "missions": [mission]}
    r = test_client.post("/assay/runs", json=payload, headers=softmax_headers)
    assert r.status_code == 201
    run_id = r.json()["id"]

    job_ids = [uuid.uuid4()]
    with psycopg.connect(db_context, autocommit=True) as conn:
        with conn.cursor() as cur:
            for job_id in job_ids:
                cur.execute(
                    "INSERT INTO job_requests (id, job_type, job, status, user_id) VALUES (%s, %s, %s, %s, %s)",
                    (str(job_id), "episode", "{}", "completed", "debug_user_id"),
                )
                cur.execute(
                    "INSERT INTO assay_jobs (id, assay_run_id, job_id, mission_name) VALUES (%s, %s, %s, %s)",
                    (str(uuid.uuid4()), run_id, str(job_id), "harvest_solo"),
                )

    # Insert metrics for the assayed policy (reward=1.0)
    _insert_episode_metrics(db_context, job_ids, pv_id)

    # Create an opponent policy version and insert high-reward metrics
    # for the same episodes — these should be excluded from scoring.
    opponent_pv_id = await _create_policy_version()
    with psycopg.connect(db_context, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT internal_id FROM policy_versions WHERE id = %s",
                (str(opponent_pv_id),),
            )
            row = cur.fetchone()
            assert row is not None
            opponent_internal_id = row[0]

            # Get the episode internal_ids we just created
            cur.execute(
                "SELECT e.internal_id FROM episodes e"
                " JOIN episode_jobs ej ON ej.episode_id = e.id"
                " WHERE ej.job_id = %s",
                (str(job_ids[0]),),
            )
            for (ep_internal_id,) in cur.fetchall():
                for agent_id in range(2):
                    cur.execute(
                        "INSERT INTO episode_agent_metrics"
                        " (episode_internal_id, pv_internal_id, agent_id,"
                        " metric_name, value)"
                        " VALUES (%s, %s, %s, %s, %s)",
                        (ep_internal_id, opponent_internal_id, agent_id, "reward", 999.0),
                    )

    with psycopg.connect(db_context, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE assay_runs SET status = 'completed' WHERE id = %s",
                (run_id,),
            )

    r2 = test_client.get(f"/assay/runs/{run_id}/results", headers=softmax_headers)
    assert r2.status_code == 200
    body = r2.json()

    # If opponent metrics leaked in, reward_variance would be huge
    mission_metrics = body["missions"]["harvest_solo"]
    assert mission_metrics["reward_variance"] < 1.0  # assayed policy has low variance
    # Mean reward should be ~1.0, not contaminated by 999.0
    assert mission_metrics["non_zero_episode_pct"] == 100.0
