# pyright: reportArgumentType=false
# SQLModel's Relationship() returns the target type, not SQLAlchemy's InstrumentedAttribute,
# causing false positives on join() and selectinload() calls.

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import case, func, or_, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.database import get_db, with_db
from metta.app_backend.models.container_images import ContainerImageId
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion, PolicyVersionTag
from metta.app_backend.models.tournament import Pool, PoolPlayer, Season


def _visible_pv_ids_subquery(user_id: str | None) -> Any:
    in_public_season = (
        select(PoolPlayer.policy_version_id).join(PoolPlayer.pool).join(Pool.season).where(col(Season.public).is_(True))
    )

    if user_id is None:
        # Anonymous user: only season-based visibility
        return in_public_season

    # Logged-in user: owner OR season-based visibility
    owned_by_user = select(PolicyVersion.id).join(Policy).where(Policy.user_id == user_id)
    return union(in_public_season, owned_by_user)


class PolicyNameTakenError(Exception):
    def __init__(self, name: str, existing_user_id: str):
        self.name = name
        self.existing_user_id = existing_user_id
        super().__init__(
            f"Policy name '{name}' is already taken by user '{existing_user_id}'. Please choose a different name."
        )


@dataclass(frozen=True)
class PolicyListRow:
    policy: Policy
    version_count: int
    latest_version_id: UUID | None
    latest_version: int | None
    latest_version_created_at: datetime | None


def _name_search_rank(name_fuzzy: str) -> Any:
    lowered_name = func.lower(col(Policy.name))
    lowered_query = name_fuzzy.strip().lower()
    return case(
        (lowered_name == lowered_query, 0),
        (lowered_name.like(f"{lowered_query}%"), 1),
        else_=2,
    )


def _apply_policy_version_filters(
    query: Any,
    *,
    name_exact: str | None,
    name_fuzzy: str | None,
    version: int | None,
    policy_version_ids: list[UUID] | None,
    policy_id: UUID | None,
    user_id: str | None,
    player_id: PlayerId | None,
    include_unbound_player: bool,
    visible_to_user_id: str | None,
    filter_visibility: bool,
) -> Any:
    if policy_id is not None:
        query = query.where(PolicyVersion.policy_id == policy_id)

    if policy_version_ids:
        query = query.where(col(PolicyVersion.id).in_(policy_version_ids))

    if name_exact:
        query = query.where(Policy.name == name_exact)

    if name_fuzzy:
        query = query.where(col(Policy.name).ilike(f"%{name_fuzzy}%"))

    if version is not None:
        query = query.where(PolicyVersion.version == version)

    if user_id is not None:
        query = query.where(Policy.user_id == user_id)

    if player_id is not None:
        player_filter = PolicyVersion.player_id == player_id
        if include_unbound_player:
            player_filter = or_(player_filter, col(PolicyVersion.player_id).is_(None))
        query = query.where(player_filter)

    if filter_visibility:
        visible_pv_ids = _visible_pv_ids_subquery(visible_to_user_id)
        query = query.where(col(PolicyVersion.id).in_(visible_pv_ids))

    return query


@with_db
async def upsert_policy(
    name: str,
    user_id: str,
    attributes: dict | None = None,
) -> UUID:
    session = get_db()
    existing = (await session.execute(select(Policy).filter_by(name=name))).scalar_one_or_none()

    if existing is not None:
        if existing.user_id != user_id:
            raise PolicyNameTakenError(name, existing.user_id)
        return existing.id

    policy = Policy(name=name, user_id=user_id, attributes=attributes or {})
    session.add(policy)
    await session.flush()
    return policy.id


@with_db
async def get_latest_policy_version(policy_id: UUID) -> int | None:
    session = get_db()
    result = (
        await session.execute(select(func.max(PolicyVersion.version)).filter_by(policy_id=policy_id))
    ).scalar_one_or_none()
    return result


@with_db
async def create_policy_version(
    policy_id: UUID,
    s3_path: str | None,
    git_hash: str | None,
    policy_spec: dict | None,
    attributes: dict | None,
    id: UUID | None = None,
    player_id: PlayerId | None = None,
    container_image_id: ContainerImageId | None = None,
) -> UUID:
    session = get_db()
    latest = await _get_latest_policy_version_internal(session, policy_id)
    next_version = (latest or 0) + 1

    pv = PolicyVersion(
        **({"id": id} if id is not None else {}),
        policy_id=policy_id,
        version=next_version,
        s3_path=s3_path,
        container_image_id=container_image_id,
        git_hash=git_hash,
        policy_spec=policy_spec or {},
        attributes=attributes or {},
        player_id=player_id,
    )
    session.add(pv)
    await session.flush()
    return pv.id


