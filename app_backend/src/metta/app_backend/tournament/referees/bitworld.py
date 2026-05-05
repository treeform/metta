"""BitWorld game referees for tournament play."""

from __future__ import annotations

import itertools
from uuid import UUID

from metta.app_backend.models.tournament import PoolPlayer
from metta.app_backend.tournament.referees.base import (
    EpisodeTags,
    MatchCountEntry,
    MatchCounts,
    MatchRequest,
    RefereeBase,
    ScoredMatchData,
)
from metta.app_backend.tournament.referees.role_win_rate import AmongThemRoleWinRateScorer
from mettagrid.bitworld import (
    BITWORLD_AMONG_THEM_IMPOSTER_COOLDOWN_TICKS,
    BITWORLD_AMONG_THEM_IMPOSTER_COUNT,
    BITWORLD_AMONG_THEM_PLAYER_COUNT,
    BITWORLD_AMONG_THEM_TASKS_PER_PLAYER,
    BITWORLD_AMONG_THEM_VOTE_TIMER_TICKS,
)
from mettagrid.config.bitworld_config import BitWorldEnvConfig

MAX_FAILED_ATTEMPTS = 3


def _among_them_env_name(num_agents: int) -> str:
    return f"bitworld_among_them_{num_agents}p_{BITWORLD_AMONG_THEM_IMPOSTER_COUNT}imposters"


class BitWorldSelfPlayReferee(RefereeBase):
    """Referee for BitWorld games where each player slot is a separate policy."""

    scorer: AmongThemRoleWinRateScorer = AmongThemRoleWinRateScorer()
    game_name: str = "among_them"
    game_engine: str = "bitworld"
    _num_agents: int = BITWORLD_AMONG_THEM_PLAYER_COUNT
    _env_name: str = _among_them_env_name(BITWORLD_AMONG_THEM_PLAYER_COUNT)
    description: str = (
        f"Among Them ({BITWORLD_AMONG_THEM_PLAYER_COUNT} players, {BITWORLD_AMONG_THEM_PLAYER_COUNT} policies)"
    )
    matches_per_matchup: int = 2
    max_ticks: int = 10000

    def __init__(self, *, num_agents: int = BITWORLD_AMONG_THEM_PLAYER_COUNT) -> None:
        assert num_agents > 0, "BitWorldSelfPlayReferee requires at least one agent"
        self._num_agents = num_agents
        self._env_name = _among_them_env_name(num_agents)
        self.description = f"Among Them ({num_agents} players, {num_agents} policies)"

    @property
    def num_agents(self) -> int:
        return self._num_agents

    @property
    def env_name(self) -> str:
        return self._env_name

    def make_env(self, seed: int) -> BitWorldEnvConfig:
        return BitWorldEnvConfig(
            game_name=self.game_name,
            label=self._env_name,
            num_players=self._num_agents,
            max_ticks=self.max_ticks,
            seed=seed,
            server_config={
                "imposterCount": BITWORLD_AMONG_THEM_IMPOSTER_COUNT,
                "tasksPerPlayer": BITWORLD_AMONG_THEM_TASKS_PER_PLAYER,
                "imposterCooldownTicks": BITWORLD_AMONG_THEM_IMPOSTER_COOLDOWN_TICKS,
                "voteTimerTicks": BITWORLD_AMONG_THEM_VOTE_TIMER_TICKS,
            },
        )

    def compute_leaderboard_score_stats(
        self,
        all_policy_ids: set[UUID],
        scored_matches: list[ScoredMatchData],
    ) -> tuple[dict[UUID, float], dict[UUID, float | None], dict[UUID, dict[int, float | None]]]:
        scores = self.scorer.compute_scores(list(all_policy_ids), scored_matches)
        return scores, {policy_version_id: None for policy_version_id in scores}, {}

    def get_matches_to_schedule(
        self,
        players: list[PoolPlayer],
        match_counts: MatchCounts,
        limit: int = 0,
    ) -> list[MatchRequest]:
        if len(players) < self._num_agents:
            return []

        assignments = tuple(range(self._num_agents))
        requests: list[MatchRequest] = []
        zero_counts = MatchCountEntry.zero()

        for combo in itertools.combinations(players, self._num_agents):
            player_ids = tuple(p.id for p in combo)
            key = (player_ids, assignments)
            counts = match_counts.get(key, zero_counts)

            if counts.failed >= MAX_FAILED_ATTEMPTS:
                continue
            if counts.in_progress > 0:
                continue

            seed = 42
            needed = self.matches_per_matchup - counts.completed
            tags = EpisodeTags(match_type="ffa", game=self._env_name)

            for match_i in range(needed):
                requests.append(
                    MatchRequest(
                        pool_player_ids=list(player_ids),
                        assignments=list(assignments),
                        map_seed=seed + counts.completed + match_i,
                        seed=seed,
                        episode_tags=tags,
                    )
                )
                if limit > 0 and len(requests) >= limit:
                    return requests

        return requests
