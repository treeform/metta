"""Add posts table for daily leaderboard snapshots

Revision ID: e72f42db0232
Revises: 0f22f79429f0
Create Date: 2026-04-29 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e72f42db0232"
down_revision: Union[str, Sequence[str], None] = "0f22f79429f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    post_id_check = "^post_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    op.execute(f"CREATE DOMAIN post_id AS TEXT CHECK (VALUE ~ '{post_id_check}')")

    ts = sa.TIMESTAMP(timezone=True)
    ts_default = sa.text("CURRENT_TIMESTAMP")
    uuid_default = sa.text("uuid_generate_v4()")
    post_id_t = postgresql.DOMAIN("post_id", sa.Text(), create_type=False)

    op.create_table(
        "posts",
        sa.Column("id", sa.Uuid(), server_default=uuid_default, primary_key=True),
        sa.Column(
            "post_id",
            post_id_t,
            sa.Computed("('post_' || id::text)::post_id", persisted=True),
            unique=True,
            nullable=False,
        ),
        sa.Column(
            "division_id",
            sa.Uuid(),
            sa.ForeignKey("divisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entries", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", ts, server_default=ts_default, nullable=False),
    )
    op.create_index("idx_posts_division_created", "posts", ["division_id", "created_at"])
    op.create_index("idx_posts_created_at", "posts", ["created_at"])


def downgrade() -> None:
    op.drop_table("posts")
    op.execute("DROP DOMAIN IF EXISTS post_id")
