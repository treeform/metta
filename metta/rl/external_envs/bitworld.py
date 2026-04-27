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

from mettagrid.bitworld import BITWORLD_ACTION_COUNT
from pufferlib.pufferlib import PufferEnv

DEFAULT_BITWORLD_REPO_PATH = "package://bitworld"
BITWORLD_ENV_NAME = "among_them"
BITWORLD_FACTORY_PATH = "metta.rl.external_envs.bitworld.make_bitworld_puffer_env"


def resolve_bitworld_repo_path(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> Path:
    if repo_path is None or str(repo_path) == DEFAULT_BITWORLD_REPO_PATH:
        bitworld = importlib.import_module("bitworld")
        return Path(bitworld.REPO_ROOT).resolve()
    return Path(repo_path).expanduser().resolve()


def bitworld_env_spec(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> Any:
    root = resolve_bitworld_repo_path(repo_path)
    bitworld = _load_bitworld_module(str(root))
    return bitworld.get_env_spec(BITWORLD_ENV_NAME)


def bitworld_server_players(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> int:
    return int(bitworld_env_spec(repo_path).server_players)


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
        buf: dict[str, Any] | None = None,
        seed: int = 0,
    ) -> None:
        if num_envs < 1:
            raise ValueError(f"num_envs must be >= 1, got {num_envs}")

        self._repo_path = resolve_bitworld_repo_path(repo_path)
        self._bitworld = _load_bitworld_module(str(self._repo_path))
        self._spec = self._bitworld.get_env_spec(BITWORLD_ENV_NAME)
        self._num_envs = int(num_envs)
        self._seed = int(seed)
        self._vecenv = None
        self._replace_vecenv(self._seed)
        assert self._vecenv is not None

        self.num_agents = int(self._vecenv.num_agents)
        self.single_observation_space = self._vecenv.single_observation_space
        self.single_action_space = self._vecenv.single_action_space
        action_count = int(self.single_action_space.n)
        if action_count != BITWORLD_ACTION_COUNT:
            raise ValueError(
                f"BitWorld action count mismatch: Metta expects {BITWORLD_ACTION_COUNT}, "
                f"BitWorld exposes {action_count}"
            )
        super().__init__(buf=buf)

    def _replace_vecenv(self, seed: int) -> None:
        if self._vecenv is not None:
            self._vecenv.close()
        self._seed = int(seed)
        self._vecenv = self._bitworld.BitWorldVecEnv(
            spec=self._spec,
            num_envs=self._num_envs,
            base_seed=self._seed,
        )

    def _ensure_vecenv(self) -> None:
        if self._vecenv is None:
            self._replace_vecenv(self._seed)

    def _copy_observations(self, raw_observations: np.ndarray) -> None:
        self.observations[:] = np.asarray(raw_observations, dtype=self.observations.dtype).reshape(
            self.observations.shape
        )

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

        infos = [stats.info(self._spec.metric_name) for stats in completed]
        return self.observations, self.rewards, self.terminals, self.truncations, infos

    def close(self) -> None:
        if self._vecenv is not None:
            self._vecenv.close()
            self._vecenv = None


def make_bitworld_puffer_env(
    *,
    repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
    num_envs: int,
    buf: dict[str, Any] | None = None,
    seed: int = 0,
) -> BitWorldPufferEnv:
    return BitWorldPufferEnv(
        repo_path=repo_path,
        num_envs=num_envs,
        buf=buf,
        seed=seed,
    )


__all__ = [
    "BITWORLD_ENV_NAME",
    "BITWORLD_FACTORY_PATH",
    "BitWorldPufferEnv",
    "DEFAULT_BITWORLD_REPO_PATH",
    "bitworld_env_spec",
    "bitworld_server_players",
    "make_bitworld_puffer_env",
    "resolve_bitworld_repo_path",
]
