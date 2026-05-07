"""Add policy version container image foreign key

Revision ID: c7d8e9f0a1b2
Revises: b6c7d8e9f0a1
Create Date: 2026-05-07
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "b6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "policy_versions",
        sa.Column(
            "container_image_id",
            postgresql.DOMAIN("container_image_id", sa.Text(), create_type=False),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_policy_versions_container_image_id",
        "policy_versions",
        "container_images",
        ["container_image_id"],
        ["container_image_id"],
    )
    op.create_check_constraint(
        "ck_policy_versions_one_artifact_source",
        "policy_versions",
        "NOT (s3_path IS NOT NULL AND container_image_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_policy_versions_one_artifact_source", "policy_versions", type_="check")
    op.drop_constraint("fk_policy_versions_container_image_id", "policy_versions", type_="foreignkey")
    op.drop_column("policy_versions", "container_image_id")
