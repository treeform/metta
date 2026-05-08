"""Add Coworld episode job type

Revision ID: e9f0a1b2c3d4
Revises: d8e9f0a1b2c3
Create Date: 2026-05-07
"""

from collections.abc import Sequence
from typing import Union

from alembic import op

revision: str = "e9f0a1b2c3d4"
down_revision: Union[str, Sequence[str], None] = "d8e9f0a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'jobtype') THEN
                ALTER TYPE jobtype ADD VALUE IF NOT EXISTS 'coworld_episode';
            END IF;
        END $$;
    """)


def downgrade() -> None:
    pass
