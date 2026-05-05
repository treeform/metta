from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.v2.leaderboards import load_division_leaderboard_snapshot
from metta.app_backend.v2.models import (
    Division,
    LeaguePolicyMembership,
    Post,
    PostEntryPublic,
)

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
        for s in snapshots:
            all_pv_ids.update(s.policy_version_ids)
        labels = await _resolve_policy_labels(session, all_pv_ids)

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