async def _get_latest_policy_version_internal(session: AsyncSession, policy_id: UUID) -> int | None:
    return (
        await session.execute(select(func.max(PolicyVersion.version)).filter_by(policy_id=policy_id))
    ).scalar_one_or_none()


@with_db(read_only=True)
async def get_policy_version_with_name(
    policy_version_id: UUID,
    visible_to_user_id: str | None = None,
    filter_visibility: bool = False,
) -> PolicyVersion | None:
    session = get_db()
    query = (
        select(PolicyVersion)
        .filter_by(id=policy_version_id)
        .options(selectinload(PolicyVersion.policy), selectinload(PolicyVersion.tags))
    )
    if filter_visibility:
        visible_pv_ids = _visible_pv_ids_subquery(visible_to_user_id)
        query = query.where(col(PolicyVersion.id).in_(visible_pv_ids))
    return (await session.execute(query)).scalar_one_or_none()


@with_db(read_only=True)
async def get_policies(
    name_exact: str | None = None,
    name_fuzzy: str | None = None,
    user_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    sort: Literal["created_at", "latest_version_created_at"] = "created_at",
    visible_to_user_id: str | None = None,
    filter_visibility: bool = False,
) -> tuple[list[PolicyListRow], int]:
    session = get_db()

    policy_versions = select(
        col(PolicyVersion.id).label("id"),
        col(PolicyVersion.policy_id).label("policy_id"),
        col(PolicyVersion.version).label("version"),
        col(PolicyVersion.created_at).label("created_at"),
    )

    if filter_visibility:
        visible_pv_ids = _visible_pv_ids_subquery(visible_to_user_id)
        policy_versions = policy_versions.where(col(PolicyVersion.id).in_(visible_pv_ids))

    policy_versions = policy_versions.subquery()

    version_counts = (
        select(
            policy_versions.c.policy_id.label("policy_id"),
            func.count(policy_versions.c.id).label("version_count"),
        )
        .group_by(policy_versions.c.policy_id)
        .subquery()
    )

    latest_versions_ranked = select(  # pyright: ignore[reportCallIssue]
        policy_versions.c.policy_id.label("policy_id"),
        policy_versions.c.id.label("latest_version_id"),
        policy_versions.c.version.label("latest_version"),
        policy_versions.c.created_at.label("latest_version_created_at"),
        func.row_number()
        .over(
            partition_by=policy_versions.c.policy_id,
            order_by=(policy_versions.c.created_at.desc(), policy_versions.c.version.desc()),
        )
        .label("row_number"),
    ).subquery()

    latest_versions = (
        select(
            latest_versions_ranked.c.policy_id,
            latest_versions_ranked.c.latest_version_id,
            latest_versions_ranked.c.latest_version,
            latest_versions_ranked.c.latest_version_created_at,
        )
        .where(latest_versions_ranked.c.row_number == 1)
        .subquery()
    )

    query = (
        select(  # pyright: ignore[reportCallIssue]
            Policy,
            func.coalesce(version_counts.c.version_count, 0).label("version_count"),
            latest_versions.c.latest_version_id,
            latest_versions.c.latest_version,
            latest_versions.c.latest_version_created_at,
        )
        .outerjoin(version_counts, version_counts.c.policy_id == col(Policy.id))
        .outerjoin(latest_versions, latest_versions.c.policy_id == col(Policy.id))
    )
    count_query = select(func.count()).select_from(Policy)

    if name_exact:
        query = query.where(Policy.name == name_exact)
        count_query = count_query.where(Policy.name == name_exact)

    if name_fuzzy:
        query = query.where(col(Policy.name).ilike(f"%{name_fuzzy}%"))
        count_query = count_query.where(col(Policy.name).ilike(f"%{name_fuzzy}%"))

    if user_id is not None:
        query = query.where(Policy.user_id == user_id)
        count_query = count_query.where(Policy.user_id == user_id)

    if filter_visibility:
        has_visible_version = select(policy_versions.c.policy_id)
        query = query.where(col(Policy.id).in_(has_visible_version))
        count_query = count_query.where(col(Policy.id).in_(has_visible_version))

    total = (await session.execute(count_query)).scalar_one()
    search_order = [_name_search_rank(name_fuzzy).asc()] if name_fuzzy else []

    if sort == "latest_version_created_at":
        query = query.order_by(
            *search_order,
            latest_versions.c.latest_version_created_at.desc().nulls_last(),
            col(Policy.created_at).desc(),
        )
    else:
        query = query.order_by(
            *search_order,
            col(Policy.created_at).desc(),
        )

    rows = await session.execute(query.limit(limit).offset(offset))
    policies = [
        PolicyListRow(
            policy=policy,
            version_count=int(version_count),
            latest_version_id=latest_version_id,
            latest_version=latest_version,
            latest_version_created_at=latest_version_created_at,
        )
        for policy, version_count, latest_version_id, latest_version, latest_version_created_at in rows.all()
    ]

    return policies, total


