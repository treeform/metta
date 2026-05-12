import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.testclient import TestClient
from sqlmodel import col, select

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportOptionalMemberAccess=false
# SQLModel relationship/query typing produces false positives in join()/order_by()/in_() assertions.
from metta.app_backend.auth import AuthContext
from metta.app_backend.database import db_session
from metta.app_backend.job_runner import episode_recording as episode_recording_module
from metta.app_backend.models.container_images import ContainerImage, ContainerImageStatus
from metta.app_backend.models.episodes import Episode, EpisodeJob, EpisodePolicy, EpisodePolicyMetric
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest, JobRequestCreate, JobStatus, JobType
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.test_support.client_adapter import get_user_headers
from metta.app_backend.v2 import episode_requests as episode_requests_module
from metta.app_backend.v2 import pipeline
from metta.app_backend.v2.api_types import V2EpisodeRequestRow
from metta.app_backend.v2.commissioners import PLACEMENT_DRY_RUN_POOL_TYPE
from metta.app_backend.v2.coworlds import canonical_coworld_runtime_config
from metta.app_backend.v2.episode_requests import (
    build_coworld_episode_job_spec,
    dispatch_episode_requests,
    episode_request_idempotency_key,
    resolve_episode_request_runtimes,
)
from metta.app_backend.v2.leaderboards import DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
from metta.app_backend.v2.models import (
    CompetitionEvent,
    Coworld,
    Division,
    EpisodeRequest,
    EpisodeRequestId,
    EpisodeRequestPolicy,
    EpisodeRequestStatus,
    Game,
    League,
    LeaguePolicyMembership,
    LeagueSubmission,
    Mod,
    ModEnvConfig,
    PolicyPool,
    PoolStatus,
    Round,
    RoundResult,
    RoundStatus,
)
from metta.app_backend.v2.pipeline import run_round_runner_once, run_submission_processor_once
from metta.app_backend.v2.seed import reconcile_seed_coworld_leagues
from metta.app_backend.v2.seed import seed as seed_v2
from metta.common.compat_version import get_compat_version

CVC_COWORLD_MANIFEST_PATH = (
    Path(__file__).resolve().parents[2] / "packages/coworld/src/coworld/examples/cogs_vs_clips/coworld_manifest.json"
)


def _test_coworld_manifest(name: str, num_agents: int) -> dict[str, Any]:
    return {
        "game": {
            "name": name,
            "version": "0.1.0",
            "description": "Test Coworld game.",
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
async def seeded_v2_dependencies(stats_repo: str) -> dict[str, str]:  # type: ignore[unused-arg]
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

        coworld_name = f"test-coworld-{uuid4().hex[:8]}"
        coworld = Coworld(
            user_id="debug_user_id",
            name=coworld_name,
            version="0.1.0",
            manifest=_test_coworld_manifest(coworld_name, num_agents=4),
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
        )
        session.add(coworld)
        await session.flush()

        env_config = MettagridEnvConfig(
            config_hash=f"hash-{uuid4().hex}",
            config={
                "coworld_id": str(coworld.coworld_id),
                "game_config": {"num_agents": 4, "map_builder": {"seed": 0}},
            },
            game_engine="coworld",
            name=f"v2-env-{uuid4().hex[:8]}",
            compat_version=get_compat_version(),
            num_agents=4,
        )
        session.add(env_config)
        await session.flush()

        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id="debug_user_id")
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            player_id=player_public_id,
            container_image_id=image.container_image_id,
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": str(player_public_id),
            "player_name": player.name,
            "policy_id": str(policy.id),
            "policy_name": policy.name,
            "env_config_id": str(env_config.id),
            "policy_version_id": str(policy_version.id),
        }


async def _create_mod_for_graph(game_id: str, env_config_id: str, name_suffix: str = "") -> str:
    async with db_session() as session:
        game = (await session.execute(select(Game).where(Game.game_id == game_id))).scalar_one()
        mod = Mod(
            game_id=game.id,
            name=f"Legacy Rules{name_suffix}",
            slug=f"legacy-rules-{uuid4().hex}",
            owner_user_id="debug_user_id",
        )
        session.add(mod)
        await session.flush()
        session.add(ModEnvConfig(mod_id=mod.id, env_config_id=UUID(env_config_id)))
        await session.commit()
        return str(mod.mod_id)


async def _create_coworld_env_config_for_graph(num_agents: int = 4) -> dict[str, str]:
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
        await session.flush()
        runtime_config = await canonical_coworld_runtime_config(session, coworld_name)
        await session.commit()
        return {
            "coworld_name": coworld_name,
            "coworld_id": str(coworld.coworld_id),
            "env_config_id": str(runtime_config.env_config_id),
        }


def _create_core_graph(
    test_client: TestClient,
    headers: dict[str, str],
    env_config_id: str,
    name_suffix: str = "",
    league_public: bool = False,
    default_env_config: bool = True,
) -> dict[str, str]:
    coworld = asyncio.run(_create_coworld_env_config_for_graph())
    game = test_client.post(
        "/v2/games",
        headers=headers,
        json={
            "coworld_name": coworld["coworld_name"],
            "name": f"Arena Prime{name_suffix}",
            "description": "Core game",
        },
    )
    assert game.status_code == 200, game.text
    game_id = game.json()["id"]

    mod_id = asyncio.run(_create_mod_for_graph(game_id, coworld["env_config_id"], name_suffix))

    commissioner_config = {"minimum_champions": 2}

    league = test_client.post(
        "/v2/leagues",
        headers=headers,
        json={
            "game_id": game_id,
            "name": f"Arena League{name_suffix}",
            "commissioner_key": "manual",
            "commissioner_config": commissioner_config,
        },
    )
    assert league.status_code == 200, league.text
    league_id = league.json()["id"]
    if league_public:
        asyncio.run(_set_league_public(league_id, True))

    division = test_client.post(
        "/v2/divisions",
        headers=headers,
        json={"league_id": league_id, "name": f"Alpha{name_suffix}", "level": 1},
    )
    assert division.status_code == 200, division.text
    division_id = division.json()["id"]

    return {
        "game_id": game_id,
        "mod_id": mod_id,
        "coworld_name": coworld["coworld_name"],
        "coworld_id": coworld["coworld_id"],
        "env_config_id": coworld["env_config_id"],
        "league_id": league_id,
        "division_id": division_id,
    }


def _player_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login_player_headers(test_client: TestClient, softmax_headers: dict[str, str], player_id: str) -> dict[str, str]:
    login_response = test_client.post(f"/players/{player_id}/login", headers=softmax_headers)
    assert login_response.status_code == 200, login_response.text
    return _player_headers(login_response.json()["token"])


def test_v2_coworld_canonical_respects_canonical_field(
    test_client: TestClient,
    softmax_headers: dict[str, str],
) -> None:
    async def seed_versions() -> dict[str, str]:
        coworld_name = f"canonical-coworld-{uuid4().hex[:8]}"
        noncanonical_highest = Coworld(
            user_id="debug_user_id",
            name=coworld_name,
            version="0.1.10",
            canonical=False,
            manifest=_test_coworld_manifest(coworld_name, num_agents=2),
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
            created_at=datetime(2026, 5, 1, tzinfo=UTC),
        )
        canonical_lower = Coworld(
            user_id="debug_user_id",
            name=coworld_name,
            version="0.1.6",
            canonical=True,
            manifest=_test_coworld_manifest(coworld_name, num_agents=2),
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
            created_at=datetime(2026, 5, 2, tzinfo=UTC),
        )
        async with db_session() as session:
            session.add(noncanonical_highest)
            session.add(canonical_lower)
            await session.flush()
            canonical_id = str(canonical_lower.coworld_id)
            runtime_config = await canonical_coworld_runtime_config(session, coworld_name)
            assert runtime_config.coworld_id == canonical_id
            await session.commit()
        return {
            "coworld_name": coworld_name,
            "coworld_id": canonical_id,
        }

    seeded = asyncio.run(seed_versions())

    game = test_client.post(
        "/v2/games",
        headers=softmax_headers,
        json={"coworld_name": seeded["coworld_name"], "name": f"Canonical {uuid4().hex[:6]}"},
    )
    assert game.status_code == 200, game.text
    assert game.json()["coworld_id"] == seeded["coworld_id"]

    league = test_client.post(
        "/v2/leagues",
        headers=softmax_headers,
        json={"game_id": game.json()["id"], "name": f"Canonical League {uuid4().hex[:6]}"},
    )
    assert league.status_code == 200, league.text
    assert league.json()["game"]["coworld_id"] == seeded["coworld_id"]

    leagues = test_client.get("/v2/leagues", headers=softmax_headers)
    assert leagues.status_code == 200, leagues.text
    listed = next(row for row in leagues.json() if row["id"] == league.json()["id"])
    assert listed["game"]["coworld_id"] == seeded["coworld_id"]


def test_post_comments_use_server_resolved_author_name(
    test_client: TestClient, regular_headers: dict[str, str]
) -> None:
    player_name = "p" * 255
    player_id = asyncio.run(_create_player("regular@example.com", player_name))["player_id"]

    response = test_client.post(
        "/v2/posts/post-example/comments",
        headers=regular_headers,
        json={"player_id": player_id, "body": "hello"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["author_name"] == player_name

    spoofed = test_client.post(
        "/v2/posts/post-example/comments",
        headers=regular_headers,
        json={"player_id": player_id, "author_name": "Spoofed", "body": "hello"},
    )

    assert spoofed.status_code == 422, spoofed.text


async def _set_league_public(league_id: str, public: bool) -> None:
    async with db_session() as session:
        league = (await session.execute(select(League).where(League.league_id == league_id))).scalar_one()
        league.public = public
        await session.commit()


async def _create_player(owner_user_id: str, name: str | None = None) -> dict[str, str]:
    async with db_session() as session:
        player = Player(owner_user_id=owner_user_id, name=name or f"v2-player-{uuid4().hex[:8]}")
        session.add(player)
        await session.flush()
        player_public_id = PlayerId.validate(f"{PlayerId.prefix}{player.id}")
        await session.commit()

        return {"player_id": str(player_public_id)}


async def _create_policy_version(owner_user_id: str) -> dict[str, str]:
    async with db_session() as session:
        image = ContainerImage(
            user_id=owner_user_id,
            name=f"v2-coworld-policy-{uuid4().hex[:8]}",
            version=1,
            ecr_repository=f"cogames/{uuid4().hex}/v2-coworld-policy",
            ecr_tag="v1",
            image_digest="sha256:player-digest",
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


async def _create_s3_policy_version(owner_user_id: str) -> dict[str, str]:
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
            "policy_id": str(policy.id),
            "policy_name": policy.name,
            "policy_version_id": str(policy_version.id),
        }


async def _create_s3_policy_version_for_existing_player(owner_user_id: str, player_id: str) -> dict[str, str]:
    async with db_session() as session:
        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id=owner_user_id)
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            s3_path=f"s3://test-policy-bucket/{uuid4().hex}.tar",
            player_id=PlayerId.validate(player_id),
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": player_id,
            "policy_id": str(policy.id),
            "policy_name": policy.name,
            "policy_version_id": str(policy_version.id),
        }


async def _create_policy_version_for_existing_player(
    owner_user_id: str,
    player_id: str,
    s3_path: str | None = None,
) -> dict[str, str]:
    async with db_session() as session:
        image = None
        if s3_path is None:
            image = ContainerImage(
                user_id=owner_user_id,
                name=f"v2-coworld-policy-{uuid4().hex[:8]}",
                version=1,
                ecr_repository=f"cogames/{uuid4().hex}/v2-coworld-policy",
                ecr_tag="v1",
                image_digest="sha256:player-digest",
                status=ContainerImageStatus.READY,
            )
            session.add(image)
            await session.flush()

        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id=owner_user_id)
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            s3_path=s3_path,
            container_image_id=None if image is None else image.container_image_id,
            player_id=PlayerId.validate(player_id),
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": player_id,
            "policy_version_id": str(policy_version.id),
        }


async def _create_policy_version_without_s3_for_existing_player(owner_user_id: str, player_id: str) -> dict[str, str]:
    async with db_session() as session:
        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id=owner_user_id)
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            player_id=PlayerId.validate(player_id),
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": player_id,
            "policy_version_id": str(policy_version.id),
        }


async def _create_container_image_policy_version_for_existing_player(
    owner_user_id: str,
    player_id: str,
) -> dict[str, str]:
    async with db_session() as session:
        image = ContainerImage(
            user_id=owner_user_id,
            name=f"v2-coworld-policy-{uuid4().hex[:8]}",
            version=1,
            ecr_repository=f"cogames/{uuid4().hex}/v2-coworld-policy",
            ecr_tag="v1",
            image_digest="sha256:player-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.flush()

        policy = Policy(name=f"v2-coworld-policy-{uuid4().hex[:8]}", user_id=owner_user_id)
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            player_id=PlayerId.validate(player_id),
            container_image_id=image.container_image_id,
        )
        session.add(policy_version)
        await session.commit()

        return {
            "player_id": player_id,
            "policy_version_id": str(policy_version.id),
        }


async def _create_coworld_env_config() -> str:
    async with db_session() as session:
        coworld_name = f"test-coworld-{uuid4().hex[:8]}"
        coworld = Coworld(
            user_id="debug_user_id",
            name=coworld_name,
            version="0.1.0",
            manifest=_test_coworld_manifest(coworld_name, num_agents=2),
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
        )
        session.add(coworld)
        await session.flush()

        env_config = MettagridEnvConfig(
            config_hash=f"coworld-{uuid4().hex}",
            config={
                "coworld_id": str(coworld.coworld_id),
                "game_config": {"width": 12, "height": 8, "players": [{"name": "A"}, {"name": "B"}]},
            },
            game_engine="coworld",
            name=f"coworld-env-{uuid4().hex[:8]}",
            compat_version=get_compat_version(),
            num_agents=2,
        )
        session.add(env_config)
        await session.commit()
        return str(env_config.id)


async def _create_mettagrid_env_config(num_agents: int = 4) -> str:
    async with db_session() as session:
        env_config = MettagridEnvConfig(
            config_hash=f"hash-{uuid4().hex}",
            config={"game": {"num_agents": num_agents, "map_builder": {"seed": 0}}},
            name=f"v2-env-{uuid4().hex[:8]}",
            compat_version=get_compat_version(),
            num_agents=num_agents,
        )
        session.add(env_config)
        await session.commit()
        return str(env_config.id)


def _among_them_coworld_manifest(player_count: int = 8) -> dict[str, Any]:
    game_config = {
        "seed": 679961,
        "minPlayers": player_count,
        "imposterCount": 2,
        "autoImposterCount": False,
        "tasksPerPlayer": 8,
        "startWaitTicks": 120,
        "roleRevealTicks": 120,
        "gameOverTicks": 360,
        "maxTicks": 10000,
        "maxGames": 1,
        "voteTimerTicks": 6000,
        "showTaskArrows": True,
        "showTaskBubbles": True,
        "showPlayerLabels": True,
    }
    properties = {
        "tokens": {
            "type": "array",
            "minItems": player_count,
            "maxItems": player_count,
            "items": {"type": "string", "minLength": 1},
        },
        "seed": {"type": "integer"},
        "minPlayers": {"type": "integer"},
        "imposterCount": {"type": "integer"},
        "autoImposterCount": {"type": "boolean"},
        "tasksPerPlayer": {"type": "integer"},
        "startWaitTicks": {"type": "integer"},
        "roleRevealTicks": {"type": "integer"},
        "gameOverTicks": {"type": "integer"},
        "maxTicks": {"type": "integer"},
        "maxGames": {"type": "integer"},
        "voteTimerTicks": {"type": "integer"},
        "showTaskArrows": {"type": "boolean"},
        "showTaskBubbles": {"type": "boolean"},
        "showPlayerLabels": {"type": "boolean"},
    }
    return {
        "game": {
            "name": "among_them",
            "version": "0.1.0",
            "description": "Among Them Coworld social deduction tournament.",
            "owner": "cogames@softmax.com",
            "runnable": {"type": "game", "image": "amongthem-game:latest"},
            "config_schema": {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "additionalProperties": False,
                "required": ["tokens"],
                "properties": properties,
            },
            "results_schema": {},
            "protocols": {
                "player": {"type": "uri", "value": "https://example.com/player.md"},
                "global": {"type": "uri", "value": "https://example.com/global.md"},
            },
        },
        "player": [
            {
                "id": "baseline",
                "name": "Baseline",
                "type": "player",
                "image": "amongthem-player:latest",
                "description": "Baseline player",
            }
        ],
        "variants": [
            {
                "id": "default",
                "name": "Default",
                "game_config": game_config,
                "description": f"{player_count}-player Among Them tournament episode.",
            },
        ],
        "certification": {
            "game_config": game_config,
            "players": [{"player_id": "baseline"} for _ in range(player_count)],
        },
    }


