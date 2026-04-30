import random
from collections.abc import Callable
from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from cogsguard.game.clips.ship import clips_ship_map_names_in_map_config
from sqlmodel import col, func, select

import metta.app_backend.tournament.settings as tournament_settings
from metta.app_backend.database import db_session, get_db
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.models.tournament import (
    Match,
    MatchPlayer,
    MatchStatus,
    MettagridEnvConfig,
    Pool,
    PoolPlayer,
    Season,
    Team,
    TeamPolicyVersion,
)
from metta.app_backend.tournament.commissioners.teams.base import (
    TeamCommissionerBase,
    _weighted_sample_with_replacement,
    sample_teams,
)
from metta.app_backend.tournament.commissioners.teams.config import (
    FractionElim,
    GameEnvGenerator,
    PolicyEvalStage,
    SampleStage,
    ScoreStage,
    TeamEvalStage,
    TeamTournamentConfig,
    ThresholdElim,
)
from metta.app_backend.tournament.commissioners.teams.db_helpers import TeamMembershipChangeRequest
from metta.app_backend.tournament.commissioners.teams.stage_planning import (
    StageBinding,
    _policy_pool,
    _score_pool,
    _team_pool,
)
from metta.app_backend.tournament.referees.base import MatchCountEntry, MatchRequest, RefereeBase
from metta.app_backend.tournament.referees.teams.constants import MAX_FAILED_ATTEMPTS
from metta.app_backend.tournament.referees.teams.policy_stage import (
    PolicyStageReferee,
    _generate_combos,
    make_assignments,
)
from metta.app_backend.tournament.referees.teams.score_stage import ScoreStageReferee
from metta.app_backend.tournament.referees.teams.team_stage import TeamConfig, TeamStageReferee
from mettagrid import MettaGridConfig

GameModel = Callable[[list[UUID], list[int]], dict[UUID, float]]
PAIR_ASSIGNMENTS = make_assignments(8, 2)


def _make_policy_referee(
    *,
    policies_per_team: int = 1,
    matches_per_combo: int = 10,
    num_agents: int = 8,
) -> PolicyStageReferee:
    return PolicyStageReferee(
        stage=PolicyEvalStage(
            policies_per_team=policies_per_team,
            matches_per_combo=matches_per_combo,
        ),
        game=GameEnvGenerator(num_agents=num_agents),
    )


class DryRunTeamCommissioner(TeamCommissionerBase):
    """Commissioner that resolves matches instantly via a synthetic game model."""

    season_name = "teams"
    display_name = "Teams"
    summary = "Test team tournament"
    entry_pool = "entry"
    leaderboard_pool = _score_pool()
    referees = {
        _policy_pool(1): _make_policy_referee(policies_per_team=1),
        leaderboard_pool: ScoreStageReferee(source_team_pool_name=_team_pool(1), top_k=1),
    }
    initial_config = TeamTournamentConfig(
        game=GameEnvGenerator(num_agents=8),
        stages=[
            PolicyEvalStage(policies_per_team=1),
            SampleStage(team_size=8, num_teams=16),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=1),
        ],
    )

    def __init__(self, game_model: GameModel, season_id: UUID):
        super().__init__(season_id=season_id)
        self._game_model = game_model

    async def _create_and_dispatch_match(
        self,
        pool: Pool,
        request: MatchRequest,
    ) -> bool:
        session = get_db()
        pv_result = await session.execute(
            select(PoolPlayer.id, PoolPlayer.policy_version_id).where(col(PoolPlayer.id).in_(request.pool_player_ids))
        )
        pp_to_pv = {row[0]: row[1] for row in pv_result.all()}

        pv_ids = [pp_to_pv[pp_id] for pp_id in request.pool_player_ids]
        scores = self._game_model(pv_ids, request.assignments)

        match = Match(
            pool_id=pool.id,
            assignments=request.assignments,
            team_id=request.team_id,
            status=MatchStatus.completed,
        )
        session.add(match)
        await session.flush()

        for idx, pp_id in enumerate(request.pool_player_ids):
            pv_id = pp_to_pv[pp_id]
            session.add(
                MatchPlayer(
                    match_id=match.id,
                    pool_player_id=pp_id,
                    policy_index=idx,
                    score=scores.get(pv_id, 0.0),
                )
            )
        await session.commit()
        return True

    async def _sync_match_statuses(self) -> bool:
        return False


def _make_dry_run_commissioner(
    *,
    season_name_prefix: str,
    game_model: GameModel | None = None,
    config: TeamTournamentConfig | None = None,
) -> DryRunTeamCommissioner:
    if game_model is None:

        def default_game_model(pv_ids: list[UUID], _assignments: list[int]) -> dict[UUID, float]:
            return dict.fromkeys(set(pv_ids), 1.0)

        game_model = default_game_model

    commissioner = DryRunTeamCommissioner(game_model, season_id=uuid4())
    commissioner.season_name = f"{season_name_prefix}-{uuid4().hex[:8]}"
    if config is not None:
        commissioner.initial_config = config
    return commissioner


def _make_player(pool_id=None) -> PoolPlayer:
    return PoolPlayer(id=uuid4(), pool_id=pool_id or uuid4(), policy_version_id=uuid4())


def _make_team_config(
    *,
    pool_player_ids: list[UUID] | None = None,
    assignments: list[int] | None = None,
) -> TeamConfig:
    return TeamConfig(
        team_id=uuid4(),
        pool_player_ids=pool_player_ids or [uuid4()],
        assignments=assignments or [0] * 8,
    )


def _match_counts_for_ids(
    pool_player_ids: list[UUID],
    assignments: list[int],
    counts: MatchCountEntry,
) -> dict[tuple[tuple[UUID, ...], tuple[int, ...]], MatchCountEntry]:
    return {(tuple(sorted(pool_player_ids)), tuple(assignments)): counts}


async def _create_season(
    session,
    commissioner: DryRunTeamCommissioner,
    *,
    config: TeamTournamentConfig | None = None,
    started_at: datetime | None = None,
) -> Season:
    season_config = config if config is not None else commissioner.initial_config
    season = Season(
        name=commissioner.season_name,
        canonical=True,
        started_at=started_at,
        team_tournament_config=season_config.model_dump(mode="json"),
    )
    session.add(season)
    await session.flush()
    commissioner.season_id = season.id
    return season


async def _create_pool(
    session,
    season_id: UUID,
    name: str,
    *,
    env_config_id: UUID | None = None,
) -> Pool:
    pool = Pool(season_id=season_id, name=name, env_config_id=env_config_id)
    session.add(pool)
    await session.flush()
    return pool


def _assert_json_serializable(requests: list[MatchRequest]) -> None:
    for req in requests:
        req.model_dump()


# -- make_assignments --


