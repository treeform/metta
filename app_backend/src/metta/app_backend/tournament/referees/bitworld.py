"""BitWorld game referees for tournament play."""

from __future__ import annotations

import itertools

from metta.app_backend.models.tournament import PoolPlayer
from metta.app_backend.tournament.referees.base import (
    EpisodeTags,
    MatchCountEntry,
    MatchCounts,
    MatchRequest,
    RefereeBase,
)
from mettagrid.bitworld import BitWorldServerConfig
from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    GameConfig,
    MettaGridConfig,
    MoveActionConfig,
)
from mettagrid.map_builder.random_map import RandomMapBuilder

MAX_FAILED_ATTEMPTS = 3
AMONG_THEM_PLAYER_COUNT = 8
AMONG_THEM_IMPOSTER_COUNT = 2
AMONG_THEM_TASKS_PER_PLAYER = 8


def make_bitworld_carrier_config(
    game_name: str,
    num_players: int,
    max_ticks: int = 10000,
    seed: int = 0,
    bitworld: BitWorldServerConfig | None = None,
) -> MettaGridConfig:
    """Build a MettaGridConfig that carries BitWorld parameters.

    We use MettaGridConfig as a carrier so the existing DB schema
    (MettagridEnvConfig.config JSONB) and serialization pipeline work unchanged.
    """
    return MettaGridConfig(
        label=f"bitworld_{game_name}",
        game=GameConfig(
            num_agents=num_players,
            max_steps=max_ticks,
            map_builder=RandomMapBuilder.Config(
                agents=num_players,
                width=64,
                height=64,
                seed=seed,
            ),
            actions=ActionsConfig(move=MoveActionConfig()),
            bitworld=bitworld,
        ),
    )


class BitWorldSelfPlayReferee(RefereeBase):
    """Referee for BitWorld games where each player slot is a separate policy."""

    game_name: str = "among_them"
    game_engine: str = "bitworld"
    _num_agents: int = AMONG_THEM_PLAYER_COUNT
    _env_name: str = f"bitworld_among_them_{AMONG_THEM_PLAYER_COUNT}p"
    description: str = f"Among Them ({AMONG_THEM_PLAYER_COUNT} players, {AMONG_THEM_PLAYER_COUNT} policies)"
    matches_per_matchup: int = 2
    max_ticks: int = 10000

    def __init__(self, *, num_agents: int = AMONG_THEM_PLAYER_COUNT) -> None:
        assert num_agents > 0, "BitWorldSelfPlayReferee requires at least one agent"
        self._num_agents = num_agents
        self._env_name = f"bitworld_{self.game_name}_{num_agents}p"
        self.description = f"Among Them ({num_agents} players, {num_agents} policies)"

    @property
    def num_agents(self) -> int:
        return self._num_agents

    @property
    def env_name(self) -> str:
        return self._env_name

    def make_env(self, seed: int) -> MettaGridConfig:
        return make_bitworld_carrier_config(
            game_name=self.game_name,
            num_players=self._num_agents,
            max_ticks=self.max_ticks,
            seed=seed,
            bitworld=BitWorldServerConfig(
                imposterCount=AMONG_THEM_IMPOSTER_COUNT,
                tasksPerPlayer=AMONG_THEM_TASKS_PER_PLAYER,
            ),
        )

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
