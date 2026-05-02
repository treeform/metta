"""Add post social interaction tables

Revision ID: 9402759ddeaa
Revises: c6d7e8f9a0b1
Create Date: 2026-04-28 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9402759ddeaa"
down_revision: Union[str, Sequence[str], None] = "c6d7e8f9a0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    comment_id_check = "^cmt_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    op.execute(f"CREATE DOMAIN comment_id AS TEXT CHECK (VALUE ~ '{comment_id_check}')")

    ts = sa.TIMESTAMP(timezone=True)
    ts_default = sa.text("CURRENT_TIMESTAMP")
    uuid_default = sa.text("uuid_generate_v4()")
    player_id_t = postgresql.DOMAIN("player_id", sa.Text(), create_type=False)
    comment_id_t = postgresql.DOMAIN("comment_id", sa.Text(), create_type=False)

    op.create_table(
        "post_views",
        sa.Column("id", sa.Uuid(), server_default=uuid_default, primary_key=True),
        sa.Column("post_id", sa.String(255), nullable=False),
        sa.Column("player_id", player_id_t, nullable=False),
        sa.Column("created_at", ts, server_default=ts_default, nullable=False),
    )
    op.create_index("idx_post_views_post_id", "post_views", ["post_id"])
    op.create_index("idx_post_views_player_id", "post_views", ["player_id"])

    op.create_table(
        "post_reactions",
        sa.Column("id", sa.Uuid(), server_default=uuid_default, primary_key=True),
        sa.Column("post_id", sa.String(255), nullable=False),
        sa.Column("player_id", player_id_t, nullable=False),
        sa.Column("reaction_type", sa.String(32), nullable=False),
        sa.Column("created_at", ts, server_default=ts_default, nullable=False),
        sa.Column("removed_at", ts, nullable=True),
        sa.UniqueConstraint(
            "post_id",
            "player_id",
            "reaction_type",
            name="post_reactions_post_player_type_key",
        ),
    )
    op.create_index("idx_post_reactions_post_id", "post_reactions", ["post_id"])

    op.create_table(
        "post_comments",
        sa.Column("id", sa.Uuid(), server_default=uuid_default, primary_key=True),
        sa.Column(
            "comment_id",
            comment_id_t,
            sa.Computed("('cmt_' || id::text)::comment_id", persisted=True),
            unique=True,
            nullable=False,
        ),
        sa.Column("post_id", sa.String(255), nullable=False),
        sa.Column("author_id", player_id_t, nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", ts, server_default=ts_default, nullable=False),
        sa.Column("removed_at", ts, nullable=True),
    )
    op.create_index(
        "idx_post_comments_post_id_created_at",
        "post_comments",
        ["post_id", "created_at"],
    )
    op.create_index("idx_post_comments_author_id", "post_comments", ["author_id"])


def downgrade() -> None:
    op.drop_table("post_comments")
    op.drop_table("post_reactions")
    op.drop_table("post_views")
    op.execute("DROP DOMAIN IF EXISTS comment_id")
