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
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.models.job_request import JobRequest, JobStatus
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2 import episode_requests as episode_requests_module
from metta.app_backend.v2.commissioners import (
    AMONG_THEM_SCORING_MECHANICS,
    AmongThemCommissioner,
    AmongThemPoolEntryMetadata,
    Commissioner,
    DivisionChange,
    DivisionDescriptionContext,
    DivisionSnapshot,
    EpisodeResult,
    LeagueSnapshot,
    MembershipSnapshot,
    NoOpRoundCompletedMixin,
    OnRoundCompletedContext,
    OnRoundCompletedResult,
    PercentileGraduationMixin,
    PoolConfig,
    RandomSchedulingMixin,
    RoundPolicyScore,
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
    Coworld,
    Division,
    League,
    PolicyPool,
    PolicyPoolEntry,
    Round,
)
from metta.app_backend.v2.pipeline import run_round_runner_once, run_submission_processor_once
from metta.common.compat_version import get_compat_version


def _test_coworld_manifest(name: str, num_agents: int = 8) -> dict:
    return {
        "game": {
            "name": name,
            "version": "0.1.0",
            "description": "Commissioner scheduling test Coworld.",
            "owner": "debug_user_id",
            "runnable": {"type": "game", "image": "test-coworld-game:latest"},
            "config_schema": {
                "type": "object",
                "required": ["tokens", "num_agents"],
                "properties": {
                    "tokens": {
                        "type": "array",
                        "minItems": num_agents,
                        "maxItems": num_agents,
                        "items": {"type": "string"},
                    },
                    "num_agents": {"type": "integer"},
                },
            },
            "results_schema": {"type": "object"},
            "protocols": {
                "player": {"type": "text", "value": "player docs"},
                "global": {"type": "text", "value": "global docs"},
            },
        },
        "player": [
            {
                "id": "test-player",
                "name": "Test Player",
                "type": "player",
                "image": "test-coworld-player:latest",
                "description": "Test player.",
            }
        ],
        "variants": [
            {
                "id": "default",
                "name": "Default",
                "game_config": {"num_agents": num_agents},
                "description": "Default test config.",
            }
        ],
        "certification": {
            "game_config": {"num_agents": num_agents},
            "players": [{"player_id": "test-player"} for _ in range(num_agents)],
        },
    }