async def _insert_among_them_seed_coworld(player_count: int = 8) -> str:
    async with db_session() as session:
        coworld = Coworld(
            user_id="debug_user_id",
            name="among_them",
            version="0.1.0",
            canonical=True,
            manifest=_among_them_coworld_manifest(player_count=player_count),
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
        )
        session.add(coworld)
        await session.flush()
        coworld_id = str(coworld.coworld_id)
        await session.commit()
    return coworld_id


def _cogs_vs_clips_coworld_manifest() -> dict[str, Any]:
    return json.loads(CVC_COWORLD_MANIFEST_PATH.read_text())


def _cogs_vs_clips_daily_game_config() -> dict[str, Any]:
    manifest = _cogs_vs_clips_coworld_manifest()
    variant = next(variant for variant in manifest["variants"] if variant["id"] == "machina-1-daily")
    return variant["game_config"]


def _stub_coworld_dispatch_artifacts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("metta.app_backend.routes.coworld_job_payloads._artifacts_registry", lambda: "registry.test")
    monkeypatch.setattr(
        "metta.app_backend.routes.coworld_job_payloads.ensure_ecr_pull_policy",
        lambda _repository: None,
    )


async def _insert_cogs_vs_clips_seed_coworld() -> str:
    manifest = _cogs_vs_clips_coworld_manifest()
    async with db_session() as session:
        coworld = Coworld(
            user_id="debug_user_id",
            name="cogs_vs_clips",
            version=manifest["game"]["version"],
            canonical=True,
            manifest=manifest,
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
        )
        session.add(coworld)
        await session.flush()
        coworld_id = str(coworld.coworld_id)
        await session.commit()
    return coworld_id


async def _create_container_image_policy_version(owner_user_id: str) -> dict[str, str]:
    async with db_session() as session:
        player = Player(owner_user_id=owner_user_id, name=f"v2-coworld-player-{uuid4().hex[:8]}", is_default=True)
        session.add(player)
        await session.flush()
        player_id = PlayerId.validate(f"{PlayerId.prefix}{player.id}")
        await session.commit()
    return await _create_container_image_policy_version_for_existing_player(owner_user_id, str(player_id))


async def _set_league_commissioner_config(league_id: str, config: dict) -> None:
    async with db_session() as session:
        league = (await session.execute(select(League).where(League.league_id == league_id))).scalar_one()
        league.commissioner_config = config
        await session.commit()


def _install_fake_episode_submitter(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _submit(request_specs: list) -> list[UUID]:
        job_ids: list[UUID] = []
        async with db_session() as session:
            for spec in request_specs:
                job_payload = JobRequestCreate(
                    job_type=spec.job_type,
                    job=spec.job,
                    idempotency_key=episode_request_idempotency_key(spec.request_id),
                ).model_dump(mode="json")["job"]
                job = JobRequest(
                    job_type=spec.job_type,
                    job=job_payload,
                    idempotency_key=episode_request_idempotency_key(spec.request_id),
                    user_id="debug_user_id",
                    status=JobStatus.dispatched,
                    dispatched_at=datetime.now(UTC),
                )
                session.add(job)
                await session.flush()
                for position, policy_version_id in enumerate(spec.job.get("policy_version_ids", [])):
                    session.add(
                        JobPolicyVersion(
                            job_id=job.id,
                            position=position,
                            policy_version_id=policy_version_id,
                        )
                    )
                job_ids.append(job.id)
            await session.commit()
        return job_ids

    monkeypatch.setattr(episode_requests_module, "submit_episode_jobs", _submit)


async def _load_submission_with_dry_run(
    submission_id: str,
) -> tuple[LeagueSubmission, PolicyPool, EpisodeRequest, JobRequest]:
    async with db_session(read_only=True) as session:
        submission = (
            await session.execute(select(LeagueSubmission).where(LeagueSubmission.submission_id == submission_id))
        ).scalar_one()
        pool = (
            await session.execute(
                select(PolicyPool)
                .where(PolicyPool.pool_type == PLACEMENT_DRY_RUN_POOL_TYPE)
                .where(PolicyPool.config["league_submission_id"].as_string() == submission_id)
                .order_by(PolicyPool.created_at.desc())
                .limit(1)
            )
        ).scalar_one()
        ep_request = (
            await session.execute(select(EpisodeRequest).where(EpisodeRequest.pool_id == pool.id))
        ).scalar_one()
        assert ep_request.job_request_id is not None
        job = await session.get(JobRequest, ep_request.job_request_id)
        assert job is not None
        return submission, pool, ep_request, job


async def _complete_submission_dry_run(submission_id: str) -> None:
    assert await run_submission_processor_once() == 1
    _, _, _, job = await _load_submission_with_dry_run(submission_id)
    async with db_session() as session:
        job_row = await session.get(JobRequest, job.id)
        assert job_row is not None
        job_row.status = JobStatus.completed
        job_row.completed_at = datetime.now(UTC)
        await session.commit()
    assert await run_submission_processor_once() == 1


async def _create_policy_version_without_player(owner_user_id: str) -> dict[str, str]:
    async with db_session() as session:
        image = ContainerImage(
            user_id=owner_user_id,
            name=f"v2-coworld-policy-{uuid4().hex[:8]}",
            version=1,
            ecr_repository=f"cogames/{uuid4().hex}/v2-coworld-policy",
            ecr_tag="v1",
            image_digest="sha256:player-digest",
            status=ContainerImageStatus.READY,
        )
        session.add(image)
        await session.flush()

        policy = Policy(name=f"v2-policy-{uuid4().hex[:8]}", user_id=owner_user_id)
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(
            policy_id=policy.id,
            version=1,
            container_image_id=image.container_image_id,
        )
        session.add(policy_version)
        await session.commit()

        return {"policy_version_id": str(policy_version.id)}


@pytest.mark.asyncio
async def test_v2_seed_does_not_create_legacy_cogs_vs_clips_leagues(stats_repo: str) -> None:  # type: ignore[unused-arg]
    await seed_v2()

    async with db_session(read_only=True) as session:
        game = (await session.execute(select(Game).where(Game.slug == "cogs-vs-clips"))).scalar_one_or_none()
        legacy_mods = (
            (
                await session.execute(
                    select(Mod).where(col(Mod.slug).in_(["cogs-vs-clips-daily", "four-score", "one-score"]))
                )
            )
            .scalars()
            .all()
        )
        legacy_leagues = (
            (
                await session.execute(
                    select(League).where(col(League.slug).in_(["cogs-vs-clips-daily", "four-score", "one-score"]))
                )
            )
            .scalars()
            .all()
        )

    assert game is None
    assert legacy_mods == []
    assert legacy_leagues == []


@pytest.mark.asyncio
async def test_v2_seed_cogs_vs_clips_coworld_daily_uses_uploaded_manifest(stats_repo: str) -> None:  # type: ignore[unused-arg]
    await seed_v2()
    coworld_id = await _insert_cogs_vs_clips_seed_coworld()

    await reconcile_seed_coworld_leagues()

    async with db_session(read_only=True) as session:
        legacy_mods = (
            (
                await session.execute(
                    select(Mod).where(col(Mod.slug).in_(["cogs-vs-clips-daily", "four-score", "one-score"]))
                )
            )
            .scalars()
            .all()
        )
        game = (await session.execute(select(Game).where(Game.slug == "cogs-vs-clips"))).scalar_one()
        mods = (await session.execute(select(Mod).where(Mod.game_id == game.id))).scalars().all()
        league = (await session.execute(select(League).where(League.slug == "cogs-vs-clips-daily"))).scalar_one()
        divisions = (await session.execute(select(Division).where(Division.league_id == league.id))).scalars().all()

    assert legacy_mods == []
    assert game.name == "Cogs vs Clips"
    assert game.coworld_name == "cogs_vs_clips"
    assert mods == []
    assert league.game_id == game.id
    assert league.mod_id is None
    assert league.public is True
    assert league.hidden is False
    assert league.commissioner_key == "auto"
    assert league.commissioner_config == {
        "default_execution_backend": "dispatch",
        "minimum_champions": 5,
        "schedule_interval_minutes": 30,
        "stages": [
            {"label": "Round", "num_episodes": 1, "min_episodes_per_entrant": 1},
        ],
    }
    assert league.rules == {
        "division_leaderboard": {
            "score": "mean_round_score",
            "rounds": "completed_round_appearances",
            "window_rounds": DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
        }
    }
    assert {division.name for division in divisions} == {"Daily"}

    async with db_session() as session:
        runtime_config = await canonical_coworld_runtime_config(session, "cogs_vs_clips")
        env_config = await session.get(MettagridEnvConfig, runtime_config.env_config_id)
        assert env_config is not None
    assert runtime_config.coworld_id == coworld_id
    assert runtime_config.game_config == _cogs_vs_clips_daily_game_config()
    assert env_config.config == {
        "coworld_id": coworld_id,
        "game_config": _cogs_vs_clips_daily_game_config(),
    }
    assert env_config.game_engine == "coworld"
    assert env_config.num_agents == 8


def test_v2_seeded_cogs_vs_clips_coworld_daily_league_schedules_coworld_dispatch_jobs(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    coworld_id = asyncio.run(_insert_cogs_vs_clips_seed_coworld())
    asyncio.run(seed_v2())
    asyncio.run(reconcile_seed_coworld_leagues())

    async def load_seeded_graph() -> dict[str, str]:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.slug == "cogs-vs-clips-daily"))).scalar_one()
            assert league.mod_id is None
            game = await session.get(Game, league.game_id)
            assert game is not None
            assert game.coworld_name == "cogs_vs_clips"
            division = (
                await session.execute(select(Division).where(Division.league_id == league.id, Division.name == "Daily"))
            ).scalar_one()
            runtime_config = await canonical_coworld_runtime_config(session, "cogs_vs_clips")
            await session.commit()
            return {
                "league_id": str(league.league_id),
                "division_id": str(division.division_id),
                "env_config_id": str(runtime_config.env_config_id),
            }

    graph = asyncio.run(load_seeded_graph())
    policy_version_ids = [
        asyncio.run(_create_container_image_policy_version(f"cogs-vs-clips-user-{owner_index}"))["policy_version_id"]
        for owner_index in range(5)
    ]

    for policy_version_id in policy_version_ids:
        membership = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership.status_code == 200, membership.text

    assert asyncio.run(run_round_runner_once()) == 1

    rounds = test_client.get(f"/v2/rounds?division_id={graph['division_id']}", headers=softmax_headers)
    assert rounds.status_code == 200, rounds.text
    round_entries = rounds.json()["entries"]
    assert len(round_entries) == 1

    async def load_created_requests_and_jobs() -> list[tuple[EpisodeRequest, JobRequest]]:
        async with db_session(read_only=True) as session:
            round_row = (
                await session.execute(select(Round).where(Round.round_id == round_entries[0]["id"]))
            ).scalar_one()
            pools = (
                (
                    await session.execute(
                        select(PolicyPool).where(PolicyPool.round_id == round_row.id).order_by(PolicyPool.pool_index)
                    )
                )
                .scalars()
                .all()
            )
            assert len(pools) == 1
            assert str(pools[0].env_config_id) == graph["env_config_id"]

            ep_requests = (
                (
                    await session.execute(
                        select(EpisodeRequest)
                        .where(EpisodeRequest.pool_id == pools[0].id)
                        .order_by(EpisodeRequest.job_index)
                    )
                )
                .scalars()
                .all()
            )
            assert len(ep_requests) == 1
            assert all(ep_request.job_request_id is not None for ep_request in ep_requests)
            job_ids = [ep_request.job_request_id for ep_request in ep_requests]
            jobs = (await session.execute(select(JobRequest).where(JobRequest.id.in_(job_ids)))).scalars().all()
            job_by_id = {job.id: job for job in jobs}
            return [(ep_request, job_by_id[ep_request.job_request_id]) for ep_request in ep_requests]

    for ep_request, job in asyncio.run(load_created_requests_and_jobs()):
        assert ep_request.job_index is not None
        expected_assignments = [(position + ep_request.job_index) % 5 for position in range(8)]
        assert job.status == JobStatus.dispatched
        assert job.job_type == JobType.coworld_episode
        assert job.idempotency_key == episode_request_idempotency_key(ep_request.id)
        assert job.job["coworld_id"] == coworld_id
        assert job.job["game_config"] == _cogs_vs_clips_daily_game_config()
        assert job.job["policy_version_ids"] == [policy_version_ids[index] for index in expected_assignments]
        assert job.job["episode_tags"] == {"pool_id": str(ep_request.pool_id)}
        assert "policy_uris" not in job.job


@pytest.mark.asyncio
async def test_v2_seed_does_not_create_legacy_among_them_bitworld_leagues(stats_repo: str) -> None:  # type: ignore[unused-arg]
    await seed_v2()

    async with db_session(read_only=True) as session:
        game = (await session.execute(select(Game).where(Game.slug == "among-them"))).scalar_one_or_none()
        mod = (await session.execute(select(Mod).where(Mod.slug == "among-them"))).scalar_one_or_none()
        daily_league = (
            await session.execute(select(League).where(League.slug == "among-them-daily"))
        ).scalar_one_or_none()
        internal_league = (
            await session.execute(select(League).where(League.slug == "among-them-internal"))
        ).scalar_one_or_none()

    assert game is None
    assert mod is None
    assert daily_league is None
    assert internal_league is None


