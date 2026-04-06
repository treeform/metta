# pyright: reportArgumentType=false
import argparse
import asyncio
import logging
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.models.tournament import (
    MembershipAction,
    MembershipChange,
    Pool,
    PoolPlayer,
    Season,
)
from metta.app_backend.tournament.season_resolver import get_auto_started_at

logger = logging.getLogger(__name__)

TEAM_ENTRY_POOL = "entry"


async def roll_season_version(
    session: AsyncSession,
    season_name: str,
    *,
    overrides: dict[str, str | None] | None = None,
    team_tournament_config: dict[str, Any] | None = None,
) -> Season:
    old_season = (
        await session.execute(
            select(Season)
            .where(Season.name == season_name, col(Season.canonical).is_(True))
            .options(selectinload(Season.pools))
        )
    ).scalar_one_or_none()

    if not old_season:
        raise ValueError(f"No canonical season found for '{season_name}'")

    overrides = overrides or {}
    compat_version = overrides.get("compat_version", old_season.compat_version)
    effective_team_config = (
        deepcopy(team_tournament_config)
        if team_tournament_config is not None
        else deepcopy(old_season.team_tournament_config)
    )

    is_team = effective_team_config is not None

    old_season.disabled_at = datetime.now(UTC)
    old_season.canonical = False

    new_season = Season(
        name=season_name,
        version=old_season.version + 1,
        canonical=True,
        disabled_at=None,
        public=old_season.public,
        hidden=old_season.hidden,
        compat_version=compat_version,
        started_at=get_auto_started_at(effective_team_config),
        team_tournament_config=effective_team_config,
    )
    session.add(new_season)
    await session.flush()

    if is_team:
        new_entry_pool = Pool(season_id=new_season.id, name=TEAM_ENTRY_POOL)
        session.add(new_entry_pool)
        await session.flush()

        old_entry = next((p for p in old_season.pools if p.name == TEAM_ENTRY_POOL), None)
        if old_entry is not None:
            active_policy_ids = {
                p.policy_version_id
                for p in (
                    await session.execute(
                        select(PoolPlayer).where(PoolPlayer.pool_id == old_entry.id, col(PoolPlayer.retired).is_(False))
                    )
                )
                .scalars()
                .all()
            }
            for policy_version_id in active_policy_ids:
                new_player = PoolPlayer(
                    pool_id=new_entry_pool.id,
                    policy_version_id=policy_version_id,
                    retired=False,
                )
                session.add(new_player)
                await session.flush()
                session.add(
                    MembershipChange(
                        pool_player_id=new_player.id,
                        action=MembershipAction.add,
                        notes=f"Migrated from v{old_season.version}",
                    )
                )
            logger.info(
                "Migrated %s active members from entry pool to new season v%s",
                len(active_policy_ids),
                new_season.version,
            )
    else:
        for old_pool in old_season.pools:
            session.add(Pool(season_id=new_season.id, name=old_pool.name))

    logger.info(
        "Rolled season '%s' from v%s to v%s (team=%s)",
        season_name,
        old_season.version,
        new_season.version,
        is_team,
    )

    await session.commit()
    return new_season


def roll_season(
    season_name: str,
    *,
    compat_version: str | None = None,
) -> None:
    from metta.app_backend.database import db_session  # noqa: PLC0415
    from metta.app_backend.tournament.registry import SEASONS  # noqa: PLC0415

    commissioner_cls = SEASONS.get(season_name)
    if not commissioner_cls:
        raise ValueError(f"Unknown season '{season_name}', expected one of {list(SEASONS)}")
    initial_season_fields = commissioner_cls.get_initial_season_fields()
    team_tournament_config = initial_season_fields.get("team_tournament_config")

    overrides: dict[str, str | None] = {}
    if compat_version is not None:
        overrides["compat_version"] = compat_version

    async def run() -> None:
        async with db_session() as session:
            new_season = await roll_season_version(
                session,
                season_name,
                overrides=overrides,
                team_tournament_config=team_tournament_config,
            )
            print(f"Rolled {season_name} to v{new_season.version} (compat={new_season.compat_version})")

    asyncio.run(run())


def main() -> None:
    from metta.app_backend.tournament.registry import SEASONS  # noqa: PLC0415

    parser = argparse.ArgumentParser(description="Roll a tournament season to a new version")
    parser.add_argument("season_name", help=f"Season to roll (one of {list(SEASONS)})")
    parser.add_argument("--compat-version", help="Set compat version on the new season (default: carry forward)")
    args = parser.parse_args()

    if args.season_name not in SEASONS:
        parser.error(f"Unknown season '{args.season_name}', expected one of {list(SEASONS)}")
    roll_season(
        args.season_name,
        compat_version=args.compat_version,
    )


if __name__ == "__main__":
    main()
