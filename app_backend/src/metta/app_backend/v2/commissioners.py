from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2.episode_requests import ValidatedEnvConfig, validate_assignments
from metta.app_backend.v2.models import (
    Division,
    League,
    LeaguePolicyMembership,
    ModId,
    PolicyPool,
    PolicyPoolEntry,
    Round,
)


class PoolEntryMetadata(BaseModel):
    avg_score: float
    num_episodes: int
    per_episode_scores: list[float]
    eliminated: bool = False

    model_config = {"extra": "allow"}


class PoolPlan(BaseModel):
    label: str
    pool_type: str
    mod_id: ModId
    env_config_id: UUID
    config: dict[str, Any] = Field(default_factory=dict)


class PoolEntryPlan(BaseModel):
    league_policy_membership_id: UUID | None = None
    policy_version_id: UUID
    player_id: PlayerId | None = None
    seed_order: int
    metadata: PoolEntryMetadata | None = None


class EpisodeRequestPlan(BaseModel):
    job_index: int = Field(ge=0)
    seed: int
    assignments: list[int]
    episode_tags: dict[str, str] = Field(default_factory=dict)


class PoolFinalization(BaseModel):
    entry_metadata_updates: dict[UUID, PoolEntryMetadata] = Field(default_factory=dict)


class RoundAggregateResult(BaseModel):
    policy_version_id: UUID
    player_id: PlayerId | None = None
    rank: int = Field(ge=1)
    score: float
    result_metadata: dict[str, object]


class RoundFinalization(BaseModel):
    results: list[RoundAggregateResult]
    round_display: dict[str, Any] | None = None


class RoundPolicyScore(BaseModel):
    policy_version_id: UUID
    player_id: PlayerId | None = None
    score: float


class EpisodeResult(BaseModel):
    episode_request_id: UUID
    scores: list[RoundPolicyScore]


class StoredEpisodeJobPayload(BaseModel):
    assignments: list[int]

    model_config = {"extra": "allow"}


class V2StageConfig(BaseModel):
    label: str = "Round"
    num_episodes: int = Field(default=1, gt=0)
    top_k: int | None = Field(default=None, gt=0)


class V2RoundConfig(BaseModel):
    mod_id: ModId
    env_config_id: UUID
    seed: int = 0
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None
    stages: list[V2StageConfig] | None = None


class PoolConfig(BaseModel):
    mod_id: ModId
    env_config_id: UUID
    seed: int = 0
    num_episodes: int = Field(default=1, gt=0)
    top_k: int | None = Field(default=None, gt=0)
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None


DEFAULT_STAGES = [V2StageConfig(label="Round", num_episodes=1)]


