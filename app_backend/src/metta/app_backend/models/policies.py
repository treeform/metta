from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Optional
from uuid import UUID, uuid4

from sqlalchemy import TIMESTAMP, CheckConstraint, Column, ForeignKey, Index, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, Relationship, SQLModel

from metta.app_backend.models.container_images import ContainerImageId
from metta.app_backend.models.ids import PrefixedIdType
from metta.app_backend.models.players import PlayerId

if TYPE_CHECKING:
    from metta.app_backend.models.assay import AssayRun
    from metta.app_backend.models.container_images import ContainerImage
    from metta.app_backend.models.players import Player
    from metta.app_backend.models.tournament import PoolPlayer


class Policy(SQLModel, table=True):
    __tablename__ = "policies"  # type: ignore[assignment]

    id: UUID = Field(
        default_factory=uuid4, primary_key=True, sa_column_kwargs={"server_default": text("uuid_generate_v4()")}
    )
    name: str = Field(unique=True)
    user_id: str
    attributes: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    versions: list["PolicyVersion"] = Relationship(back_populates="policy")


class PolicyVersion(SQLModel, table=True):
    __tablename__ = "policy_versions"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("policy_id", "version", name="policy_versions_policy_id_version_key"),
        Index(
            "idx_policy_versions_player_id",
            "player_id",
            postgresql_where=text("player_id IS NOT NULL"),
        ),
        CheckConstraint(
            "NOT (s3_path IS NOT NULL AND container_image_id IS NOT NULL)",
            name="ck_policy_versions_one_artifact_source",
        ),
    )

    id: UUID = Field(
        default_factory=uuid4, primary_key=True, sa_column_kwargs={"server_default": text("uuid_generate_v4()")}
    )
    internal_id: int | None = Field(
        default=None,
        sa_column_kwargs={
            "autoincrement": True,
            "unique": True,
            "server_default": text("nextval('policy_versions_internal_id_seq')"),
        },
    )
    policy_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policies.id", ondelete="CASCADE"), index=True, nullable=False)
    )
    version: int
    s3_path: str | None = None
    container_image_id: ContainerImageId | None = Field(
        default=None,
        sa_column=Column(
            PrefixedIdType(ContainerImageId),
            ForeignKey("container_images.container_image_id"),
            nullable=True,
        ),
    )
    git_hash: str | None = None
    policy_spec: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))  # deprecated
    attributes: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    player_id: PlayerId | None = Field(default=None, sa_column=Column(PrefixedIdType(PlayerId), nullable=True))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    policy: Policy = Relationship(back_populates="versions")
    container_image: Optional["ContainerImage"] = Relationship()
    player: Optional["Player"] = Relationship(
        sa_relationship_kwargs={
            "primaryjoin": "foreign(PolicyVersion.player_id) == Player.player_id",
            "viewonly": True,
        }
    )
    pool_players: list["PoolPlayer"] = Relationship(back_populates="policy_version")
    tags: list["PolicyVersionTag"] = Relationship(back_populates="policy_version")
    assay_runs: list["AssayRun"] = Relationship(back_populates="policy_version")


class PolicyVersionTag(SQLModel, table=True):
    __tablename__ = "policy_version_tags"  # type: ignore[assignment]
    __table_args__ = (Index("idx_policy_version_tags_key_value", "key", "value"),)

    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), primary_key=True)
    )
    key: str = Field(primary_key=True)
    value: str

    policy_version: PolicyVersion = Relationship(back_populates="tags")


# Import tournament and assay after all models are defined to resolve forward references.
import metta.app_backend.models.assay as _assay  # noqa: E402, F401
from metta.app_backend.models import tournament as _tournament  # noqa: E402, F401
