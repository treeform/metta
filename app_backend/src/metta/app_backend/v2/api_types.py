from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from metta.app_backend.models.players import Player, PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2.commissioners import V2StageConfig
from metta.app_backend.v2.episode_requests import CoworldEpisodeEnvConfig, EpisodeRequestRuntime, EpisodeRequestScore
from metta.app_backend.v2.models import (
    POSTGRES_INT32_MAX,
    POSTGRES_INT32_MIN,
    DivisionId,
    EpisodeRequest,
    EpisodeRequestId,
    EpisodeRequestStatus,
    GameId,
    LeagueId,
    Mod,
    ModId,
    PolicyPool,
    PoolId,
    RoundExecutionBackend,
)


class _WriteRequestModel(BaseModel):
    model_config = {"extra": "forbid"}


# ---------------------------------------------------------------------------
# Create / Update requests
# ---------------------------------------------------------------------------


class V2CreateGameRequest(_WriteRequestModel):
    name: str = Field(min_length=1)
    slug: str | None = None
    description: str | None = None
    notes: str | None = None


class V2CreateModRequest(_WriteRequestModel):
    game_id: GameId
    name: str = Field(min_length=1)
    slug: str | None = None
    description: str | None = None
    notes: str | None = None


class V2CreateModEnvConfigRequest(_WriteRequestModel):
    mod_id: ModId
    env_config_id: UUID


class V2CreateLeagueRequest(_WriteRequestModel):
    game_id: GameId
    mod_id: ModId | None = None
    coworld_name: str | None = Field(default=None, min_length=1)
    name: str = Field(min_length=1)
    slug: str | None = None
    description: str | None = None
    commissioner_key: str = Field(default="auto", min_length=1)
    commissioner_config: dict[str, Any] | None = None
    rules: dict[str, Any] | None = None
    public: bool = False
    hidden: bool = False
    notes: str | None = None

    @model_validator(mode="after")
    def validate_league_target(self) -> "V2CreateLeagueRequest":
        if (self.mod_id is None) == (self.coworld_name is None):
            raise ValueError("exactly one of mod_id or coworld_name is required")
        return self


class V2LeagueVisibilitySettings(BaseModel):
    public: bool
    hidden: bool


class V2UpdateLeagueVisibilityRequest(V2LeagueVisibilitySettings, _WriteRequestModel):
    pass


class V2CreateDivisionRequest(_WriteRequestModel):
    league_id: LeagueId
    name: str = Field(min_length=1)
    level: int
    description: str | None = None
    notes: str | None = None


class V2CreateLeagueSubmissionRequest(_WriteRequestModel):
    league_id: LeagueId
    policy_version_id: UUID
    player_id: PlayerId | None = None
    preferences: dict[str, Any] | None = None
    notes: str | None = None


class V2CreateLeaguePolicyMembershipRequest(_WriteRequestModel):
    league_id: LeagueId
    division_id: DivisionId
    policy_version_id: UUID
    is_champion: bool = True
    notes: str | None = None


class V2UpdateLeaguePolicyMembershipRequest(_WriteRequestModel):
    is_champion: bool


