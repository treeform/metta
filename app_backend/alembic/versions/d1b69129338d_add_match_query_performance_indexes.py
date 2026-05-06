"""add_match_query_performance_indexes

Revision ID: d1b69129338d
Revises: e72f42db0232
Create Date: 2026-05-06 19:01:16.831888

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d1b69129338d"
down_revision: Union[str, Sequence[str], None] = "e72f42db0232"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "idx_match_players_pool_player_match",
        "match_players",
        ["pool_player_id", "match_id"],
    )
    op.create_index(
        "idx_matches_pool_status_created",
        "matches",
        ["pool_id", "status", sa.text("created_at DESC")],
    )
    op.create_index(
        "idx_match_players_pp_score_not_null",
        "match_players",
        ["pool_player_id", "score"],
        postgresql_where=sa.text("score IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("idx_match_players_pp_score_not_null", table_name="match_players")
    op.drop_index("idx_matches_pool_status_created", table_name="matches")
    op.drop_index("idx_match_players_pool_player_match", table_name="match_players")