@pytest.mark.parametrize(
    ("policies_per_team", "expected"),
    [
        (1, [0] * 8),
        (2, [0, 0, 0, 0, 1, 1, 1, 1]),
        (4, [0, 0, 1, 1, 2, 2, 3, 3]),
        (8, [0, 1, 2, 3, 4, 5, 6, 7]),
    ],
    ids=["solo", "pairs", "quads", "full"],
)
def test_make_assignments_variants(policies_per_team, expected):
    assert make_assignments(8, policies_per_team) == expected


# -- CogsGuardGame --


def test_cogsguard_game_make_env():
    game = GameEnvGenerator(num_agents=8)
    env = game.generate(seed=42)
    assert isinstance(env, MettaGridConfig)
    assert env.game.num_agents == 8


@pytest.mark.parametrize(
    ("env_name", "change_vibe_enabled"),
    [
        ("cogsguard_machina_1_no_clips_8agents", True),
        ("cogsguard_machina_1_no_clips_no_vibes_8agents", False),
    ],
)
def test_no_clips_tournament_envs_disable_clips(env_name: str, change_vibe_enabled: bool) -> None:
    env = GameEnvGenerator(env_name=env_name, num_agents=8).generate(seed=42)
    assert isinstance(env, MettaGridConfig)

    assert not clips_ship_map_names_in_map_config(env.game.map_builder)
    assert not any(name.startswith("clips:ship") for name in env.game.objects)
    assert not any(
        name.startswith("neutral_to_clips") or name.startswith("cogs_to_neutral") for name in env.game.events
    )
    assert not any(mq.tag == "net:clips" for mq in env.game.materialize_queries)
    assert env.game.actions.change_vibe.enabled is change_vibe_enabled


def test_game_registry_rejects_mismatched_num_agents():
    with pytest.raises(ValueError, match="fixed num_agents"):
        GameEnvGenerator(env_name="cogsguard_10agents", num_agents=8)


def test_game_registry_rejects_unknown_env():
    with pytest.raises(ValueError, match="Unknown tournament game"):
        GameEnvGenerator(env_name="not-a-real-game", num_agents=8)


# -- PolicyStageReferee: combo generation --


@pytest.mark.parametrize(
    ("policies_per_team", "expected_combo_count", "expected_assignments"),
    [
        (1, 16, [0] * 8),
        (2, 120, [0, 0, 0, 0, 1, 1, 1, 1]),
        (4, 1820, [0, 0, 1, 1, 2, 2, 3, 3]),
    ],
    ids=["team-size-1", "team-size-2", "team-size-4"],
)
def test_generate_combos_team_size(
    policies_per_team: int,
    expected_combo_count: int,
    expected_assignments: list[int],
):
    player_ids = [uuid4() for _ in range(16)]
    combos = _generate_combos(player_ids, policies_per_team=policies_per_team)
    assert len(combos) == expected_combo_count
    for pp_ids, assignments in combos:
        assert len(pp_ids) == policies_per_team
        assert assignments == expected_assignments


def test_generate_combos_assignments_structure():
    player_ids = [uuid4() for _ in range(4)]

    for policies_per_team in (1, 2, 4):
        combos = _generate_combos(player_ids, policies_per_team=policies_per_team)
        for pp_ids, assignments in combos:
            assert len(assignments) == 8
            assert len(pp_ids) == policies_per_team
            assert set(assignments) == set(range(policies_per_team))


@pytest.mark.parametrize(
    ("policies_per_team", "expected_requests"),
    [
        (1, 4 * 2),  # C(4,1) * 2
        (2, 6 * 2),  # C(4,2) * 2
        (4, 1 * 2),  # C(4,4) * 2
    ],
    ids=["team-size-1", "team-size-2", "team-size-4"],
)
def test_eval_referee_schedules_combos_for_team_size(policies_per_team: int, expected_requests: int):
    players = [_make_player() for _ in range(4)]
    referee = _make_policy_referee(policies_per_team=policies_per_team, matches_per_combo=2)
    requests = referee.get_matches_to_schedule(players, {})
    assert len(requests) == expected_requests


@pytest.mark.parametrize(
    "counts",
    [
        pytest.param(MatchCountEntry(3, 0, 0), id="completed"),
        pytest.param(MatchCountEntry(0, MAX_FAILED_ATTEMPTS, 0), id="failed-out"),
    ],
)
def test_eval_referee_skips_unavailable_combos(counts: MatchCountEntry) -> None:
    players = [_make_player() for _ in range(2)]
    referee = _make_policy_referee(policies_per_team=2, matches_per_combo=3)
    requests = referee.get_matches_to_schedule(
        players,
        _match_counts_for_ids([player.id for player in players], PAIR_ASSIGNMENTS, counts),
    )
    assert requests == []


def test_eval_referee_respects_limit() -> None:
    players = [_make_player() for _ in range(4)]
    referee = _make_policy_referee(policies_per_team=1, matches_per_combo=10)
    assert len(referee.get_matches_to_schedule(players, {}, limit=5)) == 5


def test_eval_referee_produces_serializable_jobs():
    players = [_make_player() for _ in range(3)]
    referee = _make_policy_referee(policies_per_team=1, matches_per_combo=1)
    requests = referee.get_matches_to_schedule(players, {})
    assert len(requests) > 0
    _assert_json_serializable(requests)


def test_eval_referee_env_agent_count():
    referee = _make_policy_referee()
    env = referee.make_env(seed=42)
    assert isinstance(env, MettaGridConfig)
    assert env.game.num_agents == 8


def test_eval_referee_episode_tags_include_team_size():
    players = [_make_player() for _ in range(2)]
    referee = _make_policy_referee(policies_per_team=2, matches_per_combo=1)
    requests = referee.get_matches_to_schedule(players, {})
    assert len(requests) == 1
    assert requests[0].episode_tags.team_size == 2


# -- _sample_teams --


def test_weighted_sample_with_replacement_allows_duplicates():
    policy_id = uuid4()
    sample = _weighted_sample_with_replacement([policy_id], [1.0], 8)
    assert sample == [policy_id] * 8


def test_sample_allows_duplicate_policies_within_team():
    policy_id = uuid4()
    teams = sample_teams({policy_id: 1.0}, team_size=8, num_teams=3, min_teams_per_policy=1)
    assert len(teams) >= 3
    for team in teams:
        assert team == [policy_id] * 8


def test_sample_ensures_min_coverage():
    policy_ids = [uuid4() for _ in range(10)]
    scores = {pid: 1.0 for pid in policy_ids}
    teams = sample_teams(scores, team_size=8, num_teams=20, min_teams_per_policy=5)

    policy_counts: dict = {pid: 0 for pid in policy_ids}
    for team in teams:
        for pid in set(team):
            policy_counts[pid] += 1

    for pid in policy_ids:
        assert policy_counts[pid] >= 5


