from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from metta.app_backend.models.policies import PolicyVersion
from metta.app_backend.models.tournament import PoolPlayer
from metta.app_backend.tournament.commissioners.beta_cvc import BetaCvcCommissioner
from metta.app_backend.tournament.referees.base import MatchCountEntry, MatchRequest
from metta.app_backend.tournament.referees.cogsguard import CogsguardPairingReferee, CogsguardSelfPlayReferee
from metta.app_backend.tournament.referees.cvc import CvcFreeplayReferee
from metta.app_backend.tournament.referees.four_score import FourScoreFreeplayReferee, FourScoreSelfPlayReferee
from metta.app_backend.tournament.referees.freeplay import (
    _latest_version_player_ids,
    _per_player_counts,
)
from metta.app_backend.tournament.referees.pairing import PairingReferee
from metta.app_backend.tournament.referees.selfplay import SelfPlayReferee
from mettagrid import MettaGridConfig


def _make_player(pool_id=None) -> PoolPlayer:
    return PoolPlayer(id=uuid4(), pool_id=pool_id or uuid4(), policy_version_id=uuid4())


def _make_freeplay_player(policy_id: UUID | None = None, version: int = 1, pool_id: UUID | None = None) -> PoolPlayer:
    policy_id = policy_id or uuid4()
    pv = PolicyVersion(id=uuid4(), policy_id=policy_id, version=version)
    pp = PoolPlayer(id=uuid4(), pool_id=pool_id or uuid4(), policy_version_id=pv.id, policy_version=pv)
    return pp


def _assert_match_requests_serializable(requests: list[MatchRequest]) -> None:
    for req in requests:
        req.model_dump()


SELF_PLAY_REFEREES = [SelfPlayReferee(), CogsguardSelfPlayReferee(), FourScoreSelfPlayReferee()]
PAIRING_REFEREES = [PairingReferee(), CogsguardPairingReferee()]
ALL_REFEREES = SELF_PLAY_REFEREES + PAIRING_REFEREES


# -- serialization --


