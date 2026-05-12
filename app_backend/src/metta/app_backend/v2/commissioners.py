from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import UTC, datetime
from math import ceil
from typing import Any
from uuid import UUID

from coworld.commissioner.protocol import (
    DivisionRanking as CommissionerDivisionRanking,
)
from coworld.commissioner.protocol import (
    EpisodeRequest as CommissionerEpisodeRequest,
)
from coworld.commissioner.protocol import (
    RankingEntry as CommissionerRankingEntry,
)
from coworld.commissioner.protocol import (
    RoundComplete as CommissionerRoundComplete,
)
from coworld.commissioner.protocol import (
    ScheduleEpisodes as CommissionerScheduleEpisodes,
)
from pydantic import BaseModel, Field, model_validator

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false, reportCallIssue=false
from metta.app_backend.config import settings
from metta.app_backend.models.players import PlayerId
from metta.app_backend.tournament.referees.role_win_rate import (
    ROLE_WIN_PERCENT_SCALE,
)
from metta.app_backend.v2.leaderboards import DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW
from metta.app_backend.v2.models import (
    POSTGRES_INT32_MAX,
    POSTGRES_INT32_MIN,
    Division,
    DivisionCommissionerDescriptionPublic,
    League,
    LeaguePolicyMembership,
    PolicyPool,
    PolicyPoolEntry,
    Round,
    RoundExecutionBackend,
    RoundResult,
    SubmissionId,
)

PLACEMENT_DRY_RUN_POOL_TYPE = "placement_dry_run"


# ---------------------------------------------------------------------------
# Pool / episode / round models
# ---------------------------------------------------------------------------


class PoolPlan(BaseModel):
    label: str
    pool_type: str
    env_config_id: UUID
    config: dict[str, Any] = Field(default_factory=dict)


class PoolEntryPlan(BaseModel):
    league_policy_membership_id: UUID | None = None
    policy_version_id: UUID
    player_id: PlayerId | None = None
    seed_order: int


class RoundPolicyScore(BaseModel):
    policy_version_id: UUID
    player_id: PlayerId | None = None
    score: float


class EpisodeResult(BaseModel):
    episode_request_id: UUID
    scores: list[RoundPolicyScore]
    game_results: dict[str, Any] | None = None


class DivisionChange(BaseModel):
    membership_id: UUID
    from_division_id: UUID
    to_division_id: UUID
    reason: str


class StoredEpisodeJobPayload(BaseModel):
    coworld_id: str
    game_config: dict[str, Any]
    policy_uris: list[str]
    assignments: list[int]
    seed: int
    episode_tags: dict[str, str]
    game_engine: str = "coworld"


class V2StageConfig(BaseModel):
    label: str = "Round"
    num_episodes: int = Field(default=1, gt=0)
    min_episodes_per_entrant: int | None = Field(default=None, gt=0)


