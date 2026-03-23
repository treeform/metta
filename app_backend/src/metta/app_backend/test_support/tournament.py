from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from metta.app_backend.models.tournament import Pool, Season
from metta.app_backend.tournament.commissioners.base import CommissionerBase, MembershipChangeRequest
from metta.app_backend.tournament.referees.base import RefereeBase


class StubCommissioner(CommissionerBase):
    season_name = "test-season"
    display_name = "Test Season"
    referees: dict[str, RefereeBase] = {}
    leaderboard_pool = None  # type: ignore[assignment]
    entry_pool = None  # type: ignore[assignment]

    def get_new_submission_membership_changes(self, policy_version_id: UUID) -> list[MembershipChangeRequest]:
        return []

    async def get_membership_changes(self, pools: dict[str, Pool]) -> list[MembershipChangeRequest]:
        return []


def make_db_session_context(session: Any | None = None):
    @asynccontextmanager
    async def _db_session(*_: Any, **__: Any):
        yield session if session is not None else MagicMock()

    return _db_session


def make_season(
    name: str = StubCommissioner.season_name,
    *,
    version: int = 1,
    canonical: bool = True,
    compat_version: str | None = None,
    disabled_at: datetime | None = None,
    public: bool = True,
) -> Season:
    return Season(
        id=uuid4(),
        name=name,
        version=version,
        canonical=canonical,
        compat_version=compat_version,
        disabled_at=disabled_at,
        public=public,
    )