@pytest.mark.asyncio
async def test_v2_seed_paintarena_uses_manifest_variants(stats_repo: str) -> None:  # type: ignore[unused-arg]
    manifest = {
        "game": {
            "name": "paintarena",
            "version": "0.1.0",
            "description": "Paint arena",
            "owner": "cogames@softmax.com",
            "runnable": {"type": "game", "image": "paintarena-game:latest"},
            "config_schema": {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "additionalProperties": False,
                "required": ["tokens", "width", "height", "player_names"],
                "properties": {
                    "tokens": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 2,
                        "items": {"type": "string", "minLength": 1},
                    },
                    "width": {"type": "integer"},
                    "height": {"type": "integer"},
                    "player_names": {"type": "array", "items": {"type": "string"}},
                },
            },
            "results_schema": {},
            "protocols": {
                "player": {"type": "uri", "value": "https://example.com/player.md"},
                "global": {"type": "uri", "value": "https://example.com/global.md"},
            },
        },
        "player": [
            {
                "id": "sweep",
                "name": "Sweep",
                "type": "player",
                "image": "paintarena-player:latest",
                "description": "Sweep player",
            }
        ],
        "variants": [
            {
                "id": "default",
                "name": "Default",
                "game_config": {"width": 12, "height": 8, "player_names": ["A", "B"]},
                "description": "Default arena",
            },
            {
                "id": "wide-arena",
                "name": "Wide Arena",
                "game_config": {"width": 20, "height": 8, "player_names": ["A", "B"]},
                "description": "Wide arena",
            },
        ],
        "certification": {
            "game_config": {"width": 12, "height": 8, "player_names": ["A", "B"]},
            "players": [{"player_id": "sweep"}, {"player_id": "sweep"}],
        },
    }
    old_manifest = json.loads(json.dumps(manifest))
    old_manifest["game"]["version"] = "0.0.1"
    old_manifest["variants"][0]["game_config"]["width"] = 6
    async with db_session() as session:
        session.add(
            Coworld(
                user_id="debug_user_id",
                name="paintarena",
                version="0.0.1",
                canonical=False,
                manifest=old_manifest,
                manifest_hash=f"sha256:{uuid4().hex}",
                size_bytes=1000,
                created_at=datetime.now(UTC) - timedelta(days=1),
            )
        )
        coworld = Coworld(
            user_id="debug_user_id",
            name="paintarena",
            version="0.1.0",
            canonical=True,
            manifest=manifest,
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
        )
        session.add(coworld)
        await session.flush()
        coworld_id = str(coworld.coworld_id)
        await session.commit()

    await reconcile_seed_coworld_leagues()

    async with db_session(read_only=True) as session:
        game = (await session.execute(select(Game).where(Game.slug == "paintarena"))).scalar_one()
        mod = (
            await session.execute(select(Mod).where(Mod.game_id == game.id, Mod.slug == "paintarena-variants"))
        ).scalar_one_or_none()
        league = (await session.execute(select(League).where(League.slug == "paintarena-daily"))).scalar_one()
        materialized_env_configs = (
            (
                await session.execute(
                    select(MettagridEnvConfig).where(MettagridEnvConfig.name.like("coworld_paintarena%"))
                )
            )
            .scalars()
            .all()
        )

    assert materialized_env_configs == []
    assert game.coworld_name == "paintarena"
    async with db_session() as session:
        runtime_config = await canonical_coworld_runtime_config(session, "paintarena")
        default_env_config = await session.get(MettagridEnvConfig, runtime_config.env_config_id)
        assert default_env_config is not None
        await session.commit()

    assert runtime_config.coworld_id == coworld_id
    assert runtime_config.variant_id == "default"
    assert default_env_config.config == {
        "coworld_id": coworld_id,
        "game_config": {"width": 12, "height": 8, "player_names": ["A", "B"]},
    }
    assert default_env_config.game_engine == "coworld"
    assert default_env_config.num_agents == 2
    assert mod is None
    assert league.game_id == game.id
    assert league.mod_id is None
    assert league.commissioner_config == {
        "default_execution_backend": "dispatch",
        "minimum_champions": 2,
        "schedule_interval_minutes": 30,
        "stages": [
            {"label": "Round", "num_episodes": 1, "min_episodes_per_entrant": 1},
        ],
    }
    assert league.rules == {
        "division_leaderboard": {
            "score": "mean_round_score",
            "rounds": "completed_round_appearances",
            "window_rounds": DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
        }
    }

    newer_manifest = json.loads(json.dumps(manifest))
    newer_manifest["game"]["version"] = "0.2.0"
    newer_manifest["variants"][0]["game_config"]["width"] = 30
    async with db_session() as session:
        current_canonical = (
            await session.execute(select(Coworld).where(Coworld.name == "paintarena", col(Coworld.canonical).is_(True)))
        ).scalar_one()
        current_canonical.canonical = False
        newer_coworld = Coworld(
            user_id="debug_user_id",
            name="paintarena",
            version="0.2.0",
            canonical=True,
            manifest=newer_manifest,
            manifest_hash=f"sha256:{uuid4().hex}",
            size_bytes=1000,
            created_at=datetime.now(UTC) + timedelta(seconds=1),
        )
        session.add(newer_coworld)
        await session.flush()
        newer_coworld_id = str(newer_coworld.coworld_id)
        await session.commit()

    async with db_session() as session:
        updated_runtime_config = await canonical_coworld_runtime_config(session, "paintarena")
        updated_default = await session.get(MettagridEnvConfig, updated_runtime_config.env_config_id)
        assert updated_default is not None
        updated_league = (await session.execute(select(League).where(League.slug == "paintarena-daily"))).scalar_one()
        await session.commit()

    assert updated_runtime_config.env_config_id != runtime_config.env_config_id
    assert updated_runtime_config.variant_id == "default"
    assert updated_default.config == {
        "coworld_id": newer_coworld_id,
        "game_config": {"width": 30, "height": 8, "player_names": ["A", "B"]},
    }
    assert updated_league.commissioner_config == league.commissioner_config


@pytest.mark.asyncio
async def test_v2_seed_replaces_legacy_among_them_daily_league_with_coworld(stats_repo: str) -> None:  # type: ignore[unused-arg]
    player_count = 8
    await seed_v2()
    coworld_id = await _insert_among_them_seed_coworld(player_count=player_count)
    legacy_policy = await _create_policy_version("legacy-among-them-user")

    async with db_session() as session:
        game = Game(
            name="Among Them",
            slug="among-them",
            description="Legacy BitWorld Among Them game.",
            owner_user_id="system",
        )
        session.add(game)
        await session.flush()
        mod = Mod(
            game_id=game.id,
            name="Among Them",
            slug="among-them",
            description="Legacy BitWorld Among Them mod.",
            owner_user_id="system",
        )
        session.add(mod)
        bitworld_config = {
            "game_engine": "bitworld",
            "game_name": "among_them",
            "label": "bitworld_among_them",
            "seed": 0,
            "num_players": player_count,
            "server_config": {"imposterCount": 2},
        }
        bitworld_env_config = MettagridEnvConfig(
            config_hash=hashlib.sha256(json.dumps(bitworld_config, sort_keys=True).encode()).hexdigest(),
            config=bitworld_config,
            game_engine="bitworld",
            name="bitworld_among_them_8p_2imposters",
            compat_version=get_compat_version(),
            num_agents=player_count,
        )
        session.add(bitworld_env_config)
        await session.flush()
        session.add(ModEnvConfig(mod_id=mod.id, env_config_id=bitworld_env_config.id))
        legacy_league = League(
            game_id=game.id,
            mod_id=mod.id,
            name="Among Them Daily",
            slug="among-them-daily",
            description="Legacy BitWorld Among Them daily.",
            commissioner_key="auto",
            public=True,
            commissioner_config={
                "default_mod_id": str(mod.mod_id),
                "default_env_config_id": str(bitworld_env_config.id),
                "default_execution_backend": "dispatch",
                "minimum_champions": player_count,
            },
            rules={"division_leaderboard": {"score": "old_score"}},
        )
        session.add(legacy_league)
        await session.flush()
        legacy_league_id = legacy_league.id
        legacy_division = Division(
            league_id=legacy_league.id,
            name="Daily",
            level=1,
            description="Legacy daily division",
        )
        session.add(legacy_division)
        await session.flush()
        legacy_membership = LeaguePolicyMembership(
            league_id=legacy_league.id,
            division_id=legacy_division.id,
            policy_version_id=UUID(legacy_policy["policy_version_id"]),
            player_id=PlayerId.validate(legacy_policy["player_id"]),
            is_champion=True,
        )
        session.add(legacy_membership)
        await session.flush()
        legacy_membership_id = legacy_membership.id
        await session.commit()

    await reconcile_seed_coworld_leagues()

    async with db_session(read_only=True) as session:
        game = (await session.execute(select(Game).where(Game.slug == "among-them"))).scalar_one()
        mod = (
            await session.execute(select(Mod).where(Mod.game_id == game.id, Mod.slug == "among-them"))
        ).scalar_one_or_none()
        internal_league = (
            await session.execute(select(League).where(League.slug == "among-them-internal"))
        ).scalar_one_or_none()
        league = (await session.execute(select(League).where(League.slug == "among-them-daily"))).scalar_one()
        divisions = (await session.execute(select(Division).where(Division.league_id == league.id))).scalars().all()
        membership = await session.get(LeaguePolicyMembership, legacy_membership_id)

    assert game.name == "Among Them"
    assert game.coworld_name == "among_them"
    assert mod is None
    assert internal_league is None
    assert league.id == legacy_league_id
    assert league.game_id == game.id
    assert league.mod_id is None
    assert league.public is True
    assert league.hidden is False
    assert league.commissioner_key == "among_them"
    assert membership is not None
    assert membership.is_active is False
    assert membership.end_time is not None
    assert league.commissioner_config == {
        "default_execution_backend": "dispatch",
        "minimum_champions": player_count,
        "schedule_interval_minutes": 10,
        "stages": [
            {"label": "Role-balanced round", "num_episodes": 32, "min_episodes_per_entrant": 32},
        ],
    }
    assert league.rules == {
        "division_leaderboard": {
            "score": "among_them_role_win_rate",
            "rounds": "completed_round_appearances",
            "window_rounds": DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
        }
    }
    assert {division.name for division in divisions} == {"Daily"}
    async with db_session() as session:
        runtime_config = await canonical_coworld_runtime_config(session, "among_them")
        coworld_env_config = await session.get(MettagridEnvConfig, runtime_config.env_config_id)
        assert coworld_env_config is not None
        await session.commit()
    assert runtime_config.coworld_id == coworld_id
    assert coworld_env_config.config == {
        "coworld_id": coworld_id,
        "game_config": _among_them_coworld_manifest()["variants"][0]["game_config"],
    }
    assert coworld_env_config.game_engine == "coworld"
    assert coworld_env_config.num_agents == player_count


@pytest.mark.asyncio
async def test_v2_seeded_among_them_uses_manifest_token_count(stats_repo: str) -> None:  # type: ignore[unused-arg]
    player_count = 6
    await seed_v2()
    await _insert_among_them_seed_coworld(player_count=player_count)
    await reconcile_seed_coworld_leagues()

    async with db_session() as session:
        league = (await session.execute(select(League).where(League.slug == "among-them-daily"))).scalar_one()
        runtime_config = await canonical_coworld_runtime_config(session, "among_them")
        coworld_env_config = await session.get(MettagridEnvConfig, runtime_config.env_config_id)
        assert coworld_env_config is not None
        await session.commit()

    assert league.commissioner_config == {
        "default_execution_backend": "dispatch",
        "minimum_champions": player_count,
        "schedule_interval_minutes": 10,
        "stages": [
            {"label": "Role-balanced round", "num_episodes": 32, "min_episodes_per_entrant": 32},
        ],
    }
    assert runtime_config.num_agents == player_count
    assert coworld_env_config.num_agents == player_count


def test_v2_seeded_among_them_daily_league_schedules_coworld_dispatch_jobs(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    manifest = _among_them_coworld_manifest()
    player_count = manifest["game"]["config_schema"]["properties"]["tokens"]["minItems"]
    coworld_id = asyncio.run(_insert_among_them_seed_coworld(player_count=player_count))
    asyncio.run(seed_v2())
    asyncio.run(reconcile_seed_coworld_leagues())

    async def load_seeded_graph() -> dict[str, str]:
        async with db_session() as session:
            game = (await session.execute(select(Game).where(Game.slug == "among-them"))).scalar_one()
            mod = (
                await session.execute(select(Mod).where(Mod.game_id == game.id, Mod.slug == "among-them"))
            ).scalar_one_or_none()
            league = (await session.execute(select(League).where(League.slug == "among-them-daily"))).scalar_one()
            assert league.mod_id is None
            assert game.coworld_name == "among_them"
            division = (
                await session.execute(select(Division).where(Division.league_id == league.id, Division.name == "Daily"))
            ).scalar_one()
            runtime_config = await canonical_coworld_runtime_config(session, "among_them")
            await session.commit()
            assert mod is None
            return {
                "league_id": str(league.league_id),
                "division_id": str(division.division_id),
                "env_config_id": str(runtime_config.env_config_id),
            }

    graph = asyncio.run(load_seeded_graph())
    policy_version_ids = [
        asyncio.run(_create_container_image_policy_version(f"among-them-user-{owner_index}"))["policy_version_id"]
        for owner_index in range(player_count)
    ]

    for policy_version_id in policy_version_ids:
        membership = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership.status_code == 200, membership.text

    assert asyncio.run(run_round_runner_once()) == 1

    rounds = test_client.get(f"/v2/rounds?division_id={graph['division_id']}", headers=softmax_headers)
    assert rounds.status_code == 200, rounds.text
    round_entries = rounds.json()["entries"]
    assert len(round_entries) == 1

    detail = test_client.get(f"/v2/rounds/{round_entries[0]['id']}", headers=softmax_headers)
    assert detail.status_code == 200, detail.text
    round_detail = detail.json()
    assert round_detail["status"] == "running"
    assert len(round_detail["pools"]) == 1
    assert round_detail["pools"][0]["config"]["min_episodes_per_entrant"] == 32
    assert round_detail["pools"][0]["config"]["top_k"] is None

    async def load_created_requests_and_jobs() -> list[tuple[EpisodeRequest, JobRequest]]:
        async with db_session(read_only=True) as session:
            round_row = (
                await session.execute(select(Round).where(Round.round_id == round_entries[0]["id"]))
            ).scalar_one()
            pools = (
                (
                    await session.execute(
                        select(PolicyPool).where(PolicyPool.round_id == round_row.id).order_by(PolicyPool.pool_index)
                    )
                )
                .scalars()
                .all()
            )
            assert len(pools) == 1
            assert str(pools[0].env_config_id) == graph["env_config_id"]

            ep_requests = (
                (
                    await session.execute(
                        select(EpisodeRequest)
                        .where(EpisodeRequest.pool_id == pools[0].id)
                        .order_by(EpisodeRequest.job_index)
                    )
                )
                .scalars()
                .all()
            )
            assert len(ep_requests) == 32
            assert all(ep_request.job_request_id is not None for ep_request in ep_requests)
            job_ids = [ep_request.job_request_id for ep_request in ep_requests]
            jobs = (await session.execute(select(JobRequest).where(JobRequest.id.in_(job_ids)))).scalars().all()
            job_by_id = {job.id: job for job in jobs}
            return [(ep_request, job_by_id[ep_request.job_request_id]) for ep_request in ep_requests]

    for ep_request, job in asyncio.run(load_created_requests_and_jobs()):
        assert ep_request.job_index is not None
        expected_assignments = [(position + ep_request.job_index) % player_count for position in range(player_count)]
        assert job.status == JobStatus.dispatched
        assert job.job_type == JobType.coworld_episode
        assert job.idempotency_key == episode_request_idempotency_key(ep_request.id)
        assert job.job["coworld_id"] == coworld_id
        assert job.job["game_config"] == manifest["variants"][0]["game_config"]
        assert job.job["policy_version_ids"] == [policy_version_ids[index] for index in expected_assignments]
        assert job.job["episode_tags"] == {"pool_id": str(ep_request.pool_id)}
        assert "policy_uris" not in job.job


def test_v2_external_users_only_see_public_league_uploads(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    public_graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"], " Public")
    private_graph = _create_core_graph(
        test_client, softmax_headers, seeded_v2_dependencies["env_config_id"], " Private"
    )
    asyncio.run(_set_league_public(public_graph["league_id"], True))
    duplicate_public_league = test_client.post(
        "/v2/leagues",
        headers=softmax_headers,
        json={
            "game_id": public_graph["game_id"],
            "name": "Arena League Public Duplicate",
            "commissioner_key": "manual",
        },
    )
    assert duplicate_public_league.status_code == 200, duplicate_public_league.text
    asyncio.run(_set_league_public(duplicate_public_league.json()["id"], True))

    private_policy = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )

    public_submission = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": public_graph["league_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert public_submission.status_code == 200, public_submission.text
    assert asyncio.run(run_submission_processor_once()) == 1
    _, _, _, public_job = asyncio.run(_load_submission_with_dry_run(public_submission.json()["id"]))

    async def complete_public_dry_run() -> None:
        async with db_session() as session:
            job_row = await session.get(JobRequest, public_job.id)
            assert job_row is not None
            job_row.status = JobStatus.completed
            job_row.completed_at = datetime.now(UTC)
            await session.commit()

    asyncio.run(complete_public_dry_run())
    assert asyncio.run(run_submission_processor_once()) == 1

    private_submission = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": private_graph["league_id"],
            "policy_version_id": private_policy["policy_version_id"],
            "player_id": private_policy["player_id"],
        },
    )
    assert private_submission.status_code == 200, private_submission.text

    external_headers = get_user_headers(
        AuthContext(id="debug_user_id", email="external@example.com", is_softmax_team_member=False)
    )
    hidden_policy = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )
    hidden_submission = test_client.post(
        "/v2/league-submissions",
        headers=external_headers,
        json={
            "league_id": private_graph["league_id"],
            "policy_version_id": hidden_policy["policy_version_id"],
            "player_id": hidden_policy["player_id"],
        },
    )
    assert hidden_submission.status_code == 404, hidden_submission.text

    leagues_response = test_client.get("/v2/leagues", headers=external_headers)
    assert leagues_response.status_code == 200, leagues_response.text
    assert {league["id"] for league in leagues_response.json()} == {
        public_graph["league_id"],
        duplicate_public_league.json()["id"],
    }

    games_response = test_client.get("/v2/games", headers=external_headers)
    assert games_response.status_code == 200, games_response.text
    assert {game["id"] for game in games_response.json()} == {public_graph["game_id"]}

    game_response = test_client.get(f"/v2/games/{public_graph['game_id']}", headers=external_headers)
    assert game_response.status_code == 200, game_response.text
    assert game_response.json()["id"] == public_graph["game_id"]

    divisions_response = test_client.get("/v2/divisions", headers=external_headers)
    assert divisions_response.status_code == 200, divisions_response.text
    assert {division["id"] for division in divisions_response.json()} == {public_graph["division_id"]}

    submissions_response = test_client.get("/v2/league-submissions", headers=external_headers)
    assert submissions_response.status_code == 200, submissions_response.text
    assert {submission["league"]["id"] for submission in submissions_response.json()} == {public_graph["league_id"]}

    memberships_response = test_client.get("/v2/league-policy-memberships", headers=external_headers)
    assert memberships_response.status_code == 200, memberships_response.text
    assert {membership["league"]["id"] for membership in memberships_response.json()} == {public_graph["league_id"]}

    for path in (
        "/v2/competition-events?audience=public&limit=50",
        "/v2/rounds?limit=200",
        "/v2/pools?limit=200",
        "/v2/episode-requests?limit=200",
    ):
        response = test_client.get(path, headers=external_headers)
        assert response.status_code == 200, response.text


