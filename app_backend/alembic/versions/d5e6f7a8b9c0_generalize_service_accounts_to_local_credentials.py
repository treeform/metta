"""generalize service accounts to credentials

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-04-08 12:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, Sequence[str], None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.rename_table("service_accounts", "credentials")
    op.alter_column("credentials", "user_id", new_column_name="owner_user_id")
    op.drop_constraint("unique_user_sa_name", "credentials", type_="unique")
    op.drop_index("ix_service_accounts_token_hash", table_name="credentials")
    op.add_column(
        "credentials",
        sa.Column("subject_type", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "credentials",
        sa.Column("subject_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "credentials",
        sa.Column("access_mode", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "credentials",
        sa.Column("scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("credentials", sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("credentials", sa.Column("last_used_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("credentials", sa.Column("revoked_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE credentials
        SET
            subject_type = 'user',
            subject_id = owner_user_id,
            access_mode = CASE
                WHEN token_prefix = 'ssa_' THEN 'inherit_owner'
                ELSE 'external'
            END,
            token_prefix = 'usr_',
            scopes = '["write"]'::jsonb
        """
    )
    op.alter_column("credentials", "subject_type", nullable=False)
    op.alter_column("credentials", "subject_id", nullable=False)
    op.alter_column("credentials", "access_mode", nullable=False)
    op.alter_column("credentials", "scopes", nullable=False)
    op.create_index("ix_credentials_token_hash", "credentials", ["token_hash"], unique=True)
    op.create_index(
        "ix_credentials_active_subject_name",
        "credentials",
        ["owner_user_id", "subject_type", "subject_id", "name"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_credentials_active_subject_name", table_name="credentials")
    op.drop_index("ix_credentials_token_hash", table_name="credentials")
    op.drop_column("credentials", "revoked_at")
    op.drop_column("credentials", "last_used_at")
    op.drop_column("credentials", "expires_at")
    op.drop_column("credentials", "scopes")
    op.drop_column("credentials", "access_mode")
    op.drop_column("credentials", "subject_id")
    op.drop_column("credentials", "subject_type")
    op.alter_column("credentials", "owner_user_id", new_column_name="user_id")
    op.create_unique_constraint("unique_user_sa_name", "credentials", ["name", "user_id"])
    op.create_index("ix_service_accounts_token_hash", "credentials", ["token_hash"], unique=False)
    op.rename_table("credentials", "service_accounts")
