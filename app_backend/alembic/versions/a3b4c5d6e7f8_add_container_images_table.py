"""Add container_images table

Revision ID: a3b4c5d6e7f8
Revises: d1b69129338d
Create Date: 2026-05-06
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, Sequence[str], None] = "d1b69129338d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE DOMAIN container_image_id AS text
        CHECK (
            VALUE ~ '^img_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        )
        """
    )

    bind = op.get_bind()
    container_image_status = postgresql.ENUM(
        "pending",
        "ready",
        "deleted",
        name="container_image_status",
    )
    container_image_status.create(bind, checkfirst=False)
    container_image_status.create_type = False

    op.create_table(
        "container_images",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "container_image_id",
            postgresql.DOMAIN("container_image_id", sa.Text(), create_type=False),
            sa.Computed("('img_' || id::text)::container_image_id", persisted=True),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_hash", sa.String(), nullable=False),
        sa.Column("ecr_repository", sa.String(), nullable=False),
        sa.Column("ecr_tag", sa.String(), nullable=False),
        sa.Column("image_digest", sa.String(), nullable=True),
        sa.Column("public_image_uri", sa.String(), nullable=True),
        sa.Column(
            "status",
            container_image_status,
            server_default=sa.text("'pending'::container_image_status"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("ready_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("published_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("container_image_id"),
    )
    op.create_index("idx_container_images_lookup", "container_images", ["user_id", "name"])
    op.create_unique_constraint("uq_container_image_version", "container_images", ["user_id", "name", "version"])
    op.create_unique_constraint("uq_container_image_source_hash", "container_images", ["user_id", "source_hash"])


def downgrade() -> None:
    op.drop_table("container_images")
    bind = op.get_bind()
    postgresql.ENUM(name="container_image_status").drop(bind, checkfirst=False)
    op.execute("DROP DOMAIN container_image_id")
