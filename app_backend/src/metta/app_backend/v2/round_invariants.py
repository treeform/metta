from collections.abc import Iterable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from metta.app_backend.v2.models import Division, Round, RoundStatus

ACTIVE_ROUND_STATUSES = (RoundStatus.pending, RoundStatus.claimed, RoundStatus.running)


def _sorted_division_ids(division_ids: Iterable[UUID]) -> list[UUID]:
    return sorted(set(division_ids), key=str)


async def lock_round_divisions(session: AsyncSession, division_ids: Iterable[UUID]) -> None:
    ids = _sorted_division_ids(division_ids)
    if not ids:
        return

    await session.execute(
        select(Division.id).where(col(Division.id).in_(ids)).order_by(col(Division.id)).with_for_update()
    )


async def load_active_rounds_by_division(session: AsyncSession, division_ids: Iterable[UUID]) -> dict[UUID, Round]:
    ids = _sorted_division_ids(division_ids)
    if not ids:
        return {}

    rows = await session.execute(
        select(Round)
        .where(col(Round.division_id).in_(ids))
        .where(col(Round.status).in_(ACTIVE_ROUND_STATUSES))
        .order_by(col(Round.created_at).desc())
    )

    active_rounds: dict[UUID, Round] = {}
    for round_row in rows.scalars().all():
        active_rounds.setdefault(round_row.division_id, round_row)
    return active_rounds
