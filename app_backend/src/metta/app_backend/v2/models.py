from datetime import UTC, datetime
from enum import Enum
from typing import Any, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, computed_field
from pydantic import Field as PydanticField
from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import ARRAY, INTEGER, JSONB
from sqlmodel import Field, Relationship, SQLModel

from metta.app_backend.models.ids import PrefixedId, PrefixedIdType, generated_prefixed_id_field
from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig

POSTGRES_INT32_MIN = -(2**31)
POSTGRES_INT32_MAX = 2**31 - 1

# ---------------------------------------------------------------------------
# Public wrappers for external models. Reused as nested sub-models in all v2
# Public classes. Each has `from_attributes=True` so FastAPI can auto-marshal
# from a loaded ORM instance via `response_model=`.
# ---------------------------------------------------------------------------


class PolicyPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: UUID
    name: str


class PlayerPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: PlayerId = PydanticField(validation_alias="player_id")
    name: str
    avatar_url: str | None = None


class PolicyVersionPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: UUID
    policy: PolicyPublic
    version: int
    player_id: PlayerId | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def label(self) -> str:
        return f"{self.policy.name}:v{self.version}"


class EnvConfigPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: UUID
    name: str | None = None
    compat_version: str | None = None
    num_agents: int | None = None
    created_at: datetime


class GameId(PrefixedId):
    prefix = "game_"
    domain_name = "game_id"
    column_name = "game_id"


class ModId(PrefixedId):
    prefix = "mod_"
    domain_name = "mod_id"
    column_name = "mod_id"


class CoworldId(PrefixedId):
    prefix = "cow_"
    domain_name = "coworld_id"
    column_name = "coworld_id"


class PlaySessionId(PrefixedId):
    prefix = "ps_"
    domain_name = "play_session_id"
    column_name = "play_session_id"


class LeagueId(PrefixedId):
    prefix = "league_"
    domain_name = "league_id"
    column_name = "league_id"


class DivisionId(PrefixedId):
    prefix = "div_"
    domain_name = "division_id"
    column_name = "division_id"


class SubmissionId(PrefixedId):
    prefix = "sub_"
    domain_name = "submission_id"
    column_name = "submission_id"


class LeaguePolicyMembershipId(PrefixedId):
    prefix = "lpm_"
    domain_name = "league_policy_membership_id"
    column_name = "league_policy_membership_id"


class RoundId(PrefixedId):
    prefix = "round_"
    domain_name = "round_id"
    column_name = "round_id"


class PoolId(PrefixedId):
    prefix = "pool_"
    domain_name = "pool_id"
    column_name = "pool_id"


class EpisodeRequestId(PrefixedId):
    prefix = "ereq_"
    domain_name = "episode_request_id"
    column_name = "episode_request_id"


class RoundResultId(PrefixedId):
    prefix = "rres_"
    domain_name = "round_result_id"
    column_name = "round_result_id"


class CompetitionEventId(PrefixedId):
    prefix = "event_"
    domain_name = "competition_event_id"
    column_name = "competition_event_id"


class LeagueSubmissionStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    placed = "placed"
    rejected = "rejected"
    withdrawn = "withdrawn"


class RoundStatus(str, Enum):
    pending = "pending"
    claimed = "claimed"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class RoundExecutionBackend(str, Enum):
    dispatch = "dispatch"
    mock = "mock"


class PoolStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class EpisodeRequestStatus(str, Enum):
    pending = "pending"
    submitted = "submitted"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class CompetitionEventAudience(str, Enum):
    public = "public"
    player = "player"
    user = "user"


COMPETITION_EVENT_ROUND_COMPLETED = "round_completed"
COMPETITION_EVENT_LEAGUE_POLICY_MEMBERSHIP_PLACED = "league_policy_membership_placed"
COMPETITION_EVENT_POLICY_ERROR = "policy_error"


# SQLModel multi-model pattern: _XxxBase holds the shared content fields
# (no `table=True`), Xxx is the table class inheriting the base plus server-managed
# fields + relationships, XxxPublic is the API response shape with `from_attributes`
# so FastAPI can auto-marshal from a loaded ORM instance. Joined parents are exposed
# as nested Public sub-models rather than flattened `*_name` fields.
# See metta/app_backend/models/job_request.py for the pattern reference.