def test_v2_episode_job_spec_uses_coworld_runtime_payload() -> None:
    policy_version_ids = [uuid4(), uuid4(), uuid4(), uuid4()]
    game_config = {"num_agents": 4}

    job_spec = build_coworld_episode_job_spec(
        coworld_id="cow_test",
        game_config=game_config,
        policy_version_ids=policy_version_ids,
        assignments=[1, 3, 1, 3],
        episode_tags={},
    )

    assert job_spec["coworld_id"] == "cow_test"
    assert job_spec["game_config"] == game_config
    assert job_spec["policy_version_ids"] == [
        str(policy_version_ids[1]),
        str(policy_version_ids[3]),
        str(policy_version_ids[1]),
        str(policy_version_ids[3]),
    ]
    assert "assignments" not in job_spec


def test_v2_episode_job_spec_keeps_idempotency_out_of_runner_payload() -> None:
    episode_request_id = uuid4()

    job_spec = build_coworld_episode_job_spec(
        coworld_id="cow_test",
        game_config={"num_agents": 1},
        policy_version_ids=[uuid4()],
        assignments=[0],
        episode_tags={"episode_request_id": str(episode_request_id)},
    )

    assert job_spec["episode_tags"]["episode_request_id"] == str(episode_request_id)
    assert "idempotency_key" not in job_spec


def test_v2_episode_request_row_exposes_coworld_id() -> None:
    coworld_id = f"cow_{uuid4()}"
    ep_request = EpisodeRequest(
        episode_request_id=EpisodeRequestId.validate(f"ereq_{uuid4()}"),
        coworld_id=coworld_id,
        game_config={},
        requester_user_id="debug_user_id",
        assignments=[0],
        seed=17,
    )

    row = V2EpisodeRequestRow.from_models(
        ep_request=ep_request,
        mod=None,
        env_config=None,
        pool=None,
        runtime=None,
        participants=[],
    )

    assert row.coworld_id == coworld_id


def test_v2_coworld_episode_requests_dispatch_coworld_jobs(
    monkeypatch: pytest.MonkeyPatch,
    seeded_v2_dependencies: dict[str, str],
) -> None:
    created_jobs: list[JobRequestCreate] = []
    created_job_id = uuid4()

    class FakeStatsClient:
        def __init__(self, *_args, **_kwargs):
            pass

        def create_jobs(self, jobs: list[JobRequestCreate]) -> list[UUID]:
            created_jobs.extend(jobs)
            return [created_job_id]

        def close(self) -> None:
            pass

    monkeypatch.setattr(episode_requests_module, "StatsClient", FakeStatsClient)

    async def setup_coworld_episode_request() -> UUID:
        async with db_session() as session:
            game = Game(
                name=f"Coworld Game {uuid4().hex}",
                slug=f"coworld-game-{uuid4().hex}",
                owner_user_id="debug_user_id",
            )
            session.add(game)
            await session.flush()

            mod = Mod(
                game_id=game.id,
                name=f"Coworld Mod {uuid4().hex}",
                slug=f"coworld-mod-{uuid4().hex}",
                owner_user_id="debug_user_id",
            )
            session.add(mod)
            await session.flush()

            env_config = MettagridEnvConfig(
                config_hash=f"coworld-{uuid4().hex}",
                config={
                    "coworld_id": f"cow_{uuid4()}",
                    "game_config": {"width": 12, "height": 8, "players": [{"name": "A"}, {"name": "B"}]},
                },
                game_engine="coworld",
                name=f"coworld-env-{uuid4().hex}",
                compat_version=get_compat_version(),
                num_agents=2,
            )
            session.add(env_config)
            await session.flush()
            session.add(ModEnvConfig(mod_id=mod.id, env_config_id=env_config.id))

            ep_request = EpisodeRequest(
                mod_id=mod.id,
                env_config_id=env_config.id,
                coworld_id=env_config.config["coworld_id"],
                game_config=env_config.config["game_config"],
                requester_user_id="debug_user_id",
                assignments=[0, 0],
                seed=17,
                episode_tags={"source": "v2-test"},
            )
            session.add(ep_request)
            await session.flush()
            session.add(
                JobRequest(
                    id=created_job_id,
                    job_type=JobType.coworld_episode,
                    job={"placeholder": True},
                    user_id="debug_user_id",
                )
            )
            session.add(
                EpisodeRequestPolicy(
                    episode_request_id=ep_request.id,
                    position=0,
                    policy_version_id=UUID(seeded_v2_dependencies["policy_version_id"]),
                )
            )
            await session.commit()
            return ep_request.id

    ep_request_id = asyncio.run(setup_coworld_episode_request())
    asyncio.run(dispatch_episode_requests([ep_request_id]))

    assert len(created_jobs) == 1
    created_job = created_jobs[0]
    policy_version_id = UUID(seeded_v2_dependencies["policy_version_id"])
    assert created_job.job_type == JobType.coworld_episode
    assert created_job.idempotency_key == episode_request_idempotency_key(ep_request_id)
    assert created_job.job["policy_version_ids"] == [str(policy_version_id), str(policy_version_id)]
    assert created_job.job["game_config"] == {"width": 12, "height": 8, "players": [{"name": "A"}, {"name": "B"}]}
    assert created_job.job["episode_tags"] == {"source": "v2-test"}
    assert "policy_uris" not in created_job.job

    async def load_job_request_id() -> UUID | None:
        async with db_session(read_only=True) as session:
            ep_request = await session.get(EpisodeRequest, ep_request_id)
            assert ep_request is not None
            return ep_request.job_request_id

    assert asyncio.run(load_job_request_id()) == created_job_id


async def _get_policy_version_player_id(policy_version_id: str) -> str | None:
    async with db_session(read_only=True) as session:
        pv = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.id == UUID(policy_version_id)))
        ).scalar_one()
        return None if pv.player_id is None else str(pv.player_id)


async def _get_player_owner_user_id(player_id: str) -> str:
    async with db_session(read_only=True) as session:
        player = (
            await session.execute(select(Player).where(Player.player_id == PlayerId.validate(player_id)))
        ).scalar_one()
        return player.owner_user_id


def test_v2_read_routes_allow_external_users_without_row_counts(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    regular_headers: dict[str, str],
) -> None:
    response = test_client.get("/v2/schema", headers=regular_headers)
    assert response.status_code == 200
    tables = response.json()["tables"]
    assert all(table["row_count"] is None for table in tables)

    response = test_client.get("/v2/schema?include_counts=true", headers=regular_headers)
    assert response.status_code == 200
    tables = response.json()["tables"]
    assert all(table["row_count"] is None for table in tables)

    response = test_client.get("/v2/schema", headers=softmax_headers)
    assert response.status_code == 200
    tables = response.json()["tables"]
    table_names = {table["name"] for table in tables}
    assert "games" in table_names
    assert "competition_events" in table_names
    assert "players" in table_names
    assert all(table["row_count"] is None for table in tables)

    response = test_client.get("/v2/schema?include_counts=true", headers=softmax_headers)
    assert response.status_code == 200
    tables = response.json()["tables"]
    assert all(isinstance(table["row_count"], int) for table in tables)


def test_v2_core_entities_use_prefixed_ids(
    test_app: FastAPI,
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    public_paths = test_app.openapi()["paths"]
    internal_paths = get_openapi(title=test_app.title, version=test_app.version, routes=test_app.routes)["paths"]

    assert "/v2/games" not in public_paths
    assert "/v2/games" in internal_paths

    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    assert graph["game_id"].startswith("game_")
    assert graph["league_id"].startswith("league_")
    assert graph["division_id"].startswith("div_")

    game_response = test_client.get(f"/v2/games/{graph['game_id']}", headers=softmax_headers)
    assert game_response.status_code == 200
    assert game_response.json()["id"] == graph["game_id"]

    divisions_response = test_client.get(f"/v2/divisions?league_id={graph['league_id']}", headers=softmax_headers)
    assert divisions_response.status_code == 200
    assert [division["id"] for division in divisions_response.json()] == [graph["division_id"]]

    policy_versions_response = test_client.get("/v2/policy-versions", headers=softmax_headers)
    assert policy_versions_response.status_code == 200
    assert any(
        policy_version["policy_version_id"] == seeded_v2_dependencies["policy_version_id"]
        and policy_version["player_id"] == seeded_v2_dependencies["player_id"]
        for policy_version in policy_versions_response.json()
    )


def test_v2_player_auth_reads_public_catalog_and_scopes_policy_versions(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    other_policy = asyncio.run(_create_policy_version("debug_user_id"))
    player_headers = _login_player_headers(test_client, softmax_headers, seeded_v2_dependencies["player_id"])

    game_response = test_client.get(f"/v2/games/{graph['game_id']}", headers=player_headers)
    assert game_response.status_code == 200, game_response.text
    assert game_response.json()["id"] == graph["game_id"]

    policy_versions_response = test_client.get("/v2/policy-versions", headers=player_headers)
    assert policy_versions_response.status_code == 200, policy_versions_response.text
    policy_version_ids = {policy_version["policy_version_id"] for policy_version in policy_versions_response.json()}
    assert seeded_v2_dependencies["policy_version_id"] in policy_version_ids
    assert other_policy["policy_version_id"] not in policy_version_ids


def test_v2_user_auth_reads_public_catalog_and_scopes_policy_versions(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    regular_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    own_policy = asyncio.run(_create_policy_version("regular@example.com"))
    other_policy = asyncio.run(_create_policy_version("debug_user_id"))

    game_response = test_client.get(f"/v2/games/{graph['game_id']}", headers=regular_headers)
    assert game_response.status_code == 200, game_response.text
    assert game_response.json()["id"] == graph["game_id"]

    policy_versions_response = test_client.get("/v2/policy-versions", headers=regular_headers)
    assert policy_versions_response.status_code == 200, policy_versions_response.text
    policy_version_ids = {policy_version["policy_version_id"] for policy_version in policy_versions_response.json()}
    assert own_policy["policy_version_id"] in policy_version_ids
    assert other_policy["policy_version_id"] not in policy_version_ids


def test_v2_league_visibility_flags_control_list_and_detail_access(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    public_league = test_client.post(
        "/v2/leagues",
        headers=softmax_headers,
        json={
            "game_id": graph["game_id"],
            "name": "Public API League",
            "commissioner_key": "manual",
            "public": True,
        },
    )
    assert public_league.status_code == 200, public_league.text
    assert public_league.json()["public"] is True
    assert public_league.json()["hidden"] is False

    hidden_league = test_client.post(
        "/v2/leagues",
        headers=softmax_headers,
        json={
            "game_id": graph["game_id"],
            "name": "Hidden API League",
            "commissioner_key": "manual",
            "public": True,
            "hidden": True,
        },
    )
    assert hidden_league.status_code == 200, hidden_league.text
    assert hidden_league.json()["public"] is True
    assert hidden_league.json()["hidden"] is True

    listed_leagues = test_client.get("/v2/leagues", headers=softmax_headers)
    assert listed_leagues.status_code == 200, listed_leagues.text
    listed_ids = {league["id"] for league in listed_leagues.json()}
    assert public_league.json()["id"] in listed_ids
    assert hidden_league.json()["id"] not in listed_ids

    hidden_detail = test_client.get(f"/v2/leagues/{hidden_league.json()['id']}", headers=softmax_headers)
    assert hidden_detail.status_code == 200, hidden_detail.text
    assert hidden_detail.json()["id"] == hidden_league.json()["id"]

    visibility = test_client.post(
        f"/v2/leagues/{hidden_league.json()['id']}/visibility",
        headers=softmax_headers,
        json={"public": False, "hidden": False},
    )
    assert visibility.status_code == 200, visibility.text
    assert visibility.json() == {"public": False, "hidden": False}

    updated_visibility = test_client.get(
        f"/v2/leagues/{hidden_league.json()['id']}/visibility",
        headers=softmax_headers,
    )
    assert updated_visibility.status_code == 200, updated_visibility.text
    assert updated_visibility.json() == {"public": False, "hidden": False}


def test_v2_league_policy_membership_and_episode_request_flow(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
        default_env_config=False,
    )

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
            "notes": "seed submission",
        },
    )
    assert submission_response.status_code == 200, submission_response.text
    submission = submission_response.json()
    assert submission["id"].startswith("sub_")
    assert submission["status"] == "pending"
    assert submission["player"]["id"] == seeded_v2_dependencies["player_id"]
    assert submission["league_policy_membership_id"] is None

    asyncio.run(_complete_submission_dry_run(submission["id"]))
    submissions_response = test_client.get(
        f"/v2/league-submissions?league_id={graph['league_id']}",
        headers=softmax_headers,
    )
    assert submissions_response.status_code == 200, submissions_response.text
    submission = next(row for row in submissions_response.json() if row["id"] == submission["id"])
    assert submission["status"] == "placed"
    assert submission["league_policy_membership_id"].startswith("lpm_")

    memberships_response = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships_response.status_code == 200
    membership = memberships_response.json()[0]
    assert membership["id"] == submission["league_policy_membership_id"]
    assert membership["is_champion"] is True
    assert membership["start_time"] is not None
    assert membership["end_time"] is None

    other_policy = asyncio.run(_create_policy_version("other_user_id"))
    other_membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": other_policy["policy_version_id"],
        },
    )
    assert other_membership_response.status_code == 200, other_membership_response.text
    other_membership = other_membership_response.json()

    my_submissions_response = test_client.get(
        "/v2/league-submissions?mine=true&limit=200",
        headers=softmax_headers,
    )
    assert my_submissions_response.status_code == 200, my_submissions_response.text
    assert submission["id"] in {row["id"] for row in my_submissions_response.json()}

    my_memberships_response = test_client.get(
        "/v2/league-policy-memberships?mine=true&limit=200",
        headers=softmax_headers,
    )
    assert my_memberships_response.status_code == 200, my_memberships_response.text
    my_membership_ids = {row["id"] for row in my_memberships_response.json()}
    assert membership["id"] in my_membership_ids
    assert other_membership["id"] not in my_membership_ids

    episode_request_response = test_client.post(
        "/v2/episode-requests",
        headers=softmax_headers,
        json={
            "policy_version_ids": [seeded_v2_dependencies["policy_version_id"]],
            "requested_seed": 42,
            "num_episodes": 3,
            "max_steps": 500,
            "notes": "episode run",
        },
    )
    assert episode_request_response.status_code == 405, episode_request_response.text

    listed_response = test_client.get("/v2/episode-requests", headers=softmax_headers)
    assert listed_response.status_code == 200, listed_response.text
    assert listed_response.json() == []


