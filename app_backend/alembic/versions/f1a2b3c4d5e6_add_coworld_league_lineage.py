"""add coworld league lineage

Revision ID: f1a2b3c4d5e6
Revises: e9f0a1b2c3d4
Create Date: 2026-05-08 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "e9f0a1b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("leagues", sa.Column("coworld_name", sa.String(), nullable=True))
    op.alter_column("leagues", "mod_id", existing_type=sa.UUID(), nullable=True)
    op.create_index("idx_leagues_coworld_name", "leagues", ["coworld_name"], unique=False)

    op.alter_column("policy_pools", "mod_id", existing_type=sa.UUID(), nullable=True)
    op.alter_column("episode_requests", "mod_id", existing_type=sa.UUID(), nullable=True)


def downgrade() -> None:
    op.alter_column("episode_requests", "mod_id", existing_type=sa.UUID(), nullable=False)
    op.alter_column("policy_pools", "mod_id", existing_type=sa.UUID(), nullable=False)

    op.drop_index("idx_leagues_coworld_name", table_name="leagues")
    op.alter_column("leagues", "mod_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("leagues", "coworld_name")
