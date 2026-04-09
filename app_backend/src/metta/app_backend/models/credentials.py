from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import TIMESTAMP, Column, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class CredentialSubjectType(StrEnum):
    USER = "user"
    PLAYER = "player"


class CredentialAccessMode(StrEnum):
    EXTERNAL = "external"
    INHERIT_OWNER = "inherit_owner"


class CredentialScope(StrEnum):
    WRITE = "write"


class CredentialTokenPrefix(StrEnum):
    USER = "usr_"
    PLAYER = "ply_"


class Credential(SQLModel, table=True):
    __tablename__: str = "credentials"

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    name: str
    owner_user_id: str
    subject_type: str = Field(
        default=CredentialSubjectType.USER,
        sa_column_kwargs={"server_default": text("'user'")},
    )
    subject_id: str
    access_mode: str = Field(
        default=CredentialAccessMode.EXTERNAL,
        sa_column_kwargs={"server_default": text("'external'")},
    )
    token_hash: str = Field(index=True, sa_column_kwargs={"unique": True})
    token_preview: str
    token_prefix: str = Field(
        default=CredentialTokenPrefix.USER,
        sa_column_kwargs={"server_default": text("'usr_'")},
    )
    scopes: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    expires_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    last_used_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    revoked_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))

    __table_args__ = (
        Index(
            "ix_credentials_active_subject_name",
            "owner_user_id",
            "subject_type",
            "subject_id",
            "name",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )
