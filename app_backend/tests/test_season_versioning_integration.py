import pytest
from sqlmodel import select

from metta.app_backend.database import db_session
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import Pool, PoolPlayer, Season
from metta.app_backend.tournament.commissioners.base import CommissionerBase
from metta.app_backend.tournament.commissioners.teams.config import (
    PolicyEvalStage,
    SampleStage,
    ScoreStage,
    TeamEvalStage,
    TeamTournamentConfig,
)
from metta.app_backend.tournament.scripts.roll_season import roll_season_version
from metta.app_backend.tournament.season_resolver import get_or_create_season, resolve_season


def _test_team_config(top_k: int) -> dict[str, object]:
    return TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=1),
            SampleStage(team_size=8, num_teams=32),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=top_k),
        ]
    ).model_dump(mode="json")


class AutoRollingSeedCommissioner(CommissionerBase):
    season_name = "auto-rolling-seed-test"
    display_name = "Auto Rolling Seed Test"
    entry_pool = "entry"
    leaderboard_pool = "score"
    summary = ""

    @classmethod
    def get_initial_season_fields(cls) -> dict[str, object]:
        return {
            "team_tournament_config": TeamTournamentConfig(
                auto_roll_hour_utc=0,
                stages=[
                    PolicyEvalStage(policies_per_team=1),
                    SampleStage(team_size=8, num_teams=32),
                    TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
                    ScoreStage(top_k=1),
                ],
            ).model_dump(mode="json")
        }

    def get_new_submission_membership_changes(self, policy_version_id):  # type: ignore[override]
        return []

    async def get_membership_changes(self, pools):  # type: ignore[override]
        return []


@pytest.mark.asyncio
async def test_season_compat_version_nullable(stats_repo: str) -> None:  # noqa: ARG001
    async with db_session() as session:
        season = Season(name="test-compat", canonical=True, compat_version="0.4")
        session.add(season)
        await session.flush()
        result = await session.execute(select(Season).where(Season.name == "test-compat"))
        s = result.scalar_one()
        assert s.compat_version == "0.4"


@pytest.mark.asyncio
async def test_season_compat_version_null_default(stats_repo: str) -> None:  # noqa: ARG001
    async with db_session() as session:
        season = Season(name="test-no-compat", canonical=True)
        session.add(season)
        await session.flush()
        result = await session.execute(select(Season).where(Season.name == "test-no-compat"))
        s = result.scalar_one()
        assert s.compat_version is None


@pytest.mark.asyncio
async def test_freeplay_roll_copies_pools_no_migration(stats_repo: str) -> None:  # noqa: ARG001
    async with db_session() as session:
        season_v1 = Season(name="freeplay-roll-test", version=1, canonical=True)
        session.add(season_v1)
        await session.flush()

        qualifying = Pool(season_id=season_v1.id, name="qualifying")
        competition = Pool(season_id=season_v1.id, name="competition")
        session.add(qualifying)
        session.add(competition)
        await session.flush()

        policy_a = Policy(name="policy-a-freeplay", user_id="test-user")
        session.add(policy_a)
        await session.flush()
        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        session.add(pv_a)
        await session.flush()
        session.add(PoolPlayer(pool_id=qualifying.id, policy_version_id=pv_a.id, retired=False))

        season_v1_id = season_v1.id

    async with db_session() as session:
        season_v2 = await roll_season_version(session, "freeplay-roll-test")
        assert season_v2.version == 2
        assert season_v2.canonical is True
        season_v2_id = season_v2.id

    async with db_session() as session:
        old = (await session.execute(select(Season).where(Season.id == season_v1_id))).scalar_one()
        assert old.disabled_at is not None
        assert old.canonical is False

    async with db_session() as session:
        assert (await resolve_season(session, "freeplay-roll-test")).id == season_v2_id  # type: ignore[union-attr]
        assert (await resolve_season(session, "freeplay-roll-test", version=1)).id == season_v1_id  # type: ignore[union-attr]

    async with db_session() as session:
        new_pools = (await session.execute(select(Pool).where(Pool.season_id == season_v2_id))).scalars().all()
        pool_names = {p.name for p in new_pools}
        assert pool_names == {"qualifying", "competition"}

        for pool in new_pools:
            players = (await session.execute(select(PoolPlayer).where(PoolPlayer.pool_id == pool.id))).scalars().all()
            assert len(players) == 0

    async with db_session() as session:
        with pytest.raises(ValueError, match="No canonical season found"):
            await roll_season_version(session, "nonexistent-season")


