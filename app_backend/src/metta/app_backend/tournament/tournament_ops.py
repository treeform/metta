# pyright: reportArgumentType=false
from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import (
    MembershipAction,
    MembershipChange,
    Pool,
    PoolPlayer,
)


class MembershipChangeRequest(BaseModel):
    pool_name: str
    policy_version_id: UUID
    action: MembershipAction
    notes: str | None = None


logger = logging.getLogger(__name__)


async def apply_membership_changes(
    session: AsyncSession,
    pools: dict[str, Pool],
    changes: list[MembershipChangeRequest],
) -> None:
    if not changes:
        return

    all_pool_ids = {p.id for p in pools.values()}
    all_pv_ids = {c.policy_version_id for c in changes}

    existing_players: dict[tuple[UUID, UUID], PoolPlayer] = {}
    if all_pool_ids and all_pv_ids:
        result = await session.execute(
            select(PoolPlayer)
            .where(col(PoolPlayer.pool_id).in_(all_pool_ids))
            .where(col(PoolPlayer.policy_version_id).in_(all_pv_ids))
        )
        for player in result.scalars().all():
            existing_players[(player.pool_id, player.policy_version_id)] = player

    sorted_changes = sorted(changes, key=lambda c: (c.policy_version_id, c.action))
    ts = datetime.now(UTC)

    for change in sorted_changes:
        pool = pools.get(change.pool_name)
        if not pool:
            continue
        key = (pool.id, change.policy_version_id)

        if change.action == MembershipAction.add:
            if key in existing_players:
                continue
            player = PoolPlayer(
                pool_id=pool.id,
                policy_version_id=change.policy_version_id,
            )
            session.add(player)
            await session.flush()
            session.add(
                MembershipChange(
                    pool_player_id=player.id,
                    action=MembershipAction.add,
                    notes=change.notes,
                    created_at=ts,
                )
            )
            existing_players[key] = player
            logger.info(f"Added {change.policy_version_id} to pool '{change.pool_name}'")

        elif change.action == MembershipAction.remove:
            player = existing_players.get(key)
            if player and not player.retired:
                player.retired = True
                session.add(
                    MembershipChange(
                        pool_player_id=player.id,
                        action=MembershipAction.remove,
                        notes=change.notes,
                        created_at=ts,
                    )
                )
                logger.info(f"Retired {change.policy_version_id} from pool '{change.pool_name}'")

    await session.commit()


async def replace_in_entry_pool(
    session: AsyncSession,
    entry_pool: Pool,
    policy_version_id: UUID,
) -> MembershipChangeRequest | None:
    policy_id = (
        await session.execute(select(PolicyVersion.policy_id).where(PolicyVersion.id == policy_version_id))
    ).scalar_one()

    existing = (
        await session.execute(
            select(PoolPlayer)
            .join(PoolPlayer.policy_version)
            .where(
                PoolPlayer.pool_id == entry_pool.id,
                col(PoolPlayer.retired).is_(False),
                PolicyVersion.policy_id == policy_id,
            )
        )
    ).scalar_one_or_none()

    if existing is None or existing.policy_version_id == policy_version_id:
        return None

    return MembershipChangeRequest(
        pool_name=entry_pool.name or "",
        policy_version_id=existing.policy_version_id,
        action=MembershipAction.remove,
        notes=f"Replaced by newer version {policy_version_id}",
    )
