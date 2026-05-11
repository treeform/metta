from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any
from uuid import UUID

from coworld.manifest_validation import validate_coworld_manifest_game_configs
from coworld.types import CoworldManifest

# pyright: reportAttributeAccessIssue=false
# SQLModel fields support SQLAlchemy ordering methods at runtime.
from pydantic import BaseModel, Field
from sqlmodel import col, select

from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2.models import Coworld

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


async def latest_coworld_runtime_config(session: Any, coworld_name: str) -> CoworldRuntimeConfig:
    coworld = (
        await session.execute(
            select(Coworld)
            .where(Coworld.name == coworld_name)
            .order_by(Coworld.created_at.desc(), Coworld.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    assert coworld is not None, f"Coworld {coworld_name!r} not found"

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