def test_sample_handles_zero_scores():
    policy_ids = [uuid4() for _ in range(10)]
    scores = {pid: 0.0 for pid in policy_ids}
    teams = sample_teams(scores, team_size=8, num_teams=10, min_teams_per_policy=1)
    assert len(teams) >= 10


def test_sample_rejects_zero_policies():
    with pytest.raises(ValueError):
        sample_teams({}, team_size=8, num_teams=10, min_teams_per_policy=1)


def test_sample_weighted_toward_high_scorers():
    random.seed(42)
    policy_ids = [uuid4() for _ in range(10)]
    scores = {pid: 0.01 for pid in policy_ids}
    top_policy = policy_ids[0]
    scores[top_policy] = 100.0

    teams = sample_teams(scores, team_size=8, num_teams=100, min_teams_per_policy=1)

    top_count = sum(1 for team in teams if top_policy in team)
    assert top_count > 50  # should appear in most teams


# -- TeamStageReferee --


def test_elimination_schedules_for_teams():
    team_cfg = _make_team_config(pool_player_ids=[uuid4(), uuid4()], assignments=PAIR_ASSIGNMENTS)
    referee = TeamStageReferee(matches_per_team=5, teams=[team_cfg], game=GameEnvGenerator())
    requests = referee.get_matches_to_schedule([], {})
    assert len(requests) == 5
    for req in requests:
        assert req.pool_player_ids == team_cfg.pool_player_ids
        assert req.assignments == team_cfg.assignments
        assert req.team_id == team_cfg.team_id


@pytest.mark.parametrize(
    "counts",
    [
        pytest.param(MatchCountEntry(5, 0, 0), id="completed"),
        pytest.param(MatchCountEntry(0, MAX_FAILED_ATTEMPTS, 0), id="failed-out"),
    ],
)
def test_elimination_skips_unavailable_teams(counts: MatchCountEntry) -> None:
    team_cfg = _make_team_config(pool_player_ids=[uuid4(), uuid4()], assignments=PAIR_ASSIGNMENTS)
    referee = TeamStageReferee(matches_per_team=5, teams=[team_cfg], game=GameEnvGenerator())
    requests = referee.get_matches_to_schedule(
        [],
        _match_counts_for_ids(team_cfg.pool_player_ids, team_cfg.assignments, counts),
    )
    assert requests == []


def test_elimination_multiple_teams():
    teams = [_make_team_config() for _ in range(3)]
    referee = TeamStageReferee(matches_per_team=2, teams=teams, game=GameEnvGenerator())
    requests = referee.get_matches_to_schedule([], {})
    assert len(requests) == 6  # 3 teams * 2 matches


@pytest.mark.asyncio
async def test_team_eval_schedules_duplicate_team_compositions_per_team(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-dup",
        config=TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=1, matches_per_combo=1),
                SampleStage(team_size=8, num_teams=2, min_per_policy=1),
                TeamEvalStage(matches_per_team=2, cull_fraction=0.0),
                ScoreStage(top_k=1),
            ],
        ),
    )

    season_id: UUID
    pool_id: UUID

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        season_id = season.id

        env_config = MettagridEnvConfig(
            config_hash=uuid4().hex,
            config={"game": {"map_builder": {"seed": 0}}},
        )
        session.add(env_config)
        await session.flush()

        pool = await _create_pool(session, season.id, "team-round-1", env_config_id=env_config.id)
        pool_id = pool.id

        policy_a = Policy(name=f"dup-policy-a-{uuid4().hex[:8]}", user_id="test")
        policy_b = Policy(name=f"dup-policy-b-{uuid4().hex[:8]}", user_id="test")
        session.add(policy_a)
        session.add(policy_b)
        await session.flush()

        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        session.add(pv_a)
        session.add(pv_b)
        await session.flush()

        session.add(PoolPlayer(pool_id=pool.id, policy_version_id=pv_a.id))
        session.add(PoolPlayer(pool_id=pool.id, policy_version_id=pv_b.id))
        await session.flush()

        for _ in range(2):
            team = Team(pool_id=pool.id)
            session.add(team)
            await session.flush()

            for pos, pv_id in enumerate([pv_a.id] * 4 + [pv_b.id] * 4):
                session.add(TeamPolicyVersion(team_id=team.id, policy_version_id=pv_id, position=pos))

        await session.commit()

    async with db_session() as session:
        season = (await session.execute(select(Season).where(Season.id == season_id))).scalar_one()
        pool = (await session.execute(select(Pool).where(Pool.id == pool_id))).scalar_one()
        pool.env_config = (
            await session.execute(select(MettagridEnvConfig).where(MettagridEnvConfig.id == pool.env_config_id))
        ).scalar_one()
        await commissioner._load_config()

        alive_teams = await commissioner._get_alive_teams(pool.id)
        team_configs = await commissioner._build_team_configs(pool.id, alive_teams)
        scheduled = await commissioner._schedule_team_eval_matches(season, pool, team_configs, matches_per_team=2)
        assert scheduled == 4
        assert await commissioner._all_teams_done(pool.id, alive_teams, matches_per_team=2)

        count_rows = await session.execute(
            select(col(Match.team_id), func.count())
            .where(Match.pool_id == pool.id)
            .where(Match.status == MatchStatus.completed)
            .group_by(col(Match.team_id))
        )
        per_team_counts = {row[0]: row[1] for row in count_rows.all()}
        assert sorted(per_team_counts.values()) == [2, 2]


@pytest.mark.asyncio
async def test_all_teams_done_when_retries_exhausted(stats_repo: str) -> None:  # noqa: ARG001
    fail_cap = 1
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-fail-cap",
        game_model=lambda _pv_ids, _assignments: {},
        config=TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=1, matches_per_combo=1),
                SampleStage(team_size=8, num_teams=1, min_per_policy=1),
                TeamEvalStage(matches_per_team=10, cull_fraction=0.0),
                ScoreStage(top_k=1),
            ],
            max_failed_attempts=fail_cap,
        ),
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        pool = await _create_pool(session, season.id, "team-round-1")

        team = Team(pool_id=pool.id)
        session.add(team)
        await session.flush()

        for _ in range(fail_cap):
            session.add(
                Match(
                    pool_id=pool.id,
                    team_id=team.id,
                    assignments=[0] * 8,
                    status=MatchStatus.failed,
                )
            )

        await session.commit()
        await commissioner._load_config()
        assert await commissioner._all_teams_done(pool.id, [team], matches_per_team=10)