@pytest.mark.asyncio
async def test_team_roll_migrates_entry_pool_only(stats_repo: str) -> None:  # noqa: ARG001
    async with db_session() as session:
        season_v1 = Season(
            name="team-roll-test",
            version=1,
            canonical=True,
            team_tournament_config=_test_team_config(top_k=1),
        )
        session.add(season_v1)
        await session.flush()

        entry = Pool(season_id=season_v1.id, name="entry")
        stage_1 = Pool(season_id=season_v1.id, name="stage-1")
        session.add_all([entry, stage_1])
        await session.flush()

        policy_a = Policy(name="policy-a-team-roll", user_id="test-user")
        policy_b = Policy(name="policy-b-team-roll", user_id="test-user")
        policy_c = Policy(name="policy-c-team-roll", user_id="test-user")
        session.add_all([policy_a, policy_b, policy_c])
        await session.flush()
        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        pv_c = PolicyVersion(policy_id=policy_c.id, version=1)
        session.add_all([pv_a, pv_b, pv_c])
        await session.flush()

        session.add(PoolPlayer(pool_id=entry.id, policy_version_id=pv_a.id, retired=False))
        session.add(PoolPlayer(pool_id=entry.id, policy_version_id=pv_b.id, retired=True))
        session.add(PoolPlayer(pool_id=stage_1.id, policy_version_id=pv_c.id, retired=False))

        active_entry_ids = {pv_a.id}

    async with db_session() as session:
        season_v2 = await roll_season_version(session, "team-roll-test")
        season_v2_id = season_v2.id

    async with db_session() as session:
        pools = (await session.execute(select(Pool).where(Pool.season_id == season_v2_id))).scalars().all()
        assert len(pools) == 1
        assert pools[0].name == "entry"

        entry_players = (
            (await session.execute(select(PoolPlayer).where(PoolPlayer.pool_id == pools[0].id))).scalars().all()
        )
        assert {p.policy_version_id for p in entry_players} == active_entry_ids


@pytest.mark.asyncio
async def test_roll_season_autostarts_auto_rolling_team_season(stats_repo: str) -> None:  # noqa: ARG001
    season_name = "team-roll-autostart-test"
    source_config = TeamTournamentConfig.model_validate(_test_team_config(top_k=1)).model_copy(
        update={"auto_roll_hour_utc": 0}
    )

    async with db_session() as session:
        season_v1 = Season(
            name=season_name,
            version=1,
            canonical=True,
            team_tournament_config=source_config.model_dump(mode="json"),
        )
        session.add(season_v1)
        await session.flush()
        session.add(Pool(season_id=season_v1.id, name="entry"))

    async with db_session() as session:
        season_v2 = await roll_season_version(session, season_name)
        assert season_v2.started_at is not None


@pytest.mark.asyncio
async def test_get_or_create_season_autostarts_auto_rolling_team_season(stats_repo: str) -> None:  # noqa: ARG001
    async with db_session() as session:
        season = await get_or_create_season(session, AutoRollingSeedCommissioner)
        assert season.started_at is not None


@pytest.mark.asyncio
async def test_roll_season_copies_team_tournament_config_by_default(stats_repo: str) -> None:  # noqa: ARG001
    source_config = _test_team_config(top_k=3)
    season_name = "integration-test-team-config-copy"

    async with db_session() as session:
        season_v1 = Season(
            name=season_name,
            version=1,
            canonical=True,
            team_tournament_config=source_config,
        )
        session.add(season_v1)
        await session.flush()
        session.add(Pool(season_id=season_v1.id, name="entry"))

    async with db_session() as session:
        season_v2 = await roll_season_version(session, season_name)
        assert season_v2.team_tournament_config == source_config


@pytest.mark.asyncio
async def test_roll_season_copies_visibility_flags(stats_repo: str) -> None:  # noqa: ARG001
    season_name = "integration-test-visibility-copy"

    async with db_session() as session:
        season_v1 = Season(
            name=season_name,
            version=1,
            canonical=True,
            public=False,
            hidden=True,
        )
        session.add(season_v1)
        await session.flush()
        session.add(Pool(season_id=season_v1.id, name="qualifying"))

    async with db_session() as session:
        season_v2 = await roll_season_version(session, season_name)
        assert season_v2.public is False
        assert season_v2.hidden is True


@pytest.mark.asyncio
async def test_roll_season_allows_team_tournament_config_override(stats_repo: str) -> None:  # noqa: ARG001
    source_config = _test_team_config(top_k=2)
    override_config = _test_team_config(top_k=7)
    season_name = "integration-test-team-config-override"

    async with db_session() as session:
        season_v1 = Season(
            name=season_name,
            version=1,
            canonical=True,
            team_tournament_config=source_config,
        )
        session.add(season_v1)
        await session.flush()
        session.add(Pool(season_id=season_v1.id, name="entry"))

    async with db_session() as session:
        season_v2 = await roll_season_version(
            session,
            season_name,
            team_tournament_config=override_config,
        )
        assert season_v2.team_tournament_config == override_config