@with_db(read_only=True)
async def get_policy_versions(
    name_exact: str | None = None,
    name_fuzzy: str | None = None,
    version: int | None = None,
    policy_version_ids: list[UUID] | None = None,
    policy_id: UUID | None = None,
    user_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    visible_to_user_id: str | None = None,
    filter_visibility: bool = False,
    latest_per_policy: bool = False,
    player_id: PlayerId | None = None,
    include_unbound_player: bool = False,
) -> tuple[list[PolicyVersion], int]:
    session = get_db()

    search_order = [_name_search_rank(name_fuzzy).asc()] if name_fuzzy else []

    if latest_per_policy:
        matching_versions = _apply_policy_version_filters(
            select(
                col(PolicyVersion.id).label("id"),
                col(PolicyVersion.policy_id).label("policy_id"),
                col(PolicyVersion.created_at).label("created_at"),
                col(PolicyVersion.version).label("version"),
            ).join(PolicyVersion.policy),
            name_exact=name_exact,
            name_fuzzy=name_fuzzy,
            version=version,
            policy_version_ids=policy_version_ids,
            policy_id=policy_id,
            user_id=user_id,
            player_id=player_id,
            include_unbound_player=include_unbound_player,
            visible_to_user_id=visible_to_user_id,
            filter_visibility=filter_visibility,
        ).subquery()

        ranked_versions = select(
            matching_versions.c.id.label("id"),
            matching_versions.c.created_at.label("created_at"),
            func.row_number()
            .over(
                partition_by=matching_versions.c.policy_id,
                order_by=(
                    matching_versions.c.created_at.desc(),
                    matching_versions.c.version.desc(),
                ),
            )
            .label("row_number"),
        ).subquery()

        latest_versions = (
            select(
                ranked_versions.c.id,
                ranked_versions.c.created_at,
            )
            .where(ranked_versions.c.row_number == 1)
            .subquery()
        )

        total = (await session.execute(select(func.count()).select_from(latest_versions))).scalar_one()
        query = (
            select(PolicyVersion)
            .join(latest_versions, latest_versions.c.id == col(PolicyVersion.id))
            .join(PolicyVersion.policy)
        )

        versions = list(
            (
                await session.execute(
                    query.order_by(
                        *search_order,
                        latest_versions.c.created_at.desc(),
                        col(PolicyVersion.version).desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                    .options(selectinload(PolicyVersion.policy), selectinload(PolicyVersion.tags))
                )
            )
            .scalars()
            .all()
        )
        return versions, total

    query = _apply_policy_version_filters(
        select(PolicyVersion).join(PolicyVersion.policy),
        name_exact=name_exact,
        name_fuzzy=name_fuzzy,
        version=version,
        policy_version_ids=policy_version_ids,
        policy_id=policy_id,
        user_id=user_id,
        player_id=player_id,
        include_unbound_player=include_unbound_player,
        visible_to_user_id=visible_to_user_id,
        filter_visibility=filter_visibility,
    )
    count_query = _apply_policy_version_filters(
        select(func.count()).select_from(PolicyVersion).join(PolicyVersion.policy),
        name_exact=name_exact,
        name_fuzzy=name_fuzzy,
        version=version,
        policy_version_ids=policy_version_ids,
        policy_id=policy_id,
        user_id=user_id,
        player_id=player_id,
        include_unbound_player=include_unbound_player,
        visible_to_user_id=visible_to_user_id,
        filter_visibility=filter_visibility,
    )

    total = (await session.execute(count_query)).scalar_one()
    versions = list(
        (
            await session.execute(
                query.order_by(
                    *search_order,
                    col(PolicyVersion.created_at).desc(),
                )
                .limit(limit)
                .offset(offset)
                .options(selectinload(PolicyVersion.policy), selectinload(PolicyVersion.tags))
            )
        )
        .scalars()
        .all()
    )

    return versions, total


@with_db(read_only=True)
async def count_policy_submissions_for_user(user_id: str) -> int:
    session = get_db()
    return (
        await session.execute(
            select(func.count())
            .select_from(PoolPlayer)
            .join(PoolPlayer.policy_version)
            .join(PolicyVersion.policy)
            .where(Policy.user_id == user_id)
        )
    ).scalar_one()


@with_db
async def upsert_policy_version_tags(policy_version_id: UUID, tags: dict[str, str]) -> None:
    if not tags:
        return

    session = get_db()

    for key, value in tags.items():
        existing = (
            await session.execute(select(PolicyVersionTag).filter_by(policy_version_id=policy_version_id, key=key))
        ).scalar_one_or_none()

        if existing:
            existing.value = value
        else:
            session.add(PolicyVersionTag(policy_version_id=policy_version_id, key=key, value=value))

    await session.flush()
