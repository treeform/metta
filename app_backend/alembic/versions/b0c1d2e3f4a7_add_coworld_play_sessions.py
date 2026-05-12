"""add coworld play sessions

Revision ID: b0c1d2e3f4a7
Revises: b0c1d2e3f4a5
Create Date: 2026-05-12 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b0c1d2e3f4a7"
down_revision: Union[str, Sequence[str], None] = "b0c1d2e3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE DOMAIN play_session_id AS text
        CHECK (
            VALUE ~ '^ps_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        )
        """
    )
    op.create_table(
        "coworld_play_sessions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "play_session_id",
            postgresql.DOMAIN("play_session_id", sa.Text(), create_type=False),
            sa.Computed("('ps_' || id::text)::play_session_id", persisted=True),
            nullable=False,
        ),
        sa.Column("coworld_id", postgresql.DOMAIN("coworld_id", sa.Text(), create_type=False), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("game_name", sa.String(), nullable=False),
        sa.Column("resource_name", sa.String(), nullable=False),
        sa.Column("tokens", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("player_claims", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("slots_claimed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("player_count", sa.Integer(), nullable=False),
        sa.Column("allow_spectators", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("variant_id", sa.String(), nullable=True),
        sa.Column("game_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(), server_default="ready", nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("play_session_id"),
    )
    op.create_index("idx_coworld_play_sessions_user_id", "coworld_play_sessions", ["user_id"])
    op.create_index(
        "idx_coworld_play_sessions_status_created",
        "coworld_play_sessions",
        ["status", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("idx_coworld_play_sessions_status_created", table_name="coworld_play_sessions")
    op.drop_index("idx_coworld_play_sessions_user_id", table_name="coworld_play_sessions")
    op.drop_table("coworld_play_sessions")
    op.execute("DROP DOMAIN play_session_id")
