from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from metta.app_backend.models.tournament import Season
from metta.app_backend.test_support.tournament import make_db_session_context, make_season
from metta.app_backend.tournament.cli import _seed_missing_seasons, _supervisor_loop

MODULE = "metta.app_backend.tournament.cli"


class _StopLoop(Exception):
    pass


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("season_name", "expect_build"),
    [("beta", True), ("unknown", False)],
)
async def test_supervisor_builds_only_registered_seasons(season_name: str, expect_build: bool) -> None:
    season = make_season(season_name)
    mock_commissioner = MagicMock()
    mock_commissioner.run = AsyncMock(return_value=None)

    async def fake_sleep(_):
        raise _StopLoop

    with (
        patch(f"{MODULE}._seed_missing_seasons", new_callable=AsyncMock),
        patch(f"{MODULE}.db_session", make_db_session_context()),
        patch(f"{MODULE}._query_live_seasons", new_callable=AsyncMock, return_value=[season]) as mock_query,
        patch(f"{MODULE}.SEASONS", {"beta": MagicMock()}),
        patch(f"{MODULE}.build_commissioner", new_callable=AsyncMock, return_value=mock_commissioner) as mock_build,
        patch(f"{MODULE}.asyncio.sleep", side_effect=fake_sleep),
    ):
        with pytest.raises(_StopLoop):
            await _supervisor_loop()

    mock_query.assert_called_once()
    if expect_build:
        mock_build.assert_called_once_with("beta", season_id=season.id)
        mock_commissioner.run.assert_called_once()
    else:
        mock_build.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("first_run_cancelled", [False, True])
async def test_supervisor_restarts_finished_commissioners(first_run_cancelled: bool) -> None:
    season = make_season("beta")
    iteration = 0
    real_sleep = asyncio.sleep

    async def fake_sleep(_):
        nonlocal iteration
        await real_sleep(0)
        iteration += 1
        if iteration >= 2:
            raise _StopLoop

    build_count = 0

    async def fake_build(name: str, *, season_id) -> MagicMock:
        nonlocal build_count
        build_count += 1
        comm = MagicMock()
        if first_run_cancelled and build_count == 1:
            comm.run = AsyncMock(side_effect=asyncio.CancelledError)
        else:
            comm.run = AsyncMock(return_value=None)
        return comm

    with (
        patch(f"{MODULE}._seed_missing_seasons", new_callable=AsyncMock),
        patch(f"{MODULE}.db_session", make_db_session_context()),
        patch(f"{MODULE}._query_live_seasons", new_callable=AsyncMock, return_value=[season]),
        patch(f"{MODULE}.SEASONS", {"beta": MagicMock()}),
        patch(f"{MODULE}.build_commissioner", side_effect=fake_build),
        patch(f"{MODULE}.asyncio.sleep", side_effect=fake_sleep),
    ):
        with pytest.raises(_StopLoop):
            await _supervisor_loop()

        assert build_count == 2


@pytest.mark.asyncio
async def test_seed_missing_seasons_creates_absent_rows():
    mock_cls = MagicMock()
    mock_cls.season_name = "beta"
    mock_cls.initial_compat_version = "42"
    mock_cls.get_initial_season_fields.return_value = {}

    created_seasons: list[Season] = []
    mock_session = MagicMock(spec=AsyncSession)

    async def fake_execute(stmt):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        return result

    mock_session.execute = AsyncMock(side_effect=fake_execute)
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()

    def capture_add(obj):
        if isinstance(obj, Season):
            created_seasons.append(obj)

    mock_session.add = capture_add

    with (
        patch(f"{MODULE}.db_session", make_db_session_context(mock_session)),
        patch(f"{MODULE}.SEASONS", {"beta": mock_cls}),
    ):
        await _seed_missing_seasons()

    assert len(created_seasons) == 1
    assert created_seasons[0].name == "beta"
    assert created_seasons[0].canonical is True
    assert created_seasons[0].compat_version == "42"