class _GameBase(SQLModel):
    name: str
    slug: str
    coworld_name: str | None = Field(default=None, sa_column=Column(String, nullable=True))
    description: str | None = None
    owner_user_id: str
    notes: str | None = None


class Game(_GameBase, table=True):
    __tablename__ = "games"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("slug", name="games_slug_key"),
        UniqueConstraint("coworld_name", name="games_coworld_name_key"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    game_id: GameId = generated_prefixed_id_field(GameId)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )


class GamePublic(_GameBase):
    model_config = {"from_attributes": True, "populate_by_name": True}  # type: ignore[misc]
    id: GameId = PydanticField(validation_alias="game_id")
    coworld_id: CoworldId | None = None
    created_at: datetime


class _ModBase(SQLModel):
    name: str
    slug: str
    description: str | None = None
    owner_user_id: str
    notes: str | None = None


class Mod(_ModBase, table=True):
    __tablename__ = "mods"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("game_id", "slug", name="mods_game_id_slug_key"),
        Index("idx_mods_game_id", "game_id"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    mod_id: ModId = generated_prefixed_id_field(ModId)
    game_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("games.id", ondelete="CASCADE"), nullable=False))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    game: Game = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class ModPublic(_ModBase):
    model_config = {"from_attributes": True, "populate_by_name": True}  # type: ignore[misc]
    id: ModId = PydanticField(validation_alias="mod_id")
    game: GamePublic
    created_at: datetime


class ModEnvConfig(SQLModel, table=True):
    __tablename__ = "mod_env_configs"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("mod_id", "env_config_id", name="mod_env_configs_mod_id_env_config_id_key"),
        Index("idx_mod_env_configs_mod_id", "mod_id"),
        Index("idx_mod_env_configs_env_config_id", "env_config_id"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    mod_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("mods.id", ondelete="CASCADE"), nullable=False))
    env_config_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("mettagrid_env_configs.id", ondelete="RESTRICT"), nullable=False)
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    mod: Mod = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    env_config: MettagridEnvConfig = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class ModEnvConfigPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: UUID
    mod: ModPublic
    env_config: EnvConfigPublic
    created_at: datetime


class Coworld(SQLModel, table=True):
    __tablename__ = "coworlds"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("user_id", "name", "version", name="coworlds_user_id_name_version_key"),
        UniqueConstraint("user_id", "manifest_hash", name="coworlds_user_id_manifest_hash_key"),
        Index("idx_coworlds_lookup", "user_id", "name"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    coworld_id: CoworldId = generated_prefixed_id_field(CoworldId)
    user_id: str
    name: str
    version: str
    canonical: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, server_default=text("false")))
    manifest: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    manifest_hash: str
    size_bytes: int
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )


class CoworldPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: CoworldId = PydanticField(validation_alias="coworld_id")
    name: str
    version: str
    canonical: bool
    manifest: dict[str, Any]
    manifest_hash: str
    size_bytes: int
    created_at: datetime


class CoworldPlaySession(SQLModel, table=True):
    __tablename__ = "coworld_play_sessions"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_coworld_play_sessions_user_id", "user_id"),
        Index("idx_coworld_play_sessions_status_created", "status", text("created_at DESC")),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    play_session_id: PlaySessionId = generated_prefixed_id_field(PlaySessionId)
    coworld_id: CoworldId = Field(sa_column=Column(PrefixedIdType(CoworldId), nullable=False))
    user_id: str
    game_name: str
    resource_name: str
    tokens: list[str] = Field(sa_column=Column(JSONB, nullable=False))
    player_claims: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSONB, nullable=False))
    slots_claimed: int = Field(default=0, sa_column=Column(Integer, nullable=False, server_default=text("0")))
    player_count: int
    allow_spectators: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default=text("false")),
    )
    variant_id: str | None = None
    game_config: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    status: str = Field(default="ready")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    ended_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))


class _LeagueBase(SQLModel):
    name: str
    slug: str
    description: str | None = None
    commissioner_key: str
    commissioner_config: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    rules: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    public: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, server_default=text("false")))
    hidden: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, server_default=text("false")))
    disabled_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    notes: str | None = None


