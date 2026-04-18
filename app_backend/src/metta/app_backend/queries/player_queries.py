from __future__ import annotations

import hashlib

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext
from metta.app_backend.models.players import Player
from metta.app_backend.user_data import load_user_id


async def _default_player_name(user: AuthContext) -> str:
    resolved = await load_user_id(user.id)
    if resolved is not None and resolved.name:
        return resolved.name.strip()
    if user.email:
        local_part = user.email.split("@", 1)[0].strip()
        if local_part:
            return local_part
    return f"player-{hashlib.sha1(user.id.encode()).hexdigest()[:8]}"


async def _select_active_default(session: AsyncSession, owner_user_id: str) -> Player | None:
    stmt = (
        select(Player)
        .where(Player.owner_user_id == owner_user_id)
        .where(col(Player.is_default).is_(True))
        .where(col(Player.disabled_at).is_(None))
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _select_earliest_active(session: AsyncSession, owner_user_id: str) -> Player | None:
    stmt = (
        select(Player)
        .where(Player.owner_user_id == owner_user_id)
        .where(col(Player.disabled_at).is_(None))
        .order_by(col(Player.created_at).asc(), col(Player.id).asc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_or_create_default_player(session: AsyncSession, user: AuthContext) -> Player:
    existing = await _select_active_default(session, user.id)
    if existing is not None:
        return existing

    # User has active Players but none is flagged default -- promote the earliest.
    promotable = await _select_earliest_active(session, user.id)
    if promotable is not None:
        promotable.is_default = True
        session.add(promotable)
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            racer = await _select_active_default(session, user.id)
            if racer is None:
                raise
            return racer
        return promotable

    name = await _default_player_name(user)
    player = Player(owner_user_id=user.id, name=name, is_default=True)
    session.add(player)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        racer = await _select_active_default(session, user.id)
        if racer is None:
            raise
        return racer
    return player
