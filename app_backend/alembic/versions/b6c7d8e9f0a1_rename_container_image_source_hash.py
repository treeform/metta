"""Rename container image source_hash to client_hash

Revision ID: b6c7d8e9f0a1
Revises: a3b4c5d6e7f8
Create Date: 2026-05-07
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "b6c7d8e9f0a1"
down_revision: Union[str, Sequence[str], None] = "a3b4c5d6e7f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_container_image_source_hash", "container_images", type_="unique")
    op.alter_column(
        "container_images",
        "source_hash",
        new_column_name="client_hash",
        existing_type=sa.String(),
        nullable=True,
    )
    op.create_unique_constraint("uq_container_image_client_hash", "container_images", ["user_id", "client_hash"])


def downgrade() -> None:
    op.drop_constraint("uq_container_image_client_hash", "container_images", type_="unique")
    op.execute("UPDATE container_images SET client_hash = 'unknown-' || container_image_id WHERE client_hash IS NULL")
    op.alter_column(
        "container_images",
        "client_hash",
        new_column_name="source_hash",
        existing_type=sa.String(),
        nullable=False,
    )
    op.create_unique_constraint("uq_container_image_source_hash", "container_images", ["user_id", "source_hash"])
