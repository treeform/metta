from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel
from pydantic import Field as PydanticField
from sqlalchemy import TIMESTAMP, Column, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, text
from sqlmodel import Field, SQLModel

from metta.app_backend.models.ids import PrefixedId, PrefixedIdType, generated_prefixed_id_field
from metta.app_backend.models.players import PlayerId


class CommentId(PrefixedId):
    prefix = "cmt_"
    domain_name = "comment_id"
    column_name = "comment_id"


class PostView(SQLModel, table=True):
    __tablename__ = "post_views"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_post_views_post_id", "post_id"),
        Index("idx_post_views_player_id", "player_id"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    post_id: str = Field(sa_column=Column(String(255), nullable=False))
    player_id: PlayerId = Field(
        sa_column=Column(PrefixedIdType(PlayerId), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )


class PostReaction(SQLModel, table=True):
    __tablename__ = "post_reactions"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("post_id", "player_id", "reaction_type", name="post_reactions_post_player_type_key"),
        Index("idx_post_reactions_post_id", "post_id"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    post_id: str = Field(sa_column=Column(String(255), nullable=False))
    player_id: PlayerId = Field(
        sa_column=Column(PrefixedIdType(PlayerId), nullable=False),
    )
    reaction_type: str = Field(sa_column=Column(String(32), nullable=False))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    removed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))


class PostComment(SQLModel, table=True):
    __tablename__ = "post_comments"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_post_comments_post_id_created_at", "post_id", "created_at"),
        Index("idx_post_comments_author_id", "author_id"),
        Index("idx_post_comments_parent_id", "parent_id"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    comment_id: CommentId = generated_prefixed_id_field(CommentId)
    post_id: str = Field(sa_column=Column(String(255), nullable=False))
    author_id: PlayerId = Field(
        sa_column=Column(PrefixedIdType(PlayerId), nullable=False),
    )
    body: str = Field(sa_column=Column(Text, nullable=False))
    author_name: str | None = Field(default=None, sa_column=Column(String(255), nullable=True))
    parent_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("post_comments.id"), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    removed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))


# ---------------------------------------------------------------------------
# Public response types
# ---------------------------------------------------------------------------


class PostCommentPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: CommentId = PydanticField(validation_alias="comment_id")
    parent_id: str | None = None
    author_id: PlayerId
    author_name: str
    body: str
    created_at: datetime
    deleted_at: datetime | None = PydanticField(default=None, validation_alias="removed_at")


class PostSocialState(BaseModel):
    like_count: int
    view_count: int
    comment_count: int
    liked: bool
    bookmarked: bool
    comments: list[PostCommentPublic]


class AddCommentRequest(BaseModel):
    model_config = {"extra": "forbid"}
    player_id: PlayerId
    author_name: str = PydanticField(min_length=1, max_length=255)
    body: str = PydanticField(min_length=1, max_length=2000)
    parent_id: str | None = None
