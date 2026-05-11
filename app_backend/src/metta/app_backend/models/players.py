from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import TIMESTAMP, Boolean, Column, Index, Uuid, text
from sqlmodel import Field, SQLModel, UniqueConstraint

from metta.app_backend.models.ids import PrefixedId, generated_prefixed_id_field


class PlayerId(PrefixedId):
    prefix = "ply_"
    domain_name = "player_id"
    column_name = "player_id"


class Player(SQLModel, table=True):
    __tablename__ = "players"  # type: ignore[assignment]

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    player_id: PlayerId = generated_prefixed_id_field(PlayerId)
    owner_user_id: str
    name: str
    is_default: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default=text("false")),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    avatar_url: str | None = Field(default=None)
    disabled_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))

    __table_args__ = (
        UniqueConstraint("owner_user_id", "name", name="unique_owner_player_name"),
        Index("idx_players_owner_user_id", "owner_user_id"),
        Index(
            "players_one_default_per_user",
            "owner_user_id",
            unique=True,
            postgresql_where=text("is_default = true"),
        ),
    )
