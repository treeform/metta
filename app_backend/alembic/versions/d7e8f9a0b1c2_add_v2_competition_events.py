"""add v2 competition events

Revision ID: d7e8f9a0b1c2
Revises: a2b3c4d5e6f7
Create Date: 2026-04-23 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d7e8f9a0b1c2"
down_revision: Union[str, Sequence[str], None] = "a2b3c4d5e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE DOMAIN competition_event_id AS text
        CHECK (
            VALUE ~ '^event_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        )
        """
    )

    bind = op.get_bind()
    competition_event_audience = postgresql.ENUM(
        "public",
        "player",
        "user",
        name="competition_event_audience",
    )
    competition_event_audience.create(bind, checkfirst=False)
    competition_event_audience.create_type = False

    op.create_table(
        "competition_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "competition_event_id",
            postgresql.DOMAIN("competition_event_id", sa.Text(), create_type=False),
            sa.Computed("('event_' || id::text)::competition_event_id", persisted=True),
            nullable=False,
        ),
        sa.Column("event_type", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("audience", competition_event_audience, nullable=False),
        sa.Column("user_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("player_id", postgresql.DOMAIN("player_id", sa.Text(), create_type=False), nullable=True),
        sa.Column("policy_version_id", sa.Uuid(), nullable=True),
        sa.Column("league_id", sa.Uuid(), nullable=True),
        sa.Column("division_id", sa.Uuid(), nullable=True),
        sa.Column("round_id", sa.Uuid(), nullable=True),
        sa.Column("league_policy_membership_id", sa.Uuid(), nullable=True),
        sa.Column("submission_id", sa.Uuid(), nullable=True),
        sa.Column("headline", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("summary", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["division_id"], ["divisions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["league_policy_membership_id"],
            ["league_policy_memberships.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["player_id"], ["players.player_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submission_id"], ["league_submissions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("competition_event_id"),
        sa.UniqueConstraint("round_id", "event_type", name="competition_events_round_id_event_type_key"),
        sa.UniqueConstraint(
            "league_policy_membership_id",
            "event_type",
            name="competition_events_membership_id_event_type_key",
        ),
    )
    op.create_index("idx_competition_events_audience_created_at", "competition_events", ["audience", "created_at"])
    op.create_index("idx_competition_events_division_created_at", "competition_events", ["division_id", "created_at"])
    op.create_index("idx_competition_events_league_created_at", "competition_events", ["league_id", "created_at"])
    op.create_index("idx_competition_events_player_created_at", "competition_events", ["player_id", "created_at"])
    op.create_index("idx_competition_events_policy_version_id", "competition_events", ["policy_version_id"])
    op.create_index("idx_competition_events_round_id", "competition_events", ["round_id"])
    op.create_index("idx_competition_events_type_created_at", "competition_events", ["event_type", "created_at"])
    op.create_index("idx_competition_events_user_created_at", "competition_events", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_competition_events_user_created_at", table_name="competition_events")
    op.drop_index("idx_competition_events_type_created_at", table_name="competition_events")
    op.drop_index("idx_competition_events_round_id", table_name="competition_events")
    op.drop_index("idx_competition_events_policy_version_id", table_name="competition_events")
    op.drop_index("idx_competition_events_player_created_at", table_name="competition_events")
    op.drop_index("idx_competition_events_league_created_at", table_name="competition_events")
    op.drop_index("idx_competition_events_division_created_at", table_name="competition_events")
    op.drop_index("idx_competition_events_audience_created_at", table_name="competition_events")
    op.drop_table("competition_events")

    bind = op.get_bind()
    postgresql.ENUM(name="competition_event_audience").drop(bind, checkfirst=False)
    op.execute("DROP DOMAIN competition_event_id")
