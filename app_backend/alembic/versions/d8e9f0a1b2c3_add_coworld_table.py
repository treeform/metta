"""Add Coworld table

Revision ID: d8e9f0a1b2c3
Revises: c7d8e9f0a1b2
Create Date: 2026-05-07
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d8e9f0a1b2c3"
down_revision: Union[str, Sequence[str], None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE DOMAIN coworld_id AS text
        CHECK (
            VALUE ~ '^cow_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        )
        """
    )
    op.create_table(
        "coworlds",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "coworld_id",
            postgresql.DOMAIN("coworld_id", sa.Text(), create_type=False),
            sa.Computed("('cow_' || id::text)::coworld_id", persisted=True),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("version", sa.String(), nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("manifest_hash", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("coworld_id"),
        sa.UniqueConstraint("user_id", "manifest_hash", name="coworlds_user_id_manifest_hash_key"),
        sa.UniqueConstraint("user_id", "name", "version", name="coworlds_user_id_name_version_key"),
    )
    op.create_index("idx_coworlds_lookup", "coworlds", ["user_id", "name"])


def downgrade() -> None:
    op.drop_index("idx_coworlds_lookup", table_name="coworlds")
    op.drop_table("coworlds")
    op.execute("DROP DOMAIN coworld_id")