def test_v2_episode_request_reads_preserve_poolless_historical_requests(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    regular_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    policy = asyncio.run(_create_policy_version("regular@example.com"))

    async def create_poolless_request() -> str:
        async with db_session() as session:
            mod = (await session.execute(select(Mod).where(Mod.mod_id == graph["mod_id"]))).scalar_one()
            ep_request = EpisodeRequest(
                mod_id=mod.id,
                env_config_id=UUID(seeded_v2_dependencies["env_config_id"]),
                requester_user_id="regular@example.com",
                assignments=[0],
                seed=42,
            )
            session.add(ep_request)
            await session.flush()
            session.add(
                EpisodeRequestPolicy(
                    episode_request_id=ep_request.id,
                    position=0,
                    policy_version_id=UUID(policy["policy_version_id"]),
                )
            )
            episode_request_id = str(ep_request.episode_request_id)
            await session.commit()
            return episode_request_id

    episode_request_id = asyncio.run(create_poolless_request())

    listed_response = test_client.get("/v2/episode-requests", headers=regular_headers)
    assert listed_response.status_code == 200, listed_response.text
    rows = listed_response.json()
    assert [row["id"] for row in rows] == [episode_request_id]
    assert rows[0]["pool_id"] is None
    assert rows[0]["requester_user_id"] == "regular@example.com"

    detail_response = test_client.get(f"/v2/episode-requests/{episode_request_id}", headers=regular_headers)
    assert detail_response.status_code == 200, detail_response.text
    assert detail_response.json()["id"] == episode_request_id


def test_v2_league_policy_membership_writes_reject_non_coworld_league(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    second_policy = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )

    async def create_legacy_membership() -> dict[str, str]:
        async with db_session() as session:
            game = Game(
                name=f"Legacy Game {uuid4().hex}",
                slug=f"legacy-game-{uuid4().hex}",
                owner_user_id="debug_user_id",
            )
            session.add(game)
            await session.flush()
            mod = Mod(
                game_id=game.id,
                name=f"Legacy Mod {uuid4().hex}",
                slug=f"legacy-mod-{uuid4().hex}",
                owner_user_id="debug_user_id",
            )
            session.add(mod)
            await session.flush()
            league = League(
                game_id=game.id,
                mod_id=mod.id,
                name=f"Legacy League {uuid4().hex}",
                slug=f"legacy-league-{uuid4().hex}",
                commissioner_key="manual",
                public=True,
            )
            session.add(league)
            await session.flush()
            division = Division(
                league_id=league.id,
                name="Legacy Division",
                level=1,
            )
            session.add(division)
            await session.flush()
            membership = LeaguePolicyMembership(
                league_id=league.id,
                division_id=division.id,
                policy_version_id=UUID(seeded_v2_dependencies["policy_version_id"]),
                player_id=PlayerId.validate(seeded_v2_dependencies["player_id"]),
                is_champion=True,
            )
            session.add(membership)
            await session.flush()
            ids = {
                "league_id": str(league.league_id),
                "division_id": str(division.division_id),
                "membership_id": str(membership.league_policy_membership_id),
            }
            await session.commit()
            return ids

    legacy = asyncio.run(create_legacy_membership())

    create_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": legacy["league_id"],
            "division_id": legacy["division_id"],
            "policy_version_id": second_policy["policy_version_id"],
        },
    )
    assert create_response.status_code == 400, create_response.text
    assert "not Coworld-backed" in create_response.json()["detail"]

    update_response = test_client.patch(
        f"/v2/league-policy-memberships/{legacy['membership_id']}",
        headers=softmax_headers,
        json={"is_champion": False},
    )
    assert update_response.status_code == 400, update_response.text
    assert "not Coworld-backed" in update_response.json()["detail"]


def test_v2_player_auth_submits_and_scopes_episode_requests(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    other_policy = asyncio.run(_create_policy_version("debug_user_id"))
    player_headers = _login_player_headers(test_client, softmax_headers, seeded_v2_dependencies["player_id"])

    own_response = test_client.post(
        "/v2/episode-requests",
        headers=player_headers,
        json={
            "policy_version_ids": [seeded_v2_dependencies["policy_version_id"]],
            "requested_seed": 42,
        },
    )
    assert own_response.status_code == 405, own_response.text

    mismatched_response = test_client.post(
        "/v2/episode-requests",
        headers=player_headers,
        json={
            "policy_version_ids": [other_policy["policy_version_id"]],
            "requested_seed": 43,
        },
    )
    assert mismatched_response.status_code == 405, mismatched_response.text

    other_response = test_client.post(
        "/v2/episode-requests",
        headers=softmax_headers,
        json={
            "policy_version_ids": [other_policy["policy_version_id"]],
            "requested_seed": 44,
        },
    )
    assert other_response.status_code == 405, other_response.text

    listed_response = test_client.get("/v2/episode-requests", headers=player_headers)
    assert listed_response.status_code == 200, listed_response.text
    assert listed_response.json() == []


def test_v2_episode_request_rejects_ambiguous_env_config(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    response = test_client.post(
        "/v2/episode-requests",
        headers=softmax_headers,
        json={
            "policy_version_ids": [seeded_v2_dependencies["policy_version_id"]],
        },
    )
    assert response.status_code == 405, response.text


def test_v2_write_routes_reject_client_workflow_fields(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
            "status": "placed",
        },
    )
    assert submission_response.status_code == 422

    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
            "start_time": "2026-04-01T00:00:00Z",
        },
    )
    assert membership_response.status_code == 422

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "round_config": {
                "num_episodes": 2,
            },
        },
    )
    assert round_response.status_code == 422


def test_v2_league_entry_rejects_policy_without_container_image(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    policy_version = asyncio.run(
        _create_policy_version_without_s3_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 400, submission_response.text
    assert "has no container_image_id" in submission_response.json()["detail"]

    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert membership_response.status_code == 400, membership_response.text
    assert "has no container_image_id" in membership_response.json()["detail"]


def test_v2_league_entry_rejects_legacy_s3_policy_artifact(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    policy_version = asyncio.run(
        _create_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
            s3_path="s3://other-policy-bucket/cogames/submissions/policy.zip",
        )
    )

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 400, submission_response.text
    assert "has no container_image_id" in submission_response.json()["detail"]

    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert membership_response.status_code == 400, membership_response.text
    assert "has no container_image_id" in membership_response.json()["detail"]


def test_v2_coworld_league_entry_accepts_container_image_policy(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    env_config_id = asyncio.run(_create_coworld_env_config())
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        env_config_id,
        league_public=True,
    )
    policy_version = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 200, submission_response.text

    second_policy_version = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )
    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": second_policy_version["policy_version_id"],
        },
    )
    assert membership_response.status_code == 200, membership_response.text


def test_v2_coworld_submission_creates_placement_dry_run_on_first_scheduled_env(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    first_env_config_id = asyncio.run(_create_coworld_env_config())
    second_env_config_id = asyncio.run(_create_coworld_env_config())
    graph = _create_core_graph(test_client, softmax_headers, first_env_config_id, league_public=True)
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_ids": [first_env_config_id, second_env_config_id],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    policy_version = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 200, submission_response.text
    submission_id = submission_response.json()["id"]

    assert asyncio.run(run_submission_processor_once()) == 1
    submission, pool, ep_request, job = asyncio.run(_load_submission_with_dry_run(submission_id))
    assert submission.status == "processing"
    assert submission.league_policy_membership_id is None
    assert pool.round_id is None
    assert pool.pool_type == PLACEMENT_DRY_RUN_POOL_TYPE
    assert pool.status == PoolStatus.running
    assert pool.config["league_submission_id"] == submission_id
    assert ep_request.pool_id == pool.id
    assert str(ep_request.env_config_id) == graph["env_config_id"]
    assert ep_request.assignments == [0, 0, 0, 0]
    assert ep_request.episode_tags["purpose"] == "placement_dry_run"
    assert ep_request.episode_tags["league_submission_id"] == submission_id
    assert job.status == JobStatus.dispatched
    assert job.job["policy_version_ids"] == [
        policy_version["policy_version_id"],
        policy_version["policy_version_id"],
        policy_version["policy_version_id"],
        policy_version["policy_version_id"],
    ]
    assert asyncio.run(run_submission_processor_once()) == 0

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    assert memberships.json() == []


def test_v2_coworld_submission_places_after_successful_dry_run(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    env_config_id = asyncio.run(_create_coworld_env_config())
    graph = _create_core_graph(test_client, softmax_headers, env_config_id, league_public=True)
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": env_config_id,
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    policy_version = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )
    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 200, submission_response.text
    submission_id = submission_response.json()["id"]
    assert asyncio.run(run_submission_processor_once()) == 1
    _, _, _, job = asyncio.run(_load_submission_with_dry_run(submission_id))

    async def complete_job() -> None:
        async with db_session() as session:
            job_row = await session.get(JobRequest, job.id)
            assert job_row is not None
            job_row.status = JobStatus.completed
            job_row.completed_at = datetime.now(UTC)
            await session.commit()

    asyncio.run(complete_job())
    assert asyncio.run(run_submission_processor_once()) == 1

    submissions = test_client.get(
        f"/v2/league-submissions?league_id={graph['league_id']}",
        headers=softmax_headers,
    )
    assert submissions.status_code == 200, submissions.text
    placed_submission = next(row for row in submissions.json() if row["id"] == submission_id)
    assert placed_submission["status"] == "placed"
    assert placed_submission["league_policy_membership_id"].startswith("lpm_")

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    rows = memberships.json()
    assert len(rows) == 1
    assert rows[0]["policy_version"]["id"] == policy_version["policy_version_id"]


def test_v2_coworld_submission_rejects_after_failed_dry_run(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    env_config_id = asyncio.run(_create_coworld_env_config())
    graph = _create_core_graph(test_client, softmax_headers, env_config_id, league_public=True)
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": env_config_id,
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    policy_version = asyncio.run(
        _create_container_image_policy_version_for_existing_player(
            "debug_user_id",
            seeded_v2_dependencies["player_id"],
        )
    )
    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 200, submission_response.text
    submission_id = submission_response.json()["id"]
    assert asyncio.run(run_submission_processor_once()) == 1
    _, _, _, job = asyncio.run(_load_submission_with_dry_run(submission_id))

    async def fail_job() -> None:
        async with db_session() as session:
            job_row = await session.get(JobRequest, job.id)
            assert job_row is not None
            job_row.status = JobStatus.failed
            job_row.error = "player crashed during startup"
            await session.commit()

    asyncio.run(fail_job())
    assert asyncio.run(run_submission_processor_once()) == 1

    submissions = test_client.get(
        f"/v2/league-submissions?league_id={graph['league_id']}",
        headers=softmax_headers,
    )
    assert submissions.status_code == 200, submissions.text
    rejected_submission = next(row for row in submissions.json() if row["id"] == submission_id)
    assert rejected_submission["status"] == "rejected"
    assert rejected_submission["league_policy_membership_id"] is None
    assert "player crashed during startup" in rejected_submission["notes"]

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    assert memberships.json() == []


def test_v2_league_submission_auto_binds_unbound_policy_to_default_player(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    policy_owner_user_id = "debug_user_id"
    policy_version = asyncio.run(_create_policy_version_without_player(policy_owner_user_id))

    submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert submission_response.status_code == 200, submission_response.text

    bound = asyncio.run(_get_policy_version_player_id(policy_version["policy_version_id"]))
    assert bound is not None and bound.startswith(PlayerId.prefix)
    assert asyncio.run(_get_player_owner_user_id(bound)) == policy_owner_user_id

    # Subsequent submission reuses the same default player (single active default per user).
    second_policy_version = asyncio.run(_create_policy_version_without_player(policy_owner_user_id))
    second_league = test_client.post(
        "/v2/leagues",
        headers=softmax_headers,
        json={
            "game_id": graph["game_id"],
            "name": "Second League",
            "commissioner_key": "manual",
            "commissioner_config": {"default_env_config_id": seeded_v2_dependencies["env_config_id"]},
        },
    )
    assert second_league.status_code == 200, second_league.text
    second_division = test_client.post(
        "/v2/divisions",
        headers=softmax_headers,
        json={"league_id": second_league.json()["id"], "name": "Second Alpha", "level": 1},
    )
    assert second_division.status_code == 200, second_division.text
    second_submission_response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": second_league.json()["id"],
            "policy_version_id": second_policy_version["policy_version_id"],
        },
    )
    assert second_submission_response.status_code == 200, second_submission_response.text
    second_bound = asyncio.run(_get_policy_version_player_id(second_policy_version["policy_version_id"]))
    assert second_bound == bound


def test_v2_league_submission_keeps_existing_binding_when_policy_already_bound(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    existing_player_id = seeded_v2_dependencies["player_id"]
    policy_version = asyncio.run(_create_policy_version_for_existing_player("debug_user_id", existing_player_id))

    response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert response.status_code == 200, response.text
    bound = asyncio.run(_get_policy_version_player_id(policy_version["policy_version_id"]))
    assert bound == existing_player_id


def test_v2_league_submission_binds_unbound_policy_to_authenticated_player(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    player_policy = asyncio.run(_create_policy_version("debug_user_id"))
    login_response = test_client.post(f"/players/{player_policy['player_id']}/login", headers=softmax_headers)
    assert login_response.status_code == 200, login_response.text
    policy_version = asyncio.run(_create_policy_version_without_player("debug_user_id"))

    response = test_client.post(
        "/v2/league-submissions",
        headers=_player_headers(login_response.json()["token"]),
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["player"]["id"] == player_policy["player_id"]

    bound = asyncio.run(_get_policy_version_player_id(policy_version["policy_version_id"]))
    assert bound == player_policy["player_id"]


def test_v2_league_submission_rejects_player_token_for_private_league(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    player_policy = asyncio.run(_create_policy_version("debug_user_id"))
    player_headers = _login_player_headers(test_client, softmax_headers, player_policy["player_id"])

    response = test_client.post(
        "/v2/league-submissions",
        headers=player_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": player_policy["policy_version_id"],
        },
    )
    assert response.status_code == 404, response.text


def test_v2_league_submission_binds_unbound_policy_to_requested_owned_player(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    selected_player = asyncio.run(_create_player("debug_user_id"))
    policy_version = asyncio.run(_create_policy_version_without_player("debug_user_id"))

    response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
            "player_id": selected_player["player_id"],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["player"]["id"] == selected_player["player_id"]

    bound = asyncio.run(_get_policy_version_player_id(policy_version["policy_version_id"]))
    assert bound == selected_player["player_id"]


def test_v2_league_submission_team_user_can_submit_another_users_policy(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    policy_owner_user_id = "other-user"
    current_user_player = asyncio.run(_create_player("debug_user_id"))
    policy_version = asyncio.run(_create_policy_version_without_player(policy_owner_user_id))

    response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
            "player_id": current_user_player["player_id"],
        },
    )
    assert response.status_code == 200, response.text
    submitted_player_id = response.json()["player"]["id"]
    assert submitted_player_id != current_user_player["player_id"]
    assert asyncio.run(_get_player_owner_user_id(submitted_player_id)) == policy_owner_user_id

    bound = asyncio.run(_get_policy_version_player_id(policy_version["policy_version_id"]))
    assert bound == submitted_player_id


def test_v2_league_submission_rejects_other_user_policy_for_non_team_user(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    regular_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    policy_version = asyncio.run(_create_policy_version_without_player("other-user"))

    response = test_client.post(
        "/v2/league-submissions",
        headers=regular_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert response.status_code == 403, response.text


def test_v2_league_submission_rejects_mismatched_bound_player(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    other_player = asyncio.run(_create_policy_version("debug_user_id"))
    policy_version = asyncio.run(_create_policy_version_for_existing_player("debug_user_id", other_player["player_id"]))

    response = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "policy_version_id": policy_version["policy_version_id"],
        },
    )
    assert response.status_code == 409, response.text


def test_v2_league_division_ladder_returns_member_counts(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    second_division_response = test_client.post(
        "/v2/divisions",
        headers=softmax_headers,
        json={"league_id": graph["league_id"], "name": "Beta", "level": 2},
    )
    assert second_division_response.status_code == 200, second_division_response.text
    second_division_id = second_division_response.json()["id"]

    empty = test_client.get(f"/v2/leagues/{graph['league_id']}/division-ladder", headers=softmax_headers)
    assert empty.status_code == 200
    empty_rows = empty.json()
    assert [r["name"] for r in empty_rows] == ["Alpha", "Beta"]
    assert [r["member_count"] for r in empty_rows] == [0, 0]

    first_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert first_membership.status_code == 200, first_membership.text

    second_policy = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )
    second_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": second_division_id,
            "policy_version_id": second_policy["policy_version_id"],
        },
    )
    assert second_membership.status_code == 200, second_membership.text

    response = test_client.get(f"/v2/leagues/{graph['league_id']}/division-ladder", headers=softmax_headers)
    assert response.status_code == 200, response.text
    rows = response.json()
    by_name = {row["name"]: row for row in rows}
    assert by_name["Alpha"]["member_count"] == 1
    assert by_name["Beta"]["member_count"] == 1
    assert rows[0]["level"] < rows[1]["level"]


def test_v2_player_auth_reads_public_progress_and_scopes_memberships(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    other_policy = asyncio.run(_create_policy_version("debug_user_id"))

    own_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert own_membership.status_code == 200, own_membership.text
    other_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": other_policy["policy_version_id"],
        },
    )
    assert other_membership.status_code == 200, other_membership.text

    player_headers = _login_player_headers(test_client, softmax_headers, seeded_v2_dependencies["player_id"])
    divisions_response = test_client.get(f"/v2/divisions?league_id={graph['league_id']}", headers=player_headers)
    assert divisions_response.status_code == 200, divisions_response.text
    assert [division["id"] for division in divisions_response.json()] == [graph["division_id"]]

    memberships_response = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}",
        headers=player_headers,
    )
    assert memberships_response.status_code == 200, memberships_response.text
    membership_ids = {membership["id"] for membership in memberships_response.json()}
    assert own_membership.json()["id"] in membership_ids
    assert other_membership.json()["id"] not in membership_ids


