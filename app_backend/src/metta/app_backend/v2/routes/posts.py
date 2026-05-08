from __future__ import annotations

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import case, func, literal
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from metta.app_backend.auth import AuthContext, require_auth
from metta.app_backend.database import db_session
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.v2.models import (
    Division,
    Post,
    PostEntryPublic,
    PostPublic,
)
from metta.app_backend.v2.post_generator import backfill_posts_and_migrate_social, generate_posts
from metta.app_backend.v2.routes._shared import SUBMITTER_AUTH, TEAM_AUTH
from metta.app_backend.v2.social import (
    AddCommentRequest,
    PostComment,
    PostCommentPublic,
    PostReaction,
    PostSocialState,
    PostView,
)

router = APIRouter(tags=["v2"])

USER_AUTH = Depends(require_auth())

REACTION_LIKE = "like"
REACTION_BOOKMARK = "bookmark"


@router.get("/posts", response_model=list[PostPublic])
@timed_http_handler
async def list_posts(
    limit: int = 20,
    offset: int = 0,
    user: AuthContext = SUBMITTER_AUTH,
) -> list[PostPublic]:
    async with db_session(read_only=True) as session:
        rows = (
            (
                await session.execute(
                    select(Post)
                    .options(selectinload(Post.division).selectinload(Division.league))
                    .order_by(col(Post.created_at).desc())
                    .offset(offset)
                    .limit(min(limit, 100))
                )
            )
            .scalars()
            .all()
        )

    if not rows and offset == 0:
        async with db_session() as session:
            generated = await generate_posts(session)
            if generated:
                await session.flush()
                for post in generated:
                    await session.refresh(post, attribute_names=["division"])
                    await session.refresh(post.division, attribute_names=["league"])
                rows = generated

    return [
        PostPublic(
            id=post.post_id,
            division_id=post.division.division_id,
            division_name=post.division.name,
            league_id=post.division.league.league_id,
            league_name=post.division.league.name,
            league_created_at=post.division.league.created_at,
            created_at=post.created_at,
            entries=[PostEntryPublic.model_validate(e) for e in post.entries],
        )
        for post in rows
    ]


@router.post("/posts/generate", status_code=204)
@timed_http_handler
async def trigger_post_generation(user: AuthContext = TEAM_AUTH) -> Response:
    async with db_session() as session:
        await generate_posts(session)
    return Response(status_code=204)


@router.post("/posts/backfill", response_model=dict, include_in_schema=False)
@timed_http_handler
async def backfill_posts(user: AuthContext = TEAM_AUTH) -> dict:
    async with db_session() as session:
        created = await backfill_posts_and_migrate_social(session)
    return {"posts_created": created}


async def _resolve_player(player_id: PlayerId, user: AuthContext) -> Player:
    async with db_session(read_only=True) as session:
        player = (
            await session.execute(
                select(Player)
                .where(Player.player_id == player_id)
                .where(Player.owner_user_id == user.id)
                .where(col(Player.disabled_at).is_(None))
            )
        ).scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail=f"Player {player_id} not found")
    return player


def _active_reaction():
    return col(PostReaction.removed_at).is_(None)


def _active_comment():
    return col(PostComment.removed_at).is_(None)


