from __future__ import annotations

import copy
import hashlib
import json
import logging
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.tournament.referees.envs import _GAME_SPECS as GAME_SPECS
from metta.app_backend.v2.leaderboards import DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
from metta.app_backend.v2.models import (
    Coworld,
    Division,
    Game,
    League,
    Mod,
    ModEnvConfig,
)
from metta.common.compat_version import get_compat_version
from mettagrid.config.bitworld_config import BitWorldEnvConfig

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false

logger = logging.getLogger(__name__)

SEED_OWNER = "system"


class SeedBase(BaseModel):
    model_config = ConfigDict(frozen=True)


class ModSeedSpec(SeedBase):
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str
    env_configs: tuple[str, ...]


class DivisionSeedSpec(SeedBase):
    name: str = Field(min_length=1)
    level: int
    description: str | None = None


class LeagueSeedSpec(SeedBase):
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str
    mod_slug: str = Field(min_length=1)
    commissioner_key: str = Field(min_length=1)
    divisions: tuple[DivisionSeedSpec, ...]
    commissioner_config: dict[str, Any] | None = None
    rules: dict[str, Any] | None = None
    public: bool = False
    hidden: bool = False


class GameSeedSpec(SeedBase):
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str
    mods: tuple[ModSeedSpec, ...]
    leagues: tuple[LeagueSeedSpec, ...]


BITWORLD_AMONG_THEM_GAME_NAME = "among_them"
BITWORLD_AMONG_THEM_GAME_ENGINE = "bitworld"
BITWORLD_AMONG_THEM_PLAYER_COUNT = 8
BITWORLD_AMONG_THEM_IMPOSTER_COUNT = 2
BITWORLD_AMONG_THEM_PRACTICE_ENV_NAME = "bitworld_among_them_8p_2imposters"
PAINTARENA_ENV_NAME = "coworld_paintarena_default"
PAINTARENA_COWORLD_NAME = "paintarena"
PAINTARENA_COWORLD_VERSION = "0.1.0"

BASE_SEED_GAME_SPECS: tuple[GameSeedSpec, ...] = (
    GameSeedSpec(
        slug="cogs-vs-clips",
        name="Cogs vs Clips",
        description=(
            "Team-based territory control. Cog agents capture and hold junctions "
            "while Clips expand by seizing adjacent territory."
        ),
        mods=(
            ModSeedSpec(
                slug="cogs-vs-clips-daily",
                name="Cogs vs Clips Daily",
                description="8-agent Machina1 Cogs vs Clips arena for 30-minute daily league rounds.",
                env_configs=("cogsguard_machina_1_8agents",),
            ),
            ModSeedSpec(
                slug="one-score",
                name="OneScore",
                description="8-agent CogsGuard arena on a fixed map. The format used by the main tournament.",
                env_configs=("cogsguard_8agents",),
            ),
            ModSeedSpec(
                slug="four-score",
                name="FourScore",
                description="4-team corner bases with 8 agents per team competing for junction control.",
                env_configs=("four_score_32agents",),
            ),
        ),
        leagues=(
            LeagueSeedSpec(
                slug="cogs-vs-clips-daily",
                name="Cogs vs Clips Daily",
                description=(
                    "Daily Cogs vs Clips league with 30-minute rounds and standings over the rolling 48-round day."
                ),
                mod_slug="cogs-vs-clips-daily",
                commissioner_key="auto",
                public=True,
                commissioner_config={
                    "default_env_config_name": "cogsguard_machina_1_8agents",
                    "default_execution_backend": "dispatch",
                    "minimum_champions": 2,
                    "schedule_interval_minutes": 30,
                    "stages": [
                        {"label": "Round", "num_episodes": 1, "min_episodes_per_entrant": 1},
                    ],
                },
                rules={
                    "division_leaderboard": {
                        "score": "mean_round_score",
                        "rounds": "completed_round_appearances",
                        "window_rounds": DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
                    }
                },
                divisions=(
                    DivisionSeedSpec(name="Daily", level=1, description="Rolling daily Cogs vs Clips division"),
                ),
            ),
            LeagueSeedSpec(
                slug="one-score",
                name="OneScore",
                description="8-agent OneScore league with multi-stage elimination rounds.",
                mod_slug="one-score",
                commissioner_key="auto",
                divisions=(
                    DivisionSeedSpec(name="Bronze", level=1, description="Bronze division"),
                    DivisionSeedSpec(name="Silver", level=2, description="Silver division"),
                ),
            ),
            LeagueSeedSpec(
                slug="four-score",
                name="FourScore",
                description="32-agent FourScore league.",
                mod_slug="four-score",
                commissioner_key="auto",
                divisions=(
                    DivisionSeedSpec(name="Bronze", level=1, description="Bronze division"),
                    DivisionSeedSpec(name="Silver", level=2, description="Silver division"),
                ),
            ),
        ),
    ),
    GameSeedSpec(
        slug="among-them",
        name="Among Them",
        description="Internal BitWorld social deduction tournament.",
        mods=(
            ModSeedSpec(
                slug="among-them",
                name="Among Them",
                description="8-player, 2-imposter BitWorld Among Them self-play.",
                env_configs=(BITWORLD_AMONG_THEM_PRACTICE_ENV_NAME,),
            ),
        ),
        leagues=(
            LeagueSeedSpec(
                slug="among-them-internal",
                name="Among Them Internal",
                description="Internal Among Them practice league with auto-scheduled champion rounds.",
                mod_slug="among-them",
                commissioner_key="auto",
                public=True,
                commissioner_config={
                    "default_env_config_name": BITWORLD_AMONG_THEM_PRACTICE_ENV_NAME,
                    "default_execution_backend": "dispatch",
                    "minimum_champions": 8,
                    "schedule_interval_minutes": 30,
                    "stages": [
                        {"label": "Play-ins", "num_episodes": 1, "min_episodes_per_entrant": 3, "top_k": 8},
                        {"label": "Final", "num_episodes": 5},
                    ],
                },
                rules={
                    "division_leaderboard": {
                        "score": "mean_round_score",
                        "rounds": "completed_round_appearances",
                        "tiebreaker": "best_single_round_rank",
                    }
                },
                divisions=(DivisionSeedSpec(name="Practice", level=1, description="Internal practice division"),),
            ),
            LeagueSeedSpec(
                slug="among-them-daily",
                name="Among Them Daily",
                description=(
                    "Daily Among Them league with 30-minute rounds and standings over the rolling 48-round day."
                ),
                mod_slug="among-them",
                commissioner_key="auto",
                public=True,
                commissioner_config={
                    "default_env_config_name": BITWORLD_AMONG_THEM_PRACTICE_ENV_NAME,
                    "default_execution_backend": "dispatch",
                    "minimum_champions": 8,
                    "schedule_interval_minutes": 30,
                    "stages": [
                        {"label": "Round", "num_episodes": 1, "min_episodes_per_entrant": 1},
                    ],
                },
                rules={
                    "division_leaderboard": {
                        "score": "mean_round_score",
                        "rounds": "completed_round_appearances",
                        "window_rounds": DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
                        "tiebreaker": "best_single_round_rank",
                    }
                },
                divisions=(DivisionSeedSpec(name="Daily", level=1, description="Rolling daily Among Them division"),),
            ),
        ),
    ),
)