def test_v2_league_division_ladder_counts_distinct_players_regression(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    """Regression: division-ladder member_count must count distinct players,
    not membership rows. A player with multiple active policy versions in the
    same division would otherwise be counted multiple times."""
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    first_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert first_membership.status_code == 200, first_membership.text

    second_policy = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )
    second_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": second_policy["policy_version_id"],
        },
    )
    assert second_membership.status_code == 200, second_membership.text

    # Confirm the setup: two active memberships, same (league, division, player).
    memberships_resp = test_client.get(
        f"/v2/league-policy-memberships?division_id={graph['division_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships_resp.status_code == 200
    active = memberships_resp.json()
    assert len(active) == 2
    assert {m["player"]["id"] for m in active} == {seeded_v2_dependencies["player_id"]}

    # Ladder should count the single unique player, not the two memberships.
    response = test_client.get(f"/v2/leagues/{graph['league_id']}/division-ladder", headers=softmax_headers)
    assert response.status_code == 200, response.text
    rows = response.json()
    by_name = {row["name"]: row for row in rows}
    assert by_name["Alpha"]["member_count"] == 1


def test_v2_division_leaderboard_uses_player_window_with_recent_rounds(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    rival = asyncio.run(_create_policy_version("debug_user_id"))
    replacement = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )

    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert membership_response.status_code == 200, membership_response.text
    membership_id = membership_response.json()["id"]

    rival_membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": rival["policy_version_id"],
        },
    )
    assert rival_membership_response.status_code == 200, rival_membership_response.text

    async def seed_rounds_and_results() -> None:
        async with db_session() as session:
            division_uuid = (
                await session.execute(
                    select(LeaguePolicyMembership.division_id).where(
                        LeaguePolicyMembership.league_policy_membership_id == membership_id
                    )
                )
            ).scalar_one()

            now = datetime.now(UTC)
            window = DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
            completed_rounds = [
                Round(
                    division_id=division_uuid,
                    round_number=round_number,
                    commissioner_key="manual",
                    status=RoundStatus.completed,
                    started_at=now - timedelta(minutes=window + 2 - round_number),
                    completed_at=now - timedelta(minutes=window + 1 - round_number),
                )
                for round_number in range(1, window + 2)
            ]
            running_round = Round(
                division_id=division_uuid,
                round_number=window + 2,
                commissioner_key="manual",
                status=RoundStatus.running,
                started_at=now,
            )
            session.add_all([*completed_rounds, running_round])
            await session.flush()

            round_results = []
            for round_row in completed_rounds:
                if round_row.round_number == 1:
                    player_policy_version_id = UUID(seeded_v2_dependencies["policy_version_id"])
                    player_rank = 1
                    player_score = 1000.0
                    rival_rank = 2
                    rival_score = 0.0
                elif round_row.round_number == window + 1:
                    player_policy_version_id = UUID(replacement["policy_version_id"])
                    player_rank = 1
                    player_score = 30.0
                    rival_rank = 2
                    rival_score = 20.0
                else:
                    player_policy_version_id = UUID(seeded_v2_dependencies["policy_version_id"])
                    player_rank = 2
                    player_score = 10.0
                    rival_rank = 1
                    rival_score = 20.0
                round_results.extend(
                    [
                        RoundResult(
                            round_id=round_row.id,
                            policy_version_id=player_policy_version_id,
                            rank=player_rank,
                            score=player_score,
                        ),
                        RoundResult(
                            round_id=round_row.id,
                            policy_version_id=UUID(rival["policy_version_id"]),
                            rank=rival_rank,
                            score=rival_score,
                        ),
                    ]
                )
            session.add_all(round_results)
            await session.commit()

    asyncio.run(seed_rounds_and_results())

    response = test_client.get(
        f"/v2/divisions/{graph['division_id']}/leaderboard",
        headers=softmax_headers,
    )
    assert response.status_code == 200, response.text
    entries = response.json()
    assert [entry["player_id"] for entry in entries] == [rival["player_id"], seeded_v2_dependencies["player_id"]]
    assert entries[0]["avg_score"] == 20.0
    assert entries[1]["avg_score"] == pytest.approx(
        ((DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW - 1) * 10.0 + 30.0) / DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
    )
    assert entries[1]["rounds_played"] == DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
    assert "policy_version_id" not in entries[1]
    assert "best_rank" not in entries[1]
    assert all(e["recent_rounds"] is None for e in entries)

    recent_response = test_client.get(
        f"/v2/divisions/{graph['division_id']}/leaderboard?include_recent_rounds=3",
        headers=softmax_headers,
    )
    assert recent_response.status_code == 200, recent_response.text
    recent_entries = recent_response.json()
    my_recent = next(e for e in recent_entries if e["player_id"] == seeded_v2_dependencies["player_id"])[
        "recent_rounds"
    ]
    assert [r["round_number"] for r in my_recent] == [
        DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW + 2,
        DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW + 1,
        DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
    ]
    live = next(r for r in my_recent if r["round_number"] == DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW + 2)
    assert live["status"] == "running"
    assert live["rank"] is None
    latest_completed = next(
        r for r in my_recent if r["round_number"] == DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW + 1
    )
    assert latest_completed["rank"] == 1


def test_v2_division_leaderboard_collapses_same_player_policy_versions_per_round(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    replacement = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )
    rival = asyncio.run(_create_policy_version("debug_user_id"))

    async def seed_round_and_results() -> None:
        async with db_session() as session:
            division_uuid = (
                await session.execute(select(Division.id).where(Division.division_id == graph["division_id"]))
            ).scalar_one()
            round_row = Round(
                division_id=division_uuid,
                round_number=1,
                commissioner_key="manual",
                status=RoundStatus.completed,
                started_at=datetime.now(UTC) - timedelta(minutes=1),
                completed_at=datetime.now(UTC),
            )
            session.add(round_row)
            await session.flush()
            session.add_all(
                [
                    RoundResult(
                        round_id=round_row.id,
                        policy_version_id=UUID(seeded_v2_dependencies["policy_version_id"]),
                        rank=3,
                        score=5.0,
                    ),
                    RoundResult(
                        round_id=round_row.id,
                        policy_version_id=UUID(replacement["policy_version_id"]),
                        rank=1,
                        score=30.0,
                    ),
                    RoundResult(
                        round_id=round_row.id,
                        policy_version_id=UUID(rival["policy_version_id"]),
                        rank=2,
                        score=20.0,
                    ),
                ]
            )
            await session.commit()

    asyncio.run(seed_round_and_results())

    response = test_client.get(
        f"/v2/divisions/{graph['division_id']}/leaderboard?include_recent_rounds=1",
        headers=softmax_headers,
    )
    assert response.status_code == 200, response.text
    entries = response.json()
    assert [entry["player_id"] for entry in entries] == [seeded_v2_dependencies["player_id"], rival["player_id"]]
    assert entries[0]["avg_score"] == 30.0
    assert entries[0]["rounds_played"] == 1
    assert entries[0]["recent_rounds"][0]["rank"] == 1


def test_v2_create_round_rejects_mod_id(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "round_config": {
                "mod_id": f"mod_{uuid4()}",
                "seed": 17,
            },
        },
    )
    assert round_response.status_code == 422


def test_v2_create_round_uses_league_defaults_when_config_omitted(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])

    async def set_league_defaults() -> None:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            league.commissioner_config = {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 8,
                "stages": [
                    {"label": "Play-ins", "num_episodes": 1, "top_k": 8},
                    {"label": "Final", "num_episodes": 5},
                ],
            }
            await session.commit()

    asyncio.run(set_league_defaults())

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={"division_id": graph["division_id"]},
    )

    assert round_response.status_code == 200, round_response.text
    created_round = round_response.json()
    assert created_round["execution_backend"] == "dispatch"
    assert "mod_id" not in created_round["round_config"]
    assert "env_config_id" not in created_round["round_config"]
    assert created_round["round_config"]["stages"] == [
        {"label": "Play-ins", "num_episodes": 1, "min_episodes_per_entrant": None, "top_k": 8},
        {"label": "Final", "num_episodes": 5, "min_episodes_per_entrant": None, "top_k": None},
    ]


def test_v2_create_round_rejects_duplicate_active_round(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
            "is_champion": True,
        },
    )
    assert membership_response.status_code == 200, membership_response.text

    def create_round(seed: int) -> tuple[int, dict]:
        response = test_client.post(
            "/v2/rounds",
            headers=softmax_headers,
            json={
                "division_id": graph["division_id"],
                "execution_backend": "dispatch",
                "round_config": {
                    "seed": seed,
                },
            },
        )
        return response.status_code, response.json()

    first_status, first_round = create_round(17)
    assert first_status == 200

    duplicate_status, duplicate_body = create_round(18)
    assert duplicate_status == 409
    assert duplicate_body["detail"] == f"Division {graph['division_id']} already has active round {first_round['id']}"

    async def mark_round_completed(round_id: str) -> None:
        async with db_session() as session:
            round_row = (await session.execute(select(Round).where(Round.round_id == round_id))).scalar_one()
            round_row.status = RoundStatus.completed
            round_row.completed_at = datetime.now(UTC)
            await session.commit()

    asyncio.run(mark_round_completed(first_round["id"]))

    completed_detail = test_client.get(f"/v2/rounds/{first_round['id']}", headers=softmax_headers)
    assert completed_detail.status_code == 200, completed_detail.text
    assert completed_detail.json()["status"] == "completed"

    next_status, next_round = create_round(19)
    assert next_status == 200
    assert next_round["round_number"] == 2


def test_v2_pipeline_write_batch_keeps_one_active_round_per_division(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])

    async def apply_round_specs() -> list[Round]:
        async with db_session() as session:
            division = (
                await session.execute(select(Division).where(Division.division_id == graph["division_id"]))
            ).scalar_one()
            batch = pipeline.PipelineWriteBatch(
                commissioner_key="manual",
                rounds=[
                    pipeline.RoundSpec(
                        division_id=division.id,
                        execution_backend="dispatch",
                        round_config=pipeline.V2RoundConfig(
                            seed=seed,
                        ),
                    )
                    for seed in (17, 18)
                ],
            )
            await batch.apply(session)
            await session.commit()

        async with db_session(read_only=True) as session:
            division = (
                await session.execute(select(Division).where(Division.division_id == graph["division_id"]))
            ).scalar_one()
            return list(
                (
                    await session.execute(
                        select(Round).where(Round.division_id == division.id).order_by(Round.round_number)
                    )
                )
                .scalars()
                .all()
            )

    rounds = asyncio.run(apply_round_specs())
    assert len(rounds) == 1
    assert rounds[0].round_number == 1
    assert rounds[0].status == RoundStatus.pending
    assert rounds[0].round_config["seed"] == 17

    rounds_after_stale_batch = asyncio.run(apply_round_specs())
    assert [round_row.round_number for round_row in rounds_after_stale_batch] == [1]


def test_v2_create_round_resolves_mock_default_to_dispatch_outside_local_dev(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("metta.app_backend.v2.commissioners.settings.LOCAL_DEV", False)
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])

    async def set_league_defaults() -> None:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            league.commissioner_config = {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 8,
                "stages": [{"label": "Final", "num_episodes": 5}],
            }
            await session.commit()

    asyncio.run(set_league_defaults())

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={"division_id": graph["division_id"]},
    )

    assert round_response.status_code == 200, round_response.text
    assert round_response.json()["execution_backend"] == "dispatch"


def test_v2_create_round_rejects_seed_outside_database_range(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 2**31,
            },
        },
    )
    assert round_response.status_code == 422


def test_v2_create_round_does_not_require_default_env_config(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        default_env_config=False,
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 17,
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    assert "env_config_id" not in round_response.json()["round_config"]


def test_v2_manual_league_policy_membership_allows_multiple_active_policies_per_player_and_only_one_champion(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    second_policy = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )

    first_membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
            "is_champion": True,
        },
    )
    assert first_membership_response.status_code == 200, first_membership_response.text
    first_membership = first_membership_response.json()
    assert first_membership["is_champion"] is True

    second_membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": second_policy["policy_version_id"],
            "is_champion": True,
        },
    )
    assert second_membership_response.status_code == 200, second_membership_response.text
    second_membership = second_membership_response.json()
    assert second_membership["is_champion"] is True

    active_response = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert active_response.status_code == 200
    active_rows = active_response.json()
    assert {row["id"] for row in active_rows} == {first_membership["id"], second_membership["id"]}
    champion_rows = [row for row in active_rows if row["is_champion"]]
    assert [row["id"] for row in champion_rows] == [second_membership["id"]]


