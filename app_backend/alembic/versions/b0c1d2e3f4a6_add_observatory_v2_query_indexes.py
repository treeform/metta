"""add observatory v2 query indexes

Revision ID: b0c1d2e3f4a6
Revises: 9785a3ccb801
Create Date: 2026-05-11 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "b0c1d2e3f4a6"
down_revision: Union[str, Sequence[str], None] = "9785a3ccb801"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_players_owner_user_id
            ON players (owner_user_id)
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_policy_versions_player_id
            ON policy_versions (player_id)
            WHERE player_id IS NOT NULL
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_league_policy_memberships_player_id
            ON league_policy_memberships (player_id)
            WHERE player_id IS NOT NULL
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_episode_requests_created_at
            ON episode_requests (created_at DESC)
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_episode_request_policies_request_position
            ON episode_request_policies (episode_request_id, position)
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_episode_request_policies_request_position")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_episode_requests_created_at")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_league_policy_memberships_player_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_policy_versions_player_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_players_owner_user_id")
