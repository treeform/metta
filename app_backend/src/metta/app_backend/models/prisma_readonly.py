"""Read-only SQLAlchemy models for Prisma-managed tables.

These tables are owned by Prisma (web/softmax.com/prisma/schema.prisma) and their DDL
is managed by Prisma migrations. SQLAlchemy uses them for READ queries only (plus
lastUsedAt updates on MachineToken). They use a separate MetaData so Alembic never
touches them.
"""

from datetime import datetime

from sqlalchemy import DateTime, MetaData, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

PRISMA_TABLES = {
    "User",
    "MachineToken",
    "Account",
    "Session",
    "VerificationToken",
    "Authenticator",
    "ConsentRecord",
    "GitHubTeamMember",
    "FeedbackSession",
    "FeedbackComment",
    "FeedbackTextEdit",
    "FeedbackTextComment",
    "_prisma_migrations",
}

prisma_metadata = MetaData()


class PrismaBase(DeclarativeBase):
    metadata = prisma_metadata


class PrismaUser(PrismaBase):
    __tablename__ = "User"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)


class PrismaAccount(PrismaBase):
    __tablename__ = "Account"

    user_id: Mapped[str] = mapped_column("userId", String)
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    provider_account_id: Mapped[str] = mapped_column("providerAccountId", String, primary_key=True)


class PrismaMachineToken(PrismaBase):
    __tablename__ = "MachineToken"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String)
    token_hash: Mapped[str] = mapped_column("tokenHash", String, unique=True)
    expiration_time: Mapped[datetime] = mapped_column("expirationTime", DateTime)
    last_used_at: Mapped[datetime | None] = mapped_column("lastUsedAt", DateTime, nullable=True)


class PrismaGitHubTeamMember(PrismaBase):
    __tablename__ = "GitHubTeamMember"

    user_id: Mapped[str] = mapped_column("userId", String, primary_key=True)
    login: Mapped[str] = mapped_column(String)