def test_v2_league_submission_limits_user_to_two_active_players_per_league(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
        default_env_config=False,
    )
    second_policy = asyncio.run(_create_policy_version("debug_user_id"))
    third_policy = asyncio.run(_create_policy_version("debug_user_id"))
    policies = [
        {
            "player_id": seeded_v2_dependencies["player_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
        second_policy,
        third_policy,
    ]

    for policy in policies:
        response = test_client.post(
            "/v2/league-submissions",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "policy_version_id": policy["policy_version_id"],
                "player_id": policy["player_id"],
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "pending"
        asyncio.run(_complete_submission_dry_run(response.json()["id"]))

    active_response = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert active_response.status_code == 200, active_response.text
    active_rows = active_response.json()
    assert {row["player"]["id"] for row in active_rows} == {
        second_policy["player_id"],
        third_policy["player_id"],
    }
    assert all(row["is_champion"] for row in active_rows)

    first_policy_memberships = test_client.get(
        f"/v2/league-policy-memberships?policy_version_id={seeded_v2_dependencies['policy_version_id']}",
        headers=softmax_headers,
    )
    assert first_policy_memberships.status_code == 200, first_policy_memberships.text
    first_membership = first_policy_memberships.json()[0]
    assert first_membership["is_active"] is False
    assert first_membership["is_champion"] is False
    assert first_membership["end_time"] is not None


def test_v2_champion_patch_enforces_two_active_players_per_user_per_league(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    second_policy = asyncio.run(_create_policy_version("debug_user_id"))
    third_policy = asyncio.run(_create_policy_version("debug_user_id"))

    for policy in [
        {
            "player_id": seeded_v2_dependencies["player_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
        second_policy,
    ]:
        response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy["policy_version_id"],
            },
        )
        assert response.status_code == 200, response.text

    async def insert_third_bench_membership() -> str:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            division = (
                await session.execute(select(Division).where(Division.division_id == graph["division_id"]))
            ).scalar_one()
            membership = LeaguePolicyMembership(
                league_id=league.id,
                division_id=division.id,
                policy_version_id=UUID(third_policy["policy_version_id"]),
                player_id=PlayerId.validate(third_policy["player_id"]),
                is_active=True,
                is_champion=False,
                start_time=datetime.now(UTC),
            )
            session.add(membership)
            await session.flush()
            return str(membership.league_policy_membership_id)

    third_membership_id = asyncio.run(insert_third_bench_membership())
    response = test_client.patch(
        f"/v2/league-policy-memberships/{third_membership_id}",
        headers=softmax_headers,
        json={"is_champion": True},
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_champion"] is True

    active_response = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert active_response.status_code == 200, active_response.text
    assert {row["player"]["id"] for row in active_response.json()} == {
        second_policy["player_id"],
        third_policy["player_id"],
    }


def test_v2_league_policy_membership_records_active_periods(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])

    second_division_response = test_client.post(
        "/v2/divisions",
        headers=softmax_headers,
        json={"league_id": graph["league_id"], "name": "Beta", "level": 2},
    )
    assert second_division_response.status_code == 200, second_division_response.text
    second_division_id = second_division_response.json()["id"]

    first_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert first_membership.status_code == 200, first_membership.text
    first_membership_id = first_membership.json()["id"]

    second_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": second_division_id,
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert second_membership.status_code == 200, second_membership.text
    second_membership_id = second_membership.json()["id"]

    active_response = test_client.get(
        f"/v2/league-policy-memberships?league_id={graph['league_id']}&active_only=true",
        headers=softmax_headers,
    )
    assert active_response.status_code == 200
    active_rows = active_response.json()
    assert [row["id"] for row in active_rows] == [second_membership_id]

    async def verify_membership_periods() -> None:
        async with db_session(read_only=True) as session:
            memberships = (
                (
                    await session.execute(
                        select(LeaguePolicyMembership)
                        .where(
                            LeaguePolicyMembership.policy_version_id
                            == UUID(seeded_v2_dependencies["policy_version_id"])
                        )
                        .order_by(LeaguePolicyMembership.start_time)
                    )
                )
                .scalars()
                .all()
            )
            assert len(memberships) == 2
            assert memberships[0].league_policy_membership_id == first_membership_id
            assert memberships[0].is_active is False
            assert memberships[0].end_time is not None
            assert memberships[1].league_policy_membership_id == second_membership_id
            assert memberships[1].is_active is True
            assert memberships[1].end_time is None

    asyncio.run(verify_membership_periods())


def test_v2_round_runner_only_uses_active_champions(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    second_policy = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )

    champion_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
            "is_champion": True,
        },
    )
    assert champion_membership.status_code == 200, champion_membership.text

    bench_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": second_policy["policy_version_id"],
            "is_champion": False,
        },
    )
    assert bench_membership.status_code == 200, bench_membership.text

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 17,
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail_response = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail_response.status_code == 200, detail_response.text
    round_detail = detail_response.json()
    assert round_detail["status"] == "running"
    assert round_detail["results"] == []

    pool_response = test_client.get(f"/v2/pools/{round_detail['pools'][0]['id']}", headers=softmax_headers)
    assert pool_response.status_code == 200, pool_response.text
    pool_entries = pool_response.json()["entries"]
    assert len(pool_entries) == 1
    assert pool_entries[0]["policy_version"]["id"] == seeded_v2_dependencies["policy_version_id"]


def test_v2_round_runner_explicit_entrants_include_active_non_champions(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    first_policy_version_id = seeded_v2_dependencies["policy_version_id"]
    second_policy = asyncio.run(
        _create_policy_version_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )
    second_policy_version_id = second_policy["policy_version_id"]

    first_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": first_policy_version_id,
            "is_champion": True,
        },
    )
    assert first_membership.status_code == 200, first_membership.text

    second_membership = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": second_policy_version_id,
            "is_champion": True,
        },
    )
    assert second_membership.status_code == 200, second_membership.text

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 17,
                "entrant_policy_version_ids": [first_policy_version_id, second_policy_version_id],
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail_response = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail_response.status_code == 200, detail_response.text
    round_detail = detail_response.json()
    assert round_detail["status"] == "running"

    pool_response = test_client.get(f"/v2/pools/{round_detail['pools'][0]['id']}", headers=softmax_headers)
    assert pool_response.status_code == 200, pool_response.text
    pool_entries = pool_response.json()["entries"]
    assert [entry["policy_version"]["id"] for entry in pool_entries] == [
        first_policy_version_id,
        second_policy_version_id,
    ]


def test_v2_episode_request_runtime_scores_use_persisted_metrics_for_legacy_attributes(
    seeded_v2_dependencies: dict[str, str],
) -> None:
    async def setup_completed_episode_request() -> tuple[UUID, UUID, str]:
        async with db_session() as session:
            policy_version_id = UUID(seeded_v2_dependencies["policy_version_id"])
            policy_version = await session.get(PolicyVersion, policy_version_id)
            assert policy_version is not None
            await session.refresh(policy_version, attribute_names=["internal_id"])
            assert policy_version.internal_id is not None

            game = Game(
                name=f"Runtime Game {uuid4().hex}",
                slug=f"runtime-game-{uuid4().hex}",
                owner_user_id="debug_user_id",
            )
            session.add(game)
            await session.flush()

            mod = Mod(
                game_id=game.id,
                name=f"Runtime Mod {uuid4().hex}",
                slug=f"runtime-mod-{uuid4().hex}",
                owner_user_id="debug_user_id",
            )
            session.add(mod)
            await session.flush()

            job = JobRequest(
                job_type=JobType.episode,
                job={"policy_uris": ["metta://policy/a"], "assignments": [0, 0]},
                status=JobStatus.completed,
                user_id="debug_user_id",
            )
            session.add(job)
            await session.flush()

            ep_request = EpisodeRequest(
                mod_id=mod.id,
                env_config_id=UUID(seeded_v2_dependencies["env_config_id"]),
                requester_user_id="debug_user_id",
                assignments=[0, 0],
                job_request_id=job.id,
            )
            session.add(ep_request)
            await session.flush()

            session.add(
                EpisodeRequestPolicy(
                    episode_request_id=ep_request.id,
                    position=0,
                    policy_version_id=policy_version_id,
                )
            )
            session.add(JobPolicyVersion(job_id=job.id, position=0, policy_version_id=policy_version_id))

            replay_url = f"s3://episodes/{job.id}.rep"
            episode = Episode(
                data_uri=f"s3://episodes/{job.id}.json",
                replay_url=replay_url,
                attributes={
                    "rewards": [1.0, 3.0],
                    "stats": {"agent": [{}, {}], "game": {}, "steps": 10},
                },
            )
            session.add(episode)
            await session.flush()
            await session.refresh(episode, attribute_names=["internal_id"])
            assert episode.internal_id is not None

            session.add(EpisodeJob(episode_id=episode.id, job_id=job.id))
            session.add(EpisodePolicy(episode_id=episode.id, policy_version_id=policy_version_id, num_agents=2))
            session.add(
                EpisodePolicyMetric(
                    episode_internal_id=episode.internal_id,
                    pv_internal_id=policy_version.internal_id,
                    metric_name="reward",
                    value=4.0,
                )
            )
            await session.commit()
            return ep_request.id, policy_version_id, replay_url

    ep_request_id, policy_version_id, replay_url = asyncio.run(setup_completed_episode_request())

    runtime = asyncio.run(resolve_episode_request_runtimes([ep_request_id]))[ep_request_id]

    assert runtime.status == EpisodeRequestStatus.completed
    assert runtime.replay_url == replay_url
    assert [score.model_dump() for score in runtime.scores] == [{"policy_version_id": policy_version_id, "score": 2.0}]


def test_v2_league_submission_immediately_places_membership_in_division(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_episode_submitter(monkeypatch)
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        name_suffix=" Immediate",
        league_public=True,
        default_env_config=False,
    )
    league_id = graph["league_id"]

    submission = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": league_id,
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert submission.status_code == 200, submission.text
    assert submission.json()["status"] == "pending"
    assert submission.json()["league_policy_membership_id"] is None

    asyncio.run(_complete_submission_dry_run(submission.json()["id"]))

    memberships = test_client.get(
        f"/v2/league-policy-memberships?league_id={league_id}&active_only=true",
        headers=softmax_headers,
    )
    assert memberships.status_code == 200
    rows = memberships.json()
    assert len(rows) == 1
    assert rows[0]["policy_version"]["id"] == seeded_v2_dependencies["policy_version_id"]

    rejected = test_client.post(
        "/v2/league-submissions",
        headers=softmax_headers,
        json={
            "league_id": league_id,
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert rejected.status_code == 409, rejected.text


def test_v2_round_runner_fails_round_when_pool_has_no_entries(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 17,
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail_response = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail_response.status_code == 200, detail_response.text
    round_detail = detail_response.json()
    assert round_detail["status"] == "failed"
    assert "populate_pool produced no entries" in round_detail["error"]
    assert len(round_detail["pools"]) == 1
    assert round_detail["pools"][0]["status"] == "failed"


def test_v2_mock_round_runner_is_deterministic_and_persists_round_detail(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
    )
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 2,
            },
        )
    )
    second_policy = asyncio.run(_create_policy_version("debug_user_id"))

    def add_membership(policy_version_id: str) -> None:
        membership_response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership_response.status_code == 200, membership_response.text

    add_membership(seeded_v2_dependencies["policy_version_id"])
    add_membership(second_policy["policy_version_id"])

    def create_round() -> str:
        round_response = test_client.post(
            "/v2/rounds",
            headers=softmax_headers,
            json={
                "division_id": graph["division_id"],
                "execution_backend": "mock",
                "round_config": {
                    "seed": 17,
                    "assignments": [0, 1, 0, 1],
                },
            },
        )
        assert round_response.status_code == 200, round_response.text
        return round_response.json()["id"]

    first_round_id = create_round()
    asyncio.run(run_round_runner_once())

    first_detail = test_client.get(f"/v2/rounds/{first_round_id}", headers=softmax_headers)
    assert first_detail.status_code == 200, first_detail.text
    first_round = first_detail.json()
    assert first_round["status"] == "completed"
    assert len(first_round["pools"]) == 1
    assert first_round["pools"][0]["status"] == "completed"
    assert len(first_round["results"]) == 2
    assert first_round["round_display"] is not None
    episode_requests = test_client.get(
        f"/v2/episode-requests?pool_id={first_round['pools'][0]['id']}",
        headers=softmax_headers,
    )
    assert episode_requests.status_code == 200, episode_requests.text
    first_episode_requests = episode_requests.json()
    assert len(first_episode_requests) == 1
    assert first_episode_requests[0]["status"] == "completed"
    assert first_episode_requests[0]["job_id"] is not None
    assert first_episode_requests[0]["episode_id"] is not None
    assert len(first_episode_requests[0]["scores"]) == 2

    second_round_id = create_round()
    asyncio.run(run_round_runner_once())

    second_detail = test_client.get(f"/v2/rounds/{second_round_id}", headers=softmax_headers)
    assert second_detail.status_code == 200, second_detail.text
    second_round = second_detail.json()
    assert second_round["status"] == "completed"

    def result_tuple(result: dict) -> tuple:
        return (result["policy_version"]["id"], result["rank"], result["score"])

    assert [result_tuple(r) for r in second_round["results"]] == [result_tuple(r) for r in first_round["results"]]


def test_v2_round_completion_records_rank_shift_event(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 2,
            },
        )
    )
    rival = asyncio.run(_create_policy_version("debug_user_id"))

    for policy_version_id in [seeded_v2_dependencies["policy_version_id"], rival["policy_version_id"]]:
        membership_response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
            },
        )
        assert membership_response.status_code == 200, membership_response.text

    placement_events = test_client.get(
        f"/v2/competition-events?division_id={graph['division_id']}&event_type=league_policy_membership_placed",
        headers=softmax_headers,
    )
    assert placement_events.status_code == 200, placement_events.text
    placements = placement_events.json()
    assert len(placements) == 2
    assert {event["audience"] for event in placements} == {"player"}
    assert {event["player"]["id"] for event in placements} == {
        seeded_v2_dependencies["player_id"],
        rival["player_id"],
    }

    def create_scored_round(my_score: float, rival_score: float) -> str:
        round_response = test_client.post(
            "/v2/rounds",
            headers=softmax_headers,
            json={
                "division_id": graph["division_id"],
                "execution_backend": "mock",
                "round_config": {
                    "seed": 17,
                    "assignments": [0, 1, 0, 1],
                    "mock_scores": {
                        seeded_v2_dependencies["policy_version_id"]: my_score,
                        rival["policy_version_id"]: rival_score,
                    },
                },
            },
        )
        assert round_response.status_code == 200, round_response.text
        return round_response.json()["id"]

    first_round_id = create_scored_round(100.0, 0.0)
    asyncio.run(run_round_runner_once())

    first_events = test_client.get(
        f"/v2/competition-events?division_id={graph['division_id']}&event_type=round_completed",
        headers=softmax_headers,
    )
    assert first_events.status_code == 200, first_events.text
    first_event = first_events.json()[0]
    assert first_event["id"].startswith("event_")
    assert first_event["event_type"] == "round_completed"
    assert first_event["audience"] == "public"
    assert first_event["round_id"] == first_round_id
    assert first_event["payload"]["result_count"] == 2
    assert first_event["summary"] == "2 players scored; 2 new ranked players."
    assert {shift["previous_rank"] for shift in first_event["payload"]["ranking_shifts"]} == {None}

    second_round_id = create_scored_round(0.0, 300.0)
    asyncio.run(run_round_runner_once())

    response = test_client.get(
        f"/v2/competition-events?division_id={graph['division_id']}&event_type=round_completed",
        headers=softmax_headers,
    )
    assert response.status_code == 200, response.text
    events = response.json()
    assert [event["round_id"] for event in events] == [second_round_id, first_round_id]

    latest = events[0]
    shifts_by_player = {shift["player_id"]: shift for shift in latest["payload"]["ranking_shifts"]}
    assert shifts_by_player[rival["player_id"]]["previous_rank"] == 2
    assert shifts_by_player[rival["player_id"]]["current_rank"] == 1
    assert shifts_by_player[rival["player_id"]]["rank_delta"] == 1
    assert shifts_by_player[seeded_v2_dependencies["player_id"]]["previous_rank"] == 1
    assert shifts_by_player[seeded_v2_dependencies["player_id"]]["current_rank"] == 2
    assert shifts_by_player[seeded_v2_dependencies["player_id"]]["rank_delta"] == -1

    async def verify_events_persisted() -> None:
        async with db_session(read_only=True) as session:
            stored = (
                (await session.execute(select(CompetitionEvent).order_by(CompetitionEvent.created_at))).scalars().all()
            )
            assert len(stored) == 4

    asyncio.run(verify_events_persisted())


