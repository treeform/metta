"""add player avatar_url

Revision ID: 9785a3ccb801
Revises: 5f579e4a9f6c
Create Date: 2026-05-06 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9785a3ccb801"
down_revision: Union[str, Sequence[str], None] = "5f579e4a9f6c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("players", sa.Column("avatar_url", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("players", "avatar_url")