class League(_LeagueBase, table=True):
    __tablename__ = "leagues"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("slug", name="leagues_slug_key"),
        Index("idx_leagues_game_id", "game_id"),
        Index("idx_leagues_mod_id", "mod_id"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    league_id: LeagueId = generated_prefixed_id_field(LeagueId)
    game_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("games.id", ondelete="CASCADE"), nullable=False))
    mod_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("mods.id", ondelete="CASCADE"), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    game: Game = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    mod: Mod | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class LeaguePublic(_LeagueBase):
    model_config = {"from_attributes": True, "populate_by_name": True}  # type: ignore[misc]
    id: LeagueId = PydanticField(validation_alias="league_id")
    game: GamePublic
    mod: ModPublic | None
    created_at: datetime


class _DivisionBase(SQLModel):
    name: str
    level: int
    description: str | None = None
    leaderboard_config: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    round_schedule: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    notes: str | None = None


class Division(_DivisionBase, table=True):
    __tablename__ = "divisions"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("league_id", "name", name="divisions_league_id_name_key"),
        Index("idx_divisions_league_id_level", "league_id", "level"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    division_id: DivisionId = generated_prefixed_id_field(DivisionId)
    league_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    league: League = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class DivisionCommissionerDescriptionPublic(BaseModel):
    round_schedule: str
    next_round: str | None = None
    round_structure: str
    leaderboard_rules: str
    scoring_mechanics: str | None = None


class DivisionPublic(_DivisionBase):
    model_config = {"from_attributes": True, "populate_by_name": True}  # type: ignore[misc]
    id: DivisionId = PydanticField(validation_alias="division_id")
    league: LeaguePublic
    created_at: datetime
    commissioner_description: DivisionCommissionerDescriptionPublic | None = None


class _LeagueSubmissionBase(SQLModel):
    preferences: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    notes: str | None = None


class LeagueSubmission(_LeagueSubmissionBase, table=True):
    __tablename__ = "league_submissions"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_league_submissions_league_id", "league_id"),
        Index("idx_league_submissions_policy_version_id", "policy_version_id"),
        Index("idx_league_submissions_league_policy_membership_id", "league_policy_membership_id"),
        Index("idx_league_submissions_status_created_at", "status", "created_at"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    submission_id: SubmissionId = generated_prefixed_id_field(SubmissionId)
    league_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False))
    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    league_policy_membership_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("league_policy_memberships.id", ondelete="SET NULL"), nullable=True),
    )
    status: LeagueSubmissionStatus = Field(
        default=LeagueSubmissionStatus.pending,
        nullable=False,
        sa_type=SQLEnum(LeagueSubmissionStatus, name="league_submission_status"),
        sa_column_kwargs={"server_default": text("'pending'::league_submission_status")},
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    league: League = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    policy_version: PolicyVersion = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    league_policy_membership: Optional["LeaguePolicyMembership"] = Relationship(
        sa_relationship_kwargs={"lazy": "raise", "foreign_keys": "LeagueSubmission.league_policy_membership_id"}
    )

    @property
    def player(self) -> Player | None:
        return self.policy_version.player

    @property
    def league_policy_membership_public_id(self) -> LeaguePolicyMembershipId | None:
        membership = self.league_policy_membership
        return None if membership is None else membership.league_policy_membership_id


class LeagueSubmissionPublic(_LeagueSubmissionBase):
    model_config = {"from_attributes": True, "populate_by_name": True}  # type: ignore[misc]
    id: SubmissionId = PydanticField(validation_alias="submission_id")
    status: LeagueSubmissionStatus
    league: LeaguePublic
    policy_version: PolicyVersionPublic
    player: PlayerPublic | None
    league_policy_membership_id: LeaguePolicyMembershipId | None = PydanticField(
        default=None,
        validation_alias="league_policy_membership_public_id",
    )
    created_at: datetime


class _LeaguePolicyMembershipBase(SQLModel):
    is_active: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default=text("true")),
    )
    is_champion: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default=text("false")),
    )
    start_time: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    end_time: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    notes: str | None = None


