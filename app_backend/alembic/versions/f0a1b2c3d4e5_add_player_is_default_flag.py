"""add player is_default flag

Revision ID: f0a1b2c3d4e5
Revises: v2squashedaaaa
Create Date: 2026-04-17 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f0a1b2c3d4e5"
down_revision: Union[str, Sequence[str], None] = "v2squashedaaaa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "players",
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    # For each user with at least one active Player, mark the earliest-created
    # one as is_default. Prod has few Players today; pick simplicity.
    op.execute(
        """
        WITH ranked AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY owner_user_id
                       ORDER BY created_at ASC, id ASC
                   ) AS rn
            FROM players
            WHERE disabled_at IS NULL
        )
        UPDATE players
        SET is_default = TRUE
        FROM ranked
        WHERE players.id = ranked.id AND ranked.rn = 1
        """
    )

    op.create_index(
        "players_one_default_per_user",
        "players",
        ["owner_user_id"],
        unique=True,
        postgresql_where=sa.text("is_default = true"),
    )


def downgrade() -> None:
    op.drop_index("players_one_default_per_user", table_name="players")
    op.drop_column("players", "is_default")