def _build_assignments(*, num_entries: int, num_agents: int) -> list[int]:
    if num_entries <= 0:
        raise ValueError("pool must have at least one entry")
    if num_entries == num_agents:
        return list(range(num_entries))
    assignments = list(range(num_entries)) * (num_agents // num_entries + 1)
    return assignments[:num_agents]


def _score_lists_by_policy(episode_results: list[EpisodeResult]) -> dict[UUID, list[float]]:
    score_lists: dict[UUID, list[float]] = defaultdict(list)
    for result in episode_results:
        for score in result.scores:
            score_lists[score.policy_version_id].append(score.score)
    return score_lists


def _build_entry_metadata_updates(
    entries: list[PolicyPoolEntry],
    episode_results: list[EpisodeResult],
    *,
    top_k: int | None,
) -> dict[UUID, PoolEntryMetadata]:
    score_lists = _score_lists_by_policy(episode_results)
    metadata_by_entry = {
        entry.id: PoolEntryMetadata(
            avg_score=sum(scores) / len(scores) if scores else 0.0,
            num_episodes=len(scores),
            per_episode_scores=scores,
        )
        for entry in entries
        for scores in [score_lists.get(entry.policy_version_id, [])]
    }
    if top_k is None:
        return metadata_by_entry

    ranked_entries = sorted(
        entries,
        key=lambda entry: (
            -metadata_by_entry[entry.id].avg_score,
            entry.seed_order,
            str(entry.policy_version_id),
        ),
    )
    for entry in ranked_entries[top_k:]:
        metadata_by_entry[entry.id] = metadata_by_entry[entry.id].model_copy(update={"eliminated": True})
    return metadata_by_entry


def _metadata_by_entry(entries: list[PolicyPoolEntry]) -> dict[UUID, PoolEntryMetadata]:
    return {entry.id: PoolEntryMetadata.model_validate(entry.metadata_) for entry in entries}


def _build_round_results(entries: list[PolicyPoolEntry]) -> list[RoundAggregateResult]:
    metadata_by_entry = _metadata_by_entry(entries)
    ranked_entries = sorted(
        entries,
        key=lambda entry: (
            -metadata_by_entry[entry.id].avg_score,
            entry.seed_order,
            str(entry.policy_version_id),
        ),
    )
    return [
        RoundAggregateResult(
            policy_version_id=entry.policy_version_id,
            player_id=entry.player_id,
            rank=rank,
            score=metadata_by_entry[entry.id].avg_score,
            result_metadata={"seed_order": entry.seed_order},
        )
        for rank, entry in enumerate(ranked_entries, start=1)
    ]


class Commissioner:
    """Plans and finalizes rounds as a sequence of pools (stages).

    A single-stage round is the degenerate one-stage case. Round-level
    `assignments` apply when a stage does not specify `top_k` (no elimination
    pressure to rebalance). Otherwise pools auto-build assignments to cover
    `num_agents` from surviving entries.
    """

    def plan_pools(
        self,
        *,
        round_row: Round,
        league: League,
        division: Division,
        champions: list[LeaguePolicyMembership],
    ) -> list[PoolPlan]:
        config = V2RoundConfig.model_validate(round_row.round_config)
        stages = config.stages or DEFAULT_STAGES

        return [
            PoolPlan(
                label=stage.label,
                pool_type="elimination" if stage.top_k else "arena",
                mod_id=config.mod_id,
                env_config_id=config.env_config_id,
                config=PoolConfig(
                    mod_id=config.mod_id,
                    env_config_id=config.env_config_id,
                    seed=config.seed,
                    num_episodes=stage.num_episodes,
                    top_k=stage.top_k,
                    assignments=config.assignments if stage.top_k is None else None,
                    mock_scores=config.mock_scores,
                ).model_dump(mode="json"),
            )
            for stage in stages
        ]

    def populate_pool(
        self,
        *,
        pool: PolicyPool,
        prev_pool_entries: list[PolicyPoolEntry] | None,
        champions: list[LeaguePolicyMembership],
    ) -> list[PoolEntryPlan]:
        if prev_pool_entries is None:
            source_entries = [(champion.policy_version_id, champion.player_id, champion.id) for champion in champions]
        else:
            metadata_by_entry = _metadata_by_entry(prev_pool_entries)
            ranked_entries = sorted(
                prev_pool_entries,
                key=lambda entry: (
                    -metadata_by_entry[entry.id].avg_score,
                    entry.seed_order,
                    str(entry.policy_version_id),
                ),
            )
            advancing_entries = [entry for entry in ranked_entries if not metadata_by_entry[entry.id].eliminated]
            source_entries = [
                (entry.policy_version_id, entry.player_id, entry.league_policy_membership_id)
                for entry in advancing_entries
            ]

        return [
            PoolEntryPlan(
                league_policy_membership_id=membership_id,
                policy_version_id=pvid,
                player_id=player_id,
                seed_order=i,
            )
            for i, (pvid, player_id, membership_id) in enumerate(source_entries)
        ]

    def plan_episode_requests(
        self,
        *,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        env_config: MettagridEnvConfig,
    ) -> list[EpisodeRequestPlan]:
        config = PoolConfig.model_validate(pool.config)
        validated_env = ValidatedEnvConfig.model_validate(env_config.config)

        if config.assignments is not None:
            assignments = validate_assignments(
                policy_version_ids=[e.policy_version_id for e in entries],
                assignments=config.assignments,
                num_agents=validated_env.game.num_agents,
            )
        else:
            assignments = _build_assignments(num_entries=len(entries), num_agents=validated_env.game.num_agents)

        return [
            EpisodeRequestPlan(
                job_index=job_index,
                seed=config.seed + (pool.pool_index or 0) * 1000 + job_index,
                assignments=assignments,
                episode_tags={"pool_id": str(pool.id)},
            )
            for job_index in range(config.num_episodes)
        ]

    def finalize_pool(
        self,
        *,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        episode_results: list[EpisodeResult],
    ) -> PoolFinalization:
        if not episode_results:
            return PoolFinalization()
        config = PoolConfig.model_validate(pool.config)
        return PoolFinalization(
            entry_metadata_updates=_build_entry_metadata_updates(entries, episode_results, top_k=config.top_k)
        )

    def finalize_round(
        self,
        *,
        round_row: Round,
        pools: list[PolicyPool],
        all_pool_entries: dict[UUID, list[PolicyPoolEntry]],
    ) -> RoundFinalization:
        last_pool = pools[-1]
        entries = all_pool_entries[last_pool.id]

        phases = []
        for pool in pools:
            pool_entries = all_pool_entries.get(pool.id, [])
            config = PoolConfig.model_validate(pool.config)
            summary = f"{len(pool_entries)} entrants"
            if config.top_k:
                summary += f" → top {config.top_k} advance"
            phases.append(
                {
                    "label": pool.label,
                    "summary": summary,
                    "pool_id": str(pool.id),
                    "display": "leaderboard",
                }
            )

        return RoundFinalization(results=_build_round_results(entries), round_display={"phases": phases})


COMMISSIONER = Commissioner()
