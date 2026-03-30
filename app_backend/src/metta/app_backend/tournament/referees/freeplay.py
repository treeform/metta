import random
from uuid import UUID

from metta.app_backend.models.tournament import PoolPlayer
from metta.app_backend.tournament.referees.base import (
    EpisodeTags,
    MatchCountEntry,
    MatchCounts,
    MatchRequest,
    RefereeBase,
)
from metta.app_backend.tournament.referees.envs import GameEnvGenerator
from mettagrid.config.mettagrid_config import MettaGridConfig

MAX_FAILED_ATTEMPTS = 3


def _per_player_counts(
    match_counts: MatchCounts,
    player_ids: set[UUID],
) -> dict[UUID, MatchCountEntry]:
    totals: dict[UUID, list[int]] = {pid: [0, 0, 0] for pid in player_ids}
    for (combo, _assignments), entry in match_counts.items():
        for pid in combo:
            if pid in totals:
                totals[pid][0] += entry.completed
                totals[pid][1] += entry.failed
                totals[pid][2] += entry.in_progress
    return {pid: MatchCountEntry(*vals) for pid, vals in totals.items()}


def _latest_version_player_ids(players: list[PoolPlayer]) -> set[UUID]:
    best_by_policy: dict[UUID, tuple[int, UUID]] = {}
    for p in players:
        pv = p.policy_version
        policy_id = pv.policy_id
        version = pv.version
        prev = best_by_policy.get(policy_id)
        if prev is None or version > prev[0]:
            best_by_policy[policy_id] = (version, p.id)
    return {pool_player_id for _, pool_player_id in best_by_policy.values()}


class FreeplayRefereeBase(RefereeBase):
    game: GameEnvGenerator
    match_configurations: list[list[int]]
    matches_per_player: int = 20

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
        if len(players) < 2:
            return []

        player_ids = {p.id for p in players}
        counts = _per_player_counts(match_counts, player_ids)
        latest_ids = _latest_version_player_ids(players)

        eligible_partners = [p for p in players if p.id in latest_ids]
        if not eligible_partners:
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
            if not partners:
                continue

            partner = random.choice(partners)
            config = self.match_configurations[scheduled % num_configs]
            map_seed_offset = scheduled

            requests.append(
                MatchRequest(
                    pool_player_ids=[player.id, partner.id],
                    assignments=config,
                    map_seed=seed + map_seed_offset,
                    seed=seed,
                    episode_tags=EpisodeTags(
                        match_type="freeplay",
                        game=self.env_name,
                        assignments=str(config),
                    ),
                )
            )

            if limit > 0 and len(requests) >= limit:
                break

        return requests
