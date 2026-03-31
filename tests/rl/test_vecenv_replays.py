import pytest

from metta.rl.curriculum import Curriculum, CurriculumEnvConfig, SingleTaskGenerator
from metta.rl.vecenv import make_env_func
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.envs.early_reset_handler import EarlyResetHandler
from mettagrid.simulator.replay_log_writer import ReplayLogWriter


def test_make_env_func_creates_replay_writer(tmp_path):
    env_cfg = MettaGridConfig.EmptyRoom(num_agents=1)
    curriculum = Curriculum(CurriculumEnvConfig(task_generator=SingleTaskGenerator.Config(mg_config=env_cfg)))

    # Create a replay writer to pass in
    replay_dir = tmp_path / "replay"
    replay_dir.mkdir()
    replay_writer = ReplayLogWriter(str(replay_dir))

    env = make_env_func(curriculum, replay_writer=replay_writer)
    try:
        # Verify that the simulation received the replay writer as an event handler
        # Note: With the new API, the replay writer is added to the simulation's event handlers
        assert any(isinstance(handler, ReplayLogWriter) for handler in env._env._simulator._event_handlers), (
            "ReplayLogWriter should be registered as an event handler"
        )
    finally:
        env.close()


def test_make_env_func_forwards_seed_to_simulation():
    env_cfg = MettaGridConfig.EmptyRoom(num_agents=1)
    curriculum = Curriculum(CurriculumEnvConfig(task_generator=SingleTaskGenerator.Config(mg_config=env_cfg)))

    env = make_env_func(curriculum, seed=123)
    try:
        assert env._env.current_simulation.seed == 123
    finally:
        env.close()


@pytest.mark.parametrize(
    ("desync_episodes", "expects_handler"),
    [(True, True), (False, False)],
)
def test_make_env_func_respects_desync_episodes_flag(desync_episodes: bool, expects_handler: bool):
    env_cfg = MettaGridConfig.EmptyRoom(num_agents=1)
    env_cfg.desync_episodes = desync_episodes
    curriculum = Curriculum(CurriculumEnvConfig(task_generator=SingleTaskGenerator.Config(mg_config=env_cfg)))

    env = make_env_func(curriculum)
    try:
        has_desync_handler = any(
            isinstance(handler, EarlyResetHandler) for handler in env._env._simulator._event_handlers
        )
        assert has_desync_handler is expects_handler
    finally:
        env.close()