# league_id is denormalized from division_id -> divisions.league_id so that the
# active-membership uniqueness constraints can be enforced in Postgres, which
# cannot express unique constraints across a join.
class LeaguePolicyMembership(_LeaguePolicyMembershipBase, table=True):
    __tablename__ = "league_policy_memberships"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_league_policy_memberships_league_id", "league_id"),
        Index("idx_league_policy_memberships_division_id", "division_id"),
        Index("idx_league_policy_memberships_policy_version_id", "policy_version_id"),
        Index(
            "idx_league_policy_memberships_player_id",
            "player_id",
            postgresql_where=text("player_id IS NOT NULL"),
        ),
        Index("idx_league_policy_memberships_active", "is_active"),
        Index(
            "lpm_league_policy_active_key",
            "league_id",
            "policy_version_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        Index(
            "lpm_league_player_active_champion_key",
            "league_id",
            "player_id",
            unique=True,
            postgresql_where=text("is_active = true AND is_champion = true AND player_id IS NOT NULL"),
        ),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    league_policy_membership_id: LeaguePolicyMembershipId = generated_prefixed_id_field(LeaguePolicyMembershipId)
    league_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False))
    division_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False))
    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    player_id: PlayerId | None = Field(
        default=None,
        sa_column=Column(
            PrefixedIdType(PlayerId),
            ForeignKey("players.player_id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    league: League = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    division: Division = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    policy_version: PolicyVersion = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    player: Player | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class LeaguePolicyMembershipPublic(_LeaguePolicyMembershipBase):
    model_config = {"from_attributes": True, "populate_by_name": True}  # type: ignore[misc]
    id: LeaguePolicyMembershipId = PydanticField(validation_alias="league_policy_membership_id")
    league: LeaguePublic
    division: DivisionPublic
    policy_version: PolicyVersionPublic
    player: PlayerPublic | None
    created_at: datetime


class Round(SQLModel, table=True):
    __tablename__ = "rounds"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_rounds_division_id", "division_id"),
        Index("idx_rounds_status_created_at", "status", "created_at"),
        UniqueConstraint("division_id", "round_number", name="rounds_division_id_round_number_key"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    round_id: RoundId = generated_prefixed_id_field(RoundId)
    division_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False))
    round_number: int
    commissioner_key: str
    execution_backend: RoundExecutionBackend = Field(
        default=RoundExecutionBackend.dispatch,
        nullable=False,
        sa_type=SQLEnum(RoundExecutionBackend, name="round_execution_backend"),
        sa_column_kwargs={"server_default": text("'dispatch'::round_execution_backend")},
    )
    round_config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    round_display: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    status: RoundStatus = Field(
        default=RoundStatus.pending,
        nullable=False,
        sa_type=SQLEnum(RoundStatus, name="round_status"),
        sa_column_kwargs={"server_default": text("'pending'::round_status")},
    )
    error: str | None = None
    started_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    completed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    division: Division = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class RoundPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: RoundId = PydanticField(validation_alias="round_id")
    round_number: int
    commissioner_key: str
    execution_backend: RoundExecutionBackend
    round_config: dict[str, Any]
    round_display: dict[str, Any] | None = None
    status: RoundStatus
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    division: DivisionPublic
    created_at: datetime


class RoundListPublic(BaseModel):
    entries: list[RoundPublic]
    total_count: int
    limit: int
    offset: int


class PolicyPool(SQLModel, table=True):
    __tablename__ = "policy_pools"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_policy_pools_round_id", "round_id"),
        Index("idx_policy_pools_mod_id", "mod_id"),
        Index("idx_policy_pools_env_config_id", "env_config_id"),
        Index(
            "policy_pools_round_id_pool_index_key",
            "round_id",
            "pool_index",
            unique=True,
            postgresql_where=text("round_id IS NOT NULL"),
        ),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    pool_id: PoolId = generated_prefixed_id_field(PoolId)
    round_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("rounds.id", ondelete="CASCADE"), nullable=True),
    )
    pool_index: int | None = None
    label: str
    pool_type: str
    mod_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("mods.id", ondelete="CASCADE"), nullable=True),
    )
    env_config_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("mettagrid_env_configs.id", ondelete="RESTRICT"), nullable=True),
    )
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    status: PoolStatus = Field(
        default=PoolStatus.pending,
        nullable=False,
        sa_type=SQLEnum(PoolStatus, name="pool_status"),
        sa_column_kwargs={"server_default": text("'pending'::pool_status")},
    )
    error: str | None = None
    started_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    completed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    round: Round | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    mod: Mod | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    env_config: MettagridEnvConfig | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})

    @property
    def round_public_id(self) -> RoundId | None:
        return None if self.round is None else self.round.round_id

    @property
    def coworld_id(self) -> str | None:
        if self.env_config is None or self.env_config.game_engine != "coworld":
            return None
        value = self.env_config.config["coworld_id"]
        assert isinstance(value, str), f"Pool {self.id} coworld env_config is missing coworld_id"
        return value


class PolicyPoolPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: PoolId = PydanticField(validation_alias="pool_id")
    round_id: RoundId | None = PydanticField(default=None, validation_alias="round_public_id")
    pool_index: int | None = None
    label: str
    pool_type: str
    mod: ModPublic | None
    env_config: EnvConfigPublic | None
    coworld_id: str | None = None
    config: dict[str, Any]
    status: PoolStatus
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class PolicyPoolEntry(SQLModel, table=True):
    __tablename__ = "policy_pool_entries"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_policy_pool_entries_pool_id", "pool_id"),
        Index("idx_policy_pool_entries_policy_version_id", "policy_version_id"),
        UniqueConstraint("pool_id", "seed_order", name="policy_pool_entries_pool_id_seed_order_key"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    pool_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("policy_pools.id", ondelete="CASCADE"), nullable=False))
    league_policy_membership_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("league_policy_memberships.id", ondelete="SET NULL"), nullable=True),
    )
    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    player_id: PlayerId | None = Field(
        default=None,
        sa_column=Column(
            PrefixedIdType(PlayerId),
            ForeignKey("players.player_id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    seed_order: int
    metadata_: dict[str, Any] | None = Field(default=None, sa_column=Column("metadata", JSONB))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    pool: PolicyPool = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    policy_version: PolicyVersion = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    player: Player | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    league_policy_membership: LeaguePolicyMembership | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})

    @property
    def pool_public_id(self) -> PoolId:
        return self.pool.pool_id

    @property
    def league_policy_membership_public_id(self) -> LeaguePolicyMembershipId | None:
        membership = self.league_policy_membership
        return None if membership is None else membership.league_policy_membership_id


class PolicyPoolEntryPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: UUID
    pool_id: PoolId = PydanticField(validation_alias="pool_public_id")
    league_policy_membership_id: LeaguePolicyMembershipId | None = PydanticField(
        default=None,
        validation_alias="league_policy_membership_public_id",
    )
    policy_version: PolicyVersionPublic
    player: PlayerPublic | None
    seed_order: int
    metadata: dict[str, Any] | None = PydanticField(default=None, validation_alias="metadata_")
    created_at: datetime


class EpisodeRequest(SQLModel, table=True):
    __tablename__ = "episode_requests"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_episode_requests_pool_id", "pool_id"),
        Index("idx_episode_requests_mod_id", "mod_id"),
        Index("idx_episode_requests_env_config_id", "env_config_id"),
        Index("idx_episode_requests_requester_user_id", "requester_user_id"),
        Index("idx_episode_requests_job_request_id", "job_request_id"),
        Index("idx_episode_requests_created_at", text("created_at DESC")),
        UniqueConstraint("pool_id", "job_index", name="episode_requests_pool_id_job_index_key"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    episode_request_id: EpisodeRequestId = generated_prefixed_id_field(EpisodeRequestId)
    pool_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("policy_pools.id", ondelete="CASCADE"), nullable=True),
    )
    mod_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("mods.id", ondelete="CASCADE"), nullable=True),
    )
    env_config_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("mettagrid_env_configs.id", ondelete="RESTRICT"), nullable=True),
    )
    coworld_id: str | None = Field(default=None, sa_column=Column(String, nullable=True))
    game_config: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB, nullable=True))
    requester_user_id: str
    job_index: int | None = Field(default=None, sa_column=Column(Integer, nullable=True))
    assignments: list[int] = Field(sa_column=Column(ARRAY(INTEGER), nullable=False))
    seed: int | None = None
    max_steps: int | None = None
    episode_tags: dict[str, str] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    job_request_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("job_requests.id", ondelete="SET NULL"), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    mod: Mod | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    env_config: MettagridEnvConfig | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class EpisodeRequestPolicy(SQLModel, table=True):
    __tablename__ = "episode_request_policies"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_episode_request_policies_policy_version_id", "policy_version_id"),
        Index("idx_episode_request_policies_request_position", "episode_request_id", "position"),
    )

    episode_request_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("episode_requests.id", ondelete="CASCADE"), primary_key=True)
    )
    position: int = Field(primary_key=True)
    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )


