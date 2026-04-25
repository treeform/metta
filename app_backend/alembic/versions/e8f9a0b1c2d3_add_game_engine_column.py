"""Add game_engine column to mettagrid_env_configs

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2026-04-24 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e8f9a0b1c2d3"
down_revision: Union[str, Sequence[str], None] = "d7e8f9a0b1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "mettagrid_env_configs",
        sa.Column("game_engine", sa.String(), server_default=sa.text("'mettagrid'"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("mettagrid_env_configs", "game_engine")
