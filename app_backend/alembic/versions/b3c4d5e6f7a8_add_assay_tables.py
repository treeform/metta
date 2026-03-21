"""add assay tables

Revision ID: b3c4d5e6f7a8
Revises: a0b1c2d3e4f5
Create Date: 2026-03-16 00:00:00.000000


"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "a0b1c2d3e4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # assay_runs
    op.create_table(
        "assay_runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("compat_version", sa.String(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "scanning",
                "completed",
                "failed",
                name="assay_status",
            ),
            server_default=sa.text("'scanning'::assay_status"),
            nullable=False,
        ),
        sa.Column("total_jobs", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("completed_jobs", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("failed_jobs", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_assay_runs_policy_version", "assay_runs", ["policy_version_id"])
    op.create_index("idx_assay_runs_status", "assay_runs", ["status"])
    op.create_index(
        "idx_assay_runs_dedup",
        "assay_runs",
        [sa.text("policy_version_id"), sa.text("COALESCE(compat_version, '')"), sa.text("name")],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'scanning') AND name IS NOT NULL"),
    )

    # assay_jobs
    op.create_table(
        "assay_jobs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column("assay_run_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("mission_name", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["assay_run_id"], ["assay_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["job_requests.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_assay_jobs_run_id", "assay_jobs", ["assay_run_id"])
    op.create_index("idx_assay_jobs_job_id", "assay_jobs", ["job_id"])


def downgrade() -> None:
    op.drop_index("idx_assay_jobs_job_id", table_name="assay_jobs")
    op.drop_index("idx_assay_jobs_run_id", table_name="assay_jobs")
    op.drop_table("assay_jobs")
    op.drop_index("idx_assay_runs_dedup", table_name="assay_runs")
    op.drop_index("idx_assay_runs_status", table_name="assay_runs")
    op.drop_index("idx_assay_runs_policy_version", table_name="assay_runs")
    op.drop_table("assay_runs")
    sa.Enum(name="assay_status").drop(op.get_bind(), checkfirst=True)
