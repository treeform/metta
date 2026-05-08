from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.v2.leaderboards import load_division_leaderboard_snapshot
from metta.app_backend.v2.models import (
    Division,
    LeaguePolicyMembership,
    Post,
    PostEntryPublic,
)
from metta.app_backend.v2.social import PostComment, PostReaction, PostView

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false

PACIFIC = timezone(timedelta(hours=-7))


def _today_pacific() -> tuple[datetime, datetime]:
    now = datetime.now(PACIFIC)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start, end


async def _resolve_policy_labels(session: AsyncSession, version_ids: set[UUID]) -> dict[UUID, str]:
    if not version_ids:
        return {}
    rows = (
        await session.execute(
            select(PolicyVersion, Policy)
            .join(Policy, Policy.id == PolicyVersion.policy_id)
            .where(PolicyVersion.id.in_(version_ids))
        )
    ).all()
    return {pv.id: f"{p.name}:v{pv.version}" for pv, p in rows}


async def _resolve_player_avatars(session: AsyncSession, player_ids: set[PlayerId]) -> dict[PlayerId, str | None]:
    if not player_ids:
        return {}
    rows = (
        await session.execute(select(Player.player_id, Player.avatar_url).where(Player.player_id.in_(player_ids)))
    ).all()
    return {pid: avatar for pid, avatar in rows}


async def generate_posts(session: AsyncSession) -> list[Post]:
    day_start, day_end = _today_pacific()

    division_ids_with_posts = set(
        (
            await session.execute(
                select(Post.division_id).where(
                    col(Post.created_at) >= day_start,
                    col(Post.created_at) < day_end,
                )
            )
        )
        .scalars()
        .all()
    )

    active_division_ids = set(
        (
            await session.execute(
                select(LeaguePolicyMembership.division_id).where(col(LeaguePolicyMembership.is_active).is_(True))
            )
        )
        .scalars()
        .all()
    )

    eligible_ids = active_division_ids - division_ids_with_posts
    if not eligible_ids:
        return []

    divisions = (
        (
            await session.execute(
                select(Division).where(Division.id.in_(eligible_ids)).options(selectinload(Division.league))  # type: ignore[arg-type]
            )
        )
        .scalars()
        .all()
    )

    posts: list[Post] = []
    for division in divisions:
        snapshots = await load_division_leaderboard_snapshot(
            session,
            division_id=division.id,
            include_recent_rounds=1,
        )
        if not snapshots:
            continue

        all_pv_ids: set[UUID] = set()
        all_player_ids: set[PlayerId] = set()
        for s in snapshots:
            all_pv_ids.update(s.policy_version_ids)
            all_player_ids.add(s.player_id)
        labels = await _resolve_policy_labels(session, all_pv_ids)
        avatars = await _resolve_player_avatars(session, all_player_ids)

        prev_post = (
            await session.execute(
                select(Post).where(Post.division_id == division.id).order_by(col(Post.created_at).desc()).limit(1)
            )
        ).scalar_one_or_none()

        prev_ranks: dict[PlayerId, int] = {}
        if prev_post:
            for entry in prev_post.entries:
                pid = entry.get("player_id")
                rank = entry.get("rank")
                if pid is not None and rank is not None:
                    prev_ranks[PlayerId(pid)] = rank

        entries: list[dict] = []
        for snapshot in snapshots:
            pv_ids = list(snapshot.policy_version_ids)
            label = labels.get(pv_ids[0]) if pv_ids else None

            recent_round_id = None
            if snapshot.recent_rounds:
                recent_round_id = str(snapshot.recent_rounds[0].id)

            prev_rank = prev_ranks.get(snapshot.player_id)
            rank_change = (prev_rank - snapshot.rank) if prev_rank is not None else None

            entries.append(
                PostEntryPublic(
                    rank=snapshot.rank,
                    player_id=snapshot.player_id,
                    player_name=snapshot.player_name,
                    player_avatar_url=avatars.get(snapshot.player_id),
                    policy_label=label,
                    score=round(snapshot.avg_score, 2),
                    rank_change=rank_change,
                    recent_round_id=recent_round_id,
                ).model_dump(mode="json")
            )

        post = Post(division_id=division.id, entries=entries)
        session.add(post)
        posts.append(post)

    await session.flush()
    return posts


async def backfill_posts_and_migrate_social(session: AsyncSession) -> int:
    """Generate a post for every active division that has no posts yet,
    then migrate social data from legacy 'division:{division_id}' keys
    to the actual post_id values."""
    active_division_ids = set(
        (
            await session.execute(
                select(LeaguePolicyMembership.division_id).where(col(LeaguePolicyMembership.is_active).is_(True))
            )
        )
        .scalars()
        .all()
    )

    existing_division_ids = set((await session.execute(select(Post.division_id))).scalars().all())

    missing_ids = active_division_ids - existing_division_ids
    divisions = (
        (
            (
                await session.execute(
                    select(Division).where(Division.id.in_(missing_ids)).options(selectinload(Division.league))  # type: ignore[arg-type]
                )
            )
            .scalars()
            .all()
        )
        if missing_ids
        else []
    )

    created = 0
    for division in divisions:
        snapshots = await load_division_leaderboard_snapshot(session, division_id=division.id, include_recent_rounds=1)
        if not snapshots:
            continue

        all_pv_ids: set[UUID] = set()
        all_player_ids: set[PlayerId] = set()
        for s in snapshots:
            all_pv_ids.update(s.policy_version_ids)
            all_player_ids.add(s.player_id)
        labels = await _resolve_policy_labels(session, all_pv_ids)
        avatars = await _resolve_player_avatars(session, all_player_ids)

        entries: list[dict] = []
        for snapshot in snapshots:
            pv_ids = list(snapshot.policy_version_ids)
            label = labels.get(pv_ids[0]) if pv_ids else None
            recent_round_id = str(snapshot.recent_rounds[0].id) if snapshot.recent_rounds else None
            entries.append(
                PostEntryPublic(
                    rank=snapshot.rank,
                    player_id=snapshot.player_id,
                    player_name=snapshot.player_name,
                    player_avatar_url=avatars.get(snapshot.player_id),
                    policy_label=label,
                    score=round(snapshot.avg_score, 2),
                    rank_change=None,
                    recent_round_id=recent_round_id,
                ).model_dump(mode="json")
            )

        post = Post(division_id=division.id, entries=entries)
        session.add(post)
        created += 1

    await session.flush()

    # Migrate social data: for each division that now has a post,
    # update social records from 'division:{division_id}' to the post's post_id
    all_posts = (
        await session.execute(
            select(Post, Division.division_id)
            .join(Division, Division.id == Post.division_id)
            .options(selectinload(Post.division))
            .order_by(Post.created_at)
        )
    ).all()

    # Build oldest-post-per-division map (legacy social should attach to oldest)
    oldest_by_div: dict[str, str] = {}
    for post, div_id in all_posts:
        legacy_key = f"division:{div_id}"
        if legacy_key not in oldest_by_div:
            oldest_by_div[legacy_key] = post.post_id

    for legacy_key, new_post_id in oldest_by_div.items():
        for model in (PostReaction, PostComment, PostView):
            await session.execute(
                update(model).where(model.post_id == legacy_key).values(post_id=new_post_id)  # type: ignore[arg-type]
            )

    return created