class V2CreateRoundConfig(_WriteRequestModel):
    mod_id: ModId | None = None
    seed: int = Field(default=0, ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None
    stages: list[V2StageConfig] | None = None
    entrant_policy_version_ids: list[UUID] | None = None


class V2CreateRoundRequest(_WriteRequestModel):
    division_id: DivisionId
    execution_backend: RoundExecutionBackend | None = None
    round_config: V2CreateRoundConfig = Field(default_factory=V2CreateRoundConfig)


# ---------------------------------------------------------------------------
# Read wrappers that don't fit the XxxPublic/from_attributes pattern:
#   - V2EnvConfigRow / V2EnvConfigDetail: thin wrappers over an external model.
#   - V2EpisodeRequestRow: mixes EpisodeRequest fields with EpisodeRequestRuntime
#     (computed from a separate JobRequest query, not a SQLAlchemy relationship).
#   - V2PolicyVersionRow: thin wrapper over PolicyVersion + Policy + Player.
# Everything else lives in v2/models.py alongside its table class.
# ---------------------------------------------------------------------------


class V2EnvConfigRow(BaseModel):
    id: UUID
    name: str | None = None
    compat_version: str | None = None
    num_agents: int | None = None
    created_at: datetime

    @classmethod
    def from_model(cls, env_config: MettagridEnvConfig) -> "V2EnvConfigRow":
        return cls(
            id=env_config.id,
            name=env_config.name,
            compat_version=env_config.compat_version,
            num_agents=env_config.num_agents,
            created_at=env_config.created_at,
        )


class V2EnvConfigDetail(V2EnvConfigRow):
    config: dict[str, Any]
    config_hash: str
    git_commit: str | None = None

    @classmethod
    def from_model(cls, env_config: MettagridEnvConfig) -> "V2EnvConfigDetail":
        return cls(
            id=env_config.id,
            name=env_config.name,
            compat_version=env_config.compat_version,
            num_agents=env_config.num_agents,
            created_at=env_config.created_at,
            config=env_config.config,
            config_hash=env_config.config_hash,
            git_commit=env_config.git_commit,
        )


class V2EpisodeRequestParticipant(BaseModel):
    position: int
    policy_version_id: UUID
    policy_id: UUID
    policy_name: str
    version: int
    player_id: PlayerId | None = None
    player_name: str | None = None

    @classmethod
    def from_models(
        cls,
        position: int,
        policy_version: PolicyVersion,
        policy: Policy,
        player: Player | None,
    ) -> "V2EpisodeRequestParticipant":
        return cls(
            position=position,
            policy_version_id=policy_version.id,
            policy_id=policy.id,
            policy_name=policy.name,
            version=policy_version.version,
            player_id=policy_version.player_id,
            player_name=None if player is None else player.name,
        )


class V2EpisodeRequestRow(BaseModel):
    id: EpisodeRequestId
    requester_user_id: str
    pool_id: PoolId | None = None
    mod_id: ModId | None = None
    mod_name: str | None = None
    env_config_id: UUID
    env_config_name: str | None = None
    coworld_id: str | None = None
    seed: int | None = None
    assignments: list[int]
    max_steps: int | None = None
    status: EpisodeRequestStatus
    policy_version_ids: list[UUID]
    participants: list[V2EpisodeRequestParticipant]
    job_id: UUID | None = None
    episode_id: UUID | None = None
    scores: list[EpisodeRequestScore]
    created_at: datetime

    @classmethod
    def from_models(
        cls,
        ep_request: EpisodeRequest,
        mod: Mod | None,
        env_config: MettagridEnvConfig,
        pool: PolicyPool | None,
        runtime: EpisodeRequestRuntime | None,
        participants: list[V2EpisodeRequestParticipant],
    ) -> "V2EpisodeRequestRow":
        return cls(
            id=ep_request.episode_request_id,
            requester_user_id=ep_request.requester_user_id,
            pool_id=None if pool is None else pool.pool_id,
            mod_id=None if mod is None else mod.mod_id,
            mod_name=None if mod is None else mod.name,
            env_config_id=env_config.id,
            env_config_name=env_config.name,
            coworld_id=(
                CoworldEpisodeEnvConfig.model_validate(env_config.config).coworld_id
                if env_config.game_engine == "coworld"
                else None
            ),
            seed=ep_request.seed,
            assignments=ep_request.assignments,
            max_steps=ep_request.max_steps,
            status=EpisodeRequestStatus.pending if runtime is None else runtime.status,
            policy_version_ids=[participant.policy_version_id for participant in participants],
            participants=participants,
            job_id=None if runtime is None else runtime.job_id,
            episode_id=None if runtime is None else runtime.episode_id,
            scores=[] if runtime is None else runtime.scores,
            created_at=ep_request.created_at,
        )


class V2PolicyVersionRow(BaseModel):
    policy_version_id: UUID
    policy_id: UUID
    policy_name: str
    version: int
    player_id: PlayerId | None = None
    player_name: str | None = None
    created_at: datetime

    @classmethod
    def from_models(cls, policy_version: PolicyVersion, policy: Policy, player: Player | None) -> "V2PolicyVersionRow":
        return cls(
            policy_version_id=policy_version.id,
            policy_id=policy.id,
            policy_name=policy.name,
            version=policy_version.version,
            player_id=policy_version.player_id,
            player_name=None if player is None else player.name,
            created_at=policy_version.created_at,
        )
