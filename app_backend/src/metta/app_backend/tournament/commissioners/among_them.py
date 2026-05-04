from uuid import UUID

from metta.app_backend.models.tournament import MembershipAction, Pool
from metta.app_backend.tournament.commissioners.base import CommissionerBase, MembershipChangeRequest
from metta.app_backend.tournament.referees.bitworld import BitWorldSelfPlayReferee


class AmongThemCommissioner(CommissionerBase):
    season_name = "among-them"
    display_name = "Among Them"
    entry_pool = "competition"
    leaderboard_pool = "competition"
    initial_compat_version = "0.26"
    referees = {
        "competition": BitWorldSelfPlayReferee(),
    }
    summary = "Among Them freeplay: policies compete in 8-player BitWorld matches scored by role win rate"

    def get_new_submission_membership_changes(self, policy_version_id: UUID) -> list[MembershipChangeRequest]:
        return [
            MembershipChangeRequest(
                pool_name=self.entry_pool,
                policy_version_id=policy_version_id,
                action=MembershipAction.add,
                notes="User submission",
            )
        ]

    async def get_membership_changes(self, pools: dict[str, Pool]) -> list[MembershipChangeRequest]:
        return []
