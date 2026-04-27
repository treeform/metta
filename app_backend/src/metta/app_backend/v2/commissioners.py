from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.tournament import MettagridEnvConfig
from metta.app_backend.v2.episode_requests import ValidatedEnvConfig, validate_assignments
from metta.app_backend.v2.models import (
    POSTGRES_INT32_MAX,
    POSTGRES_INT32_MIN,
    Division,
    League,
    LeaguePolicyMembership,
    ModId,
    PolicyPool,
    PolicyPoolEntry,
    Round,
    RoundResult,
)

# ---------------------------------------------------------------------------
# Pydantic models for pool/episode orchestration (unchanged)
# ---------------------------------------------------------------------------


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
    seed: int = Field(ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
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


class DivisionChange(BaseModel):
    membership_id: UUID
    from_division_id: UUID
    to_division_id: UUID
    reason: str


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
    seed: int = Field(default=0, ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None
    stages: list[V2StageConfig] | None = None
    entrant_policy_version_ids: list[UUID] | None = None


class PoolConfig(BaseModel):
    mod_id: ModId
    env_config_id: UUID
    seed: int = Field(default=0, ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
    num_episodes: int = Field(default=1, gt=0)
    top_k: int | None = Field(default=None, gt=0)
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None


DEFAULT_STAGES = [V2StageConfig(label="Round", num_episodes=1)]


# ---------------------------------------------------------------------------
# Snapshot models — lightweight copies of ORM objects for commissioner methods.
# These avoid passing live ORM objects that expire after session commit.
# ---------------------------------------------------------------------------


class LeagueSnapshot(BaseModel):
    id: UUID
    commissioner_key: str
    commissioner_config: dict[str, Any] | None

    @staticmethod
    def from_orm(league: League) -> LeagueSnapshot:
        return LeagueSnapshot(
            id=league.id,
            commissioner_key=league.commissioner_key,
            commissioner_config=league.commissioner_config,
        )


class DivisionSnapshot(BaseModel):
    id: UUID
    name: str
    level: int
    league_id: UUID

    @staticmethod
    def from_orm(division: Division) -> DivisionSnapshot:
        return DivisionSnapshot(
            id=division.id,
            name=division.name,
            level=division.level,
            league_id=division.league_id,
        )


class MembershipSnapshot(BaseModel):
    id: UUID
    league_id: UUID
    division_id: UUID
    policy_version_id: UUID
    player_id: PlayerId | None
    is_champion: bool

    @staticmethod
    def from_orm(m: LeaguePolicyMembership) -> MembershipSnapshot:
        return MembershipSnapshot(
            id=m.id,
            league_id=m.league_id,
            division_id=m.division_id,
            policy_version_id=m.policy_version_id,
            player_id=m.player_id,
            is_champion=m.is_champion,
        )


class RoundSnapshot(BaseModel):
    id: UUID
    division_id: UUID
    round_number: int
    status: str
    round_config: dict[str, Any]

    @staticmethod
    def from_orm(r: Round) -> RoundSnapshot:
        return RoundSnapshot(
            id=r.id,
            division_id=r.division_id,
            round_number=r.round_number,
            status=r.status,
            round_config=r.round_config,
        )


class RoundResultSnapshot(BaseModel):
    round_id: UUID
    policy_version_id: UUID
    rank: int
    score: float

    @staticmethod
    def from_orm(r: RoundResult) -> RoundResultSnapshot:
        return RoundResultSnapshot(
            round_id=r.round_id,
            policy_version_id=r.policy_version_id,
            rank=r.rank,
            score=r.score,
        )


# ---------------------------------------------------------------------------
# Scheduling context and result models
# ---------------------------------------------------------------------------


class RoundSpec(BaseModel):
    """A round the commissioner wants the pipeline to create."""

    division_id: UUID
    round_config: V2RoundConfig
    execution_backend: str = "mock"
    notes: str | None = None


class ScheduleContext(BaseModel):
    league: LeagueSnapshot
    divisions: list[DivisionSnapshot]
    active_memberships: list[MembershipSnapshot]
    recent_rounds: list[RoundSnapshot]


class OnRoundCompletedContext(BaseModel):
    league: LeagueSnapshot
    division: DivisionSnapshot
    all_divisions: list[DivisionSnapshot]
    round_config: V2RoundConfig
    round_results: list[RoundResultSnapshot]
    division_memberships: list[MembershipSnapshot]
    recent_results: list[RoundResultSnapshot]
    commissioner_config: dict[str, Any] | None


class OnRoundCompletedResult(BaseModel):
    graduation_changes: list[DivisionChange] = Field(default_factory=list)
    follow_up_rounds: list[RoundSpec] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers (unchanged)
# ---------------------------------------------------------------------------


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


def _avg_scores_by_policy(results: list[RoundResultSnapshot]) -> dict[UUID, float]:
    scores: dict[UUID, list[float]] = defaultdict(list)
    for r in results:
        scores[r.policy_version_id].append(r.score)
    return {pvid: sum(s) / len(s) for pvid, s in scores.items()}


def _count_streak(
    policy_version_id: UUID,
    round_ids_ordered: list[UUID],
    results_by_round: dict[UUID, list[RoundResultSnapshot]],
    *,
    check: Any,
) -> int:
    """Count consecutive rounds (most recent first) where ``check(rank, num_entrants)`` is True."""
    streak = 0
    for rid in round_ids_ordered:
        round_results = results_by_round[rid]
        result = next((r for r in round_results if r.policy_version_id == policy_version_id), None)
        if result is None:
            break
        num_entrants = len(round_results)
        if check(result.rank, num_entrants):
            streak += 1
        else:
            break
    return streak


# ---------------------------------------------------------------------------
# Commissioner ABC
# ---------------------------------------------------------------------------


class Commissioner(ABC):
    """Base class for all commissioners.

    Subclass and register via ``register_commissioner(key, cls)`` to implement
    custom scheduling and graduation strategies.

    ``on_round_completed`` is abstract — every commissioner must decide what
    happens after a round finishes (graduation changes, follow-up rounds).

    ``schedule_rounds`` is concrete (default: no-op) — override to proactively
    create rounds on a cadence.

    The round-orchestration methods (``plan_pools`` through ``finalize_round``)
    have concrete defaults that implement multi-stage arena/elimination rounds.
    Override them only if you need a fundamentally different round structure.
    """

    def schedule_rounds(self, ctx: ScheduleContext) -> list[RoundSpec]:
        return []

    @abstractmethod
    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult: ...

    def plan_pools(
        self,
        *,
        round_row: Round,
        league: League,
        division: Division,
        league_memberships: list[LeaguePolicyMembership],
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
        league_memberships: list[LeaguePolicyMembership],
        division: Division,
        round_config: V2RoundConfig | None = None,
    ) -> list[PoolEntryPlan]:
        if prev_pool_entries is None:
            if round_config and round_config.entrant_policy_version_ids:
                entrant_order = {pvid: i for i, pvid in enumerate(round_config.entrant_policy_version_ids)}
                source_memberships = sorted(
                    [
                        m
                        for m in league_memberships
                        if m.division_id == division.id and m.policy_version_id in entrant_order
                    ],
                    key=lambda m: entrant_order[m.policy_version_id],
                )
            else:
                source_memberships = [m for m in league_memberships if m.division_id == division.id and m.is_champion]

            source_entries = [
                (membership.policy_version_id, membership.player_id, membership.id) for membership in source_memberships
            ]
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


# ---------------------------------------------------------------------------
# Mixins: composable building blocks for scheduling and graduation strategies.
# ---------------------------------------------------------------------------


class LinearDivisionMixin:
    """Helpers for leagues whose divisions form a linear chain by level."""

    def _sorted_divisions(self, divisions: list[DivisionSnapshot]) -> list[DivisionSnapshot]:
        return sorted(divisions, key=lambda d: d.level)

    def _lowest_division(self, divisions: list[DivisionSnapshot]) -> DivisionSnapshot:
        return min(divisions, key=lambda d: d.level)

    def _highest_division(self, divisions: list[DivisionSnapshot]) -> DivisionSnapshot:
        return max(divisions, key=lambda d: d.level)

    def _adjacent_division(
        self, division: DivisionSnapshot, all_divisions: list[DivisionSnapshot], *, direction: int
    ) -> DivisionSnapshot | None:
        ordered = self._sorted_divisions(all_divisions)
        idx = next((i for i, d in enumerate(ordered) if d.id == division.id), None)
        if idx is None:
            return None
        target = idx + direction
        if target < 0 or target >= len(ordered):
            return None
        return ordered[target]


# --- on_round_completed mixins ---


class NoOpRoundCompletedMixin:
    """No graduation, no follow-up rounds."""

    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult:
        return OnRoundCompletedResult()


class PercentileGraduationMixin(LinearDivisionMixin):
    """Promote the top N% of a division, relegate the bottom N%.

    Reads from ``commissioner_config``::

        {
            "promote_top_pct": 10,   # top 10% promote (default: 0, disabled)
            "relegate_bottom_pct": 10 # bottom 10% relegate (default: 0, disabled)
        }
    """

    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult:
        config = ctx.commissioner_config or {}
        promote_pct = config.get("promote_top_pct", 0)
        relegate_pct = config.get("relegate_bottom_pct", 0)
        if not ctx.division_memberships or not ctx.recent_results or (promote_pct <= 0 and relegate_pct <= 0):
            return OnRoundCompletedResult()

        avg_scores = _avg_scores_by_policy(ctx.recent_results)
        ranked = sorted(
            [m for m in ctx.division_memberships if m.policy_version_id in avg_scores],
            key=lambda m: -avg_scores[m.policy_version_id],
        )
        if not ranked:
            return OnRoundCompletedResult()

        changes: list[DivisionChange] = []
        n = len(ranked)

        if promote_pct > 0:
            promote_div = self._adjacent_division(ctx.division, ctx.all_divisions, direction=1)
            if promote_div is not None:
                k = max(1, int(n * promote_pct / 100))
                for m in ranked[:k]:
                    changes.append(
                        DivisionChange(
                            membership_id=m.id,
                            from_division_id=ctx.division.id,
                            to_division_id=promote_div.id,
                            reason=f"promoted: top {promote_pct}% (score {avg_scores[m.policy_version_id]:.2f})",
                        )
                    )

        if relegate_pct > 0:
            relegate_div = self._adjacent_division(ctx.division, ctx.all_divisions, direction=-1)
            if relegate_div is not None:
                k = max(1, int(n * relegate_pct / 100))
                for m in ranked[-k:]:
                    if m.id not in {c.membership_id for c in changes}:
                        changes.append(
                            DivisionChange(
                                membership_id=m.id,
                                from_division_id=ctx.division.id,
                                to_division_id=relegate_div.id,
                                reason=f"relegated: bottom {relegate_pct}%"
                                f" (score {avg_scores[m.policy_version_id]:.2f})",
                            )
                        )

        return OnRoundCompletedResult(graduation_changes=changes)


class WinStreakGraduationMixin(LinearDivisionMixin):
    """Promote after N consecutive top-K finishes; relegate after N bottom-K.

    Reads from ``commissioner_config``::

        {
            "promote_streak": 3,
            "promote_top_k": 1,
            "relegate_streak": 3,
            "relegate_bottom_k": 1
        }
    """

    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult:
        config = ctx.commissioner_config or {}
        promote_streak = config.get("promote_streak", 0)
        promote_top_k = config.get("promote_top_k", 1)
        relegate_streak = config.get("relegate_streak", 0)
        relegate_bottom_k = config.get("relegate_bottom_k", 1)

        if not ctx.division_memberships or not ctx.recent_results:
            return OnRoundCompletedResult()
        if promote_streak <= 0 and relegate_streak <= 0:
            return OnRoundCompletedResult()

        results_by_round: dict[UUID, list[RoundResultSnapshot]] = defaultdict(list)
        for r in ctx.recent_results:
            results_by_round[r.round_id].append(r)

        round_ids_ordered = list(dict.fromkeys(r.round_id for r in ctx.recent_results))

        changes: list[DivisionChange] = []
        moved: set[UUID] = set()

        if promote_streak > 0:
            promote_div = self._adjacent_division(ctx.division, ctx.all_divisions, direction=1)
            if promote_div is not None:
                for m in ctx.division_memberships:
                    streak = _count_streak(
                        m.policy_version_id,
                        round_ids_ordered,
                        results_by_round,
                        check=lambda rank, _n: rank <= promote_top_k,
                    )
                    if streak >= promote_streak:
                        changes.append(
                            DivisionChange(
                                membership_id=m.id,
                                from_division_id=ctx.division.id,
                                to_division_id=promote_div.id,
                                reason=f"promoted: {streak} consecutive top-{promote_top_k} finishes",
                            )
                        )
                        moved.add(m.id)

        if relegate_streak > 0:
            relegate_div = self._adjacent_division(ctx.division, ctx.all_divisions, direction=-1)
            if relegate_div is not None:
                for m in ctx.division_memberships:
                    if m.id in moved:
                        continue
                    streak = _count_streak(
                        m.policy_version_id,
                        round_ids_ordered,
                        results_by_round,
                        check=lambda rank, n: rank > n - relegate_bottom_k,
                    )
                    if streak >= relegate_streak:
                        changes.append(
                            DivisionChange(
                                membership_id=m.id,
                                from_division_id=ctx.division.id,
                                to_division_id=relegate_div.id,
                                reason=f"relegated: {streak} consecutive bottom-{relegate_bottom_k} finishes",
                            )
                        )

        return OnRoundCompletedResult(graduation_changes=changes)


# --- Scheduling mixins ---


class RandomSchedulingMixin:
    """Creates one round per division from active members on a cadence.

    Reads from ``commissioner_config``::

        {
            "schedule_interval_rounds": 1,  # create a new round every N completed rounds
        }

    Requires that all divisions share the same mod. Reads the mod_id and
    env_config_id from the league's first division's most recent round config,
    or from ``commissioner_config["default_mod_id"]`` /
    ``commissioner_config["default_env_config_id"]``.
    """

    def schedule_rounds(self, ctx: ScheduleContext) -> list[RoundSpec]:
        config = ctx.league.commissioner_config or {}
        interval = config.get("schedule_interval_rounds", 1)

        default_mod_id = config.get("default_mod_id")
        default_env_config_id = config.get("default_env_config_id")
        default_seed = config.get("default_seed", 0)
        default_execution_backend = config.get("default_execution_backend", "mock")

        if not default_mod_id or not default_env_config_id:
            return []

        specs: list[RoundSpec] = []
        for division in ctx.divisions:
            division_rounds = [r for r in ctx.recent_rounds if r.division_id == division.id]
            completed = [r for r in division_rounds if r.status == "completed"]
            pending_or_running = [r for r in division_rounds if r.status in ("pending", "claimed", "running")]

            if pending_or_running:
                continue

            if len(completed) > 0 and len(completed) % interval != 0:
                continue

            division_members = [m for m in ctx.active_memberships if m.division_id == division.id]
            if len(division_members) < 2:
                continue

            specs.append(
                RoundSpec(
                    division_id=division.id,
                    round_config=V2RoundConfig(
                        mod_id=default_mod_id,
                        env_config_id=(
                            UUID(default_env_config_id)
                            if isinstance(default_env_config_id, str)
                            else default_env_config_id
                        ),
                        seed=default_seed,
                    ),
                    execution_backend=default_execution_backend,
                    notes="auto-scheduled by RandomSchedulingMixin",
                )
            )

        return specs


class TopKWinnerSchedulingMixin(LinearDivisionMixin):
    """Top K from a completed round play a playoff; the winner graduates.

    Reads from ``commissioner_config``::

        {
            "playoff_top_k": 3,  # number of top performers to enter playoff
        }

    When a regular round completes, schedules a follow-up playoff round
    containing only the top K policy versions. When the playoff completes,
    the rank-1 policy gets graduated to the next division.
    """

    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult:
        config = ctx.commissioner_config or {}
        playoff_top_k = config.get("playoff_top_k", 3)

        if not ctx.round_results:
            return OnRoundCompletedResult()

        sorted_results = sorted(ctx.round_results, key=lambda r: r.rank)
        is_playoff = ctx.round_config.entrant_policy_version_ids is not None

        if is_playoff:
            promote_div = self._adjacent_division(ctx.division, ctx.all_divisions, direction=1)
            if promote_div is None:
                return OnRoundCompletedResult()
            winner = sorted_results[0]
            winner_membership = next(
                (m for m in ctx.division_memberships if m.policy_version_id == winner.policy_version_id),
                None,
            )
            if winner_membership is None:
                return OnRoundCompletedResult()
            return OnRoundCompletedResult(
                graduation_changes=[
                    DivisionChange(
                        membership_id=winner_membership.id,
                        from_division_id=ctx.division.id,
                        to_division_id=promote_div.id,
                        reason=f"playoff winner (rank 1, score {winner.score:.2f})",
                    )
                ]
            )

        top_k_pvids = [r.policy_version_id for r in sorted_results[:playoff_top_k]]
        if len(top_k_pvids) < 2:
            return OnRoundCompletedResult()

        default_mod_id = config.get("default_mod_id")
        default_env_config_id = config.get("default_env_config_id")
        default_execution_backend = config.get("default_execution_backend", "mock")

        if not default_mod_id or not default_env_config_id:
            return OnRoundCompletedResult()

        return OnRoundCompletedResult(
            follow_up_rounds=[
                RoundSpec(
                    division_id=ctx.division.id,
                    round_config=V2RoundConfig(
                        mod_id=default_mod_id,
                        env_config_id=(
                            UUID(default_env_config_id)
                            if isinstance(default_env_config_id, str)
                            else default_env_config_id
                        ),
                        seed=0,
                        entrant_policy_version_ids=top_k_pvids,
                    ),
                    execution_backend=default_execution_backend,
                    notes=f"playoff: top {playoff_top_k} from previous round",
                )
            ]
        )


# ---------------------------------------------------------------------------
# Pre-composed commissioners
# ---------------------------------------------------------------------------


class AutoCommissioner(NoOpRoundCompletedMixin, Commissioner):
    """Default: no scheduling, no graduation."""

    pass


class ManualCommissioner(NoOpRoundCompletedMixin, Commissioner):
    """No automated behavior — rounds created externally."""

    pass


class RandomPercentileCommissioner(RandomSchedulingMixin, PercentileGraduationMixin, Commissioner):
    """Random matchup scheduling + percentile graduation."""

    pass


class RandomWinStreakCommissioner(RandomSchedulingMixin, WinStreakGraduationMixin, Commissioner):
    """Random matchup scheduling + win streak graduation."""

    pass


class TopKPlayoffCommissioner(RandomSchedulingMixin, TopKWinnerSchedulingMixin, Commissioner):
    """Random matchups, top-K playoff for graduation."""

    pass


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


_COMMISSIONER_REGISTRY: dict[str, type[Commissioner]] = {}


def register_commissioner(key: str, cls: type[Commissioner]) -> None:
    _COMMISSIONER_REGISTRY[key] = cls


def is_registered_commissioner(key: str) -> bool:
    return key in _COMMISSIONER_REGISTRY


def get_commissioner(key: str) -> Commissioner:
    cls = _COMMISSIONER_REGISTRY.get(key)
    if cls is None:
        raise ValueError(f"Unknown commissioner_key: {key}")
    return cls()


register_commissioner("auto", AutoCommissioner)
register_commissioner("manual", ManualCommissioner)
register_commissioner("random_percentile", RandomPercentileCommissioner)
register_commissioner("random_win_streak", RandomWinStreakCommissioner)
register_commissioner("top_k_playoff", TopKPlayoffCommissioner)
