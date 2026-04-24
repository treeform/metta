from __future__ import annotations

from contextlib import closing
from pathlib import Path

import numpy as np
from gymnasium import spaces as gym_spaces

from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.external_envs.bitworld import BITWORLD_FACTORY_PATH, make_bitworld_puffer_env
from recipes.external import bitworld


def _write_fake_bitworld_repo(tmp_path: Path) -> Path:
    repo_path = tmp_path / "bitworld"
    module_dir = repo_path / "tools" / "pufferlib"
    module_dir.mkdir(parents=True)
    (module_dir / "bitworld_pufferlib.py").write_text(
        """
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SCREEN_WIDTH = 2
SCREEN_HEIGHT = 2
FRAME_PIXELS = SCREEN_WIDTH * SCREEN_HEIGHT
ACTION_MASKS = np.arange(36, dtype=np.uint8)
DEFAULT_ACTION_REPEAT = 4


@dataclass(frozen=True)
class EnvironmentSpec:
    name: str
    metric_name: str = "score"
    default_episode_steps: int = 3


@dataclass
class EpisodeStats:
    score: float
    length: int
    episode_return: float


def get_env_spec(name: str) -> EnvironmentSpec:
    return EnvironmentSpec(name=name)


class BitWorldVecEnv:
    def __init__(
        self,
        spec: EnvironmentSpec,
        num_envs: int,
        max_episode_steps: int,
        frame_stack: int = 4,
        fps: float = 0.0,
        action_repeat: int = DEFAULT_ACTION_REPEAT,
        base_seed: int = 73,
        base_port: int | None = None,
    ) -> None:
        del fps, action_repeat, base_port
        self.spec = spec
        self.num_envs = num_envs
        self.total_agents = num_envs
        self.max_episode_steps = max_episode_steps
        self.frame_stack = frame_stack
        self.base_seed = base_seed
        self.action_count = len(ACTION_MASKS)
        self._obs = np.zeros((num_envs, frame_stack * FRAME_PIXELS), dtype=np.uint8)
        self._steps = np.zeros(num_envs, dtype=np.int32)
        self._returns = np.zeros(num_envs, dtype=np.float32)
        self.closed = False

    def _fill_obs(self) -> None:
        base = np.arange(self._obs.shape[1], dtype=np.uint8)
        for env_id in range(self.num_envs):
            self._obs[env_id] = base + self._steps[env_id]

    def reset(self):
        self._steps[:] = 0
        self._returns[:] = 0.0
        self._fill_obs()
        return self._obs

    def step_discrete(self, action_indices: np.ndarray):
        rewards = action_indices.astype(np.float32)
        self._steps += 1
        self._returns += rewards
        self._fill_obs()
        terminals = self._steps >= self.max_episode_steps
        completed = []
        for env_id in np.flatnonzero(terminals):
            completed.append(
                EpisodeStats(
                    score=float(action_indices[env_id]),
                    length=int(self._steps[env_id]),
                    episode_return=float(self._returns[env_id]),
                )
            )
            self._steps[env_id] = 0
            self._returns[env_id] = 0.0
        return self._obs, rewards, terminals.astype(np.float32), completed

    def close(self) -> None:
        self.closed = True
""",
        encoding="utf-8",
    )
    return repo_path


def test_bitworld_puffer_env_wraps_external_checkout(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    with closing(
        make_bitworld_puffer_env(
            repo_path=str(repo_path),
            env_name="bubble_eats",
            num_envs=2,
            max_episode_steps=2,
            frame_stack=2,
            seed=11,
        )
    ) as env:
        observations, infos = env.reset(seed=13)

        assert infos == []
        assert observations.shape == (2, 2, 2, 2)
        assert observations.dtype == np.float32
        assert observations[0, 0, 0, 1] == np.float32(1.0 / 15.0)

        _observations, rewards, terminals, truncations, infos = env.step(np.asarray([1, 2], dtype=np.int64))
        assert rewards.tolist() == [1.0, 2.0]
        assert terminals.tolist() == [False, False]
        assert truncations.tolist() == [False, False]
        assert infos == []

        _observations, rewards, terminals, truncations, infos = env.step(np.asarray([2, 1], dtype=np.int64))
        assert rewards.tolist() == [2.0, 1.0]
        assert terminals.tolist() == [True, True]
        assert truncations.tolist() == [False, False]
        assert infos == [
            {"episode_return": 3.0, "episode_length": 2, "score": 2.0},
            {"episode_return": 3.0, "episode_length": 2, "score": 1.0},
        ]


def test_inspect_external_env_supports_bitworld_factory(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path=BITWORLD_FACTORY_PATH,
            kwargs={"repo_path": str(repo_path), "env_name": "bubble_eats", "frame_stack": 2},
        )
    )

    assert env_info.num_agents == 1
    assert isinstance(env_info.single_observation_space, gym_spaces.Box)
    assert env_info.single_observation_space.shape is not None
    assert tuple(env_info.single_observation_space.shape) == (2, 2, 2)
    assert isinstance(env_info.single_action_space, gym_spaces.Discrete)
    assert int(env_info.single_action_space.n) == 36
    assert env_info.policy_env_info.observation_kind == "box"


def test_bitworld_recipe_configures_native_external_training(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    tool = bitworld.train(
        bitworld_repo_path=str(repo_path),
        num_envs=2,
        total_timesteps=128,
        episode_steps=2,
        frame_stack=2,
    )

    assert tool.training_env.source == "external"
    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == BITWORLD_FACTORY_PATH
    assert tool.training_env.external.kwargs["repo_path"] == str(repo_path)
    assert tool.training_env.external.kwargs["env_name"] == "bubble_eats"
    assert tool.training_env.external.action_names[:4] == ("noop", "a", "b", "select")
    assert tool.training_env.num_workers == 1
    assert tool.training_env.async_factor == 1
    assert tool.training_env.forward_pass_minibatch_target_size == 2
    assert tool.trainer.batch_size == 128
    assert tool.trainer.minibatch_size == 128
