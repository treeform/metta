from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID

from coworld.manifest_validation import validate_coworld_manifest_game_configs
from coworld.types import CoworldManifest
from packaging.utils import canonicalize_version

# pyright: reportAttributeAccessIssue=false
# SQLModel fields support SQLAlchemy ordering methods at runtime.
from packaging.version import Version
from pydantic import BaseModel, Field
from sqlmodel import col, select

from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2.models import Coworld, CoworldId, Game, GamePublic, League, LeaguePublic

_ENV_CONFIG_SLUG_RE = re.compile(r"[^a-z0-9_]+")


class CoworldRuntimeConfig(BaseModel):
    env_config_id: UUID
    coworld_id: str = Field(min_length=1)
    variant_id: str = Field(min_length=1)
    game_config: dict[str, Any]
    num_agents: int = Field(gt=0)


def _env_config_slug(value: str) -> str:
    slug = _ENV_CONFIG_SLUG_RE.sub("_", value.lower()).strip("_")
    return slug or "variant"


def normalize_coworld_version(version: str) -> str:
    return str(Version(version))


def coworld_version_key(version: str) -> str:
    return canonicalize_version(version)


def coworld_upload_should_be_canonical(version: str, existing_coworlds: Iterable[Coworld]) -> bool:
    return all(Version(version) > Version(row.version) for row in existing_coworlds)


def canonical_coworld(coworlds: Iterable[Coworld]) -> Coworld:
    rows = [row for row in coworlds if row.canonical]
    assert len(rows) == 1, "canonical coworld selection requires exactly one canonical row"
    return rows[0]


async def canonical_coworlds_by_name(session: Any, coworld_names: Iterable[str]) -> dict[str, Coworld]:
    names = sorted(set(coworld_names))
    if not names:
        return {}

    rows = (
        (
            await session.execute(
                select(Coworld).where(col(Coworld.name).in_(names)).where(col(Coworld.canonical).is_(True))
            )
        )
        .scalars()
        .all()
    )
    canonical_by_name: dict[str, Coworld] = {}
    for row in rows:
        assert row.name not in canonical_by_name, f"Multiple canonical Coworlds found for {row.name!r}"
        canonical_by_name[row.name] = row
    return canonical_by_name


async def canonical_coworld_for_name(session: Any, coworld_name: str) -> Coworld:
    coworlds = await canonical_coworlds_by_name(session, [coworld_name])
    coworld = coworlds.get(coworld_name)
    assert coworld is not None, f"Coworld {coworld_name!r} not found"
    return coworld


async def canonical_coworld_ids_by_name(session: Any, coworld_names: Iterable[str]) -> dict[str, CoworldId]:
    coworlds = await canonical_coworlds_by_name(session, coworld_names)
    return {name: coworld.coworld_id for name, coworld in coworlds.items()}


def game_public_with_canonical_coworld(
    game: Game,
    coworld_ids_by_name: Mapping[str, CoworldId],
) -> GamePublic:
    public = GamePublic.model_validate(game)
    if game.coworld_name:
        public.coworld_id = coworld_ids_by_name.get(game.coworld_name)
    return public


def league_public_with_canonical_coworld(
    league: League,
    coworld_ids_by_name: Mapping[str, CoworldId],
) -> LeaguePublic:
    public = LeaguePublic.model_validate(league)
    public.game = game_public_with_canonical_coworld(league.game, coworld_ids_by_name)
    if league.mod is not None and public.mod is not None:
        public.mod.game = game_public_with_canonical_coworld(league.mod.game, coworld_ids_by_name)
    return public


async def _ensure_coworld_env_config(
    session: Any,
    *,
    coworld: Coworld,
    coworld_name: str,
    variant_id: str,
    game_config: dict[str, Any],
    num_agents: int,
) -> MettagridEnvConfig:
    config = {
        "coworld_id": str(coworld.coworld_id),
        "game_config": copy.deepcopy(game_config),
    }
    config_hash = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    existing = (
        await session.execute(
            select(MettagridEnvConfig)
            .where(MettagridEnvConfig.config_hash == config_hash)
            .where(MettagridEnvConfig.game_engine == "coworld")
            .order_by(MettagridEnvConfig.created_at.desc(), MettagridEnvConfig.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    env_config = MettagridEnvConfig(
        config_hash=config_hash,
        config=config,
        game_engine="coworld",
        name=f"coworld_{_env_config_slug(coworld_name)}_{_env_config_slug(variant_id)}_{config_hash[:12]}",
        compat_version=None,
        num_agents=num_agents,
    )
    session.add(env_config)
    await session.flush()
    return env_config


async def canonical_coworld_runtime_config(session: Any, coworld_name: str) -> CoworldRuntimeConfig:
    coworld = await canonical_coworld_for_name(session, coworld_name)
    manifest = CoworldManifest.model_validate(coworld.manifest)
    num_agents = validate_coworld_manifest_game_configs(manifest)
    variant = manifest.variants[0]
    env_config = await _ensure_coworld_env_config(
        session,
        coworld=coworld,
        coworld_name=coworld_name,
        variant_id=variant.id,
        game_config=variant.game_config,
        num_agents=num_agents,
    )
    return CoworldRuntimeConfig(
        env_config_id=env_config.id,
        coworld_id=str(coworld.coworld_id),
        variant_id=variant.id,
        game_config=copy.deepcopy(variant.game_config),
        num_agents=num_agents,
    )


async def coworld_name_exists(session: Any, coworld_name: str) -> bool:
    return (
        await session.execute(select(Coworld.id).where(col(Coworld.name) == coworld_name).limit(1))
    ).scalar_one_or_none() is not None
