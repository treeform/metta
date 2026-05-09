"""Tests for commissioner scheduling, graduation, and round-completion hooks."""

import asyncio
from collections import Counter
from datetime import UTC, datetime
from math import ceil
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from freezegun import freeze_time
from sqlmodel import select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2.commissioners import (
    Commissioner,
    DivisionChange,
    DivisionDescriptionContext,
    DivisionSnapshot,
    LeagueSnapshot,
    MembershipSnapshot,
    NoOpRoundCompletedMixin,
    OnRoundCompletedContext,
    OnRoundCompletedResult,
    PercentileGraduationMixin,
    RandomSchedulingMixin,
    RoundResultSnapshot,
    RoundSnapshot,
    ScheduleContext,
    TopKWinnerSchedulingMixin,
    V2RoundConfig,
    WinStreakGraduationMixin,
    _assignment_offset,
    _build_assignments,
    register_commissioner,
)
from metta.app_backend.v2.models import (
    Division,
    League,
)
from metta.app_backend.v2.pipeline import run_round_runner_once, run_submission_processor_once
from metta.common.compat_version import get_compat_version


@pytest_asyncio.fixture
async def seeded_v2_dependencies(stats_repo: str) -> dict[str, str]:
    async with db_session() as session:
        player = Player(owner_user_id="debug_user_id", name=f"v2-player-{uuid4().hex[:8]}", is_default=True)
        session.add(player)
        await session.flush()
        player_public_id = PlayerId.validate(f"{PlayerId.prefix}{player.id}")

        env_config = MettagridEnvConfig(
            config_hash=f"hash-{uuid4().hex}",
            config={"game": {"num_agents": 8, "map_builder": {"seed": 0}}},
            name=f"v2-env-{uuid4().hex[:8]}",
            compat_version=get_compat_version(),
            num_agents=8,
        )
        session.add(env_config)
        await session.flush()

        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id="debug_user_id")
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            s3_path=f"s3://test-policy-bucket/{uuid4().hex}.tar",
            player_id=player_public_id,
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": str(player_public_id),
            "env_config_id": str(env_config.id),
            "policy_version_id": str(policy_version.id),
        }


def _create_league_with_divisions(
    test_client: TestClient,
    headers: dict[str, str],
    env_config_id: str,
    *,
    commissioner_key: str = "auto",
    commissioner_config: dict | None = None,
    division_names: list[tuple[str, int]] | None = None,
) -> dict[str, str]:
    if division_names is None:
        division_names = [("Bronze", 1), ("Silver", 2)]

    game = test_client.post("/v2/games", headers=headers, json={"name": f"Game-{uuid4().hex[:6]}"})
    assert game.status_code == 200, game.text
    game_id = game.json()["id"]

    mod = test_client.post("/v2/mods", headers=headers, json={"game_id": game_id, "name": "Rules"})
    assert mod.status_code == 200, mod.text
    mod_id = mod.json()["id"]

    test_client.post("/v2/mod-env-configs", headers=headers, json={"mod_id": mod_id, "env_config_id": env_config_id})

    league_json: dict = {
        "game_id": game_id,
        "mod_id": mod_id,
        "name": f"League-{uuid4().hex[:6]}",
        "commissioner_key": commissioner_key,
    }
    if commissioner_config is not None:
        league_json["commissioner_config"] = commissioner_config
    league = test_client.post("/v2/leagues", headers=headers, json=league_json)
    assert league.status_code == 200, league.text
    league_id = league.json()["id"]

    division_ids = {}
    for name, level in division_names:
        div = test_client.post(
            "/v2/divisions",
            headers=headers,
            json={"league_id": league_id, "name": name, "level": level},
        )
        assert div.status_code == 200, div.text
        division_ids[name] = div.json()["id"]

    return {"game_id": game_id, "mod_id": mod_id, "league_id": league_id, **division_ids}


async def _create_policy_version(owner_user_id: str) -> dict[str, str]:
    async with db_session() as session:
        player = Player(owner_user_id=owner_user_id, name=f"v2-player-{uuid4().hex[:8]}")
        session.add(player)
        await session.flush()
        player_public_id = PlayerId.validate(f"{PlayerId.prefix}{player.id}")

        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id=owner_user_id)
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            s3_path=f"s3://test-policy-bucket/{uuid4().hex}.tar",
            player_id=player_public_id,
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": str(player_public_id),
            "policy_version_id": str(policy_version.id),
        }


