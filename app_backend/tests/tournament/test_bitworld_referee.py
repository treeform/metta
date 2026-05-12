from metta.app_backend.tournament.referees.bitworld import BitWorldSelfPlayReferee


def test_among_them_referee_uses_explicit_bitworld_env_config() -> None:
    referee = BitWorldSelfPlayReferee()

    env = referee.make_env(seed=123)

    assert referee.env_name == "bitworld_among_them_8p_2imposters"
    assert env.game_engine == "bitworld"
    assert env.game_name == "among_them"
    assert env.label == referee.env_name
    assert env.seed == 123
    assert env.num_players == 8
    assert env.server_config["imposterCount"] == 2
    assert env.server_config["tasksPerPlayer"] == 8
    assert env.server_config["imposterCooldownTicks"] == 1200
    assert env.server_config["voteTimerTicks"] == 6000
