from __future__ import annotations

import hashlib
import importlib.util
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

import pufferlib.spaces as spaces
from pufferlib.pufferlib import PufferEnv

_BOX = spaces.Box[0]
_DISCRETE = spaces.Discrete[0]

DEFAULT_BITWORLD_REPO_PATH = "../bitworld"
BITWORLD_FACTORY_PATH = "metta.rl.external_envs.bitworld.make_bitworld_puffer_env"

_DIRECTION_NAMES = (
    "noop",
    "up",
    "down",
    "left",
    "right",
    "up_left",
    "up_right",
    "down_left",
    "down_right",
)
_BUTTON_NAMES = ("", "a", "b", "select")


def _action_name(direction: str, button: str) -> str:
    if not button:
        return direction
    if direction == "noop":
        return button
    return f"{direction}_{button}"


BITWORLD_ACTION_NAMES = tuple(
    _action_name(direction, button) for direction in _DIRECTION_NAMES for button in _BUTTON_NAMES
)


def _resolve_repo_path(repo_path: str | Path) -> Path:
    return Path(repo_path).expanduser().resolve()


@lru_cache(maxsize=None)
def _load_bitworld_module(repo_path: str) -> ModuleType:
    module_path = _resolve_repo_path(repo_path) / "tools" / "pufferlib" / "bitworld_pufferlib.py"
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
        env_name: str = "bubble_eats",
        repo_path: str | Path = DEFAULT_BITWORLD_REPO_PATH,
        num_envs: int,
        max_episode_steps: int | None = None,
        frame_stack: int = 4,
        fps: float = 0.0,
        action_repeat: int | None = None,
        observation_scale: float = 15.0,
        buf: dict[str, Any] | None = None,
        seed: int = 0,
    ) -> None:
        if num_envs < 1:
            raise ValueError(f"num_envs must be >= 1, got {num_envs}")
        if frame_stack < 1:
            raise ValueError(f"frame_stack must be >= 1, got {frame_stack}")
        if action_repeat is not None and action_repeat < 1:
            raise ValueError(f"action_repeat must be >= 1, got {action_repeat}")
        if observation_scale <= 0:
            raise ValueError(f"observation_scale must be > 0, got {observation_scale}")

        self._repo_path = _resolve_repo_path(repo_path)
        self._bitworld = _load_bitworld_module(str(self._repo_path))
        self._spec = self._bitworld.get_env_spec(env_name)
        self._num_envs = int(num_envs)
        self._max_episode_steps = int(max_episode_steps or self._spec.default_episode_steps)
        self._frame_stack = int(frame_stack)
        self._fps = float(fps)
        default_action_repeat = int(self._bitworld.DEFAULT_ACTION_REPEAT)
        self._action_repeat = int(action_repeat or default_action_repeat)
        self._observation_scale = float(observation_scale)
        self._seed = int(seed)
        self._screen_height = int(self._bitworld.SCREEN_HEIGHT)
        self._screen_width = int(self._bitworld.SCREEN_WIDTH)
        self._vecenv = None

        self.num_agents = self._num_envs
        self.single_observation_space = _BOX(
            low=0.0,
            high=1.0,
            shape=(self._frame_stack, self._screen_height, self._screen_width),
            dtype=np.float32,
        )
        self.single_action_space = _DISCRETE(int(len(self._bitworld.ACTION_MASKS)))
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
            fps=self._fps,
            action_repeat=self._action_repeat,
            base_seed=self._seed,
        )

    def _ensure_vecenv(self) -> None:
        if self._vecenv is None:
            self._replace_vecenv(self._seed)

    def _copy_observations(self, raw_observations: np.ndarray) -> None:
        shaped = np.asarray(raw_observations, dtype=np.float32).reshape(
            self._num_envs,
            self._frame_stack,
            self._screen_height,
            self._screen_width,
        )
        self.observations[:] = shaped / self._observation_scale

    def reset(self, seed: int | None = None):
        if seed is not None and int(seed) != self._seed:
            self._replace_vecenv(int(seed))
        else:
            self._ensure_vecenv()

        assert self._vecenv is not None
        raw_observations = self._vecenv.reset()
        self._copy_observations(raw_observations)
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
        if action_values.shape != (self._num_envs,):
            raise ValueError(f"Expected {self._num_envs} actions, got shape {action_values.shape}")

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
    env_name: str = "bubble_eats",
    repo_path: str | Path = DEFAULT_BITWORLD_REPO_PATH,
    num_envs: int,
    max_episode_steps: int | None = None,
    frame_stack: int = 4,
    fps: float = 0.0,
    action_repeat: int | None = None,
    observation_scale: float = 15.0,
    buf: dict[str, Any] | None = None,
    seed: int = 0,
) -> BitWorldPufferEnv:
    return BitWorldPufferEnv(
        env_name=env_name,
        repo_path=repo_path,
        num_envs=num_envs,
        max_episode_steps=max_episode_steps,
        frame_stack=frame_stack,
        fps=fps,
        action_repeat=action_repeat,
        observation_scale=observation_scale,
        buf=buf,
        seed=seed,
    )


__all__ = [
    "BITWORLD_ACTION_NAMES",
    "BITWORLD_FACTORY_PATH",
    "BitWorldPufferEnv",
    "DEFAULT_BITWORLD_REPO_PATH",
    "make_bitworld_puffer_env",
]