# ---------------------------------------------------------------------------
# Submission placement tests
# ---------------------------------------------------------------------------


def test_reject_submissions_config(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_config={"reject_submissions": True},
    )

    submission = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert submission.status_code == 200, submission.text
    assert submission.json()["status"] == "rejected"
    assert submission.json()["notes"] == "league is configured to reject submissions"

    processed = asyncio.run(run_submission_processor_once())
    assert processed == 0

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    assert len(memberships.json()) == 0


def test_default_division_name_config(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_config={"default_division_name": "Silver"},
    )

    submission = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert submission.status_code == 200, submission.text

    asyncio.run(run_submission_processor_once())

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    rows = memberships.json()
    assert len(rows) == 1
    assert rows[0]["division"]["id"] == graph["Silver"]


def test_default_division_falls_back_to_lowest_level(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_config={"default_division_name": "nonexistent"},
    )

    submission = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert submission.status_code == 200, submission.text

    asyncio.run(run_submission_processor_once())

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    rows = memberships.json()
    assert len(rows) == 1
    assert rows[0]["division"]["id"] == graph["Bronze"]


# ---------------------------------------------------------------------------
# entrant_policy_version_ids filtering
# ---------------------------------------------------------------------------


def test_entrant_policy_version_ids_filters_pool_entries(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_key="manual",
        division_names=[("Alpha", 1)],
    )

    pv1 = seeded_v2_dependencies["policy_version_id"]
    pv2 = asyncio.run(_create_policy_version("user2"))["policy_version_id"]
    pv3 = asyncio.run(_create_policy_version("user3"))["policy_version_id"]

    for pv in [pv1, pv2, pv3]:
        resp = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["Alpha"],
                "policy_version_id": pv,
                "is_champion": True,
            },
        )
        assert resp.status_code == 200, resp.text

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["Alpha"],
            "execution_backend": "mock",
            "round_config": {
                "mod_id": graph["mod_id"],
                "seed": 42,
                "entrant_policy_version_ids": [pv1, pv2],
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail.status_code == 200
    round_detail = detail.json()
    assert round_detail["status"] == "completed"
    result_pvids = {r["policy_version"]["id"] for r in round_detail["results"]}
    assert pv1 in result_pvids
    assert pv2 in result_pvids
    assert pv3 not in result_pvids


# ---------------------------------------------------------------------------
# Auto round scheduling
# ---------------------------------------------------------------------------


def test_auto_scheduler_waits_for_enough_champions_then_runs_top_eight_final(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("metta.app_backend.v2.commissioners.settings.LOCAL_DEV", True)
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_key="auto",
        division_names=[("Practice", 1)],
    )
    graph_mod_id = graph["mod_id"]

    async def set_scheduler_config() -> None:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            league.commissioner_config = {
                "default_mod_id": graph_mod_id,
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 8,
                "stages": [
                    {"label": "Play-ins", "num_episodes": 1, "min_episodes_per_entrant": 3, "top_k": 8},
                    {"label": "Final", "num_episodes": 5},
                ],
            }

    asyncio.run(set_scheduler_config())

    policy_version_ids = [seeded_v2_dependencies["policy_version_id"]]
    for owner_index in range(8):
        policy_version_ids.append(asyncio.run(_create_policy_version(f"user-{owner_index}"))["policy_version_id"])

    for policy_version_id in policy_version_ids[:7]:
        membership = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["Practice"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership.status_code == 200, membership.text

    asyncio.run(run_round_runner_once())
    rounds = test_client.get(f"/v2/rounds?division_id={graph['Practice']}", headers=softmax_headers)
    assert rounds.status_code == 200, rounds.text
    assert rounds.json()["entries"] == []
    assert rounds.json()["total_count"] == 0

    for policy_version_id in policy_version_ids[7:]:
        membership = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["Practice"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership.status_code == 200, membership.text

    asyncio.run(run_round_runner_once())

    rounds = test_client.get(f"/v2/rounds?division_id={graph['Practice']}", headers=softmax_headers)
    assert rounds.status_code == 200, rounds.text
    round_entries = rounds.json()["entries"]
    assert len(round_entries) == 1

    detail = test_client.get(f"/v2/rounds/{round_entries[0]['id']}", headers=softmax_headers)
    assert detail.status_code == 200, detail.text
    round_detail = detail.json()
    assert round_detail["status"] == "completed"
    assert len(round_detail["pools"]) == 2
    assert len(round_detail["results"]) == 8
    assert round_detail["pools"][0]["config"]["top_k"] == 8
    assert round_detail["pools"][0]["config"]["min_episodes_per_entrant"] == 3
    assert round_detail["pools"][1]["config"]["num_episodes"] == 5

    play_in_pool = test_client.get(f"/v2/pools/{round_detail['pools'][0]['id']}", headers=softmax_headers)
    assert play_in_pool.status_code == 200, play_in_pool.text
    assert len(play_in_pool.json()["entries"]) == 9
    assert sum(bool(entry["metadata"]["eliminated"]) for entry in play_in_pool.json()["entries"]) == 1

    play_in_episode_requests = test_client.get(
        f"/v2/episode-requests?pool_id={round_detail['pools'][0]['id']}",
        headers=softmax_headers,
    )
    assert play_in_episode_requests.status_code == 200, play_in_episode_requests.text
    play_in_requests = play_in_episode_requests.json()
    assert len(play_in_requests) == ceil(
        len(policy_version_ids)
        * round_detail["pools"][0]["config"]["min_episodes_per_entrant"]
        / len(play_in_requests[0]["assignments"])
    )
    appearances = Counter(pvid for request in play_in_requests for pvid in request["policy_version_ids"])
    assert set(appearances) == set(policy_version_ids)
    assert min(appearances.values()) >= 3
    assert max(appearances.values()) - min(appearances.values()) <= 1
    for request in play_in_requests:
        active_positions = set(request["assignments"])
        assert len(request["participants"]) == len(active_positions)
        assert {participant["position"] for participant in request["participants"]} == active_positions

    final_pool = test_client.get(f"/v2/pools/{round_detail['pools'][1]['id']}", headers=softmax_headers)
    assert final_pool.status_code == 200, final_pool.text
    assert len(final_pool.json()["entries"]) == 8

    final_episode_requests = test_client.get(
        f"/v2/episode-requests?pool_id={round_detail['pools'][1]['id']}",
        headers=softmax_headers,
    )
    assert final_episode_requests.status_code == 200, final_episode_requests.text
    assert len(final_episode_requests.json()) == 5
    assert {len(request["assignments"]) for request in final_episode_requests.json()} == {8}


# ---------------------------------------------------------------------------
# Pure unit tests for commissioner mixins (no DB needed)
# ---------------------------------------------------------------------------

_FAKE_MOD_ID = f"mod_{uuid4()}"


def test_assignment_offset_rotates_equal_size_pools_across_agent_slots() -> None:
    assignments = [
        _build_assignments(
            num_entries=8,
            num_agents=8,
            offset=_assignment_offset(job_index=job_index, num_entries=8, num_agents=8),
        )
        for job_index in range(3)
    ]

    assert assignments == [
        [0, 1, 2, 3, 4, 5, 6, 7],
        [1, 2, 3, 4, 5, 6, 7, 0],
        [2, 3, 4, 5, 6, 7, 0, 1],
    ]


def test_assignment_offset_keeps_wide_pool_coverage_stride() -> None:
    assignments = [
        _build_assignments(
            num_entries=10,
            num_agents=8,
            offset=_assignment_offset(job_index=job_index, num_entries=10, num_agents=8),
        )
        for job_index in range(4)
    ]

    assert assignments == [
        [0, 1, 2, 3, 4, 5, 6, 7],
        [8, 9, 0, 1, 2, 3, 4, 5],
        [6, 7, 8, 9, 0, 1, 2, 3],
        [4, 5, 6, 7, 8, 9, 0, 1],
    ]


def _make_league_snapshot(**kwargs) -> LeagueSnapshot:
    defaults = {"id": uuid4(), "commissioner_key": "auto", "commissioner_config": None}
    defaults.update(kwargs)
    return LeagueSnapshot(**defaults)


def _make_division_snapshot(name: str, level: int, **kwargs) -> DivisionSnapshot:
    defaults = {"id": uuid4(), "name": name, "level": level, "league_id": uuid4()}
    defaults.update(kwargs)
    return DivisionSnapshot(**defaults)


def _make_membership_snapshot(division_id: UUID, policy_version_id: UUID, **kwargs) -> MembershipSnapshot:
    defaults = {
        "id": uuid4(),
        "league_id": uuid4(),
        "division_id": division_id,
        "policy_version_id": policy_version_id,
        "player_id": None,
        "is_champion": True,
    }
    defaults.update(kwargs)
    return MembershipSnapshot(**defaults)


def _make_result_snapshot(round_id: UUID, policy_version_id: UUID, rank: int, score: float) -> RoundResultSnapshot:
    return RoundResultSnapshot(round_id=round_id, policy_version_id=policy_version_id, rank=rank, score=score)


class TestPercentileGraduationMixin:
    def test_promotes_top_percent(self) -> None:
        class C(PercentileGraduationMixin):
            pass

        c = C()
        league_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        silver = _make_division_snapshot("Silver", 2, league_id=league_id)

        pv_ids = [uuid4() for _ in range(10)]
        memberships = [_make_membership_snapshot(bronze.id, pv, league_id=league_id) for pv in pv_ids]
        round_id = uuid4()
        results = [_make_result_snapshot(round_id, pv, rank=i + 1, score=10.0 - i) for i, pv in enumerate(pv_ids)]

        ctx = OnRoundCompletedContext(
            league=_make_league_snapshot(id=league_id),
            division=bronze,
            all_divisions=[bronze, silver],
            round_config=V2RoundConfig(mod_id=_FAKE_MOD_ID, env_config_id=uuid4()),
            round_results=results,
            division_memberships=memberships,
            recent_results=results,
            commissioner_config={"promote_top_pct": 20},
        )
        result = c.on_round_completed(ctx)
        assert len(result.graduation_changes) == 2
        promoted_ids = {ch.membership_id for ch in result.graduation_changes}
        assert memberships[0].id in promoted_ids
        assert memberships[1].id in promoted_ids
        for ch in result.graduation_changes:
            assert ch.to_division_id == silver.id

    def test_no_graduation_when_disabled(self) -> None:
        class C(PercentileGraduationMixin):
            pass

        c = C()
        bronze = _make_division_snapshot("Bronze", 1)
        pv = uuid4()
        membership = _make_membership_snapshot(bronze.id, pv)
        round_id = uuid4()

        ctx = OnRoundCompletedContext(
            league=_make_league_snapshot(),
            division=bronze,
            all_divisions=[bronze],
            round_config=V2RoundConfig(mod_id=_FAKE_MOD_ID, env_config_id=uuid4()),
            round_results=[_make_result_snapshot(round_id, pv, 1, 10.0)],
            division_memberships=[membership],
            recent_results=[_make_result_snapshot(round_id, pv, 1, 10.0)],
            commissioner_config={},
        )
        result = c.on_round_completed(ctx)
        assert len(result.graduation_changes) == 0


class TestWinStreakGraduationMixin:
    def test_promotes_after_streak(self) -> None:
        class C(WinStreakGraduationMixin):
            pass

        c = C()
        league_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        silver = _make_division_snapshot("Silver", 2, league_id=league_id)

        pv = uuid4()
        membership = _make_membership_snapshot(bronze.id, pv, league_id=league_id)

        round_ids = [uuid4() for _ in range(3)]
        results = [_make_result_snapshot(rid, pv, rank=1, score=10.0) for rid in round_ids]

        ctx = OnRoundCompletedContext(
            league=_make_league_snapshot(id=league_id),
            division=bronze,
            all_divisions=[bronze, silver],
            round_config=V2RoundConfig(mod_id=_FAKE_MOD_ID, env_config_id=uuid4()),
            round_results=[results[0]],
            division_memberships=[membership],
            recent_results=results,
            commissioner_config={"promote_streak": 3, "promote_top_k": 1},
        )
        result = c.on_round_completed(ctx)
        assert len(result.graduation_changes) == 1
        assert result.graduation_changes[0].to_division_id == silver.id

    def test_no_promotion_when_streak_broken(self) -> None:
        class C(WinStreakGraduationMixin):
            pass

        c = C()
        league_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        silver = _make_division_snapshot("Silver", 2, league_id=league_id)

        pv = uuid4()
        membership = _make_membership_snapshot(bronze.id, pv, league_id=league_id)

        round_ids = [uuid4() for _ in range(3)]
        results = [
            _make_result_snapshot(round_ids[0], pv, rank=1, score=10.0),
            _make_result_snapshot(round_ids[1], pv, rank=3, score=5.0),
            _make_result_snapshot(round_ids[2], pv, rank=1, score=10.0),
        ]

        ctx = OnRoundCompletedContext(
            league=_make_league_snapshot(id=league_id),
            division=bronze,
            all_divisions=[bronze, silver],
            round_config=V2RoundConfig(mod_id=_FAKE_MOD_ID, env_config_id=uuid4()),
            round_results=[results[0]],
            division_memberships=[membership],
            recent_results=results,
            commissioner_config={"promote_streak": 3, "promote_top_k": 1},
        )
        result = c.on_round_completed(ctx)
        assert len(result.graduation_changes) == 0


class TestRandomSchedulingMixin:
    def test_schedules_round_per_division(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        silver = _make_division_snapshot("Silver", 2, league_id=league_id)

        pv1, pv2 = uuid4(), uuid4()
        memberships = [
            _make_membership_snapshot(bronze.id, pv1, league_id=league_id),
            _make_membership_snapshot(bronze.id, pv2, league_id=league_id),
        ]

        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                },
            ),
            divisions=[bronze, silver],
            active_memberships=memberships,
            recent_rounds=[],
        )
        specs = c.schedule_rounds(ctx)
        assert len(specs) == 1
        assert specs[0].division_id == bronze.id

    def test_skips_division_with_pending_round(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)

        pv1, pv2 = uuid4(), uuid4()
        memberships = [
            _make_membership_snapshot(bronze.id, pv1, league_id=league_id),
            _make_membership_snapshot(bronze.id, pv2, league_id=league_id),
        ]

        pending_round = RoundSnapshot(
            id=uuid4(),
            division_id=bronze.id,
            round_number=1,
            status="pending",
            round_config={},
        )

        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[pending_round],
        )
        specs = c.schedule_rounds(ctx)
        assert len(specs) == 0

    def test_skips_until_next_schedule_slot(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        memberships = [
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
        ]
        recent_round = RoundSnapshot(
            id=uuid4(),
            division_id=bronze.id,
            round_number=1,
            status="completed",
            round_config={},
            created_at=datetime(2026, 4, 28, 10, 0, 5, tzinfo=UTC),
        )

        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                    "schedule_interval_minutes": 10,
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[recent_round],
        )

        with freeze_time(datetime(2026, 4, 28, 10, 9, 59, tzinfo=UTC)):
            assert c.schedule_rounds(ctx) == []

        with freeze_time(datetime(2026, 4, 28, 10, 10, tzinfo=UTC)):
            specs = c.schedule_rounds(ctx)

        assert len(specs) == 1
        assert specs[0].division_id == bronze.id

    def test_skips_division_with_fewer_than_2_members(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)

        memberships = [_make_membership_snapshot(bronze.id, uuid4(), league_id=league_id)]

        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[],
        )
        specs = c.schedule_rounds(ctx)
        assert len(specs) == 0

    def test_returns_empty_without_mod_config(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        ctx = ScheduleContext(
            league=_make_league_snapshot(commissioner_config={}),
            divisions=[_make_division_snapshot("Bronze", 1)],
            active_memberships=[],
            recent_rounds=[],
        )
        assert c.schedule_rounds(ctx) == []

    def test_uses_champion_minimum_and_configured_stages(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        champion_ids = [uuid4() for _ in range(8)]
        memberships = [
            _make_membership_snapshot(bronze.id, pv, league_id=league_id, is_champion=True) for pv in champion_ids
        ]
        memberships.append(_make_membership_snapshot(bronze.id, uuid4(), league_id=league_id, is_champion=False))

        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                    "minimum_champions": 8,
                    "stages": [
                        {"label": "Play-ins", "num_episodes": 1, "top_k": 8},
                        {"label": "Final", "num_episodes": 5},
                    ],
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[],
        )

        specs = c.schedule_rounds(ctx)

        assert len(specs) == 1
        assert [stage.model_dump() for stage in specs[0].round_config.stages or []] == [
            {"label": "Play-ins", "num_episodes": 1, "min_episodes_per_entrant": None, "top_k": 8},
            {"label": "Final", "num_episodes": 5, "min_episodes_per_entrant": None, "top_k": None},
        ]

    def test_rotates_configured_env_configs_by_schedule_slot(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_ids = [uuid4(), uuid4()]
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        memberships = [
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
        ]
        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_ids": [str(env_config_id) for env_config_id in env_config_ids],
                    "schedule_interval_minutes": 30,
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[],
        )

        with freeze_time(datetime(1970, 1, 1, 0, 0, tzinfo=UTC)):
            first_specs = c.schedule_rounds(ctx)
        with freeze_time(datetime(1970, 1, 1, 0, 30, tzinfo=UTC)):
            second_specs = c.schedule_rounds(ctx)

        assert first_specs[0].round_config.env_config_id == env_config_ids[0]
        assert second_specs[0].round_config.env_config_id == env_config_ids[1]

    def test_schedules_on_half_hour_clock_slots(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        memberships = [
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
        ]
        recent_round = RoundSnapshot(
            id=uuid4(),
            division_id=bronze.id,
            round_number=1,
            status="completed",
            round_config={},
            created_at=datetime(2026, 4, 28, 10, 0, 5, tzinfo=UTC),
        )
        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                    "schedule_interval_minutes": 30,
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[recent_round],
        )

        with freeze_time(datetime(2026, 4, 28, 10, 29, 59, tzinfo=UTC)):
            assert c.schedule_rounds(ctx) == []

        with freeze_time(datetime(2026, 4, 28, 10, 30, tzinfo=UTC)):
            specs = c.schedule_rounds(ctx)

        assert len(specs) == 1
        assert specs[0].division_id == bronze.id

    def test_describe_division_uses_backend_schedule_and_leaderboard_copy(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        memberships = [
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id, is_champion=True) for _ in range(8)
        ]
        ctx = DivisionDescriptionContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "minimum_champions": 8,
                    "schedule_interval_minutes": 30,
                    "stages": [
                        {"label": "Play-ins", "num_episodes": 1, "min_episodes_per_entrant": 3, "top_k": 8},
                        {"label": "Final", "num_episodes": 5},
                    ],
                },
            ),
            division=bronze,
            active_memberships=memberships,
            recent_rounds=[],
        )

        description = c.describe_division(ctx)

        assert description.round_schedule == (
            "Rounds start every half hour at :00 and :30 if there are at least eight champions in the division."
        )
        assert description.next_round is None
        assert description.round_structure == (
            "Rounds have two phases: Play-ins: at least 3 appearances per entrant, then top 8 advance; "
            "Final: 5 episodes."
        )
        assert description.leaderboard_rules == (
            "Division rankings track each player's best score per round across the last 48 rounds."
        )

    def test_skips_when_champions_are_below_minimum(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        memberships = [
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id, is_champion=True) for _ in range(7)
        ]
        memberships.append(_make_membership_snapshot(bronze.id, uuid4(), league_id=league_id, is_champion=False))

        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
                    "default_mod_id": _FAKE_MOD_ID,
                    "default_env_config_id": str(env_config_id),
                    "minimum_champions": 8,
                },
            ),
            divisions=[bronze],
            active_memberships=memberships,
            recent_rounds=[],
        )

        assert c.schedule_rounds(ctx) == []


