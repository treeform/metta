from __future__ import annotations

import hashlib
import importlib
import importlib.util
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

import pufferlib.spaces as spaces
from mettagrid.bitworld import BITWORLD_ACTION_COUNT
from pufferlib.pufferlib import PufferEnv

_BOX = spaces.Box[0]
_DISCRETE = spaces.Discrete[0]

DEFAULT_BITWORLD_REPO_PATH = "package://bitworld"
BITWORLD_ENV_NAME = "among_them"
BITWORLD_FACTORY_PATH = "metta.rl.external_envs.bitworld.make_bitworld_puffer_env"
BITWORLD_AMONG_THEM_AGENT_COUNT = 5


def resolve_bitworld_repo_path(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> Path:
    if repo_path is None or str(repo_path) == DEFAULT_BITWORLD_REPO_PATH:
        bitworld = importlib.import_module("bitworld")
        return Path(bitworld.REPO_ROOT).resolve()
    return Path(repo_path).expanduser().resolve()


@lru_cache(maxsize=None)
def _load_bitworld_module(repo_path: str) -> ModuleType:
    module_path = resolve_bitworld_repo_path(repo_path) / "pufferlib" / "bitworld_pufferlib.py"
    module_name = f"metta_bitworld_pufferlib_{hashlib.sha1(str(module_path).encode()).hexdigest()[:12]}"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load BitWorld PufferLib module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


class BitWorldPufferEnv(PufferEnv):
    metadata = {"render_modes": []}
    observations: np.ndarray
    rewards: np.ndarray
    terminals: np.ndarray
    truncations: np.ndarray
    masks: np.ndarray

    def __init__(
        self,
        *,
        repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
        num_envs: int,
        max_episode_steps: int | None = None,
        frame_stack: int = 4,
        action_repeat: int | None = None,
        observation_mode: str = "pixels",
        imposter_count: int | None = None,
        button_calls: int | None = None,
        state_grid: bool = True,
        buf: dict[str, Any] | None = None,
        seed: int = 0,
    ) -> None:
        if num_envs < 1:
            raise ValueError(f"num_envs must be >= 1, got {num_envs}")
        if frame_stack < 1:
            raise ValueError(f"frame_stack must be >= 1, got {frame_stack}")
        if action_repeat is not None and action_repeat < 1:
            raise ValueError(f"action_repeat must be >= 1, got {action_repeat}")

        self._repo_path = resolve_bitworld_repo_path(repo_path)
        self._bitworld = _load_bitworld_module(str(self._repo_path))
        self._spec = self._bitworld.get_env_spec(BITWORLD_ENV_NAME)
        self._num_envs = int(num_envs)
        self._agents_per_env = int(self._spec.server_players)
        if self._agents_per_env != BITWORLD_AMONG_THEM_AGENT_COUNT:
            raise ValueError(
                f"BitWorld {BITWORLD_ENV_NAME} must expose {BITWORLD_AMONG_THEM_AGENT_COUNT} players, "
                f"got {self._agents_per_env}"
            )
        self._max_episode_steps = int(max_episode_steps or self._spec.default_episode_steps)
        self._frame_stack = int(frame_stack)
        self._observation_mode = str(observation_mode)
        self._imposter_count = imposter_count
        self._button_calls = button_calls
        self._state_grid = bool(state_grid)
        default_action_repeat = int(self._bitworld.DEFAULT_ACTION_REPEAT)
        self._action_repeat = int(action_repeat or default_action_repeat)
        self._seed = int(seed)
        self._screen_height = int(self._bitworld.SCREEN_HEIGHT)
        self._screen_width = int(self._bitworld.SCREEN_WIDTH)
        self._vecenv = None

        self.num_agents = self._num_envs * self._agents_per_env
        if self._observation_mode == "state":
            observation_shape = (int(self._bitworld.STATE_FEATURES) * self._frame_stack,)
            observation_high = 255
        else:
            observation_shape = (self._frame_stack, self._screen_height, self._screen_width)
            observation_high = 15
        self.single_observation_space = _BOX(
            low=0,
            high=observation_high,
            shape=observation_shape,
            dtype=np.uint8,
        )
        action_count = int(len(self._bitworld.ACTION_MASKS))
        if action_count != BITWORLD_ACTION_COUNT:
            raise ValueError(
                f"BitWorld action count mismatch: Metta expects {BITWORLD_ACTION_COUNT}, "
                f"BitWorld exposes {action_count}"
            )
        self.single_action_space = _DISCRETE(action_count)
        super().__init__(buf=buf)

    def _replace_vecenv(self, seed: int) -> None:
        if self._vecenv is not None:
            self._vecenv.close()
        self._seed = int(seed)
        self._vecenv = self._bitworld.BitWorldVecEnv(
            spec=self._spec,
            num_envs=self._num_envs,
            max_episode_steps=self._max_episode_steps,
            frame_stack=self._frame_stack,
            action_repeat=self._action_repeat,
            base_seed=self._seed,
            observation_mode=self._observation_mode,
            imposter_count=self._imposter_count,
            button_calls=self._button_calls,
            state_grid=self._state_grid,
        )

    def _ensure_vecenv(self) -> None:
        if self._vecenv is None:
            self._replace_vecenv(self._seed)

    def _copy_observations(self, raw_observations: np.ndarray) -> None:
        if self._observation_mode == "state":
            shaped = np.asarray(raw_observations, dtype=np.uint8).reshape(self.num_agents, -1)
        else:
            shaped = np.asarray(raw_observations, dtype=np.uint8).reshape(
                self.num_agents,
                self._frame_stack,
                self._screen_height,
                self._screen_width,
            )
        self.observations[:] = shaped

    def reset(self, seed: int | None = None):
        if seed is not None and int(seed) != self._seed:
            self._replace_vecenv(int(seed))
        else:
            self._ensure_vecenv()

        assert self._vecenv is not None
        self._copy_observations(self._vecenv.reset())
        self.rewards[:] = 0.0
        self.terminals[:] = False
        self.truncations[:] = False
        self.masks[:] = True
        return self.observations, []

    def step(self, actions: np.ndarray):
        self._ensure_vecenv()
        assert self._vecenv is not None

        action_values = np.asarray(actions, dtype=np.int64)
        if action_values.ndim == 2:
            if action_values.shape[1] != 1:
                raise ValueError(f"Expected actions shape [num_agents] or [num_agents,1], got {action_values.shape}")
            action_values = action_values[:, 0]
        if action_values.shape != (self.num_agents,):
            raise ValueError(f"Expected {self.num_agents} actions, got shape {action_values.shape}")

        raw_observations, rewards, terminals, completed = self._vecenv.step_discrete(action_values)
        self._copy_observations(raw_observations)
        self.rewards[:] = np.asarray(rewards, dtype=np.float32)
        self.terminals[:] = np.asarray(terminals, dtype=bool)
        self.truncations[:] = False
        self.masks[:] = True

        infos: list[dict[str, float | int]] = []
        for stats in completed:
            info: dict[str, float | int] = {
                "episode_return": float(stats.episode_return),
                "episode_length": int(stats.length),
                "score": float(stats.score),
            }
            if self._spec.metric_name != "score":
                info[self._spec.metric_name] = float(stats.score)
            infos.append(info)
        return self.observations, self.rewards, self.terminals, self.truncations, infos

    def close(self) -> None:
        if self._vecenv is not None:
            self._vecenv.close()
            self._vecenv = None


def make_bitworld_puffer_env(
    *,
    repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
    num_envs: int,
    max_episode_steps: int | None = None,
    frame_stack: int = 4,
    action_repeat: int | None = None,
    observation_mode: str = "pixels",
    imposter_count: int | None = None,
    button_calls: int | None = None,
    state_grid: bool = True,
    buf: dict[str, Any] | None = None,
    seed: int = 0,
) -> BitWorldPufferEnv:
    return BitWorldPufferEnv(
        repo_path=repo_path,
        num_envs=num_envs,
        max_episode_steps=max_episode_steps,
        frame_stack=frame_stack,
        action_repeat=action_repeat,
        observation_mode=observation_mode,
        imposter_count=imposter_count,
        button_calls=button_calls,
        state_grid=state_grid,
        buf=buf,
        seed=seed,
    )


__all__ = [
    "BITWORLD_AMONG_THEM_AGENT_COUNT",
    "BITWORLD_ENV_NAME",
    "BITWORLD_FACTORY_PATH",
    "BitWorldPufferEnv",
    "DEFAULT_BITWORLD_REPO_PATH",
    "make_bitworld_puffer_env",
    "resolve_bitworld_repo_path",
]
