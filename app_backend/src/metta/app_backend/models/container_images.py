from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import TIMESTAMP, Column, Index, UniqueConstraint, Uuid, text
from sqlalchemy import Enum as SQLEnum
from sqlmodel import Field, SQLModel

from metta.app_backend.models.ids import PrefixedId, generated_prefixed_id_field


class ContainerImageId(PrefixedId):
    prefix = "img_"
    domain_name = "container_image_id"
    column_name = "container_image_id"


class ContainerImageStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    DELETED = "deleted"


class ContainerImage(SQLModel, table=True):
    __tablename__ = "container_images"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("user_id", "name", "version", name="uq_container_image_version"),
        UniqueConstraint("user_id", "client_hash", name="uq_container_image_client_hash"),
        Index("idx_container_images_lookup", "user_id", "name"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    container_image_id: ContainerImageId = generated_prefixed_id_field(ContainerImageId)
    user_id: str
    name: str
    version: int
    client_hash: str | None = None
    ecr_repository: str
    ecr_tag: str
    image_digest: str | None = None
    public_image_uri: str | None = None
    status: ContainerImageStatus = Field(
        default=ContainerImageStatus.PENDING,
        nullable=False,
        sa_type=SQLEnum(
            ContainerImageStatus,
            name="container_image_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        sa_column_kwargs={"server_default": text("'pending'::container_image_status")},
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    ready_at: datetime | None = Field(default=None, sa_column=Column(TIMESTAMP(timezone=True), nullable=True))
    published_at: datetime | None = Field(default=None, sa_column=Column(TIMESTAMP(timezone=True), nullable=True))
    deleted_at: datetime | None = Field(default=None, sa_column=Column(TIMESTAMP(timezone=True), nullable=True))
