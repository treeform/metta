from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from metta.app_backend.models.tournament import Season
from metta.app_backend.tournament.commissioners.teams.config import TeamTournamentConfig

if TYPE_CHECKING:
    from metta.app_backend.tournament.commissioners.base import CommissionerBase

logger = logging.getLogger(__name__)


def parse_season_ref(season_ref: str) -> tuple[str, int | None]:
    for delimiter in (":v", ":"):
        name, separator, version_str = season_ref.rpartition(delimiter)
        if not separator:
            continue
        try:
            return name, int(version_str)
        except ValueError:
            return season_ref, None
    return season_ref, None


async def resolve_season(
    session: AsyncSession,
    name: str,
    version: int | None = None,
) -> Season | None:
    if version is not None:
        result = await session.execute(select(Season).where(Season.name == name, Season.version == version))
        return result.scalar_one_or_none()
    result = await session.execute(select(Season).where(Season.name == name, col(Season.canonical).is_(True)))
    return result.scalar_one_or_none()


def get_auto_started_at(team_tournament_config: dict[str, Any] | None) -> datetime | None:
    if team_tournament_config is None:
        return None
    if TeamTournamentConfig.model_validate(team_tournament_config).auto_roll_hour_utc is None:
        return None
    return datetime.now(UTC)


async def get_or_create_season(
    session: AsyncSession,
    commissioner_cls: type[CommissionerBase],
) -> Season:
    existing = await resolve_season(session, commissioner_cls.season_name)
    if existing:
        return existing
    initial_fields: dict[str, Any] = commissioner_cls.get_initial_season_fields()
    team_tournament_config = initial_fields.get("team_tournament_config")

    season = Season(
        name=commissioner_cls.season_name,
        canonical=True,
        compat_version=commissioner_cls.initial_compat_version,
        started_at=get_auto_started_at(team_tournament_config),
        **initial_fields,
    )
    session.add(season)
    await session.flush()
    logger.info(f"Seeded missing season '{commissioner_cls.season_name}'")
    return season


async def get_season_versions(session: AsyncSession, name: str) -> list[Season]:
    result = await session.execute(select(Season).where(Season.name == name).order_by(col(Season.version).desc()))
    return list(result.scalars().all())
