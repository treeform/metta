from __future__ import annotations

import hashlib
import json
import logging
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.tournament.referees.bitworld import BitWorldSelfPlayReferee
from metta.app_backend.tournament.referees.envs import _GAME_SPECS as METTAGRID_GAME_SPECS
from metta.app_backend.v2.models import (
    Division,
    Game,
    League,
    Mod,
    ModEnvConfig,
)
from metta.common.compat_version import get_compat_version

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


class GameSeedSpec(SeedBase):
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str
    mods: tuple[ModSeedSpec, ...]
    leagues: tuple[LeagueSeedSpec, ...]


BITWORLD_AMONG_THEM_REFEREE = BitWorldSelfPlayReferee()
BITWORLD_AMONG_THEM_ENV_NAME = BITWORLD_AMONG_THEM_REFEREE.env_name

SEED_GAME_SPECS: tuple[GameSeedSpec, ...] = (
    GameSeedSpec(
        slug="cogs-vs-clips",
        name="Cogs vs Clips",
        description=(
            "Team-based territory control. Cog agents capture and hold junctions "
            "while Clips expand by seizing adjacent territory."
        ),
        mods=(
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
                description="5-player BitWorld Among Them self-play.",
                env_configs=(BITWORLD_AMONG_THEM_ENV_NAME,),
            ),
        ),
        leagues=(
            LeagueSeedSpec(
                slug="among-them-internal",
                name="Among Them Internal",
                description="Internal Among Them league for validating BitWorld tournament flow.",
                mod_slug="among-them",
                commissioner_key="manual",
                divisions=(DivisionSeedSpec(name="Practice", level=1, description="Internal practice division"),),
            ),
        ),
    ),
)


def _needed_env_config_names() -> set[str]:
    return {env_config for game in SEED_GAME_SPECS for mod in game.mods for env_config in mod.env_configs}


def _env_config_payload(spec_name: str) -> tuple[dict[str, Any], str, int]:
    if spec_name in METTAGRID_GAME_SPECS:
        spec = METTAGRID_GAME_SPECS[spec_name]
        return spec.factory(0, spec.num_agents).model_dump(mode="json"), "mettagrid", spec.num_agents

    if spec_name == BITWORLD_AMONG_THEM_ENV_NAME:
        return (
            BITWORLD_AMONG_THEM_REFEREE.make_env(0).model_dump(mode="json"),
            BITWORLD_AMONG_THEM_REFEREE.game_engine,
            BITWORLD_AMONG_THEM_REFEREE.num_agents,
        )

    raise KeyError(f"Unknown v2 seed env config {spec_name!r}")


async def _ensure_env_configs() -> dict[str, UUID]:
    """Ensure every mod's referenced game spec has an env config row.

    Uses the same lookup key (name, compat_version) and serialization
    (model_dump(mode="json") + json.dumps(sort_keys=True)) as the v1
    commissioner so configs are shared between systems.
    """
    needed_specs = _needed_env_config_names()
    compat_version = get_compat_version()
    result: dict[str, UUID] = {}

    async with db_session() as session:
        for spec_name in needed_specs:
            existing = (
                await session.execute(
                    select(MettagridEnvConfig).where(
                        MettagridEnvConfig.name == spec_name,
                        col(MettagridEnvConfig.compat_version) == compat_version,
                    )
                )
            ).scalar_one_or_none()

            if existing:
                result[spec_name] = existing.id
                continue

            config_data, game_engine, num_agents = _env_config_payload(spec_name)
            config_hash = hashlib.sha256(json.dumps(config_data, sort_keys=True).encode()).hexdigest()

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


async def _ensure_leagues(game_spec: GameSeedSpec, game_id: UUID, mod_ids: dict[str, UUID]) -> None:
    async with db_session() as session:
        for league_spec in game_spec.leagues:
            existing = (
                await session.execute(select(League).where(League.slug == league_spec.slug))
            ).scalar_one_or_none()

            if existing:
                expected_mod_id = mod_ids[league_spec.mod_slug]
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
                if existing.commissioner_config != league_spec.commissioner_config:
                    existing.commissioner_config = league_spec.commissioner_config
                league_id = existing.id
            else:
                league = League(
                    game_id=game_id,
                    mod_id=mod_ids[league_spec.mod_slug],
                    name=league_spec.name,
                    slug=league_spec.slug,
                    description=league_spec.description,
                    commissioner_key=league_spec.commissioner_key,
                    commissioner_config=league_spec.commissioner_config,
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
    env_config_ids = await _ensure_env_configs()
    for game_spec in SEED_GAME_SPECS:
        game_id = await _ensure_game(game_spec)
        mod_ids = await _ensure_mods_and_env_configs(game_spec, game_id, env_config_ids)
        await _ensure_leagues(game_spec, game_id, mod_ids)
    logger.info("v2 seed sync complete")