@pytest_asyncio.fixture
async def seeded_v2_dependencies(stats_repo: str) -> dict[str, str]:
    async with db_session() as session:
        image = ContainerImage(
            user_id="debug_user_id",
            name=f"v2-policy-image-{uuid4().hex[:8]}",
            version=1,
            ecr_repository=f"cogames/{uuid4().hex}/v2-policy",
            ecr_tag="v1",
            image_digest="sha256:fixture-policy-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.flush()

        player = Player(owner_user_id="debug_user_id", name=f"v2-player-{uuid4().hex[:8]}", is_default=True)
        session.add(player)
        await session.flush()
        player_public_id = PlayerId.validate(f"{PlayerId.prefix}{player.id}")

        env_config = MettagridEnvConfig(
            config_hash=f"hash-{uuid4().hex}",
            config={
                "coworld_id": f"cow_{uuid4()}",
                "game_config": {"num_agents": 8, "map_builder": {"seed": 0}},
            },
            game_engine="coworld",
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
            container_image_id=image.container_image_id,
            player_id=player_public_id,
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": str(player_public_id),
            "env_config_id": str(env_config.id),
            "policy_version_id": str(policy_version.id),
        }


async def _create_test_coworld(num_agents: int = 8) -> str:
    async with db_session() as session:
        coworld_name = f"test-coworld-{uuid4().hex[:8]}"
        coworld = Coworld(
            user_id="debug_user_id",
            name=coworld_name,
            version="0.1.0",
            canonical=True,
            manifest=_test_coworld_manifest(coworld_name, num_agents=num_agents),
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
        )
        session.add(coworld)
        await session.commit()
        return coworld_name


def _install_fake_episode_submitter(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _submit(request_specs: list) -> list[UUID]:
        job_ids: list[UUID] = []
        async with db_session() as session:
            for spec in request_specs:
                job = JobRequest(
                    job_type=spec.job_type,
                    job=spec.job,
                    user_id="debug_user_id",
                    status=JobStatus.dispatched,
                    dispatched_at=datetime.now(UTC),
                )
                session.add(job)
                await session.flush()
                job_ids.append(job.id)
            await session.commit()
        return job_ids

    monkeypatch.setattr(episode_requests_module, "submit_episode_jobs", _submit)


async def _complete_dispatched_jobs() -> None:
    async with db_session() as session:
        jobs = (
            (await session.execute(select(JobRequest).where(JobRequest.status == JobStatus.dispatched))).scalars().all()
        )
        for job in jobs:
            job.status = JobStatus.completed
            job.completed_at = datetime.now(UTC)
        await session.commit()


def _create_league_with_divisions(
    test_client: TestClient,
    headers: dict[str, str],
    env_config_id: str,
    *,
    commissioner_key: str = "auto",
    commissioner_config: dict | None = None,
    default_env_config: bool = True,
    division_names: list[tuple[str, int]] | None = None,
) -> dict[str, str]:
    if division_names is None:
        division_names = [("Bronze", 1), ("Silver", 2)]

    coworld_name = asyncio.run(_create_test_coworld())
    game = test_client.post(
        "/v2/games",
        headers=headers,
        json={"coworld_name": coworld_name, "name": f"Game-{uuid4().hex[:6]}"},
    )
    assert game.status_code == 200, game.text
    game_id = game.json()["id"]

    league_json: dict = {
        "game_id": game_id,
        "name": f"League-{uuid4().hex[:6]}",
        "commissioner_key": commissioner_key,
        "commissioner_config": {},
    }
    if default_env_config:
        league_json["commissioner_config"]["default_env_config_id"] = env_config_id
    if commissioner_config is not None:
        league_json["commissioner_config"].update(commissioner_config)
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

    return {"game_id": game_id, "league_id": league_id, **division_ids}


async def _create_policy_version(owner_user_id: str) -> dict[str, str]:
    async with db_session() as session:
        image = ContainerImage(
            user_id=owner_user_id,
            name=f"v2-policy-image-{uuid4().hex[:8]}",
            version=1,
            ecr_repository=f"cogames/{uuid4().hex}/v2-policy",
            ecr_tag="v1",
            image_digest="sha256:policy-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.flush()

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
            container_image_id=image.container_image_id,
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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_config={"default_division_name": "Silver"},
        default_env_config=False,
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
    asyncio.run(_complete_dispatched_jobs())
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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_league_with_divisions(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        commissioner_config={"default_division_name": "nonexistent"},
        default_env_config=False,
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
    asyncio.run(_complete_dispatched_jobs())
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
        commissioner_config={
            "default_env_config_id": seeded_v2_dependencies["env_config_id"],
            "default_execution_backend": "mock",
            "minimum_champions": 2,
        },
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

    async def set_scheduler_config() -> None:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            league.commissioner_config = {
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


def test_among_them_commissioner_rotates_wide_pool_through_every_seat() -> None:
    pool = PolicyPool(
        label="Role-balanced round",
        pool_type="arena",
        env_config_id=uuid4(),
        config=PoolConfig(seed=17, num_episodes=1, min_episodes_per_entrant=8).model_dump(mode="json"),
    )
    entries = [
        PolicyPoolEntry(pool_id=pool.id, policy_version_id=uuid4(), seed_order=seed_order) for seed_order in range(16)
    ]

    plans = AmongThemCommissioner().plan_episode_requests(pool=pool, entries=entries, num_agents=8)

    assert len(plans) == 16
    assert plans[0].assignments == [0, 1, 2, 3, 4, 5, 6, 7]
    assert plans[1].assignments == [1, 2, 3, 4, 5, 6, 7, 8]
    assert plans[-1].assignments == [15, 0, 1, 2, 3, 4, 5, 6]

    seats_by_entry = {entry.seed_order: Counter() for entry in entries}
    for plan in plans:
        for seat, entry_index in enumerate(plan.assignments):
            seats_by_entry[entry_index][seat] += 1

    assert all(seat_counts == Counter(range(8)) for seat_counts in seats_by_entry.values())


def test_among_them_commissioner_scores_role_win_rates_and_emits_tables() -> None:
    pool = PolicyPool(
        label="Role-balanced round",
        pool_type="arena",
        config=PoolConfig(seed=17, num_episodes=2).model_dump(mode="json"),
    )
    entries = [
        PolicyPoolEntry(pool_id=pool.id, policy_version_id=uuid4(), seed_order=seed_order) for seed_order in range(8)
    ]
    policy_version_ids = [entry.policy_version_id for entry in entries]
    episode_results = [
        EpisodeResult(
            episode_request_id=uuid4(),
            scores=[
                RoundPolicyScore(policy_version_id=policy_version_id, score=score)
                for policy_version_id, score in zip(
                    policy_version_ids,
                    [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 0.0, 0.0],
                    strict=True,
                )
            ],
            game_results={
                "win": [True, True, True, True, True, True, False, False],
                "crew": [1, 1, 1, 1, 1, 1, 0, 0],
                "imposter": [0, 0, 0, 0, 0, 0, 1, 1],
            },
        ),
        EpisodeResult(
            episode_request_id=uuid4(),
            scores=[
                RoundPolicyScore(policy_version_id=policy_version_id, score=score)
                for policy_version_id, score in zip(
                    policy_version_ids,
                    [100.0, 100.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                    strict=True,
                )
            ],
            game_results={
                "win": [True, True, False, False, False, False, False, False],
                "crew": [0, 0, 1, 1, 1, 1, 1, 1],
                "imposter": [1, 1, 0, 0, 0, 0, 0, 0],
            },
        ),
    ]

    commissioner = AmongThemCommissioner()
    pool_finalization = commissioner.finalize_pool(pool=pool, entries=entries, episode_results=episode_results)
    for entry in entries:
        entry.metadata_ = pool_finalization.entry_metadata_updates[entry.id].model_dump(mode="json")

    round_finalization = commissioner.finalize_round(
        round_row=Round(division_id=uuid4(), round_number=1, commissioner_key="among_them", round_config={}),
        pools=[pool],
        all_pool_entries={pool.id: entries},
    )

    assert round_finalization.results[0].policy_version_id == policy_version_ids[0]
    assert round_finalization.results[0].score == pytest.approx(100 * (2 / 3 + 2 / 3))
    assert round_finalization.results[-1].policy_version_id in {policy_version_ids[6], policy_version_ids[7]}
    assert round_finalization.results[-1].score == pytest.approx(100 * (1 / 3 + 1 / 3))
    assert round_finalization.results[0].result_metadata == {
        "seed_order": 0,
        "score_kind": "among_them_role_win_rate",
        "appearances": 2,
        "crew_games": 1,
        "crew_wins": 1,
        "crew_win_rate": 100.0,
        "imposter_games": 1,
        "imposter_wins": 1,
        "imposter_win_rate": 100.0,
    }
    assert round_finalization.round_display is not None
    assert [table["id"] for table in round_finalization.round_display["tables"]] == [
        "role_win_rates",
        "role_exposure",
    ]


def test_among_them_commissioner_counts_draws_as_role_losses() -> None:
    pool = PolicyPool(
        label="Role-balanced round",
        pool_type="arena",
        config=PoolConfig(seed=17, num_episodes=1).model_dump(mode="json"),
    )
    entries = [
        PolicyPoolEntry(pool_id=pool.id, policy_version_id=uuid4(), seed_order=seed_order) for seed_order in range(8)
    ]
    policy_version_ids = [entry.policy_version_id for entry in entries]
    episode_result = EpisodeResult(
        episode_request_id=uuid4(),
        scores=[
            RoundPolicyScore(policy_version_id=policy_version_id, score=score)
            for policy_version_id, score in zip(
                policy_version_ids,
                [8.0, 8.0, 7.0, 6.0, 8.0, 8.0, 60.0, 30.0],
                strict=True,
            )
        ],
        game_results={
            "win": [False, False, False, False, False, False, False, False],
            "crew": [1, 1, 1, 1, 1, 1, 0, 0],
            "imposter": [0, 0, 0, 0, 0, 0, 1, 1],
        },
    )

    pool_finalization = AmongThemCommissioner().finalize_pool(
        pool=pool,
        entries=entries,
        episode_results=[episode_result],
    )

    crew_metadata = pool_finalization.entry_metadata_updates[entries[0].id]
    imposter_metadata = pool_finalization.entry_metadata_updates[entries[6].id]
    assert isinstance(crew_metadata, AmongThemPoolEntryMetadata)
    assert isinstance(imposter_metadata, AmongThemPoolEntryMetadata)
    assert crew_metadata.crew_games == 1
    assert crew_metadata.crew_wins == 0
    assert imposter_metadata.imposter_games == 1
    assert imposter_metadata.imposter_wins == 0


def test_among_them_commissioner_describes_cadence_and_scoring() -> None:
    division_id = uuid4()
    description = AmongThemCommissioner().describe_division(
        DivisionDescriptionContext(
            league=_make_league_snapshot(
                commissioner_key="among_them",
                commissioner_config={"minimum_champions": 8},
            ),
            division=_make_division_snapshot("Daily", 1, id=division_id),
            active_memberships=[_make_membership_snapshot(division_id, uuid4(), is_champion=True) for _ in range(8)],
            recent_rounds=[],
        )
    )

    assert description.round_schedule == (
        "Rounds start every ten minutes at :00, :10, :20, :30, :40, and :50 "
        "if there are at least eight champions in the division."
    )
    assert description.leaderboard_rules == (
        "Division rankings track each player's best role-balanced Among Them score per round across the last 48 rounds."
    )
    assert description.scoring_mechanics == AMONG_THEM_SCORING_MECHANICS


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
            round_config=V2RoundConfig(),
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
            round_config=V2RoundConfig(),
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
            round_config=V2RoundConfig(),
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
            round_config=V2RoundConfig(),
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

    def test_schedules_without_embedding_env_config_in_round_config(self) -> None:
        class C(RandomSchedulingMixin):
            pass

        c = C()
        league_id = uuid4()
        bronze = _make_division_snapshot("Bronze", 1, league_id=league_id)
        memberships = [
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
            _make_membership_snapshot(bronze.id, uuid4(), league_id=league_id),
        ]
        ctx = ScheduleContext(
            league=_make_league_snapshot(
                id=league_id,
                commissioner_config={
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

        assert first_specs[0].round_config.model_dump(exclude_defaults=True) == {}
        assert second_specs[0].round_config.model_dump(exclude_defaults=True) == {}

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
            round_config=V2RoundConfig(),
            round_results=results,
            division_memberships=memberships,
            recent_results=results,
            commissioner_config={
                "playoff_top_k": 3,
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
                entrant_policy_version_ids=pv_ids,
            ),
            round_results=results,
            division_memberships=memberships,
            recent_results=results,
            commissioner_config={
                "playoff_top_k": 3,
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
            league.commissioner_config = {
                "target_division_id": silver_internal_id,
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
            }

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
