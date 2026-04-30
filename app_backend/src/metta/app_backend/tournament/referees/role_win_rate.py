from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Sequence
from uuid import UUID

AMONG_THEM_WIN_REWARD_THRESHOLD = 100.0
ROLE_WIN_PERCENT_SCALE = 100.0
CREW_ROLE = "crew"
IMPOSTER_ROLE = "imposter"


def _other_role(role: str) -> str:
    if role == CREW_ROLE:
        return IMPOSTER_ROLE
    if role == IMPOSTER_ROLE:
        return CREW_ROLE
    raise ValueError(f"Unknown role {role}")


def infer_two_role_match_outcomes(
    match: Any,
    *,
    win_reward_threshold: float = AMONG_THEM_WIN_REWARD_THRESHOLD,
) -> dict[UUID, tuple[str, bool]]:
    """Infers each policy's role and win from final AmongThem rewards.

    AmongThem awards every winner a +100 bonus. Current tournament matches use
    one policy per player, so a minority winner count means imposters won; a
    majority winner count means crew won.
    """
    for policy_version_id, agent_count in match.policy_agent_counts.items():
        if agent_count != 1:
            raise ValueError(
                f"Role win-rate scoring requires one agent per policy; {policy_version_id} has {agent_count}"
            )

    total_agents = sum(match.policy_agent_counts.values())
    if total_agents <= 0:
        raise ValueError("Role win-rate scoring requires at least one agent")

    winning_policy_ids = {
        policy_version_id for policy_version_id, score in match.policy_scores.items() if score >= win_reward_threshold
    }
    if not winning_policy_ids:
        raise ValueError("Role win-rate scoring could not infer a winner")

    winner_agent_count = sum(match.policy_agent_counts[policy_version_id] for policy_version_id in winning_policy_ids)
    if winner_agent_count * 2 == total_agents:
        raise ValueError("Role win-rate scoring cannot infer role from a tied winner count")

    winning_role = IMPOSTER_ROLE if winner_agent_count * 2 < total_agents else CREW_ROLE
    losing_role = _other_role(winning_role)
    return {
        policy_version_id: (winning_role if policy_version_id in winning_policy_ids else losing_role, won)
        for policy_version_id, won in (
            (policy_version_id, policy_version_id in winning_policy_ids) for policy_version_id in match.policy_scores
        )
    }


class AmongThemRoleWinRateScorer:
    """Scores AmongThem as crew win percentage plus imposter win percentage."""

    def compute_scores(
        self,
        policy_version_ids: Sequence[UUID],
        matches: Sequence[Any],
    ) -> dict[UUID, float]:
        role_games: dict[UUID, dict[str, int]] = {
            policy_version_id: {CREW_ROLE: 0, IMPOSTER_ROLE: 0} for policy_version_id in policy_version_ids
        }
        role_wins: dict[UUID, dict[str, int]] = {
            policy_version_id: {CREW_ROLE: 0, IMPOSTER_ROLE: 0} for policy_version_id in policy_version_ids
        }

        for match in matches:
            outcomes = infer_two_role_match_outcomes(match)
            for policy_version_id, (role, won) in outcomes.items():
                if policy_version_id not in role_games:
                    continue
                role_games[policy_version_id][role] += 1
                if won:
                    role_wins[policy_version_id][role] += 1

        scores: dict[UUID, float] = {}
        for policy_version_id in policy_version_ids:
            score = 0.0
            for role in (CREW_ROLE, IMPOSTER_ROLE):
                games = role_games[policy_version_id][role]
                wins = role_wins[policy_version_id][role]
                score += (wins + 1) / (games + 2) * ROLE_WIN_PERCENT_SCALE
            scores[policy_version_id] = score
        return scores


def build_scored_matches_from_rows(
    rows: list[Any],
) -> tuple[dict[UUID, list[Any]], dict[UUID, dict[UUID, int]]]:
    matches_by_pool_and_match: dict[tuple[UUID, UUID], list[Any]] = defaultdict(list)
    for row in rows:
        matches_by_pool_and_match[(row.pool_id, row.match_id)].append(row)

    matches_by_pool: dict[UUID, list[Any]] = defaultdict(list)
    match_counts_by_pool: dict[UUID, dict[UUID, int]] = defaultdict(lambda: defaultdict(int))
    for (pool_id, match_id), match_rows in matches_by_pool_and_match.items():
        if any(row.score is None for row in match_rows):
            continue

        policy_scores = {row.policy_version_id: float(row.score) for row in match_rows}
        policy_agent_counts = {row.policy_version_id: int(row.num_agents) for row in match_rows}
        policy_version_ids = [row.policy_version_id for row in sorted(match_rows, key=lambda row: row.policy_index)]

        matches_by_pool[pool_id].append(
            _ScoredMatch(
                match_id=match_id,
                policy_scores=policy_scores,
                assignments=list(match_rows[0].assignments or []),
                policy_version_ids=policy_version_ids,
                policy_agent_counts=policy_agent_counts,
            )
        )
        for policy_version_id in policy_scores:
            match_counts_by_pool[pool_id][policy_version_id] += 1

    return matches_by_pool, match_counts_by_pool


@dataclass(frozen=True)
class _ScoredMatch:
    match_id: UUID
    policy_scores: dict[UUID, float]
    assignments: list[int]
    policy_version_ids: list[UUID]
    policy_agent_counts: dict[UUID, int]
