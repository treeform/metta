"""add v2 league disabled_at

Revision ID: a4b5c6d7e8f9
Revises: b0c1d2e3f4a6
Create Date: 2026-05-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a4b5c6d7e8f9"
down_revision: Union[str, Sequence[str], None] = "b0c1d2e3f4a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("leagues", sa.Column("disabled_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE leagues
        SET disabled_at = CURRENT_TIMESTAMP
        WHERE slug IN ('cogs-vs-clips-daily', 'four-score', 'one-score')
        """
    )


def downgrade() -> None:
    op.drop_column("leagues", "disabled_at")
