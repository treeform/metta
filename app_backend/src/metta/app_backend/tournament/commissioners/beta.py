import logging
from datetime import datetime
from uuid import UUID

from sqlmodel import col, func, select

# pyright: reportArgumentType=false
from metta.app_backend.database import get_db, with_db
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import Match, MatchPlayer, MatchStatus, MembershipAction, Pool, PoolPlayer
from metta.app_backend.tournament.commissioners.base import CommissionerBase, MembershipChangeRequest
from metta.app_backend.tournament.referees.base import LeaderboardStatsRow
from metta.app_backend.tournament.referees.pairing import PairingReferee
from metta.app_backend.tournament.referees.selfplay import MAX_FAILED_ATTEMPTS, SelfPlayReferee
from metta.app_backend.tournament.settings import PROMOTION_MIN_SCORE

logger = logging.getLogger(__name__)


class BetaCommissioner(CommissionerBase):
    season_name = "beta"
    display_name = "Beta"
    leaderboard_pool = "competition"
    entry_pool = "qualifying"
    referees = {
        "qualifying": SelfPlayReferee(),
        "competition": PairingReferee(),
    }
    summary = "Policies start in qualifying; promoted to competition if score meets threshold"
    promotion_min_score = PROMOTION_MIN_SCORE

    async def _get_freeplay_policy_display_ids_from_rows(
        self,
        leaderboard_rows: list[LeaderboardStatsRow],
    ) -> set[UUID]:
        session = get_db()
        policy_rows = (
            await session.execute(
                select(
                    Policy.user_id,
                    PolicyVersion.id,
                    func.min(PoolPlayer.created_at).label("entered_at"),
                )
                .join(PolicyVersion.policy)
                .join(PolicyVersion.pool_players)
                .join(PoolPlayer.pool)
                .where(Pool.season_id == self.season_id)
                .group_by(Policy.user_id, PolicyVersion.id)
            )
        ).all()

        if not policy_rows:
            return set()

        latest_by_user: dict[str, tuple[datetime, UUID]] = {}
        policy_owner_and_entry_by_id: dict[UUID, tuple[str, datetime]] = {}
        for user_id, policy_version_id, entered_at in policy_rows:
            if entered_at is None:
                continue
            policy_owner_and_entry_by_id[policy_version_id] = (user_id, entered_at)
            current_latest = latest_by_user.get(user_id)
            candidate = (entered_at, str(policy_version_id))
            if current_latest is None or candidate > (current_latest[0], str(current_latest[1])):
                latest_by_user[user_id] = (entered_at, policy_version_id)

        visible_ids = {policy_version_id for _, policy_version_id in latest_by_user.values()}

        best_by_user: dict[str, tuple[float, datetime, str, UUID]] = {}
        for row in leaderboard_rows:
            owner_and_entry = policy_owner_and_entry_by_id.get(row.policy_version_id)
            if owner_and_entry is None:
                continue
            user_id, entered_at = owner_and_entry
            candidate = (row.score, entered_at, str(row.policy_version_id), row.policy_version_id)
            current_best = best_by_user.get(user_id)
            if current_best is None or candidate > current_best:
                best_by_user[user_id] = candidate

        visible_ids.update(policy_version_id for _, _, _, policy_version_id in best_by_user.values())
        return visible_ids

    @with_db
    async def get_visible_policy_version_ids(self, pool_name: str | None = None) -> set[UUID]:
        leaderboard_rows = await super().get_leaderboard_with_stats(pool_name=pool_name)
        return await self._get_freeplay_policy_display_ids_from_rows(leaderboard_rows)

    @with_db
    async def get_leaderboard_with_stats(self, pool_name: str | None = None) -> list[LeaderboardStatsRow]:
        leaderboard_rows = await super().get_leaderboard_with_stats(pool_name=pool_name)
        if not leaderboard_rows:
            return []

        visible_ids = await self._get_freeplay_policy_display_ids_from_rows(leaderboard_rows)
        return [row for row in leaderboard_rows if row.policy_version_id in visible_ids]

    def get_new_submission_membership_changes(self, policy_version_id: UUID) -> list[MembershipChangeRequest]:
        return [
            MembershipChangeRequest(
                pool_name="qualifying",
                policy_version_id=policy_version_id,
                action=MembershipAction.add,
                notes="User submission",
            )
        ]

    async def get_membership_changes(self, pools: dict[str, Pool]) -> list[MembershipChangeRequest]:
        if "qualifying" not in pools or "competition" not in pools:
            return []

        qualifying_pool = pools["qualifying"]
        competition_pool = pools["competition"]
        qualifying_referee: SelfPlayReferee = self.referees["qualifying"]  # type: ignore[assignment]
        matches_required = qualifying_referee.matches_per_player

        stats = await self._get_qualifying_stats(qualifying_pool.id)
        existing_in_competition = competition_pool.active_member_ids

        changes: list[MembershipChangeRequest] = []
        for player in qualifying_pool.active_players:
            pv_id = player.policy_version_id
            avg_score, completed, failed = stats.get(player.id, (None, 0, 0))

            if completed < matches_required:
                if failed >= MAX_FAILED_ATTEMPTS:
                    changes.append(
                        MembershipChangeRequest(
                            pool_name="qualifying",
                            policy_version_id=pv_id,
                            action=MembershipAction.remove,
                            notes=f"Exhausted retry attempts ({MAX_FAILED_ATTEMPTS} failures)",
                        )
                    )
                    logger.info(f"Retiring {pv_id}: exhausted {MAX_FAILED_ATTEMPTS} retries")
                continue

            if avg_score is not None and avg_score >= self.promotion_min_score:
                if pv_id not in existing_in_competition:
                    changes.append(
                        MembershipChangeRequest(
                            pool_name="competition",
                            policy_version_id=pv_id,
                            action=MembershipAction.add,
                            notes=f"Promoted: avg_score={avg_score:.3f} >= {self.promotion_min_score}",
                        )
                    )
                changes.append(
                    MembershipChangeRequest(
                        pool_name="qualifying",
                        policy_version_id=pv_id,
                        action=MembershipAction.remove,
                        notes=f"Graduated to competition: avg_score={avg_score:.3f}",
                    )
                )
                logger.info(f"Graduating {pv_id}: avg_score={avg_score:.3f}")
            else:
                avg_str = f"{avg_score:.3f}" if avg_score is not None else "None"
                changes.append(
                    MembershipChangeRequest(
                        pool_name="qualifying",
                        policy_version_id=pv_id,
                        action=MembershipAction.remove,
                        notes=f"Score below threshold: avg_score={avg_str} < {self.promotion_min_score}",
                    )
                )
                logger.info(f"Retiring {pv_id}: avg_score={avg_str} < {self.promotion_min_score}")

        return changes

    async def _get_qualifying_stats(self, pool_id: UUID) -> dict[UUID, tuple[float | None, int, int]]:
        """Get (avg_score, completed_count, failed_count) for each pool_player in pool."""
        session = get_db()

        is_completed = col(Match.status) == MatchStatus.completed
        is_failed = col(Match.status) == MatchStatus.failed
        result = await session.execute(
            select(
                col(MatchPlayer.pool_player_id).label("pp_id"),
                func.avg(MatchPlayer.score).filter(is_completed).label("avg_score"),
                func.count().filter(is_completed, col(MatchPlayer.score).is_not(None)).label("completed"),
                func.count().filter(is_failed).label("failed"),
            )
            .join(MatchPlayer.match)
            .join(MatchPlayer.pool_player)
            .where(PoolPlayer.pool_id == pool_id)
            .where(col(Match.status).in_([MatchStatus.completed, MatchStatus.failed]))
            .group_by(col(MatchPlayer.pool_player_id))
        )
        return {
            row.pp_id: (
                float(row.avg_score) if row.avg_score is not None else None,
                row.completed or 0,
                row.failed or 0,
            )
            for row in result.all()
        }