@pytest.mark.parametrize("referee", SELF_PLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_selfplay_schedule_produces_serializable_jobs(referee):
    requests = referee.get_matches_to_schedule([_make_player()], {})
    assert len(requests) > 0
    _assert_match_requests_serializable(requests)


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_schedule_produces_serializable_jobs(referee):
    requests = referee.get_matches_to_schedule([_make_player(), _make_player()], {})
    assert len(requests) > 0
    _assert_match_requests_serializable(requests)


# -- self-play correctness --


@pytest.mark.parametrize("referee", SELF_PLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_selfplay_schedules_correct_count(referee):
    p1, p2 = _make_player(), _make_player()
    requests = referee.get_matches_to_schedule([p1, p2], {})
    assert len(requests) == 2 * referee.matches_per_player
    for req in requests:
        assert len(req.pool_player_ids) == 1
        assert req.assignments == [0] * referee.num_agents


@pytest.mark.parametrize("referee", SELF_PLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_selfplay_skips_completed_players(referee):
    p = _make_player()
    assignments = (0,) * referee.num_agents
    counts = {((p.id,), assignments): MatchCountEntry(referee.matches_per_player, 0, 0)}
    requests = referee.get_matches_to_schedule([p], counts)
    assert len(requests) == 0


@pytest.mark.parametrize("referee", SELF_PLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_selfplay_skips_in_progress_players(referee):
    p = _make_player()
    assignments = (0,) * referee.num_agents
    counts = {((p.id,), assignments): MatchCountEntry(0, 0, 1)}
    requests = referee.get_matches_to_schedule([p], counts)
    assert len(requests) == 0


@pytest.mark.parametrize("referee", SELF_PLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_selfplay_skips_after_max_failures(referee):
    p = _make_player()
    assignments = (0,) * referee.num_agents
    counts = {((p.id,), assignments): MatchCountEntry(0, 3, 0)}
    requests = referee.get_matches_to_schedule([p], counts)
    assert len(requests) == 0


@pytest.mark.parametrize("referee", SELF_PLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_selfplay_tags(referee):
    requests = referee.get_matches_to_schedule([_make_player()], {})
    for req in requests:
        assert req.episode_tags.match_type == "self_play"


# -- pairing correctness --


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_schedules_correct_count(referee):
    p1, p2 = _make_player(), _make_player()
    requests = referee.get_matches_to_schedule([p1, p2], {})
    expected = len(referee.match_configurations) * referee.matches_per_config
    assert len(requests) == expected
    for req in requests:
        assert len(req.pool_player_ids) == 2
        assert len(req.assignments) == referee.num_agents


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_covers_all_configurations(referee):
    p1, p2 = _make_player(), _make_player()
    requests = referee.get_matches_to_schedule([p1, p2], {})
    seen_configs = {tuple(req.assignments) for req in requests}
    expected_configs = {tuple(c) for c in referee.match_configurations}
    assert seen_configs == expected_configs


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_skips_completed_config(referee):
    p1, p2 = _make_player(), _make_player()
    config = referee.match_configurations[0]
    combo = tuple(sorted([p1.id, p2.id]))
    counts = {(combo, tuple(config)): MatchCountEntry(referee.matches_per_config, 0, 0)}
    requests = referee.get_matches_to_schedule([p1, p2], counts)
    remaining_configs = {tuple(req.assignments) for req in requests}
    assert tuple(config) not in remaining_configs


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_skips_in_progress_config(referee):
    p1, p2 = _make_player(), _make_player()
    config = referee.match_configurations[0]
    combo = tuple(sorted([p1.id, p2.id]))
    counts = {(combo, tuple(config)): MatchCountEntry(0, 0, 1)}
    requests = referee.get_matches_to_schedule([p1, p2], counts)
    remaining_configs = {tuple(req.assignments) for req in requests}
    assert tuple(config) not in remaining_configs


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_skips_after_max_failures(referee):
    p1, p2 = _make_player(), _make_player()
    config = referee.match_configurations[0]
    combo = tuple(sorted([p1.id, p2.id]))
    counts = {(combo, tuple(config)): MatchCountEntry(0, 1, 0)}
    requests = referee.get_matches_to_schedule([p1, p2], counts)
    remaining_configs = {tuple(req.assignments) for req in requests}
    assert tuple(config) not in remaining_configs


@pytest.mark.parametrize("referee", PAIRING_REFEREES, ids=lambda r: type(r).__name__)
def test_pairing_tags(referee):
    requests = referee.get_matches_to_schedule([_make_player(), _make_player()], {})
    for req in requests:
        assert req.episode_tags.match_type == "pairing"


# -- env config correctness --


@pytest.mark.parametrize("referee", ALL_REFEREES, ids=lambda r: type(r).__name__)
def test_env_has_correct_agent_count(referee):
    env = referee.make_env(seed=42)
    assert env.game.num_agents == referee.num_agents


def test_beta_cvc_v2_referees_use_8_agent_game():
    commissioner = BetaCvcCommissioner(season_id=uuid4())
    referees = commissioner.get_referees(season_version=2)
    assert referees["qualifying"].env_name == "cogsguard_machina_1_8agents"
    assert referees["qualifying"].num_agents == 8
    assert referees["competition"].env_name == "cogsguard_machina_1_8agents"
    assert referees["competition"].num_agents == 8


def test_cogsguard_referees_default_to_8_agents():
    self_play = CogsguardSelfPlayReferee()
    pairing = CogsguardPairingReferee()

    assert self_play.env_name == "cogsguard_8agents"
    assert self_play.num_agents == 8
    assert pairing.env_name == "cogsguard_8agents"
    assert pairing.num_agents == 8
    assert pairing.match_configurations == [
        [0, 0, 1, 1, 1, 1, 1, 1],
        [0, 0, 0, 0, 0, 0, 1, 1],
        [0, 0, 0, 0, 1, 1, 1, 1],
    ]


# -- freeplay correctness --

FREEPLAY_REFEREES = [CvcFreeplayReferee()]


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_needs_two_players(referee):
    p = _make_freeplay_player()
    assert referee.get_matches_to_schedule([p], {}) == []


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_schedules_within_budget(referee):
    p1 = _make_freeplay_player()
    p2 = _make_freeplay_player()
    requests = referee.get_matches_to_schedule([p1, p2], {})
    assert len(requests) == 2
    for req in requests:
        assert len(req.pool_player_ids) == 2


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_respects_budget(referee):
    p1 = _make_freeplay_player()
    p2 = _make_freeplay_player()
    combo = tuple(sorted([p1.id, p2.id]))
    config = tuple(referee.match_configurations[0])
    counts = {(combo, config): MatchCountEntry(referee.matches_per_player, 0, 0)}
    requests = referee.get_matches_to_schedule([p1, p2], counts)
    all_scheduled_ids = {pid for req in requests for pid in req.pool_player_ids}
    assert p1.id not in all_scheduled_ids and p2.id not in all_scheduled_ids


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_stops_at_budget(referee):
    p1 = _make_freeplay_player()
    p2 = _make_freeplay_player()
    counts = {}
    for i in range(referee.matches_per_player):
        combo = tuple(sorted([p1.id, p2.id]))
        config = tuple(referee.match_configurations[i % len(referee.match_configurations)])
        key = (combo, config)
        prev = counts.get(key, MatchCountEntry.zero())
        counts[key] = MatchCountEntry(prev.completed + 1, 0, 0)
    requests = referee.get_matches_to_schedule([p1, p2], counts)
    p1_requests = [r for r in requests if r.pool_player_ids[0] == p1.id]
    assert len(p1_requests) == 0


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_tags(referee):
    p1 = _make_freeplay_player()
    p2 = _make_freeplay_player()
    requests = referee.get_matches_to_schedule([p1, p2], {})
    for req in requests:
        assert req.episode_tags.match_type == "freeplay"


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_rotates_configs(referee):
    p1 = _make_freeplay_player()
    p2 = _make_freeplay_player()
    configs_seen: set[tuple[int, ...]] = set()
    counts: dict = {}
    for _i in range(len(referee.match_configurations)):
        requests = referee.get_matches_to_schedule([p1, p2], counts)
        for req in requests:
            configs_seen.add(tuple(req.assignments))
            combo = tuple(sorted(req.pool_player_ids))
            key = (combo, tuple(req.assignments))
            prev = counts.get(key, MatchCountEntry.zero())
            counts[key] = MatchCountEntry(prev.completed + 1, 0, 0)
    assert len(configs_seen) > 1


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_serializable(referee):
    p1 = _make_freeplay_player()
    p2 = _make_freeplay_player()
    requests = referee.get_matches_to_schedule([p1, p2], {})
    _assert_match_requests_serializable(requests)


@pytest.mark.parametrize("referee", FREEPLAY_REFEREES, ids=lambda r: type(r).__name__)
def test_freeplay_env_config(referee):
    env = referee.make_env(seed=42)
    assert env.game.num_agents == referee.num_agents


def test_latest_version_filtering():
    policy_a = uuid4()
    p1 = _make_freeplay_player(policy_id=policy_a, version=1)
    p2 = _make_freeplay_player(policy_id=policy_a, version=2)
    p3 = _make_freeplay_player()
    latest = _latest_version_player_ids([p1, p2, p3])
    assert p2.id in latest
    assert p1.id not in latest
    assert p3.id in latest


def test_per_player_counts():
    p1_id, p2_id = uuid4(), uuid4()
    counts = {
        ((p1_id, p2_id), (0, 0, 1, 1, 1)): MatchCountEntry(3, 0, 0),
        ((p1_id,), (0, 0, 0, 0, 0)): MatchCountEntry(1, 0, 0),
    }
    result = _per_player_counts(counts, {p1_id, p2_id})
    assert result[p1_id].completed == 4
    assert result[p2_id].completed == 3


def test_freeplay_prefers_latest_version_partners():
    policy_a = uuid4()
    old = _make_freeplay_player(policy_id=policy_a, version=1)
    new = _make_freeplay_player(policy_id=policy_a, version=2)
    other = _make_freeplay_player()

    referee = CvcFreeplayReferee()
    requests = referee.get_matches_to_schedule([old, new, other], {})
    for req in requests:
        if req.pool_player_ids[0] == other.id:
            assert req.pool_player_ids[1] == new.id


# -- four score freeplay correctness --


def test_four_score_needs_four_players():
    referee = FourScoreFreeplayReferee()
    players = [_make_freeplay_player() for _ in range(3)]
    assert referee.get_matches_to_schedule(players, {}) == []


def test_four_score_schedules_with_four_players():
    referee = FourScoreFreeplayReferee()
    players = [_make_freeplay_player() for _ in range(4)]
    requests = referee.get_matches_to_schedule(players, {})
    assert len(requests) == 4
    for req in requests:
        assert len(req.pool_player_ids) == 4
        assert len(req.assignments) == 32


def test_four_score_respects_budget():
    referee = FourScoreFreeplayReferee()
    players = [_make_freeplay_player() for _ in range(4)]
    full_counts = {}
    for _ in players:
        for i in range(referee.matches_per_player):
            combo = tuple(sorted([pp.id for pp in players]))
            config = tuple(referee.match_configurations[i % len(referee.match_configurations)])
            key = (combo, config)
            prev = full_counts.get(key, MatchCountEntry.zero())
            full_counts[key] = MatchCountEntry(prev.completed + 1, 0, 0)
    requests = referee.get_matches_to_schedule(players, full_counts)
    assert len(requests) == 0


def test_four_score_tags():
    referee = FourScoreFreeplayReferee()
    players = [_make_freeplay_player() for _ in range(4)]
    requests = referee.get_matches_to_schedule(players, {})
    for req in requests:
        assert req.episode_tags.match_type == "four_score_freeplay"


def test_four_score_rotates_configs():
    referee = FourScoreFreeplayReferee()
    players = [_make_freeplay_player() for _ in range(5)]
    configs_seen: set[tuple[int, ...]] = set()
    counts: dict = {}
    for _ in range(len(referee.match_configurations)):
        requests = referee.get_matches_to_schedule(players, counts)
        for req in requests:
            configs_seen.add(tuple(req.assignments))
            combo = tuple(sorted(req.pool_player_ids))
            key = (combo, tuple(req.assignments))
            prev = counts.get(key, MatchCountEntry.zero())
            counts[key] = MatchCountEntry(prev.completed + 1, 0, 0)
    assert len(configs_seen) > 1


def test_four_score_serializable():
    referee = FourScoreFreeplayReferee()
    players = [_make_freeplay_player() for _ in range(4)]
    requests = referee.get_matches_to_schedule(players, {})
    _assert_match_requests_serializable(requests)


def test_four_score_env_config():
    referee = FourScoreFreeplayReferee()
    env = referee.make_env(seed=42)
    assert isinstance(env, MettaGridConfig)
    assert env.game.num_agents == 32


def test_four_score_self_play_env():
    referee = FourScoreSelfPlayReferee()
    assert referee.num_agents == 32
    env = referee.make_env(seed=42)
    assert isinstance(env, MettaGridConfig)
    assert env.game.num_agents == 32