@pytest.mark.asyncio
async def test_schedule_team_eval_matches_uses_configured_failure_cap(stats_repo: str) -> None:  # noqa: ARG001
    fail_cap = 1
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-schedule-fail-cap",
        game_model=lambda _pv_ids, _assignments: {},
    )
    commissioner.initial_config = commissioner.initial_config.model_copy(update={"max_failed_attempts": fail_cap})

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        pool = await _create_pool(session, season.id, "team-round-1")

        policy = Policy(name=f"teams-schedule-policy-{uuid4().hex[:8]}", user_id="test")
        session.add(policy)
        await session.flush()

        policy_version = PolicyVersion(policy_id=policy.id, version=1)
        session.add(policy_version)
        await session.flush()

        pool_player = PoolPlayer(pool_id=pool.id, policy_version_id=policy_version.id)
        session.add(pool_player)
        await session.flush()

        team = Team(pool_id=pool.id)
        session.add(team)
        await session.flush()

        for pos in range(8):
            session.add(TeamPolicyVersion(team_id=team.id, policy_version_id=policy_version.id, position=pos))

        for _ in range(fail_cap):
            session.add(
                Match(
                    pool_id=pool.id,
                    team_id=team.id,
                    assignments=[0] * 8,
                    status=MatchStatus.failed,
                )
            )

        await session.commit()
        await commissioner._load_config()

        alive_teams = await commissioner._get_alive_teams(pool.id)
        team_configs = await commissioner._build_team_configs(pool.id, alive_teams)
        scheduled = await commissioner._schedule_team_eval_matches(season, pool, team_configs, matches_per_team=2)

        completed_matches = (
            await session.execute(
                select(func.count())
                .select_from(Match)
                .where(Match.pool_id == pool.id)
                .where(Match.status == MatchStatus.completed)
            )
        ).scalar_one()

        assert scheduled == 0
        assert completed_matches == 0


@pytest.mark.asyncio
async def test_score_stage_completes_when_team_input_pool_is_empty(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-empty-score-stage",
        game_model=lambda _pv_ids, _assignments: {},
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        await _create_pool(session, season.id, "team-round-1")
        await session.commit()
        await commissioner._load_config()

        bindings = commissioner._stage_bindings()
        team_binding = next(binding for binding in bindings if isinstance(binding.stage, TeamEvalStage))
        score_binding = next(binding for binding in bindings if isinstance(binding.stage, ScoreStage))
        team_stage = team_binding.stage
        score_stage = score_binding.stage
        assert isinstance(team_stage, TeamEvalStage)
        assert isinstance(score_stage, ScoreStage)

        pools = await commissioner._get_pools(season.id)
        changed, complete = await commissioner._run_team_eval_stage(season, pools, team_binding, team_stage)
        assert changed is True
        assert complete is True

        pools = await commissioner._get_pools(season.id)
        changed, complete = await commissioner._run_score_stage(season, pools, score_binding, score_stage)
        assert changed is True
        assert complete is True

        pools = await commissioner._get_pools(season.id)
        changed, complete = await commissioner._run_score_stage(season, pools, score_binding, score_stage)
        assert changed is False
        assert complete is True


@pytest.mark.asyncio
async def test_policy_stage_does_not_wait_for_downstream_minimums(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-policy-downstream",
        game_model=lambda _pv_ids, _assignments: {},
        config=TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=1, matches_per_combo=1, min_policies=1),
                PolicyEvalStage(policies_per_team=1, matches_per_combo=1, min_policies=3),
                SampleStage(team_size=1, num_teams=1, min_per_policy=1),
                TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
                ScoreStage(top_k=1),
            ],
        ),
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner, started_at=datetime.now(timezone.utc))
        stage_1 = await _create_pool(session, season.id, "stage-1")
        stage_2 = await _create_pool(session, season.id, "stage-2")

        policy_a = Policy(name=f"policy-a-{uuid4().hex[:8]}", user_id="test")
        policy_b = Policy(name=f"policy-b-{uuid4().hex[:8]}", user_id="test")
        session.add(policy_a)
        session.add(policy_b)
        await session.flush()

        pv_a = PolicyVersion(policy_id=policy_a.id, version=1)
        pv_b = PolicyVersion(policy_id=policy_b.id, version=1)
        session.add(pv_a)
        session.add(pv_b)
        await session.flush()

        pp_a_stage_1 = PoolPlayer(pool_id=stage_1.id, policy_version_id=pv_a.id)
        pp_b_stage_1 = PoolPlayer(pool_id=stage_1.id, policy_version_id=pv_b.id)
        pp_a_stage_2 = PoolPlayer(pool_id=stage_2.id, policy_version_id=pv_a.id)
        pp_b_stage_2 = PoolPlayer(pool_id=stage_2.id, policy_version_id=pv_b.id)
        session.add(pp_a_stage_1)
        session.add(pp_b_stage_1)
        session.add(pp_a_stage_2)
        session.add(pp_b_stage_2)
        await session.flush()

        for pp in (pp_a_stage_1, pp_b_stage_1):
            match = Match(pool_id=stage_1.id, assignments=[0] * 8, status=MatchStatus.completed)
            session.add(match)
            await session.flush()
            session.add(MatchPlayer(match_id=match.id, pool_player_id=pp.id, policy_index=0, score=1.0))

        await session.commit()
        await commissioner._load_config()

        binding = commissioner._stage_bindings()[0]
        assert isinstance(binding.stage, PolicyEvalStage)

        pools = await commissioner._get_pools(season.id)
        changed, complete = await commissioner._run_policy_eval_stage(season, pools, binding, binding.stage)
        assert changed is False
        assert complete is True
        progress = await commissioner.get_progress()
        assert progress.stage_flow[0].status == "complete"
        assert progress.stage_flow[1].status == "active"


@pytest.mark.asyncio
async def test_policy_stage_skips_eval_and_forwards_when_undersized(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-policy-skip-forward",
        game_model=lambda _pv_ids, _assignments: {},
        config=TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=2, matches_per_combo=1, min_policies=4),
                SampleStage(team_size=1, num_teams=1, min_per_policy=1),
                TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
                ScoreStage(top_k=1),
            ],
        ),
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner, started_at=datetime.now(timezone.utc))
        stage_1 = await _create_pool(session, season.id, "stage-1")

        policies: list[PolicyVersion] = []
        for label in ("a", "b", "c"):
            policy = Policy(name=f"policy-{label}-{uuid4().hex[:8]}", user_id="test")
            session.add(policy)
            await session.flush()
            policy_version = PolicyVersion(policy_id=policy.id, version=1)
            session.add(policy_version)
            await session.flush()
            policies.append(policy_version)
            session.add(PoolPlayer(pool_id=stage_1.id, policy_version_id=policy_version.id))

        await session.commit()
        await commissioner._load_config()

        binding = commissioner._stage_bindings()[0]
        assert isinstance(binding.stage, PolicyEvalStage)

        pools = await commissioner._get_pools(season.id)
        changed, complete = await commissioner._run_policy_eval_stage(season, pools, binding, binding.stage)
        assert changed is True
        assert complete is True

        pools = await commissioner._get_pools(season.id)
        forwarded_pool = pools[binding.output_pool]
        forwarded_players = await commissioner._get_pool_players(forwarded_pool.id)
        assert {player.policy_version_id for player in forwarded_players} == {policy.id for policy in policies}