class RoundResult(SQLModel, table=True):
    __tablename__ = "round_results"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_round_results_round_id_rank", "round_id", "rank"),
        Index("idx_round_results_policy_version_id", "policy_version_id"),
        UniqueConstraint("round_id", "policy_version_id", name="round_results_round_id_policy_version_id_key"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    round_result_id: RoundResultId = generated_prefixed_id_field(RoundResultId)
    round_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("rounds.id", ondelete="CASCADE"), nullable=False))
    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    rank: int
    score: float = Field(sa_column=Column(Float, nullable=False))
    result_metadata: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    policy_version: PolicyVersion = Relationship(sa_relationship_kwargs={"lazy": "raise"})

    @property
    def player(self) -> Player | None:
        return self.policy_version.player


class RoundResultPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: RoundResultId = PydanticField(validation_alias="round_result_id")
    rank: int
    score: float
    result_metadata: dict[str, Any] | None = None
    policy_version: PolicyVersionPublic
    player: PlayerPublic | None
    created_at: datetime


class RoundCompletedRankingShift(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    previous_rank: int | None = None
    current_rank: int
    rank_delta: int | None = None
    avg_score: float
    rounds_played: int


class RoundCompletedEventPayload(BaseModel):
    league_id: LeagueId
    league_name: str
    division_id: DivisionId
    division_name: str
    round_id: RoundId
    round_number: int
    result_count: int
    ranking_shifts: list[RoundCompletedRankingShift]


class LeaguePolicyMembershipPlacedEventPayload(BaseModel):
    league_id: LeagueId
    league_name: str
    division_id: DivisionId
    division_name: str
    league_policy_membership_id: LeaguePolicyMembershipId
    submission_id: SubmissionId | None = None
    policy_version_id: UUID
    policy_label: str
    player_id: PlayerId
    player_name: str


class PolicyErrorEventPayload(BaseModel):
    policy_version_id: UUID
    policy_label: str
    player_id: PlayerId | None = None
    player_name: str | None = None
    message: str
    error_code: str | None = None


class CompetitionEvent(SQLModel, table=True):
    __tablename__ = "competition_events"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_competition_events_audience_created_at", "audience", "created_at"),
        Index("idx_competition_events_user_created_at", "user_id", "created_at"),
        Index("idx_competition_events_player_created_at", "player_id", "created_at"),
        Index("idx_competition_events_league_created_at", "league_id", "created_at"),
        Index("idx_competition_events_division_created_at", "division_id", "created_at"),
        Index("idx_competition_events_policy_version_id", "policy_version_id"),
        Index("idx_competition_events_round_id", "round_id"),
        Index("idx_competition_events_type_created_at", "event_type", "created_at"),
        UniqueConstraint("round_id", "event_type", name="competition_events_round_id_event_type_key"),
        UniqueConstraint(
            "league_policy_membership_id",
            "event_type",
            name="competition_events_membership_id_event_type_key",
        ),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    competition_event_id: CompetitionEventId = generated_prefixed_id_field(CompetitionEventId)
    event_type: str = Field(nullable=False)
    audience: CompetitionEventAudience = Field(
        nullable=False,
        sa_type=SQLEnum(CompetitionEventAudience, name="competition_event_audience"),
    )
    user_id: str | None = None
    player_id: PlayerId | None = Field(
        default=None,
        sa_column=Column(
            PrefixedIdType(PlayerId),
            ForeignKey("players.player_id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    policy_version_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="SET NULL"), nullable=True),
    )
    league_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("leagues.id", ondelete="SET NULL"), nullable=True),
    )
    division_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("divisions.id", ondelete="SET NULL"), nullable=True),
    )
    round_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("rounds.id", ondelete="SET NULL"), nullable=True),
    )
    league_policy_membership_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("league_policy_memberships.id", ondelete="SET NULL"), nullable=True),
    )
    submission_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("league_submissions.id", ondelete="SET NULL"), nullable=True),
    )
    headline: str
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    player: Player | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    policy_version: PolicyVersion | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    league: League | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    division: Division | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    round: Round | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    league_policy_membership: LeaguePolicyMembership | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})
    submission: LeagueSubmission | None = Relationship(sa_relationship_kwargs={"lazy": "raise"})

    @property
    def round_public_id(self) -> RoundId | None:
        return None if self.round is None else self.round.round_id

    @property
    def league_policy_membership_public_id(self) -> LeaguePolicyMembershipId | None:
        membership = self.league_policy_membership
        return None if membership is None else membership.league_policy_membership_id

    @property
    def submission_public_id(self) -> SubmissionId | None:
        submission = self.submission
        return None if submission is None else submission.submission_id


class CompetitionEventPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: CompetitionEventId = PydanticField(validation_alias="competition_event_id")
    event_type: str
    audience: CompetitionEventAudience
    user_id: str | None = None
    player: PlayerPublic | None = None
    policy_version: PolicyVersionPublic | None = None
    league: LeaguePublic | None = None
    division: DivisionPublic | None = None
    round_id: RoundId | None = PydanticField(default=None, validation_alias="round_public_id")
    league_policy_membership_id: LeaguePolicyMembershipId | None = PydanticField(
        default=None,
        validation_alias="league_policy_membership_public_id",
    )
    submission_id: SubmissionId | None = PydanticField(default=None, validation_alias="submission_public_id")
    headline: str
    summary: str
    payload: RoundCompletedEventPayload | LeaguePolicyMembershipPlacedEventPayload | PolicyErrorEventPayload
    created_at: datetime


# ---------------------------------------------------------------------------
# Composite Public models (detail views that bundle related collections).
# ---------------------------------------------------------------------------


class PoolDetailPublic(PolicyPoolPublic):
    entries: list[PolicyPoolEntryPublic]


class RoundDetailPublic(RoundPublic):
    pools: list[PolicyPoolPublic]
    results: list[RoundResultPublic]


class LeaderboardRecentRoundPublic(BaseModel):
    id: RoundId
    round_number: int
    status: RoundStatus
    rank: int | None
    score: float | None = None
    started_at: datetime | None
    completed_at: datetime | None


class LeaderboardEntryPublic(BaseModel):
    player_id: PlayerId
    player_name: str | None = None
    avg_score: float
    rounds_played: int
    # recent_rounds is populated when the leaderboard is fetched with
    # include_recent_rounds > 0; otherwise None.
    recent_rounds: list[LeaderboardRecentRoundPublic] | None = None


class DivisionLadderEntryPublic(BaseModel):
    id: DivisionId
    name: str
    level: int
    member_count: int


# ---------------------------------------------------------------------------
# Posts — frozen daily leaderboard snapshots for The Moment feed
# ---------------------------------------------------------------------------


class PostId(PrefixedId):
    prefix = "post_"
    domain_name = "post_id"
    column_name = "post_id"


class Post(SQLModel, table=True):
    __tablename__ = "posts"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_posts_division_created", "division_id", "created_at"),
        Index("idx_posts_created_at", "created_at"),
    )

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    post_id: PostId = generated_prefixed_id_field(PostId)
    division_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False))
    entries: list[dict] = Field(default_factory=list, sa_column=Column(JSONB, nullable=False))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )

    division: Division = Relationship(sa_relationship_kwargs={"lazy": "raise"})


class PostEntryPublic(BaseModel):
    rank: int
    player_id: PlayerId | None = None
    player_name: str | None = None
    player_avatar_url: str | None = None
    policy_label: str | None = None
    score: float
    rank_change: int | None = None
    recent_round_id: str | None = None


class PostPublic(BaseModel):
    model_config = {"from_attributes": True, "populate_by_name": True}
    id: PostId = PydanticField(validation_alias="post_id")
    division_id: DivisionId
    division_name: str
    league_id: LeagueId
    league_name: str
    league_created_at: datetime
    created_at: datetime
    entries: list[PostEntryPublic]
