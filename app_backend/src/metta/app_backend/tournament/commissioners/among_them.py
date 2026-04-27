"""Among Them (BitWorld) tournament commissioner."""

from __future__ import annotations

from uuid import UUID

from metta.app_backend.models.tournament import MembershipAction, Pool
from metta.app_backend.tournament.commissioners.base import CommissionerBase, MembershipChangeRequest
from metta.app_backend.tournament.referees.bitworld import BitWorldSelfPlayReferee
from metta.common.compat_version import get_compat_version


class AmongThemCommissioner(CommissionerBase):
    season_name = "among-them"
    display_name = "Among Them"
    leaderboard_pool = "freeplay"
    entry_pool = "freeplay"
    referees = {
        "freeplay": BitWorldSelfPlayReferee(),
    }
    summary = "Among Them (BitWorld) — social deduction self-play"
    initial_compat_version = get_compat_version()

    def get_new_submission_membership_changes(self, policy_version_id: UUID) -> list[MembershipChangeRequest]:
        return [
            MembershipChangeRequest(
                pool_name="freeplay",
                policy_version_id=policy_version_id,
                action=MembershipAction.add,
                notes="User submission",
            )
        ]

    async def get_membership_changes(self, pools: dict[str, Pool]) -> list[MembershipChangeRequest]:
        return []