@pytest.mark.asyncio
async def test_sample_stage_completes_when_policy_input_pool_is_empty(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-empty-sample-stage",
        config=TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=1, matches_per_combo=1),
                SampleStage(team_size=8, num_teams=4, min_per_policy=1),
                TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
                ScoreStage(top_k=1),
            ],
        ),
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        await _create_pool(session, season.id, "sample-1")
        await session.commit()
        await commissioner._load_config()

        bindings = commissioner._stage_bindings()
        sample_binding = next(binding for binding in bindings if isinstance(binding.stage, SampleStage))
        sample_stage = sample_binding.stage
        assert isinstance(sample_stage, SampleStage)

        pools = await commissioner._get_pools(season.id)
        changed, complete = await commissioner._run_sample_stage(season, pools, sample_binding, sample_stage)
        assert changed is True
        assert complete is True

        progress = await commissioner.get_progress()
        assert progress.stage_flow[1].status == "complete"


@pytest.mark.asyncio
async def test_compute_policy_scores_excludes_retired_pool_players(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-score-retired",
        game_model=lambda _pv_ids, _assignments: {},
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        pool = await _create_pool(session, season.id, "stage-3")

        policy_active = Policy(name=f"policy-active-{uuid4().hex[:8]}", user_id="test")
        policy_retired = Policy(name=f"policy-retired-{uuid4().hex[:8]}", user_id="test")
        session.add(policy_active)
        session.add(policy_retired)
        await session.flush()

        pv_active = PolicyVersion(policy_id=policy_active.id, version=1)
        pv_retired = PolicyVersion(policy_id=policy_retired.id, version=1)
        session.add(pv_active)
        session.add(pv_retired)
        await session.flush()

        pp_active = PoolPlayer(pool_id=pool.id, policy_version_id=pv_active.id)
        pp_retired = PoolPlayer(pool_id=pool.id, policy_version_id=pv_retired.id, retired=True)
        session.add(pp_active)
        session.add(pp_retired)
        await session.flush()

        active_match = Match(pool_id=pool.id, assignments=[0] * 8, status=MatchStatus.completed)
        retired_match = Match(pool_id=pool.id, assignments=[0] * 8, status=MatchStatus.completed)
        session.add(active_match)
        session.add(retired_match)
        await session.flush()

        session.add(MatchPlayer(match_id=active_match.id, pool_player_id=pp_active.id, policy_index=0, score=1.0))
        session.add(MatchPlayer(match_id=retired_match.id, pool_player_id=pp_retired.id, policy_index=0, score=99.0))
        await session.commit()

        scores = await commissioner._compute_policy_scores(pool.id)

        assert scores == {pv_active.id: 1.0}


@pytest.mark.asyncio
async def test_sample_stage_excludes_eliminated_policies(stats_repo: str) -> None:  # noqa: ARG001
    """Policies eliminated (but not retired) in a policy eval stage must not appear in sampled teams.

    All three policies are non-retired in the score source pool (so _compute_policy_scores
    returns scores for all three), but only the first two have PoolPlayers in the sample
    pool. The sample stage must restrict sampling to policies present in the team pool.
    """

    config = TeamTournamentConfig(
        game=GameEnvGenerator(num_agents=8),
        stages=[
            PolicyEvalStage(policies_per_team=1, matches_per_combo=1),
            SampleStage(team_size=8, num_teams=4),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=1),
        ],
    )

    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-sample-elim",
        config=config,
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        await commissioner._load_config()

        policy_eval_pool = await _create_pool(session, season.id, "stage-1")
        sample_pool = await _create_pool(session, season.id, "sample-1")

        policies = []
        pvs = []
        for i in range(3):
            p = Policy(name=f"policy-{i}-{uuid4().hex[:8]}", user_id="test")
            session.add(p)
            await session.flush()
            pv = PolicyVersion(policy_id=p.id, version=1)
            session.add(pv)
            await session.flush()
            policies.append(p)
            pvs.append(pv)

        for pv in pvs:
            pp = PoolPlayer(pool_id=policy_eval_pool.id, policy_version_id=pv.id, retired=False)
            session.add(pp)
            await session.flush()
            m = Match(pool_id=policy_eval_pool.id, assignments=[0] * 8, status=MatchStatus.completed)
            session.add(m)
            await session.flush()
            session.add(MatchPlayer(match_id=m.id, pool_player_id=pp.id, policy_index=0, score=1.0))

        for pv in pvs[:2]:
            session.add(PoolPlayer(pool_id=sample_pool.id, policy_version_id=pv.id))

        await session.commit()

        binding = StageBinding(
            index=1,
            stage=config.stages[1],
            display_name="test-sample",
            input_pool="sample-1",
            output_pool="team-round-1",
            score_source_pool="stage-1",
        )

        sample_stage = config.stages[1]
        assert isinstance(sample_stage, SampleStage)
        pools = await commissioner._get_pools(season.id)
        await commissioner._run_sample_stage(season, pools, binding, sample_stage)

        pools = await commissioner._get_pools(season.id)
        team_pool = pools["team-round-1"]
        teams = await commissioner._get_teams(team_pool.id)

        all_pv_ids = {tpv.policy_version_id for team in teams for tpv in team.policy_versions}
        assert pvs[2].id not in all_pv_ids, "Eliminated policy should not appear in any sampled team"


