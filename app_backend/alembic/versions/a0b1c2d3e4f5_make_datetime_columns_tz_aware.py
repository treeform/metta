"""make datetime columns timezone-aware

Revision ID: a0b1c2d3e4f5
Revises: f9a0b1c2d3e4
Create Date: 2026-03-16 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a0b1c2d3e4f5"
down_revision: Union[str, Sequence[str], None] = "f9a0b1c2d3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ("mettagrid_env_configs", "created_at"),
    ("seasons", "created_at"),
    ("seasons", "disabled_at"),
    ("seasons", "started_at"),
    ("pools", "created_at"),
    ("pool_players", "created_at"),
    ("teams", "created_at"),
    ("matches", "created_at"),
    ("matches", "completed_at"),
    ("membership_changes", "created_at"),
    ("job_requests", "created_at"),
    ("job_requests", "dispatched_at"),
    ("job_requests", "running_at"),
    ("job_requests", "completed_at"),
    ("user_settings", "created_at"),
    ("user_settings", "updated_at"),
    ("sweeps", "created_at"),
    ("sweeps", "updated_at"),
    ("policies", "created_at"),
    ("policy_versions", "created_at"),
    ("episodes", "created_at"),
    ("service_accounts", "created_at"),
    ("eval_tasks", "created_at"),
    ("task_attempts", "assigned_at"),
    ("task_attempts", "started_at"),
    ("task_attempts", "finished_at"),
]

# Originally created in: 7720c3b9167b_initial_migration_baseline.py
# Must be recreated due to restrictions on altering columns on which
# a view depends.
_EVAL_TASKS_VIEW = """\
CREATE VIEW eval_tasks_view AS
SELECT
    t.id, t.command, t.data_uri, t.git_hash, t.attributes,
    t.user_id, t.created_at, t.is_finished, t.latest_attempt_id,
    a.attempt_number, a.status, a.status_details, a.assigned_at,
    a.assignee, a.started_at, a.finished_at, a.output_log_path
FROM eval_tasks t
LEFT JOIN task_attempts a ON t.latest_attempt_id = a.id
"""


def upgrade() -> None:
    """Upgrade schema."""

    # To be dropped forever, eval_tasks_view is no longer
    # in use and marked as such in the code
    op.execute("DROP VIEW IF EXISTS eval_tasks_view")

    for table, column in _COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.TIMESTAMP(timezone=True),
            existing_type=sa.TIMESTAMP(timezone=False),
            existing_nullable=True,
            postgresql_using=f"{column} AT TIME ZONE 'UTC'",
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table, column in reversed(_COLUMNS):
        op.alter_column(
            table,
            column,
            type_=sa.TIMESTAMP(timezone=False),
            existing_type=sa.TIMESTAMP(timezone=True),
            existing_nullable=True,
            postgresql_using=f"{column} AT TIME ZONE 'UTC'",
        )

    # Reverse eval_tasks_view drop for consistency
    op.execute(_EVAL_TASKS_VIEW)
