"""make v2 games coworld native

Revision ID: b0c1d2e3f4a5
Revises: a4b5c6d7e8f9
Create Date: 2026-05-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b0c1d2e3f4a5"
down_revision: Union[str, Sequence[str], None] = "a4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("games", sa.Column("coworld_name", sa.String(), nullable=True))
    op.create_unique_constraint("games_coworld_name_key", "games", ["coworld_name"])

    op.add_column("episode_requests", sa.Column("coworld_id", sa.String(), nullable=True))
    op.add_column("episode_requests", sa.Column("game_config", postgresql.JSONB(), nullable=True))
    op.execute(
        """
        UPDATE episode_requests
        SET coworld_id = mettagrid_env_configs.config->>'coworld_id',
            game_config = mettagrid_env_configs.config->'game_config'
        FROM mettagrid_env_configs
        WHERE episode_requests.env_config_id = mettagrid_env_configs.id
          AND mettagrid_env_configs.game_engine = 'coworld'
        """
    )
    op.alter_column("policy_pools", "env_config_id", existing_type=sa.UUID(), nullable=True)
    op.alter_column("episode_requests", "env_config_id", existing_type=sa.UUID(), nullable=True)

    op.drop_index("idx_leagues_coworld_name", table_name="leagues")
    op.drop_column("leagues", "coworld_name")


def downgrade() -> None:
    op.add_column("leagues", sa.Column("coworld_name", sa.String(), nullable=True))
    op.execute(
        """
        UPDATE leagues
        SET coworld_name = games.coworld_name
        FROM games
        WHERE leagues.game_id = games.id
          AND games.coworld_name IS NOT NULL
        """
    )
    op.create_index("idx_leagues_coworld_name", "leagues", ["coworld_name"], unique=False)

    op.alter_column("episode_requests", "env_config_id", existing_type=sa.UUID(), nullable=False)
    op.alter_column("policy_pools", "env_config_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("episode_requests", "game_config")
    op.drop_column("episode_requests", "coworld_id")

    op.drop_constraint("games_coworld_name_key", "games", type_="unique")
    op.drop_column("games", "coworld_name")