@pytest.mark.asyncio
async def test_advance_policy_stage_excludes_failed_out_policies(stats_repo: str) -> None:  # noqa: ARG001
    fail_cap = 1
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-policy-failout",
        game_model=lambda _pv_ids, _assignments: {},
    )
    commissioner.initial_config = commissioner.initial_config.model_copy(update={"max_failed_attempts": fail_cap})

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        stage_1 = await _create_pool(session, season.id, "stage-1")
        stage_2 = await _create_pool(session, season.id, "stage-2")

        policy_ok = Policy(name=f"policy-ok-{uuid4().hex[:8]}", user_id="test")
        policy_fail = Policy(name=f"policy-fail-{uuid4().hex[:8]}", user_id="test")
        session.add(policy_ok)
        session.add(policy_fail)
        await session.flush()

        pv_ok = PolicyVersion(policy_id=policy_ok.id, version=1)
        pv_fail = PolicyVersion(policy_id=policy_fail.id, version=1)
        session.add(pv_ok)
        session.add(pv_fail)
        await session.flush()

        pp_ok = PoolPlayer(pool_id=stage_1.id, policy_version_id=pv_ok.id)
        pp_fail = PoolPlayer(pool_id=stage_1.id, policy_version_id=pv_fail.id)
        pp_ok_retired_stage_2 = PoolPlayer(pool_id=stage_2.id, policy_version_id=pv_ok.id, retired=True)
        session.add(pp_ok)
        session.add(pp_fail)
        session.add(pp_ok_retired_stage_2)
        await session.flush()

        # Failed-out policy: MAX_FAILED_ATTEMPTS failures and no score.
        for _ in range(fail_cap):
            failed_match = Match(pool_id=stage_1.id, assignments=[0] * 8, status=MatchStatus.failed)
            session.add(failed_match)
            await session.flush()
            session.add(MatchPlayer(match_id=failed_match.id, pool_player_id=pp_fail.id, policy_index=0))

        # Healthy policy: at least one completed scored match.
        completed_match = Match(pool_id=stage_1.id, assignments=[0] * 8, status=MatchStatus.completed)
        session.add(completed_match)
        await session.flush()
        session.add(MatchPlayer(match_id=completed_match.id, pool_player_id=pp_ok.id, policy_index=0, score=1.0))
        await session.commit()
        await commissioner._load_config()

        await commissioner._advance_policy_stage(
            season=season,
            input_pool=stage_1,
            output_pool_name="stage-2",
            stage=PolicyEvalStage(policies_per_team=1, matches_per_combo=10),
            output_pool=stage_2,
        )
        stage_2_pvs = {
            row[0]
            for row in (
                await session.execute(select(PoolPlayer.policy_version_id).where(PoolPlayer.pool_id == stage_2.id))
            ).all()
        }
        stage_2_rows = (
            (
                await session.execute(
                    select(PoolPlayer).where(
                        PoolPlayer.pool_id == stage_2.id,
                        PoolPlayer.policy_version_id == pv_ok.id,
                    )
                )
            )
            .scalars()
            .all()
        )

        assert pv_ok.id in stage_2_pvs
        assert pv_fail.id not in stage_2_pvs
        assert len(stage_2_rows) == 1
        assert stage_2_rows[0].retired is True
        pp_ok_after = await session.get(PoolPlayer, pp_ok.id)
        pp_fail_after = await session.get(PoolPlayer, pp_fail.id)
        assert pp_ok_after is not None
        assert pp_fail_after is not None
        assert pp_ok_after.retired is False
        assert pp_fail_after.retired is True


@pytest.mark.asyncio
async def test_advance_team_stage_excludes_failed_out_teams(stats_repo: str) -> None:  # noqa: ARG001
    fail_cap = 1
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-team-failout",
        game_model=lambda _pv_ids, _assignments: {},
    )
    commissioner.initial_config = commissioner.initial_config.model_copy(update={"max_failed_attempts": fail_cap})

    async with db_session() as session:
        season = await _create_season(session, commissioner)
        round_1 = await _create_pool(session, season.id, "team-round-1")

        policy_ok = Policy(name=f"team-policy-ok-{uuid4().hex[:8]}", user_id="test")
        policy_fail = Policy(name=f"team-policy-fail-{uuid4().hex[:8]}", user_id="test")
        session.add(policy_ok)
        session.add(policy_fail)
        await session.flush()

        pv_ok = PolicyVersion(policy_id=policy_ok.id, version=1)
        pv_fail = PolicyVersion(policy_id=policy_fail.id, version=1)
        session.add(pv_ok)
        session.add(pv_fail)
        await session.flush()

        pp_ok = PoolPlayer(pool_id=round_1.id, policy_version_id=pv_ok.id)
        pp_fail = PoolPlayer(pool_id=round_1.id, policy_version_id=pv_fail.id)
        session.add(pp_ok)
        session.add(pp_fail)
        await session.flush()

        team_ok = Team(pool_id=round_1.id)
        team_fail = Team(pool_id=round_1.id)
        session.add(team_ok)
        session.add(team_fail)
        await session.flush()

        for pos in range(8):
            session.add(TeamPolicyVersion(team_id=team_ok.id, policy_version_id=pv_ok.id, position=pos))
            session.add(TeamPolicyVersion(team_id=team_fail.id, policy_version_id=pv_fail.id, position=pos))
        await session.flush()

        completed_match = Match(
            pool_id=round_1.id,
            team_id=team_ok.id,
            assignments=[0] * 8,
            status=MatchStatus.completed,
        )
        session.add(completed_match)
        await session.flush()
        session.add(MatchPlayer(match_id=completed_match.id, pool_player_id=pp_ok.id, policy_index=0, score=1.0))

        for _ in range(fail_cap):
            session.add(
                Match(
                    pool_id=round_1.id,
                    team_id=team_fail.id,
                    assignments=[0] * 8,
                    status=MatchStatus.failed,
                )
            )

        await session.commit()
        await session.refresh(team_ok)
        await session.refresh(team_fail)
        await commissioner._load_config()

        await commissioner._advance_team_stage(
            season=season,
            input_pool=round_1,
            output_pool_name="team-round-2",
            alive_teams=[team_ok, team_fail],
            cull_fraction=0.0,
        )

        round_2 = (
            await session.execute(select(Pool).where(Pool.season_id == season.id, Pool.name == "team-round-2"))
        ).scalar_one()
        transitioned = (await session.execute(select(Team).where(Team.pool_id == round_2.id))).scalars().all()

        assert len(transitioned) == 1
        assert team_fail.eliminated is True
        assert team_ok.eliminated is False


def test_elimination_respects_limit():
    teams = [_make_team_config() for _ in range(5)]
    referee = TeamStageReferee(matches_per_team=10, teams=teams, game=GameEnvGenerator())
    requests = referee.get_matches_to_schedule([], {}, limit=3)
    assert len(requests) == 3


def test_elimination_produces_serializable_jobs():
    team_cfg = _make_team_config()
    referee = TeamStageReferee(matches_per_team=1, teams=[team_cfg], game=GameEnvGenerator())
    requests = referee.get_matches_to_schedule([], {})
    assert len(requests) == 1
    _assert_json_serializable(requests)


# -- TeamMembershipChangeRequest --


def test_team_membership_change_request_add():
    pv1, pv2 = uuid4(), uuid4()
    change = TeamMembershipChangeRequest(
        pool_name="sample-1-round-1",
        cog_specs=[(pv1, i) for i in range(4)] + [(pv2, i) for i in range(4, 8)],
    )
    assert len(change.cog_specs) == 8
    assert change.parent_team_id is None


def test_team_membership_change_request_with_parent():
    parent_id = uuid4()
    change = TeamMembershipChangeRequest(
        pool_name="sample-1-round-2",
        cog_specs=[(uuid4(), i) for i in range(8)],
        parent_team_id=parent_id,
        notes="Forked from round 1",
    )
    assert change.parent_team_id == parent_id


# -- Team / TeamPolicyVersion model construction --


def test_team_policy_version_creation():
    pv_id = uuid4()
    tpv = TeamPolicyVersion(team_id=uuid4(), policy_version_id=pv_id, position=0)
    assert tpv.policy_version_id == pv_id
    assert tpv.position == 0


