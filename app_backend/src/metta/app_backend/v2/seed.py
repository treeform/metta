from __future__ import annotations

import hashlib
import json
import logging
from uuid import UUID

from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.tournament.referees.envs import _GAME_SPECS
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

GAME_SLUG = "cogs-vs-clips"
GAME_NAME = "Cogs vs Clips"
GAME_DESCRIPTION = (
    "Team-based territory control. Cog agents capture and hold junctions "
    "while Clips expand by seizing adjacent territory."
)

MOD_SPECS: list[dict] = [
    {
        "slug": "one-score",
        "name": "OneScore",
        "description": "8-agent CogsGuard arena on a fixed map. The format used by the main tournament.",
        "env_configs": ["cogsguard_8agents"],
    },
    {
        "slug": "four-score",
        "name": "FourScore",
        "description": "4-team corner bases with 8 agents per team competing for junction control.",
        "env_configs": ["four_score_32agents"],
    },
]

LEAGUE_SPECS: list[dict] = [
    {
        "slug": "one-score",
        "name": "OneScore",
        "description": "8-agent OneScore league with multi-stage elimination rounds.",
        "mod_slug": "one-score",
        "commissioner_key": "auto",
        "divisions": [
            {"name": "Bronze", "level": 1, "description": "Bronze division"},
            {"name": "Silver", "level": 2, "description": "Silver division"},
        ],
    },
    {
        "slug": "four-score",
        "name": "FourScore",
        "description": "32-agent FourScore league.",
        "mod_slug": "four-score",
        "commissioner_key": "auto",
        "divisions": [
            {"name": "Bronze", "level": 1, "description": "Bronze division"},
            {"name": "Silver", "level": 2, "description": "Silver division"},
        ],
    },
]


async def _ensure_env_configs() -> dict[str, UUID]:
    """Ensure every mod's referenced game spec has an env config row.

    Uses the same lookup key (name, compat_version) and serialization
    (model_dump(mode="json") + json.dumps(sort_keys=True)) as the v1
    commissioner so configs are shared between systems.
    """
    needed_specs = {spec_name for mod in MOD_SPECS for spec_name in mod["env_configs"]}
    compat_version = get_compat_version()
    result: dict[str, UUID] = {}

    async with db_session() as session:
        for spec_name in needed_specs:
            spec = _GAME_SPECS[spec_name]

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

            config_obj = spec.factory(0, spec.num_agents)
            config_data = config_obj.model_dump(mode="json")
            config_hash = hashlib.sha256(json.dumps(config_data, sort_keys=True).encode()).hexdigest()

            row = MettagridEnvConfig(
                config_hash=config_hash,
                config=config_data,
                name=spec_name,
                compat_version=compat_version,
                num_agents=spec.num_agents,
            )
            session.add(row)
            await session.flush()
            result[spec_name] = row.id
            logger.info("Created env config: %s (compat=%s)", spec_name, compat_version)

        await session.commit()
    return result


async def _ensure_game() -> UUID:
    async with db_session() as session:
        existing = (await session.execute(select(Game).where(Game.slug == GAME_SLUG))).scalar_one_or_none()
        if existing:
            return existing.id

        game = Game(name=GAME_NAME, slug=GAME_SLUG, description=GAME_DESCRIPTION, owner_user_id=SEED_OWNER)
        session.add(game)
        await session.commit()
        logger.info("Created game: %s", GAME_NAME)
        return game.id


async def _ensure_mods_and_env_configs(game_id: UUID, env_config_ids: dict[str, UUID]) -> dict[str, UUID]:
    """Returns {mod_slug: mod_id}."""
    mod_ids: dict[str, UUID] = {}

    async with db_session() as session:
        for mod_spec in MOD_SPECS:
            slug = mod_spec["slug"]
            existing_mod = (
                await session.execute(select(Mod).where(Mod.game_id == game_id, Mod.slug == slug))
            ).scalar_one_or_none()

            if existing_mod:
                mod_id = existing_mod.id
            else:
                mod = Mod(
                    game_id=game_id,
                    name=mod_spec["name"],
                    slug=slug,
                    description=mod_spec["description"],
                    owner_user_id=SEED_OWNER,
                )
                session.add(mod)
                await session.flush()
                mod_id = mod.id
                logger.info("Created mod: %s", mod_spec["name"])

            mod_ids[slug] = mod_id

            for spec_name in mod_spec["env_configs"]:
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
                    logger.info("Linked mod %s to env_config %s", mod_spec["name"], spec_name)

        await session.commit()
    return mod_ids


async def _ensure_leagues(game_id: UUID, mod_ids: dict[str, UUID]) -> None:
    async with db_session() as session:
        for league_spec in LEAGUE_SPECS:
            existing = (
                await session.execute(select(League).where(League.slug == league_spec["slug"]))
            ).scalar_one_or_none()

            if existing:
                expected_mod_id = mod_ids[league_spec["mod_slug"]]
                if existing.game_id != game_id:
                    existing.game_id = game_id
                if existing.mod_id != expected_mod_id:
                    existing.mod_id = expected_mod_id
                if existing.name != league_spec["name"]:
                    existing.name = league_spec["name"]
                if existing.description != league_spec["description"]:
                    existing.description = league_spec["description"]
                if existing.commissioner_key != league_spec["commissioner_key"]:
                    existing.commissioner_key = league_spec["commissioner_key"]
                league_id = existing.id
            else:
                league = League(
                    game_id=game_id,
                    mod_id=mod_ids[league_spec["mod_slug"]],
                    name=league_spec["name"],
                    slug=league_spec["slug"],
                    description=league_spec["description"],
                    commissioner_key=league_spec["commissioner_key"],
                )
                session.add(league)
                await session.flush()
                league_id = league.id
                logger.info("Created league: %s", league_spec["name"])

            for div_spec in league_spec["divisions"]:
                existing_div = (
                    await session.execute(
                        select(Division).where(Division.league_id == league_id, Division.name == div_spec["name"])
                    )
                ).scalar_one_or_none()
                if not existing_div:
                    session.add(
                        Division(
                            league_id=league_id,
                            name=div_spec["name"],
                            level=div_spec["level"],
                            description=div_spec.get("description"),
                        )
                    )
                    logger.info("Created division: %s / %s", league_spec["name"], div_spec["name"])

        await session.commit()


async def seed() -> None:
    """Idempotently ensure all game structure seed data exists."""
    env_config_ids = await _ensure_env_configs()
    game_id = await _ensure_game()
    mod_ids = await _ensure_mods_and_env_configs(game_id, env_config_ids)
    await _ensure_leagues(game_id, mod_ids)
    logger.info("v2 seed sync complete")
