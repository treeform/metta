"""add coworld canonical flag

Revision ID: b0c1d2e3f4a8
Revises: b0c1d2e3f4a7
Create Date: 2026-05-12 00:00:00.000000
"""

from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op
from packaging.version import Version

revision: str = "b0c1d2e3f4a8"
down_revision: Union[str, Sequence[str], None] = "b0c1d2e3f4a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "coworlds",
        sa.Column("canonical", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    coworlds = sa.table(
        "coworlds",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("version", sa.String()),
        sa.column("created_at", sa.TIMESTAMP(timezone=True)),
        sa.column("canonical", sa.Boolean()),
    )
    bind = op.get_bind()
    rows = bind.execute(sa.select(coworlds.c.id, coworlds.c.name, coworlds.c.version, coworlds.c.created_at)).mappings()
    rows_by_name: dict[str, list[Any]] = {}
    for row in rows:
        rows_by_name.setdefault(row["name"], []).append(row)

    for rows_for_name in rows_by_name.values():
        canonical = max(rows_for_name, key=lambda row: (Version(row["version"]), row["created_at"], str(row["id"])))
        bind.execute(
            coworlds.update().where(coworlds.c.id == canonical["id"]).values(canonical=True),
        )


def downgrade() -> None:
    op.drop_column("coworlds", "canonical")