def test_team_policy_version_positions():
    pool_id = uuid4()
    team = Team(pool_id=pool_id)
    assert team.eliminated is False
    assert team.score is None

    pv_ids = [uuid4() for _ in range(8)]
    team_policy_versions = [
        TeamPolicyVersion(team_id=team.id, policy_version_id=pv_id, position=i) for i, pv_id in enumerate(pv_ids)
    ]
    assert len(team_policy_versions) == 8
    assert [tpv.position for tpv in team_policy_versions] == list(range(8))


# -- Config types --


DEFAULT_TEST_CONFIG = TeamTournamentConfig(
    game=GameEnvGenerator(num_agents=8),
    stages=[
        PolicyEvalStage(policies_per_team=1, elim=ThresholdElim(min_score=0.01)),
        PolicyEvalStage(policies_per_team=2, elim=FractionElim(fraction=0.25)),
        PolicyEvalStage(policies_per_team=4),
        SampleStage(team_size=8, num_teams=1000),
        TeamEvalStage(matches_per_team=10, cull_fraction=0.5),
        TeamEvalStage(matches_per_team=10, cull_fraction=0.5),
        TeamEvalStage(matches_per_team=10, cull_fraction=0.0),
        ScoreStage(top_k=10),
    ],
)


def test_config_eval_stages():
    config = DEFAULT_TEST_CONFIG
    assert len(config.policy_eval_stages) == 3
    assert config.policy_eval_stages[0].policies_per_team == 1
    assert isinstance(config.policy_eval_stages[0].elim, ThresholdElim)
    assert config.policy_eval_stages[1].policies_per_team == 2
    assert isinstance(config.policy_eval_stages[1].elim, FractionElim)
    assert config.policy_eval_stages[2].policies_per_team == 4
    assert config.policy_eval_stages[2].elim is None


def test_config_min_teams_per_policy_override():
    config = TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=1),
            SampleStage(team_size=8, num_teams=100, min_per_policy=20),
            TeamEvalStage(matches_per_team=10, cull_fraction=0.0),
            ScoreStage(top_k=10),
        ],
    )
    assert config.min_teams_per_policy == 20


def test_config_legacy_snapshot_defaults_failed_attempt_cap():
    legacy_snapshot = {
        "game": {"kind": "cogsguard", "num_agents": 8},
        "stages": [
            {"kind": "policy_eval", "policies_per_team": 1},
            {"kind": "sample_teams", "team_size": 8, "num_teams": 100},
            {"kind": "team_eval", "matches_per_team": 10, "cull_fraction": 0.0},
            {"kind": "score_policies", "top_k": 10},
        ],
        "max_outstanding_matches": 20,
    }

    config = TeamTournamentConfig.model_validate(legacy_snapshot)
    assert config.max_failed_attempts == MAX_FAILED_ATTEMPTS


def test_config_validates_num_agents_divisibility():
    with pytest.raises(ValueError, match="divisible"):
        TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=3),
                SampleStage(team_size=8, num_teams=10),
                TeamEvalStage(matches_per_team=10, cull_fraction=0.0),
                ScoreStage(top_k=10),
            ],
        )


def test_config_validates_team_formation_divisibility():
    with pytest.raises(ValueError, match="divisible"):
        TeamTournamentConfig(
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=1),
                SampleStage(team_size=3, num_teams=10),
                TeamEvalStage(matches_per_team=10, cull_fraction=0.0),
                ScoreStage(top_k=10),
            ],
        )


@pytest.mark.asyncio
async def test_get_progress_uses_season_config_snapshot(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-progress-config",
    )

    season_config = TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=2),
            SampleStage(team_size=8, num_teams=24),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=2),
        ],
    )
    commissioner.initial_config = TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=4),
            SampleStage(team_size=8, num_teams=24),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.5),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=9),
        ],
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner, config=season_config)
        season_id = season.id
        await _create_pool(session, season_id, "stage-1")

    progress = await commissioner.get_progress()
    assert len(progress.stage_flow) == len(season_config.stages)
    assert progress.stage_flow[0].kind == "policy_eval"
    assert progress.stage_flow[0].name == "Play-ins: two-player"
    assert progress.stage_flow[2].name == "Playoffs: eight-player"
    assert progress.stage_flow[-1].kind == "score_policies"


@pytest.mark.asyncio
async def test_run_cycle_uses_season_config_snapshot(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-cycle-config",
    )

    season_config = TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=2),
            SampleStage(team_size=8, num_teams=16),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=2),
        ],
    )
    commissioner.initial_config = TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=4),
            SampleStage(team_size=8, num_teams=16),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=2),
        ],
    )

    async with db_session() as session:
        await _create_season(session, commissioner, config=season_config)

    captured: dict[str, int] = {}

    async def fake_ensure_pools_exist(season: Season, referees: dict[str, RefereeBase]) -> dict[str, Pool]:  # type: ignore[unused-arg]
        stage1_referee = referees[_policy_pool(1)]
        assert isinstance(stage1_referee, PolicyStageReferee)
        captured["policies_per_team"] = stage1_referee.policies_per_team
        return {}

    commissioner._sync_match_statuses = AsyncMock(return_value=False)
    commissioner._ensure_pools_exist = fake_ensure_pools_exist
    commissioner._run_stage = AsyncMock(return_value=(False, False))

    changed = await commissioner._run_cycle()
    assert changed is False
    assert captured["policies_per_team"] == 2


@pytest.mark.asyncio
async def test_auto_rolling_season_autostarts_on_cycle(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-auto-start",
        config=TeamTournamentConfig(
            auto_roll_hour_utc=0,
            game=GameEnvGenerator(num_agents=8),
            stages=[
                PolicyEvalStage(policies_per_team=1),
                SampleStage(team_size=8, num_teams=16),
                TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
                ScoreStage(top_k=1),
            ],
        ),
    )

    async with db_session() as session:
        season = await _create_season(session, commissioner, started_at=None)
        season_id = season.id

    changed = await commissioner._run_cycle()
    assert changed is True

    async with db_session() as session:
        season = (await session.execute(select(Season).where(Season.id == season_id))).scalar_one()
        assert season.started_at is not None