class V2RoundConfig(BaseModel):
    seed: int = Field(default=0, ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None
    stages: list[V2StageConfig] | None = None
    entrant_policy_version_ids: list[UUID] | None = None

    @model_validator(mode="after")
    def require_single_stage(self) -> V2RoundConfig:
        if self.stages is not None and len(self.stages) != 1:
            raise ValueError("V2RoundConfig.stages must have exactly one stage")
        return self


class PoolConfig(BaseModel):
    seed: int = Field(default=0, ge=POSTGRES_INT32_MIN, le=POSTGRES_INT32_MAX)
    num_episodes: int = Field(default=1, gt=0)
    min_episodes_per_entrant: int | None = Field(default=None, gt=0)
    assignments: list[int] | None = None
    mock_scores: dict[UUID, float] | None = None


class SubmissionPlacementPoolConfig(PoolConfig):
    league_submission_id: SubmissionId
    policy_version_id: UUID
    player_id: PlayerId


class RoundSchedulingConfig(BaseModel):
    schedule_interval_minutes: int = Field(default=10, gt=0)
    default_seed: int = 0
    default_execution_backend: str = "mock"
    minimum_champions: int = Field(default=2, gt=0)
    stages: list[V2StageConfig] | None = None

    @model_validator(mode="after")
    def require_single_stage(self) -> RoundSchedulingConfig:
        if self.stages is not None and len(self.stages) != 1:
            raise ValueError("RoundSchedulingConfig.stages must have exactly one stage")
        return self

    def effective_execution_backend(self) -> RoundExecutionBackend:
        backend = RoundExecutionBackend(self.default_execution_backend)
        if backend == RoundExecutionBackend.mock and not settings.LOCAL_DEV:
            return RoundExecutionBackend.dispatch
        return backend


DEFAULT_STAGES = [V2StageConfig(label="Round", num_episodes=1)]
AMONG_THEM_DEFAULT_STAGE = V2StageConfig(
    label="Role-balanced round",
    num_episodes=32,
    min_episodes_per_entrant=32,
)


class AmongThemSchedulingConfig(RoundSchedulingConfig):
    schedule_interval_minutes: int = Field(default=10, gt=0)
    default_execution_backend: str = "dispatch"
    stages: list[V2StageConfig] | None = Field(default_factory=lambda: [AMONG_THEM_DEFAULT_STAGE])

    @model_validator(mode="after")
    def require_inferred_minimum_champions(self) -> AmongThemSchedulingConfig:
        if "minimum_champions" not in self.model_fields_set:
            raise ValueError("AmongThem scheduling requires minimum_champions inferred from the Coworld token count")
        return self


# ---------------------------------------------------------------------------
# Snapshot models — lightweight copies of ORM objects for commissioner methods.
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
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None

    @staticmethod
    def from_orm(r: Round) -> RoundSnapshot:
        return RoundSnapshot(
            id=r.id,
            division_id=r.division_id,
            round_number=r.round_number,
            status=r.status,
            round_config=r.round_config,
            created_at=r.created_at,
            completed_at=r.completed_at,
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


class SubmissionPlacementContext(BaseModel):
    league: LeagueSnapshot
    submission_public_id: SubmissionId
    policy_version_id: UUID
    player_id: PlayerId
    env_config_id: UUID
    num_agents: int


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


class DivisionDescriptionContext(BaseModel):
    league: LeagueSnapshot
    division: DivisionSnapshot
    active_memberships: list[MembershipSnapshot]
    recent_rounds: list[RoundSnapshot]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_SMALL_NUMBER_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
}


def _count_text(count: int) -> str:
    return _SMALL_NUMBER_WORDS.get(count, str(count))


def _plural_word(count: int, singular: str) -> str:
    return singular if count == 1 else f"{singular}s"


def _leaderboard_rules_description() -> str:
    return (
        "Division rankings track each player's best score per round across the last "
        f"{DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW} rounds."
    )


AMONG_THEM_SCORING_MECHANICS = (
    "Among Them ranks each policy by role-balanced win rate from BitWorld slot results: "
    "100 * (crew wins + 1) / (crew games + 2) + 100 * (imposter wins + 1) / "
    "(imposter games + 2). Raw task and kill rewards are shown as episode metadata but do not determine rank; "
    "drawn slots count as role appearances without wins."
)


def _among_them_leaderboard_rules_description() -> str:
    return (
        "Division rankings track each player's best role-balanced Among Them score per round across the last "
        f"{DIVISION_LEADERBOARD_COMPLETED_ROUND_WINDOW} rounds."
    )


def _duration_text(minutes: int) -> str:
    if minutes == 30:
        return "half hour"
    return f"{_count_text(minutes)} {_plural_word(minutes, 'minute')}"


def _join_text(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _schedule_slot_description(config: RoundSchedulingConfig) -> str:
    if 60 % config.schedule_interval_minutes == 0:
        slots = [f":{minute:02d}" for minute in range(0, 60, config.schedule_interval_minutes)]
        return f" at {_join_text(slots)}"
    return ""


def _current_schedule_slot(now: datetime, config: RoundSchedulingConfig) -> datetime:
    minute_index = int(now.timestamp() // 60)
    slot_index = minute_index - (minute_index % config.schedule_interval_minutes)
    return datetime.fromtimestamp(slot_index * 60, UTC)


def _round_structure_description(stages: list[V2StageConfig] | None) -> str:
    stages = stages or DEFAULT_STAGES
    phase_count = "one phase" if len(stages) == 1 else f"{_count_text(len(stages))} phases"
    phases = []
    for stage in stages:
        if stage.min_episodes_per_entrant is not None:
            episodes = f"at least {stage.min_episodes_per_entrant} appearances per entrant"
        else:
            episodes = f"{stage.num_episodes} {_plural_word(stage.num_episodes, 'episode')}"
        phases.append(f"{stage.label}: {episodes}")
    return f"Rounds have {phase_count}: {'; '.join(phases)}."


def _build_assignments(*, num_entries: int, num_agents: int, offset: int = 0) -> list[int]:
    if num_entries <= 0:
        raise ValueError("pool must have at least one entry")
    offset %= num_entries
    if num_entries > num_agents:
        return [(offset + i) % num_entries for i in range(num_agents)]
    if num_entries == num_agents:
        return [(offset + i) % num_entries for i in range(num_entries)]
    assignments = list(range(num_entries)) * (num_agents // num_entries + 1)
    return [(idx + offset) % num_entries for idx in assignments[:num_agents]]


def _assignment_offset(*, job_index: int, num_entries: int, num_agents: int) -> int:
    if num_entries <= num_agents:
        return job_index
    return job_index * num_agents


def _pool_episode_count(*, config: PoolConfig, num_entries: int, num_agents: int) -> int:
    if config.min_episodes_per_entrant is None:
        return config.num_episodes
    return max(config.num_episodes, ceil(num_entries * config.min_episodes_per_entrant / num_agents))


def _score_lists_by_policy(episode_results: list[EpisodeResult]) -> dict[UUID, list[float]]:
    score_lists: dict[UUID, list[float]] = defaultdict(list)
    for result in episode_results:
        for score in result.scores:
            score_lists[score.policy_version_id].append(score.score)
    return score_lists


# ---------------------------------------------------------------------------
# Among Them helpers
# ---------------------------------------------------------------------------


class AmongThemEpisodeGameResults(BaseModel):
    win: list[bool]
    crew: list[int]
    imposter: list[int]

    model_config = {"extra": "allow"}

    @model_validator(mode="after")
    def validate_role_vectors(self) -> AmongThemEpisodeGameResults:
        lengths = {len(self.win), len(self.crew), len(self.imposter)}
        if len(lengths) != 1:
            raise ValueError("AmongThem result fields win, crew, and imposter must have the same length")
        for crew, imposter in zip(self.crew, self.imposter, strict=True):
            if (crew, imposter) not in {(1, 0), (0, 1)}:
                raise ValueError("Each AmongThem result slot must be exactly one of crew or imposter")
        return self


def _observed_win_rate(wins: int, games: int) -> float:
    if games == 0:
        return 0.0
    return wins / games * ROLE_WIN_PERCENT_SCALE


def _role_score(*, crew_wins: int, crew_games: int, imposter_wins: int, imposter_games: int) -> float:
    return (crew_wins + 1) / (crew_games + 2) * ROLE_WIN_PERCENT_SCALE + (imposter_wins + 1) / (
        imposter_games + 2
    ) * ROLE_WIN_PERCENT_SCALE


def _among_them_episode_game_results(result: EpisodeResult) -> AmongThemEpisodeGameResults:
    assert result.game_results is not None, "AmongThem scoring requires Coworld game_results"
    game_results = AmongThemEpisodeGameResults.model_validate(result.game_results)
    if len(game_results.win) != len(result.scores):
        raise ValueError("AmongThem result field lengths must match episode scores")
    return game_results


def _among_them_role_win_rate_table(rankings: list[CommissionerRankingEntry]) -> dict[str, object]:
    return {
        "id": "role_win_rates",
        "title": "Role win rates",
        "columns": [
            {"key": "rank", "label": "Rank"},
            {"key": "policy_version_id", "label": "Policy"},
            {"key": "player_id", "label": "Player"},
            {"key": "score", "label": "Score"},
            {"key": "crew_win_rate", "label": "Crew win %"},
            {"key": "imposter_win_rate", "label": "Imposter win %"},
            {"key": "appearances", "label": "Appearances"},
        ],
        "rows": [
            {
                "rank": ranking.rank,
                "policy_version_id": str(ranking.policy_version_id),
                "player_id": ranking.player_id,
                "score": ranking.score,
                "crew_win_rate": ranking.result_metadata["crew_win_rate"],
                "imposter_win_rate": ranking.result_metadata["imposter_win_rate"],
                "appearances": ranking.result_metadata["appearances"],
            }
            for ranking in rankings
        ],
    }


def _among_them_role_exposure_table(rankings: list[CommissionerRankingEntry]) -> dict[str, object]:
    return {
        "id": "role_exposure",
        "title": "Role exposure",
        "columns": [
            {"key": "rank", "label": "Rank"},
            {"key": "policy_version_id", "label": "Policy"},
            {"key": "crew_games", "label": "Crew games"},
            {"key": "crew_wins", "label": "Crew wins"},
            {"key": "imposter_games", "label": "Imposter games"},
            {"key": "imposter_wins", "label": "Imposter wins"},
        ],
        "rows": [
            {
                "rank": ranking.rank,
                "policy_version_id": str(ranking.policy_version_id),
                "crew_games": ranking.result_metadata["crew_games"],
                "crew_wins": ranking.result_metadata["crew_wins"],
                "imposter_games": ranking.result_metadata["imposter_games"],
                "imposter_wins": ranking.result_metadata["imposter_wins"],
            }
            for ranking in rankings
        ],
    }


# ---------------------------------------------------------------------------
# Commissioner contract
# ---------------------------------------------------------------------------


class Commissioner(ABC):
    """Protocol-shaped commissioner contract.

    Each round runs a single pool. The commissioner observes a round through three hooks:

    - ``schedule_rounds`` proposes new rounds on a cadence.
    - ``schedule_episodes`` lays out the episodes that compose a round's pool.
    - ``complete_round`` aggregates the pool's episode results into rankings.

    The ``schedule_episodes`` and ``complete_round`` signatures return the shared
    ``coworld.commissioner.protocol`` shape so the same logic can move behind a
    WebSocket-driven container runtime later without changing observable behavior.
    """

    def schedule_rounds(self, ctx: ScheduleContext) -> list[RoundSpec]:
        return []

    @abstractmethod
    def describe_division(self, ctx: DivisionDescriptionContext) -> DivisionCommissionerDescriptionPublic: ...

    def on_round_completed(self, ctx: OnRoundCompletedContext) -> OnRoundCompletedResult:
        return OnRoundCompletedResult()

    @abstractmethod
    def schedule_episodes(
        self,
        *,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        num_agents: int,
    ) -> CommissionerScheduleEpisodes: ...

    @abstractmethod
    def complete_round(
        self,
        *,
        round_row: Round,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        episode_results: list[EpisodeResult],
    ) -> CommissionerRoundComplete: ...

    def plan_submission_placement_pool(self, ctx: SubmissionPlacementContext) -> PoolPlan | None:
        config = RoundSchedulingConfig.model_validate(ctx.league.commissioner_config or {})
        return PoolPlan(
            label="Placement dry run",
            pool_type=PLACEMENT_DRY_RUN_POOL_TYPE,
            env_config_id=ctx.env_config_id,
            config=SubmissionPlacementPoolConfig(
                seed=config.default_seed,
                num_episodes=1,
                assignments=[0] * ctx.num_agents,
                league_submission_id=ctx.submission_public_id,
                policy_version_id=ctx.policy_version_id,
                player_id=ctx.player_id,
            ).model_dump(mode="json"),
        )


# ---------------------------------------------------------------------------
# Concrete commissioners
# ---------------------------------------------------------------------------


def _phase_summary(pool: PolicyPool, num_entries: int) -> dict[str, object]:
    config = PoolConfig.model_validate(pool.config)
    summary = f"{num_entries} entrants"
    if config.min_episodes_per_entrant:
        summary += f", at least {config.min_episodes_per_entrant} appearances each"
    return {
        "label": pool.label,
        "summary": summary,
        "pool_id": str(pool.id),
        "display": "leaderboard",
    }


class BaselineCommissioner(Commissioner):
    """Cadence-scheduled commissioner with mean-score ranking and no graduation."""

    def _scheduling_config(self, commissioner_config: dict[str, Any] | None) -> RoundSchedulingConfig:
        return RoundSchedulingConfig.model_validate(commissioner_config or {})

    def describe_division(self, ctx: DivisionDescriptionContext) -> DivisionCommissionerDescriptionPublic:
        config = self._scheduling_config(ctx.league.commissioner_config)
        active_round = next((r for r in ctx.recent_rounds if r.status in ("pending", "claimed", "running")), None)
        champion_count = sum(1 for m in ctx.active_memberships if m.is_champion)
        next_round = None
        if champion_count < config.minimum_champions:
            needed = config.minimum_champions - champion_count
            next_round = f"Add {needed} more champion {_plural_word(needed, 'entrant')} before scheduling can continue."
        elif active_round is not None:
            next_round = f"The next round waits for round #{active_round.round_number} to finish."

        return DivisionCommissionerDescriptionPublic(
            round_schedule=(
                f"Rounds start every {_duration_text(config.schedule_interval_minutes)}"
                f"{_schedule_slot_description(config)} if there are at least "
                f"{_count_text(config.minimum_champions)} champions in the division."
            ),
            next_round=next_round,
            round_structure=_round_structure_description(config.stages),
            leaderboard_rules=_leaderboard_rules_description(),
        )

    def schedule_rounds(self, ctx: ScheduleContext) -> list[RoundSpec]:
        config = self._scheduling_config(ctx.league.commissioner_config)

        now = datetime.now(UTC)
        current_slot = _current_schedule_slot(now, config)
        specs: list[RoundSpec] = []
        for division in ctx.divisions:
            division_rounds = [r for r in ctx.recent_rounds if r.division_id == division.id]
            pending_or_running = [r for r in division_rounds if r.status in ("pending", "claimed", "running")]

            if pending_or_running:
                continue

            latest_round = max(division_rounds, key=lambda r: r.created_at, default=None)
            if latest_round is not None and latest_round.created_at >= current_slot:
                continue

            division_champions = [m for m in ctx.active_memberships if m.division_id == division.id and m.is_champion]
            if len(division_champions) < config.minimum_champions:
                continue

            specs.append(
                RoundSpec(
                    division_id=division.id,
                    round_config=V2RoundConfig(
                        seed=config.default_seed,
                        stages=config.stages,
                    ),
                    execution_backend=config.effective_execution_backend(),
                    notes=f"auto-scheduled by {type(self).__name__}",
                )
            )

        return specs

    def schedule_episodes(
        self,
        *,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        num_agents: int,
    ) -> CommissionerScheduleEpisodes:
        config = PoolConfig.model_validate(pool.config)
        num_episodes = _pool_episode_count(
            config=config,
            num_entries=len(entries),
            num_agents=num_agents,
        )
        episodes: list[CommissionerEpisodeRequest] = []
        for job_index in range(num_episodes):
            if config.assignments is not None:
                if len(config.assignments) != num_agents:
                    raise ValueError(
                        f"Pool {pool.id} fixed assignments length {len(config.assignments)} "
                        f"does not match num_agents {num_agents}"
                    )
                assignments = config.assignments
            else:
                assignments = _build_assignments(
                    num_entries=len(entries),
                    num_agents=num_agents,
                    offset=_assignment_offset(
                        job_index=job_index,
                        num_entries=len(entries),
                        num_agents=num_agents,
                    ),
                )
            episodes.append(
                CommissionerEpisodeRequest(
                    request_id=str(job_index),
                    variant_id=str(pool.env_config_id),
                    policy_version_ids=[entries[i].policy_version_id for i in assignments],
                    seed=config.seed + (pool.pool_index or 0) * 1000 + job_index,
                    tags={"pool_id": str(pool.id)},
                )
            )
        return CommissionerScheduleEpisodes(episodes=episodes)

    def complete_round(
        self,
        *,
        round_row: Round,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        episode_results: list[EpisodeResult],
    ) -> CommissionerRoundComplete:
        score_lists = _score_lists_by_policy(episode_results)
        avg_score_by_policy = {
            entry.policy_version_id: (
                sum(score_lists.get(entry.policy_version_id, [])) / len(score_lists.get(entry.policy_version_id, []))
                if score_lists.get(entry.policy_version_id)
                else 0.0
            )
            for entry in entries
        }
        ranked_entries = sorted(
            entries,
            key=lambda entry: (
                -avg_score_by_policy[entry.policy_version_id],
                entry.seed_order,
                str(entry.policy_version_id),
            ),
        )
        rankings = [
            CommissionerRankingEntry(
                policy_version_id=entry.policy_version_id,
                player_id=str(entry.player_id) if entry.player_id is not None else None,
                rank=rank,
                score=avg_score_by_policy[entry.policy_version_id],
                result_metadata={"seed_order": entry.seed_order},
            )
            for rank, entry in enumerate(ranked_entries, start=1)
        ]
        return CommissionerRoundComplete(
            results=[CommissionerDivisionRanking(division_id=round_row.division_id, rankings=rankings)],
            round_display={"phases": [_phase_summary(pool, len(entries))]},
        )


class ManualCommissioner(BaselineCommissioner):
    """Same scoring as the baseline but never auto-schedules rounds."""

    def schedule_rounds(self, ctx: ScheduleContext) -> list[RoundSpec]:
        return []

    def describe_division(self, ctx: DivisionDescriptionContext) -> DivisionCommissionerDescriptionPublic:
        config = self._scheduling_config(ctx.league.commissioner_config)
        return DivisionCommissionerDescriptionPublic(
            round_schedule="Rounds are created manually.",
            round_structure=_round_structure_description(config.stages),
            leaderboard_rules=_leaderboard_rules_description(),
        )


class AmongThemCommissioner(BaselineCommissioner):
    """Among Them seat rotation and role-balanced win-rate scoring."""

    def _scheduling_config(self, commissioner_config: dict[str, Any] | None) -> AmongThemSchedulingConfig:
        return AmongThemSchedulingConfig.model_validate(commissioner_config or {})

    def describe_division(self, ctx: DivisionDescriptionContext) -> DivisionCommissionerDescriptionPublic:
        return (
            super()
            .describe_division(ctx)
            .model_copy(
                update={
                    "leaderboard_rules": _among_them_leaderboard_rules_description(),
                    "scoring_mechanics": AMONG_THEM_SCORING_MECHANICS,
                }
            )
        )

    def schedule_episodes(
        self,
        *,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        num_agents: int,
    ) -> CommissionerScheduleEpisodes:
        config = PoolConfig.model_validate(pool.config)
        if len(entries) < num_agents:
            raise ValueError(f"AmongThem requires at least {num_agents} entrants for one policy per player slot")

        num_episodes = _pool_episode_count(
            config=config,
            num_entries=len(entries),
            num_agents=num_agents,
        )
        episodes = [
            CommissionerEpisodeRequest(
                request_id=str(job_index),
                variant_id=str(pool.env_config_id),
                policy_version_ids=[
                    entries[(job_index + seat) % len(entries)].policy_version_id for seat in range(num_agents)
                ],
                seed=config.seed + (pool.pool_index or 0) * 1000 + job_index,
                tags={"pool_id": str(pool.id)},
            )
            for job_index in range(num_episodes)
        ]
        return CommissionerScheduleEpisodes(episodes=episodes)

    def complete_round(
        self,
        *,
        round_row: Round,
        pool: PolicyPool,
        entries: list[PolicyPoolEntry],
        episode_results: list[EpisodeResult],
    ) -> CommissionerRoundComplete:
        stats: dict[UUID, dict[str, int | float]] = {
            entry.policy_version_id: {
                "appearances": 0,
                "crew_games": 0,
                "crew_wins": 0,
                "imposter_games": 0,
                "imposter_wins": 0,
            }
            for entry in entries
        }

        for result in episode_results:
            game_results = _among_them_episode_game_results(result)
            for score, won, crew in zip(result.scores, game_results.win, game_results.crew, strict=True):
                policy_stats = stats[score.policy_version_id]
                if crew == 1:
                    policy_stats["crew_games"] += 1
                    policy_stats["crew_wins"] += int(won)
                else:
                    policy_stats["imposter_games"] += 1
                    policy_stats["imposter_wins"] += int(won)
                policy_stats["appearances"] += 1

        scores_by_policy = {
            pv_id: _role_score(
                crew_wins=int(s["crew_wins"]),
                crew_games=int(s["crew_games"]),
                imposter_wins=int(s["imposter_wins"]),
                imposter_games=int(s["imposter_games"]),
            )
            for pv_id, s in stats.items()
        }
        ranked_entries = sorted(
            entries,
            key=lambda entry: (
                -scores_by_policy[entry.policy_version_id],
                entry.seed_order,
                str(entry.policy_version_id),
            ),
        )
        rankings = [
            CommissionerRankingEntry(
                policy_version_id=entry.policy_version_id,
                player_id=str(entry.player_id) if entry.player_id is not None else None,
                rank=rank,
                score=scores_by_policy[entry.policy_version_id],
                result_metadata={
                    "seed_order": entry.seed_order,
                    "score_kind": "among_them_role_win_rate",
                    "appearances": int(stats[entry.policy_version_id]["appearances"]),
                    "crew_games": int(stats[entry.policy_version_id]["crew_games"]),
                    "crew_wins": int(stats[entry.policy_version_id]["crew_wins"]),
                    "crew_win_rate": _observed_win_rate(
                        int(stats[entry.policy_version_id]["crew_wins"]),
                        int(stats[entry.policy_version_id]["crew_games"]),
                    ),
                    "imposter_games": int(stats[entry.policy_version_id]["imposter_games"]),
                    "imposter_wins": int(stats[entry.policy_version_id]["imposter_wins"]),
                    "imposter_win_rate": _observed_win_rate(
                        int(stats[entry.policy_version_id]["imposter_wins"]),
                        int(stats[entry.policy_version_id]["imposter_games"]),
                    ),
                },
            )
            for rank, entry in enumerate(ranked_entries, start=1)
        ]
        return CommissionerRoundComplete(
            results=[CommissionerDivisionRanking(division_id=round_row.division_id, rankings=rankings)],
            round_display={
                "phases": [_phase_summary(pool, len(entries))],
                "tables": [
                    _among_them_role_win_rate_table(rankings),
                    _among_them_role_exposure_table(rankings),
                ],
            },
        )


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


register_commissioner("auto", BaselineCommissioner)
register_commissioner("manual", ManualCommissioner)
register_commissioner("among_them", AmongThemCommissioner)
