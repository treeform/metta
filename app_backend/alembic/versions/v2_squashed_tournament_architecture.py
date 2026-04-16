"""v2 squashed tournament architecture

Revision ID: v2squashedaaaa
Revises: b1c2d3e4f5a6
Create Date: 2026-04-13 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "v2squashedaaaa"
down_revision: Union[str, Sequence[str], None] = "b1c2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ID_DOMAINS = {
    "game_id": "game_",
    "mod_id": "mod_",
    "league_id": "league_",
    "division_id": "div_",
    "submission_id": "sub_",
    "league_policy_membership_id": "lpm_",
    "round_id": "round_",
    "pool_id": "pool_",
    "episode_request_id": "ereq_",
    "round_result_id": "rres_",
}


def _create_id_domain(domain_name: str, prefix: str) -> None:
    op.execute(
        f"""
        CREATE DOMAIN {domain_name} AS text
        CHECK (
            VALUE ~ '^{prefix}[0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}}$'
        )
        """
    )


def upgrade() -> None:
    for domain_name, prefix in ID_DOMAINS.items():
        _create_id_domain(domain_name, prefix)

    bind = op.get_bind()

    league_submission_status = postgresql.ENUM(
        "pending",
        "processing",
        "placed",
        "rejected",
        "withdrawn",
        name="league_submission_status",
    )
    round_status = postgresql.ENUM(
        "pending",
        "claimed",
        "running",
        "completed",
        "failed",
        "cancelled",
        name="round_status",
    )
    round_execution_backend = postgresql.ENUM(
        "dispatch",
        "mock",
        name="round_execution_backend",
    )
    pool_status = postgresql.ENUM(
        "pending",
        "running",
        "completed",
        "failed",
        name="pool_status",
    )
    league_submission_status.create(bind, checkfirst=False)
    round_status.create(bind, checkfirst=False)
    round_execution_backend.create(bind, checkfirst=False)
    pool_status.create(bind, checkfirst=False)
    league_submission_status.create_type = False
    round_status.create_type = False
    round_execution_backend.create_type = False
    pool_status.create_type = False

    op.create_table(
        "games",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "game_id",
            postgresql.DOMAIN("game_id", sa.Text(), create_type=False),
            sa.Computed("('game_' || id::text)::game_id", persisted=True),
            nullable=False,
        ),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("slug", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("description", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("owner_user_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("game_id"),
        sa.UniqueConstraint("slug", name="games_slug_key"),
    )

    op.create_table(
        "mods",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "mod_id",
            postgresql.DOMAIN("mod_id", sa.Text(), create_type=False),
            sa.Computed("('mod_' || id::text)::mod_id", persisted=True),
            nullable=False,
        ),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("slug", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("description", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("owner_user_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["game_id"], ["games.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mod_id"),
        sa.UniqueConstraint("game_id", "slug", name="mods_game_id_slug_key"),
    )
    op.create_index("idx_mods_game_id", "mods", ["game_id"], unique=False)

    op.create_table(
        "mod_env_configs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column("mod_id", sa.Uuid(), nullable=False),
        sa.Column("env_config_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["mod_id"], ["mods.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["env_config_id"], ["mettagrid_env_configs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mod_id", "env_config_id", name="mod_env_configs_mod_id_env_config_id_key"),
    )
    op.create_index("idx_mod_env_configs_mod_id", "mod_env_configs", ["mod_id"], unique=False)
    op.create_index("idx_mod_env_configs_env_config_id", "mod_env_configs", ["env_config_id"], unique=False)

    op.create_table(
        "leagues",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "league_id",
            postgresql.DOMAIN("league_id", sa.Text(), create_type=False),
            sa.Computed("('league_' || id::text)::league_id", persisted=True),
            nullable=False,
        ),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("mod_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("slug", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("description", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("commissioner_key", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("commissioner_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("rules", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["game_id"], ["games.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mod_id"], ["mods.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("league_id"),
        sa.UniqueConstraint("slug", name="leagues_slug_key"),
    )
    op.create_index("idx_leagues_game_id", "leagues", ["game_id"], unique=False)
    op.create_index("idx_leagues_mod_id", "leagues", ["mod_id"], unique=False)

    op.create_table(
        "divisions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "division_id",
            postgresql.DOMAIN("division_id", sa.Text(), create_type=False),
            sa.Computed("('div_' || id::text)::division_id", persisted=True),
            nullable=False,
        ),
        sa.Column("league_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("description", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("leaderboard_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("round_schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("division_id"),
        sa.UniqueConstraint("league_id", "name", name="divisions_league_id_name_key"),
    )
    op.create_index("idx_divisions_league_id_level", "divisions", ["league_id", "level"], unique=False)

    op.create_table(
        "league_policy_memberships",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "league_policy_membership_id",
            postgresql.DOMAIN("league_policy_membership_id", sa.Text(), create_type=False),
            sa.Computed("('lpm_' || id::text)::league_policy_membership_id", persisted=True),
            nullable=False,
        ),
        sa.Column("league_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("player_id", postgresql.DOMAIN("player_id", sa.Text(), create_type=False), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_champion", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "start_time",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("end_time", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["division_id"], ["divisions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.player_id"],
            name="league_policy_memberships_player_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "league_policy_membership_id",
            name="league_policy_memberships_league_policy_membership_id_key",
        ),
    )
    op.create_index("idx_league_policy_memberships_league_id", "league_policy_memberships", ["league_id"], unique=False)
    op.create_index(
        "idx_league_policy_memberships_division_id",
        "league_policy_memberships",
        ["division_id"],
        unique=False,
    )
    op.create_index(
        "idx_league_policy_memberships_policy_version_id",
        "league_policy_memberships",
        ["policy_version_id"],
        unique=False,
    )
    op.create_index("idx_league_policy_memberships_active", "league_policy_memberships", ["is_active"], unique=False)
    op.create_index(
        "lpm_league_policy_active_key",
        "league_policy_memberships",
        ["league_id", "policy_version_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "lpm_league_player_active_champion_key",
        "league_policy_memberships",
        ["league_id", "player_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true AND is_champion = true AND player_id IS NOT NULL"),
    )

    op.create_table(
        "league_submissions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "submission_id",
            postgresql.DOMAIN("submission_id", sa.Text(), create_type=False),
            sa.Computed("('sub_' || id::text)::submission_id", persisted=True),
            nullable=False,
        ),
        sa.Column("league_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("league_policy_membership_id", sa.Uuid(), nullable=True),
        sa.Column("preferences", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "status",
            league_submission_status,
            server_default=sa.text("'pending'::league_submission_status"),
            nullable=False,
        ),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["league_policy_membership_id"],
            ["league_policy_memberships.id"],
            name="league_submissions_league_policy_membership_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("submission_id"),
    )
    op.create_index("idx_league_submissions_league_id", "league_submissions", ["league_id"], unique=False)
    op.create_index(
        "idx_league_submissions_policy_version_id",
        "league_submissions",
        ["policy_version_id"],
        unique=False,
    )
    op.create_index(
        "idx_league_submissions_status_created_at",
        "league_submissions",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_league_submissions_league_policy_membership_id",
        "league_submissions",
        ["league_policy_membership_id"],
        unique=False,
    )

    op.create_table(
        "rounds",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "round_id",
            postgresql.DOMAIN("round_id", sa.Text(), create_type=False),
            sa.Computed("('round_' || id::text)::round_id", persisted=True),
            nullable=False,
        ),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("commissioner_key", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column(
            "execution_backend",
            round_execution_backend,
            server_default=sa.text("'dispatch'::round_execution_backend"),
            nullable=False,
        ),
        sa.Column("round_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("round_display", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "status",
            round_status,
            server_default=sa.text("'pending'::round_status"),
            nullable=False,
        ),
        sa.Column("error", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["division_id"], ["divisions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("round_id"),
    )
    op.create_index("idx_rounds_division_id", "rounds", ["division_id"], unique=False)
    op.create_index("idx_rounds_status_created_at", "rounds", ["status", "created_at"], unique=False)

    op.create_table(
        "policy_pools",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "pool_id",
            postgresql.DOMAIN("pool_id", sa.Text(), create_type=False),
            sa.Computed("('pool_' || id::text)::pool_id", persisted=True),
            nullable=False,
        ),
        sa.Column("round_id", sa.Uuid(), nullable=True),
        sa.Column("pool_index", sa.Integer(), nullable=True),
        sa.Column("label", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("pool_type", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("mod_id", sa.Uuid(), nullable=False),
        sa.Column("env_config_id", sa.Uuid(), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            pool_status,
            server_default=sa.text("'pending'::pool_status"),
            nullable=False,
        ),
        sa.Column("error", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mod_id"], ["mods.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["env_config_id"], ["mettagrid_env_configs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pool_id"),
    )
    op.create_index("idx_policy_pools_round_id", "policy_pools", ["round_id"], unique=False)
    op.create_index("idx_policy_pools_mod_id", "policy_pools", ["mod_id"], unique=False)
    op.create_index("idx_policy_pools_env_config_id", "policy_pools", ["env_config_id"], unique=False)
    op.create_index(
        "policy_pools_round_id_pool_index_key",
        "policy_pools",
        ["round_id", "pool_index"],
        unique=True,
        postgresql_where=sa.text("round_id IS NOT NULL"),
    )

    op.create_table(
        "policy_pool_entries",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column("pool_id", sa.Uuid(), nullable=False),
        sa.Column("league_policy_membership_id", sa.Uuid(), nullable=True),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("player_id", postgresql.DOMAIN("player_id", sa.Text(), create_type=False), nullable=True),
        sa.Column("seed_order", sa.Integer(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["league_policy_membership_id"],
            ["league_policy_memberships.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pool_id"], ["policy_pools.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.player_id"],
            name="policy_pool_entries_player_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pool_id", "seed_order", name="policy_pool_entries_pool_id_seed_order_key"),
    )
    op.create_index("idx_policy_pool_entries_pool_id", "policy_pool_entries", ["pool_id"], unique=False)
    op.create_index(
        "idx_policy_pool_entries_policy_version_id",
        "policy_pool_entries",
        ["policy_version_id"],
        unique=False,
    )

    op.create_table(
        "episode_requests",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "episode_request_id",
            postgresql.DOMAIN("episode_request_id", sa.Text(), create_type=False),
            sa.Computed("('ereq_' || id::text)::episode_request_id", persisted=True),
            nullable=False,
        ),
        sa.Column("pool_id", sa.Uuid(), nullable=True),
        sa.Column("mod_id", sa.Uuid(), nullable=False),
        sa.Column("env_config_id", sa.Uuid(), nullable=False),
        sa.Column("requester_user_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("job_index", sa.Integer(), nullable=True),
        sa.Column("assignments", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("max_steps", sa.Integer(), nullable=True),
        sa.Column("job_request_id", sa.Uuid(), nullable=True),
        sa.Column(
            "episode_tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["job_request_id"], ["job_requests.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["pool_id"], ["policy_pools.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mod_id"], ["mods.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["env_config_id"], ["mettagrid_env_configs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_request_id"),
        sa.UniqueConstraint("pool_id", "job_index", name="episode_requests_pool_id_job_index_key"),
    )
    op.create_index("idx_episode_requests_pool_id", "episode_requests", ["pool_id"], unique=False)
    op.create_index("idx_episode_requests_mod_id", "episode_requests", ["mod_id"], unique=False)
    op.create_index("idx_episode_requests_env_config_id", "episode_requests", ["env_config_id"], unique=False)
    op.create_index(
        "idx_episode_requests_requester_user_id",
        "episode_requests",
        ["requester_user_id"],
        unique=False,
    )
    op.create_index("idx_episode_requests_job_request_id", "episode_requests", ["job_request_id"], unique=False)

    op.create_table(
        "episode_request_policies",
        sa.Column("episode_request_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["episode_request_id"], ["episode_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("episode_request_id", "position"),
    )
    op.create_index(
        "idx_episode_request_policies_policy_version_id",
        "episode_request_policies",
        ["policy_version_id"],
        unique=False,
    )

    op.create_table(
        "round_results",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v4()"), nullable=False),
        sa.Column(
            "round_result_id",
            postgresql.DOMAIN("round_result_id", sa.Text(), create_type=False),
            sa.Computed("('rres_' || id::text)::round_result_id", persisted=True),
            nullable=False,
        ),
        sa.Column("round_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("result_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("round_result_id"),
        sa.UniqueConstraint("round_id", "policy_version_id", name="round_results_round_id_policy_version_id_key"),
    )
    op.create_index("idx_round_results_round_id_rank", "round_results", ["round_id", "rank"], unique=False)
    op.create_index("idx_round_results_policy_version_id", "round_results", ["policy_version_id"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_round_results_policy_version_id", table_name="round_results")
    op.drop_index("idx_round_results_round_id_rank", table_name="round_results")
    op.drop_table("round_results")

    op.drop_index("idx_episode_request_policies_policy_version_id", table_name="episode_request_policies")
    op.drop_table("episode_request_policies")

    op.drop_index("idx_episode_requests_job_request_id", table_name="episode_requests")
    op.drop_index("idx_episode_requests_requester_user_id", table_name="episode_requests")
    op.drop_index("idx_episode_requests_env_config_id", table_name="episode_requests")
    op.drop_index("idx_episode_requests_mod_id", table_name="episode_requests")
    op.drop_index("idx_episode_requests_pool_id", table_name="episode_requests")
    op.drop_table("episode_requests")

    op.drop_index("idx_policy_pool_entries_policy_version_id", table_name="policy_pool_entries")
    op.drop_index("idx_policy_pool_entries_pool_id", table_name="policy_pool_entries")
    op.drop_table("policy_pool_entries")

    op.drop_index("idx_policy_pools_env_config_id", table_name="policy_pools")
    op.drop_index("idx_policy_pools_mod_id", table_name="policy_pools")
    op.drop_index("idx_policy_pools_round_id", table_name="policy_pools")
    op.drop_index("policy_pools_round_id_pool_index_key", table_name="policy_pools")
    op.drop_table("policy_pools")

    op.drop_index("idx_rounds_status_created_at", table_name="rounds")
    op.drop_index("idx_rounds_division_id", table_name="rounds")
    op.drop_table("rounds")

    op.drop_index("idx_league_submissions_league_policy_membership_id", table_name="league_submissions")
    op.drop_index("idx_league_submissions_status_created_at", table_name="league_submissions")
    op.drop_index("idx_league_submissions_policy_version_id", table_name="league_submissions")
    op.drop_index("idx_league_submissions_league_id", table_name="league_submissions")
    op.drop_table("league_submissions")

    op.drop_index(
        "lpm_league_player_active_champion_key",
        table_name="league_policy_memberships",
    )
    op.drop_index(
        "lpm_league_policy_active_key",
        table_name="league_policy_memberships",
    )
    op.drop_index("idx_league_policy_memberships_active", table_name="league_policy_memberships")
    op.drop_index(
        "idx_league_policy_memberships_policy_version_id",
        table_name="league_policy_memberships",
    )
    op.drop_index("idx_league_policy_memberships_division_id", table_name="league_policy_memberships")
    op.drop_index("idx_league_policy_memberships_league_id", table_name="league_policy_memberships")
    op.drop_table("league_policy_memberships")

    op.drop_index("idx_divisions_league_id_level", table_name="divisions")
    op.drop_table("divisions")

    op.drop_index("idx_leagues_mod_id", table_name="leagues")
    op.drop_index("idx_leagues_game_id", table_name="leagues")
    op.drop_table("leagues")

    op.drop_index("idx_mod_env_configs_env_config_id", table_name="mod_env_configs")
    op.drop_index("idx_mod_env_configs_mod_id", table_name="mod_env_configs")
    op.drop_table("mod_env_configs")

    op.drop_index("idx_mods_game_id", table_name="mods")
    op.drop_table("mods")

    op.drop_table("games")

    bind = op.get_bind()
    postgresql.ENUM(name="pool_status").drop(bind, checkfirst=False)
    postgresql.ENUM(name="round_execution_backend").drop(bind, checkfirst=False)
    postgresql.ENUM(name="round_status").drop(bind, checkfirst=False)
    postgresql.ENUM(name="league_submission_status").drop(bind, checkfirst=False)

    for domain_name in reversed(tuple(ID_DOMAINS)):
        op.execute(f"DROP DOMAIN {domain_name}")
