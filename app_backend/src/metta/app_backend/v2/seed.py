from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from coworld.manifest_validation import validate_coworld_manifest_game_configs
from coworld.types import CoworldManifest
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, update
from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.tournament.referees.envs import _GAME_SPECS as GAME_SPECS
from metta.app_backend.v2.coworlds import canonical_coworlds_by_name
from metta.app_backend.v2.leaderboards import DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
from metta.app_backend.v2.models import (
    Division,
    Game,
    League,
    LeaguePolicyMembership,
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
    sync_env_configs: bool = False


class DivisionSeedSpec(SeedBase):
    name: str = Field(min_length=1)
    level: int
    description: str | None = None


class LeagueSeedSpec(SeedBase):
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str
    mod_slug: str | None = Field(default=None, min_length=1)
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
    coworld_name: str | None = Field(default=None, min_length=1)
    mods: tuple[ModSeedSpec, ...]
    leagues: tuple[LeagueSeedSpec, ...]


SEEDED_COWORLD_NAMES = frozenset({"among_them", "cogs_vs_clips", "paintarena"})
MIN_SEEDED_COWORLD_CHAMPIONS = 5
AMONG_THEM_SEEDED_APPEARANCES_PER_ENTRANT = 32
_ENV_CONFIG_SLUG_RE = re.compile(r"[^a-z0-9_]+")

BASE_SEED_GAME_SPECS: tuple[GameSeedSpec, ...] = ()


class CoworldSeedInfo(SeedBase):
    name: str
    coworld_id: str
    manifest: CoworldManifest
    player_count: int


def _coworld_game_specs(coworlds: dict[str, CoworldSeedInfo]) -> tuple[GameSeedSpec, ...]:
    return tuple(_coworld_game_spec(coworld) for coworld in coworlds.values())


def _env_config_slug(value: str) -> str:
    slug = _ENV_CONFIG_SLUG_RE.sub("_", value.lower()).strip("_")
    return slug or "variant"


def _coworld_display_name(name: str) -> str:
    return re.sub(r"\bVs\b", "vs", name.replace("_", " ").replace("-", " ").title())


def _coworld_slug(name: str) -> str:
    slug = _env_config_slug(name).replace("_", "-")
    if slug in {game_spec.slug for game_spec in BASE_SEED_GAME_SPECS}:
        return f"{slug}-coworld"
    return slug


def _coworld_minimum_champions(coworld: CoworldSeedInfo) -> int:
    if coworld.name == "among_them":
        return coworld.player_count
    return min(MIN_SEEDED_COWORLD_CHAMPIONS, coworld.player_count)


def _coworld_game_spec(coworld: CoworldSeedInfo) -> GameSeedSpec:
    coworld_slug = _coworld_slug(coworld.name)
    display_name = _coworld_display_name(coworld.manifest.game.name)
    is_among_them = coworld.name == "among_them"
    minimum_champions = _coworld_minimum_champions(coworld)
    commissioner_key = "among_them" if is_among_them else "auto"
    stages = (
        [
            {
                "label": "Role-balanced round",
                "num_episodes": AMONG_THEM_SEEDED_APPEARANCES_PER_ENTRANT,
                "min_episodes_per_entrant": AMONG_THEM_SEEDED_APPEARANCES_PER_ENTRANT,
            }
        ]
        if is_among_them
        else [
            {"label": "Round", "num_episodes": 1, "min_episodes_per_entrant": 1},
        ]
    )
    score_rule = "among_them_role_win_rate" if is_among_them else "mean_round_score"
    schedule_interval_minutes = 10 if is_among_them else 30
    return GameSeedSpec(
        slug=coworld_slug,
        name=display_name,
        description=coworld.manifest.game.description,
        coworld_name=coworld.name,
        mods=(),
        leagues=(
            LeagueSeedSpec(
                slug=f"{coworld_slug}-daily",
                name=f"{display_name} Daily",
                description=f"Daily {display_name} Coworld league backed by EpisodeRequests.",
                commissioner_key=commissioner_key,
                public=True,
                commissioner_config={
                    "default_execution_backend": "dispatch",
                    "minimum_champions": minimum_champions,
                    "schedule_interval_minutes": schedule_interval_minutes,
                    "stages": stages,
                },
                rules={
                    "division_leaderboard": {
                        "score": score_rule,
                        "rounds": "completed_round_appearances",
                        "window_rounds": DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW,
                    }
                },
                divisions=(
                    DivisionSeedSpec(name="Daily", level=1, description=f"Rolling daily {display_name} division"),
                ),
            ),
        ),
    )


def _needed_env_config_names(game_specs: tuple[GameSeedSpec, ...]) -> set[str]:
    return {env_config for game in game_specs for mod in game.mods for env_config in mod.env_configs}


async def _load_seed_coworlds() -> dict[str, CoworldSeedInfo]:
    if not SEEDED_COWORLD_NAMES:
        return {}

    async with db_session() as session:
        rows = await canonical_coworlds_by_name(session, SEEDED_COWORLD_NAMES)

    coworlds = {}
    for row in rows.values():
        manifest = CoworldManifest.model_validate(row.manifest)
        coworlds[row.name] = CoworldSeedInfo(
            name=row.name,
            coworld_id=str(row.coworld_id),
            manifest=manifest,
            player_count=validate_coworld_manifest_game_configs(manifest),
        )
    return coworlds


def _env_config_payload(spec_name: str) -> tuple[dict[str, Any], str, int]:
    spec = GAME_SPECS.get(spec_name)
    if spec is None:
        raise KeyError(f"Unknown v2 seed env config {spec_name!r}")
    env = spec.factory(0, spec.num_agents)
    return env.model_dump(mode="json"), spec.game_engine, spec.num_agents


async def _ensure_env_configs(game_specs: tuple[GameSeedSpec, ...]) -> dict[str, UUID]:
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
            config_data, game_engine, num_agents = _env_config_payload(spec_name)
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
        existing = None
        if game_spec.coworld_name is not None:
            existing = (
                await session.execute(select(Game).where(Game.coworld_name == game_spec.coworld_name))
            ).scalar_one_or_none()
        if existing is None:
            existing = (await session.execute(select(Game).where(Game.slug == game_spec.slug))).scalar_one_or_none()
        if existing:
            updated = False
            if existing.name != game_spec.name:
                existing.name = game_spec.name
                updated = True
            if existing.description != game_spec.description:
                existing.description = game_spec.description
                updated = True
            if existing.coworld_name != game_spec.coworld_name:
                existing.coworld_name = game_spec.coworld_name
                updated = True
            if updated:
                await session.commit()
            return existing.id

        game = Game(
            name=game_spec.name,
            slug=game_spec.slug,
            coworld_name=game_spec.coworld_name,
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

            expected_env_config_ids = {env_config_ids[spec_name] for spec_name in mod_spec.env_configs}
            if mod_spec.sync_env_configs:
                await session.execute(
                    delete(ModEnvConfig).where(
                        ModEnvConfig.mod_id == mod_id,
                        col(ModEnvConfig.env_config_id).not_in(expected_env_config_ids),
                    )
                )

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


async def _delete_stale_seed_mods(game_spec: GameSeedSpec, game_id: UUID) -> None:
    expected_slugs = {mod_spec.slug for mod_spec in game_spec.mods}
    stale_mods = delete(Mod).where(Mod.game_id == game_id, Mod.owner_user_id == SEED_OWNER)
    if expected_slugs:
        stale_mods = stale_mods.where(col(Mod.slug).not_in(expected_slugs))
    async with db_session() as session:
        await session.execute(stale_mods)
        await session.commit()


def _resolve_league_commissioner_config(
    league_spec: LeagueSeedSpec,
    *,
    env_config_ids: dict[str, UUID],
) -> dict[str, Any] | None:
    if league_spec.commissioner_config is None:
        return None

    config = dict(league_spec.commissioner_config)
    default_env_config_name = config.pop("default_env_config_name", None)
    if default_env_config_name is not None:
        config["default_env_config_id"] = str(env_config_ids[default_env_config_name])
    default_env_config_names = config.pop("default_env_config_names", None)
    if default_env_config_names is not None:
        config["default_env_config_ids"] = [str(env_config_ids[name]) for name in default_env_config_names]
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
            expected_mod_id = None if league_spec.mod_slug is None else mod_ids[league_spec.mod_slug]
            mod = None if expected_mod_id is None else await session.get(Mod, expected_mod_id)
            assert expected_mod_id is None or mod is not None, f"Seed mod {league_spec.mod_slug!r} was not created"
            commissioner_config = _resolve_league_commissioner_config(
                league_spec,
                env_config_ids=env_config_ids,
            )

            if existing:
                league_backend_changed = existing.mod_id != expected_mod_id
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
                if existing.disabled_at is not None:
                    existing.disabled_at = None
                if league_spec.hidden and existing.public != league_spec.public:
                    existing.public = league_spec.public
                if league_spec.hidden and existing.hidden != league_spec.hidden:
                    existing.hidden = league_spec.hidden
                if league_backend_changed:
                    await session.execute(
                        update(LeaguePolicyMembership)
                        .where(
                            LeaguePolicyMembership.league_id == existing.id,
                            col(LeaguePolicyMembership.is_active).is_(True),
                        )
                        .values(is_active=False, end_time=datetime.now(UTC))
                    )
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
    game_specs = BASE_SEED_GAME_SPECS
    env_config_ids = await _ensure_env_configs(game_specs)
    for game_spec in game_specs:
        game_id = await _ensure_game(game_spec)
        mod_ids = await _ensure_mods_and_env_configs(game_spec, game_id, env_config_ids)
        await _ensure_leagues(game_spec, game_id, mod_ids, env_config_ids)
        await _delete_stale_seed_mods(game_spec, game_id)
    logger.info("v2 seed sync complete")


async def reconcile_seed_coworld_leagues() -> None:
    """Reconcile coworld-backed seed leagues against canonical coworlds."""
    coworlds = await _load_seed_coworlds()
    game_specs = _coworld_game_specs(coworlds)
    if not game_specs:
        return

    env_config_ids = await _ensure_env_configs(game_specs)
    for game_spec in game_specs:
        game_id = await _ensure_game(game_spec)
        mod_ids = await _ensure_mods_and_env_configs(game_spec, game_id, env_config_ids)
        await _ensure_leagues(game_spec, game_id, mod_ids, env_config_ids)
        await _delete_stale_seed_mods(game_spec, game_id)
    logger.info("v2 coworld league sync complete")
