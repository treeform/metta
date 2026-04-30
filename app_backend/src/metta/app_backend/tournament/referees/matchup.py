"""Matchup referee: samples multi-policy matchups from a player pool."""

from __future__ import annotations

import random

from metta.app_backend.models.tournament import PoolPlayer
from metta.app_backend.tournament.referees.base import (
    EpisodeTags,
    MatchCountEntry,
    MatchCounts,
    MatchRequest,
    RefereeBase,
)
from metta.app_backend.tournament.referees.envs import GameEnvGenerator
from mettagrid.config.env_config import EnvConfig

MAX_FAILED_ATTEMPTS = 3


class MatchupReferee(RefereeBase):
    """Samples matchups from a player pool, one policy per slot.

    Each scheduling round draws random groups of players and schedules
    matches for groups that need more games. Engine-agnostic — delegates
    env creation to the registered GameEnvGenerator.
    """

    game: GameEnvGenerator
    num_agents: int
    matches_per_matchup: int = 2

    def __init__(self, *, game: GameEnvGenerator, description: str = "") -> None:
        self.game = game
        self.env_name = game.env_name
        self.num_agents = game.num_agents
        self.game_engine = game.game_engine
        self.description = description

    def make_env(self, seed: int) -> EnvConfig:
        return self.game.generate(seed)

    def get_matches_to_schedule(
        self,
        players: list[PoolPlayer],
        match_counts: MatchCounts,
        limit: int = 0,
    ) -> list[MatchRequest]:
        if len(players) < self.num_agents:
            return []

        assignments = tuple(range(self.num_agents))
        requests: list[MatchRequest] = []
        zero_counts = MatchCountEntry.zero()

        rng = random.Random(42)
        seen: set[tuple[object, ...]] = set()
        max_attempts = max(limit, self.matches_per_matchup * len(players)) * 3

        for _ in range(max_attempts):
            combo = tuple(sorted(rng.sample(players, self.num_agents), key=lambda p: p.id))
            player_ids = tuple(p.id for p in combo)
            if player_ids in seen:
                continue
            seen.add(player_ids)

            counts = match_counts.get((player_ids, assignments), zero_counts)

            if counts.failed >= MAX_FAILED_ATTEMPTS:
                continue
            if counts.in_progress > 0:
                continue

            needed = self.matches_per_matchup - counts.completed
            if needed <= 0:
                continue

            seed = 42
            tags = EpisodeTags(match_type="matchup", game=self.env_name)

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