@router.get("/posts/{post_id}/social", response_model=PostSocialState)
@timed_http_handler
async def get_post_social(post_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> PostSocialState:
    await _resolve_player(player_id, user)
    async with db_session(read_only=True) as session:
        active_reactions = (select(PostReaction).where(PostReaction.post_id == post_id, _active_reaction())).subquery()

        counts = (
            await session.execute(
                select(
                    func.count().filter(active_reactions.c.reaction_type == REACTION_LIKE).label("like_count"),
                    func.count().filter(active_reactions.c.reaction_type == REACTION_BOOKMARK).label("bookmark_count"),
                ).select_from(active_reactions)
            )
        ).one()

        view_count = (
            await session.execute(select(func.count()).select_from(PostView).where(PostView.post_id == post_id))
        ).scalar_one()

        comment_count = (
            await session.execute(
                select(func.count()).select_from(PostComment).where(PostComment.post_id == post_id, _active_comment())
            )
        ).scalar_one()

        player_reactions = (
            await session.execute(
                select(
                    func.max(
                        case(
                            (PostReaction.reaction_type == REACTION_LIKE, literal(1)),
                            else_=literal(0),
                        )
                    ).label("liked"),
                    func.max(
                        case(
                            (PostReaction.reaction_type == REACTION_BOOKMARK, literal(1)),
                            else_=literal(0),
                        )
                    ).label("bookmarked"),
                ).where(
                    PostReaction.post_id == post_id,
                    PostReaction.player_id == player_id,
                    _active_reaction(),
                )
            )
        ).one()

        rows = (
            await session.execute(
                select(PostComment, Player.name)
                .outerjoin(Player, PostComment.author_id == Player.player_id)
                .where(PostComment.post_id == post_id)
                .order_by(PostComment.created_at.asc())
            )
        ).all()

    uuid_to_comment_id: dict[str, str] = {}
    for comment, _author_name in rows:
        uuid_to_comment_id[str(comment.id)] = str(comment.comment_id)

    comments = []
    for comment, player_name in rows:
        body = "[deleted]" if comment.removed_at is not None else comment.body
        parent_comment_id = uuid_to_comment_id.get(str(comment.parent_id)) if comment.parent_id else None
        comments.append(
            PostCommentPublic(
                id=comment.comment_id,
                parent_id=parent_comment_id,
                author_id=comment.author_id,
                author_name=comment.author_name or player_name or "Unknown",
                body=body,
                created_at=comment.created_at,
                deleted_at=comment.removed_at,
            )
        )

    return PostSocialState(
        like_count=counts.like_count,
        view_count=view_count,
        comment_count=comment_count,
        liked=bool(player_reactions.liked),
        bookmarked=bool(player_reactions.bookmarked),
        comments=comments,
    )


@router.post("/posts/{post_id}/view", status_code=204)
@timed_http_handler
async def record_view(post_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> None:
    await _resolve_player(player_id, user)
    async with db_session() as session:
        session.add(PostView(post_id=post_id, player_id=player_id))


async def _set_reaction(post_id: str, player_id: PlayerId, reaction_type: str, user: AuthContext) -> None:
    await _resolve_player(player_id, user)
    async with db_session() as session:
        existing = (
            await session.execute(
                select(PostReaction).where(
                    PostReaction.post_id == post_id,
                    PostReaction.player_id == player_id,
                    PostReaction.reaction_type == reaction_type,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(PostReaction(post_id=post_id, player_id=player_id, reaction_type=reaction_type))
        elif existing.removed_at is not None:
            existing.removed_at = None


async def _unset_reaction(post_id: str, player_id: PlayerId, reaction_type: str, user: AuthContext) -> None:
    await _resolve_player(player_id, user)
    async with db_session() as session:
        existing = (
            await session.execute(
                select(PostReaction).where(
                    PostReaction.post_id == post_id,
                    PostReaction.player_id == player_id,
                    PostReaction.reaction_type == reaction_type,
                    _active_reaction(),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.removed_at = datetime.now(UTC)


@router.post("/posts/{post_id}/like", status_code=204)
@timed_http_handler
async def add_like(post_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> None:
    await _set_reaction(post_id, player_id, REACTION_LIKE, user)


@router.delete("/posts/{post_id}/like", status_code=204)
@timed_http_handler
async def remove_like(post_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> None:
    await _unset_reaction(post_id, player_id, REACTION_LIKE, user)


@router.post("/posts/{post_id}/bookmark", status_code=204)
@timed_http_handler
async def add_bookmark(post_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> None:
    await _set_reaction(post_id, player_id, REACTION_BOOKMARK, user)


@router.delete("/posts/{post_id}/bookmark", status_code=204)
@timed_http_handler
async def remove_bookmark(post_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> None:
    await _unset_reaction(post_id, player_id, REACTION_BOOKMARK, user)


@router.post("/posts/{post_id}/comments", response_model=PostCommentPublic, status_code=201)
@timed_http_handler
async def add_comment(post_id: str, request: AddCommentRequest, user: AuthContext = USER_AUTH) -> PostCommentPublic:
    await _resolve_player(request.player_id, user)
    async with db_session() as session:
        parent_uuid = None
        if request.parent_id:
            parent_row = (
                await session.execute(
                    select(PostComment).where(
                        PostComment.comment_id == request.parent_id,
                        PostComment.post_id == post_id,
                    )
                )
            ).scalar_one_or_none()
            if parent_row is None:
                raise HTTPException(status_code=404, detail=f"Parent comment {request.parent_id} not found")
            parent_uuid = parent_row.id
        comment = PostComment(
            post_id=post_id,
            author_id=request.player_id,
            author_name=request.author_name,
            body=request.body,
            parent_id=parent_uuid,
        )
        session.add(comment)
        await session.flush()
        await session.refresh(comment)
    return PostCommentPublic(
        id=comment.comment_id,
        parent_id=request.parent_id,
        author_id=comment.author_id,
        author_name=request.author_name,
        body=comment.body,
        created_at=comment.created_at,
        deleted_at=comment.removed_at,
    )


@router.delete("/posts/{post_id}/comments/{comment_id}", status_code=204)
@timed_http_handler
async def delete_comment(post_id: str, comment_id: str, player_id: PlayerId, user: AuthContext = USER_AUTH) -> None:
    await _resolve_player(player_id, user)
    async with db_session() as session:
        comment = (
            await session.execute(
                select(PostComment).where(
                    PostComment.post_id == post_id,
                    PostComment.comment_id == comment_id,
                    _active_comment(),
                )
            )
        ).scalar_one_or_none()
        if comment is None:
            raise HTTPException(status_code=404, detail=f"Comment {comment_id} not found")
        if comment.author_id != player_id:
            raise HTTPException(status_code=403, detail="Cannot delete another player's comment")
        comment.removed_at = datetime.now(UTC)
