from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from cachetools import TTLCache
from pydantic import BaseModel
from sqlalchemy import select

from metta.app_backend.config import settings
from metta.app_backend.database import db_session
from metta.app_backend.models.prisma_readonly import (
    PrismaAccount,
    PrismaGitHubTeamMember,
    PrismaUser,
)
from metta.common.otel.tracing import trace

if TYPE_CHECKING:
    from metta.app_backend.auth import AuthContext

logger = logging.getLogger(__name__)


class UserRow(BaseModel):
    id: str
    name: Optional[str] = None
    email: Optional[str] = None
    is_softmax_team_member: Optional[bool] = None
    discord_id: Optional[str] = None
    created_at: Optional[datetime] = None


class Ownable(BaseModel):
    user_id: str
    user: UserRow | None = None


_user_info_cache: TTLCache[str, UserRow] = TTLCache(maxsize=4096, ttl=60)


def _filter_sensitive(row: UserRow, *, include_sensitive: bool) -> UserRow:
    if include_sensitive:
        return row
    return UserRow(id=row.id, name=row.name)


async def _query_users(user_ids: list[str] | None = None, *, read_only: bool = True) -> dict[str, UserRow]:
    """Query Prisma User/Account/GitHubTeamMember tables directly."""
    async with db_session(read_only=read_only) as session:
        user_query = select(PrismaUser)
        if user_ids is not None:
            user_query = user_query.where(PrismaUser.id.in_(user_ids))
        users = (await session.execute(user_query)).scalars().all()

        if not users:
            return {}

        all_user_ids = [u.id for u in users]

        accounts = (
            (
                await session.execute(
                    select(PrismaAccount).where(
                        PrismaAccount.user_id.in_(all_user_ids),
                        PrismaAccount.provider.in_(["discord", "github"]),
                    )
                )
            )
            .scalars()
            .all()
        )

        github_account_ids = [a.provider_account_id for a in accounts if a.provider == "github"]

        team_member_ids: set[str] = set()
        if github_account_ids:
            team_members = (
                (
                    await session.execute(
                        select(PrismaGitHubTeamMember.user_id).where(
                            PrismaGitHubTeamMember.user_id.in_(github_account_ids)
                        )
                    )
                )
                .scalars()
                .all()
            )
            team_member_ids = set(team_members)

    discord_by_user: dict[str, str] = {}
    github_by_user: dict[str, list[str]] = {}
    for account in accounts:
        if account.provider == "discord":
            discord_by_user[account.user_id] = account.provider_account_id
        elif account.provider == "github":
            github_by_user.setdefault(account.user_id, []).append(account.provider_account_id)

    result: dict[str, UserRow] = {}
    for user in users:
        user_github_ids = github_by_user.get(user.id, [])
        is_team = any(gid in team_member_ids for gid in user_github_ids)
        if settings.LOCAL_DEV:
            is_team = True

        row = UserRow(
            id=user.id,
            name=user.name,
            email=user.email,
            is_softmax_team_member=is_team,
            discord_id=discord_by_user.get(user.id),
            created_at=user.created_at,
        )
        result[user.id] = row

    return result


@trace("user_data.load_user_ids")
async def load_user_ids(
    user_ids: list[str], *, include_sensitive: bool = True, for_auth: bool = False
) -> dict[str, UserRow]:
    if not user_ids:
        return {}

    resolved: dict[str, UserRow] = {}
    uncached_ids: list[str] = []

    if for_auth:
        uncached_ids = user_ids
    else:
        for uid in user_ids:
            cached = _user_info_cache.get(uid)
            if cached is None:
                uncached_ids.append(uid)
            else:
                resolved[uid] = cached

    if uncached_ids:
        fetched = await _query_users(uncached_ids, read_only=not for_auth)
        for uid, row in fetched.items():
            _user_info_cache[uid] = row
            resolved[uid] = row

    return {uid: _filter_sensitive(row, include_sensitive=include_sensitive) for uid, row in resolved.items()}


@trace("user_data.load_all_users")
async def load_all_users(*, include_sensitive: bool = True) -> list[UserRow]:
    fetched = await _query_users()
    for uid, row in fetched.items():
        _user_info_cache[uid] = row
    return [_filter_sensitive(row, include_sensitive=include_sensitive) for row in fetched.values()]


async def load_user_id(user_id: str, *, include_sensitive: bool = True, for_auth: bool = False) -> Optional[UserRow]:
    result = await load_user_ids([user_id], include_sensitive=include_sensitive, for_auth=for_auth)
    return result.get(user_id)


async def fill_user_data(entities: Sequence[Ownable], *, current_user: Optional[AuthContext] = None) -> None:
    from metta.app_backend.auth import can_access_team_routes  # noqa: PLC0415

    user_ids = list({e.user_id for e in entities})
    include_sensitive = can_access_team_routes(current_user)

    resolved = await load_user_ids(user_ids, include_sensitive=include_sensitive)

    for entity in entities:
        user = resolved.get(entity.user_id)
        if user:
            entity.user = user