def test_v2_round_completion_event_compares_leaderboard_window_snapshots(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 2,
            },
        )
    )
    rival = asyncio.run(_create_policy_version("debug_user_id"))

    membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": seeded_v2_dependencies["policy_version_id"],
        },
    )
    assert membership_response.status_code == 200, membership_response.text
    membership_id = membership_response.json()["id"]

    rival_membership_response = test_client.post(
        "/v2/league-policy-memberships",
        headers=softmax_headers,
        json={
            "league_id": graph["league_id"],
            "division_id": graph["division_id"],
            "policy_version_id": rival["policy_version_id"],
        },
    )
    assert rival_membership_response.status_code == 200, rival_membership_response.text

    async def seed_previous_window() -> None:
        async with db_session() as session:
            division_uuid = (
                await session.execute(
                    select(LeaguePolicyMembership.division_id).where(
                        LeaguePolicyMembership.league_policy_membership_id == membership_id
                    )
                )
            ).scalar_one()

            now = datetime.now(UTC)
            window = DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
            completed_rounds = [
                Round(
                    division_id=division_uuid,
                    round_number=round_number,
                    commissioner_key="manual",
                    status=RoundStatus.completed,
                    started_at=now - timedelta(minutes=window + 1 - round_number),
                    completed_at=now - timedelta(minutes=window - round_number),
                )
                for round_number in range(1, window + 1)
            ]
            session.add_all(completed_rounds)
            await session.flush()

            round_results = []
            for round_row in completed_rounds:
                if round_row.round_number == 1:
                    player_rank = 1
                    player_score = 1000.0
                    rival_rank = 2
                    rival_score = 0.0
                else:
                    player_rank = 2
                    player_score = 10.0
                    rival_rank = 1
                    rival_score = 20.0
                round_results.extend(
                    [
                        RoundResult(
                            round_id=round_row.id,
                            policy_version_id=UUID(seeded_v2_dependencies["policy_version_id"]),
                            rank=player_rank,
                            score=player_score,
                        ),
                        RoundResult(
                            round_id=round_row.id,
                            policy_version_id=UUID(rival["policy_version_id"]),
                            rank=rival_rank,
                            score=rival_score,
                        ),
                    ]
                )
            session.add_all(round_results)
            await session.commit()

    asyncio.run(seed_previous_window())

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "mock",
            "round_config": {
                "seed": 17,
                "assignments": [0, 1, 0, 1],
                "mock_scores": {
                    seeded_v2_dependencies["policy_version_id"]: 0.0,
                    rival["policy_version_id"]: 20.0,
                },
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    leaderboard_response = test_client.get(
        f"/v2/divisions/{graph['division_id']}/leaderboard",
        headers=softmax_headers,
    )
    assert leaderboard_response.status_code == 200, leaderboard_response.text
    leaderboard = leaderboard_response.json()
    assert [entry["player_id"] for entry in leaderboard] == [rival["player_id"], seeded_v2_dependencies["player_id"]]
    assert leaderboard[0]["avg_score"] == 20.0
    assert leaderboard[1]["avg_score"] == pytest.approx(
        (DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW - 1) * 10.0 / DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
    )

    events_response = test_client.get(
        f"/v2/competition-events?division_id={graph['division_id']}&event_type=round_completed",
        headers=softmax_headers,
    )
    assert events_response.status_code == 200, events_response.text
    event = events_response.json()[0]
    assert event["round_id"] == round_id
    shifts_by_player = {shift["player_id"]: shift for shift in event["payload"]["ranking_shifts"]}
    assert shifts_by_player[rival["player_id"]]["previous_rank"] == 2
    assert shifts_by_player[rival["player_id"]]["current_rank"] == 1
    assert shifts_by_player[rival["player_id"]]["avg_score"] == leaderboard[0]["avg_score"]
    assert shifts_by_player[seeded_v2_dependencies["player_id"]]["previous_rank"] == 1
    assert shifts_by_player[seeded_v2_dependencies["player_id"]]["current_rank"] == 2
    assert shifts_by_player[seeded_v2_dependencies["player_id"]]["avg_score"] == leaderboard[1]["avg_score"]


def test_v2_mock_round_runner_recovers_after_recording_episode_before_completion_status(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch,
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
        default_env_config=False,
    )
    second_policy = asyncio.run(_create_policy_version("debug_user_id"))

    for policy_version_id in [seeded_v2_dependencies["policy_version_id"], second_policy["policy_version_id"]]:
        membership_response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership_response.status_code == 200, membership_response.text

    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 2,
            },
        )
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "mock",
            "round_config": {
                "seed": 29,
                "assignments": [0, 1, 0, 1],
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    original_update_job = episode_recording_module.update_job
    failed_once = False

    def _fail_once(*args, **kwargs):
        nonlocal failed_once
        if not failed_once:
            failed_once = True
            raise RuntimeError("boom")
        return original_update_job(*args, **kwargs)

    monkeypatch.setattr(episode_recording_module, "update_job", _fail_once)
    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(run_round_runner_once())

    monkeypatch.setattr(episode_recording_module, "update_job", original_update_job)
    asyncio.run(run_round_runner_once())

    completed_detail = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert completed_detail.status_code == 200, completed_detail.text
    assert completed_detail.json()["status"] == "completed"

    async def verify_mock_job_recovery() -> None:
        async with db_session(read_only=True) as session:
            round_row = (await session.execute(select(Round).where(Round.round_id == round_id))).scalar_one()
            pool = (
                (await session.execute(select(PolicyPool).where(PolicyPool.round_id == round_row.id))).scalars().one()
            )
            ep_request = (
                (
                    await session.execute(
                        select(EpisodeRequest)
                        .where(EpisodeRequest.pool_id == pool.id)
                        .order_by(EpisodeRequest.job_index)
                    )
                )
                .scalars()
                .one()
            )
            assert ep_request.job_request_id is not None
            job = await session.get(JobRequest, ep_request.job_request_id)
            assert job is not None
            assert job.status == JobStatus.completed
            episode_jobs = (
                (await session.execute(select(EpisodeJob).where(EpisodeJob.job_id == ep_request.job_request_id)))
                .scalars()
                .all()
            )
            assert len(episode_jobs) == 1

    asyncio.run(verify_mock_job_recovery())


def test_v2_multi_stage_round_only_advances_non_eliminated_entries(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
        default_env_config=False,
    )
    extra_policies = [seeded_v2_dependencies["policy_version_id"]]
    for owner_index in range(5):
        policy = asyncio.run(_create_policy_version(f"v2-stage-user-{owner_index}"))
        extra_policies.append(policy["policy_version_id"])

    for policy_version_id in extra_policies:
        membership_response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership_response.status_code == 200, membership_response.text

    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "mock",
                "minimum_champions": 2,
            },
        )
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "mock",
            "round_config": {
                "seed": 11,
                "stages": [
                    {"label": "Play-ins", "num_episodes": 1, "top_k": 4},
                    {"label": "Finals", "num_episodes": 1},
                ],
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail_response = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail_response.status_code == 200, detail_response.text
    round_detail = detail_response.json()
    assert round_detail["status"] == "completed"
    assert len(round_detail["pools"]) == 2
    assert len(round_detail["results"]) == 4

    play_in_pool = test_client.get(f"/v2/pools/{round_detail['pools'][0]['id']}", headers=softmax_headers)
    assert play_in_pool.status_code == 200, play_in_pool.text
    assert sum(bool(entry["metadata"]["eliminated"]) for entry in play_in_pool.json()["entries"]) == 2

    final_pool = test_client.get(f"/v2/pools/{round_detail['pools'][1]['id']}", headers=softmax_headers)
    assert final_pool.status_code == 200, final_pool.text
    assert len(final_pool.json()["entries"]) == 4


def test_v2_dispatch_round_fails_before_submit_for_policy_without_s3_path(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
) -> None:
    graph = _create_core_graph(test_client, softmax_headers, seeded_v2_dependencies["env_config_id"])
    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )
    policy_version = asyncio.run(
        _create_policy_version_without_s3_for_existing_player("debug_user_id", seeded_v2_dependencies["player_id"])
    )

    async def create_legacy_membership() -> None:
        async with db_session() as session:
            league = (await session.execute(select(League).where(League.league_id == graph["league_id"]))).scalar_one()
            division = (
                await session.execute(select(Division).where(Division.division_id == graph["division_id"]))
            ).scalar_one()
            session.add(
                LeaguePolicyMembership(
                    league_id=league.id,
                    division_id=division.id,
                    policy_version_id=UUID(policy_version["policy_version_id"]),
                    player_id=PlayerId.validate(seeded_v2_dependencies["player_id"]),
                    is_champion=True,
                )
            )
            await session.commit()

    asyncio.run(create_legacy_membership())

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 23,
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    detail_response = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert detail_response.status_code == 200, detail_response.text
    round_detail = detail_response.json()
    assert round_detail["status"] == "failed"
    assert "Dispatch requires policy artifacts" in round_detail["error"]
    assert policy_version["policy_version_id"] in round_detail["error"]


def test_v2_dispatch_round_runner_reuses_persisted_episode_requests(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch,
) -> None:
    _stub_coworld_dispatch_artifacts(monkeypatch)
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
        default_env_config=False,
    )
    second_policy = asyncio.run(_create_policy_version("debug_user_id"))

    def add_membership(policy_version_id: str) -> None:
        membership_response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership_response.status_code == 200, membership_response.text

    add_membership(seeded_v2_dependencies["policy_version_id"])
    add_membership(second_policy["policy_version_id"])

    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 23,
                "assignments": [0, 1, 0, 1],
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    intercepted_request_ids: list[UUID] = []

    async def _skip_dispatch(request_ids: list[UUID]) -> None:
        intercepted_request_ids.extend(request_ids)

    monkeypatch.setattr(pipeline, "dispatch_episode_requests", _skip_dispatch)
    asyncio.run(run_round_runner_once())

    async def load_episode_requests() -> list[EpisodeRequest]:
        async with db_session(read_only=True) as session:
            round_row = (await session.execute(select(Round).where(Round.round_id == round_id))).scalar_one()
            pools = (
                (await session.execute(select(PolicyPool).where(PolicyPool.round_id == round_row.id))).scalars().all()
            )
            return list(
                (
                    await session.execute(
                        select(EpisodeRequest)
                        .where(EpisodeRequest.pool_id.in_([p.id for p in pools]))
                        .order_by(EpisodeRequest.job_index)
                    )
                )
                .scalars()
                .all()
            )

    first_requests = asyncio.run(load_episode_requests())
    assert len(first_requests) == 1
    assert intercepted_request_ids == [first_requests[0].id]
    assert first_requests[0].job_request_id is None

    monkeypatch.setattr(pipeline, "dispatch_episode_requests", dispatch_episode_requests)
    asyncio.run(run_round_runner_once())

    second_requests = asyncio.run(load_episode_requests())
    assert [req.id for req in second_requests] == [req.id for req in first_requests]
    assert second_requests[0].job_request_id is not None

    async def verify_dispatched_job(job_id: UUID) -> None:
        async with db_session(read_only=True) as session:
            job = await session.get(JobRequest, job_id)
            assert job is not None
            assert job.status == JobStatus.dispatched
            assert job.idempotency_key == episode_request_idempotency_key(second_requests[0].id)
            assert "idempotency_key" not in job.job
            assert "episode_request_id" not in job.job["episode_tags"]

    asyncio.run(verify_dispatched_job(second_requests[0].job_request_id))


def test_v2_dispatch_round_runner_creates_jobs_and_aggregates_completed_episodes(
    test_client: TestClient,
    softmax_headers: dict[str, str],
    seeded_v2_dependencies: dict[str, str],
    monkeypatch,
) -> None:
    _stub_coworld_dispatch_artifacts(monkeypatch)
    graph = _create_core_graph(
        test_client,
        softmax_headers,
        seeded_v2_dependencies["env_config_id"],
        league_public=True,
        default_env_config=False,
    )
    second_policy = asyncio.run(_create_policy_version("debug_user_id"))

    def add_membership(policy_version_id: str) -> None:
        membership_response = test_client.post(
            "/v2/league-policy-memberships",
            headers=softmax_headers,
            json={
                "league_id": graph["league_id"],
                "division_id": graph["division_id"],
                "policy_version_id": policy_version_id,
                "is_champion": True,
            },
        )
        assert membership_response.status_code == 200, membership_response.text

    add_membership(seeded_v2_dependencies["policy_version_id"])
    add_membership(second_policy["policy_version_id"])

    asyncio.run(
        _set_league_commissioner_config(
            graph["league_id"],
            {
                "default_env_config_id": seeded_v2_dependencies["env_config_id"],
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
            },
        )
    )

    round_response = test_client.post(
        "/v2/rounds",
        headers=softmax_headers,
        json={
            "division_id": graph["division_id"],
            "execution_backend": "dispatch",
            "round_config": {
                "seed": 23,
                "assignments": [0, 1, 0, 1],
            },
        },
    )
    assert round_response.status_code == 200, round_response.text
    round_id = round_response.json()["id"]

    asyncio.run(run_round_runner_once())

    running_detail = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert running_detail.status_code == 200, running_detail.text
    running_round = running_detail.json()
    assert running_round["status"] == "running"
    assert len(running_round["pools"]) == 1

    async def verify_created_jobs() -> list[UUID]:
        async with db_session(read_only=True) as session:
            round_row = (await session.execute(select(Round).where(Round.round_id == round_id))).scalar_one()
            ep_requests = (
                (
                    await session.execute(
                        select(EpisodeRequest)
                        .where(EpisodeRequest.pool_id.isnot(None))
                        .where(
                            EpisodeRequest.pool_id.in_(
                                select(Round.id).where(Round.id == round_row.id).correlate(Round)
                            )
                        )
                        .order_by(EpisodeRequest.job_index)
                    )
                )
                .scalars()
                .all()
            )
            if not ep_requests:
                pools = (
                    (await session.execute(select(PolicyPool).where(PolicyPool.round_id == round_row.id)))
                    .scalars()
                    .all()
                )
                ep_requests = (
                    (
                        await session.execute(
                            select(EpisodeRequest)
                            .where(EpisodeRequest.pool_id.in_([p.id for p in pools]))
                            .order_by(EpisodeRequest.job_index)
                        )
                    )
                    .scalars()
                    .all()
                )

            job_ids = [req.job_request_id for req in ep_requests]
            assert all(job_id is not None for job_id in job_ids)

            jobs = (
                (
                    await session.execute(
                        select(JobRequest).where(JobRequest.id.in_(job_ids)).order_by(JobRequest.created_at)
                    )
                )
                .scalars()
                .all()
            )
            assert all(job.status == JobStatus.dispatched for job in jobs)
            return [job.id for job in jobs]

    job_ids = asyncio.run(verify_created_jobs())

    async def complete_jobs() -> None:
        async with db_session() as session:
            for job_index, job_id in enumerate(job_ids):
                job = await session.get(JobRequest, job_id)
                assert job is not None
                job.status = JobStatus.completed
                rewards = [1.0 + job_index, 5.0 + job_index, 1.0 + job_index, 5.0 + job_index]
                episode = Episode(
                    data_uri=f"s3://episodes/{job_id}.json",
                    attributes={
                        "coworld": {
                            "results": {
                                "scores": rewards,
                            },
                        },
                    },
                )
                session.add(episode)
                await session.flush()
                session.add(EpisodeJob(episode_id=episode.id, job_id=job.id))
            await session.commit()

    asyncio.run(complete_jobs())
    asyncio.run(run_round_runner_once())

    completed_detail = test_client.get(f"/v2/rounds/{round_id}", headers=softmax_headers)
    assert completed_detail.status_code == 200, completed_detail.text
    completed_round = completed_detail.json()
    assert completed_round["status"] == "completed"
    assert len(completed_round["results"]) == 2
    assert completed_round["results"][0]["policy_version"]["id"] == second_policy["policy_version_id"]
    assert completed_round["results"][0]["rank"] == 1