class TestTopKWinnerSchedulingMixin:
    def test_schedules_playoff_for_regular_round(self) -> None:
        class C(TopKWinnerSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        silver = _make_division_snapshot("Silver", 2, league_id=league_id)

        pv_ids = [uuid4() for _ in range(5)]
        memberships = [_make_membership_snapshot(bronze.id, pv, league_id=league_id) for pv in pv_ids]
        round_id = uuid4()
        results = [_make_result_snapshot(round_id, pv, rank=i + 1, score=10.0 - i) for i, pv in enumerate(pv_ids)]

        ctx = OnRoundCompletedContext(
            league=_make_league_snapshot(id=league_id),
            division=bronze,
            all_divisions=[bronze, silver],
            round_config=V2RoundConfig(mod_id=_FAKE_MOD_ID, env_config_id=env_config_id),
            round_results=results,
            division_memberships=memberships,
            recent_results=results,
            commissioner_config={
                "playoff_top_k": 3,
                "default_mod_id": _FAKE_MOD_ID,
                "default_env_config_id": str(env_config_id),
            },
        )
        result = c.on_round_completed(ctx)
        assert len(result.graduation_changes) == 0
        assert len(result.follow_up_rounds) == 1
        playoff = result.follow_up_rounds[0]
        assert playoff.round_config.entrant_policy_version_ids == pv_ids[:3]

    def test_graduates_winner_from_playoff_round(self) -> None:
        class C(TopKWinnerSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        env_config_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        silver = _make_division_snapshot("Silver", 2, league_id=league_id)

        pv_ids = [uuid4() for _ in range(3)]
        memberships = [_make_membership_snapshot(bronze.id, pv, league_id=league_id) for pv in pv_ids]
        round_id = uuid4()
        results = [_make_result_snapshot(round_id, pv, rank=i + 1, score=10.0 - i) for i, pv in enumerate(pv_ids)]

        ctx = OnRoundCompletedContext(
            league=_make_league_snapshot(id=league_id),
            division=bronze,
            all_divisions=[bronze, silver],
            round_config=V2RoundConfig(
                mod_id=_FAKE_MOD_ID,
                env_config_id=env_config_id,
                entrant_policy_version_ids=pv_ids,
            ),
            round_results=results,
            division_memberships=memberships,
            recent_results=results,
            commissioner_config={
                "playoff_top_k": 3,
                "default_mod_id": _FAKE_MOD_ID,
                "default_env_config_id": str(env_config_id),
            },
        )
        result = c.on_round_completed(ctx)
        assert len(result.graduation_changes) == 1
        assert result.graduation_changes[0].to_division_id == silver.id
        assert result.graduation_changes[0].membership_id == memberships[0].id
        assert len(result.follow_up_rounds) == 0


# ---------------------------------------------------------------------------
# Integration: graduation via pipeline
# ---------------------------------------------------------------------------


class _TestGraduateTopCommissioner(NoOpRoundCompletedMixin, Commissioner):
    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult:
        config = ctx.commissioner_config or {}
        target_id = config.get("target_division_id")
        if not target_id or not ctx.round_results:
            return OnRoundCompletedResult()
        winner = min(ctx.round_results, key=lambda r: r.rank)
        membership = next(
            (m for m in ctx.division_memberships if m.policy_version_id == winner.policy_version_id),
            None,
        )
        if membership is None:
            return OnRoundCompletedResult()
        return OnRoundCompletedResult(
            graduation_changes=[
                DivisionChange(
                    membership_id=membership.id,
                    from_division_id=ctx.division.id,
                    to_division_id=UUID(target_id),
                    reason="test graduation",
                )
            ]
        )


register_commissioner("_test_graduate_top", _TestGraduateTopCommissioner)


def test_graduation_moves_membership_after_round(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_key="_test_graduate_top",
    )

    async def get_silver_internal_id() -> str:
        async with db_session(read_only=True) as session:
            div = (await session.execute(select(Division).where(Division.division_id == graph["Silver"]))).scalar_one()
            return str(div.id)

    silver_internal_id = asyncio.run(get_silver_internal_id())

    async def update_league_config() -> None:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            league.commissioner_config = {"target_division_id": silver_internal_id}

    asyncio.run(update_league_config())

    pv1 = seeded_v2_dependencies["policy_version_id"]
    pv2 = asyncio.run(_create_policy_version("user2"))["policy_version_id"]

    for pv in [pv1, pv2]:
        resp = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["Bronze"],
                "policy_version_id": pv,
                "is_champion": True,
            },
        )
        assert resp.status_code == 200, resp.text

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["Bronze"],
            "execution_backend": "mock",
            "round_config": {
                "mod_id": graph["mod_id"],
                "seed": 99,
                "mock_scores": {pv1: 10.0, pv2: 1.0},
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail.json()["status"] == "completed"

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    rows = memberships.json()
    winner_membership = next(r for r in rows if r["policy_version"]["id"] == pv1)
    assert winner_membership["division"]["id"] == graph["Silver"]
