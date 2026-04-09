"""add policy version player provenance

Revision ID: ab12cd34ef56
Revises: d5e6f7a8b9c0
Create Date: 2026-04-09 14:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "ab12cd34ef56"
down_revision: Union[str, Sequence[str], None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "policy_versions",
        sa.Column("player_id", postgresql.DOMAIN("player_id", sa.Text(), create_type=False), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("policy_versions", "player_id")