PAINTARENA_GAME_SPEC = GameSeedSpec(
    slug="paintarena",
    name="Paint Arena",
    description="Coworld territory painting tournament example.",
    mods=(
        ModSeedSpec(
            slug="paintarena-default",
            name="Paint Arena Default",
            description="Two-player Coworld paint arena using the loaded Coworld manifest.",
            env_configs=(PAINTARENA_ENV_NAME,),
        ),
    ),
    leagues=(
        LeagueSeedSpec(
            slug="paintarena-daily",
            name="Paint Arena Daily",
            description="Coworld paint arena league backed by EpisodeRequests.",
            mod_slug="paintarena-default",
            commissioner_key="auto",
            public=True,
            commissioner_config={
                "default_env_config_name": PAINTARENA_ENV_NAME,
                "default_execution_backend": "dispatch",
                "minimum_champions": 2,
                "schedule_interval_minutes": 30,
                "stages": [
                    {"label": "Round", "num_episodes": 1, "min_episodes_per_entrant": 1},
                ],
            },
            divisions=(DivisionSeedSpec(name="Daily", level=1, description="Rolling daily Paint Arena division"),),
        ),
    ),
)


class CoworldSeedInfo(SeedBase):
    coworld_id: str
    manifest: dict[str, Any]


def _seed_game_specs(coworlds: dict[str, CoworldSeedInfo]) -> tuple[GameSeedSpec, ...]:
    if PAINTARENA_COWORLD_NAME in coworlds:
        return (*BASE_SEED_GAME_SPECS, PAINTARENA_GAME_SPEC)
    return BASE_SEED_GAME_SPECS


def _needed_env_config_names(game_specs: tuple[GameSeedSpec, ...]) -> set[str]:
    return {env_config for game in game_specs for mod in game.mods for env_config in mod.env_configs}