@pytest.mark.asyncio
async def test_migrate_entry_to_stage1_skipped_after_stage1_complete(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(season_name_prefix="teams-entry-post-complete")

    async with db_session() as session:
        season = await _create_season(session, commissioner, started_at=datetime.now(timezone.utc))
        entry_pool = await _create_pool(session, season.id, commissioner.entry_pool)
        stage1_pool = await _create_pool(session, season.id, _policy_pool(1))
        # Creating sample-1 marks stage-1 as complete (its output_pool exists).
        await _create_pool(session, season.id, "sample-1")

        policy = Policy(name=f"late-entry-{uuid4().hex[:8]}", user_id="test")
        session.add(policy)
        await session.flush()
        pv = PolicyVersion(policy_id=policy.id, version=1)
        session.add(pv)
        await session.flush()
        session.add(PoolPlayer(pool_id=entry_pool.id, policy_version_id=pv.id))
        await session.commit()
        season_id = season.id
        stage1_id = stage1_pool.id

    async with db_session():
        await commissioner._load_config()
        pools = await commissioner._get_pools(season_id)
        migrated = await commissioner._migrate_entry_to_stage1(
            (await get_db().execute(select(Season).where(Season.id == season_id))).scalar_one(),
            pools,
        )

    assert migrated is False

    async with db_session() as session:
        stage1_members = (
            (await session.execute(select(PoolPlayer).where(PoolPlayer.pool_id == stage1_id))).scalars().all()
        )
    assert stage1_members == []


@pytest.mark.asyncio
async def test_get_progress_errors_when_season_team_config_missing(stats_repo: str) -> None:  # noqa: ARG001
    commissioner = _make_dry_run_commissioner(
        season_name_prefix="teams-progress-backfill",
    )
    commissioner.initial_config = TeamTournamentConfig(
        stages=[
            PolicyEvalStage(policies_per_team=1),
            SampleStage(team_size=8, num_teams=16),
            TeamEvalStage(matches_per_team=1, cull_fraction=0.0),
            ScoreStage(top_k=3),
        ],
    )

    async with db_session() as session:
        season = Season(name=commissioner.season_name, canonical=True, team_tournament_config=None)
        session.add(season)
        await session.flush()
        season_id = season.id
        commissioner.season_id = season.id
        await _create_pool(session, season_id, "stage-1")

    with pytest.raises(ValueError, match="missing team_tournament_config"):
        await commissioner.get_progress()


# -- Integration test: full tournament dry run --


@pytest.mark.asyncio
async def test_full_tournament_dry_run(stats_repo: str, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    random.seed(42)
    monkeypatch.setattr(tournament_settings, "MAX_OUTSTANDING_MATCHES_PER_SEASON", 10000)

    policy_skills: dict[UUID, float] = {}

    def game_model(pv_ids: list[UUID], _assignments: list[int]) -> dict[UUID, float]:
        return {pv_id: policy_skills.get(pv_id, 0.0) for pv_id in set(pv_ids)}

    commissioner = DryRunTeamCommissioner(game_model, season_id=uuid4())
    commissioner.initial_config = TeamTournamentConfig(
        game=GameEnvGenerator(num_agents=8),
        stages=[
            PolicyEvalStage(policies_per_team=1, matches_per_combo=1, elim=ThresholdElim(min_score=0.01)),
            PolicyEvalStage(policies_per_team=2, matches_per_combo=1, elim=FractionElim(fraction=0.1)),
            PolicyEvalStage(policies_per_team=4, matches_per_combo=1),
            SampleStage(team_size=4, num_teams=20, min_per_policy=3),
            TeamEvalStage(matches_per_team=2, cull_fraction=0.5),
            TeamEvalStage(matches_per_team=2, cull_fraction=0.0),
            ScoreStage(top_k=3),
        ],
    )

    skills = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1]
    pv_by_skill: dict[float, UUID] = {}
    season_id: UUID

    async with db_session() as session:
        from datetime import datetime, timezone  # noqa: PLC0415

        season = await _create_season(session, commissioner, started_at=datetime.now(timezone.utc))
        season_id = season.id
        pool = await _create_pool(session, season.id, "stage-1")

        for i, skill in enumerate(skills):
            policy = Policy(name=f"policy-{i}-{uuid4().hex[:8]}", user_id="test")
            session.add(policy)
            await session.flush()

            pv = PolicyVersion(policy_id=policy.id, version=1)
            session.add(pv)
            await session.flush()

            session.add(PoolPlayer(pool_id=pool.id, policy_version_id=pv.id))
            policy_skills[pv.id] = skill
            pv_by_skill[skill] = pv.id

    # Run the tournament to completion
    for _ in range(100):
        changed = await commissioner._run_cycle()

        async with db_session():
            pools = await commissioner._get_pools(season_id)

        if "policy-scores-1" in pools and not changed:
            break
    else:
        pytest.fail("Tournament did not complete within 100 cycles")

    # --- Elimination dynamics ---
    async with db_session() as session:
        pools_result = await session.execute(select(Pool).join(Pool.season).where(Season.name == "teams"))  # pyright: ignore[reportArgumentType]
        pools_map = {p.name: p for p in pools_result.scalars().all() if p.name}

        # Zero-skill policy eliminated after stage 1
        stage_2_pvs = set(
            (
                await session.execute(
                    select(PoolPlayer.policy_version_id).where(PoolPlayer.pool_id == pools_map["stage-2"].id)
                )
            )
            .scalars()
            .all()
        )
        assert pv_by_skill[0.0] not in stage_2_pvs
        assert pv_by_skill[1.1] in stage_2_pvs

        # Progressive narrowing: stage-1 > stage-2 > sample-1
        stage_1_pvs = set(
            (
                await session.execute(
                    select(PoolPlayer.policy_version_id).where(PoolPlayer.pool_id == pools_map["stage-1"].id)
                )
            )
            .scalars()
            .all()
        )
        sample_1_pvs = set(
            (
                await session.execute(
                    select(PoolPlayer.policy_version_id).where(PoolPlayer.pool_id == pools_map["sample-1"].id)
                )
            )
            .scalars()
            .all()
        )
        assert len(stage_1_pvs) > len(stage_2_pvs) >= len(sample_1_pvs) >= 8
        assert pv_by_skill[1.1] in sample_1_pvs

        # --- Team rounds structure ---
        tr1 = pools_map.get("team-round-1")
        assert tr1 is not None
        teams_r1 = list((await session.execute(select(Team).where(Team.pool_id == tr1.id))).scalars().all())
        assert len(teams_r1) >= 20

        tr2 = pools_map.get("team-round-2")
        assert tr2 is not None
        teams_r2 = list((await session.execute(select(Team).where(Team.pool_id == tr2.id))).scalars().all())
        assert len(teams_r2) < len(teams_r1)  # Culling reduced team count

        tr3 = pools_map.get("team-round-3")
        assert tr3 is not None
        teams_r3 = list((await session.execute(select(Team).where(Team.pool_id == tr3.id))).scalars().all())
        assert len(teams_r3) == len(teams_r2)

        # --- Final scores ---
        final_scores = await commissioner._compute_final_scores(pools_map)
        assert len(final_scores) > 0

        # Top-skill policy should have a better (lower) score than bottom survivors
        surviving_skills = sorted(s for s in pv_by_skill if pv_by_skill[s] in sample_1_pvs)
        top_pv = pv_by_skill[max(surviving_skills)]
        bottom_pv = pv_by_skill[min(surviving_skills)]
        if top_pv in final_scores and bottom_pv in final_scores:
            assert final_scores[top_pv] <= final_scores[bottom_pv]
