"""add parent_id to post_comments

Revision ID: 0f22f79429f0
Revises: 9402759ddeaa
Create Date: 2026-04-29
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "0f22f79429f0"
down_revision: Union[str, Sequence[str], None] = "9402759ddeaa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post_comments", sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_post_comments_parent", "post_comments", "post_comments", ["parent_id"], ["id"])
    op.create_index("idx_post_comments_parent_id", "post_comments", ["parent_id"])


def downgrade() -> None:
    op.drop_index("idx_post_comments_parent_id", table_name="post_comments")
    op.drop_constraint("fk_post_comments_parent", "post_comments", type_="foreignkey")
    op.drop_column("post_comments", "parent_id")
