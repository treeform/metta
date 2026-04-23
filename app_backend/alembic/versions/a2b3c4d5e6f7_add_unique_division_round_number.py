"""add unique constraint on rounds(division_id, round_number)

Revision ID: a2b3c4d5e6f7
Revises: f0a1b2c3d4e5
Create Date: 2026-04-23 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "a2b3c4d5e6f7"
down_revision: Union[str, Sequence[str], None] = "f0a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "rounds_division_id_round_number_key",
        "rounds",
        ["division_id", "round_number"],
    )


def downgrade() -> None:
    op.drop_constraint("rounds_division_id_round_number_key", "rounds", type_="unique")
