from typing import cast
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from metta.app_backend.models.tournament import Season
from metta.app_backend.routes import tournament_routes
from metta.app_backend.test_support.tournament import StubCommissioner, make_season
from metta.app_backend.tournament import registry as tournament_registry
from metta.app_backend.tournament.commissioners.among_them import AmongThemCommissioner
from metta.app_backend.tournament.commissioners.base import CommissionerBase
from metta.app_backend.tournament.commissioners.factory import build_commissioner
from metta.app_backend.tournament.commissioners.teams.beta import BetaTeamsCommissioner
from metta.app_backend.tournament.referees.base import RefereeBase
from metta.common.compat_version import get_compat_version


class _DynamicCommissioner(StubCommissioner):
    season_name = "dynamic-season"
    display_name = "Dynamic Season"
    referees = cast(dict[str, RefereeBase], {"dynamic-pool": object()})
    leaderboard_pool = "dynamic-pool"
    entry_pool = "dynamic-pool"


def test_among_them_seeds_current_compat_version() -> None:
    assert AmongThemCommissioner.initial_compat_version == get_compat_version()


@pytest.mark.asyncio
async def test_build_commissioner_uses_live_registry_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tournament_registry, "SEASONS", {"dynamic-season": _DynamicCommissioner})
    commissioner = await build_commissioner("dynamic-season", season_id=uuid4())
    assert isinstance(commissioner, _DynamicCommissioner)


@pytest.mark.asyncio
async def test_build_commissioner_loads_team_config(monkeypatch: pytest.MonkeyPatch) -> None:
    loaded: list[CommissionerBase] = []

    async def _fake_load_config(self: CommissionerBase) -> None:
        loaded.append(self)

    monkeypatch.setattr(tournament_registry, "SEASONS", {BetaTeamsCommissioner.season_name: BetaTeamsCommissioner})
    monkeypatch.setattr(BetaTeamsCommissioner, "_load_config", _fake_load_config)
    commissioner = await build_commissioner(BetaTeamsCommissioner.season_name, season_id=uuid4())
    assert loaded == [commissioner]


@pytest.mark.asyncio
async def test_resolve_season_uses_live_registry_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    seeded_season = make_season("dynamic-season")
    monkeypatch.setattr(tournament_registry, "SEASONS", {"dynamic-season": _DynamicCommissioner})

    async def _fake_resolve_season(_session: object, _name: str, _version: int | None = None) -> Season:
        return seeded_season

    monkeypatch.setattr(tournament_routes, "resolve_season", _fake_resolve_season)
    season_name, season = await tournament_routes._resolve_season_or_404(
        cast(AsyncSession, object()),
        "dynamic-season",
    )
    assert season_name == "dynamic-season"
    assert season == seeded_season