async def _load_seed_coworlds() -> dict[str, CoworldSeedInfo]:
    async with db_session() as session:
        existing = (
            await session.execute(
                select(Coworld)
                .where(
                    Coworld.name == PAINTARENA_COWORLD_NAME,
                    Coworld.version == PAINTARENA_COWORLD_VERSION,
                )
                .order_by(Coworld.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is None:
            return {}
        return {
            PAINTARENA_COWORLD_NAME: CoworldSeedInfo(
                coworld_id=str(existing.coworld_id),
                manifest=existing.manifest,
            )
        }


def _env_config_payload(spec_name: str, coworlds: dict[str, CoworldSeedInfo]) -> tuple[dict[str, Any], str, int]:
    if spec_name == BITWORLD_AMONG_THEM_PRACTICE_ENV_NAME:
        env = BitWorldEnvConfig(
            game_name=BITWORLD_AMONG_THEM_GAME_NAME,
            label="bitworld_among_them",
            seed=0,
            num_players=BITWORLD_AMONG_THEM_PLAYER_COUNT,
            server_config={
                "imposterCount": BITWORLD_AMONG_THEM_IMPOSTER_COUNT,
                "tasksPerPlayer": 8,
                "imposterCooldownTicks": 1200,
                "voteTimerTicks": 600,
            },
        )
        return env.model_dump(mode="json"), BITWORLD_AMONG_THEM_GAME_ENGINE, BITWORLD_AMONG_THEM_PLAYER_COUNT
    if spec_name == PAINTARENA_ENV_NAME:
        paintarena = coworlds[PAINTARENA_COWORLD_NAME]
        manifest = paintarena.manifest
        default_variant = next(variant for variant in manifest["variants"] if variant["id"] == "default")
        return (
            {
                "coworld_id": paintarena.coworld_id,
                "game_config": copy.deepcopy(default_variant["game_config"]),
            },
            "coworld",
            len(manifest["certification"]["players"]),
        )

    spec = GAME_SPECS.get(spec_name)
    if spec is None:
        raise KeyError(f"Unknown v2 seed env config {spec_name!r}")
    env = spec.factory(0, spec.num_agents)
    return env.model_dump(mode="json"), spec.game_engine, spec.num_agents


async def _ensure_env_configs(
    coworlds: dict[str, CoworldSeedInfo],
    game_specs: tuple[GameSeedSpec, ...],
) -> dict[str, UUID]:
    """Ensure every mod's referenced game spec has an env config row.

    Uses the same lookup key (name, compat_version) and serialization
    (model_dump(mode="json") + json.dumps(sort_keys=True)) as the v1
    commissioner so configs are shared between systems.
    """
    needed_specs = _needed_env_config_names(game_specs)
    compat_version = get_compat_version()
    result: dict[str, UUID] = {}

    async with db_session() as session:
        for spec_name in needed_specs:
            config_data, game_engine, num_agents = _env_config_payload(spec_name, coworlds)
            config_hash = hashlib.sha256(json.dumps(config_data, sort_keys=True).encode()).hexdigest()
            existing = (
                await session.execute(
                    select(MettagridEnvConfig).where(
                        MettagridEnvConfig.name == spec_name,
                        col(MettagridEnvConfig.compat_version) == compat_version,
                    )
                )
            ).scalar_one_or_none()

            if existing:
                if existing.config != config_data:
                    existing.config = config_data
                if existing.config_hash != config_hash:
                    existing.config_hash = config_hash
                if existing.game_engine != game_engine:
                    existing.game_engine = game_engine
                if existing.num_agents != num_agents:
                    existing.num_agents = num_agents
                result[spec_name] = existing.id
                continue

            row = MettagridEnvConfig(
                config_hash=config_hash,
                config=config_data,
                game_engine=game_engine,
                name=spec_name,
                compat_version=compat_version,
                num_agents=num_agents,
            )
            session.add(row)
            await session.flush()
            result[spec_name] = row.id
            logger.info("Created env config: %s (compat=%s)", spec_name, compat_version)

        await session.commit()
    return result


async def _ensure_game(game_spec: GameSeedSpec) -> UUID:
    async with db_session() as session:
        existing = (await session.execute(select(Game).where(Game.slug == game_spec.slug))).scalar_one_or_none()
        if existing:
            updated = False
            if existing.name != game_spec.name:
                existing.name = game_spec.name
                updated = True
            if existing.description != game_spec.description:
                existing.description = game_spec.description
                updated = True
            if updated:
                await session.commit()
            return existing.id

        game = Game(
            name=game_spec.name,
            slug=game_spec.slug,
            description=game_spec.description,
            owner_user_id=SEED_OWNER,
        )
        session.add(game)
        await session.commit()
        logger.info("Created game: %s", game_spec.name)
        return game.id


async def _ensure_mods_and_env_configs(
    game_spec: GameSeedSpec, game_id: UUID, env_config_ids: dict[str, UUID]
) -> dict[str, UUID]:
    """Returns {mod_slug: mod_id}."""
    mod_ids: dict[str, UUID] = {}

    async with db_session() as session:
        for mod_spec in game_spec.mods:
            slug = mod_spec.slug
            existing_mod = (
                await session.execute(select(Mod).where(Mod.game_id == game_id, Mod.slug == slug))
            ).scalar_one_or_none()

            if existing_mod:
                if existing_mod.name != mod_spec.name:
                    existing_mod.name = mod_spec.name
                if existing_mod.description != mod_spec.description:
                    existing_mod.description = mod_spec.description
                mod_id = existing_mod.id
            else:
                mod = Mod(
                    game_id=game_id,
                    name=mod_spec.name,
                    slug=mod_spec.slug,
                    description=mod_spec.description,
                    owner_user_id=SEED_OWNER,
                )
                session.add(mod)
                await session.flush()
                mod_id = mod.id
                logger.info("Created mod: %s", mod_spec.name)

            mod_ids[slug] = mod_id

            for spec_name in mod_spec.env_configs:
                env_config_id = env_config_ids[spec_name]
                existing_link = (
                    await session.execute(
                        select(ModEnvConfig).where(
                            ModEnvConfig.mod_id == mod_id,
                            ModEnvConfig.env_config_id == env_config_id,
                        )
                    )
                ).scalar_one_or_none()
                if not existing_link:
                    session.add(ModEnvConfig(mod_id=mod_id, env_config_id=env_config_id))
                    logger.info("Linked mod %s to env_config %s", mod_spec.name, spec_name)

        await session.commit()
    return mod_ids


def _resolve_league_commissioner_config(
    league_spec: LeagueSeedSpec,
    *,
    mod: Mod,
    env_config_ids: dict[str, UUID],
) -> dict[str, Any] | None:
    if league_spec.commissioner_config is None:
        return None

    config = dict(league_spec.commissioner_config)
    default_env_config_name = config.pop("default_env_config_name", None)
    if default_env_config_name is not None:
        config["default_mod_id"] = str(mod.mod_id)
        config["default_env_config_id"] = str(env_config_ids[default_env_config_name])
    return config


async def _ensure_leagues(
    game_spec: GameSeedSpec,
    game_id: UUID,
    mod_ids: dict[str, UUID],
    env_config_ids: dict[str, UUID],
) -> None:
    async with db_session() as session:
        for league_spec in game_spec.leagues:
            existing = (
                await session.execute(select(League).where(League.slug == league_spec.slug))
            ).scalar_one_or_none()
            expected_mod_id = mod_ids[league_spec.mod_slug]
            mod = await session.get(Mod, expected_mod_id)
            assert mod is not None, f"Seed mod {league_spec.mod_slug!r} was not created"
            commissioner_config = _resolve_league_commissioner_config(
                league_spec,
                mod=mod,
                env_config_ids=env_config_ids,
            )

            if existing:
                if existing.game_id != game_id:
                    existing.game_id = game_id
                if existing.mod_id != expected_mod_id:
                    existing.mod_id = expected_mod_id
                if existing.name != league_spec.name:
                    existing.name = league_spec.name
                if existing.description != league_spec.description:
                    existing.description = league_spec.description
                if existing.commissioner_key != league_spec.commissioner_key:
                    existing.commissioner_key = league_spec.commissioner_key
                if existing.commissioner_config != commissioner_config:
                    existing.commissioner_config = commissioner_config
                if existing.rules != league_spec.rules:
                    existing.rules = league_spec.rules
                league_id = existing.id
            else:
                league = League(
                    game_id=game_id,
                    mod_id=expected_mod_id,
                    name=league_spec.name,
                    slug=league_spec.slug,
                    description=league_spec.description,
                    commissioner_key=league_spec.commissioner_key,
                    commissioner_config=commissioner_config,
                    rules=league_spec.rules,
                    public=league_spec.public,
                    hidden=league_spec.hidden,
                )
                session.add(league)
                await session.flush()
                league_id = league.id
                logger.info("Created league: %s", league_spec.name)

            for div_spec in league_spec.divisions:
                existing_div = (
                    await session.execute(
                        select(Division).where(Division.league_id == league_id, Division.name == div_spec.name)
                    )
                ).scalar_one_or_none()
                if not existing_div:
                    session.add(
                        Division(
                            league_id=league_id,
                            name=div_spec.name,
                            level=div_spec.level,
                            description=div_spec.description,
                        )
                    )
                    logger.info("Created division: %s / %s", league_spec.name, div_spec.name)

        await session.commit()


async def seed() -> None:
    """Idempotently ensure all game structure seed data exists."""
    coworlds = await _load_seed_coworlds()
    game_specs = _seed_game_specs(coworlds)
    env_config_ids = await _ensure_env_configs(coworlds, game_specs)
    for game_spec in game_specs:
        game_id = await _ensure_game(game_spec)
        mod_ids = await _ensure_mods_and_env_configs(game_spec, game_id, env_config_ids)
        await _ensure_leagues(game_spec, game_id, mod_ids, env_config_ids)
    logger.info("v2 seed sync complete")
