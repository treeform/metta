import random

from metta.app_backend.models.tournament import PoolPlayer
from metta.app_backend.tournament.referees.base import (
    EpisodeTags,
    MatchCountEntry,
    MatchCounts,
    MatchRequest,
    RefereeBase,
)
from metta.app_backend.tournament.referees.envs import GameEnvGenerator, get_game
from metta.app_backend.tournament.referees.freeplay import _latest_version_player_ids, _per_player_counts
from metta.app_backend.tournament.referees.selfplay import SelfPlayRefereeBase
from mettagrid.config.mettagrid_config import MettaGridConfig

MAX_FAILED_ATTEMPTS = 3

FOUR_SCORE_GAME = get_game("four_score_32agents")

AGENTS_PER_TEAM = 8
NUM_TEAMS = 4

FOUR_SCORE_TEAM_ASSIGNMENTS: list[list[int]] = [
    [((i + rotation) % NUM_TEAMS)] * AGENTS_PER_TEAM for rotation in range(NUM_TEAMS) for i in range(NUM_TEAMS)
]
FOUR_SCORE_CONFIGURATION_GROUPS: list[list[list[int]]] = [
    FOUR_SCORE_TEAM_ASSIGNMENTS[r * NUM_TEAMS : (r + 1) * NUM_TEAMS] for r in range(NUM_TEAMS)
]
FOUR_SCORE_CONFIGURATIONS: list[list[int]] = [
    [assignment for team_assignments in config for assignment in team_assignments]
    for config in FOUR_SCORE_CONFIGURATION_GROUPS
]


class FourScoreFreeplayReferee(RefereeBase):
    game: GameEnvGenerator = FOUR_SCORE_GAME
    match_configurations: list[list[int]] = FOUR_SCORE_CONFIGURATIONS
    matches_per_player: int = 20
    description = (
        "4-player freeplay on Four Score (32 agents, 4 teams of 8); "
        "corner assignments rotate across matches; 20 matches per policy"
    )

    @property
    def num_agents(self) -> int:
        return self.game.num_agents

    @property
    def env_name(self) -> str:
        return self.game.env_name

    def make_env(self, seed: int) -> MettaGridConfig:
        return self.game.generate(seed)

    def get_matches_to_schedule(
        self,
        players: list[PoolPlayer],
        match_counts: MatchCounts,
        limit: int = 0,
    ) -> list[MatchRequest]:
        if len(players) < NUM_TEAMS:
            return []

        player_ids = {p.id for p in players}
        counts = _per_player_counts(match_counts, player_ids)
        latest_ids = _latest_version_player_ids(players)

        eligible_partners = [p for p in players if p.id in latest_ids]
        if len(eligible_partners) < NUM_TEAMS - 1:
            return []

        needs_matches: list[tuple[PoolPlayer, int]] = []
        for p in players:
            c = counts.get(p.id, MatchCountEntry.zero())
            if c.failed >= MAX_FAILED_ATTEMPTS:
                continue
            scheduled = c.completed + c.in_progress
            if scheduled >= self.matches_per_player:
                continue
            needs_matches.append((p, scheduled))

        needs_matches.sort(key=lambda x: x[1])

        requests: list[MatchRequest] = []
        seed = 42
        num_configs = len(self.match_configurations)

        for player, scheduled in needs_matches:
            partners = [ep for ep in eligible_partners if ep.id != player.id]
            if len(partners) < NUM_TEAMS - 1:
                continue

            chosen = random.sample(partners, NUM_TEAMS - 1)
            config = self.match_configurations[scheduled % num_configs]
            map_seed_offset = scheduled

            requests.append(
                MatchRequest(
                    pool_player_ids=[player.id] + [p.id for p in chosen],
                    assignments=config,
                    map_seed=seed + map_seed_offset,
                    seed=seed,
                    episode_tags=EpisodeTags(
                        match_type="four_score_freeplay",
                        game=self.env_name,
                        assignments=str(config),
                    ),
                )
            )

            if limit > 0 and len(requests) >= limit:
                break

        return requests


class FourScoreSelfPlayReferee(SelfPlayRefereeBase):
    game = FOUR_SCORE_GAME
    description = "Self-play matches on Four Score (32 agents)"
