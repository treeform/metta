"""add comment author_name

Revision ID: 5f579e4a9f6c
Revises: f1a2b3c4d5e6
Create Date: 2026-05-07 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "5f579e4a9f6c"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post_comments", sa.Column("author_name", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("post_comments", "author_name")
