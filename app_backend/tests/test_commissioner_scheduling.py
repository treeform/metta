"""Tests for commissioner scheduling, graduation, and round-completion hooks."""

import asyncio
from collections import Counter
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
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
    BaselineCommissioner,
    DivisionChange,
    DivisionDescriptionContext,
    DivisionSnapshot,
    EpisodeResult,
    LeagueSnapshot,
    MembershipSnapshot,
    OnRoundCompletedContext,
    OnRoundCompletedResult,
    PoolConfig,
    RoundPolicyScore,
    RoundResultSnapshot,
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
# Pure unit tests (no DB needed)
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

    schedule = AmongThemCommissioner().schedule_episodes(pool=pool, entries=entries, num_agents=8)

    assert len(schedule.episodes) == 16
    pv_ids = [entry.policy_version_id for entry in entries]
    assert schedule.episodes[0].policy_version_ids == [pv_ids[i] for i in (0, 1, 2, 3, 4, 5, 6, 7)]
    assert schedule.episodes[1].policy_version_ids == [pv_ids[i] for i in (1, 2, 3, 4, 5, 6, 7, 8)]
    assert schedule.episodes[-1].policy_version_ids == [pv_ids[i] for i in (15, 0, 1, 2, 3, 4, 5, 6)]

    entry_index_by_pv_id = {pv_id: i for i, pv_id in enumerate(pv_ids)}
    seats_by_entry = {entry.seed_order: Counter() for entry in entries}
    for episode in schedule.episodes:
        for seat, pv_id in enumerate(episode.policy_version_ids):
            seats_by_entry[entry_index_by_pv_id[pv_id]][seat] += 1

    assert all(seat_counts == Counter(range(8)) for seat_counts in seats_by_entry.values())


def test_among_them_commissioner_scores_role_win_rates_and_emits_tables() -> None:
    pool = PolicyPool(
        label="Role-balanced round",
        pool_type="arena",
        env_config_id=uuid4(),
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

    complete = AmongThemCommissioner().complete_round(
        round_row=Round(division_id=uuid4(), round_number=1, commissioner_key="among_them", round_config={}),
        pool=pool,
        entries=entries,
        episode_results=episode_results,
    )

    rankings = complete.results[0].rankings
    assert rankings[0].policy_version_id == policy_version_ids[0]
    assert rankings[0].score == pytest.approx(100 * (2 / 3 + 2 / 3))
    assert rankings[-1].policy_version_id in {policy_version_ids[6], policy_version_ids[7]}
    assert rankings[-1].score == pytest.approx(100 * (1 / 3 + 1 / 3))
    assert rankings[0].result_metadata == {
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
    assert complete.round_display is not None
    assert [table["id"] for table in complete.round_display["tables"]] == [
        "role_win_rates",
        "role_exposure",
    ]


def test_among_them_commissioner_counts_draws_as_role_losses() -> None:
    pool = PolicyPool(
        label="Role-balanced round",
        pool_type="arena",
        env_config_id=uuid4(),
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

    complete = AmongThemCommissioner().complete_round(
        round_row=Round(division_id=uuid4(), round_number=1, commissioner_key="among_them", round_config={}),
        pool=pool,
        entries=entries,
        episode_results=[episode_result],
    )

    rankings_by_policy = {r.policy_version_id: r for r in complete.results[0].rankings}
    crew_ranking = rankings_by_policy[entries[0].policy_version_id]
    imposter_ranking = rankings_by_policy[entries[6].policy_version_id]
    assert crew_ranking.result_metadata["crew_games"] == 1
    assert crew_ranking.result_metadata["crew_wins"] == 0
    assert imposter_ranking.result_metadata["imposter_games"] == 1
    assert imposter_ranking.result_metadata["imposter_wins"] == 0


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


def test_baseline_commissioner_schedule_episodes_rotates_seats() -> None:
    pool = PolicyPool(
        label="Round",
        pool_type="arena",
        env_config_id=uuid4(),
        config=PoolConfig(seed=42, num_episodes=2).model_dump(mode="json"),
    )
    entries = [PolicyPoolEntry(pool_id=pool.id, policy_version_id=uuid4(), seed_order=i) for i in range(4)]

    schedule = BaselineCommissioner().schedule_episodes(pool=pool, entries=entries, num_agents=4)

    assert {ep.request_id for ep in schedule.episodes} == {"0", "1"}
    assert all(ep.variant_id == str(pool.env_config_id) for ep in schedule.episodes)
    assert schedule.episodes[0].policy_version_ids == [entries[i].policy_version_id for i in (0, 1, 2, 3)]
    assert schedule.episodes[1].policy_version_ids == [entries[i].policy_version_id for i in (1, 2, 3, 0)]
    assert all(ep.tags == {"pool_id": str(pool.id)} for ep in schedule.episodes)


def test_baseline_commissioner_complete_round_ranks_by_mean_score() -> None:
    pool = PolicyPool(
        label="Round",
        pool_type="arena",
        env_config_id=uuid4(),
        config=PoolConfig(seed=1, num_episodes=1).model_dump(mode="json"),
    )
    pv_ids = [uuid4() for _ in range(3)]
    entries = [PolicyPoolEntry(pool_id=pool.id, policy_version_id=pv, seed_order=i) for i, pv in enumerate(pv_ids)]
    episode_results = [
        EpisodeResult(
            episode_request_id=uuid4(),
            scores=[
                RoundPolicyScore(policy_version_id=pv, score=score)
                for pv, score in zip(pv_ids, [9.0, 7.0, 5.0], strict=True)
            ],
        ),
    ]
    division_id = uuid4()
    round_row = Round(division_id=division_id, round_number=1, commissioner_key="auto", round_config={})

    complete = BaselineCommissioner().complete_round(
        round_row=round_row,
        pool=pool,
        entries=entries,
        episode_results=episode_results,
    )

    assert complete.results[0].division_id == division_id
    rankings = complete.results[0].rankings
    assert [r.policy_version_id for r in rankings] == pv_ids
    assert [r.rank for r in rankings] == [1, 2, 3]
    assert [r.score for r in rankings] == [9.0, 7.0, 5.0]
    assert complete.round_display is not None
    assert "phases" in complete.round_display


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


# ---------------------------------------------------------------------------
# Integration: graduation via pipeline
# ---------------------------------------------------------------------------


class _TestGraduateTopCommissioner(BaselineCommissioner):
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
