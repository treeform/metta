"""drop credential access mode

Revision ID: b1c2d3e4f5a6
Revises: ab12cd34ef56
Create Date: 2026-04-09 19:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "ab12cd34ef56"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("credentials", "access_mode")


def downgrade() -> None:
    op.add_column(
        "credentials",
        sa.Column("access_mode", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.execute("UPDATE credentials SET access_mode = 'external' WHERE access_mode IS NULL")
    op.alter_column("credentials", "access_mode", nullable=False)
