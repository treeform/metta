"""add performance indexes for slow query paths

Revision ID: a1b2c3d4e5f7
Revises: d834ccfbfdb8
Create Date: 2026-04-01 12:00:00.000000

Indexes added:
- job_requests.result->>'episode_id': the episode_id hybrid property extracts
  from JSONB on every row; used by leaderboard, match scoring, and orphaned
  match detection.
- episodes.created_at DESC: episode listing orders by this with no index.
- matches.completed_at: orphaned match grace-period filter.

All created CONCURRENTLY to avoid locking tables on prod.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "a1b2c3d4e5f7"
down_revision: Union[str, Sequence[str], None] = "d834ccfbfdb8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_requests_episode_id
            ON job_requests ((result->>'episode_id'))
            WHERE result->>'episode_id' IS NOT NULL
            """
        )

        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_episodes_created_at
            ON episodes (created_at DESC)
            """
        )

        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_matches_completed_at
            ON matches (completed_at)
            WHERE completed_at IS NOT NULL
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_matches_completed_at")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_episodes_created_at")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_job_requests_episode_id")
